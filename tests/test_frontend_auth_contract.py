import unittest
from pathlib import Path


class TestOperationsFrontendAuthContract(unittest.TestCase):
    def test_frontend_does_not_embed_demo_password(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("pondiq123", html)
        self.assertIn('id="login-form"', html)
        self.assertIn('id="login-password"', html)
        self.assertIn('id="btn-logout"', html)
        self.assertIn('id="device-key-result"', html)
        self.assertIn('result.api_key_once', html)

    def test_role_shortcuts_do_not_authenticate_automatically(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("only fills the username", html)
        self.assertNotIn("async function switchRole", html)


if __name__ == "__main__":
    unittest.main()
