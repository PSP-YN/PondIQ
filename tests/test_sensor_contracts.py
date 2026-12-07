import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from backend.sensors import (
    ObservationError,
    normalize_modbus_registers,
    normalize_observation_payload,
    normalize_ysi_odo_rtu_registers,
)
from backend.server import PondIQApp


def observation(**overrides):
    payload = {
        "schema_version": "1.0",
        "pond_id": "pond-01",
        "device_id": "dev-esp32-01",
        "sequence_id": "gateway-0001",
        "observed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": "SENSOR_GATEWAY",
        "sensor": {
            "vendor": "Example Instruments",
            "model": "DO-485",
            "serial_number": "DO-12345",
            "interface": "MODBUS_RTU",
        },
        "measurements": [{
            "parameter": "dissolved_oxygen",
            "value": 5.25,
            "unit": "mg/L",
            "quality": "GOOD",
        }],
        "environment": {"temperature_c": 27.5},
    }
    payload.update(overrides)
    return payload


class TestSensorContracts(unittest.TestCase):
    def test_normalizes_mg_l_and_metadata(self):
        result = normalize_observation_payload(observation())
        self.assertEqual(result["do_mg_l"], 5.25)
        self.assertEqual(result["unit"], "mg/L")
        self.assertEqual(result["sensor_vendor"], "Example Instruments")
        self.assertEqual(result["sensor_quality"], "GOOD")

    def test_converts_micrograms_per_litre_before_range_check(self):
        payload = observation()
        payload["measurements"][0].update(value=5250, unit="ug/L")
        self.assertEqual(normalize_observation_payload(payload)["do_mg_l"], 5.25)

    def test_canonical_range_covers_ysi_odo_rtu_full_0_to_50_mg_l_specification(self):
        payload = observation()
        payload["measurements"][0]["value"] = 40
        self.assertEqual(normalize_observation_payload(payload)["do_mg_l"], 40)
        payload["measurements"][0].update(value=50000, unit="ug/L")
        self.assertEqual(normalize_observation_payload(payload)["do_mg_l"], 50)

    def test_rejects_invalid_units_and_timezone_naive_timestamps(self):
        payload = observation()
        payload["measurements"][0]["unit"] = "ppm"
        with self.assertRaises(ObservationError):
            normalize_observation_payload(payload)
        payload = observation(observed_at="2026-12-06T10:00:00")
        with self.assertRaisesRegex(ObservationError, "timezone"):
            normalize_observation_payload(payload)

    def test_rejects_duplicate_do_measurements_and_out_of_range_values(self):
        payload = observation()
        payload["measurements"].append(payload["measurements"][0].copy())
        with self.assertRaisesRegex(ObservationError, "exactly one"):
            normalize_observation_payload(payload)
        payload = observation()
        payload["measurements"][0]["value"] = 51
        with self.assertRaises(ObservationError):
            normalize_observation_payload(payload)

    def test_ysi_odo_rtu_profile_decodes_manufacturer_input_register_float_pairs(self):
        # Manufacturer map: input registers 0x0002-0x0003 = DO mg/L;
        # 0x0006-0x0007 = water temperature °C. IEEE-754 big-endian.
        registers = {
            0x0002: 0x40A8, 0x0003: 0x0000,  # 5.25 mg/L
            0x0006: 0x41DC, 0x0007: 0x0000,  # 27.5 °C
        }
        result = normalize_ysi_odo_rtu_registers(
            registers,
            pond_id="pond-01",
            device_id="dev-esp32-01",
            sequence_id="ysi-0001",
            observed_at="2026-12-06T10:00:00Z",
            sensor_serial="YSI-123",
            salinity_ppt=0.0,
        )
        self.assertEqual(result["do_mg_l"], 5.25)
        self.assertEqual(result["temp_c"], 27.5)
        self.assertEqual(result["sensor_vendor"], "YSI (Xylem)")
        self.assertEqual(result["sensor_model"], "ODO RTU")
        self.assertEqual(result["source"], "YSI_ODO_RTU_MODBUS_INPUT_REGISTERS")
        self.assertEqual(result["modbus_function_code"], 4)
        self.assertEqual(result["salinity_ppt"], 0.0)

    def test_ysi_odo_rtu_profile_rejects_missing_invalid_and_nonfinite_registers(self):
        with self.assertRaisesRegex(ObservationError, "requires registers"):
            normalize_ysi_odo_rtu_registers(
                {0x0002: 0x40A8, 0x0003: 0, 0x0006: 0x41DC},
                pond_id="pond-01", device_id="dev-esp32-01",
                sequence_id="ysi-missing", observed_at="2026-12-06T10:00:00Z", salinity_ppt=0.0,
            )
        with self.assertRaisesRegex(ObservationError, "unsigned 16-bit"):
            normalize_ysi_odo_rtu_registers(
                {0x0002: -1, 0x0003: 0, 0x0006: 0x41DC, 0x0007: 0},
                pond_id="pond-01", device_id="dev-esp32-01",
                sequence_id="ysi-invalid", observed_at="2026-12-06T10:00:00Z", salinity_ppt=0.0,
            )
        with self.assertRaisesRegex(ObservationError, "non-finite"):
            normalize_ysi_odo_rtu_registers(
                {0x0002: 0x7F80, 0x0003: 0, 0x0006: 0x41DC, 0x0007: 0},
                pond_id="pond-01", device_id="dev-esp32-01",
                sequence_id="ysi-nan", observed_at="2026-12-06T10:00:00Z", salinity_ppt=0.0,
            )

    def test_ysi_odo_t_rejects_temperature_outside_do_compensation_range(self):
        registers = {0x0002: 0x40A8, 0x0003: 0, 0x0006: 0x424C, 0x0007: 0}  # 51 °C
        with self.assertRaisesRegex(ObservationError, "compensation range"):
            normalize_ysi_odo_rtu_registers(
                registers, pond_id="p", device_id="d", sequence_id="ysi-hot",
                observed_at="2026-12-06T10:00:00Z", salinity_ppt=0.0,
            )

    def test_modbus_adapter_scales_do_and_decodes_signed_temperature(self):
        result = normalize_modbus_registers(
            {100: 525, 101: 0xFFCE},
            pond_id="pond-01",
            device_id="dev-esp32-01",
            sequence_id="modbus-1",
            observed_at="2026-12-06T10:00:00Z",
            sensor_vendor="Example",
            sensor_model="M-1",
            sensor_serial="S-1",
            do_register=100,
            do_scale=0.01,
            temperature_register=101,
            temperature_scale=0.1,
        )
        self.assertEqual(result["do_mg_l"], 5.25)
        self.assertAlmostEqual(result["temp_c"], -5.0)


class TestSensorIngestion(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "PONDIQ_ENV": "development",
            "PONDIQ_ENABLE_ACTUATION": "false",
        })
        self.env.start()
        self.app = PondIQApp(db_path=Path(self.tmpdir.name) / "pondiq.db")

    def tearDown(self):
        self.app.close()
        self.env.stop()
        self.tmpdir.cleanup()

    def test_canonical_observation_binds_sensor_identity_to_registered_device(self):
        status, result = self.app.ingest_telemetry(observation(), "gateway", "integrator")
        self.assertEqual(status, 200, result)
        device = self.app.conn.execute(
            "SELECT sensor_vendor, sensor_model, sensor_serial, sensor_interface FROM devices WHERE id='dev-esp32-01'"
        ).fetchone()
        self.assertEqual(device["sensor_vendor"], "Example Instruments")
        self.assertEqual(device["sensor_serial"], "DO-12345")
        self.assertEqual(result["reading"]["unit"], "mg/L")

    def test_canonical_observation_cannot_claim_another_ponds_device(self):
        payload = observation(device_id="dev-esp32-02")
        status, result = self.app.ingest_telemetry(payload, "gateway", "integrator")
        self.assertEqual(status, 404)
        self.assertIn("Device not found", result["error"])

    def test_sensor_bad_quality_is_invalid_not_a_good_do_reading(self):
        payload = observation()
        payload["sequence_id"] = "bad-quality-1"
        payload["measurements"][0]["quality"] = "BAD"
        status, result = self.app.ingest_telemetry(payload, "gateway", "integrator")
        self.assertEqual(status, 200, result)
        self.assertEqual(result["reading"]["quality_status"], "INVALID")
        self.assertIn("SENSOR_QUALITY_BAD", result["reading"]["quality_flags"])

    def test_conflicting_sensor_identity_is_rejected(self):
        self.app.ingest_telemetry(observation(), "gateway", "integrator")
        payload = observation()
        payload["sequence_id"] = "identity-conflict-1"
        payload["sensor"]["serial_number"] = "DIFFERENT-SERIAL"
        status, result = self.app.ingest_telemetry(payload, "gateway", "integrator")
        self.assertEqual(status, 409)
        self.assertIn("sensor_serial", result["error"])

    def _record_and_apply_calibration(self, verification_status, expires_at, sequence_id):
        user = {"id": "usr-tech", "display_name": "Technician", "role": "technician"}
        status, record = self.app.record_calibration({
            "device_id": "dev-esp32-01", "reference_value": 8.0, "measured_value": 7.9,
            "expires_at": expires_at,
        }, user)
        self.assertEqual(status, 201, record)
        self.app.conn.execute(
            "UPDATE calibrations SET verification_status = ? WHERE id = ?",
            (verification_status, record["id"]),
        )
        self.app.conn.commit()
        payload = observation(sequence_id=sequence_id,
                              observed_at=(datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")))
        status, result = self.app.ingest_telemetry(payload, "gateway", "integrator")
        self.assertEqual(status, 200, result)
        return result["reading"]["calibration_status"]

    def test_calibration_record_remains_unverified_in_telemetry_until_verified(self):
        self.assertEqual(self._record_and_apply_calibration("RECORDED_UNVERIFIED", None, "cal-unverified-1"),
                         "RECORDED_UNVERIFIED")

    def test_expired_verified_calibration_is_distinguished_from_unverified(self):
        expiry = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat().replace("+00:00", "Z")
        self.assertEqual(self._record_and_apply_calibration("VERIFIED", expiry, "cal-expired-1"), "EXPIRED")

    def test_current_verified_calibration_is_reported_verified(self):
        expiry = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat().replace("+00:00", "Z")
        self.assertEqual(self._record_and_apply_calibration("VERIFIED", expiry, "cal-current-1"), "VERIFIED")

    def test_seed_calibrations_are_explicitly_synthetic(self):
        rows = self.app.conn.execute(
            "SELECT DISTINCT verification_status FROM calibrations WHERE device_id LIKE 'dev-esp32-0%'"
        ).fetchall()
        self.assertEqual({row["verification_status"] for row in rows}, {"SYNTHETIC"})

    def test_new_calibration_record_is_not_automatically_verified(self):
        user = {"id": "usr-tech", "display_name": "Technician", "role": "technician"}
        status, result = self.app.record_calibration({
            "device_id": "dev-esp32-01",
            "reference_value": 8.2,
            "measured_value": 8.0,
            "method": "Two-point check",
            "reference_instrument_id": "REF-001",
            "uncertainty_mg_l": 0.05,
            "temperature_c": 25,
            "evidence_ref": "field-log-001",
        }, user)
        self.assertEqual(status, 201, result)
        self.assertEqual(result["verification_status"], "RECORDED_UNVERIFIED")
        row = self.app.conn.execute(
            "SELECT verification_status, reference_instrument_id, method FROM calibrations WHERE id=?",
            (result["id"],),
        ).fetchone()
        self.assertEqual(row["verification_status"], "RECORDED_UNVERIFIED")
        self.assertEqual(row["reference_instrument_id"], "REF-001")


if __name__ == "__main__":
    unittest.main()
