import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from backend.server import PondIQApp


class TestTelemetryProvenance(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.env = patch.dict("os.environ", {"PONDIQ_ENV": "development", "PONDIQ_ENABLE_ACTUATION": "false"})
        self.env.start()
        self.app = PondIQApp(db_path=Path(self.tmpdir.name) / "pondiq.db")

    def tearDown(self):
        self.app.close()
        self.env.stop()
        self.tmpdir.cleanup()

    def ingest(self, **extra):
        payload = {"pond_id": "pond-01", "do_mg_l": 2.2, "source": "TEST_PROBE", **extra}
        return self.app.ingest_telemetry(payload, "probe-01", "integrator")

    def test_read_only_ingestion_records_risk_without_changing_actuator_state(self):
        before = self.app.conn.execute(
            "SELECT aerator_commanded, runtime_hours FROM ponds WHERE id='pond-01'"
        ).fetchone()
        command_count = self.app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        status, result = self.ingest(sequence_id="seq-read-only-1")
        after = self.app.conn.execute(
            "SELECT aerator_commanded, runtime_hours FROM ponds WHERE id='pond-01'"
        ).fetchone()
        self.assertEqual(status, 200)
        self.assertEqual(result["decision"]["risk_status"], "Critical")
        self.assertIn("no aerator command issued", result["decision"]["decision_reason"])
        self.assertEqual(tuple(before), tuple(after))
        self.assertEqual(command_count, self.app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0])
        self.assertEqual(result["reading"]["quality_status"], "LIVE_UNVERIFIED")

    def test_stale_measurement_is_flagged_and_not_treated_as_live(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat().replace("+00:00", "Z")
        status, result = self.ingest(observed_at=old, sequence_id="seq-stale-1")
        self.assertEqual(status, 200)
        self.assertEqual(result["reading"]["quality_status"], "STALE")
        self.assertIn("SENSOR_STALE", result["reading"]["quality_flags"])

    def test_sequence_replay_is_idempotent_and_does_not_reapply_side_effects(self):
        status, first = self.ingest(sequence_id="seq-replay-1")
        self.assertEqual(status, 200)
        readings_before = self.app.conn.execute("SELECT COUNT(*) FROM readings WHERE sequence_id='seq-replay-1'").fetchone()[0]
        status, replay = self.app.ingest_telemetry(
            {"pond_id": "pond-01", "do_mg_l": 9.0, "sequence_id": "seq-replay-1", "source": "TEST_PROBE"},
            "probe-01", "integrator",
        )
        readings_after = self.app.conn.execute("SELECT COUNT(*) FROM readings WHERE sequence_id='seq-replay-1'").fetchone()[0]
        self.assertEqual(status, 200)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(readings_before, 1)
        self.assertEqual(readings_after, 1)
        self.assertEqual(replay["reading"]["do_mg_l"], first["reading"]["do_mg_l"])

    def test_out_of_order_observation_is_retained_without_mutating_operational_state(self):
        # Use a controlled, slightly future-dated sequence within the API's 30s skew allowance.
        anchor = datetime.now(timezone.utc)
        newer_at = (anchor + timedelta(seconds=10)).isoformat().replace("+00:00", "Z")
        older_at = (anchor + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")
        between_at = (anchor + timedelta(seconds=7)).isoformat().replace("+00:00", "Z")
        recovery_at = (anchor + timedelta(seconds=15)).isoformat().replace("+00:00", "Z")

        self.app.conn.execute(
            """INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol,
               firmware_version, status, last_heartbeat, api_key, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("dev-esp32-01-alt", "pond-01", "TEST-ALT-01", "DO_SENSOR", "HTTP",
             "test", "ONLINE", None, "", datetime.now(timezone.utc).isoformat()),
        )
        self.app.conn.commit()
        status, newer = self.ingest(
            device_id="dev-esp32-01", do_mg_l=6.2, observed_at=newer_at,
            sequence_id="order-newer-1",
        )
        self.assertEqual(status, 200)
        self.assertFalse(newer.get("out_of_order", False))
        self.assertEqual(newer["pond"]["current_do"], 6.2)
        pond_before = dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        device_before = dict(self.app.conn.execute("SELECT status, last_heartbeat FROM devices WHERE id='dev-esp32-01-alt'").fetchone())
        side_effect_counts = {
            table: self.app.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("commands", "alerts", "audit_logs")
        }

        status, older = self.ingest(
            device_id="dev-esp32-01-alt", do_mg_l=2.1, observed_at=older_at,
            sequence_id="order-older-1",
        )
        self.assertEqual(status, 200)
        self.assertTrue(older["out_of_order"])
        self.assertEqual(older["reading"]["quality_status"], "OUT_OF_ORDER")
        self.assertIn("OUT_OF_ORDER", older["reading"]["quality_flags"])
        self.assertEqual(older["reading"]["do_mg_l"], 2.1)
        pond_after = dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        device_after = dict(self.app.conn.execute("SELECT status, last_heartbeat FROM devices WHERE id='dev-esp32-01-alt'").fetchone())
        self.assertEqual(pond_after, pond_before, "Older packet must not roll back pond state or last-reading timestamp")
        self.assertEqual(device_after, device_before, "Older packet must not refresh or downgrade device heartbeat/status")
        for table, count in side_effect_counts.items():
            self.assertEqual(self.app.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], count,
                             f"Out-of-order packet must not create {table} side effects")

        # A timestamp newer than the rejected packet but still older than the accepted
        # watermark must also be rejected; rejected packets cannot move that watermark.
        status, between = self.ingest(
            device_id="dev-esp32-01-alt", do_mg_l=2.4, observed_at=between_at,
            sequence_id="order-between-1",
        )
        self.assertEqual(status, 200)
        self.assertTrue(between["out_of_order"])
        self.assertEqual(between["reading"]["quality_status"], "OUT_OF_ORDER")
        self.assertEqual(dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone()), pond_before)

        status, recovered = self.ingest(
            device_id="dev-esp32-01", do_mg_l=5.8, observed_at=recovery_at,
            sequence_id="order-recovery-1",
        )
        self.assertEqual(status, 200)
        self.assertFalse(recovered["out_of_order"])
        self.assertEqual(recovered["pond"]["current_do"], 5.8)
        self.assertEqual(recovered["reading"]["quality_status"], "LIVE_UNVERIFIED")

    def test_sequence_replay_does_not_repeat_alert_command_or_audit_side_effects(self):
        status, first = self.ingest(sequence_id="seq-replay-effects-1")
        self.assertEqual(status, 200)
        before = {
            table: self.app.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("readings", "commands", "alerts", "audit_logs")
        }
        pond_before = dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        status, replay = self.app.ingest_telemetry(
            {"pond_id": "pond-01", "do_mg_l": 9.0, "sequence_id": "seq-replay-effects-1", "source": "TEST_PROBE"},
            "probe-01", "integrator",
        )
        self.assertEqual(status, 200)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["reading"]["do_mg_l"], first["reading"]["do_mg_l"])
        for table, count in before.items():
            self.assertEqual(self.app.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], count)
        self.assertEqual(dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone()), pond_before)

    def test_seeded_demo_readings_are_explicitly_synthetic(self):
        row = self.app.conn.execute(
            "SELECT quality_status, calibration_status, quality_flags FROM readings WHERE device_id='dev-esp32-01' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(row["quality_status"], "SYNTHETIC")
        self.assertEqual(row["calibration_status"], "SYNTHETIC")
        self.assertIn("SYNTHETIC_SEED_DATA", row["quality_flags"])

    def test_timezone_is_required_for_device_observation_timestamp(self):
        status, result = self.ingest(observed_at="2026-12-06T10:00:00", sequence_id="seq-naive-1")
        self.assertEqual(status, 400)
        self.assertIn("timezone", result["error"])


if __name__ == "__main__":
    unittest.main()
