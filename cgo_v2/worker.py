"""Manual independent worker process. No browser collectors or service installation at import."""
from datetime import datetime,timedelta,time as day_time
import json
from pathlib import Path
import shutil
import threading

from .operational import AutosCache
from .scheduling import Worker,Job,LIMA,next_due,day_slots
from .settings import Retention,BackupRetention,Recovery,source_schedule,nonworking_holidays
from .tidb import MotosCollector,TiDBSettings,CollectorError


def operational_retention(databases,unit):
    with databases.connect("config") as connection:
        row = connection.execute("SELECT value_json FROM settings WHERE unit=? AND name='retention'",(unit,)).fetchone()
    return Retention.model_validate(json.loads(row[0]) if row else {}).operational_days


def backup_retention(databases):
    with databases.connect("config") as config:
        row = config.execute("SELECT value_json FROM settings WHERE unit='shared' AND name='backup_retention'").fetchone()
    return BackupRetention.model_validate(json.loads(row[0]) if row else {}).retention_days


def daily_due(now,hour=2):
    local = now.astimezone(LIMA)
    point = datetime.combine(local.date(),day_time(hour),LIMA)
    return point if point>local else point+timedelta(days=1)


def backup_daily(databases,now,retention_days=7):
    if not 1<=retention_days<=365:
        raise ValueError("Invalid backup retention")
    base = databases.backup_root.resolve()
    name = "daily-"+now.astimezone(LIMA).strftime("%Y-%m-%d")
    destination = base / name
    # A completed same-day backup is idempotent; partial backups require host review.
    if not (destination / "manifest.json").exists():
        databases.backup(destination)
    elif json.loads((destination/'manifest.json').read_text(encoding='utf-8')).get('instance_id')!=databases.instance_id:
        raise RuntimeError('Backup instance ownership mismatch')
    cutoff = now.astimezone(LIMA).date()-timedelta(days=retention_days-1)
    for candidate in base.glob("daily-????-??-??"):
        resolved = candidate.resolve()
        if not resolved.is_relative_to(base) or resolved.parent!=base or candidate.is_symlink():
            raise RuntimeError("Unexpected backup retention target")
        try:
            day = datetime.strptime(candidate.name,"daily-%Y-%m-%d").date()
        except ValueError:
            continue
        if day<cutoff and (candidate / "manifest.json").is_file():
            # Only own verified complete daily sets; never pre-restore/migration checkpoints.
            manifest = json.loads((candidate / "manifest.json").read_text(encoding="utf-8"))
            names = {p.name for p in candidate.iterdir()}
            if manifest.get("format")==1 and manifest.get('instance_id')==databases.instance_id and names=={"config.db","autos.db","motos.db","manifest.json"}:
                shutil.rmtree(resolved)


def make_worker(databases,credentials=None,push_config=None,clock=lambda:datetime.now(LIMA),databricks_config=None,browser_collectors=False):
    worker = Worker(databases,clock=clock)
    now = clock()
    if browser_collectors:
        from .browser_collectors import collect
        for source,unit in (('clearmechanic','autos'),('cloudtalk','autos'),('cloudtalk','motos')):
            schedule_name='cloudtalk_schedule' if source=='cloudtalk' else 'appointment_schedule'
            def browser_collect(source=source,unit=unit,schedule_name=schedule_name):
                current=clock().astimezone(LIMA);schedule=source_schedule(databases,unit,schedule_name)
                slots=day_slots(current.date(),schedule)
                if not slots or current<slots[0] or current>=datetime.combine(current.date(),day_time.fromisoformat(schedule['saturday' if current.weekday()==5 else 'weekdays']['end']),LIMA):return False
                return collect(databases,source,unit,clock=clock)
            worker.add(Job(source+'_'+unit,unit,browser_collect,next_due(now,source_schedule(databases,unit,schedule_name)),
                lambda current,unit=unit,schedule_name=schedule_name:next_due(current,source_schedule(databases,unit,schedule_name),inclusive=False),configurable_recovery=True))
    if databricks_config:
        from .historical_jobs import HistoricalRunner
        history=HistoricalRunner(databases,databricks_config,credentials,clock=clock)
        worker.closers.append(history.close)
        for unit in ('autos','motos'):
            for kind in ('current','previous','initialize'):
                worker.add(Job('history_'+unit+'_'+kind,unit,lambda unit=unit,kind=kind:history.run(unit,kind),now,
                    lambda current:current+timedelta(minutes=1),configurable_recovery=True))
    worker.add(Job("daily_backup","autos",lambda:backup_daily(databases,clock(),backup_retention(databases)),daily_due(now),daily_due,retries=0))

    def cleanup():
        AutosCache(databases).cleanup(clock().astimezone(LIMA).date(),operational_retention(databases,"autos"))
        from .cloudtalk import CloudTalkCache
        for unit in ("autos","motos"):
            CloudTalkCache(databases).cleanup(unit,clock().astimezone(LIMA).date(),operational_retention(databases,unit))
        motos_days = operational_retention(databases,"motos")
        with databases.connect("motos") as connection:
            connection.execute("BEGIN IMMEDIATE")
            dates = [r[0] for r in connection.execute("SELECT DISTINCT business_date FROM operational_snapshots WHERE source='tidb' ORDER BY business_date DESC LIMIT 2")]
            if dates:
                cutoff = (clock().astimezone(LIMA).date()-timedelta(days=motos_days-1)).isoformat()
                placeholders = ",".join("?" for _ in dates)
                connection.execute(f"DELETE FROM operational_snapshots WHERE source='tidb' AND business_date<? AND business_date NOT IN ({placeholders})",(cutoff,*dates))
                connection.execute("DELETE FROM appointment_events WHERE source='tidb' AND observed_at NOT IN (SELECT observed_at FROM operational_snapshots WHERE source='tidb')")
            connection.commit()
    worker.add(Job("operational_retention","autos",cleanup,now,lambda current:current+timedelta(hours=1),retries=0))
    for unit in ("autos","motos"):
        def reconcile(unit=unit):
            from .commission_reconciliation import reconcile_month
            with databases.connect("config") as config:
                periods = config.execute("SELECT DISTINCT agent_id,month FROM monthly_targets WHERE unit=? AND month>='2026-11' ORDER BY month,agent_id",(unit,)).fetchall()
            for agent,month in periods:
                reconcile_month(databases,unit,agent,month,clock=lambda:clock().timestamp())
        worker.add(Job("commission_reconciliation_"+unit,unit,reconcile,now,lambda current:current+timedelta(minutes=1),retries=0))
    from .notifications import NotificationService
    notifications = NotificationService(databases,clock=clock)
    def summary_queue():
        from .motos_operational import MotosCache
        day = clock().astimezone(LIMA).date()
        notifications.queue_summary("autos",AutosCache(databases).latest()["summary"],holidays=nonworking_holidays(databases,"autos",day))
        notifications.queue_summary("motos",MotosCache(databases).latest()["summary"],holidays=nonworking_holidays(databases,"motos",day))
        for unit in ("autos","motos"):
            with databases.connect(unit) as connection:
                alerts = connection.execute("SELECT source,occurred_at FROM integration_alerts WHERE resolved_at IS NULL").fetchall()
            for source,occurred in alerts:
                notifications.queue_technical(unit,source+":"+occurred)
    worker.add(Job("notification_queue","autos",summary_queue,now,lambda current:current+timedelta(minutes=1),retries=0))
    if push_config:
        for unit in ("autos","motos"):
            def dispatch(unit=unit):
                from .push_delivery import PushSettings,PushSender
                try:
                    sender = PushSender(PushSettings.from_file(push_config))
                except Exception:
                    raise CollectorError("push_configuration") from None
                with databases.connect("config") as config:
                    row = config.execute("SELECT value_json FROM settings WHERE unit=? AND name='recovery'",(unit,)).fetchone()
                recovery = Recovery.model_validate(json.loads(row[0]) if row else {})
                delivery = NotificationService(databases,clock=clock,retries=recovery.retries,delay_seconds=recovery.delay_seconds)
                result = delivery.deliver(unit,sender)
                if result["failed"]: raise CollectorError("push_delivery_failed")
            worker.add(Job("push_delivery_"+unit,unit,dispatch,now,lambda current:current+timedelta(minutes=1),retries=0))
    if credentials:
        settings = TiDBSettings.from_file(Path(credentials))
        def collect():
            current = clock().astimezone(LIMA)
            schedule = source_schedule(databases,"motos")
            slots = day_slots(current.date(),schedule)
            if not slots or current<slots[0] or current>=datetime.combine(current.date(),day_time.fromisoformat(schedule["saturday" if current.weekday()==5 else "weekdays"]["end"]),LIMA):
                return False
            with databases.connect("config") as connection:
                identifiers = [r[0] for r in connection.execute("SELECT m.external_id FROM source_mappings m JOIN workshops w ON w.id=m.workshop_id WHERE m.source='tidb' AND w.unit='motos' AND w.active=1 AND m.effective_from<=? AND (m.effective_to IS NULL OR m.effective_to>?)",(current.date().isoformat(),current.date().isoformat()))]
            if not identifiers or any(not value.isdigit() for value in identifiers):
                raise CollectorError("workshop_mapping_required")
            MotosCollector(databases,settings).collect_operational(sorted({int(v) for v in identifiers}),current)
        schedule = source_schedule(databases,"motos")
        worker.add(Job("motos_appointments","motos",collect,next_due(now,schedule),lambda current:next_due(current,source_schedule(databases,"motos"),inclusive=False),configurable_recovery=True))
    return worker


def run(databases,credentials=None,push_config=None,databricks_config=None,browser_collectors=False):
    worker = make_worker(databases,credentials,push_config,databricks_config=databricks_config,browser_collectors=browser_collectors)
    stop = threading.Event()
    try:
        while not stop.is_set():
            worker.tick()
            stop.wait(1)
    except KeyboardInterrupt:
        stop.set()
    finally:
        worker.close()
