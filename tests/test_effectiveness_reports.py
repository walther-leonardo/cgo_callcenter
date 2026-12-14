from datetime import date
import json
import pytest

from test_effectiveness import database_set,fixtures
from test_api import environment,ready,BASE
from cgo_v2.effectiveness import EffectivenessService
from cgo_v2.permissions import Principal
from cgo_v2.auth import AccessError
from efectividad_reportes import construir_scorecard_mensual

ADMIN=Principal(1,'superadmin',frozenset())


def test_monthly_counts_match_legacy_and_unscanned_months_stay_empty(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    service.refresh('autos',a,p,date(2026,1,1),date(2026,3,1),context_complete=True,input_version='fixture')
    report=service.scorecards(ADMIN,'autos',2026,2)
    import pandas as pd
    detail=pd.DataFrame(service.read(ADMIN,'autos',date(2026,1,1),date(2026,3,1))['rows'])
    legacy=construir_scorecard_mensual(detail,2026,'V2',{})
    for row in report['monthly']['rows']:
        if row[0]=='Meta' or row[0]=='% cumplimiento de meta':continue
        assert row[1:3]==legacy.loc[row[0]].iloc[:2].tolist()
        assert row[3:] == [None]*10
    assert report['daily']['columns'][0]=='01-dom'
    assert all(row[1] is None for row in report['daily']['rows'])
    assert report['target_pending']


def test_viewer_is_forced_own_and_cannot_access_candidates(tmp_path):
    db=database_set(tmp_path);service=EffectivenessService(db);a,p=fixtures()
    a.loc[1,'agent_id']=None
    service.refresh('autos',a,p,date(2026,1,1),date(2026,3,1),context_complete=True,input_version='fixture')
    viewer=Principal(2,'viewer',frozenset({'autos'}),1)
    report=service.scorecards(viewer,'autos',2026,1)
    assert all(row['credited_agent_id']==1 for row in report['detail'])
    with pytest.raises(AccessError):service.scorecards(viewer,'autos',2026,1,2)
    with pytest.raises(AccessError):service.candidates(viewer,'autos','a')
    candidates=service.candidates(ADMIN,'autos','a')
    assert candidates['candidates'][0]['presencia_id']=='p'
    assert candidates['appointment']['fecha_creacion_lima']=='2026-01-20T00:00:00.000'


def test_scorecard_api_version_and_filter_validation(environment):
    db,identity,client,_=environment;headers=ready(client)
    a,p=fixtures();service=EffectivenessService(db)
    service.refresh('autos',a,p,date(2026,1,1),date(2026,3,1),context_complete=True,input_version='fixture')
    path=BASE+'/units/autos/effectiveness'
    first=client.get(path+'/version?year=2026',headers=headers).json()
    assert client.get(path+'/scorecards?year=2026&month=2',headers=headers).status_code==200
    assert client.get(path+'/scorecards?year=2026&month=2&services=INVENTED',headers=headers).status_code==422
    assert client.get(path+'/version?year=2026',headers=headers).json()==first
    with db.connect('autos') as c:
        c.execute("UPDATE effectiveness_reconciliations SET invalidated_at='fixture'");c.commit()
    assert client.get(path+'/version?year=2026',headers=headers).json()!=first


def test_general_target_keeps_service_filters_and_requires_all_explicit_team_parameters(environment):
    from test_commission_reconciliation import configure,refresh
    from cgo_v2.targets import TargetService
    db,identity,agent,actor,targets,commissions=configure(environment)
    with db.connect('config') as c:
        c.execute("INSERT INTO agents(id,display_name,primary_unit) VALUES (99,'Second synthetic','autos')")
        c.execute("INSERT INTO agent_authorized_units VALUES (99,'autos')")
        c.execute("INSERT INTO agent_assignments VALUES (99,'2026-01-01','autos',?,'Synthetic dated assignment')",(actor.user_id,));c.commit()
    refresh(db,agent)
    service=EffectivenessService(db)
    assert service.scorecards(actor,'autos',2026,11)['target_pending']
    targets.set_target(actor,'autos',99,'2026-11','4','Explicit second synthetic target')
    report=service.scorecards(actor,'autos',2026,11,services=['Preventivo'])
    assert report['original_target']==report['adjusted_target']=='6'
    assert next(row for row in report['monthly']['rows'] if row[0]=='Meta')[11]=='6'
    assert next(row for row in report['monthly']['rows'] if row[0]=='cita efectiva')[11]==1
    daily=next(row for row in report['daily']['rows'] if row[0]=='Meta')
    assert all(value is None or (isinstance(value,str) and len(value.rsplit('.',1)[1])==1) for value in daily[1:])
