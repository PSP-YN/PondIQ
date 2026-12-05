import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from backend.backup import backup_database, restore_database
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

    def test_backup_and_restore_temporary_databases_are_private_from_creation(self):
        real_connect = sqlite3.connect
        observed_modes = []

        def checked_connect(database, *args, **kwargs):
            database_text = str(database)
            if not database_text.startswith("file:"):
                mode = Path(database_text).stat().st_mode & 0o777
                observed_modes.append(mode)
                self.assertEqual(mode, 0o600)
            return real_connect(database, *args, **kwargs)

        backup = self.root / "private-backups" / "verified.sqlite3"
        restored = self.root / "private-restore" / "restored.sqlite3"
        with patch("backend.backup.sqlite3.connect", side_effect=checked_connect):
            backup_database(self.database, backup)
            restore_database(backup, restored)

        self.assertEqual(observed_modes, [0o600, 0o600])

    def test_backup_refuses_overwrite_and_source_equals_destination(self):
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"keep existing backup")
        with self.assertRaises(FileExistsError):
            backup_database(self.database, destination)
        self.assertEqual(destination.read_bytes(), b"keep existing backup")
        with self.assertRaises(ValueError):
            backup_database(self.database, self.database)

    def test_backup_no_overwrite_is_atomic_when_destination_appears_during_publish(self):
        destination = self.root / "raced.sqlite3"
        real_link = __import__("os").link

        def create_destination_then_link(source, target):
            Path(target).write_bytes(b"created concurrently")
            return real_link(source, target)

        with patch("backend.backup.os.link", side_effect=create_destination_then_link):
            with self.assertRaises(FileExistsError):
                backup_database(self.database, destination)
        self.assertEqual(destination.read_bytes(), b"created concurrently")

    def test_restore_no_overwrite_is_atomic_when_destination_appears_during_publish(self):
        backup = self.root / "backups" / "verified.sqlite3"
        backup_database(self.database, backup)
        destination = self.root / "raced-restore.sqlite3"
        real_link = __import__("os").link

        def create_destination_then_link(source, target):
            Path(target).write_bytes(b"created concurrently")
            return real_link(source, target)

        with patch("backend.backup.os.link", side_effect=create_destination_then_link):
            with self.assertRaises(FileExistsError):
                restore_database(backup, destination)
        self.assertEqual(destination.read_bytes(), b"created concurrently")

    def test_restore_creates_verified_database_and_preserves_rows(self):
        backup = self.root / "backups" / "verified.sqlite3"
        backup_database(self.database, backup)
        destination = self.root / "restore" / "restored.sqlite3"

        result = restore_database(backup, destination)

        self.assertEqual(result, destination.resolve())
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        restored = sqlite3.connect(destination)
        try:
            self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(restored.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                restored.execute("SELECT COUNT(*) FROM farms").fetchone()[0],
                self.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0],
            )
        finally:
            restored.close()

    def test_restore_refuses_overwrite_unless_explicitly_requested(self):
        backup = self.root / "backups" / "verified.sqlite3"
        backup_database(self.database, backup)
        destination = self.root / "existing.sqlite3"
        destination.write_bytes(b"preserve this file")

        with self.assertRaises(FileExistsError):
            restore_database(backup, destination)
        self.assertEqual(destination.read_bytes(), b"preserve this file")

        restore_database(backup, destination, replace=True)
        restored = sqlite3.connect(destination)
        try:
            self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            restored.close()

    def test_restore_rejects_invalid_backup_without_publishing_destination(self):
        backup = self.root / "invalid.sqlite3"
        backup.write_bytes(b"not a sqlite database")
        destination = self.root / "restore.sqlite3"

        with self.assertRaises(sqlite3.DatabaseError):
            restore_database(backup, destination)
        self.assertFalse(destination.exists())

    def test_backup_rejects_missing_source(self):
        with self.assertRaises(FileNotFoundError):
            backup_database(self.root / "missing.sqlite3", self.root / "backup.sqlite3")


if __name__ == "__main__":
    unittest.main()
