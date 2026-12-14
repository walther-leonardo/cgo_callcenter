from datetime import date
import json
import pandas as pd
import pytest

from cgo_v2.storage import DatabaseSet
from cgo_v2.source_normalization import MasterSnapshot,normalize_motos_appointments
from cgo_v2.effectiveness import EffectivenessService
from cgo_v2.permissions import Principal
from efectividad_reportes import obtener_tipo_servicio
from test_tidb import row


def setup(tmp_path):
    db=DatabaseSet(tmp_path/'instance');db.initialize()
    with db.connect('config') as c:
        c.execute("INSERT INTO agents(id,display_name,primary_unit) VALUES (42,'Fixture','motos')")
        c.execute("INSERT INTO agent_authorized_units VALUES (42,'motos')");c.commit()
    masters=MasterSnapshot((('tidb','1',None,10,'2026-01-01',None),('tidb','legacy-name:Original creator',42,None,'2026-01-01',None),('tidb','1',99,None,'2026-01-01',None)),{10:'motos'},{42:{'motos'},99:{'motos'}})
    records=[row(10),row(20)]
    for record in records:
        record.update(legacy_id_lg=record['id']+100,legacy_created_by_name='Original creator',created_by_user_id=1,
            service_level_1_snapshot='MEC Mantenimiento Preventivo',service_level_2_snapshot='MEC Paquete Mant. Preventivo',
            scheduled_time='10:00:00',created_time=None,created_date=date(2026,12,1))
    presence=pd.DataFrame([dict(presencia_id='p1',placa_normalizada='FIXTURE',fecha_visita='2026-12-12',fuente='fixture',tiene_cotizacion=True,tiene_orden=False,numeros_cotizacion='Q',numeros_orden='')])
    return db,masters,records,presence


@pytest.mark.parametrize('same_day',[False,True])
def test_date_only_priority_preserves_unknown_time_and_flags_only_unresolved_within_day(tmp_path,same_day):
    db,masters,records,presence=setup(tmp_path)
    records[0]['created_date']=date(2026,12,1) if same_day else date(2026,12,2)
    citas=normalize_motos_appointments(records,masters)
    assert citas.agent_id.tolist()==[42,42] # Never credit the import/system user.
    assert citas.fecha_creacion_lima.isna().all() and not citas.creation_time_known.any()
    service=EffectivenessService(db)
    service.refresh('motos',citas,presence,date(2026,12,1),date(2027,1,1),context_complete=True,input_version='fixture')
    actor=Principal(1,'superadmin',frozenset())
    rows=service.read(actor,'motos',date(2026,12,1),date(2027,1,1))['rows']
    effective=next(r for r in rows if r['es_efectiva'])
    assert effective['id_cita']==('10' if same_day else '20')
    assert effective['creation_precision_review'] is same_day and effective['requiere_revision_manual'] is same_day
    assert effective['creation_time_known'] is False
    with db.connect('motos') as c:
        stored=json.loads(c.execute('SELECT appointments_json FROM effectiveness_state').fetchone()[0])
        assert all(r['fecha_creacion_lima'] is None for r in stored)
    if same_day:
        service.override(actor,'motos','p1','20','Owner-authorized review of unknown creation time')
        resolved=next(r for r in service.read(actor,'motos',date(2026,12,1),date(2027,1,1))['rows'] if r['es_efectiva'])
        assert resolved['id_cita']=='20' and resolved['creation_precision_review'] is False and resolved['requiere_revision_manual'] is False


def test_earlier_matching_priority_resolves_before_creation_precision_and_d83_service_unchanged(tmp_path):
    db,masters,records,presence=setup(tmp_path)
    records[0]['scheduled_time']='09:00:00'
    citas=normalize_motos_appointments(records,masters)
    service=EffectivenessService(db)
    result=service.refresh('motos',citas,presence,date(2026,12,1),date(2027,1,1),context_complete=True,input_version='fixture')
    assert result['manual_review']==0
    records[0].update(service_level_1_snapshot='MEC Reparaciones Generales',service_level_2_snapshot='MEC Reparaciones Generales')
    assert obtener_tipo_servicio(normalize_motos_appointments(records,masters).iloc[0].motivos)=='INDETERMINADO'

def test_missing_time_does_not_force_review_when_it_cannot_beat_a_known_midnight_and_smaller_id(tmp_path):
    db,masters,records,presence=setup(tmp_path)
    records[0]['created_time']='00:00:00'
    citas=normalize_motos_appointments(records,masters)
    result=EffectivenessService(db).refresh('motos',citas,presence,date(2026,12,1),date(2027,1,1),context_complete=True,input_version='fixture')
    assert result['manual_review']==0
