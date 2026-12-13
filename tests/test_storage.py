"""Storage checks runnable with the installed standard-library Python."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from cgo_v2.storage import DatabaseSet, SCHEMA_VERSION


class DatabaseSetTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.databases = DatabaseSet(self.base / "instance_a")
        self.databases.initialize()

    def test_three_databases_initialize_idempotently(self):
        self.databases.initialize()
        for name in ("config", "autos", "motos"):
            self.assertTrue(self.databases.path(name).is_file())
            with self.databases.connect(name) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)

    def test_unit_rows_and_instances_are_isolated(self):
        with self.databases.connect("autos") as connection:
            connection.execute(
                "INSERT INTO source_status(source,state) VALUES (?,?)",
                ("clearmechanic", "sin_datos"),
            )
            connection.commit()
        with self.databases.connect("motos") as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM source_status").fetchone()[0], 0)
        other = DatabaseSet(self.base / "instance_b")
        other.initialize()
        with other.connect("autos") as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM source_status").fetchone()[0], 0)

    def test_role_and_unit_constraints_and_foreign_keys(self):
        with self.databases.connect("config") as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO users(username,password_hash,role,created_at) VALUES (?,?,?,?)",
                    ("operator", "hash", "operator", "2026-12-13T00:00:00Z"),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("INSERT INTO user_units(user_id,unit) VALUES (?,?)", (99, "autos"))
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("INSERT INTO source_status(source,state) VALUES (?,?)", ("x", "sin_datos"))

    def test_backup_is_consistent_and_never_overwrites(self):
        with self.databases.connect("autos") as connection:
            connection.execute("INSERT INTO source_status(source,state) VALUES (?,?)", ("cm", "actualizado"))
            connection.commit()
        destination = self.base / "backups" / "2026-12-13"
        self.databases.backup(destination)
        with closing(sqlite3.connect(destination / "autos.db")) as connection:
            self.assertEqual(connection.execute("SELECT source FROM source_status").fetchone()[0], "cm")
        with self.assertRaises(FileExistsError):
            self.databases.backup(destination)

    def test_unknown_existing_schema_is_rejected(self):
        unknown = DatabaseSet(self.base / "unknown")
        unknown.root.mkdir()
        with closing(sqlite3.connect(unknown.path("config"))) as connection:
            connection.execute("CREATE TABLE existing_data (id INTEGER)")
            connection.commit()
        with self.assertRaisesRegex(RuntimeError, "unknown schema"):
            unknown.initialize()


if __name__ == "__main__":
    unittest.main()
