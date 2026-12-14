"""Schedule calculations and independent bounded-retry jobs. No remote process controls."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime,timedelta,time as day_time
import threading
import time
from zoneinfo import ZoneInfo

from .locking import instance_lock
from .settings import AppointmentSchedule

LIMA = ZoneInfo("America/Lima")


def day_slots(day,settings,holidays=frozenset()):
    if day.isoformat() in holidays or day.weekday()==6:
        return []
    window = settings["saturday"] if day.weekday()==5 else settings["weekdays"]
    start = datetime.combine(day,day_time.fromisoformat(window["start"]),LIMA)
    intensive = datetime.combine(day,day_time.fromisoformat(window["intensive"]),LIMA)
    end = datetime.combine(day,day_time.fromisoformat(window["end"]),LIMA)
    slots = []
    while start<intensive:
        slots.append(start); start += timedelta(minutes=settings["normal_minutes"])
    while intensive<end:
        slots.append(intensive); intensive += timedelta(minutes=settings["intensive_minutes"])
    return slots


def next_due(now,settings=None,holidays=frozenset(),inclusive=True):
    settings = settings or AppointmentSchedule().model_dump()
    now = now.astimezone(LIMA)
    for offset in range(370):
        for slot in day_slots((now+timedelta(days=offset)).date(),settings,holidays):
            if slot>=now if inclusive else slot>now:
                return slot
    raise ValueError("No enabled schedule within a year")


def freshness(now,last_success,settings=None,holidays=frozenset()):
    if not last_success:
        return "sin_datos"
    settings = settings or AppointmentSchedule().model_dump()
    now = now.astimezone(LIMA)
    slots = day_slots(now.date(),settings,holidays)
    if not slots:
        return "fuera_de_horario"
    window = settings["saturday"] if now.weekday()==5 else settings["weekdays"]
    end = datetime.combine(now.date(),day_time.fromisoformat(window["end"]),LIMA)
    if now<slots[0] or now>=end:
        return "fuera_de_horario"
    expected = max(slot for slot in slots if slot<=now)
    success = datetime.fromisoformat(last_success).astimezone(LIMA)
    return "actualizado" if success>=expected else "desactualizado"


@dataclass
class Job:
    name: str
    unit: str
    callback: object
    due: datetime
    following: object
    retries: int = 3
    delay_seconds: float = 5
    configurable_recovery: bool = False


class Worker:
    def __init__(self,databases,clock=lambda:datetime.now(LIMA),sleep=time.sleep):
        self.databases,self.clock,self.sleep = databases,clock,sleep
        self.pool = ThreadPoolExecutor(max_workers=4,thread_name_prefix="cgo-source")
        self.jobs,self.running = {},set()
        self.closers=[]
        self.guard = threading.Lock()

    def add(self,job):
        if job.unit not in {"autos","motos"} or not job.name.replace("_","").isalnum() or not 0<=job.retries<=10 or not 0<=job.delay_seconds<=3600:
            raise ValueError("Invalid bounded job configuration")
        if job.name in self.jobs:
            raise ValueError("Duplicate job")
        self.jobs[job.name] = job

    def tick(self,wait=False):
        futures = []
        now = self.clock()
        with self.guard:
            for job in self.jobs.values():
                if job.due<=now and job.name not in self.running:
                    self.running.add(job.name)
                    futures.append(self.pool.submit(self._run,job))
        if wait:
            for future in futures: future.result()
        return futures

    def _save(self,job,state,code=None,retries=0):
        now = self.clock().isoformat()
        with self.databases.connect(job.unit) as connection:
            connection.execute("INSERT INTO job_status(source,state,last_attempt_at,last_success_at,next_scheduled_at,error_code,retries) VALUES (?,?,?,?,?,?,?) ON CONFLICT(source) DO UPDATE SET state=excluded.state,last_attempt_at=excluded.last_attempt_at,last_success_at=COALESCE(excluded.last_success_at,job_status.last_success_at),next_scheduled_at=excluded.next_scheduled_at,error_code=excluded.error_code,retries=excluded.retries",
                (job.name,state,now,now if state=="success" else None,job.due.isoformat(),code,retries))
            if state=="error":
                connection.execute("INSERT INTO integration_alerts(source,error_code,occurred_at,resolved_at) VALUES (?,?,?,NULL) ON CONFLICT(source) DO UPDATE SET error_code=excluded.error_code,occurred_at=CASE WHEN integration_alerts.resolved_at IS NOT NULL OR integration_alerts.error_code<>excluded.error_code THEN excluded.occurred_at ELSE integration_alerts.occurred_at END,resolved_at=NULL",
                    (job.name,code,now))
            if state=="success":
                connection.execute("UPDATE integration_alerts SET resolved_at=? WHERE source=? AND resolved_at IS NULL",(now,job.name))
            connection.commit()

    def _run(self,job):
        try:
            # Avoid duplicate collectors across accidentally started worker processes.
            with instance_lock(self.databases.root / "job_locks" / job.name,timeout=0):
                self._save(job,"running")
                retries,delay = job.retries,job.delay_seconds
                if job.configurable_recovery:
                    import json
                    from .settings import Recovery
                    try:
                        with self.databases.connect("config") as config:
                            row = config.execute("SELECT value_json FROM settings WHERE unit=? AND name='recovery'",(job.unit,)).fetchone()
                        settings = Recovery.model_validate(json.loads(row[0]) if row else {})
                    except (ValueError,TypeError):
                        job.due = job.following(self.clock())
                        self._save(job,"error","recovery_configuration")
                        return
                    retries,delay = settings.retries,settings.delay_seconds
                for attempt in range(retries+1):
                    try:
                        outcome = job.callback()
                        job.due = job.following(self.clock())
                        self._save(job,"skipped" if outcome is False else "success",retries=attempt)
                        break
                    except Exception as error:
                        recoverable = bool(getattr(error,"recoverable",False))
                        code = getattr(error,"code","unexpected_error")
                        # Do not expose arbitrary exception text or attacker-controlled source codes.
                        if not isinstance(code,str) or not code.replace("_","").isalnum() or len(code)>80:
                            code = "unexpected_error"
                        if not recoverable or attempt==retries:
                            job.due = job.following(self.clock())
                            self._save(job,"error",code,retries=attempt)
                            break
                        self.sleep(delay)
        except TimeoutError:
            # Another worker owns this source; retry the schedule later without running it twice.
            pass
        finally:
            with self.guard:
                self.running.discard(job.name)

    def close(self):
        self.pool.shutdown(wait=True)
        for close in self.closers:close()
