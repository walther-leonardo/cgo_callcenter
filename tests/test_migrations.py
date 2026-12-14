from contextlib import closing
import sqlite3

import pytest

from cgo_v2.storage import DatabaseSet, _CONFIG_SCHEMA, _UNIT_SCHEMA


def remove_schema12(connection):
    connection.execute('DROP TABLE effectiveness_contexts')
    connection.execute('ALTER TABLE effectiveness_reconciliations DROP COLUMN invalidated_at')
    for column in ('post_maturation','acknowledged_by','acknowledged_at'):
        connection.execute(f'ALTER TABLE effectiveness_changes DROP COLUMN {column}')


def test_v1_foundation_migration_preserves_data_and_backs_up_first(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.root.mkdir()
    for name in ("config","autos","motos"):
        with closing(sqlite3.connect(db.path(name))) as connection:
            connection.executescript((_CONFIG_SCHEMA if name == "config" else _UNIT_SCHEMA) + "PRAGMA user_version=1;")
    with db.connect("config") as connection:
        connection.execute("INSERT INTO agents(display_name,primary_unit) VALUES ('Fixture','autos')")
        connection.commit()
    db.initialize()
    with db.connect("config") as connection:
        assert connection.execute("SELECT display_name FROM agents").fetchone()[0] == "Fixture"
        assert connection.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
    backups = list((tmp_path / "backups").glob("pre-migration-*/config.db"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
    db.initialize()
    assert len(list((tmp_path / "backups").glob("pre-migration-*"))) == 1


def test_incomplete_set_refused_before_mutating_existing(tmp_path):
    db = DatabaseSet(tmp_path / "instance")
    db.root.mkdir()
    with closing(sqlite3.connect(db.path("config"))) as connection:
        connection.executescript(_CONFIG_SCHEMA + "PRAGMA user_version=1;")
    with pytest.raises(RuntimeError,match="Incomplete"):
        db.initialize()
    assert not db.path("autos").exists()

def test_schema8_migration_retains_period_coverage_and_requires_fresh_closing_evidence(tmp_path):
    from cgo_v2.storage import _AUTH_SCHEMA,_MASTER_SCHEMA,_OPERATIONAL_SCHEMA,_EFFECTIVENESS_SCHEMA
    from cgo_v2 import business_schema,worker_schema,notification_schema
    db = DatabaseSet(tmp_path / "instance"); db.root.mkdir()
    for name in ("config","autos","motos"):
        schema = (_CONFIG_SCHEMA+_AUTH_SCHEMA+_MASTER_SCHEMA+business_schema.CONFIG+notification_schema.CONFIG if name=="config"
            else _UNIT_SCHEMA+_OPERATIONAL_SCHEMA+business_schema.UNIT+worker_schema.UNIT+_EFFECTIVENESS_SCHEMA+notification_schema.UNIT)
        with closing(sqlite3.connect(db.path(name))) as c:
            c.executescript(schema+"PRAGMA user_version=8;")
            if name!="config":
                c.execute("INSERT INTO effectiveness_state VALUES (1,'2026-11-01','2026-12-01','2026-12-08T12:00:00Z','fixture','[]','[]')")
                c.execute("INSERT INTO commission_calculations(agent_id,month,amount_cents,reconciled_at,unresolved_conflicts,coverage_verified,input_version,created_at) VALUES (1,'2026-11',100,'fixture',0,1,'fixture',0)")
                c.commit()
    db.initialize()
    with db.connect("autos") as c:
        assert c.execute("SELECT report_start,report_end FROM effectiveness_reconciliations").fetchone()==("2026-11-01","2026-12-01")
        assert c.execute("SELECT amount_cents,calculation_state,input_guard FROM commission_calculations").fetchone()==(100,"provisional",None)
    assert len(list((tmp_path / "backups").glob("pre-migration-*")))==1

def test_schema9_upgrade_adds_calculation_details_without_recreating_coverage(tmp_path):
    db = DatabaseSet(tmp_path / "instance");db.initialize()
    for name in ("config","autos","motos"):
        with db.connect(name) as c:
            if name!="config":
                remove_schema12(c)
                c.execute("ALTER TABLE commission_calculations DROP COLUMN calculation_json")
            else:
                c.execute("DROP TABLE workshop_date_caps");c.execute("DROP TABLE workshop_capacities")
                c.execute("ALTER TABLE target_reductions DROP COLUMN capacity_basis_json")
            c.execute("PRAGMA user_version=9");c.commit()
    db.initialize()
    with db.connect("autos") as c:
        assert "calculation_json" in [r[1] for r in c.execute("PRAGMA table_info(commission_calculations)")]
        assert c.execute("SELECT count(*) FROM effectiveness_reconciliations").fetchone()[0]==0

def test_schema10_capacity_upgrade_preserves_existing_reduction_and_does_not_seed_capacity(tmp_path):
    db=DatabaseSet(tmp_path/'instance');db.initialize()
    with db.connect('config') as c:
        c.execute("INSERT INTO users(id,username,password_hash,role,created_at) VALUES (1,'fixture','synthetic-hash','superadmin','fixture')")
        c.execute("INSERT INTO target_reductions(unit,from_date,to_date,fraction,kind,reason,actor_user_id,created_at) VALUES ('autos','2026-11-02','2026-11-02','0.25','workshop_capacity','Prior explicit approval',1,0)")
        c.commit()
    for name in ('config','autos','motos'):
        with db.connect(name) as c:
            if name=='config':
                c.execute('DROP TABLE workshop_date_caps');c.execute('DROP TABLE workshop_capacities')
                c.execute('ALTER TABLE target_reductions DROP COLUMN capacity_basis_json')
            else:remove_schema12(c)
            c.execute('PRAGMA user_version=10');c.commit()
    db.initialize()
    with db.connect('config') as c:
        assert c.execute('SELECT fraction,reason,capacity_basis_json FROM target_reductions').fetchone()==('0.25','Prior explicit approval',None)
        assert c.execute('SELECT count(*) FROM workshop_capacities').fetchone()[0]==0
    assert len(list((tmp_path/'backups').glob('pre-migration-*')))==1
