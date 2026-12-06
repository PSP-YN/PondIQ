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
