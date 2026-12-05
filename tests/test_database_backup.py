import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.backup import backup_database
from backend.database import init_db


class TestDatabaseBackup(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.database = self.root / "source.sqlite3"
        self.conn = init_db(self.database, seed=True)

    def tearDown(self):
        self.conn.close()
        self.temp_dir.cleanup()

    def test_database_uses_durable_wal_settings(self):
        journal_mode = self.conn.execute("PRAGMA journal_mode").fetchone()[0]
        synchronous = self.conn.execute("PRAGMA synchronous").fetchone()[0]
        busy_timeout = self.conn.execute("PRAGMA busy_timeout").fetchone()[0]
        self.assertEqual(journal_mode.lower(), "wal")
        self.assertEqual(synchronous, 2)
        self.assertEqual(busy_timeout, 5000)

    def test_online_backup_is_integrity_checked_and_restorable(self):
        expected_farms = self.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
        destination = self.root / "backups" / "verified.sqlite3"

        result = backup_database(self.database, destination)

        self.assertEqual(result, destination.resolve())
        self.assertTrue(destination.exists())
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        restored = sqlite3.connect(destination)
        try:
            self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(restored.execute("SELECT COUNT(*) FROM farms").fetchone()[0], expected_farms)
        finally:
            restored.close()

    def test_backup_refuses_overwrite_and_source_equals_destination(self):
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"keep existing backup")
        with self.assertRaises(FileExistsError):
            backup_database(self.database, destination)
        self.assertEqual(destination.read_bytes(), b"keep existing backup")
        with self.assertRaises(ValueError):
            backup_database(self.database, self.database)

    def test_backup_rejects_missing_source(self):
        with self.assertRaises(FileNotFoundError):
            backup_database(self.root / "missing.sqlite3", self.root / "backup.sqlite3")


if __name__ == "__main__":
    unittest.main()
