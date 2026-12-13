from contextlib import contextmanager
from datetime import date, datetime, timezone, timedelta
import json
from unittest.mock import patch
from dataclasses import replace

import pytest

from cgo_v2.storage import DatabaseSet
from cgo_v2.tidb import TiDBSettings, CollectorError, MotosCollector, SOURCE_FIELDS, bounded_query, verify_grants, connect_source, ReadCursor, TLS_QUERY


def settings(tmp_path, user="dedicated-reader"):
    ca = tmp_path / "fixture-ca.pem"
    ca.write_text("synthetic CA; no network in fixture")
    return TiDBSettings("example.invalid","fixture",user,"synthetic-secret",ca,source_environment="development")


def row(identifier, status="scheduled"):
    result = dict.fromkeys(SOURCE_FIELDS,None)
    result.update(id=identifier,branch_id=1,scheduled_date=date(2026,12,12),scheduled_time=None,status=status,
        plate="FIXTURE",phone="000",created_date=date(2026,12,1),branch_code="SM",branch_timezone="America/Lima")
    return result


class FakeConnection:
    def __init__(self, records, failure_page=None, grants=None, cipher="TLS_AES_256_GCM_SHA384", missing_column=None):
        self.records,self.failure_page = records,failure_page
        self.grants = grants if grants is not None else ["GRANT SELECT ON `fixture`.* TO 'reader'@'%'"]
        self.cipher,self.missing_column = cipher,missing_column
        self.sql,self.result,self.page = [],[],0
        self.rolled_back = False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self,*args):
        pass

    def execute(self, query, parameters=None):
        self.sql.append((query,parameters))
        if query.startswith("SHOW STATUS"):
            self.result = [{"Value":self.cipher}]
        elif query.startswith("SHOW GRANTS"):
            self.result = [{"grant":g} for g in self.grants]
        elif "information_schema.columns" in query:
            self.result = [{"table_name":"appointments","column_name":name} for name in SOURCE_FIELDS if name != self.missing_column]
            self.result += [{"table_name":"branches","column_name":name} for name in ("id","code","timezone_name")]
        elif query.startswith("EXPLAIN"):
            self.result = [{"access object":"table:appointments, index:idx_appointments_planner"}]
        elif query == "START TRANSACTION":
            self.result = []
        else:
            self.page += 1
            if self.page == self.failure_page:
                raise CollectorError("timeout",True)
            after,limit = parameters[-2:]
            self.result = [r for r in self.records if r["id"] > after][:limit]

    def fetchone(self):
        return self.result[0] if self.result else None

    def fetchall(self):
        return self.result

    def rollback(self):
        self.rolled_back = True


def factory(connection):
    @contextmanager
    def connect(settings):
        yield connection
    return connect


@pytest.mark.parametrize("grants", [
    ["GRANT ALL PRIVILEGES ON *.* TO 'root'@'%'"] ,
    ["GRANT SELECT, INSERT ON `fixture`.* TO 'reader'@'%'"] ,
    ["GRANT SELECT ON `fixture`.* TO 'reader'@'%' WITH GRANT OPTION"],
    ["GRANT SELECT ON *.* TO 'reader'@'%'"] ,
    ["GRANT 'unknown-role'@'%' TO 'reader'@'%'"] ,
    ["GRANT USAGE ON *.* TO 'reader'@'%'"]])
def test_excessive_unknown_or_missing_grants_are_rejected(grants):
    with pytest.raises(CollectorError):
        verify_grants(grants,"fixture")


def test_only_select_grants_and_parameterized_bounded_reads():
    verify_grants(["GRANT USAGE ON *.* TO 'reader'@'%'", "GRANT SELECT ON `fixture`.`appointments` TO 'reader'@'%'",
        "GRANT SELECT ON `fixture`.`branches` TO 'reader'@'%'"] ,"fixture")
    query, parameters = bounded_query([1,4],date(2026,12,1),date(2027,1,1),50,100)
    assert query.startswith("SELECT ") and "FOR UPDATE" not in query and "password" not in query
    assert parameters == (1,4,date(2026,12,1),date(2027,1,1),50,100)
    with pytest.raises(CollectorError):
        bounded_query(["1) OR 1=1"],date(2026,12,1),date(2027,1,1),0,100)
    with pytest.raises(CollectorError):
        bounded_query([1],date(2026,1,1),date(2027,1,1),0,100)


def test_root_refused_before_network_and_tls_identity_options(tmp_path):
    with patch("pymysql.connect") as connect:
        with pytest.raises(CollectorError,match="dedicated_readonly"):
            with connect_source(settings(tmp_path,"prefix.root")):
                pass
        connect.assert_not_called()
        connect.return_value = FakeConnection([])
        connect.return_value.close = lambda:None
        with connect_source(settings(tmp_path)):
            pass
        args = connect.call_args.kwargs
        assert args["ssl_verify_identity"] is True and args["ssl_verify_cert"] is True
        assert args["local_infile"] is False and args["read_timeout"] == 30
        assert "synthetic-secret" not in repr(settings(tmp_path))


def test_local_credential_file_uses_no_interpolation_or_jwt(tmp_path):
    ca = tmp_path / "fixture-ca.pem"
    ca.write_text("synthetic")
    path = tmp_path / ".env.tidb-readonly"
    path.write_text("TIDB_HOST=example.invalid\nTIDB_DATABASE=fixture\nTIDB_USER=reader\n"
        "TIDB_PASSWORD='literal-${HOME}'\nJWT_SECRET_KEY=not-used\nTIDB_CA_PATH=" + ca.as_posix() +
        "\nCGO_V2_TIDB_SOURCE_ENVIRONMENT=development\n")
    parsed = TiDBSettings.from_file(path)
    assert parsed.password == "literal-${HOME}"
    assert not hasattr(parsed,"jwt_secret_key")
    assert parsed.allow_elevated_account is False


@pytest.mark.parametrize("flag,accepted",[(None,False),("false",False),("true",True),("yes",False),("1",False),("typo",False)])
def test_elevated_exception_requires_explicit_true_in_local_file(tmp_path,flag,accepted):
    base = settings(tmp_path)
    path = tmp_path / ".env.tidb-readonly"
    path.write_text("TIDB_HOST=example.invalid\nTIDB_DATABASE=fixture\nTIDB_USER=prefix.root\n"
        "TIDB_PASSWORD=synthetic\nTIDB_CA_PATH=" + base.ca_path.as_posix() +
        "\nCGO_V2_TIDB_SOURCE_ENVIRONMENT=operational\n" +
        (f"CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT={flag}\n" if flag is not None else ""))
    if accepted:
        assert TiDBSettings.from_file(path).allow_elevated_account is True
    else:
        with pytest.raises(CollectorError):
            TiDBSettings.from_file(path)


def test_unrelated_credentials_are_not_passed_to_dotenv_parser(tmp_path):
    from dotenv import dotenv_values
    base = settings(tmp_path)
    path = tmp_path / ".env.tidb-readonly"
    path.write_text("TIDB_HOST=example.invalid\nTIDB_DATABASE=fixture\nTIDB_USER=reader\n"
        "TIDB_PASSWORD=synthetic\nJWT_SECRET_KEY=unrelated-auth-secret\nTIDB_CA_PATH=" + base.ca_path.as_posix() +
        "\nCGO_V2_TIDB_SOURCE_ENVIRONMENT=development\n")
    with patch("dotenv.dotenv_values",wraps=dotenv_values) as parser:
        TiDBSettings.from_file(path)
    assert "JWT_SECRET_KEY" not in parser.call_args.kwargs["stream"].getvalue()


@pytest.mark.parametrize("query",["INSERT INTO appointments VALUES (1)","UPDATE appointments SET status='cancelled'",
    "DELETE FROM appointments","TRUNCATE TABLE appointments","ALTER TABLE appointments ADD x INT",
    "DROP TABLE appointments","CREATE TABLE x(id INT)","GRANT ALL ON *.* TO 'x'", "SET GLOBAL x=1",
    "SELECT * FROM app_users", "SELECT 1; DELETE FROM appointments", "SELECT 1 INTO OUTFILE 'x'",
    "SELECT * FROM appointments FOR UPDATE", "CALL mutate_source()"])
def test_sql_boundary_blocks_writes_and_unregistered_selects(query):
    raw = FakeConnection([])
    cursor = ReadCursor(raw,{TLS_QUERY})
    with pytest.raises(CollectorError,match="sql_not_permitted"):
        cursor.execute(query)
    assert raw.sql == []


def test_explicit_elevated_account_collects_using_only_registered_reads(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    elevated = replace(settings(tmp_path,"prefix.root"),allow_elevated_account=True)
    source = FakeConnection([row(1)],grants=["GRANT ALL PRIVILEGES ON *.* TO 'root'@'%' WITH GRANT OPTION"])
    result = MotosCollector(db,elevated,factory(source)).collect([1],date(2026,12,1),date(2027,1,1),datetime(2026,12,13,tzinfo=timezone.utc))
    assert result["rows"] == 1 and source.rolled_back
    assert all(query.startswith(("SELECT ","SHOW ","EXPLAIN ","START TRANSACTION")) for query,_ in source.sql)
    assert not any(repr(elevated.password) in query for query,_ in source.sql)
    with pytest.raises(CollectorError,match="excessive_grants"):
        verify_grants(source.grants,"fixture")
    verify_grants(source.grants,"fixture",allow_elevated_account=True)


def test_truthy_non_boolean_cannot_authorize_elevated_account(tmp_path):
    with pytest.raises(CollectorError,match="configuration"):
        replace(settings(tmp_path,"prefix.root"),allow_elevated_account="false").validate()


def test_paginated_complete_snapshot_cancellation_lineage_and_idempotence(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    source = FakeConnection([row(1),row(2,"cancelled"),row(3,"rescheduled")])
    source.records[2]["rescheduled_from_appointment_id"] = 1
    collector = MotosCollector(db,settings(tmp_path),factory(source))
    now = datetime(2026,12,13,13,tzinfo=timezone.utc)
    result = collector.collect([1],date(2026,12,1),date(2027,1,1),now,page_size=2)
    assert result["rows"] == 3 and source.rolled_back
    assert all(sql.startswith(("SELECT ","SHOW ","EXPLAIN ","START TRANSACTION")) for sql,_ in source.sql)
    replay = MotosCollector(db,settings(tmp_path),factory(FakeConnection(source.records)))
    assert replay.collect([1],date(2026,12,1),date(2027,1,1),now,page_size=2) == result
    with db.connect("motos") as connection:
        checkpoint = json.loads(connection.execute("SELECT checkpoint FROM source_status WHERE source='tidb'").fetchone()[0])
        assert checkpoint["complete"] is True
        records = json.loads(connection.execute("SELECT raw_json FROM operational_snapshots").fetchone()[0])
        assert records[0]["scheduled_time"] is None
        assert records[2]["status"] == "rescheduled"
    with db.connect("autos") as connection:
        assert connection.execute("SELECT count(*) FROM operational_snapshots").fetchone()[0] == 0


def test_mid_page_failure_preserves_valid_snapshot_and_checkpoint(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    initial = FakeConnection([row(1)])
    now = datetime(2026,12,13,13,tzinfo=timezone.utc)
    MotosCollector(db,settings(tmp_path),factory(initial)).collect([1],date(2026,12,1),date(2027,1,1),now)
    with db.connect("motos") as connection:
        old = connection.execute("SELECT last_success_at,checkpoint FROM source_status").fetchone()
    failed = FakeConnection([row(2),row(3)],failure_page=2)
    collector = MotosCollector(db,settings(tmp_path),factory(failed))
    with pytest.raises(CollectorError,match="timeout"):
        collector.collect([1],date(2026,12,1),date(2027,1,1),now+timedelta(minutes=5),page_size=1)
    assert failed.rolled_back
    with db.connect("motos") as connection:
        assert connection.execute("SELECT count(*) FROM operational_snapshots").fetchone()[0] == 1
        assert connection.execute("SELECT last_success_at,checkpoint FROM source_status").fetchone() == old
        assert connection.execute("SELECT state,error_code FROM source_status").fetchone() == ("error","timeout")


@pytest.mark.parametrize("kwargs,code", [({"cipher":""},"tls_required"),({"missing_column":"updated_at"},"schema"),
    ({"grants":["GRANT INSERT ON `fixture`.* TO 'reader'@'%'"]},"excessive_grants")])
def test_contract_failures_do_not_persist_partial_results(tmp_path,kwargs,code):
    db = DatabaseSet(tmp_path / "instance")
    db.initialize()
    source = FakeConnection([row(1)],**kwargs)
    with pytest.raises(CollectorError,match=code):
        MotosCollector(db,settings(tmp_path),factory(source)).collect([1],date(2026,12,1),date(2027,1,1),datetime(2026,12,13,tzinfo=timezone.utc))
    with db.connect("motos") as connection:
        assert connection.execute("SELECT count(*) FROM appointment_events").fetchone()[0] == 0
