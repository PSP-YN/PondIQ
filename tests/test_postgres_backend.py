"""Integration coverage for the optional PostgreSQL persistence backend."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from backend.database import (
    SCHEMA_VERSION,
    append_audit,
    hash_device_api_key,
    hash_password,
    init_db,
    migrate_device_api_keys,
    verify_password,
)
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
        # Latest migrations persist site salinity, explicit audit actors, and dormant MFA state.
        self.connection.execute("SELECT salinity_ppt FROM readings LIMIT 0")
        self.connection.execute("SELECT actor_user_id, actor_device_id FROM audit_logs LIMIT 0")
        self.connection.execute(
            "SELECT secret_ciphertext, pending_secret_ciphertext, last_totp_step FROM user_mfa LIMIT 0"
        )
        self.connection.execute(
            "SELECT token_hash, expires_at, consumed_at, failed_attempts FROM auth_challenges LIMIT 0"
        )
        self.connection.execute(
            "SELECT user_id, code_hash, used_at FROM mfa_recovery_codes LIMIT 0"
        )
        self.connection.execute(
            "SELECT measurement_method, recorded_by_user_id, measurement_note FROM readings LIMIT 0"
        )
        self.connection.execute(
            "SELECT contact_name, consent_at, deletion_token_hash, status FROM pilot_enquiries LIMIT 0"
        )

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

    def test_telemetry_transaction_rolls_back_on_audit_failure(self):
        app = PondIQApp(db_path=DATABASE_URL, seed=False)
        app.actuation_enabled = False
        sequence_id = "pg-rollback-" + os.urandom(8).hex()
        try:
            before = {
                table: app.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("readings", "alerts", "commands", "audit_logs")
            }
            pond_before = dict(app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
            with patch("backend.server.append_audit", side_effect=RuntimeError("postgres audit failure")):
                with self.assertRaisesRegex(RuntimeError, "postgres audit failure"):
                    app.ingest_telemetry(
                        {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 2.0,
                         "source": "POSTGRES_TRANSACTION_TEST", "sequence_id": sequence_id},
                        "postgres-test", "integrator",
                    )
            self.assertEqual(dict(app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone()), pond_before)
            for table, count in before.items():
                self.assertEqual(app.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], count)
            self.assertEqual(app.conn.execute(
                "SELECT COUNT(*) FROM readings WHERE sequence_id = ?", (sequence_id,)
            ).fetchone()[0], 0)
        finally:
            app.close()

    def test_postgres_password_change_audits_all_memberships_and_rolls_back_atomically(self):
        suffix = uuid.uuid4().hex
        user_id = "pg-password-user-" + suffix
        farm_id = "pg-password-farm-" + suffix
        username = "pg_password_" + suffix
        old_password = "Initial-PondIQ-Password-2026!"
        new_password = "Updated-PondIQ-Password-2026!"
        app = PondIQApp(db_path=DATABASE_URL, seed=False)
        try:
            with app.lock, app.conn:
                app.conn.execute(
                    """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (farm_id, "Password Audit Integration Farm", "Test", "Test District",
                     "Freshwater", utc_now_iso()),
                )
                app.conn.execute(
                    """INSERT INTO users
                       (id, username, display_name, role, password_hash, active, created_at)
                       VALUES (?, ?, ?, ?, ?, 1, ?)""",
                    (user_id, username, "PostgreSQL Password Audit User", "operator",
                     hash_password(old_password), utc_now_iso()),
                )
                app.conn.execute(
                    """INSERT INTO farm_memberships (user_id, farm_id, role, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (user_id, "farm-mysuru-01", "operator", utc_now_iso()),
                )
                app.conn.execute(
                    """INSERT INTO farm_memberships (user_id, farm_id, role, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (user_id, farm_id, "technician", utc_now_iso()),
                )

            current = app.login(username, old_password)
            other = app.login(username, old_password)
            self.assertIsNotNone(current)
            self.assertIsNotNone(other)
            current_token, other_token = current["token"], other["token"]
            user = app.authenticate_token(current_token)
            self.assertIsNotNone(user)
            primary_role = next(
                membership["role"]
                for membership in user["farm_roles"]
                if membership["farm_id"] == "farm-mysuru-01"
            )
            user.update({"farm_id": "farm-mysuru-01", "role": primary_role})

            calls = 0

            def insert_then_fail_on_second_tenant(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise RuntimeError("second PostgreSQL tenant audit unavailable")
                return append_audit(*args, **kwargs)

            with patch(
                "backend.server.append_audit",
                side_effect=insert_then_fail_on_second_tenant,
            ):
                with self.assertRaisesRegex(
                    RuntimeError, "second PostgreSQL tenant audit unavailable"
                ):
                    app.change_own_password(user, old_password, new_password, current_token)

            self.assertEqual(calls, 2)
            self.assertTrue(verify_password(
                old_password,
                app.conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()["password_hash"],
            ))
            self.assertFalse(verify_password(
                new_password,
                app.conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()["password_hash"],
            ))
            session_hashes = {
                row["token"] for row in app.conn.execute(
                    "SELECT token FROM sessions WHERE user_id = ?", (user_id,)
                ).fetchall()
            }
            self.assertEqual(
                session_hashes,
                {
                    hashlib.sha256(current_token.encode()).hexdigest(),
                    hashlib.sha256(other_token.encode()).hexdigest(),
                },
            )
            rolled_back_events = app.conn.execute(
                """SELECT COUNT(*) FROM audit_logs
                   WHERE actor_user_id = ? AND event_type = 'ACCOUNT_PASSWORD_CHANGED'""",
                (user_id,),
            ).fetchone()[0]
            self.assertEqual(rolled_back_events, 0)

            refreshed = app.authenticate_token(current_token)
            refreshed.update({"farm_id": "farm-mysuru-01", "role": primary_role})
            status, result = app.change_own_password(
                refreshed, old_password, new_password, current_token
            )
            self.assertEqual(status, 200, result)
            self.assertEqual(result["revoked_other_sessions"], 1)

            events = app.conn.execute(
                """SELECT farm_id, actor_role, details_json FROM audit_logs
                   WHERE actor_user_id = ? AND event_type = 'ACCOUNT_PASSWORD_CHANGED'
                   ORDER BY farm_id""",
                (user_id,),
            ).fetchall()
            self.assertEqual(
                [(event["farm_id"], event["actor_role"]) for event in events],
                [("farm-mysuru-01", "operator"), (farm_id, "technician")],
            )
            for event in events:
                details = json.loads(event["details_json"])
                self.assertEqual(details["revoked_other_sessions"], 1)
                self.assertNotIn(old_password, event["details_json"])
                self.assertNotIn(new_password, event["details_json"])
                self.assertNotIn(current_token, event["details_json"])
                self.assertNotIn(other_token, event["details_json"])

            remaining = app.conn.execute(
                "SELECT token FROM sessions WHERE user_id = ?", (user_id,)
            ).fetchall()
            self.assertEqual(
                [row["token"] for row in remaining],
                [hashlib.sha256(current_token.encode()).hexdigest()],
            )
            stored_hash = app.conn.execute(
                "SELECT password_hash FROM users WHERE id = ?", (user_id,)
            ).fetchone()["password_hash"]
            self.assertTrue(verify_password(new_password, stored_hash))
        finally:
            with app.lock, app.conn:
                app.conn.execute("DELETE FROM audit_logs WHERE actor_user_id = ?", (user_id,))
                app.conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
                app.conn.execute("DELETE FROM farm_memberships WHERE user_id = ?", (user_id,))
                app.conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
                app.conn.execute("DELETE FROM farms WHERE id = ?", (farm_id,))
            app.close()

    def test_postgres_rejects_sequence_reuse_with_different_payload(self):
        app = PondIQApp(db_path=DATABASE_URL, seed=False)
        app.actuation_enabled = False
        sequence_id = "pg-sequence-conflict-" + uuid.uuid4().hex
        try:
            status, accepted = app.ingest_telemetry(
                {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.1,
                 "source": "POSTGRES_SEQUENCE_TEST", "sequence_id": sequence_id},
                "postgres-test", "integrator",
            )
            self.assertEqual(status, 200)
            pond_before = dict(app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
            status, conflict = app.ingest_telemetry(
                {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 2.0,
                 "source": "POSTGRES_SEQUENCE_TEST", "sequence_id": sequence_id},
                "postgres-test", "integrator",
            )
            self.assertEqual(status, 409)
            self.assertEqual(conflict["code"], "SEQUENCE_REUSE_CONFLICT")
            self.assertEqual(dict(app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone()), pond_before)
            stored = app.conn.execute(
                "SELECT do_mg_l, payload_sha256 FROM readings WHERE device_id='dev-esp32-01' AND sequence_id = ?",
                (sequence_id,),
            ).fetchone()
            self.assertEqual(stored["do_mg_l"], accepted["reading"]["do_mg_l"])
            self.assertEqual(stored["payload_sha256"], accepted["reading"]["payload_sha256"])
        finally:
            app.close()

    def test_concurrent_postgres_workers_serialize_same_pond_observations(self):
        pond_id = "pg-order-" + uuid.uuid4().hex[:12]
        code = "PG-" + uuid.uuid4().hex[:8]
        source_pond = dict(self.connection.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        source_pond.update({"id": pond_id, "code": code, "name": "Postgres ordering test pond"})
        columns = list(source_pond)
        self.connection.execute(
            f"INSERT INTO ponds ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
            tuple(source_pond[column] for column in columns),
        )
        device_id = "pg-order-device-" + uuid.uuid4().hex[:10]
        self.connection.execute(
            """INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol,
               firmware_version, status, last_heartbeat, api_key, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (device_id, pond_id, "PG-" + uuid.uuid4().hex[:10], "DO_SENSOR", "HTTP",
             "test", "ONLINE", None, "", utc_now_iso()),
        )
        self.connection.commit()

        first = PondIQApp(db_path=DATABASE_URL, seed=False)
        second = PondIQApp(db_path=DATABASE_URL, seed=False)
        first.actuation_enabled = False
        second.actuation_enabled = False
        barrier = threading.Barrier(2)
        errors = []
        anchor = datetime.now(timezone.utc)
        older_at = (anchor + timedelta(seconds=10)).isoformat().replace("+00:00", "Z")
        newer_at = (anchor + timedelta(seconds=20)).isoformat().replace("+00:00", "Z")

        def submit(app, value, observed_at, sequence_id):
            try:
                barrier.wait(timeout=5)
                app.ingest_telemetry(
                    {"pond_id": pond_id, "device_id": device_id, "do_mg_l": value,
                     "source": "POSTGRES_CONCURRENCY_TEST", "observed_at": observed_at,
                     "sequence_id": sequence_id},
                    "postgres-concurrency", "integrator",
                )
            except Exception as exc:
                errors.append(exc)

        threads = [
            threading.Thread(target=submit, args=(first, 2.0, older_at, "pg-order-old-" + uuid.uuid4().hex)),
            threading.Thread(target=submit, args=(second, 6.4, newer_at, "pg-order-new-" + uuid.uuid4().hex)),
        ]
        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)
            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(errors, [])
            pond = first.conn.execute("SELECT current_do, last_reading_at FROM ponds WHERE id = ?", (pond_id,)).fetchone()
            self.assertEqual(pond["current_do"], 6.4)
            expected_newer = newer_at.replace("+00:00", "Z").split(".")[0] + "Z"
            self.assertEqual(pond["last_reading_at"], expected_newer)
        finally:
            first.close()
            second.close()
            self.connection.execute("DELETE FROM audit_logs WHERE pond_id = ?", (pond_id,))
            self.connection.execute("DELETE FROM ponds WHERE id = ?", (pond_id,))
            self.connection.commit()


    def test_manual_reading_and_pilot_enquiry_roundtrip_on_postgres(self):
        app = PondIQApp(db_path=DATABASE_URL, seed=False)
        deletion_token = "postgres-pilot-delete-token-" + uuid.uuid4().hex
        try:
            login = app.login("operator", "pondiq123")
            self.assertIsNotNone(login)
            actor = app.authenticate_token(login["token"])
            self.assertIsNotNone(actor)
            before_commands = app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
            pond_before = dict(app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
            status, result = app.ingest_telemetry(
                {
                    "pond_id": "pond-01",
                    "do_mg_l": 6.25,
                    "unit": "mg/L",
                    "source": "MANUAL_FIELD_ENTRY",
                    "measurement_method": "HANDHELD_DO_METER",
                    "measurement_note": "PostgreSQL adapter integration test",
                },
                actor["display_name"], actor["role"], actor_user_id=actor["id"],
            )
            self.assertEqual(status, 200, result)
            self.assertEqual(result["reading"]["quality_status"], "LIVE_UNVERIFIED")
            self.assertEqual(result["reading"]["calibration_status"], "UNKNOWN")
            self.assertEqual(result["reading"]["recorded_by_user_id"], actor["id"])
            stored = app.conn.execute(
                """SELECT device_id, source, measurement_method, recorded_by_user_id, measurement_note
                   FROM readings WHERE id = (SELECT MAX(id) FROM readings WHERE pond_id='pond-01')"""
            ).fetchone()
            self.assertIsNone(stored["device_id"])
            self.assertEqual(stored["source"], "MANUAL_FIELD_ENTRY")
            self.assertEqual(stored["measurement_method"], "HANDHELD_DO_METER")
            self.assertEqual(stored["recorded_by_user_id"], actor["id"])
            self.assertEqual(stored["measurement_note"], "PostgreSQL adapter integration test")
            self.assertEqual(app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0], before_commands)
            pond_after = dict(app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
            for field in ("mode", "aerator_commanded", "aerator_feedback", "runtime_hours", "energy_kwh", "fault_active", "fault_reason"):
                self.assertEqual(pond_after[field], pond_before[field], field)

            payload = {
                "contact_name": "PostgreSQL pilot test",
                "email": "postgres-pilot@example.test",
                "preferred_contact": "EMAIL",
                "district": "Mysuru",
                "farm_type": "HATCHERY",
                "pond_count": 2,
                "biggest_challenge": "DO_MONITORING",
                "consent": True,
            }
            token_hash = hashlib.sha256(deletion_token.encode("utf-8")).hexdigest()
            status, enquiry = app.create_pilot_enquiry(payload, token_hash)
            self.assertEqual(status, 201, enquiry)
            self.assertEqual(enquiry["status"], "NEW")
            rows = app.list_pilot_enquiries()
            self.assertTrue(any(item["id"] == enquiry["id"] for item in rows))
            status, deleted = app.delete_pilot_enquiry(enquiry["id"], deletion_token)
            self.assertEqual(status, 200, deleted)
            self.assertTrue(deleted["deleted"])
            self.assertFalse(any(item["id"] == enquiry["id"] for item in app.list_pilot_enquiries()))
        finally:
            app.close()

    def test_device_credential_migration_uses_postgres_introspection(self):
        device_id = "pg-device-test-" + uuid.uuid4().hex[:10]
        hardware_id = "PG-DEVICE-TEST-" + uuid.uuid4().hex[:10]
        self.connection.execute(
            """
            INSERT INTO devices
                (id, pond_id, hardware_id, device_type, protocol, firmware_version,
                 status, api_key, api_key_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                device_id,
                "pond-01",
                hardware_id,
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
            (device_id,),
        ).fetchone()
        self.assertEqual(device["api_key"], "")
        self.assertEqual(
            device["api_key_hash"],
            hash_device_api_key("legacy-plaintext-device-secret"),
        )
        self.connection.commit()


if __name__ == "__main__":
    unittest.main()
