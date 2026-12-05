import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.server import PondIQApp, make_handler


class TestProtectedAdministrationRoutes(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = PondIQApp(Path(self.temp_dir.name) / "api-test.db")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.app.close()
        self.temp_dir.cleanup()

    def request_json(self, path, method="GET", payload=None, token=None):
        data = json.dumps(payload or {}).encode("utf-8") if method != "GET" else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_overview_requires_authenticated_pond_view_permission(self):
        status, _ = self.request_json("/api/overview")
        self.assertEqual(status, 401)

        operator = self.app.login("operator", "pondiq123")
        status, data = self.request_json("/api/overview", token=operator["token"])
        self.assertEqual(status, 200)
        self.assertIn("ponds", data)

        # The authenticated route must enforce the permission independently of login.
        # Use a valid account with a deliberately unassigned role to exercise 403.
        self.app.conn.execute("UPDATE users SET role = 'restricted' WHERE username = 'integrator'")
        self.app.conn.commit()
        restricted = self.app.login("integrator", "pondiq123")
        self.assertNotIn("view_ponds", restricted["user"]["permissions"])
        status, _ = self.request_json("/api/overview", token=restricted["token"])
        self.assertEqual(status, 403)

    def test_user_directory_requires_admin_permission(self):
        status, _ = self.request_json("/api/users")
        self.assertEqual(status, 401)
        operator = self.app.login("operator", "pondiq123")
        status, _ = self.request_json("/api/users", token=operator["token"])
        self.assertEqual(status, 403)
        admin = self.app.login("admin", "pondiq123")
        status, data = self.request_json("/api/users", token=admin["token"])
        self.assertEqual(status, 200)
        self.assertTrue(data["users"])

    def test_demo_reset_requires_admin_permission(self):
        status, _ = self.request_json("/api/reset-demo", method="POST", payload={})
        self.assertEqual(status, 401)
        operator = self.app.login("operator", "pondiq123")
        status, _ = self.request_json("/api/reset-demo", method="POST", payload={}, token=operator["token"])
        self.assertEqual(status, 403)
        admin = self.app.login("admin", "pondiq123")
        status, data = self.request_json("/api/reset-demo", method="POST", payload={}, token=admin["token"])
        self.assertEqual(status, 200)
        self.assertTrue(data)


if __name__ == "__main__":
    unittest.main()
