"""Bounded source history jobs sharing one serialized, host-authorized OAuth session."""
from datetime import date,datetime,time,timedelta
import threading

from .databricks_session import DatabricksSettings,oauth_connection
from .effectiveness import coverage_state,mapping_version
from .historical import prepare_autos,prepare_motos,refresh_autos,refresh_motos
from .locking import instance_lock
from .settings import historical_schedule
from .scheduling import LIMA
from .tidb import CollectorError,TiDBSettings


def next_month(first):
    return date(first.year+int(first.month==12),first.month%12+1,1)


def previous_month(first):
    return (first-timedelta(days=1)).replace(day=1)


def latest_slot(now,times):
    local=now.astimezone(LIMA)
    slots=[datetime.combine(local.date()+timedelta(days=offset),time.fromisoformat(value),LIMA) for offset in (-1,0) for value in times]
    return max(slot for slot in slots if slot<=local)


class HistoricalRunner:
    def __init__(self,databases,config,credentials=None,*,clock=lambda:datetime.now(LIMA),connection_factory=oauth_connection):
        self.databases,self.settings,self.credentials=databases,DatabricksSettings.from_file(config),credentials
        self.clock,self.factory=clock,connection_factory
        self.lock=threading.RLock()
        self.context=self.connection=None
        self.authentication_blocked=False

    def close(self):
        with self.lock:
            context=self.context
            self.context=self.connection=None
            if context:context.__exit__(None,None,None)

    def _connection(self):
        if self.authentication_blocked:raise CollectorError('databricks_authentication')
        if self.connection is None:
            context=self.factory(self.settings)
            try:self.connection=context.__enter__()
            except CollectorError as error:
                if error.code=='databricks_authentication':self.authentication_blocked=True
                raise
            self.context=context
        return self.connection

    def select_period(self,unit,kind,now,settings):
        first=now.astimezone(LIMA).date().replace(day=1)
        start=date.fromisoformat(settings.start_date)
        if kind=='current':
            period=first,next_month(first)
            threshold=latest_slot(now,settings.current_times)
        elif kind=='previous':
            period=previous_month(first),first
            threshold=latest_slot(now,[settings.previous_time])
        elif kind=='initialize':
            guard=mapping_version(self.databases,unit)
            with self.databases.connect(unit) as connection:
                candidate=start
                while candidate<previous_month(first):
                    end=next_month(candidate)
                    coverage=coverage_state(connection,candidate,end,mapping_guard=guard)
                    mature=datetime.combine(end+timedelta(days=7),time.min,LIMA)
                    if not coverage['available'] or datetime.fromisoformat(coverage['observed_at'])<mature:return candidate,end
                    candidate=end
            return None
        else:raise ValueError('Unknown history job')
        if period[0]<start:return None
        with self.databases.connect(unit) as connection:
            coverage=coverage_state(connection,*period,mapping_guard=mapping_version(self.databases,unit))
        if coverage['available'] and datetime.fromisoformat(coverage['observed_at'])>=threshold:return None
        return period

    def run(self,unit,kind):
        settings=historical_schedule(self.databases,unit)
        if not settings.enabled:return False
        with self.lock:
            period=self.select_period(unit,kind,self.clock(),settings)
            if period is None:return False
            prepared=(prepare_autos if unit=='autos' else prepare_motos)(self.databases,*period)
            if unit=='motos' and not self.credentials:raise CollectorError('tidb_history_credentials_required')
            tidb=TiDBSettings.from_file(self.credentials) if unit=='motos' else None
            # All processes use the same source lock, regardless of period or unit.
            try:
                with instance_lock(self.databases.root/'job_locks'/'databricks_history',timeout=0):
                    connection=self._connection()
                    if unit=='autos':return refresh_autos(self.databases,connection,*period,prepared=prepared)
                    return refresh_motos(self.databases,connection,tidb,*period,prepared=prepared)
            except TimeoutError:raise CollectorError('historical_source_busy',True) from None
