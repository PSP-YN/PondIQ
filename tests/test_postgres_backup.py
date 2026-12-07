"""PostgreSQL backup archive and restore integration tests."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from unittest.mock import patch

import psycopg

from backend.database import SCHEMA_VERSION, get_connection, init_db
from tools.postgres_backup import _pgpass_escape, backup_database, parse_database_url, restore_database


DATABASE_URL = os.environ.get("PONDIQ_TEST_POSTGRES_URL", "").strip()
HAS_PG_CLIENT = bool(shutil.which("pg_dump") and shutil.which("pg_restore"))


class TestPostgresBackupHelpers(unittest.TestCase):
    def test_parse_neon_direct_connection_url(self):
        details = parse_database_url(
            "postgresql://pond%40user:secret%3Avalue@ep-example.ap-southeast-1.aws.neon.tech/pondiq"
            "?sslmode=require&channel_binding=require"
        )
        self.assertEqual(details["user"], "pond@user")
        self.assertEqual(details["password"], "secret:value")
        self.assertEqual(details["database"], "pondiq")
        self.assertEqual(details["sslmode"], "require")
        self.assertEqual(details["channel_binding"], "require")

    def test_rejects_pooled_neon_url_for_dump_and_restore(self):
        with self.assertRaisesRegex(ValueError, "direct PostgreSQL"):
            parse_database_url(
                "postgresql://pond:secret@ep-example-pooler.ap-southeast-1.aws.neon.tech/pondiq"
            )

    def test_pgpass_escaping(self):
        self.assertEqual(_pgpass_escape(r"pass:word\value"), r"pass\:word\\value")


@unittest.skipUnless(DATABASE_URL and HAS_PG_CLIENT, "PostgreSQL URL and pg_dump/pg_restore are required")
class TestPostgresBackupRestoreIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source_url = DATABASE_URL
        cls.source_connection = init_db(cls.source_url, seed=True)
        cls.source_connection.close()

        parsed = urlsplit(cls.source_url)
        cls.target_database = "pondiq_restore_test"
        cls.target_url = urlunsplit(
            (parsed.scheme, parsed.netloc, "/" + cls.target_database, parsed.query, parsed.fragment)
        )
        cls.temporary_directory = tempfile.TemporaryDirectory(prefix="pondiq-backup-test-")
        cls.archive = Path(cls.temporary_directory.name) / "pondiq-test.dump"

        admin = psycopg.connect(cls.source_url, autocommit=True)
        try:
            admin.execute(f"DROP DATABASE IF EXISTS {cls.target_database} WITH (FORCE)")
            admin.execute(f"CREATE DATABASE {cls.target_database}")
        finally:
            admin.close()

        with patch.dict(os.environ, {"PONDIQ_BACKUP_DATABASE_URL": cls.source_url}):
            backup_database(cls.source_url, cls.archive)
            restore_database(cls.target_url, cls.archive, cls.target_database)

    @classmethod
    def tearDownClass(cls):
        admin = psycopg.connect(cls.source_url, autocommit=True)
        try:
            admin.execute(f"DROP DATABASE IF EXISTS {cls.target_database} WITH (FORCE)")
        finally:
            admin.close()
            cls.temporary_directory.cleanup()

    def test_restored_database_contains_schema_and_tenant_data(self):
        connection = get_connection(self.target_url)
        try:
            versions = connection.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
            self.assertEqual([row["version"] for row in versions], list(range(1, SCHEMA_VERSION + 1)))
            connection.execute("SELECT salinity_ppt FROM readings LIMIT 0")
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM farms").fetchone()[0],
                1,
            )
            farm = connection.execute(
                "SELECT name FROM farms WHERE id = ?",
                ("farm-mysuru-01",),
            ).fetchone()
            self.assertIn("Kabini", farm["name"])
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
