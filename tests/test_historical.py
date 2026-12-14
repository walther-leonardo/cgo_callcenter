from datetime import date
import pandas as pd
import pytest

from test_api import environment,ready,BASE
from cgo_v2.historical import refresh_autos
from cgo_v2.effectiveness import EffectivenessService
from cgo_v2.auth import AccessError
from cgo_v2.tidb import CollectorError


def setup(environment):
    db,identity,client,_=environment;headers=ready(client)
    agent=client.post(BASE+'/agents',headers=headers,json={'display_name':'Synthetic','primary_unit':'autos','effective_from':'2026-01-01'}).json()['id']
    workshop=client.post(BASE+'/workshops',headers=headers,json={'display_name':'Synthetic site','unit':'autos'}).json()['id']
    for external,entity in [('w1',{'workshop_id':workshop}),('Source creator',{'agent_id':agent})]:
        assert client.post(BASE+'/mappings',headers=headers,json={'source':'databricks','external_id':external,'effective_from':'2026-01-01','reason':'Fixture',**entity}).status_code==201
    actor=identity.authenticate(headers['Authorization'].split()[1]).principal
    return db,actor


def readers():
    from cgo_v2.databricks import APPOINTMENT_FIELDS
    raw=pd.DataFrame([dict(Key_merge=f'a{i}',appointmentNumber=i,workshop_id='w1',licensePlate='FIX001',mobile='000',userWhoSchedule='Source creator',appointmentOrigin='fixture',creationDate='2026-10-01T14:00:00Z',startDate=day+'T14:00:00Z',status='scheduled',isDeleted=False,description='Preventivo',detalle_description='fixture') for i,day in [(1,'2026-11-30'),(2,'2026-12-01')]],columns=APPOINTMENT_FIELDS)
    class Appointments:
        def __init__(self,connection,workshops):assert workshops==['w1']
        def read(self,start,end):
            days=pd.to_datetime(raw.startDate,utc=True).dt.tz_convert('America/Lima').dt.date
            return raw.loc[days.ge(start)&days.lt(end)].copy()
    class Attendance:
        def __init__(self,connection):pass
        def presences(self,unit,start,end):
            assert unit=='autos'
            frame=pd.DataFrame([dict(presencia_id='p1',placa_normalizada='FIX001',fecha_visita=date(2026,12,1),fuente='fixture',tiene_cotizacion=True,tiene_orden=False,numeros_cotizacion='fixture',numeros_orden='')])
            return frame.loc[frame.fecha_visita.ge(start)&frame.fecha_visita.lt(end)].copy()
    return Appointments,Attendance


def test_historical_publish_uses_boundary_competitor_and_preserves_valid_cache_on_failure(environment):
    db,actor=setup(environment);appointments,attendance=readers()
    result=refresh_autos(db,None,date(2026,11,1),date(2026,12,1),appointment_reader_factory=appointments,attendance_reader_factory=attendance)
    assert result['rows']==1 and result['appointment_range'][1]>date(2026,12,1)
    rows=EffectivenessService(db).read(actor,'autos',date(2026,11,1),date(2026,12,1))
    assert rows['available'] and len(rows['rows'])==1 and rows['rows'][0]['es_efectiva'] is False
    class FailedAttendance(attendance):
        def presences(self,*_):raise CollectorError('connection',True)
    with pytest.raises(CollectorError):refresh_autos(db,None,date(2026,11,1),date(2026,12,1),appointment_reader_factory=appointments,attendance_reader_factory=FailedAttendance)
    assert EffectivenessService(db).read(actor,'autos',date(2026,11,1),date(2026,12,1))==rows


def test_mapping_mutation_during_source_read_cannot_publish_old_attribution(environment):
    db,actor=setup(environment);appointments,attendance=readers()
    class ChangedAppointments(appointments):
        changed=False
        def read(self,*args):
            if not self.changed:
                with db.connect('config') as c:
                    c.execute("UPDATE source_mappings SET effective_to='2027-01-01' WHERE external_id='Source creator'");c.commit()
                self.changed=True
            return super().read(*args)
    with pytest.raises(AccessError,match='Mapeos'):
        refresh_autos(db,None,date(2026,11,1),date(2026,12,1),appointment_reader_factory=ChangedAppointments,attendance_reader_factory=attendance)
    assert EffectivenessService(db).read(actor,'autos',date(2026,11,1),date(2026,12,1))['available'] is False

def test_motos_historical_context_uses_sector14_and_separate_consistent_tidb_without_operational_writes(environment,tmp_path):
    from cgo_v2.historical import refresh_motos
    from cgo_v2.tidb_history import historical_reader
    from test_tidb_history import WindowSource
    from test_tidb import row,settings,factory
    db,identity,client,_=environment;headers=ready(client)
    agent=client.post(BASE+'/agents',headers=headers,json={'display_name':'Synthetic motos','primary_unit':'motos','effective_from':'2026-01-01'}).json()['id']
    workshop=client.post(BASE+'/workshops',headers=headers,json={'display_name':'Synthetic motos site','unit':'motos'}).json()['id']
    for external,entity in [('1',{'workshop_id':workshop}),('legacy-name:Original',{'agent_id':agent})]:
        assert client.post(BASE+'/mappings',headers=headers,json={'source':'tidb','external_id':external,'effective_from':'2026-01-01','reason':'Fixture',**entity}).status_code==201
    records=[row(10),row(20)]
    for record,day in zip(records,[date(2026,11,30),date(2026,12,1)]):
        record.update(scheduled_date=day,scheduled_time='09:00:00',created_date=date(2026,11,1),created_time=None,
            legacy_id_lg=record['id']+100,legacy_created_by_name='Original',service_level_1_snapshot='MEC Mantenimiento Preventivo')
    source=WindowSource(records)
    class Attendance:
        def __init__(self,connection):pass
        def presences(self,unit,start,end):
            assert unit=='motos'
            frame=pd.DataFrame([dict(presencia_id='p1',placa_normalizada='FIXTURE',fecha_visita=date(2026,12,1),fuente='fixture',tiene_cotizacion=False,tiene_orden=True,numeros_cotizacion='',numeros_orden='fixture')])
            return frame.loc[frame.fecha_visita.ge(start)&frame.fecha_visita.lt(end)].copy()
    result=refresh_motos(db,None,settings(tmp_path),date(2026,11,1),date(2026,12,1),
        reader_factory=lambda config,branches:historical_reader(config,branches,connection_factory=factory(source)),attendance_reader_factory=Attendance)
    assert result['rows']==1 and result['manual_review']==0 and source.rolled_back
    with db.connect('motos') as c:
        assert c.execute('SELECT count(*) FROM operational_snapshots').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM source_status').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM effectiveness_current').fetchone()[0]==1
