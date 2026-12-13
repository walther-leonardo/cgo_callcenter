from datetime import datetime,timedelta
import threading
from cgo_v2.scheduling import Worker,Job,LIMA,next_due,freshness
from cgo_v2.storage import DatabaseSet
from cgo_v2.tidb import CollectorError


def test_lima_windows_boundaries_weekend_and_holiday():
    assert next_due(datetime(2026,12,14,16,59,tzinfo=LIMA)).strftime("%H:%M")=="17:00"
    assert next_due(datetime(2026,12,14,17,1,tzinfo=LIMA)).strftime("%H:%M")=="17:03"
    assert next_due(datetime(2026,12,12,13,tzinfo=LIMA))==datetime(2026,12,14,8,tzinfo=LIMA)
    assert next_due(datetime(2026,12,14,8,tzinfo=LIMA),holidays={"2026-12-14"})==datetime(2026,12,15,8,tzinfo=LIMA)
    assert freshness(datetime(2026,12,14,8,1,tzinfo=LIMA),None)=="sin_datos"
    assert freshness(datetime(2026,12,13,12,tzinfo=LIMA),"2026-12-12T08:00:00-05:00")=="fuera_de_horario"
    assert freshness(datetime(2026,12,14,8,6,tzinfo=LIMA),"2026-12-14T08:00:30-05:00")=="desactualizado"


def test_bounded_retries_isolated_sources_alert_dedup_and_recovery(tmp_path):
    db = DatabaseSet(tmp_path / "instance"); db.initialize()
    now = [datetime(2026,12,14,8,tzinfo=LIMA)]
    calls = {"bad":0,"good":0}; delays = []
    def bad():
        calls["bad"]+=1
        raise CollectorError("connection",True)
    def good(): calls["good"]+=1
    worker = Worker(db,clock=lambda:now[0],sleep=delays.append)
    following = lambda current:current+timedelta(minutes=5)
    worker.add(Job("bad","autos",bad,now[0],following))
    worker.add(Job("good","motos",good,now[0],following))
    worker.tick(wait=True)
    assert calls=={"bad":4,"good":1} and delays==[5,5,5]
    with db.connect("autos") as c:
        alert_time = c.execute("SELECT occurred_at FROM integration_alerts").fetchone()[0]
        assert c.execute("SELECT last_success_at FROM job_status").fetchone()[0] is None
    now[0]+=timedelta(minutes=5)
    worker.tick(wait=True)
    with db.connect("autos") as c:
        assert c.execute("SELECT occurred_at FROM integration_alerts").fetchone()[0]==alert_time
    worker.jobs["bad"].callback = lambda:None
    now[0]+=timedelta(minutes=5)
    worker.tick(wait=True)
    with db.connect("autos") as c:
        assert c.execute("SELECT resolved_at FROM integration_alerts").fetchone()[0] is not None
    worker.close()


def test_authentication_failure_has_no_retry_and_jobs_do_not_overlap(tmp_path):
    db = DatabaseSet(tmp_path / "instance"); db.initialize()
    now = datetime(2026,12,14,8,tzinfo=LIMA)
    started,release = threading.Event(),threading.Event()
    calls = []
    def slow():
        calls.append(1); started.set(); assert release.wait(3)
        raise CollectorError("authentication_or_grants",False)
    worker = Worker(db,clock=lambda:now,sleep=lambda seconds:(_ for _ in ()).throw(AssertionError("Unexpected retry")))
    worker.add(Job("slow","autos",slow,now,lambda current:current+timedelta(minutes=5)))
    futures = worker.tick(); assert started.wait(3)
    assert worker.tick()==[]
    release.set()
    for future in futures: future.result()
    assert len(calls)==1
    worker.close()


def test_daily_backup_retention_preserves_recovery_checkpoints(tmp_path):
    from cgo_v2.worker import backup_daily
    db = DatabaseSet(tmp_path / "instance"); db.initialize()
    db.backup(tmp_path / "backups" / "pre-migration-keep")
    backup_daily(db,datetime(2026,12,1,2,tzinfo=LIMA))
    backup_daily(db,datetime(2026,12,9,2,tzinfo=LIMA))
    backup_daily(db,datetime(2026,12,9,2,tzinfo=LIMA))
    assert not (tmp_path / "backups" / "daily-2026-12-01").exists()
    assert (tmp_path / "backups" / "daily-2026-12-09" / "manifest.json").exists()
    assert (tmp_path / "backups" / "pre-migration-keep").exists()

def test_recovery_settings_reload_each_source_run_and_skips_do_not_claim_success(tmp_path):
    import json
    db = DatabaseSet(tmp_path / "instance");db.initialize()
    now = [datetime(2026,12,14,8,tzinfo=LIMA)]
    calls,delays = [],[]
    def fail(): calls.append(1);raise CollectorError("connection",True)
    worker=Worker(db,clock=lambda:now[0],sleep=delays.append)
    worker.add(Job("source","autos",fail,now[0],lambda current:current+timedelta(minutes=5),configurable_recovery=True))
    with db.connect("config") as c:
        c.execute("INSERT INTO settings(unit,name,value_json,updated_at) VALUES ('autos','recovery',?,'fixture')",(json.dumps({"retries":1,"delay_seconds":2}),));c.commit()
    worker.tick(wait=True)
    assert len(calls)==2 and delays==[2]
    worker.jobs["source"].callback=lambda:False
    now[0]+=timedelta(minutes=5);worker.tick(wait=True)
    with db.connect("autos") as c:
        assert c.execute("SELECT state,last_success_at FROM job_status WHERE source='source'").fetchone()==("skipped",None)
    worker.close()
