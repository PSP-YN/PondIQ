"""Remote one-time administrator bootstrap for managed hosts without shell access."""

from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from backend.asgi import create_asgi_app
from backend.server import PondIQApp


class TestRemoteBootstrap(unittest.TestCase):
    def test_token_gates_first_admin_creation_and_database_prevents_reuse(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            database_path = Path(tmpdir) / "bootstrap.sqlite3"
            with patch.dict(
                os.environ,
                {
                    "PONDIQ_ENV": "development",
                    "PONDIQ_REDIS_URL": "",
                    "PONDIQ_BOOTSTRAP_TOKEN": "one-time-test-token",
                },
            ):
                pond_app = PondIQApp(db_path=database_path, seed=False)
                api = create_asgi_app(pond_app)

                async def send(token):
                    transport = httpx.ASGITransport(app=api)
                    async with httpx.AsyncClient(
                        transport=transport, base_url="http://testserver"
                    ) as client:
                        headers = {"X-Bootstrap-Token": token} if token else {}
                        return await client.post(
                            "/api/bootstrap",
                            headers=headers,
                            json={
                                "farm_name": "Test Hatchery",
                                "location": "Mysuru",
                                "district": "Mysuru",
                                "hatchery_type": "Freshwater",
                                "username": "bootstrap-admin",
                                "display_name": "Bootstrap Admin",
                                "password": "Strong-passphrase-123!",
                            },
                        )

                try:
                    invalid = asyncio.run(send("wrong-token"))
                    self.assertEqual(invalid.status_code, 403)

                    created = asyncio.run(send("one-time-test-token"))
                    self.assertEqual(created.status_code, 201, created.text)
                    self.assertTrue(created.json()["ok"])
                    self.assertNotIn("password", created.json())
                    self.assertEqual(
                        pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0],
                        1,
                    )
                    self.assertEqual(
                        pond_app.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                        1,
                    )

                    # The process drops its in-memory token after success.
                    disabled = asyncio.run(send("one-time-test-token"))
                    self.assertEqual(disabled.status_code, 404)

                    # Simulate a process restart where the dashboard variable is
                    # present again. Persistent database state still blocks reuse.
                    os.environ["PONDIQ_BOOTSTRAP_TOKEN"] = "one-time-test-token"
                    reused = asyncio.run(send("one-time-test-token"))
                    self.assertEqual(reused.status_code, 409)
                    self.assertEqual(
                        pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0],
                        1,
                    )
                finally:
                    pond_app.close()


if __name__ == "__main__":
    unittest.main()
