from contextlib import closing
import sqlite3

import pytest

from cgo_v2.storage import DatabaseSet, _CONFIG_SCHEMA, _UNIT_SCHEMA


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
