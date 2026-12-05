import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.asgi import create_asgi_app
from backend.database import hash_device_api_key
from backend.server import PondIQApp


class TestTelemetryControlAuthorization(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = PondIQApp(Path(self.temp_dir.name) / "asgi-security.db")
        self.client = TestClient(create_asgi_app(self.app))

    def tearDown(self):
        self.client.close()
        self.app.close()
        self.temp_dir.cleanup()

    def test_ingestion_only_user_cannot_override_control_policy_or_fault_state(self):
        login = self.app.login("integrator", "pondiq123")
        self.assertIsNotNone(login)
        response = self.client.post(
            "/api/telemetry",
            headers={"Authorization": f"Bearer {login['token']}"},
            json={
                "pond_id": "P-01",
                "device_id": "dev-esp32-01",
                "do_mg_l": 7.0,
                "mode": "MANUAL",
                "manual_aerator_on": True,
                "fault_injected": True,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        pond = self.app.conn.execute(
            "SELECT mode, aerator_commanded, fault_active FROM ponds WHERE id = 'pond-01'"
        ).fetchone()
        self.assertEqual(pond["mode"], "AUTO")
        self.assertEqual(pond["aerator_commanded"], 0)
        self.assertEqual(pond["fault_active"], 0)

    def test_device_key_cannot_override_control_policy_or_fault_state(self):
        api_key = "pond-device-test-key-with-sufficient-entropy"
        self.app.conn.execute(
            "UPDATE devices SET api_key = '', api_key_hash = ? WHERE id = 'dev-esp32-01'",
            (hash_device_api_key(api_key),),
        )
        self.app.conn.commit()
        response = self.client.post(
            "/api/telemetry",
            headers={"X-Device-Key": api_key},
            json={
                "pond_id": "pond-01",
                "device_id": "dev-esp32-01",
                "do_mg_l": 7.0,
                "mode": "MANUAL",
                "manual_aerator_on": True,
                "fault_injected": True,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        pond = self.app.conn.execute(
            "SELECT mode, aerator_commanded, fault_active FROM ponds WHERE id = 'pond-01'"
        ).fetchone()
        self.assertEqual(pond["mode"], "AUTO")
        self.assertEqual(pond["aerator_commanded"], 0)
        self.assertEqual(pond["fault_active"], 0)


if __name__ == "__main__":
    unittest.main()
