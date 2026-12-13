"""Dedicated read-only Motos collector, pinned to inspected Citas Motos V2 schema.

No dashboard queries, source writes, arbitrary SQL or authentication-profile reuse.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
from io import StringIO
from zoneinfo import ZoneInfo

import pymysql

from .storage import DatabaseSet


class CollectorError(Exception):
    def __init__(self, code: str, recoverable: bool = False):
        super().__init__(code)
        self.code, self.recoverable = code, recoverable


@dataclass(frozen=True)
class TiDBSettings:
    host: str
    database: str
    user: str = field(repr=False)
    password: str = field(repr=False)
    ca_path: Path
    port: int = 4000
    source_environment: str = "unconfirmed"
    allow_elevated_account: bool = False

    @classmethod
    def from_file(cls, path: Path):
        # No environment mutation/interpolation, and no source application's JWT secret.
        from dotenv import dotenv_values
        keys = {"TIDB_HOST","TIDB_DATABASE","TIDB_USER","TIDB_PASSWORD","TIDB_CA_PATH","TIDB_PORT",
                "CGO_V2_TIDB_SOURCE_ENVIRONMENT","CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT"}
        # Dedicated single-line credentials file: unrelated values are never parsed or retained.
        # Read only allowlisted assignments, without dotenv environment interpolation.
        assignments = []
        with path.open(encoding="utf-8-sig") as source:
            for line in source:
                match = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=",line)
                if match and match[1] in keys:
                    assignments.append(line)
        values = dotenv_values(stream=StringIO("".join(assignments)),interpolate=False)
        try:
            elevated = (values.get("CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT") or "false").lower()
            if elevated not in {"true","false"}:
                raise ValueError
            result = cls(host=values.get("TIDB_HOST") or "",database=values.get("TIDB_DATABASE") or "",
                user=values.get("TIDB_USER") or "",password=values.get("TIDB_PASSWORD") or "",
                ca_path=Path(values.get("TIDB_CA_PATH") or ""),port=int(values.get("TIDB_PORT") or "4000"),
                source_environment=values.get("CGO_V2_TIDB_SOURCE_ENVIRONMENT") or "unconfirmed",
                allow_elevated_account=elevated == "true")
        except (ValueError,TypeError):
            raise CollectorError("configuration") from None
        result.validate()
        return result

    def validate(self):
        if (not self.host or not re.fullmatch(r"[A-Za-z0-9_]{1,64}",self.database)
            or not self.user or not self.password or not self.ca_path.is_file()
            or not 1 <= self.port <= 65535 or self.source_environment not in {"operational","development"}
            or type(self.allow_elevated_account) is not bool):
            raise CollectorError("configuration")
        if (self.user.lower() == "root" or self.user.lower().endswith(".root")) and not self.allow_elevated_account:
            raise CollectorError("dedicated_readonly_account_required")


@contextmanager
def connect_source(settings: TiDBSettings):
    settings.validate()
    connection = None
    try:
        connection = pymysql.connect(host=settings.host,port=settings.port,user=settings.user,password=settings.password,
            database=settings.database,charset="utf8mb4",cursorclass=pymysql.cursors.DictCursor,
            ssl_ca=str(settings.ca_path),ssl_verify_cert=True,ssl_verify_identity=True,
            local_infile=False,connect_timeout=10,read_timeout=30,write_timeout=10,autocommit=True)
        yield connection
    except pymysql.Error as error:
        number = error.args[0] if error.args else None
        if number in {1044,1045,1142,1143,1227}:
            raise CollectorError("authentication_or_grants") from None
        if number in {1054,1146}:
            raise CollectorError("schema") from None
        raise CollectorError("connection",recoverable=True) from None
    finally:
        if connection is not None:
            connection.close()


def verify_grants(grants: list[str], database: str, *, allow_elevated_account: bool = False):
    if type(allow_elevated_account) is not bool:
        raise CollectorError("configuration")
    if allow_elevated_account:
        # D79 accepts elevated privileges only through explicit operator configuration.
        # No privilege modification/probe: successful fixed reads establish actual access.
        if not grants or any(not isinstance(grant,str) or not grant.upper().startswith("GRANT ") for grant in grants):
            raise CollectorError("unverifiable_role_grants")
        return
    has_select = False
    for grant in grants:
        if "WITH GRANT OPTION" in grant.upper():
            raise CollectorError("excessive_grants")
        parsed = re.match(r"^GRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s+",grant,re.I)
        if not parsed:
            raise CollectorError("unverifiable_role_grants")
        privileges = {value.strip().upper() for value in parsed[1].split(",")}
        target = parsed[2].replace("`","")
        if not privileges <= {"SELECT","USAGE"}:
            raise CollectorError("excessive_grants")
        if "SELECT" in privileges:
            if target not in {f"{database}.*",f"{database}.appointments",f"{database}.branches"}:
                raise CollectorError("excessive_grant_scope")
            has_select = True
    if not has_select:
        raise CollectorError("select_grant_required")


SOURCE_FIELDS = ["id","branch_id","scheduled_date","scheduled_time","status","plate","phone","vehicle_model",
    "service_level_1_snapshot","service_level_2_snapshot","service_level_3_snapshot","created_date","created_time",
    "created_by_user_id","legacy_created_by_name","cancelled_at","rescheduled_from_appointment_id","updated_at",
    "call_direction","campaign_snapshot","legacy_id_lg"]

TLS_QUERY = "SHOW STATUS LIKE 'Ssl_cipher'"
GRANTS_QUERY = "SHOW GRANTS FOR CURRENT_USER"
COLUMNS_QUERY = "SELECT TABLE_NAME AS table_name,COLUMN_NAME AS column_name FROM information_schema.columns WHERE table_schema=%s AND table_name IN ('appointments','branches')"


class ReadCursor:
    """Private execution boundary: accept exact registered SQL, never a SELECT prefix check."""
    def __init__(self, cursor, allowed):
        self._cursor, self._allowed = cursor, allowed

    def execute(self, query, parameters=None):
        if query not in self._allowed:
            raise CollectorError("sql_not_permitted")
        return self._cursor.execute(query,parameters)

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()


def bounded_query(branch_ids: list[int], start: date, end: date, after_id: int, limit: int):
    if (not branch_ids or len(branch_ids) > 20 or any(type(i) is not int or i < 1 for i in branch_ids)
        or not 0 < (end-start).days <= 31 or type(after_id) is not int or after_id < 0
        or type(limit) is not int or not 1 <= limit <= 1000):
        raise CollectorError("invalid_query_bounds")
    placeholders = ",".join("%s" for _ in branch_ids)
    fields = [f"CAST(a.{name} AS CHAR) AS {name}" if name in {"scheduled_time","created_time"} else f"a.{name}" for name in SOURCE_FIELDS]
    query = ("SELECT "+",".join(fields)+",b.code AS branch_code,b.timezone_name AS branch_timezone "
        "FROM appointments a JOIN branches b ON b.id=a.branch_id "
        f"WHERE a.branch_id IN ({placeholders}) AND a.scheduled_date>=%s AND a.scheduled_date<%s "
        "AND a.id>%s ORDER BY a.id LIMIT %s")
    return query,tuple(branch_ids)+(start,end,after_id,limit)


def json_value(value):
    if isinstance(value,(date,datetime,time)):
        return value.isoformat()
    raise TypeError("Unsupported source value")


class MotosCollector:
    def __init__(self, databases: DatabaseSet, settings: TiDBSettings, connection_factory=connect_source):
        self.databases, self.settings, self.connection_factory = databases, settings, connection_factory

    def collect(self, branch_ids: list[int], start: date, end: date, observed_at: datetime,
                page_size: int = 500, max_rows: int = 100000) -> dict:
        return self._run(branch_ids,start,end,observed_at,page_size,max_rows,max_days=31)

    def collect_operational(self,branch_ids,observed_at,page_size=500,max_rows=100000):
        from dateutil.relativedelta import relativedelta
        start = observed_at.astimezone(ZoneInfo("America/Lima")).date()
        end = start+relativedelta(months=1)+timedelta(days=1)
        return self._run(branch_ids,start,end,observed_at,page_size,max_rows,max_days=32)

    def _run(self,branch_ids,start,end,observed_at,page_size,max_rows,max_days):
        try:
            if not 0<(end-start).days<=max_days:
                raise CollectorError("invalid_query_bounds")
            return self._collect(branch_ids,start,end,observed_at,page_size,max_rows)
        except CollectorError as error:
            if observed_at.tzinfo is not None:
                timestamp = observed_at.astimezone(timezone.utc).isoformat()
                with self.databases.connect("motos") as connection:
                    connection.execute(
                        "INSERT INTO source_status(source,last_attempt_at,state,error_code) VALUES ('tidb',?,'error',?) "
                        "ON CONFLICT(source) DO UPDATE SET last_attempt_at=excluded.last_attempt_at,state='error',error_code=excluded.error_code",
                        (timestamp,error.code),
                    )
                    connection.commit()
            raise

    def _collect(self, branch_ids, start, end, observed_at, page_size, max_rows):
        self.settings.validate()
        first_end = min(end,start+timedelta(days=31))
        bounded_query(branch_ids,start,first_end,0,page_size)
        if observed_at.tzinfo is None or type(max_rows) is not int or not 1<=max_rows<=100000:
            raise CollectorError("invalid_collection_bounds")
        records = []
        permitted_query,_ = bounded_query(branch_ids,start,first_end,0,page_size)
        permitted = {TLS_QUERY,GRANTS_QUERY,COLUMNS_QUERY,"EXPLAIN " + permitted_query,"START TRANSACTION",permitted_query}
        with self.connection_factory(self.settings) as connection:
            with connection.cursor() as raw_cursor:
                cursor = ReadCursor(raw_cursor,permitted)
                cursor.execute(TLS_QUERY)
                cipher = cursor.fetchone()
                if not cipher or not cipher.get("Value"):
                    raise CollectorError("tls_required")
                cursor.execute(GRANTS_QUERY)
                verify_grants([next(iter(row.values())) for row in cursor.fetchall()],self.settings.database,
                              allow_elevated_account=self.settings.allow_elevated_account)
                cursor.execute(COLUMNS_QUERY,
                               (self.settings.database,))
                actual = {(row["table_name"],row["column_name"]) for row in cursor.fetchall()}
                required = {("appointments",name) for name in SOURCE_FIELDS} | {("branches",name) for name in ("id","code","timezone_name")}
                if not required <= actual:
                    raise CollectorError("schema")
                query,parameters = bounded_query(branch_ids,start,first_end,0,page_size)
                cursor.execute("EXPLAIN " + query,parameters)
                plan = cursor.fetchall()
                # Require a plan for host review; do not invent source indexes or latency gates.
                if not plan:
                    raise CollectorError("query_plan_unavailable")
                cursor.execute("START TRANSACTION")
                try:
                    window_start = start
                    identifiers = set()
                    while window_start<end:
                        window_end = min(end,window_start+timedelta(days=31))
                        cursor_id = 0
                        while True:
                            query,parameters = bounded_query(branch_ids,window_start,window_end,cursor_id,page_size)
                            cursor.execute(query,parameters)
                            page = cursor.fetchall()
                            if not page:
                                break
                            if len(page) > page_size:
                                raise CollectorError("pagination_contract")
                            for row in page:
                                if (not set(SOURCE_FIELDS) <= row.keys() or type(row["id"]) is not int or row["id"] <= cursor_id
                                    or row["id"] in identifiers or row["branch_id"] not in branch_ids or row["status"] not in {"scheduled","cancelled","rescheduled"}
                                    or row.get("branch_timezone") != "America/Lima" or not window_start <= row["scheduled_date"] < window_end):
                                    raise CollectorError("source_contract")
                                cursor_id = row["id"]
                                identifiers.add(cursor_id)
                                records.append(row)
                                if len(records) > max_rows:
                                    raise CollectorError("row_bound_exceeded")
                            if len(page) < page_size:
                                break
                        window_start = window_end
                finally:
                    # TiDB START TRANSACTION gives a stable snapshot. READ ONLY syntax alone
                    # does not enforce privileges; verified dedicated SELECT grants do.
                    connection.rollback()
        return self.persist(records,branch_ids,start,end,observed_at)

    def persist(self, records: list[dict], branch_ids: list[int], start: date, end: date, observed_at: datetime) -> dict:
        timestamp = observed_at.astimezone(timezone.utc).isoformat()
        payload = json.dumps(records,default=json_value,ensure_ascii=False,sort_keys=True)
        checksum = hashlib.sha256(payload.encode()).hexdigest()
        checkpoint = json.dumps({"from":start.isoformat(),"to_exclusive":end.isoformat(),"branches":sorted(branch_ids),"complete":True})
        with self.databases.connect("motos") as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT id,checksum FROM operational_snapshots WHERE source='tidb' AND observed_at=?",(timestamp,)).fetchone()
            if existing:
                if existing[1] != checksum:
                    raise CollectorError("conflicting_observation")
                return {"snapshot_id":existing[0],"rows":len(records)}
            last = connection.execute("SELECT max(observed_at) FROM operational_snapshots WHERE source='tidb'").fetchone()[0]
            if last and timestamp <= last:
                raise CollectorError("out_of_order_observation")
            cursor = connection.execute(
                "INSERT INTO operational_snapshots(source,observed_at,business_date,checksum,raw_json,summary_json) VALUES ('tidb',?,?,?,?,?)",
                (timestamp,observed_at.astimezone(ZoneInfo('America/Lima')).date().isoformat(),checksum,payload,json.dumps({"coverage":json.loads(checkpoint)})),
            )
            connection.executemany("INSERT INTO appointment_events(source,external_id,observed_at,payload_json) VALUES ('tidb',?,?,?)",
                [(str(row["id"]),timestamp,json.dumps(row,default=json_value,ensure_ascii=False,sort_keys=True)) for row in records])
            connection.execute(
                "INSERT INTO source_status(source,last_success_at,last_attempt_at,state,checkpoint) VALUES ('tidb',?,?,'actualizado',?) "
                "ON CONFLICT(source) DO UPDATE SET last_success_at=excluded.last_success_at,last_attempt_at=excluded.last_attempt_at,state='actualizado',error_code=NULL,checkpoint=excluded.checkpoint",
                (timestamp,timestamp,checkpoint),
            )
            connection.commit()
            return {"snapshot_id":cursor.lastrowid,"rows":len(records)}
