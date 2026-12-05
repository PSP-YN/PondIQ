import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from backend.database import SCHEMA_VERSION, init_db
from backend.migrations import inspect_migrations, main


class TestMigrationInspection(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_missing_database_reports_all_migrations_without_creating_file(self):
        path = self.root / "not-created.db"
        report = inspect_migrations(path)
        self.assertFalse(report["database_exists"])
        self.assertEqual(report["status"], "new_database")
        self.assertEqual([item["version"] for item in report["pending"]], list(range(1, SCHEMA_VERSION + 1)))
        self.assertFalse(path.exists())

    def test_current_database_reports_applied_history_and_no_pending_work(self):
        path = self.root / "current.db"
        conn = init_db(path, seed=False)
        conn.close()
        report = inspect_migrations(path)
        self.assertEqual(report["status"], "up_to_date")
        self.assertTrue(report["consistent"])
        self.assertEqual([item["version"] for item in report["applied"]], list(range(1, SCHEMA_VERSION + 1)))
        self.assertEqual(report["pending"], [])

    def test_unversioned_legacy_database_is_reported_as_pending_without_mutation(self):
        path = self.root / "legacy.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE legacy_probe (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()

        report = inspect_migrations(path)

        self.assertEqual(report["status"], "migrations_pending")
        self.assertEqual(report["current_version"], 0)
        self.assertEqual([item["version"] for item in report["pending"]], list(range(1, SCHEMA_VERSION + 1)))
        check = sqlite3.connect(path)
        try:
            self.assertIsNone(
                check.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
                ).fetchone()
            )
            self.assertEqual(check.execute("PRAGMA user_version").fetchone()[0], 0)
        finally:
            check.close()

    def test_cli_dry_run_is_read_only_and_emits_json(self):
        path = self.root / "legacy.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE legacy_probe (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()

        output = StringIO()
        with redirect_stdout(output):
            result = main(["dry-run", "--database", str(path)])

        report = json.loads(output.getvalue())
        self.assertEqual(result, 0)
        self.assertEqual(report["mode"], "read-only-dry-run")
        self.assertEqual(report["status"], "migrations_pending")
        self.assertEqual(report["pending"][0]["version"], 1)

    def test_inconsistent_history_returns_nonzero_status(self):
        path = self.root / "inconsistent.db"
        conn = sqlite3.connect(path)
        conn.execute(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, description TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
        conn.close()

        output = StringIO()
        with redirect_stdout(output):
            result = main(["status", "--database", str(path)])

        self.assertEqual(result, 2)
        self.assertEqual(json.loads(output.getvalue())["status"], "inconsistent_history")


if __name__ == "__main__":
    unittest.main()
