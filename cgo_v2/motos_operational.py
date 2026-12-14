"""D82 operational projection: one active TiDB ID, no Autos booking deduplication."""
from datetime import datetime,date
import hashlib
import json
import pandas as pd

from metricas import comparar_snapshots
from .operational import buckets,LIMA
from .locking import instance_lock


def canonical(records):
    frame = pd.DataFrame([dict(id_cita=row["id"],fecha_programada=row["scheduled_date"],
        hora_programada=row.get("scheduled_time"),estatus_cita=row["status"],
        persona_agenda=str(row.get("created_by_user_id") or ""),asesor_servicio="",origen_cita=row.get("call_direction")) for row in records],
        columns=["id_cita","fecha_programada","hora_programada","estatus_cita","persona_agenda","asesor_servicio","origen_cita"])
    frame["fecha_programada"] = pd.to_datetime(frame.fecha_programada,errors="raise")
    if frame.id_cita.duplicated().any() or not frame.estatus_cita.isin(["scheduled","cancelled","rescheduled"]).all():
        raise ValueError("Invalid persisted TiDB identity/status")
    return frame


def summarize(raw,previous,first,on_date):
    active = raw.loc[raw.estatus_cita.eq("scheduled")]
    summary = {"agenda_actual":len(active),"agenda_buckets":buckets(active,on_date),"ultimo_corte":None,"nuevas_desde_inicio_dia":None}
    if previous is not None:
        delta = comparar_snapshots(previous.loc[previous.estatus_cita.eq("scheduled")],active)
        changes = comparar_snapshots(previous,raw)["cambios"]
        summary["ultimo_corte"] = {"nuevas":len(delta["nuevas"]),"nuevas_buckets":buckets(delta["nuevas"],on_date),
            "desaparecidas":len(delta["desaparecidas"]),"cambios_estado":sum(r["tipo_cambio"]=="CAMBIO_ESTADO" for r in changes),
            "reprogramaciones":len({r["id_cita"] for r in changes if r["tipo_cambio"]=="REPROGRAMACION"})}
    if first is not None:
        delta = comparar_snapshots(first.loc[first.estatus_cita.eq("scheduled")],active)
        summary["nuevas_desde_inicio_dia"] = {"total":len(delta["nuevas"]),"buckets":buckets(delta["nuevas"],on_date)}
    return summary


class MotosCache:
    def __init__(self,databases): self.databases = databases

    def table(self,on_date,kind):
        from .source_normalization import MasterSnapshot,normalize_motos_appointments
        from .tidb import CollectorError
        from clasificaciones import clasificar_servicio
        from efectividad_reportes import obtener_tipo_servicio
        if kind not in {'services','channels'}:raise ValueError('Unknown table')
        missing={'available':False,'columns':[],'rows':[]}
        with instance_lock(self.databases.root):
            state=self.latest()
            coverage=state.get('coverage') or {}
            if not state['available'] or not coverage.get('from','9999')<=on_date.isoformat()<coverage.get('to_exclusive','0000'):return missing
            with self.databases.connect('motos') as c:
                payload=c.execute("SELECT raw_json FROM operational_snapshots WHERE source='tidb' ORDER BY observed_at DESC LIMIT 1").fetchone()[0]
            raw=[row for row in json.loads(payload) if row['status']=='scheduled' and row['scheduled_date']==on_date.isoformat()]
            if not raw:return {'available':True,'columns':[],'rows':[]}
            for row in raw:
                for field in ('scheduled_date','created_date'):
                    if row.get(field):row[field]=date.fromisoformat(row[field])
            masters=MasterSnapshot.capture(self.databases)
            try:normalized=normalize_motos_appointments(raw,masters)
            except CollectorError:return missing
            with self.databases.connect('config') as c:
                names=dict(c.execute('SELECT id,display_name FROM agents'));workshops=dict(c.execute('SELECT id,display_name FROM workshops'))
            original={str(row['id']):row for row in raw};records=[]
            for row in normalized.to_dict('records'):
                source=original[row['id_cita']];workshop=masters.resolve('tidb',str(source['branch_id']),on_date,'workshop')
                agent=int(row['agent_id']) if pd.notna(row['agent_id']) else None
                records.append({'sede':workshops[workshop],'tipo_facturacion':clasificar_servicio(row['motivos'])[0],
                    'tipo_servicio':obtener_tipo_servicio(row['motivos']),'persona':names.get(agent,'INDETERMINADO'),
                    'canal':row['canal_agenda'],'id_cita':row['id_cita']})
            frame=pd.DataFrame(records);keys=['sede','tipo_facturacion','tipo_servicio']
            if kind=='services':
                report=frame.groupby(keys,dropna=False).id_cita.nunique().reset_index(name='INDETERMINADO')
                report['TOTAL']=report['INDETERMINADO']
                for site,values in list(report.groupby('sede',sort=True)):
                    report.loc[len(report)]=[site,'SUBTOTAL','',int(values.INDETERMINADO.sum()),int(values.TOTAL.sum())]
                report.loc[len(report)]=['TOTAL GENERAL','','',len(frame),len(frame)]
                columns=list(report.columns);rows=json.loads(report.to_json(orient='values'))
            else:
                pivot=frame.pivot_table(index=keys,columns=['canal','persona'],values='id_cita',aggfunc='nunique',fill_value=0)
                people=list(pivot.columns)
                columns=[[key,''] for key in keys]+[list(key) for key in people]+[['TOTAL','Total Call Center'],['TOTAL','Total Taller'],['TOTAL','Total general'],['TOTAL','% Total']]
                def values_for(label,values):
                    counts=[int(value) for value in values]
                    call=sum(value for key,value in zip(people,counts) if key[0]=='CALL CENTER')
                    taller=sum(value for key,value in zip(people,counts) if key[0]=='TALLER')
                    return [*label,*counts,call,taller,sum(counts),round(sum(counts)/len(frame)*100,1)]
                rows=[values_for(index,values) for index,values in pivot.iterrows()]
                rows.extend(values_for((site,'SUBTOTAL',''),values.sum()) for site,values in pivot.groupby(level=0))
                rows.append(values_for(('TOTAL GENERAL','',''),pivot.sum()))
            return {'available':True,'columns':columns,'rows':rows}

    def trend(self):
        missing={'available':False,'points':[],'previous_day':None,'comparison':None}
        with instance_lock(self.databases.root):
            if not self.latest()['available']:return missing
            with self.databases.connect('motos') as c:
                latest=c.execute("SELECT business_date FROM operational_snapshots WHERE source='tidb' ORDER BY observed_at DESC LIMIT 1").fetchone()[0]
                prior=c.execute("SELECT max(business_date) FROM operational_snapshots WHERE source='tidb' AND business_date<?",(latest,)).fetchone()[0]
                rows=c.execute("SELECT observed_at,raw_json,summary_json FROM operational_snapshots WHERE source='tidb' AND business_date=? ORDER BY observed_at",(latest,)).fetchall()
                previous=c.execute("SELECT observed_at,raw_json,summary_json FROM operational_snapshots WHERE source='tidb' AND business_date=? ORDER BY observed_at",(prior,)).fetchall() if prior else []
            def points(source):
                if not source:return [],None
                coverage=json.loads(source[-1][2]).get('coverage');compatible=[row for row in source if json.loads(row[2]).get('coverage')==coverage]
                if not coverage or not coverage.get('complete'):return [],None
                first=canonical(json.loads(compatible[0][1]));result=[]
                for stamp,payload,_ in compatible:
                    summary=summarize(canonical(json.loads(payload)),None,first,datetime.fromisoformat(stamp).astimezone(LIMA).date())
                    result.append({'observed_at':stamp,'agenda_buckets':summary['agenda_buckets'],'nuevas_desde_inicio_dia':summary['nuevas_desde_inicio_dia']})
                return result,coverage
            current,current_scope=points(rows);old,old_scope=points(previous)
            cutoff=datetime.fromisoformat(rows[-1][0]).astimezone(LIMA).time()
            eligible=[row for row in old if datetime.fromisoformat(row['observed_at']).astimezone(LIMA).time()<=cutoff]
            comparison=None
            if eligible and current and current_scope['branches']==old_scope['branches']:
                now=current[-1]['nuevas_desde_inicio_dia']['total'];before=eligible[-1]['nuevas_desde_inicio_dia']['total']
                comparison={'today':now,'previous':before,'difference':now-before,'variation':(now-before)/before if before else None,'reference_observed_at':eligible[-1]['observed_at']}
            return {'available':bool(current),'business_date':latest,'previous_day':prior,'points':current,'comparison':comparison}

    def latest(self):
        missing = {"available":False,"version":None,"state":"sin_datos","observed_at":None,"last_success_at":None,"summary":None,"coverage":None}
        with self.databases.connect("motos") as connection:
            row = connection.execute("SELECT id,observed_at,business_date,checksum,raw_json,summary_json FROM operational_snapshots WHERE source='tidb' ORDER BY observed_at DESC LIMIT 1").fetchone()
            state = connection.execute("SELECT state,last_success_at FROM source_status WHERE source='tidb'").fetchone()
            if not row: return missing
            previous = connection.execute("SELECT raw_json,summary_json FROM operational_snapshots WHERE source='tidb' AND observed_at<? ORDER BY observed_at DESC LIMIT 1",(row[1],)).fetchone()
            first = connection.execute("SELECT raw_json,summary_json FROM operational_snapshots WHERE source='tidb' AND business_date=? ORDER BY observed_at LIMIT 1",(row[2],)).fetchone()
        coverage = (json.loads(row[5]) or {}).get("coverage")
        if not coverage or not coverage.get("complete") or not coverage.get("branches"):
            return {**missing,"state":"pending_configuration"}
        with self.databases.connect("config") as config:
            mapping = config.execute("SELECT m.external_id,m.workshop_id FROM source_mappings m JOIN workshops w ON w.id=m.workshop_id WHERE m.source='tidb' AND w.unit='motos' AND w.active=1 AND m.effective_from<=? AND (m.effective_to IS NULL OR m.effective_to>?) ORDER BY m.external_id",(row[2],row[2])).fetchall()
            required={r[0] for r in config.execute("SELECT id FROM workshops WHERE unit='motos' AND active=1")}
        mapped = {external for external,_ in mapping}
        covered={workshop for external,workshop in mapping if external in {str(branch) for branch in coverage['branches']}}
        if not all(str(branch) in mapped for branch in coverage["branches"]) or not required<=covered:
            return {**missing,"state":"pending_configuration"}
        raw = canonical(json.loads(row[4]))
        def comparable(candidate):
            if candidate and (json.loads(candidate[1]) or {}).get("coverage")==coverage:
                return canonical(json.loads(candidate[0]))
            return None
        summary = summarize(raw,comparable(previous),comparable(first),datetime.fromisoformat(row[1]).astimezone(LIMA).date())
        version = hashlib.sha256(json.dumps([row[0],row[3],mapping],sort_keys=True).encode()).hexdigest()
        return {"available":True,"version":version,"observed_at":row[1],"last_success_at":state[1] if state else row[1],
            "state":state[0] if state else "actualizado","summary":summary,"coverage":coverage}
