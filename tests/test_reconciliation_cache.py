"""Successive source partitions must retain authority and global one-to-one claims."""
from datetime import date
import json
import pytest

from test_effectiveness import database_set,fixtures
from test_api import environment
from cgo_v2.effectiveness import EffectivenessService,coverage_state
from cgo_v2.permissions import Principal
from cgo_v2.auth import AccessError
from cgo_v2.reconciliation_cache import mature

JAN=(date(2026,1,1),date(2026,2,1))
FEB=(date(2026,2,1),date(2026,3,1))
ADMIN=Principal(1,'superadmin',frozenset())


def refresh(service,a,p,period=JAN,**kwargs):
    return service.refresh('autos',a,p,*period,context_complete=True,input_version='fixture',**kwargs)


def test_day8_lima_boundary():
    payload=json.dumps({'fecha_cita':'2026-01-31T00:00:00'})
    assert not mature(payload,'2026-02-08T04:59:59+00:00')
    assert mature(payload,'2026-02-08T05:00:00+00:00')
    assert mature(payload,'2026-02-08T00:00:00-05:00')
    with pytest.raises(ValueError):mature(payload,'2026-02-08T00:00:00')


def test_changed_boundary_node_invalidates_prior_period_and_blocks_stale_override(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    refresh(service,a,p)
    changed=a.iloc[1:].copy();changed.loc[:,'placa_normalizada']='OTHER'
    refresh(service,changed,p,FEB,source_appointments=changed,source_presences=p,
        source_ranges=(('2026-01-25','2026-03-05'),('2026-01-25','2026-03-08')))
    with db.connect('autos') as c:
        assert not coverage_state(c,*JAN)['available']
        assert coverage_state(c,*FEB)['available']
        assert c.execute("SELECT count(*) FROM effectiveness_current WHERE appointment_id='a'").fetchone()[0]==0
    with pytest.raises(AccessError):service.override(ADMIN,'autos','p','a','Cannot use stale source context')
    assert service.alerts(ADMIN,'autos')['stale_periods']


def test_new_claim_clears_old_outside_graph_without_zero_and_invalidates_coverage(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    # A prior January-only graph credited January. A newly discovered February N1 wins.
    refresh(service,a.iloc[:1],p)
    refresh(service,a.iloc[1:],p,FEB)
    with db.connect('autos') as c:
        rows=[json.loads(r[0]) for r in c.execute('SELECT payload_json FROM effectiveness_current')]
        assert sum(r.get('presencia_id')=='p' for r in rows)==1
        prior=next(r for r in rows if r['id_cita']=='a')
        assert prior['es_efectiva'] is None and prior['pending_reconciliation']
        assert not coverage_state(c,*JAN)['available']


def test_old_period_manual_context_remains_usable_after_independent_refresh(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    refresh(service,a,p,observed_at='2026-02-02T12:00:00Z')
    separate=a.iloc[1:].copy();separate.loc[:,'id_cita']='c';separate.loc[:,'placa_normalizada']='OTHER'
    separate.loc[:,'fecha_cita']='2026-03-02';separate.loc[:,'fecha_hora_cita_lima']='2026-03-02T10:00:00'
    refresh(service,separate,p.iloc[:0],(date(2026,3,1),date(2026,4,1)),observed_at='2026-03-03T12:00:00Z')
    service.override(ADMIN,'autos','p','a','Review old period explicitly')
    with db.connect('autos') as c:
        assert c.execute('SELECT observed_at FROM effectiveness_contexts WHERE report_start=?',(JAN[0].isoformat(),)).fetchone()[0]=='2026-02-02T12:00:00Z'
        assert json.loads(c.execute("SELECT payload_json FROM effectiveness_current WHERE appointment_id='a'").fetchone()[0])['es_efectiva']


def test_alert_initial_backfill_idempotence_ack_and_unit_permissions(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    refresh(service,a,p,observed_at='2026-02-08T05:00:00Z')
    assert not service.alerts(ADMIN,'autos')['changes']
    a.loc[0,'motivos']='Diagnóstico'
    refresh(service,a,p,observed_at='2026-02-08T05:00:00Z')
    alerts=service.alerts(ADMIN,'autos')['changes'];assert len(alerts)==1
    refresh(service,a,p,observed_at='2026-02-08T05:00:00Z')
    assert len(service.alerts(ADMIN,'autos')['changes'])==1
    for actor in (Principal(2,'viewer',frozenset({'autos'}),1),Principal(3,'supervisor',frozenset({'motos'}))):
        with pytest.raises(AccessError):service.alerts(actor,'autos')
        with pytest.raises(AccessError):service.acknowledge(actor,'autos',alerts[0]['id'],'Forbidden')
    service.acknowledge(ADMIN,'autos',alerts[0]['id'],'Reviewed source change; no financial approval')
    assert not service.alerts(ADMIN,'autos')['changes']
    with pytest.raises(AccessError):service.acknowledge(ADMIN,'autos',alerts[0]['id'],'Duplicate')


def test_schema11_context_backfill_preserves_latest_and_invalidates_unrecoverable_old(tmp_path):
    from test_migrations import remove_schema12
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    refresh(service,a,p);refresh(service,a,p,FEB)
    for name in ('config','autos','motos'):
        with db.connect(name) as c:
            if name!='config':remove_schema12(c)
            c.execute('PRAGMA user_version=11');c.commit()
    db.initialize()
    with db.connect('autos') as c:
        assert coverage_state(c,*FEB)['available']
        assert not coverage_state(c,*JAN)['available']
        assert c.execute('SELECT count(*) FROM effectiveness_contexts').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM effectiveness_current').fetchone()[0]==2
    assert len(list((tmp_path/'backups').glob('pre-migration-*')))==1


def test_new_boundary_appointment_invalidates_previously_empty_neighbor_period(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    refresh(service,a.iloc[:0],p.iloc[:0],FEB)
    assert service.read(ADMIN,'autos',*FEB)['available']
    refresh(service,a,p,JAN)
    assert not service.read(ADMIN,'autos',*FEB)['available']


def test_alert_api_authentication_and_acknowledgement(environment):
    from test_api import ready,BASE
    db,identity,client,_=environment;headers=ready(client)
    a,p=fixtures();service=EffectivenessService(db)
    refresh(service,a,p)
    a.loc[0,'motivos']='Diagnóstico';refresh(service,a,p)
    path=BASE+'/units/autos/effectiveness/alerts'
    assert client.get(path).status_code==401
    response=client.get(path,headers=headers);assert response.status_code==200
    alert=response.json()['changes'][0]['id']
    assert client.post(f'{path}/{alert}/acknowledge',headers=headers,json={'reason':'Explicit reviewed change'}).status_code==204
    assert client.get(path,headers=headers).json()['changes']==[]
