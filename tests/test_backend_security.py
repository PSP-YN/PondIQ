import hashlib
import tempfile
import unittest
from pathlib import Path

from backend.database import hash_device_api_key
from backend.server import PondIQApp


class TestBackendSecretExposure(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = PondIQApp(Path(self.temp_dir.name) / "test.db")

    def tearDown(self):
        self.app.close()
        self.temp_dir.cleanup()

    def test_overview_never_returns_device_api_keys(self):
        overview = self.app.get_overview()
        self.assertTrue(overview["devices"])
        for device in overview["devices"]:
            self.assertNotIn("api_key", device)

    def test_device_key_is_hashed_at_rest_and_returned_once(self):
        admin = self.app.login("admin", "pondiq123")
        status, result = self.app.register_device(
            {"pond_id": "pond-01", "hardware_id": "PONDIQ-TEST-01"}, admin["user"]
        )
        self.assertEqual(status, 201)
        raw_key = result["api_key_once"]
        self.assertTrue(raw_key.startswith("pk_live_"))
        self.assertNotIn("api_key", result["device"])
        self.assertNotIn("api_key_hash", result["device"])

        row = self.app.conn.execute(
            "SELECT api_key, api_key_hash FROM devices WHERE hardware_id = ?",
            ("PONDIQ-TEST-01",),
        ).fetchone()
        self.assertEqual(row["api_key"], "")
        self.assertEqual(row["api_key_hash"], hash_device_api_key(raw_key))
        authenticated = self.app.authenticate_device(raw_key)
        self.assertIsNotNone(authenticated)
        self.assertEqual(authenticated["hardware_id"], "PONDIQ-TEST-01")

    def test_legacy_plaintext_device_key_is_migrated_on_authentication(self):
        self.app.conn.execute(
            "UPDATE devices SET api_key = ?, api_key_hash = NULL WHERE hardware_id = ?",
            ("legacy-device-key", "PONDIQ-ESP32-01"),
        )
        self.app.conn.commit()
        authenticated = self.app.authenticate_device("legacy-device-key")
        self.assertIsNotNone(authenticated)
        row = self.app.conn.execute(
            "SELECT api_key, api_key_hash FROM devices WHERE hardware_id = ?",
            ("PONDIQ-ESP32-01",),
        ).fetchone()
        self.assertEqual(row["api_key"], "")
        self.assertEqual(row["api_key_hash"], hash_device_api_key("legacy-device-key"))

    def test_device_key_rotation_invalidates_previous_key_and_returns_new_key_once(self):
        admin = self.app.login("admin", "pondiq123")
        status, registered = self.app.register_device(
            {"pond_id": "pond-01", "hardware_id": "PONDIQ-ROTATE-01"}, admin["user"]
        )
        self.assertEqual(status, 201)
        old_key = registered["api_key_once"]
        device_id = registered["device"]["id"]
        self.assertIsNotNone(self.app.authenticate_device(old_key))

        status, rotated = self.app.rotate_device_key(device_id, admin["user"])
        self.assertEqual(status, 200)
        new_key = rotated["api_key_once"]
        self.assertNotEqual(old_key, new_key)
        self.assertIsNone(self.app.authenticate_device(old_key))
        self.assertIsNotNone(self.app.authenticate_device(new_key))
        stored = self.app.conn.execute(
            "SELECT api_key, api_key_hash FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
        self.assertEqual(stored["api_key"], "")
        self.assertEqual(stored["api_key_hash"], hash_device_api_key(new_key))

    def test_device_key_revocation_blocks_authentication_and_preserves_device(self):
        admin = self.app.login("admin", "pondiq123")
        status, registered = self.app.register_device(
            {"pond_id": "pond-01", "hardware_id": "PONDIQ-REVOKE-01"}, admin["user"]
        )
        self.assertEqual(status, 201)
        key = registered["api_key_once"]
        device_id = registered["device"]["id"]

        status, result = self.app.revoke_device_key(device_id, admin["user"])
        self.assertEqual(status, 200)
        self.assertEqual(result["credential_status"], "REVOKED")
        self.assertIsNone(self.app.authenticate_device(key))
        row = self.app.conn.execute(
            "SELECT api_key_hash FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
        self.assertIsNone(row["api_key_hash"])
        self.assertIsNotNone(
            self.app.conn.execute("SELECT id FROM devices WHERE id = ?", (device_id,)).fetchone()
        )

    def test_unknown_device_key_rotation_and_revocation_return_not_found(self):
        admin = self.app.login("admin", "pondiq123")
        self.assertEqual(self.app.rotate_device_key("missing-device", admin["user"])[0], 404)
        self.assertEqual(self.app.revoke_device_key("missing-device", admin["user"])[0], 404)

    def test_legacy_demo_password_is_upgraded_after_successful_login(self):
        legacy_hash = hashlib.sha256(
            b"pondiq-hatchery-salt:pondiq123"
        ).hexdigest()
        self.app.conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = ?",
            (legacy_hash, "operator"),
        )
        self.app.conn.commit()

        result = self.app.login("operator", "pondiq123")
        self.assertIsNotNone(result)
        upgraded_hash = self.app.conn.execute(
            "SELECT password_hash FROM users WHERE username = ?", ("operator",)
        ).fetchone()["password_hash"]
        self.assertTrue(upgraded_hash.startswith("pbkdf2_sha256$"))


if __name__ == "__main__":
    unittest.main()
