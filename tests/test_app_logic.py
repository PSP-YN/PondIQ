import tempfile
import unittest
from pathlib import Path

from backend.database import ROLE_PERMISSIONS
from backend.server import PondIQApp


class TestPondIQAppInProcess(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "inproc_pondiq.db"
        self.app = PondIQApp(db_path=self.db_path)

    def tearDown(self) -> None:
        self.app.close()
        self.tmpdir.cleanup()

    def test_seed_and_overview_structure(self):
        ov = self.app.get_overview()
        self.assertEqual(ov["summary"]["total_ponds"], 5)
        self.assertEqual(len(ov["devices"]), 5)
        self.assertGreaterEqual(len(ov["alerts"]), 3)
        self.assertGreaterEqual(len(ov["handovers"]), 1)

    def test_login_and_rbac_permissions(self):
        res = self.app.login("operator", "pondiq123")
        self.assertIsNotNone(res)
        user = self.app.authenticate_token(res["token"])
        self.assertEqual(user["role"], "operator")
        self.assertIn("ack_alert", user["permissions"])
        self.assertNotIn("manage_users", ROLE_PERMISSIONS["operator"])

    def test_telemetry_alert_ack_and_verify_cycle(self):
        op = self.app.login("operator", "pondiq123")["user"]
        # Critical reading on pond-01 triggers aerator ON and creates alert
        status, tel = self.app.ingest_telemetry(
            {"pond_id": "pond-01", "do_mg_l": 2.4, "temp_c": 29.0, "ph": 7.3, "tds_ppm": 350},
            actor_name="ESP32-TEST",
            actor_role="integrator",
        )
        self.assertEqual(status, 200)
        self.assertTrue(tel["decision"]["aerator_command"])
        alert_id = tel["alert_created_id"]
        self.assertIsNotNone(alert_id)

        # Acknowledge alert
        status, ack = self.app.acknowledge_alert(alert_id, {"note": "Checking blower"}, op)
        self.assertEqual(status, 200)
        self.assertEqual(ack["alert"]["status"], "ACKNOWLEDGED")

        # Recovery telemetry -> aerator OFF
        status, rec = self.app.ingest_telemetry(
            {"pond_id": "pond-01", "do_mg_l": 5.5, "temp_c": 28.0, "ph": 7.4, "tds_ppm": 345},
            actor_name="ESP32-TEST",
            actor_role="integrator",
        )
        self.assertEqual(status, 200)
        self.assertFalse(rec["decision"]["aerator_command"])

        # Verify recovery
        status, ver = self.app.verify_recovery(alert_id, {"note": "DO stable"}, op)
        self.assertEqual(status, 200)
        self.assertEqual(ver["alert"]["status"], "RESOLVED")

        # Export CSV report
        csv_text = self.app.export_report_csv()
        self.assertIn("Broodstock Alpha", csv_text)


if __name__ == "__main__":
    unittest.main()
