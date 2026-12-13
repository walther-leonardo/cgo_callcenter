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

Unit = Literal["autos", "motos"]
Database = Literal["config", "autos", "motos"]

_SCHEMA_VERSION = 1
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

    def path(self, database: Database) -> Path:
        if database not in ("config", "autos", "motos"):
            raise ValueError("Unknown database")
        return self.root / f"{database}.db"

    @contextmanager
    def connect(self, database: Database) -> Iterator[sqlite3.Connection]:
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
        for database in ("config", "autos", "motos"):
            with self.connect(database) as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version > _SCHEMA_VERSION:
                    raise RuntimeError(f"{database}.db has a newer schema ({version})")
                if version == _SCHEMA_VERSION:
                    continue
                if version != 0:
                    raise RuntimeError(f"Unsupported {database}.db schema ({version})")
                if connection.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchone()[0]:
                    raise RuntimeError(f"{database}.db contains an unknown schema")
                schema = _CONFIG_SCHEMA if database == "config" else _UNIT_SCHEMA
                # executescript commits before running; the explicit transaction ensures
                # the schema and version become visible together.
                connection.executescript(
                    "BEGIN IMMEDIATE;\n" + schema + f"PRAGMA user_version={_SCHEMA_VERSION};\nCOMMIT;"
                )

    def backup(self, destination: Path) -> None:
        """Create consistent local snapshots; refuse to replace an existing backup set."""
        destination = destination.resolve()
        if destination == self.root.resolve():
            raise ValueError("Backup destination must differ from the data directory")
        destination.mkdir(parents=True, exist_ok=True)
        if any((destination / f"{name}.db").exists() for name in ("config", "autos", "motos")):
            raise FileExistsError("Backup set already exists")
        for name in ("config", "autos", "motos"):
            if not self.path(name).is_file():
                raise FileNotFoundError(self.path(name))
            with self.connect(name) as source, closing(sqlite3.connect(destination / f"{name}.db")) as target:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError(f"Backup integrity check failed: {name}")
