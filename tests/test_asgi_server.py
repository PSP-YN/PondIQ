import asyncio
import ipaddress
import tempfile
import unittest
from pathlib import Path

import httpx

from backend.asgi import create_asgi_app
from backend.server import PondIQApp


class TestPondIQAsgiApplication(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmpdir.name) / "pondiq-asgi.db"
        self.pond_app = PondIQApp(db_path=db_path)
        self.asgi_app = create_asgi_app(self.pond_app)

    def tearDown(self):
        self.pond_app.close()
        self.tmpdir.cleanup()

    def _request(self, method, path, json=None, headers=None, content=None):
        async def send():
            transport = httpx.ASGITransport(app=self.asgi_app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(
                    method, path, json=json, headers=headers, content=content
                )
        return asyncio.run(send())

    def _login(self, username):
        response = self._request(
            "POST", "/api/auth/login",
            json={"username": username, "password": "pondiq123"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["token"]

    def test_login_overview_and_request_security_headers(self):
        token = self._login("manager")
        response = self._request(
            "GET", "/api/overview",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("ponds", response.json())
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertRegex(response.headers.get("X-Request-ID", ""), r"^[0-9a-f]{32}$")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")

    def test_role_permissions_are_enforced(self):
        token = self._login("owner")
        response = self._request(
            "POST", "/api/ponds/pond-01/command",
            json={"mode": "MANUAL", "target_state": True},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("required_permission", response.json())

    def test_static_html_receives_hash_based_csp(self):
        response = self._request("GET", "/app/")
        self.assertEqual(response.status_code, 200)
        csp = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertRegex(csp, r"script-src 'self' 'sha256-[A-Za-z0-9+/]+=*'")
        self.assertIn("frame-ancestors 'none'", csp)

    def test_oversized_body_is_rejected_before_json_parsing(self):
        response = self._request(
            "POST", "/api/auth/login",
            content=b" " * (1024 * 1024 + 1),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertIn("1 MiB", response.json()["error"])

    def test_untrusted_forwarded_ip_cannot_spoof_rate_limit_identity(self):
        self.pond_app.trusted_proxy_networks = ()
        self._request(
            "POST", "/api/auth/login",
            json={"username": "bad-user", "password": "wrong"},
            headers={"X-Forwarded-For": "203.0.113.77"},
        )
        self.assertIn("ip:127.0.0.1", self.pond_app.login_limiter.attempts)
        self.assertNotIn("ip:203.0.113.77", self.pond_app.login_limiter.attempts)

    def test_trusted_proxy_chain_resolves_original_client_ip(self):
        self.pond_app.trusted_proxy_networks = (
            ipaddress.ip_network("127.0.0.1/32"),
            ipaddress.ip_network("203.0.113.0/24"),
        )
        self._request(
            "POST", "/api/auth/login",
            json={"username": "bad-user", "password": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.55, 203.0.113.8"},
        )
        self.assertIn("ip:198.51.100.55", self.pond_app.login_limiter.attempts)
        self.assertNotIn("ip:203.0.113.8", self.pond_app.login_limiter.attempts)

    def test_unknown_api_endpoint_returns_json_404(self):
        response = self._request("GET", "/api/not-a-route")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"], "Unknown endpoint /api/not-a-route")


if __name__ == "__main__":
    unittest.main()
