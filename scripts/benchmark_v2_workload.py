"""Measured synthetic local workload; temporary databases, no source/network/production writes."""
from datetime import date,datetime,timezone
import json
import os
from pathlib import Path
import platform
import secrets
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import pandas as pd
from fastapi.testclient import TestClient
from cgo_v2.api import create_app
from cgo_v2.auth import IdentityService
from cgo_v2.storage import DatabaseSet
from cgo_v2.operational import AutosCache
from cgo_v2.effectiveness import EffectivenessService
from cgo_v2.commission_reconciliation import reconcile_month
from cgo_v2.formulas import LEGACY_EXPRESSION
from matching_efectividad import calcular_matching_efectividad


def memory():
    if os.name!='nt':
        import resource
        return {"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(name,ctypes.c_size_t) for name in
            ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    counters=Counters();counters.cb=ctypes.sizeof(counters)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    psapi=ctypes.WinDLL('psapi',use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(counters),counters.cb): raise ctypes.WinError(ctypes.get_last_error())
    return {"working_set_bytes":counters.WorkingSetSize,"peak_working_set_bytes":counters.PeakWorkingSetSize}


def measure(task,repeats=1):
    elapsed=[];cpu=time.process_time()
    for _ in range(repeats):
        started=time.perf_counter();task();elapsed.append((time.perf_counter()-started)*1000)
    return {"repeats":repeats,"wall_ms":{"min":round(min(elapsed),3),"mean":round(sum(elapsed)/repeats,3),"max":round(max(elapsed),3)},"cpu_seconds":round(time.process_time()-cpu,4)}


def main():
    report={"status":"NOT TESTED","scope":"Synthetic in-process ASGI and Python transforms; no external sources", "python":platform.python_version(),"os":platform.platform(),"appointments":1000,"presences":500,"memory_before":memory()}
    with tempfile.TemporaryDirectory(prefix='cgo-v2-workload-') as folder:
        db=DatabaseSet(Path(folder)/'instance');db.initialize()
        identity=IdentityService(db)
        password,changed=secrets.token_urlsafe(24),secrets.token_urlsafe(24)
        identity.bootstrap('synthetic',password)
        with TestClient(create_app(db.root,identity=identity)) as client:
            prefix='/api/v2'
            token=client.post(prefix+'/auth/login',json={'username':'synthetic','password':password}).json()['access_token']
            headers={'Authorization':'Bearer '+token}
            assert client.post(prefix+'/auth/password',headers=headers,json={'current_password':password,'new_password':changed}).status_code==204
            headers={'Authorization':'Bearer '+client.post(prefix+'/auth/login',json={'username':'synthetic','password':changed}).json()['access_token']}
            agent=client.post(prefix+'/agents',headers=headers,json={'display_name':'Synthetic agent','primary_unit':'autos','effective_from':'2026-01-01'}).json()['id']
            raw=[];appointments=[];presences=[]
            for i in range(1000):
                day=f'2026-11-{i%30+1:02d}';plate=f'FIX{i:06d}'
                raw.append(dict(id_cita=i+1,estatus_cita='PROGRAMADA',motivo_visita='Preventivo',fecha_programada=f'2026-12-{14+i%3:02d}',hora_programada='09:00',origen_cita='fixture',persona_agenda='Synthetic agent',fecha_creacion='2026-12-01',nombre='Fixture',celular=f'000{i:06d}',asesor_servicio='Fixture advisor',modelo='Fixture',placa=plate,kilometraje=100))
                appointments.append(dict(id_cita=str(i+1),appointment_number=i+1,placa_normalizada=plate,fecha_cita=day,fecha_hora_cita_lima=day+'T09:00:00',fecha_creacion_lima='2026-10-01',agente=f'agent:{agent}',agent_id=agent,motivos='Preventivo',canal_agenda='CALL CENTER',status='scheduled'))
                if i%2==0:
                    presences.append(dict(presencia_id=f'p{i}',placa_normalizada=plate,fecha_visita=day,fuente='fixture',tiene_cotizacion=True,tiene_orden=False,numeros_cotizacion='synthetic',numeros_orden=''))
            raw,citas,presencias=pd.DataFrame(raw),pd.DataFrame(appointments),pd.DataFrame(presences)
            for column in ('fecha_cita','fecha_hora_cita_lima','fecha_creacion_lima'): citas[column]=pd.to_datetime(citas[column])
            presencias['fecha_visita']=pd.to_datetime(presencias.fecha_visita)
            report['autos_persistence']=measure(lambda:AutosCache(db).persist(raw,datetime(2026,12,13,15,tzinfo=timezone.utc)))
            legacy=[]
            report['legacy_matching_only']=measure(lambda:legacy.append(calcular_matching_efectividad(citas,presencias)))
            service=EffectivenessService(db)
            report['v2_matching_detail_and_persistence']=measure(lambda:service.refresh('autos',citas,presencias,date(2026,11,1),date(2026,12,1),context_complete=True,input_version='benchmark'))
            assert len(legacy[0])==500
            assert client.post(prefix+f'/units/autos/agents/{agent}/targets',headers=headers,json={'month':'2026-11','amount':'1000','reason':'Synthetic benchmark'}).status_code==201
            assert client.post(prefix+'/units/autos/commission-policies',headers=headers,json={'month':'2026-11','expression':LEGACY_EXPRESSION,'base_incentive':'1000','rounding':'half_even','eligible_services':['Preventivo'],'reason':'Synthetic benchmark'}).status_code==201
            report['commission_local_reconciliation']=measure(lambda:reconcile_month(db,'autos',agent,'2026-11'))
            routes={'dashboard':'/units/autos/operational','date_filtered_services':'/units/autos/reports/services?date=2026-12-14',
                'monthly_effectiveness':'/units/autos/effectiveness?start=2026-11-01&end=2026-12-01',
                'monthly_summary':'/units/autos/effectiveness/summary?start=2026-11-01&end=2026-12-01',
                'historical_commission':f'/units/autos/agents/{agent}/commission?month=2026-11'}
            def read(route):
                response=client.get(prefix+route,headers=headers);assert response.status_code==200
            report['api_workloads']={name:measure(lambda route=route:read(route),10) for name,route in routes.items()}
    report.update(status='PASS — Simulated',memory_after=memory(),limitations='Single synthetic 1000/500 fixture, ASGI in-process not browser/network latency. Legacy matching-only timing excludes detail/persistence and is not an equivalent end-to-end V1 comparison. No live workload or production acceptance.')
    (ROOT/'docs'/'CGO_V2_WORKLOAD_BENCHMARK.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'appointments':1000,'presences':500,'api_workloads':report['api_workloads'],'memory_after':report['memory_after']}))


if __name__=='__main__': main()
