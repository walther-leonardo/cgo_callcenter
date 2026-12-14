from datetime import date
import pandas as pd
import pytest

from cgo_v2.source_normalization import MasterSnapshot,normalize_autos_appointments
from cgo_v2.databricks import AppointmentReader,APPOINTMENT_FIELDS,TIMEZONE_QUERY
from cgo_v2.tidb import CollectorError
from scripts.diagnostico_efectividad_databricks import consolidar_citas,construir_universo_operativo_citas


def raw():
    return pd.DataFrame([dict(Key_merge=str(i),appointmentNumber=i,workshop_id='w1',licensePlate='FIX001',mobile='000',
        userWhoSchedule='Unknown external creator',appointmentOrigin='fixture',creationDate='2026-10-01T14:00:00Z',startDate='2026-11-01T14:00:00Z',status='scheduled',isDeleted=False,description='Preventivo',detalle_description='fixture') for i in (1,2)])


def test_autos_normalization_keeps_legacy_duplicate_rules_and_manual_identity():
    frame=raw()
    masters=MasterSnapshot((('databricks','w1',None,10,'2026-01-01',None),('databricks','Unknown external creator',42,None,'2026-01-01',None)),{10:'autos'},{42:{'autos'}})
    result=normalize_autos_appointments(frame,masters)
    legacy=construir_universo_operativo_citas(consolidar_citas(frame)[0])[0]
    assert result.id_cita.tolist()==legacy.id_cita.tolist()==['2']
    assert result.agent_id.tolist()==[42] and result.fecha_cita.tolist()==[date(2026,11,1)]
    assert result.canal_agenda.tolist()==legacy.canal_agenda.tolist()
    unknown=MasterSnapshot(masters.mappings[:1],masters.workshop_units,{})
    assert normalize_autos_appointments(frame,unknown).agent_id.isna().all()
    with pytest.raises(CollectorError,match='workshop_mapping'):
        normalize_autos_appointments(frame,MasterSnapshot((),{},{}))


def test_appointment_reader_uses_bound_workshops_and_utc_lima_limits():
    class Connection:
        def __init__(self):self.calls=[];self.rows=[];self.description=[]
        def cursor(self):return self
        def __enter__(self):return self
        def __exit__(self,*_):pass
        def execute(self,query,parameters=None):
            self.calls.append((query,parameters))
            self.description=[(name,) for name in APPOINTMENT_FIELDS]
            self.rows=[tuple(raw().iloc[0][name] for name in APPOINTMENT_FIELDS)]
        def fetchone(self):return ('UTC',)
        def fetchmany(self,count):rows,self.rows=self.rows[:count],self.rows[count:];return rows
    connection=Connection();reader=AppointmentReader(connection,['w1'])
    result=reader.read(date(2026,11,1),date(2026,11,2))
    assert len(result)==1 and connection.calls[0][0]==TIMEZONE_QUERY
    query,parameters=connection.calls[1]
    assert ':workshop0' in query and parameters['workshop0']=='w1'
    assert parameters['start_utc']=='2026-11-01T05:00:00+00:00' and parameters['end_utc']=='2026-11-02T05:00:00+00:00'
    reader.read(date(2026,11,1),date(2026,11,2))
    assert sum(query==TIMEZONE_QUERY for query,_ in connection.calls)==1
    with pytest.raises(CollectorError):AppointmentReader(connection,[])
