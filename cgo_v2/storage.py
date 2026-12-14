"""Isolated SQLite storage for CGO V2.

Only local paths supplied by the caller are used. This module never opens the
legacy V1 database and never creates a database at import time.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Literal

from .locking import instance_lock
from . import business_schema
from . import worker_schema
from .effectiveness_schema import UNIT as _EFFECTIVENESS_SCHEMA
from .effectiveness_schema import RECONCILIATIONS as _RECONCILIATION_SCHEMA
from . import notification_schema
from . import capacity_schema
from . import reconciliation_schema

Unit = Literal["autos", "motos"]
Database = Literal["config", "autos", "motos"]

SCHEMA_VERSION = _SCHEMA_VERSION = 12
_COMMISSION_DETAIL_SCHEMA = "ALTER TABLE commission_calculations ADD COLUMN calculation_json TEXT NOT NULL DEFAULT '{}';\n"
_COMMISSION_STATE_SCHEMA = """
ALTER TABLE commission_calculations ADD COLUMN calculation_state TEXT NOT NULL DEFAULT 'pending_configuration';
ALTER TABLE commission_calculations ADD COLUMN input_guard TEXT;
UPDATE commission_calculations SET calculation_state='provisional' WHERE amount_cents IS NOT NULL;
"""
_OPERATIONAL_SCHEMA = """
CREATE TABLE operational_snapshots (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    business_date TEXT NOT NULL,
    checksum TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    UNIQUE(source,observed_at)
);
CREATE INDEX operational_snapshots_date ON operational_snapshots(source,business_date,observed_at);
"""
_MASTER_SCHEMA = """
CREATE TABLE agent_authorized_units (
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    unit TEXT NOT NULL CHECK (unit IN ('autos','motos')),
    PRIMARY KEY(agent_id,unit)
);
CREATE TABLE agent_assignments (
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    effective_from TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (unit IN ('autos','motos')),
    actor_user_id INTEGER NOT NULL REFERENCES users(id),
    reason TEXT NOT NULL,
    PRIMARY KEY(agent_id,effective_from)
);
CREATE TABLE workshops (
    id INTEGER PRIMARY KEY,
    unit TEXT NOT NULL CHECK (unit IN ('autos','motos')),
    display_name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    UNIQUE(unit,display_name)
);
CREATE TABLE source_mappings (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK(source IN ('clearmechanic','cloudtalk','databricks','tidb')),
    external_id TEXT NOT NULL,
    agent_id INTEGER REFERENCES agents(id),
    workshop_id INTEGER REFERENCES workshops(id),
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    actor_user_id INTEGER NOT NULL REFERENCES users(id),
    reason TEXT NOT NULL,
    CHECK((agent_id IS NULL) <> (workshop_id IS NULL)),
    CHECK(effective_to IS NULL OR effective_to > effective_from)
);
CREATE INDEX source_mappings_lookup ON source_mappings(source,external_id,effective_from,effective_to);
"""
_AUTH_SCHEMA = """
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE INDEX sessions_user_id ON sessions(user_id);
CREATE TABLE login_limits (
    key TEXT PRIMARY KEY,
    window_start INTEGER NOT NULL,
    failures INTEGER NOT NULL DEFAULT 0,
    blocked_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE tv_devices (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (unit IN ('autos','motos')),
    token_hash TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER,
    authorized_by INTEGER NOT NULL REFERENCES users(id)
);
"""
_CONFIG_SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('superadmin','admin','supervisor','viewer')),
    agent_id INTEGER,
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0,1)),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    created_at TEXT NOT NULL,
    FOREIGN KEY (agent_id) REFERENCES agents(id)
);
CREATE TABLE agents (
    id INTEGER PRIMARY KEY,
    display_name TEXT NOT NULL,
    primary_unit TEXT NOT NULL CHECK (primary_unit IN ('autos','motos')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
);
CREATE TABLE user_units (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    unit TEXT NOT NULL CHECK (unit IN ('autos','motos')),
    PRIMARY KEY (user_id,unit)
);
CREATE TABLE settings (
    unit TEXT NOT NULL CHECK (unit IN ('shared','autos','motos')),
    name TEXT NOT NULL,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by INTEGER REFERENCES users(id),
    PRIMARY KEY (unit,name)
);
CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL,
    actor_user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    subject TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT
);
CREATE INDEX audit_events_occurred_at ON audit_events(occurred_at);
"""
_UNIT_SCHEMA = """
CREATE TABLE source_status (
    source TEXT PRIMARY KEY,
    last_success_at TEXT,
    last_attempt_at TEXT,
    state TEXT NOT NULL CHECK (state IN ('sin_datos','actualizado','desactualizado','fuera_de_horario','error')),
    error_code TEXT,
    checkpoint TEXT
);
CREATE TABLE appointment_events (
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (source,external_id,observed_at)
);
CREATE INDEX appointment_events_observed_at ON appointment_events(observed_at);
"""


@dataclass(frozen=True)
class DatabaseSet:
    """Paths for one installation/environment. Use a different root for another instance."""

    root: Path

    @property
    def backup_root(self):
        return self.root.parent/'backups'/self.root.name

    @property
    def instance_id(self):
        import hashlib,os
        path=str(self.root.resolve())
        return hashlib.sha256((path.casefold() if os.name=='nt' else path).encode()).hexdigest()

    def path(self, database: Database) -> Path:
        if database not in ("config", "autos", "motos"):
            raise ValueError("Unknown database")
        return self.root / f"{database}.db"

    @contextmanager
    def connect(self, database: Database) -> Iterator[sqlite3.Connection]:
        with instance_lock(self.root):
            if (self.root / "RESTORE_INCOMPLETE").exists():
                raise RuntimeError("Restore interrupted; host recovery required before database access")
            with self._connect(database) as connection:
                yield connection

    @contextmanager
    def _connect(self, database: Database) -> Iterator[sqlite3.Connection]:
        path = self.path(database)
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=10)
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=10000")
            connection.execute("PRAGMA journal_mode=WAL")
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create each database separately; never modify an existing unknown schema."""
        with instance_lock(self.root):
            self._initialize()

    def _initialize(self) -> None:
        # An existing supported set is backed up before the first schema mutation.
        # Installation/migrations are host-only while API/scheduler are stopped.
        versions = {}
        for database in ("config", "autos", "motos"):
            if self.path(database).is_file():
                with closing(sqlite3.connect(self.path(database))) as connection:
                    versions[database] = connection.execute("PRAGMA user_version").fetchone()[0]
        if any(version > _SCHEMA_VERSION or version not in range(1,_SCHEMA_VERSION+1) for version in versions.values()):
            raise RuntimeError("Existing database has an unknown schema")
        if versions and set(versions) != {"config", "autos", "motos"}:
            raise RuntimeError("Incomplete database set; recover the complete instance before initialization")
        if any(version < _SCHEMA_VERSION for version in versions.values()):
            from datetime import datetime, timezone
            from uuid import uuid4
            label = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            self.backup(self.backup_root / f"pre-migration-{label}-{uuid4().hex[:8]}")
        for database in ("config", "autos", "motos"):
            with self.connect(database) as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version > _SCHEMA_VERSION:
                    raise RuntimeError(f"{database}.db has a newer schema ({version})")
                if version == _SCHEMA_VERSION:
                    continue
                if version in range(1,_SCHEMA_VERSION):
                    if database == "config":
                        schema = (_AUTH_SCHEMA if version == 1 else "") + (_MASTER_SCHEMA if version <= 2 else "") + (business_schema.CONFIG if version<=4 else "") + (notification_schema.CONFIG if version<=7 else "") + (capacity_schema.CONFIG if version<=10 else "")
                    else:
                        schema = (_OPERATIONAL_SCHEMA if version <= 3 else "") + (business_schema.UNIT if version<=4 else "") + (worker_schema.UNIT if version<=5 else "") + (_EFFECTIVENESS_SCHEMA if version<=6 else "") + (notification_schema.UNIT if version<=7 else "") + ((_RECONCILIATION_SCHEMA + _COMMISSION_STATE_SCHEMA) if version<=8 else "") + (_COMMISSION_DETAIL_SCHEMA if version<=9 else "") + reconciliation_schema.UNIT
                    connection.executescript(
                        "BEGIN IMMEDIATE;\n" + schema + f"PRAGMA user_version={_SCHEMA_VERSION};\nCOMMIT;"
                    )
                    continue
                if version != 0:
                    raise RuntimeError(f"Unsupported {database}.db schema ({version})")
                if connection.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchone()[0]:
                    raise RuntimeError(f"{database}.db contains an unknown schema")
                schema = _CONFIG_SCHEMA + _AUTH_SCHEMA + _MASTER_SCHEMA + business_schema.CONFIG + notification_schema.CONFIG + capacity_schema.CONFIG if database == "config" else _UNIT_SCHEMA + _OPERATIONAL_SCHEMA + business_schema.UNIT + worker_schema.UNIT + _EFFECTIVENESS_SCHEMA + notification_schema.UNIT + _RECONCILIATION_SCHEMA + _COMMISSION_STATE_SCHEMA + _COMMISSION_DETAIL_SCHEMA + reconciliation_schema.UNIT
                # executescript commits before running; the explicit transaction ensures
                # the schema and version become visible together.
                connection.executescript(
                    "BEGIN IMMEDIATE;\n" + schema + f"PRAGMA user_version={_SCHEMA_VERSION};\nCOMMIT;"
                )

    def backup(self, destination: Path) -> None:
        """Create consistent local snapshots; refuse to replace an existing backup set."""
        with instance_lock(self.root):
            self._backup(destination)

    def _backup(self, destination: Path) -> None:
        import hashlib
        import json
        destination = destination.resolve()
        if destination == self.root.resolve():
            raise ValueError("Backup destination must differ from the data directory")
        destination.mkdir(parents=True, exist_ok=True)
        if any((destination / f"{name}.db").exists() for name in ("config", "autos", "motos")):
            raise FileExistsError("Backup set already exists")
        if (destination / "manifest.json").exists():
            raise FileExistsError("Backup manifest already exists")
        manifest = {"format":1,"instance_id":self.instance_id,"databases":{}}
        for name in ("config", "autos", "motos"):
            if not self.path(name).is_file():
                raise FileNotFoundError(self.path(name))
            with self.connect(name) as source, closing(sqlite3.connect(destination / f"{name}.db")) as target:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError(f"Backup integrity check failed: {name}")
                if target.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise RuntimeError(f"Backup foreign key check failed: {name}")
            manifest["databases"][name] = hashlib.sha256((destination / f"{name}.db").read_bytes()).hexdigest()
        # A partial backup has no manifest and cannot be restored or counted as successful.
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    def restore(self, source: Path) -> None:
        """Host-only complete-set restore; authorize Superadmin before calling.

        All V2 processes must be stopped for manual restore. Cooperative locking is an
        additional guard. An interrupted swap blocks every subsequent V2 connection.
        Recovery uses the automatically created pre-restore complete backup; no history
        or business database outside this explicit instance is modified.
        """
        import hashlib
        import json
        import os
        import shutil
        from uuid import uuid4

        source = source.resolve()
        if source == self.root.resolve():
            raise ValueError("Restore source must differ from instance")
        manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("format") != 1 or set(manifest.get("databases", {})) != {"config","autos","motos"}:
            raise ValueError("Invalid backup manifest")
        if manifest.get('instance_id')!=self.instance_id:
            raise ValueError('Backup instance ownership mismatch or missing; review legacy backup locally')
        for name in ("config","autos","motos"):
            path = source / f"{name}.db"
            if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["databases"][name]:
                raise ValueError("Backup checksum mismatch")
            with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
                if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Backup integrity check failed")
                if connection.execute("PRAGMA user_version").fetchone()[0] != _SCHEMA_VERSION:
                    raise ValueError("Backup schema must match current instance version")
                if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise ValueError("Backup foreign key check failed")
        with instance_lock(self.root):
            marker = self.root / "RESTORE_INCOMPLETE"
            if marker.exists():
                checkpoint = Path(marker.read_text(encoding="utf-8")).resolve()
                if source != checkpoint:
                    raise RuntimeError("Interrupted restore must first recover its recorded pre-restore backup")
            else:
                checkpoint = self.backup_root / f"pre-restore-{uuid4().hex}"
                self._backup(checkpoint)
            staged = {}
            for name in ("config","autos","motos"):
                target = self.root / f"{name}.{uuid4().hex}.restore"
                shutil.copy2(source / f"{name}.db", target)
                if hashlib.sha256(target.read_bytes()).hexdigest() != manifest["databases"][name]:
                    raise ValueError("Backup changed while staging restore")
                staged[name] = target
            marker.write_text(str(checkpoint), encoding="utf-8")
            try:
                for name in ("config","autos","motos"):
                    # Closed connections checkpoint WAL; explicitly truncate before replacement.
                    with closing(sqlite3.connect(self.path(name))) as connection:
                        busy, _, _ = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                        if busy:
                            raise RuntimeError("Database still in use; stop V2 processes before restore")
                    os.replace(staged[name], self.path(name))
                with closing(sqlite3.connect(self.path("config"))) as connection:
                    connection.execute("DELETE FROM sessions")
                    connection.execute("DELETE FROM push_subscriptions")
                    connection.execute("UPDATE tv_devices SET revoked_at=0 WHERE revoked_at IS NULL")
                    connection.commit()
                marker.unlink()
            except Exception:
                # Never serve an unverified mixed set after a partial replacement.
                # Keep marker and complete pre-restore backup for explicit host recovery.
                raise RuntimeError(f"Restore incomplete; recover from local backup {checkpoint.name}") from None
