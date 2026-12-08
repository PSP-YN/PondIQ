import json
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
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

    def request_json(self, path, method="GET", payload=None, token=None, farm_id=None, device_key=None):
        data = json.dumps(payload or {}).encode("utf-8") if method != "GET" else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if farm_id:
            headers["X-Farm-ID"] = farm_id
        if device_key:
            headers["X-Device-Key"] = device_key
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_login_rate_limit_blocks_repeated_bad_passwords(self):
        for attempt in range(8):
            status, data = self.request_json(
                "/api/auth/login", method="POST",
                payload={"username": "operator", "password": f"wrong-password-{attempt}"},
            )
            self.assertEqual(status, 401)
            self.assertEqual(data["error"], "Invalid username or password")

        status, data = self.request_json(
            "/api/auth/login", method="POST",
            payload={"username": "operator", "password": "pondiq123"},
        )
        self.assertEqual(status, 429)
        self.assertGreater(data["retry_after_seconds"], 0)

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
        self.app.conn.execute("UPDATE farm_memberships SET role = 'restricted' WHERE user_id = 'usr-integrator' AND farm_id = 'farm-mysuru-01'")
        self.app.conn.commit()
        restricted = self.app.login("integrator", "pondiq123")
        self.assertNotIn("view_ponds", restricted["user"]["permissions"])
        status, _ = self.request_json("/api/overview", token=restricted["token"])
        self.assertEqual(status, 403)

    def test_farm_membership_scopes_overview_and_pond_mutations(self):
        operator = self.app.login("operator", "pondiq123")
        self.assertEqual(operator["user"]["farm_ids"], ["farm-mysuru-01"])

        self.app.conn.execute(
            """
            INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
            VALUES ('farm-other', 'Other Hatchery', 'Other location', 'Other district', 'Freshwater', '2026-12-05T00:00:00Z')
            """
        )
        self.app.conn.execute(
            """
            INSERT INTO ponds (
                id, farm_id, code, name, species, seed_batch_code, stocking_count,
                biomass_kg, volume_m3, updated_at
            ) VALUES (
                'pond-other', 'farm-other', 'X-01', 'Other pond', 'Carp', 'OTHER-01',
                1000, 100.0, 80.0, '2026-12-05T00:00:00Z'
            )
            """
        )
        self.app.conn.commit()

        status, overview = self.request_json("/api/overview", token=operator["token"])
        self.assertEqual(status, 200)
        self.assertNotIn("pond-other", [pond["id"] for pond in overview["ponds"]])

        status, _ = self.request_json(
            "/api/ponds/pond-other/command",
            method="POST",
            payload={"mode": "MANUAL", "target_state": True},
            token=operator["token"],
        )
        self.assertEqual(status, 404)

        # An explicit tenant header cannot select a farm outside the user's memberships.
        status, _ = self.request_json(
            "/api/overview",
            token=operator["token"],
            farm_id="farm-other",
        )
        self.assertEqual(status, 401)

        # Once explicitly added to a second farm, the user must select a tenant.
        self.app.conn.execute(
            "INSERT INTO farm_memberships (user_id, farm_id, created_at) VALUES ('usr-operator', 'farm-other', '2026-12-05T00:00:00Z')"
        )
        self.app.conn.commit()
        multi_farm_user = self.app.login("operator", "pondiq123")
        self.assertEqual(set(multi_farm_user["user"]["farm_ids"]), {"farm-mysuru-01", "farm-other"})
        status, _ = self.request_json("/api/overview", token=multi_farm_user["token"])
        self.assertEqual(status, 401)
        status, other_overview = self.request_json(
            "/api/overview",
            token=multi_farm_user["token"],
            farm_id="farm-other",
        )
        self.assertEqual(status, 200)
        self.assertEqual([pond["id"] for pond in other_overview["ponds"]], ["pond-other"])

        status, _ = self.request_json(
            "/api/ponds/pond-other/command",
            method="POST",
            payload={"mode": "MANUAL", "target_state": True},
            token=multi_farm_user["token"],
            farm_id="farm-mysuru-01",
        )
        self.assertEqual(status, 404)
        status, _ = self.request_json(
            "/api/ponds/pond-other/command",
            method="POST",
            payload={"mode": "MANUAL", "target_state": True},
            token=multi_farm_user["token"],
            farm_id="farm-other",
        )
        self.assertEqual(status, 200)

    def test_device_key_cannot_spoof_another_pond(self):
        from backend.database import hash_device_api_key

        self.app.conn.execute(
            "UPDATE devices SET api_key_hash = ?, api_key = '' WHERE id = ?",
            (hash_device_api_key("device-test-secret"), "dev-esp32-01"),
        )
        self.app.conn.execute(
            """
            INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
            VALUES ('farm-other', 'Other Hatchery', 'Other location', 'Other district', 'Freshwater', '2026-12-05T00:00:00Z')
            """
        )
        self.app.conn.execute(
            """
            INSERT INTO ponds (
                id, farm_id, code, name, species, seed_batch_code, stocking_count,
                biomass_kg, volume_m3, updated_at
            ) VALUES (
                'pond-other', 'farm-other', 'X-01', 'Other pond', 'Carp', 'OTHER-01',
                1000, 100.0, 80.0, '2026-12-05T00:00:00Z'
            )
            """
        )
        self.app.conn.commit()

        status, data = self.request_json(
            "/api/telemetry",
            method="POST",
            payload={"pond_id": "pond-other", "do_mg_l": 3.2},
            device_key="device-test-secret",
        )
        self.assertEqual(status, 403)
        self.assertIn("another pond", data["error"])

    def test_tenant_boundaries_cover_alerts_devices_calibration_and_reports(self):
        technician = self.app.login("technician", "pondiq123")
        admin = self.app.login("admin", "pondiq123")
        self.app.conn.execute(
            """
            INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
            VALUES ('farm-isolated', 'Isolated Hatchery', 'Other location', 'Other district', 'Freshwater', '2026-12-05T00:00:00Z')
            """
        )
        self.app.conn.execute(
            """
            INSERT INTO ponds (
                id, farm_id, code, name, species, seed_batch_code, stocking_count,
                biomass_kg, volume_m3, updated_at
            ) VALUES (
                'pond-isolated', 'farm-isolated', 'ISO-01', 'Isolated pond', 'Carp', 'ISO-01',
                1000, 100.0, 80.0, '2026-12-05T00:00:00Z'
            )
            """
        )
        self.app.conn.execute(
            """
            INSERT INTO devices (
                id, pond_id, hardware_id, device_type, protocol, firmware_version,
                status, last_heartbeat, api_key, created_at
            ) VALUES (
                'dev-isolated', 'pond-isolated', 'ISO-ESP32', 'ESP32', 'HTTP-JSON',
                'test', 'ONLINE', '2026-12-05T00:00:00Z', '', '2026-12-05T00:00:00Z'
            )
            """
        )
        self.app.conn.execute(
            """
            INSERT INTO alerts (pond_id, severity, title, message, status, do_at_trigger, triggered_at)
            VALUES ('pond-isolated', 'Warning', 'Isolated alert', 'Tenant boundary test', 'OPEN', 4.0, '2026-12-05T00:00:00Z')
            """
        )
        isolated_alert_id = self.app.conn.execute(
            "SELECT id FROM alerts WHERE pond_id = 'pond-isolated' ORDER BY id DESC LIMIT 1"
        ).fetchone()["id"]
        self.app.conn.commit()

        # A member of farm-mysuru-01 cannot acknowledge or verify an alert in another farm.
        status, _ = self.request_json(
            f"/api/alerts/{isolated_alert_id}/acknowledge",
            method="POST",
            payload={"note": "unauthorized"},
            token=technician["token"],
        )
        self.assertEqual(status, 404)

        # Calibration, key rotation/revocation, and device registration must be tenant-bound.
        status, _ = self.request_json(
            "/api/calibrations",
            method="POST",
            payload={"device_id": "dev-isolated", "reference_value": 8.0, "measured_value": 7.8},
            token=technician["token"],
        )
        self.assertEqual(status, 404)
        for action in ("rotate-key", "revoke-key"):
            status, _ = self.request_json(
                f"/api/devices/dev-isolated/{action}",
                method="POST",
                payload={},
                token=admin["token"],
            )
            self.assertEqual(status, 404)
        status, _ = self.request_json(
            "/api/devices",
            method="POST",
            payload={"pond_id": "pond-isolated", "hardware_id": "SHOULD-NOT-REGISTER"},
            token=admin["token"],
        )
        self.assertEqual(status, 404)

        # A report for the active tenant must not include another farm's pond.
        status, csv_data = self.request_json(
            "/api/reports/export?format=json",
            token=admin["token"],
        )
        self.assertEqual(status, 200)
        self.assertNotIn("pond-isolated", [pond["id"] for pond in csv_data["ponds"]])
        csv_request = Request(
            self.base_url + "/api/reports/export",
            headers={"Authorization": f"Bearer {admin['token']}"},
        )
        with urlopen(csv_request, timeout=3) as csv_response:
            self.assertEqual(csv_response.status, 200)
            self.assertNotIn("Isolated pond", csv_response.read().decode("utf-8"))

        # A handover is always persisted against the caller's selected farm.
        operator = self.app.login("operator", "pondiq123")
        status, handover = self.request_json(
            "/api/handovers",
            method="POST",
            payload={"summary": "Shift handover tenant test"},
            token=operator["token"],
        )
        self.assertEqual(status, 201)
        stored = self.app.conn.execute(
            "SELECT farm_id FROM shift_handovers WHERE id = ?",
            (handover["handover"]["id"],),
        ).fetchone()
        self.assertEqual(stored["farm_id"], "farm-mysuru-01")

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

    def test_farm_user_provisioning_role_changes_and_last_admin_guard(self):
        admin = self.app.login("admin", "pondiq123")
        status, created = self.request_json(
            "/api/users",
            method="POST",
            token=admin["token"],
            payload={
                "username": "new-tech",
                "display_name": "New Technician",
                "password": "StrongPassphrase2026!",
                "role": "technician",
            },
        )
        self.assertEqual(status, 201)
        new_user_id = created["user"]["id"]
        self.assertEqual(created["user"]["role"], "technician")

        # New accounts receive access to the active farm only.
        new_user = self.app.login("new-tech", "StrongPassphrase2026!")
        self.assertEqual(new_user["user"]["farm_ids"], ["farm-mysuru-01"])
        self.assertEqual(new_user["user"]["role"], "technician")

        status, data = self.request_json(
            "/api/memberships",
            method="POST",
            token=admin["token"],
            payload={"user_id": new_user_id, "role": "manager"},
        )
        self.assertEqual(status, 200)
        status, identity = self.request_json("/api/auth/me", token=new_user["token"])
        self.assertEqual(status, 200)
        self.assertEqual(identity["user"]["role"], "manager")
        self.assertIn("command_aerator", identity["user"]["permissions"])

        # The only farm administrator cannot remove or demote their own membership.
        status, data = self.request_json(
            "/api/memberships",
            method="POST",
            token=admin["token"],
            payload={"user_id": "usr-admin", "role": "operator"},
        )
        self.assertEqual(status, 409)
        status, data = self.request_json(
            "/api/memberships/usr-admin",
            method="POST",
            token=admin["token"],
            payload={},
        )
        self.assertEqual(status, 409)

        # Removing a user removes only this farm membership, not the account.
        status, data = self.request_json(
            f"/api/memberships/{new_user_id}",
            method="POST",
            token=admin["token"],
            payload={},
        )
        self.assertEqual(status, 200)
        self.assertIsNone(self.app.login("new-tech", "StrongPassphrase2026!"))

    def test_farm_admin_cannot_grant_system_admin_and_last_farm_admin_is_protected(self):
        status, registration = self.app.register_farm_account(
            "pond-owner", "Pond Owner", "StrongFarmPassphrase2026!",
            "New Mysuru Farm", "Hunsur Road", "Mysuru", "Freshwater",
        )
        self.assertEqual(status, 201)
        farm_id = registration["farm"]["id"]
        owner_id = registration["user"]["id"]
        owner = self.app.login("pond-owner", "StrongFarmPassphrase2026!")
        self.assertIsNotNone(owner)

        status, data = self.request_json(
            "/api/users", method="POST", token=owner["token"], farm_id=farm_id,
            payload={"username":"sys-admin-attempt","display_name":"Escalation Attempt",
                     "password":"StrongTemporaryPassphrase2026!","role":"admin"},
        )
        self.assertEqual(status, 403)
        self.assertIn("system administrator", data["error"].lower())

        status, coadmin_data = self.request_json(
            "/api/users", method="POST", token=owner["token"], farm_id=farm_id,
            payload={"username":"farm-coadmin","display_name":"Farm Co Admin",
                     "password":"StrongCoAdminPassphrase2026!","role":"farm_admin"},
        )
        self.assertEqual(status, 201)
        coadmin_id = coadmin_data["user"]["id"]

        status, data = self.request_json(
            "/api/memberships", method="POST", token=owner["token"], farm_id=farm_id,
            payload={"user_id":coadmin_id,"role":"admin"},
        )
        self.assertEqual(status, 403)

        coadmin = self.app.login("farm-coadmin", "StrongCoAdminPassphrase2026!")
        self.assertIsNotNone(coadmin)
        status, _ = self.request_json(
            "/api/memberships", method="POST", token=owner["token"], farm_id=farm_id,
            payload={"user_id":owner_id,"role":"operator"},
        )
        self.assertEqual(status, 200, "A farm can transfer admin responsibility when another farm admin remains")

        status, data = self.request_json(
            "/api/memberships", method="POST", token=coadmin["token"], farm_id=farm_id,
            payload={"user_id":coadmin_id,"role":"operator"},
        )
        self.assertEqual(status, 409)
        self.assertIn("last farm administrator", data["error"].lower())

    def test_farm_role_isolated_between_tenants(self):
        admin = self.app.login("admin", "pondiq123")
        self.app.conn.execute(
            """
            INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
            VALUES ('farm-second', 'Second Hatchery', 'Other location', 'Other district', 'Freshwater', '2026-12-05T00:00:00Z')
            """
        )
        self.app.conn.execute(
            "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES ('usr-admin', 'farm-second', 'operator', '2026-12-05T00:00:00Z')"
        )
        self.app.conn.commit()

        status, identity = self.request_json(
            "/api/auth/me",
            token=admin["token"],
            farm_id="farm-second",
        )
        self.assertEqual(status, 200)
        self.assertEqual(identity["user"]["role"], "operator")
        self.assertNotIn("manage_users", identity["user"]["permissions"])

        status, _ = self.request_json(
            "/api/users",
            token=admin["token"],
            farm_id="farm-second",
        )
        self.assertEqual(status, 403)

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
        reset_operator = self.app.login("operator", "pondiq123")
        self.assertEqual(reset_operator["user"]["farm_ids"], ["farm-mysuru-01"])


    def test_request_body_size_limit_returns_413(self):
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=3) as client:
            client.sendall((
                "POST /api/auth/login HTTP/1.1\r\n"
                "Host: localhost\r\n"
                "Content-Type: application/json\r\n"
                "Content-Length: 1048577\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii"))
            response = client.recv(4096)
        self.assertIn(b"413", response.split(b"\r\n", 1)[0])

    def test_json_api_responses_include_baseline_security_headers(self):
        with urlopen(self.base_url + "/api/health", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
            self.assertEqual(response.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
            self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_api_does_not_advertise_wildcard_cross_origin_access(self):
        request = Request(self.base_url + "/api/health", headers={"Origin": "https://untrusted.example"})
        with urlopen(request, timeout=3) as response:
            self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
        preflight = Request(self.base_url + "/api/health", headers={"Origin": "https://untrusted.example", "Access-Control-Request-Method": "POST"}, method="OPTIONS")
        with urlopen(preflight, timeout=3) as response:
            self.assertEqual(response.status, 204)
            self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))

    def test_static_file_server_blocks_sibling_prefix_traversal(self):
        from backend import server as server_module
        root = Path(self.temp_dir.name) / "docs"
        sibling = Path(self.temp_dir.name) / "docs-private"
        root.mkdir()
        sibling.mkdir()
        (sibling / "secret.txt").write_text("private", encoding="utf-8")
        with patch.object(server_module, "DOCS_DIR", root):
            request = Request(self.base_url + "/../docs-private/secret.txt")
            with self.assertRaises(HTTPError) as caught:
                urlopen(request, timeout=3)
            self.assertEqual(caught.exception.code, 403)

if __name__ == "__main__":
    unittest.main()
