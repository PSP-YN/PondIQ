import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backend.database as database
from backend.database import SCHEMA_VERSION, init_db


class TestDatabaseSchemaVersioning(unittest.TestCase):
    def test_migration_registry_is_ordered_and_contiguous(self):
        versions = [version for version, _description, _apply in database.MIGRATIONS]
        self.assertEqual(versions, list(range(1, SCHEMA_VERSION + 1)))

    def test_pre_versioned_legacy_fixture_upgrades_through_entire_registry_without_data_loss(self):
        fixture = Path(__file__).parent / "fixtures" / "migrations" / "v0_pre_versioned.sql"
        self.assertTrue(fixture.is_file(), f"Missing frozen historical fixture: {fixture}")

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pre-versioned.db"
            legacy = sqlite3.connect(path)
            try:
                legacy.executescript(fixture.read_text())
                self.assertEqual(legacy.execute("PRAGMA user_version").fetchone()[0], 0)
                self.assertIsNone(
                    legacy.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
                    ).fetchone()
                )
                self.assertNotIn("expires_at", {
                    row[1] for row in legacy.execute("PRAGMA table_info(sessions)").fetchall()
                })
                self.assertNotIn("farm_id", {
                    row[1] for row in legacy.execute("PRAGMA table_info(audit_logs)").fetchall()
                })
            finally:
                legacy.close()

            upgraded = init_db(path, seed=False)
            try:
                self.assertEqual(
                    upgraded.execute("PRAGMA user_version").fetchone()[0],
                    SCHEMA_VERSION,
                )
                history = upgraded.execute(
                    "SELECT version, description FROM schema_migrations ORDER BY version"
                ).fetchall()
                self.assertEqual(
                    [row["version"] for row in history],
                    list(range(1, SCHEMA_VERSION + 1)),
                )
                self.assertEqual(
                    history[-1]["description"],
                    database.MIGRATIONS[-1][1],
                )

                membership = upgraded.execute(
                    "SELECT user_id, farm_id, role FROM farm_memberships"
                ).fetchone()
                self.assertEqual(
                    (membership["user_id"], membership["farm_id"], membership["role"]),
                    ("usr-legacy-fixture", "farm-mysuru-01", "admin"),
                )

                session = upgraded.execute(
                    "SELECT expires_at FROM sessions WHERE user_id = ?",
                    ("usr-legacy-fixture",),
                ).fetchone()
                self.assertIsNotNone(session["expires_at"])
                self.assertLess(session["expires_at"], database.utc_now_iso())

                device = upgraded.execute(
                    "SELECT api_key, api_key_hash, sensor_vendor FROM devices WHERE id = ?",
                    ("dev-esp32-01",),
                ).fetchone()
                self.assertEqual(device["api_key"], "")
                self.assertEqual(
                    device["api_key_hash"],
                    database.hash_device_api_key("fixture-only-legacy-device-key"),
                )
                self.assertIsNone(device["sensor_vendor"])

                pond = upgraded.execute(
                    "SELECT aerator_feedback FROM ponds WHERE id = ?",
                    ("pond-legacy-fixture",),
                ).fetchone()
                self.assertEqual(pond["aerator_feedback"], "UNVERIFIED")

                reading = upgraded.execute(
                    """SELECT do_mg_l, aerator_feedback, observed_at, received_at,
                              observed_at_source, measurement_unit, quality_status,
                              calibration_status, salinity_ppt, measurement_method,
                              recorded_by_user_id
                       FROM readings WHERE pond_id = ?""",
                    ("pond-legacy-fixture",),
                ).fetchone()
                self.assertEqual(reading["do_mg_l"], 3.2)
                self.assertEqual(reading["aerator_feedback"], "UNVERIFIED")
                self.assertEqual(reading["observed_at"], "2026-12-01T00:00:00Z")
                self.assertEqual(reading["received_at"], "2026-12-01T00:00:00Z")
                self.assertEqual(reading["observed_at_source"], "LEGACY_RECEIVED_TIME")
                self.assertEqual(reading["measurement_unit"], "mg/L")
                self.assertEqual(reading["quality_status"], "SYNTHETIC")
                self.assertEqual(reading["calibration_status"], "SYNTHETIC")
                self.assertIsNone(reading["salinity_ppt"])
                self.assertEqual(reading["measurement_method"], "UNSPECIFIED")
                self.assertIsNone(reading["recorded_by_user_id"])

                calibration = upgraded.execute(
                    """SELECT verification_status, sensor_vendor, sensor_model
                       FROM calibrations c JOIN devices d ON d.id = c.device_id
                       WHERE c.device_id = ?""",
                    ("dev-esp32-01",),
                ).fetchone()
                self.assertEqual(calibration["verification_status"], "SYNTHETIC")
                self.assertIsNone(calibration["sensor_vendor"])
                self.assertIsNone(calibration["sensor_model"])

                command = upgraded.execute(
                    "SELECT feedback_state, confirmed_at FROM commands WHERE pond_id = ?",
                    ("pond-legacy-fixture",),
                ).fetchone()
                self.assertEqual(command["feedback_state"], "UNVERIFIED")
                self.assertIsNone(command["confirmed_at"])

                audit = upgraded.execute(
                    """SELECT farm_id, actor_user_id, actor_device_id
                       FROM audit_logs WHERE event_type = 'LEGACY_FIXTURE_EVENT'"""
                ).fetchone()
                self.assertEqual(audit["farm_id"], "farm-mysuru-01")
                self.assertIsNone(audit["actor_user_id"])
                self.assertIsNone(audit["actor_device_id"])

                self.assertEqual(
                    upgraded.execute("SELECT COUNT(*) FROM user_mfa").fetchone()[0],
                    0,
                )
                self.assertEqual(
                    upgraded.execute("SELECT COUNT(*) FROM auth_challenges").fetchone()[0],
                    0,
                )
                self.assertEqual(
                    upgraded.execute("SELECT COUNT(*) FROM mfa_recovery_codes").fetchone()[0],
                    0,
                )
                self.assertEqual(
                    upgraded.execute("SELECT COUNT(*) FROM pilot_enquiries").fetchone()[0],
                    0,
                )
                self.assertEqual(
                    upgraded.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )
            finally:
                upgraded.close()

    def test_user_version_without_matching_history_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "inconsistent.db"
            raw = sqlite3.connect(path)
            raw.execute(
                "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, description TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            raw.execute("PRAGMA user_version = 1")
            raw.commit()
            raw.close()

            with self.assertRaisesRegex(RuntimeError, "migration history is inconsistent"):
                init_db(path, seed=False)

            check = sqlite3.connect(path)
            try:
                self.assertEqual(check.execute("PRAGMA user_version").fetchone()[0], 1)
                self.assertIsNone(
                    check.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='farms'"
                    ).fetchone()
                )
            finally:
                check.close()

    def test_fresh_database_records_schema_version_and_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pondiq.db"
            conn = init_db(path, seed=False)
            try:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                audit_columns = database._table_columns(conn, "audit_logs")
                self.assertIn("actor_user_id", audit_columns)
                self.assertIn("actor_device_id", audit_columns)
                audit_indexes = {
                    row["name"] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='audit_logs'"
                    ).fetchall()
                }
                self.assertIn("idx_audit_actor_user", audit_indexes)
                self.assertIn("idx_audit_actor_device", audit_indexes)
                migrations = conn.execute(
                    "SELECT version, description FROM schema_migrations ORDER BY version"
                ).fetchall()
                self.assertEqual([row["version"] for row in migrations], list(range(1, SCHEMA_VERSION + 1)))
                self.assertEqual(migrations[-1]["description"], database.MIGRATIONS[-1][1])
            finally:
                conn.close()

    def test_existing_v3_database_upgrades_sensor_metadata_and_marks_seed_calibration_synthetic(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v3.db"
            released_migrations = database.MIGRATIONS
            with patch.object(database, "MIGRATIONS", released_migrations[:3]):
                legacy = init_db(path, seed=False)
                try:
                    self.assertEqual(legacy.execute("PRAGMA user_version").fetchone()[0], 3)
                    columns = database._table_columns(legacy, "calibrations")
                    self.assertNotIn("verification_status", columns)
                    legacy.execute("PRAGMA foreign_keys = OFF")
                    legacy.execute(
                        """INSERT INTO calibrations (
                            device_id, pond_id, parameter, offset_value, reference_value,
                            measured_value, performed_by, notes, calibrated_at
                        ) VALUES ('dev-esp32-01', 'pond-01', 'DO (mg/L)', 0.1, 8.0, 7.9,
                                  'Seed technician', 'Legacy synthetic fixture', '2026-12-01T00:00:00Z')"""
                    )
                    legacy.commit()
                finally:
                    legacy.close()

            upgraded = init_db(path, seed=False)
            try:
                self.assertEqual(upgraded.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertIn("salinity_ppt", database._table_columns(upgraded, "readings"))
                self.assertIn("sensor_vendor", database._table_columns(upgraded, "devices"))
                self.assertIn("evidence_ref", database._table_columns(upgraded, "calibrations"))
                statuses = upgraded.execute(
                    "SELECT DISTINCT verification_status FROM calibrations WHERE device_id LIKE 'dev-esp32-0%'"
                ).fetchall()
                self.assertEqual({row["verification_status"] for row in statuses}, {"SYNTHETIC"})
            finally:
                upgraded.close()

    def test_existing_v5_audit_rows_upgrade_without_invented_actor_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v5-audit.db"
            released_migrations = database.MIGRATIONS
            with patch.object(database, "MIGRATIONS", released_migrations[:5]):
                legacy = init_db(path, seed=False)
                try:
                    legacy.execute(
                        "INSERT INTO farms (id, name, location, district, hatchery_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        ("farm-legacy-audit", "Legacy audit farm", "Test", "Test", "Freshwater", "2026-12-01T00:00:00Z"),
                    )
                    legacy.execute(
                        """INSERT INTO audit_logs (farm_id, event_type, actor_name, actor_role, summary, details_json, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        ("farm-legacy-audit", "LEGACY_EVENT", "Former Operator", "operator", "Historical event", "{}", "2026-12-01T00:00:00Z"),
                    )
                    legacy.commit()
                    self.assertEqual(legacy.execute("PRAGMA user_version").fetchone()[0], 5)
                finally:
                    legacy.close()

            upgraded = init_db(path, seed=False)
            try:
                row = upgraded.execute(
                    "SELECT actor_user_id, actor_device_id FROM audit_logs WHERE event_type='LEGACY_EVENT'"
                ).fetchone()
                self.assertIsNone(row["actor_user_id"])
                self.assertIsNone(row["actor_device_id"])
                self.assertEqual(upgraded.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            finally:
                upgraded.close()


    def test_mfa_migration_adds_isolated_factor_challenge_and_recovery_tables(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mfa.db"
            conn = init_db(path, seed=False)
            try:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 8)
                tables = {
                    row["name"] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                self.assertTrue({"user_mfa", "auth_challenges", "mfa_recovery_codes"}.issubset(tables))
                factor_columns = database._table_columns(conn, "user_mfa")
                self.assertTrue({
                    "secret_ciphertext", "secret_key_version", "pending_secret_ciphertext",
                    "pending_secret_key_version", "pending_expires_at", "enabled_at",
                    "last_totp_step", "updated_at",
                }.issubset(factor_columns))
                challenge_columns = database._table_columns(conn, "auth_challenges")
                self.assertTrue({"token_hash", "user_id", "expires_at", "consumed_at", "failed_attempts"}.issubset(challenge_columns))
                recovery_columns = database._table_columns(conn, "mfa_recovery_codes")
                self.assertTrue({"user_id", "code_hash", "created_at", "used_at"}.issubset(recovery_columns))
                migration = conn.execute(
                    "SELECT description FROM schema_migrations WHERE version = 7"
                ).fetchone()
                self.assertEqual(migration["description"], database.MIGRATIONS[6][1])
            finally:
                conn.close()

    def test_existing_v6_database_upgrades_to_mfa_schema_without_enabling_any_account(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v6.db"
            released_migrations = database.MIGRATIONS
            with patch.object(database, "MIGRATIONS", released_migrations[:6]):
                legacy = init_db(path, seed=False)
                try:
                    self.assertEqual(legacy.execute("PRAGMA user_version").fetchone()[0], 6)
                    legacy.execute(
                        "INSERT INTO farms (id, name, location, district, hatchery_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        ("farm-mfa-test", "MFA test farm", "Test", "Test", "Freshwater", "2026-12-07T00:00:00Z"),
                    )
                    legacy.execute(
                        "INSERT INTO users (id, username, display_name, role, password_hash, active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        ("user-mfa-test", "mfa-test", "MFA Test", "owner", "not-a-real-hash", 1, "2026-12-07T00:00:00Z"),
                    )
                    legacy.commit()
                finally:
                    legacy.close()

            upgraded = init_db(path, seed=False)
            try:
                self.assertEqual(upgraded.execute("PRAGMA user_version").fetchone()[0], 8)
                self.assertIsNone(upgraded.execute(
                    "SELECT user_id FROM user_mfa WHERE user_id = ?", ("user-mfa-test",)
                ).fetchone())
                self.assertEqual(upgraded.execute("SELECT COUNT(*) FROM auth_challenges").fetchone()[0], 0)
                self.assertEqual(upgraded.execute("SELECT COUNT(*) FROM mfa_recovery_codes").fetchone()[0], 0)
            finally:
                upgraded.close()


    def test_v8_adds_manual_reading_provenance_and_pilot_enquiry_privacy_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            conn = init_db(Path(directory) / "operator-workflows.db", seed=False)
            try:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 8)
                reading_columns = database._table_columns(conn, "readings")
                self.assertTrue({"measurement_method", "recorded_by_user_id", "measurement_note"}.issubset(reading_columns))
                lead_columns = database._table_columns(conn, "pilot_enquiries")
                self.assertTrue({"contact_name", "phone", "email", "preferred_contact", "consent_at", "deletion_token_hash", "status"}.issubset(lead_columns))
                self.assertNotIn("deletion_token", lead_columns)
                migration = conn.execute("SELECT description FROM schema_migrations WHERE version = 8").fetchone()
                self.assertEqual(migration["description"], database.MIGRATIONS[7][1])
            finally:
                conn.close()

    def test_mfa_persistence_enforces_user_foreign_keys_and_factor_pair_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            conn = init_db(Path(directory) / "constraints.db", seed=False)
            try:
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(
                        "INSERT INTO auth_challenges (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                        ("challenge-hash", "missing-user", "2026-12-07T00:00:00Z", "2026-12-07T00:05:00Z"),
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(
                        "INSERT INTO user_mfa (user_id, secret_ciphertext, created_at, updated_at) VALUES (?, ?, ?, ?)",
                        ("missing-user", "ciphertext", "2026-12-07T00:00:00Z", "2026-12-07T00:00:00Z"),
                    )
            finally:
                conn.close()

    def test_reopening_database_does_not_duplicate_migration_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pondiq.db"
            first = init_db(path, seed=False)
            first.close()
            second = init_db(path, seed=False)
            try:
                self.assertEqual(
                    second.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0],
                    SCHEMA_VERSION,
                )
                self.assertEqual(second.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            finally:
                second.close()

    def test_schema_bootstrap_rolls_back_all_ddl_when_a_statement_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rollback.db"
            broken_script = (
                "CREATE TABLE transaction_probe (id INTEGER PRIMARY KEY);" + "\n"
                "THIS IS NOT VALID SQL;" + "\n"
            )
            with patch.object(database, "SCHEMA_SQL", broken_script):
                with self.assertRaises(sqlite3.OperationalError):
                    init_db(path, seed=False)

            check = sqlite3.connect(path)
            try:
                self.assertIsNone(
                    check.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='transaction_probe'"
                    ).fetchone()
                )
                self.assertIsNone(
                    check.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
                    ).fetchone()
                )
                self.assertEqual(check.execute("PRAGMA user_version").fetchone()[0], 0)
            finally:
                check.close()

    def test_newer_schema_version_is_rejected_before_schema_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "future.db"
            raw = sqlite3.connect(path)
            raw.execute("PRAGMA user_version = 999")
            raw.commit()
            raw.close()

            with self.assertRaisesRegex(RuntimeError, "newer than this application supports"):
                init_db(path, seed=False)

            check = sqlite3.connect(path)
            try:
                self.assertEqual(check.execute("PRAGMA user_version").fetchone()[0], 999)
                self.assertIsNone(
                    check.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'farms'"
                    ).fetchone()
                )
            finally:
                check.close()


if __name__ == "__main__":
    unittest.main()
