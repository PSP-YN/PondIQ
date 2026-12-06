"""Integration coverage for the optional PostgreSQL persistence backend."""

from __future__ import annotations

import os
import unittest

from backend.database import SCHEMA_VERSION, hash_device_api_key, init_db, migrate_device_api_keys
from backend.server import PondIQApp
from backend.database import utc_now_iso


DATABASE_URL = os.environ.get("PONDIQ_TEST_POSTGRES_URL", "").strip()


@unittest.skipUnless(DATABASE_URL, "PONDIQ_TEST_POSTGRES_URL is not configured")
class TestPostgresPersistence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = init_db(DATABASE_URL, seed=True)

    @classmethod
    def tearDownClass(cls):
        cls.connection.close()

    def test_migrations_seed_and_hybrid_row_access(self):
        migrations = self.connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall()
        self.assertEqual([row["version"] for row in migrations], list(range(1, SCHEMA_VERSION + 1)))
        # The latest append-only migration persists the site salinity context.
        self.connection.execute("SELECT salinity_ppt FROM readings LIMIT 0")

        farm = self.connection.execute(
            "SELECT id, name FROM farms WHERE id = ?",
            ("farm-mysuru-01",),
        ).fetchone()
        self.assertEqual(farm["id"], "farm-mysuru-01")
        self.assertEqual(farm[0], "farm-mysuru-01")
        self.assertEqual(dict(farm)["id"], "farm-mysuru-01")
        self.assertIn("Kabini", farm["name"])

        duplicate_labels = self.connection.execute(
            "SELECT farms.id, users.id FROM farms CROSS JOIN users LIMIT 1"
        ).fetchone()
        self.assertEqual(duplicate_labels["id"], duplicate_labels[0])
        self.assertNotEqual(duplicate_labels[0], duplicate_labels[1])
        self.connection.commit()

        app = PondIQApp(db_path=DATABASE_URL, seed=False)
        try:
            self.assertEqual(app.farm_ids_for_user("usr-owner"), ["farm-mysuru-01"])
        finally:
            app.close()

    def test_insert_or_ignore_and_serial_lastrowid(self):
        self.connection.execute(
            """
            INSERT OR IGNORE INTO farm_memberships (user_id, farm_id, role, created_at)
            VALUES (?, ?, ?, ?)
            """,
            ("usr-owner", "farm-mysuru-01", "owner", utc_now_iso()),
        )
        count = self.connection.execute(
            "SELECT COUNT(*) FROM farm_memberships WHERE user_id = ? AND farm_id = ?",
            ("usr-owner", "farm-mysuru-01"),
        ).fetchone()[0]
        self.assertEqual(count, 1)

        cursor = self.connection.execute(
            """
            INSERT INTO shift_handovers
                (farm_id, shift_name, outgoing_user, incoming_user, priority_ponds, summary, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "farm-mysuru-01",
                "Night",
                "Raghavendra Rao",
                "Meenakshi Devi",
                "P-01",
                "PostgreSQL adapter integration test",
                utc_now_iso(),
            ),
        )
        self.assertIsInstance(cursor.lastrowid, int)
        row = self.connection.execute(
            "SELECT summary FROM shift_handovers WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        self.assertEqual(row["summary"], "PostgreSQL adapter integration test")
        self.connection.commit()

    def test_device_credential_migration_uses_postgres_introspection(self):
        self.connection.execute(
            """
            INSERT INTO devices
                (id, pond_id, hardware_id, device_type, protocol, firmware_version,
                 status, api_key, api_key_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "pg-device-test",
                "pond-01",
                "PG-DEVICE-TEST",
                "ESP32",
                "HTTP",
                "test",
                "ONLINE",
                "legacy-plaintext-device-secret",
                None,
                utc_now_iso(),
            ),
        )
        migrate_device_api_keys(self.connection)
        device = self.connection.execute(
            "SELECT api_key, api_key_hash FROM devices WHERE id = ?",
            ("pg-device-test",),
        ).fetchone()
        self.assertEqual(device["api_key"], "")
        self.assertEqual(
            device["api_key_hash"],
            hash_device_api_key("legacy-plaintext-device-secret"),
        )
        self.connection.commit()


if __name__ == "__main__":
    unittest.main()
