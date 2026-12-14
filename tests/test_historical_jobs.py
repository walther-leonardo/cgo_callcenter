from contextlib import contextmanager
from datetime import date,datetime
import json
import pytest

from test_effectiveness import database_set
from cgo_v2 import historical_jobs as jobs
from cgo_v2.effectiveness import mapping_version
from cgo_v2.settings import HistoricalSchedule,validate_setting
from cgo_v2.tidb import CollectorError
from cgo_v2.auth import AccessError
from cgo_v2.scheduling import LIMA


def runner(tmp_path,**kwargs):
    db=database_set(tmp_path)
    config=tmp_path/'endpoints.env'
    config.write_text('DATABRICKS_SERVER_HOSTNAME=synthetic.example.com\nDATABRICKS_HTTP_PATH=/sql/fixture\n')
    return db,jobs.HistoricalRunner(db,config,**kwargs)


def enable(db):
    with db.connect('config') as c:
        c.execute("INSERT INTO settings(unit,name,value_json,updated_at) VALUES ('autos','historical_schedule',?,'fixture')",(json.dumps({'enabled':True}),));c.commit()


def evidence(db,first,last,stamp):
    version=json.dumps({'mapping_version':mapping_version(db,'autos')})
    with db.connect('autos') as c:
        c.execute('INSERT OR REPLACE INTO effectiveness_reconciliations VALUES (?,?,?,?,NULL)',(first,last,stamp,version));c.commit()


def test_config_requires_two_distinct_times_and_valid_initial_month():
    for value in ({'current_times':['12:00']},{'current_times':['12:00','12:00']},{'previous_time':'3:00'},
        {'start_date':'2026-01-02'},{'start_date':'2025-12-01'}):
        with pytest.raises(AccessError):validate_setting('historical_schedule',value)
    assert validate_setting('historical_schedule',{})['enabled'] is False


def test_disabled_and_missing_mappings_never_open_oauth(tmp_path):
    @contextmanager
    def forbidden(settings):raise AssertionError('Unexpected OAuth');yield
    db,history=runner(tmp_path,connection_factory=forbidden)
    assert history.run('autos','current') is False
    enable(db)
    with pytest.raises(CollectorError,match='historical_workshop_mapping_required'):history.run('autos','current')
    history.close()


def test_daily_slot_catchup_and_initialization_skip_verified_months(tmp_path):
    db,history=runner(tmp_path)
    now=datetime(2026,12,13,13,tzinfo=LIMA);settings=HistoricalSchedule(enabled=True)
    assert history.select_period('autos','current',now,settings)==(date(2026,12,1),date(2027,1,1))
    evidence(db,'2026-12-01','2027-01-01','2026-12-13T12:01:00-05:00')
    assert history.select_period('autos','current',now,settings) is None
    assert history.select_period('autos','current',now.replace(hour=19,minute=1),settings)
    evidence(db,'2026-11-01','2026-12-01','2026-12-13T03:01:00-05:00')
    assert history.select_period('autos','previous',now,settings) is None
    assert history.select_period('autos','initialize',now,settings)==(date(2026,1,1),date(2026,2,1))
    evidence(db,'2026-01-01','2026-02-01','2026-02-07T10:00:00-05:00')
    assert history.select_period('autos','initialize',now,settings)[0]==date(2026,1,1)
    evidence(db,'2026-01-01','2026-02-01','2026-02-08T00:00:00-05:00')
    assert history.select_period('autos','initialize',now,settings)[0]==date(2026,2,1)


def test_reuses_one_connection_and_closes_once_without_source_overlap(tmp_path,monkeypatch):
    events=[];connection=object()
    @contextmanager
    def factory(settings):
        events.append('open')
        try:yield connection
        finally:events.append('close')
    db,history=runner(tmp_path,connection_factory=factory)
    enable(db)
    monkeypatch.setattr(jobs,'prepare_autos',lambda *_:'prepared')
    def refresh(db,received,*period,prepared):
        assert received is connection and prepared=='prepared';events.append(period);return {'rows':0}
    monkeypatch.setattr(jobs,'refresh_autos',refresh)
    history.run('autos','current');history.run('autos','previous')
    assert events[0]=='open' and events.count('open')==1 and len(events)==3
    history.close();history.close()
    assert events.count('close')==1


def test_auth_failure_does_not_launch_repeated_signins(tmp_path,monkeypatch):
    attempts=[]
    @contextmanager
    def factory(settings):
        attempts.append(1);raise CollectorError('databricks_authentication');yield
    db,history=runner(tmp_path,connection_factory=factory);enable(db)
    monkeypatch.setattr(jobs,'prepare_autos',lambda *_:'prepared')
    for _ in range(2):
        with pytest.raises(CollectorError,match='databricks_authentication'):history.run('autos','current')
    assert attempts==[1]
    history.close()
