import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.server import PondIQApp

from backend.sensors.ysi_gateway import GatewayOutbox, flush_outbox, post_observation, read_ysi_sample


class TestYsiGateway(unittest.TestCase):
    def test_reads_only_the_documented_input_register_block_and_builds_canonical_payload(self):
        client = MagicMock()
        response = MagicMock()
        response.isError.return_value = False
        response.registers = [0x40A8, 0x0000, 0x0000, 0x0000, 0x41DC, 0x0000]
        client.read_input_registers.return_value = response
        salinity_response = MagicMock()
        salinity_response.isError.return_value = False
        salinity_response.registers = [0x0000, 0x0000]
        client.read_holding_registers.return_value = salinity_response

        payload = read_ysi_sample(
            client,
            pond_id="pond-01",
            device_id="device-01",
            sensor_serial="YSI-123",
            slave_address=1,
            observed_at="2026-12-06T10:00:00Z",
            sequence_id="sample-1",
            expected_salinity_ppt=0.0,
        )

        client.read_holding_registers.assert_called_once_with(address=0x0400, count=2, slave=1)
        client.read_input_registers.assert_called_once_with(address=2, count=6, slave=1)
        self.assertEqual(payload["measurements"][0]["value"], 5.25)
        self.assertEqual(payload["environment"]["temperature_c"], 27.5)
        self.assertEqual(payload["sensor"]["serial_number"], "YSI-123")
        self.assertEqual(payload["sequence_id"], "sample-1")
        self.assertEqual(payload["measurements"][0]["quality"], "UNSPECIFIED")
        self.assertEqual(payload["environment"]["salinity_ppt"], 0.0)

    def test_ysi_sample_ingests_as_live_unverified_and_preserves_synthetic_calibration_label(self):
        client = MagicMock()
        response = MagicMock()
        response.isError.return_value = False
        response.registers = [0x40A8, 0x0000, 0x0000, 0x0000, 0x41DC, 0x0000]
        client.read_input_registers.return_value = response
        salinity_response = MagicMock()
        salinity_response.isError.return_value = False
        salinity_response.registers = [0x0000, 0x0000]
        client.read_holding_registers.return_value = salinity_response
        observed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        payload = read_ysi_sample(
            client,
            pond_id="pond-01",
            device_id="dev-esp32-01",
            sensor_serial="YSI-123",
            observed_at=observed_at,
            sequence_id="ysi-integration-001",
            expected_salinity_ppt=0.0,
        )

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "PONDIQ_ENV": "development",
            "PONDIQ_ENABLE_ACTUATION": "false",
        }):
            app = PondIQApp(db_path=Path(directory) / "pondiq.db")
            try:
                status, result = app.ingest_telemetry(payload, "SITE-GATEWAY-001", "integrator")
                self.assertEqual(status, 200, result)
                reading = app.conn.execute(
                    "SELECT do_mg_l, temp_c, salinity_ppt, source, quality_status, quality_flags, calibration_status "
                    "FROM readings WHERE sequence_id = 'ysi-integration-001'"
                ).fetchone()
                self.assertAlmostEqual(reading["do_mg_l"], 5.25)
                self.assertAlmostEqual(reading["temp_c"], 27.5)
                self.assertAlmostEqual(reading["salinity_ppt"], 0.0)
                self.assertEqual(reading["source"], "YSI_ODO_RTU_MODBUS_INPUT_REGISTERS")
                self.assertEqual(reading["quality_status"], "LIVE_UNVERIFIED")
                self.assertIn("SENSOR_QUALITY_UNSPECIFIED", reading["quality_flags"])
                self.assertEqual(reading["calibration_status"], "SYNTHETIC")
                device = app.conn.execute(
                    "SELECT sensor_vendor, sensor_model, sensor_serial FROM devices WHERE id='dev-esp32-01'"
                ).fetchone()
                self.assertEqual(device["sensor_vendor"], "YSI (Xylem)")
                self.assertEqual(device["sensor_serial"], "YSI-123")
            finally:
                app.close()

    def test_rejects_missing_or_mismatched_ysi_salinity_before_reading_do(self):
        client = MagicMock()
        response = MagicMock()
        response.isError.return_value = False
        response.registers = [0x40A8, 0, 0, 0, 0x41DC, 0]
        client.read_input_registers.return_value = response
        salinity_response = MagicMock()
        salinity_response.isError.return_value = False
        salinity_response.registers = [0x3F80, 0]  # 1.0 ppt
        client.read_holding_registers.return_value = salinity_response
        with self.assertRaisesRegex(ValueError, "salinity mismatch"):
            read_ysi_sample(client, pond_id="p", device_id="d", sensor_serial="s", expected_salinity_ppt=0.0)
        client.read_input_registers.assert_not_called()

    def test_rejects_missing_salinity_configuration(self):
        with patch.dict(os.environ, {
            "PONDIQ_API_URL": "https://api.example.com",
            "PONDIQ_DEVICE_KEY": "key",
            "PONDIQ_POND_ID": "pond",
            "PONDIQ_DEVICE_ID": "device",
            "PONDIQ_SENSOR_SERIAL": "serial",
        }, clear=True):
            self.assertEqual(__import__("backend.sensors.ysi_gateway", fromlist=["run_from_environment"]).run_from_environment(), 2)

    def test_rejects_modbus_exception_and_incomplete_register_block(self):
        client = MagicMock()
        response = MagicMock()
        response.isError.return_value = True
        client.read_input_registers.return_value = response
        salinity_response = MagicMock()
        salinity_response.isError.return_value = False
        salinity_response.registers = [0, 0]
        client.read_holding_registers.return_value = salinity_response
        with self.assertRaisesRegex(RuntimeError, "read failed"):
            read_ysi_sample(client, pond_id="p", device_id="d", sensor_serial="s", expected_salinity_ppt=0.0)

        response.isError.return_value = False
        response.registers = [1, 2]
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            read_ysi_sample(client, pond_id="p", device_id="d", sensor_serial="s", expected_salinity_ppt=0.0)

    def test_outbox_persists_payloads_until_acknowledged_and_reopens(self):
        payload = {"sequence_id": "stable-sequence", "do": 5.2}
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "outbox.sqlite3")
            outbox = GatewayOutbox(path, max_pending=2)
            outbox.enqueue(payload)
            outbox.failed("stable-sequence", "temporary network failure")
            outbox.close()

            reopened = GatewayOutbox(path, max_pending=2)
            self.assertEqual(reopened.size(), 1)
            self.assertEqual(reopened.pending()[0], ("stable-sequence", payload))
            reopened.delivered("stable-sequence")
            self.assertEqual(reopened.size(), 0)
            reopened.close()

    def test_outbox_refuses_to_discard_when_full(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = GatewayOutbox(str(Path(directory) / "outbox.sqlite3"), max_pending=1)
            outbox.enqueue({"sequence_id": "one"})
            with self.assertRaisesRegex(RuntimeError, "outbox is full"):
                outbox.enqueue({"sequence_id": "two"})
            outbox.close()

    @patch("backend.sensors.ysi_gateway.post_observation")
    def test_flush_outbox_retains_failed_and_later_observations(self, post):
        post.side_effect = RuntimeError("API unavailable")
        with tempfile.TemporaryDirectory() as directory:
            outbox = GatewayOutbox(str(Path(directory) / "outbox.sqlite3"))
            outbox.enqueue({"sequence_id": "first", "measurements": [{"quality": "UNSPECIFIED"}]})
            outbox.enqueue({"sequence_id": "second", "measurements": [{"quality": "UNSPECIFIED"}]})
            with self.assertRaisesRegex(RuntimeError, "API unavailable"):
                flush_outbox(outbox, "https://api.example.com", "device-key")
            self.assertEqual(outbox.size(), 2)
            outbox.close()

    def test_refuses_insecure_remote_api_urls(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            post_observation("http://pondiq.example.com", "secret", {})
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            post_observation("http://127.0.0.1.evil.test", "secret", {})
        with self.assertRaisesRegex(ValueError, "embedded credentials"):
            post_observation("https://user:pass@api.example.com", "secret", {})

    @patch("backend.sensors.ysi_gateway.urlopen")
    def test_posts_with_device_scoped_key(self, urlopen):
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"ok":true}'
        context = MagicMock()
        context.__enter__.return_value = response
        urlopen.return_value = context
        result = post_observation("https://api.example.com", "device-secret", {"sequence_id": "s"})
        self.assertEqual(result, {"ok": True})
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("X-device-key"), "device-secret")
        self.assertTrue(request.full_url.endswith("/api/telemetry"))


if __name__ == "__main__":
    unittest.main()
