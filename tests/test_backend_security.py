import hashlib
import tempfile
import unittest
from pathlib import Path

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
