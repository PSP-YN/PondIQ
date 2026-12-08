import csv
import hashlib
import ipaddress
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend.server import PondIQApp, RateLimitUnavailable, make_handler
from backend.database import append_audit, hash_device_api_key, hash_password, init_db


class TestPondIQApiAndWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_pondiq.db"
        self.app = PondIQApp(db_path=self.db_path)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.app.close()
        self.tmpdir.cleanup()

    def _request(self, method: str, path: str, body=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read().decode("utf-8")
                ct = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(raw) if "application/json" in ct else raw)
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw)

    def _login(self, username: str) -> str:
        status, res = self._request("POST", "/api/auth/login", {"username": username, "password": "pondiq123"})
        self.assertEqual(status, 200)
        return res["token"]

    def test_self_service_signup_and_first_pond_work_in_http_server(self):
        payload = {
            "username": "http-farm-owner",
            "display_name": "HTTP Farm Owner",
            "password": "strong-http-signup-password-123",
            "farm_name": "HTTP Test Fish Farm",
            "location": "Nanjangud",
            "district": "Mysuru",
            "hatchery_type": "Freshwater",
        }
        status, registered = self._request("POST", "/api/auth/register", payload)
        self.assertEqual(status, 201, registered)
        self.assertEqual(registered["user"]["role"], "farm_admin")
        status, login = self._request("POST", "/api/auth/login", {
            "username": payload["username"], "password": payload["password"]
        })
        self.assertEqual(status, 200, login)
        headers = {
            "Authorization": "Bearer " + login["token"],
            "X-Farm-ID": registered["farm"]["id"],
        }
        pond_status, pond = self._request("POST", "/api/ponds", {
            "code": "P-01", "name": "First Nursery Pond", "species": "Rohu",
            "volume_m3": 120, "stocking_count": 1000, "biomass_kg": 40,
        }, headers)
        self.assertEqual(pond_status, 201, pond)
        overview_status, overview = self._request("GET", "/api/overview", headers=headers)
        self.assertEqual(overview_status, 200, overview)
        self.assertEqual([item["id"] for item in overview["ponds"]], [pond["pond"]["id"]])

    def test_forwarded_client_ip_is_ignored_without_trusted_proxy(self):
        self.app.trusted_proxy_networks = ()
        self._request(
            "POST", "/api/auth/login",
            {"username": "bad-user", "password": "wrong-password"},
            {"X-Forwarded-For": "203.0.113.77"},
        )
        self.assertIn("ip:127.0.0.1", self.app.login_limiter.attempts)
        self.assertNotIn("ip:203.0.113.77", self.app.login_limiter.attempts)

    def test_forwarded_client_ip_walks_back_through_trusted_proxy_chain(self):
        self.app.trusted_proxy_networks = (
            ipaddress.ip_network("127.0.0.1/32"),
            ipaddress.ip_network("203.0.113.0/24"),
        )
        self._request(
            "POST", "/api/auth/login",
            {"username": "bad-user", "password": "wrong-password"},
            {"X-Forwarded-For": "198.51.100.55, 203.0.113.8"},
        )
        self.assertIn("ip:198.51.100.55", self.app.login_limiter.attempts)
        self.assertNotIn("ip:203.0.113.8", self.app.login_limiter.attempts)

    def test_session_token_is_hashed_expires_and_logout_revokes(self):
        login = self.app.login("operator", "pondiq123")
        self.assertIsNotNone(login)
        token = login["token"]
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        stored = self.app.conn.execute(
            "SELECT token, expires_at FROM sessions WHERE user_id='usr-operator' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(stored["token"], token_hash)
        self.assertNotEqual(stored["token"], token)
        self.assertGreater(datetime.fromisoformat(stored["expires_at"]), datetime.now(timezone.utc))
        self.assertIsNotNone(self.app.authenticate_token(token))

        self.assertTrue(self.app.logout(token))
        self.assertIsNone(self.app.authenticate_token(token))
        self.assertFalse(self.app.logout(token))

        expired_login = self.app.login("operator", "pondiq123")
        expired_token = expired_login["token"]
        expired_hash = hashlib.sha256(expired_token.encode("utf-8")).hexdigest()
        self.app.conn.execute(
            "UPDATE sessions SET expires_at='2000-01-01T00:00:00Z' WHERE token=?",
            (expired_hash,),
        )
        self.app.conn.commit()
        self.assertIsNone(self.app.authenticate_token(expired_token))

    def test_health_readiness_and_request_id_headers(self):
        req = urllib.request.Request(f"{self.base_url}/api/health/ready")
        with urllib.request.urlopen(req) as response:
            payload = json.loads(response.read().decode("utf-8"))
            request_id = response.headers.get("X-Request-ID", "")
        self.assertEqual(payload["status"], "ready")
        self.assertRegex(request_id, r"^[0-9a-f]{32}$")

        with patch.object(
            self.app.login_limiter,
            "ready",
            side_effect=RateLimitUnavailable("redis down"),
        ):
            status, not_ready = self._request("GET", "/api/health/ready")
        self.assertEqual(status, 503)
        self.assertEqual(not_ready["status"], "not_ready")

    def test_static_html_uses_hash_based_script_csp(self):
        req = urllib.request.Request(f"{self.base_url}/app/")
        with urllib.request.urlopen(req) as response:
            csp = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertRegex(csp, r"script-src 'self' 'sha256-[A-Za-z0-9+/]+=*'")
        script_policy = csp.split("script-src ", 1)[1].split(";", 1)[0]
        self.assertNotIn("unsafe-inline", script_policy)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("https://pondiq-api-gg5w.onrender.com", csp)
        self.assertIn("http://127.0.0.1:8766", csp)


    def test_manual_field_reading_is_tenant_scoped_audited_and_never_commands_hardware(self):
        operator = self._login("operator")
        before_commands = self.app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        pond_before = dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        status, result = self._request("POST", "/api/readings/manual", {
            "pond_id": "pond-01", "do_mg_l": 3.25,
            "measurement_method": "HANDHELD_DO_METER",
            "measurement_note": "Morning handheld reading",
        }, {"Authorization": f"Bearer {operator}"})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["reading"]["quality_status"], "LIVE_UNVERIFIED")
        self.assertEqual(result["reading"]["calibration_status"], "UNKNOWN")
        self.assertEqual(result["reading"]["measurement_method"], "HANDHELD_DO_METER")
        self.assertEqual(result["reading"]["recorded_by_user_id"], "usr-operator")
        reading = self.app.conn.execute(
            "SELECT source, measurement_method, recorded_by_user_id FROM readings WHERE id=(SELECT MAX(id) FROM readings WHERE pond_id='pond-01')"
        ).fetchone()
        self.assertEqual(dict(reading), {
            "source": "MANUAL_FIELD_ENTRY",
            "measurement_method": "HANDHELD_DO_METER",
            "recorded_by_user_id": "usr-operator",
        })
        after_commands = self.app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        self.assertEqual(after_commands, before_commands)
        pond_after = dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        for field in ("mode", "aerator_commanded", "aerator_feedback", "runtime_hours", "energy_kwh", "fault_active", "fault_reason"):
            self.assertEqual(pond_after[field], pond_before[field], field)
        audit = self.app.conn.execute(
            "SELECT event_type, actor_user_id FROM audit_logs WHERE event_type='MANUAL_READING_RECORDED' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(audit["actor_user_id"], "usr-operator")
        self.assertEqual(audit["event_type"], "MANUAL_READING_RECORDED")

    def test_manual_field_reading_rejects_invalid_method_and_unauthorised_role(self):
        operator = self._login("operator")
        status, result = self._request("POST", "/api/readings/manual", {
            "pond_id": "pond-01", "do_mg_l": 4.2, "measurement_method": "GUESSED"
        }, {"Authorization": f"Bearer {operator}"})
        self.assertEqual(status, 400)
        owner = self._login("owner")
        status, result = self._request("POST", "/api/readings/manual", {
            "pond_id": "pond-01", "do_mg_l": 4.2, "measurement_method": "HANDHELD_DO_METER"
        }, {"Authorization": f"Bearer {owner}"})
        self.assertEqual(status, 403)

    def test_emulator_telemetry_is_synthetic_and_cannot_create_equipment_commands(self):
        operator = self._login("operator")
        before = self.app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        status, result = self._request("POST", "/api/telemetry", {
            "pond_id": "pond-02", "do_mg_l": 1.8, "source": "ESP32_EMULATOR_SIM",
            "measurement_method": "SYNTHETIC_EMULATOR",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "sequence_id": "emu-test-0001",
        }, {"Authorization": f"Bearer {operator}"})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["reading"]["measurement_method"], "SYNTHETIC_EMULATOR")
        self.assertEqual(result["reading"]["calibration_status"], "SYNTHETIC")
        self.assertIn("SYNTHETIC_SOURCE", result["reading"]["quality_flags"])
        after = self.app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        self.assertEqual(after, before)


    def test_synthetic_emulator_source_is_rejected_in_production(self):
        operator = self._login("operator")
        self.app.environment = "production"
        status, result = self._request("POST", "/api/telemetry", {
            "pond_id": "pond-01", "do_mg_l": 4.2,
            "source": "ESP32_EMULATOR_SIM", "sequence_id": "prod-sim-reject-01",
        }, {"Authorization": f"Bearer {operator}"})
        self.assertEqual(status, 403)
        self.assertEqual(result["code"], "SYNTHETIC_SOURCE_DISABLED")

    def test_pilot_enquiry_requires_consent_is_admin_only_and_deletion_token_works(self):
        payload = {
            "contact_name": "Mysuru pond operator", "phone": "+91 98765 43210",
            "preferred_contact": "WHATSAPP", "district": "Mysuru",
            "farm_type": "CARP_POND", "pond_count": 2,
            "biggest_challenge": "NIGHTTIME_OXYGEN", "consent": True,
        }
        no_consent = dict(payload, consent=False)
        status, result = self._request("POST", "/api/pilot-interest", no_consent)
        self.assertEqual(status, 400)
        status, result = self._request("POST", "/api/pilot-interest", payload)
        self.assertEqual(status, 201, result)
        self.assertIn("deletion_token", result)
        self.assertEqual(len(result["deletion_token"]), 43)
        self.assertNotIn("deletion_token", {r["name"] for r in self.app.conn.execute("PRAGMA table_info(pilot_enquiries)")})
        owner = self._login("owner")
        status, _ = self._request("GET", "/api/pilot-interest", headers={"Authorization": f"Bearer {owner}"})
        self.assertEqual(status, 403)
        admin = self._login("admin")
        status, inbox = self._request("GET", "/api/pilot-interest", headers={"Authorization": f"Bearer {admin}"})
        self.assertEqual(status, 200)
        self.assertEqual(len(inbox["enquiries"]), 1)
        enquiry_id = result["id"]
        status, changed = self._request("POST", f"/api/pilot-interest/{enquiry_id}/status", {"status": "CONTACTED"}, {"Authorization": f"Bearer {admin}"})
        self.assertEqual(status, 200)
        self.assertEqual(changed["status"], "CONTACTED")
        status, denied = self._request("DELETE", f"/api/pilot-interest/{enquiry_id}", headers={"X-Deletion-Token": "wrong-token-value-000000000000000"})
        self.assertEqual(status, 404)
        status, deleted = self._request("DELETE", f"/api/pilot-interest/{enquiry_id}", headers={"X-Deletion-Token": result["deletion_token"]})
        self.assertEqual(status, 200)
        self.assertTrue(deleted["deleted"])


    def test_global_pilot_inbox_fails_closed_in_production_without_platform_allowlist(self):
        admin = self._login("admin")
        self.app.environment = "production"
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PONDIQ_PILOT_ADMIN_USER_IDS", None)
            status, denied = self._request("GET", "/api/pilot-interest", headers={"Authorization": f"Bearer {admin}"})
            self.assertEqual(status, 403)
            self.assertIn("designated platform inbox administrator", denied["error"])
        self.assertFalse(self.app.can_manage_pilot_enquiries({"id": "usr-other", "role": "admin"}))
        with patch.dict(os.environ, {"PONDIQ_PILOT_ADMIN_USER_IDS": "usr-admin"}):
            self.assertTrue(self.app.can_manage_pilot_enquiries({"id": "usr-admin", "role": "admin"}))
            self.assertFalse(self.app.can_manage_pilot_enquiries({"id": "usr-admin", "role": "owner"}))

    def test_pilot_honeypot_returns_generic_ack_without_storing_data(self):
        before = self.app.conn.execute("SELECT COUNT(*) FROM pilot_enquiries").fetchone()[0]
        status, result = self._request("POST", "/api/pilot-interest", {"website": "spam"})
        self.assertEqual(status, 202)
        self.assertNotIn("deletion_token", result)
        after = self.app.conn.execute("SELECT COUNT(*) FROM pilot_enquiries").fetchone()[0]
        self.assertEqual(after, before)

    def test_static_pages_served(self):
        for route in ["/", "/simulator/", "/app/", "/assets/styles.css", "/assets/shared.js"]:
            status, body = self._request("GET", route)
            self.assertEqual(status, 200, f"Failed serving {route}")
            self.assertTrue(len(body) > 100)
        status, config = self._request("GET", "/assets/config.js")
        self.assertEqual(status, 200)
        self.assertIn('apiBaseUrl: ""', config, "Loopback development must use its same-origin API")

    def test_rbac_enforcement_across_roles(self):
        owner_tok = self._login("owner")
        # Owner is read-only for actuation and faults
        status, _ = self._request(
            "POST",
            "/api/ponds/pond-03/command",
            {"mode": "MANUAL", "target_state": False},
            {"Authorization": f"Bearer {owner_tok}"},
        )
        self.assertEqual(status, 403)

        # Owner can export CSV report
        status, csv_text = self._request(
            "GET",
            "/api/reports/export?format=csv",
            headers={"Authorization": f"Bearer {owner_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertIn("Broodstock Alpha", csv_text)

    def test_web_simulator_synthetic_monitor_ack_recover_and_handover(self):
        integrator_tok = self._login("integrator")
        operator_tok = self._login("operator")
        manager_tok = self._login("manager")
        headers = {"Authorization": f"Bearer {integrator_tok}"}
        observed_now = datetime.now(timezone.utc).isoformat()

        # Browser simulator low-oxygen sample is persisted with explicit synthetic provenance.
        status, low = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 2.3,
             "temp_c": 29.0, "ph": 7.2, "tds_ppm": 350, "source": "WEB_SIMULATOR",
             "observed_at": observed_now}, headers,
        )
        self.assertEqual(status, 200)
        self.assertEqual(low["decision"]["risk_status"], "Critical")
        reading = self.app.conn.execute(
            "SELECT quality_status, calibration_status, quality_flags FROM readings WHERE source = 'WEB_SIMULATOR' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(reading["quality_status"], "SYNTHETIC")
        self.assertEqual(reading["calibration_status"], "SYNTHETIC")
        self.assertIn("SYNTHETIC_SOURCE", reading["quality_flags"])
        alert_id = low["alert_created_id"]
        self.assertIsNotNone(alert_id)

        # The operator records acknowledgement/action context; premature recovery is rejected.
        status, ack = self._request(
            "POST", f"/api/alerts/{alert_id}/acknowledge",
            {"note": "SIMULATION: operator acknowledged low-DO event; inspect simulated aeration response."},
            {"Authorization": f"Bearer {operator_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(ack["alert"]["status"], "ACKNOWLEDGED")
        status, action = self._request(
            "POST", f"/api/alerts/{alert_id}/corrective-action",
            {"action": "SIMULATED: enabled virtual aerator response and monitored DO trend."},
            {"Authorization": f"Bearer {operator_tok}"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(action["provenance"], "OPERATOR_RECORDED")
        status, _ = self._request(
            "POST", f"/api/alerts/{alert_id}/verify",
            {"note": "Premature simulated recovery check"},
            {"Authorization": f"Bearer {operator_tok}"},
        )
        self.assertEqual(status, 400)

        # A subsequent fresh synthetic sample demonstrates recovery; no physical feedback is implied.
        status, recovered = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 5.8,
             "temp_c": 28.0, "ph": 7.3, "tds_ppm": 348, "source": "WEB_SIMULATOR",
             "observed_at": datetime.now(timezone.utc).isoformat()}, headers,
        )
        self.assertEqual(status, 200)
        self.assertEqual(recovered["decision"]["risk_status"], "Normal")
        self.assertEqual(recovered["pond"]["aerator_feedback"], "UNVERIFIED")
        status, verified = self._request(
            "POST", f"/api/alerts/{alert_id}/verify",
            {"note": "SIMULATION: subsequent synthetic DO reading recovered to 5.8 mg/L."},
            {"Authorization": f"Bearer {operator_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(verified["alert"]["status"], "RESOLVED")

        status, handover = self._request(
            "POST", "/api/handovers",
            {"shift_name": "Simulation day-to-night", "incoming_user": "Incoming operator",
             "priority_ponds": "Pond 01 synthetic recovery scenario",
             "summary": "Synthetic low-DO event acknowledged and recovery verified from subsequent simulated telemetry."},
            {"Authorization": f"Bearer {manager_tok}"},
        )
        self.assertEqual(status, 201)
        audit_types = {row["event_type"] for row in self.app.conn.execute("SELECT event_type FROM audit_logs").fetchall()}
        self.assertIn("ALERT_TRIGGERED", audit_types)
        self.assertIn("ALERT_ACK", audit_types)
        self.assertIn("CORRECTIVE_ACTION_RECORDED", audit_types)
        action_log = self.app.conn.execute(
            "SELECT summary, details_json FROM audit_logs WHERE event_type = 'CORRECTIVE_ACTION_RECORDED' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertIn("SIMULATED", action_log["summary"])
        self.assertIn("OPERATOR_RECORDED", action_log["details_json"])
        self.assertIn("RECOVERY_VERIFIED", audit_types)
        self.assertIn("SHIFT_HANDOVER", audit_types)

    def test_overview_preserves_latest_accepted_reading_after_out_of_order_history_fills_window(self):
        token = self._login("integrator")
        headers = {"Authorization": f"Bearer {token}"}
        status, accepted = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.3,
             "source": "API_HISTORY_WINDOW_TEST", "sequence_id": "api-overview-latest-accepted"},
            headers,
        )
        self.assertEqual(status, 200)
        old_anchor = datetime.now(timezone.utc) - timedelta(minutes=10)
        for index in range(30):
            observed_at = (old_anchor - timedelta(seconds=index)).isoformat().replace("+00:00", "Z")
            status, rejected = self._request(
                "POST", "/api/telemetry",
                {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 2.0,
                 "source": "API_HISTORY_WINDOW_TEST", "sequence_id": f"api-overview-out-of-order-{index}",
                 "observed_at": observed_at},
                headers,
            )
            self.assertEqual(status, 200)
            self.assertTrue(rejected["out_of_order"])

        status, overview = self._request("GET", "/api/overview", headers=headers)
        self.assertEqual(status, 200)
        pond = next(item for item in overview["ponds"] if item["id"] == "pond-01")
        self.assertEqual(len(pond["recent_readings"]), 24)
        self.assertTrue(all(row["quality_status"] == "OUT_OF_ORDER" for row in pond["recent_readings"]))
        self.assertEqual(pond["current_do"], 6.3)
        self.assertEqual(pond["latest_accepted_reading"]["do_mg_l"], 6.3)
        self.assertEqual(pond["latest_accepted_reading"]["sequence_id"], "api-overview-latest-accepted")
        self.assertEqual(pond["latest_accepted_reading"]["observed_at"], accepted["reading"]["observed_at"])

    def test_legacy_overview_filters_device_inventory_by_active_role(self):
        owner = self._login("owner")
        technician = self._login("technician")
        owner_status, owner_overview = self._request(
            "GET", "/api/overview", headers={"Authorization": f"Bearer {owner}"},
        )
        technician_status, technician_overview = self._request(
            "GET", "/api/overview", headers={"Authorization": f"Bearer {technician}"},
        )
        self.assertEqual(owner_status, 200)
        self.assertEqual(owner_overview["devices"], [])
        self.assertEqual(owner_overview["calibrations"], [])
        self.assertEqual(technician_status, 200)
        self.assertTrue(technician_overview["devices"])

    def test_cross_farm_tenant_isolation_for_overview_telemetry_and_alerts(self):
        farm_id = "farm-tenant-b"
        pond_id = "pond-tenant-b-01"
        device_id = "device-tenant-b-01"
        device_key = "tenant-b-device-key-for-isolation-test"
        now = datetime.now(timezone.utc).isoformat()

        self.app.conn.execute(
            "INSERT INTO farms (id, name, location, district, hatchery_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (farm_id, "Tenant B Farm", "Test Location", "Mysuru", "Freshwater", now),
        )
        pond = dict(self.app.conn.execute("SELECT * FROM ponds WHERE id='pond-01'").fetchone())
        pond.update({"id": pond_id, "farm_id": farm_id, "code": "TB-01", "name": "Tenant B Pond"})
        pond_columns = list(pond)
        self.app.conn.execute(
            f"INSERT INTO ponds ({', '.join(pond_columns)}) VALUES ({', '.join('?' for _ in pond_columns)})",
            tuple(pond[column] for column in pond_columns),
        )
        self.app.conn.execute(
            """INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol,
               firmware_version, status, last_heartbeat, api_key, api_key_hash, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (device_id, pond_id, "TENANT-B-DEVICE-01", "DO_SENSOR", "HTTP", "test",
             "ONLINE", None, "", hash_device_api_key(device_key), now),
        )
        user_id = "usr-tenant-b-operator"
        self.app.conn.execute(
            """INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
               VALUES (?, ?, ?, ?, ?, 1, ?)""",
            (user_id, "tenant_b_operator", "Tenant B Operator", "operator",
             hash_password("pondiq123"), now),
        )
        self.app.conn.execute(
            "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, ?, ?)",
            (user_id, farm_id, "operator", now),
        )
        self.app.conn.commit()

        integrator_a = self._login("integrator")
        operator_a = self._login("operator")
        operator_b = self._login("tenant_b_operator")
        headers_a = {"Authorization": f"Bearer {integrator_a}"}
        headers_operator_a = {"Authorization": f"Bearer {operator_a}"}
        headers_b = {"Authorization": f"Bearer {operator_b}"}

        status, overview_a = self._request("GET", "/api/overview", headers=headers_a)
        self.assertEqual(status, 200)
        self.assertTrue(overview_a["ponds"])
        self.assertTrue(all(item["farm_id"] == "farm-mysuru-01" for item in overview_a["ponds"]))
        status, overview_b = self._request("GET", "/api/overview", headers=headers_b)
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in overview_b["ponds"]], [pond_id])

        # Neither authenticated tenant can ingest into the other tenant's pond.
        status, _ = self._request(
            "POST", "/api/telemetry",
            {"pond_id": pond_id, "device_id": device_id, "do_mg_l": 6.0}, headers_a,
        )
        self.assertEqual(status, 404)
        status, _ = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.0}, headers_b,
        )
        self.assertEqual(status, 404)

        # Tenant B's valid operator telemetry can create an alert, but tenant A cannot acknowledge it.
        status, alert_result = self._request(
            "POST", "/api/telemetry",
            {"pond_id": pond_id, "device_id": device_id, "do_mg_l": 2.0,
             "source": "TENANT_ISOLATION_TEST", "sequence_id": "tenant-b-low-do-1"},
            headers_b,
        )
        self.assertEqual(status, 200)
        alert_id = alert_result["alert_created_id"]
        self.assertIsNotNone(alert_id)
        status, _ = self._request(
            "POST", f"/api/alerts/{alert_id}/acknowledge",
            {"note": "Attempted cross-farm acknowledgement"}, headers_operator_a,
        )
        self.assertEqual(status, 404)

        # A valid device key is still bound to its own tenant's pond.
        status, _ = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.0},
            {"X-Device-Key": device_key},
        )
        self.assertEqual(status, 403)

    def test_recovery_verification_uses_accepted_reading_not_client_claim(self):
        integrator = self._login("integrator")
        operator = self._login("operator")
        integrator_headers = {"Authorization": f"Bearer {integrator}"}
        operator_headers = {"Authorization": f"Bearer {operator}"}
        status, low = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 2.0,
             "source": "RECOVERY_INTEGRITY_TEST", "sequence_id": "recovery-integrity-low"},
            integrator_headers,
        )
        self.assertEqual(status, 200)
        alert_id = low["alert_created_id"]

        # An OPEN alert cannot be resolved, even if the caller invents a high DO value.
        status, _ = self._request(
            "POST", f"/api/alerts/{alert_id}/verify", {"recovery_do": 9.0}, operator_headers,
        )
        self.assertEqual(status, 409)
        self._request("POST", f"/api/alerts/{alert_id}/acknowledge", {"note": "Operator inspected pond"}, operator_headers)

        status, mismatch = self._request(
            "POST", f"/api/alerts/{alert_id}/verify", {"recovery_do": 9.0}, operator_headers,
        )
        self.assertEqual(status, 409)
        self.assertEqual(mismatch["code"], "RECOVERY_READING_MISMATCH")
        status, forced = self._request(
            "POST", f"/api/alerts/{alert_id}/verify", {"force_verify": True}, operator_headers,
        )
        self.assertEqual(status, 400)
        self.assertEqual(forced["error"].find("Force verification is not supported") >= 0, True)
        self.assertEqual(self.app.conn.execute("SELECT status FROM alerts WHERE id = ?", (alert_id,)).fetchone()["status"], "ACKNOWLEDGED")

        status, delayed_high = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 5.8,
             "source": "RECOVERY_INTEGRITY_TEST", "sequence_id": "recovery-integrity-old-high",
             "observed_at": "2020-01-01T00:00:00Z"},
            integrator_headers,
        )
        self.assertEqual(status, 200)
        self.assertTrue(delayed_high["out_of_order"])
        status, blocked = self._request(
            "POST", f"/api/alerts/{alert_id}/verify", {"note": "Rejected old sample cannot prove recovery"},
            operator_headers,
        )
        self.assertEqual(status, 400)
        self.assertIn("Latest accepted DO", blocked["error"])

        status, recovered = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 5.8,
             "source": "RECOVERY_INTEGRITY_TEST", "sequence_id": "recovery-integrity-high"},
            integrator_headers,
        )
        self.assertEqual(status, 200)
        status, verified = self._request(
            "POST", f"/api/alerts/{alert_id}/verify", {"note": "Subsequent accepted telemetry confirms recovery"},
            operator_headers,
        )
        self.assertEqual(status, 200)
        self.assertEqual(verified["alert"]["recovery_do"], 5.8)
        self.assertEqual(verified["alert"]["status"], "RESOLVED")

    def test_api_rejects_sequence_id_reuse_with_different_payload(self):
        token = self._login("integrator")
        headers = {"Authorization": f"Bearer {token}"}
        payload = {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.1,
                   "source": "API_SEQUENCE_TEST", "sequence_id": "api-sequence-conflict-1"}
        status, accepted = self._request("POST", "/api/telemetry", payload, headers)
        self.assertEqual(status, 200)
        status, conflict = self._request(
            "POST", "/api/telemetry", {**payload, "do_mg_l": 2.0}, headers
        )
        self.assertEqual(status, 409)
        self.assertEqual(conflict["code"], "SEQUENCE_REUSE_CONFLICT")
        status, overview = self._request("GET", "/api/overview", headers=headers)
        self.assertEqual(status, 200)
        pond = next(item for item in overview["ponds"] if item["id"] == "pond-01")
        self.assertEqual(pond["current_do"], 6.1)
        self.assertEqual(pond["last_reading_at"], accepted["reading"]["observed_at"])
        self.assertEqual(self.app.conn.execute(
            "SELECT COUNT(*) FROM readings WHERE sequence_id='api-sequence-conflict-1'"
        ).fetchone()[0], 1)

    def test_out_of_order_telemetry_is_exposed_without_changing_authenticated_overview_state(self):
        token = self._login("integrator")
        headers = {"Authorization": f"Bearer {token}"}
        anchor = datetime.now(timezone.utc)
        newer_at = (anchor + timedelta(seconds=10)).isoformat().replace("+00:00", "Z")
        older_at = (anchor + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")
        self.app.conn.execute(
            """INSERT INTO devices (id, pond_id, hardware_id, device_type, protocol,
               firmware_version, status, last_heartbeat, api_key, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("dev-esp32-01-alt-api", "pond-01", "TEST-ALT-API-01", "DO_SENSOR", "HTTP",
             "test", "ONLINE", None, "", datetime.now(timezone.utc).isoformat()),
        )
        self.app.conn.commit()

        status, accepted = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.3,
             "source": "API_ORDER_TEST", "observed_at": newer_at, "sequence_id": "api-order-newer"},
            headers,
        )
        self.assertEqual(status, 200)
        self.assertFalse(accepted["out_of_order"])

        status, rejected = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01-alt-api", "do_mg_l": 2.0,
             "source": "API_ORDER_TEST", "observed_at": older_at, "sequence_id": "api-order-older"},
            headers,
        )
        self.assertEqual(status, 200)
        self.assertTrue(rejected["out_of_order"])
        self.assertEqual(rejected["reading"]["quality_status"], "OUT_OF_ORDER")

        status, overview = self._request("GET", "/api/overview", headers=headers)
        self.assertEqual(status, 200)
        pond = next(item for item in overview["ponds"] if item["id"] == "pond-01")
        self.assertEqual(pond["current_do"], 6.3)
        self.assertEqual(pond["last_reading_at"], accepted["reading"]["observed_at"])
        self.assertEqual(pond["recent_readings"][-1]["quality_status"], "OUT_OF_ORDER")
        self.assertTrue(any(
            row["quality_status"] != "OUT_OF_ORDER" and row["do_mg_l"] == 6.3
            for row in pond["recent_readings"]
        ))

    def test_corrective_action_requires_acknowledgement_and_nonempty_text(self):
        integrator_tok = self._login("integrator")
        operator_tok = self._login("operator")
        status, low = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "do_mg_l": 2.2, "temp_c": 29.0, "source": "WEB_SIMULATOR"},
            {"Authorization": f"Bearer {integrator_tok}"},
        )
        self.assertEqual(status, 200)
        alert_id = low["alert_created_id"]
        operator_headers = {"Authorization": f"Bearer {operator_tok}"}
        status, _ = self._request(
            "POST", f"/api/alerts/{alert_id}/corrective-action", {"action": "SIMULATED: respond"}, operator_headers
        )
        self.assertEqual(status, 409)
        self._request("POST", f"/api/alerts/{alert_id}/acknowledge", {"note": "SIMULATED: acknowledged"}, operator_headers)
        status, _ = self._request(
            "POST", f"/api/alerts/{alert_id}/corrective-action", {"action": "   "}, operator_headers
        )
        self.assertEqual(status, 400)
        status, _ = self._request(
            "POST", f"/api/alerts/{alert_id}/corrective-action", {"action": "x" * 2001}, operator_headers
        )
        self.assertEqual(status, 400)

    def test_web_simulator_stale_sample_is_persisted_as_stale_and_synthetic(self):
        token = self._login("integrator")
        status, result = self._request(
            "POST", "/api/telemetry",
            {"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 2.4,
             "temp_c": 29.0, "source": "WEB_SIMULATOR", "observed_at": "2020-01-01T00:00:00Z"},
            {"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status, 200)
        row = self.app.conn.execute(
            "SELECT quality_status, quality_flags, observed_at_source FROM readings WHERE source = 'WEB_SIMULATOR' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(row["quality_status"], "STALE")
        self.assertIn("SENSOR_STALE", row["quality_flags"])
        self.assertIn("SYNTHETIC_SOURCE", row["quality_flags"])
        self.assertEqual(row["observed_at_source"], "SOURCE_SUPPLIED")
        self.assertEqual(result["pond"]["fault_active"], 1)

    def test_full_closed_loop_monitor_ack_recover_verify_audit(self):
        op_tok = self._login("operator")
        mgr_tok = self._login("manager")
        tech_tok = self._login("technician")
        admin_tok = self._login("admin")

        # 1. Admin registers a new device and gets an API key
        status, dev_res = self._request(
            "POST",
            "/api/devices",
            {"pond_id": "pond-01", "hardware_id": "PONDIQ-ESP32-TEST99"},
            {"Authorization": f"Bearer {admin_tok}"},
        )
        self.assertEqual(status, 201)
        device_key = dev_res["api_key_once"]

        # 2. Device pushes critical DO telemetry via X-Device-Key -> triggers Aerator ON & Critical Alert
        status, tel_res = self._request(
            "POST",
            "/api/telemetry",
            {"do_mg_l": 2.45, "temp_c": 29.1, "ph": 7.2, "tds_ppm": 355},
            {"X-Device-Key": device_key},
        )
        self.assertEqual(status, 200)
        self.assertEqual(tel_res["decision"]["risk_status"], "Critical")
        self.assertTrue(tel_res["decision"]["aerator_command"])
        self.assertEqual(tel_res["pond"]["aerator_feedback"], "UNVERIFIED")
        self.assertEqual(tel_res["pond"]["aerator_commanded"], 1)
        alert_id = tel_res["alert_created_id"]
        self.assertIsNotNone(alert_id)

        # 3. Operator acknowledges the alert
        status, ack_res = self._request(
            "POST",
            f"/api/alerts/{alert_id}/acknowledge",
            {"note": "Checked pond-01 paddlewheel"},
            {"Authorization": f"Bearer {op_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(ack_res["alert"]["status"], "ACKNOWLEDGED")

        # 4. Verifying recovery while DO is still 2.45 must be rejected
        status, _ = self._request(
            "POST",
            f"/api/alerts/{alert_id}/verify",
            {"note": "Premature verify"},
            {"Authorization": f"Bearer {op_tok}"},
        )
        self.assertEqual(status, 400)

        # 5. Telemetry recovers above OFF threshold (5.5 mg/L) -> Aerator turns OFF
        status, rec_res = self._request(
            "POST",
            "/api/telemetry",
            {"do_mg_l": 5.5, "temp_c": 28.0, "ph": 7.4, "tds_ppm": 350},
            {"X-Device-Key": device_key},
        )
        self.assertEqual(status, 200)
        self.assertFalse(rec_res["decision"]["aerator_command"])
        self.assertEqual(rec_res["decision"]["risk_status"], "Normal")
        self.assertEqual(rec_res["pond"]["aerator_feedback"], "UNVERIFIED")

        # 6. Operator verifies recovery -> Alert RESOLVED
        status, ver_res = self._request(
            "POST",
            f"/api/alerts/{alert_id}/verify",
            {"note": "Confirmed DO stabilized at 5.5 mg/L"},
            {"Authorization": f"Bearer {op_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(ver_res["alert"]["status"], "RESOLVED")

        # 7. Technician calibrates device & clears fault on pond-04
        status, cal_res = self._request(
            "POST",
            "/api/calibrations",
            {
                "device_id": "dev-esp32-04",
                "parameter": "DO (mg/L)",
                "reference_value": 8.20,
                "measured_value": 8.05,
                "notes": "Replaced probe membrane",
            },
            {"Authorization": f"Bearer {tech_tok}"},
        )
        self.assertEqual(status, 201)
        self.assertAlmostEqual(cal_res["offset_value"], 0.15, places=2)

        # 8. Manager validates hysteresis config guard & submits shift handover
        status, _ = self._request(
            "POST",
            "/api/ponds/pond-01/config",
            {"on_threshold": 5.5, "off_threshold": 4.0},
            {"Authorization": f"Bearer {mgr_tok}"},
        )
        self.assertEqual(status, 400)

        status, ho_res = self._request(
            "POST",
            "/api/handovers",
            {
                "shift_name": "Day -> Night",
                "incoming_user": "Karthik Gowda",
                "priority_ponds": "Pond 01 recovered",
                "summary": "All aerators responsive and verified.",
            },
            {"Authorization": f"Bearer {mgr_tok}"},
        )
        self.assertEqual(status, 201)

        # 9. Verify full audit trail exists in overview (authenticated operator session)
        status, ov = self._request("GET", "/api/overview", headers={"Authorization": f"Bearer {mgr_tok}"})
        self.assertEqual(status, 200)
        event_types = {log["event_type"] for log in ov["audit_logs"]}
        device_command_event = self.app.conn.execute(
            "SELECT actor_user_id, actor_device_id FROM audit_logs WHERE event_type='AERATOR_CMD' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertIsNone(device_command_event["actor_user_id"])
        self.assertEqual(device_command_event["actor_device_id"], dev_res["device"]["id"])
        operator_ack_event = self.app.conn.execute(
            "SELECT actor_user_id, actor_device_id FROM audit_logs WHERE event_type='ALERT_ACK' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(operator_ack_event["actor_user_id"], "usr-operator")
        self.assertIsNone(operator_ack_event["actor_device_id"])
        for expected in [
            "DEVICE_REGISTERED",
            "AERATOR_CMD",
            "ALERT_TRIGGERED",
            "ALERT_ACK",
            "RECOVERY_VERIFIED",
            "CALIBRATION",
            "SHIFT_HANDOVER",
        ]:
            self.assertIn(expected, event_types)


    def test_user_telemetry_accepts_pond_code_and_checks_resolved_device_ownership(self):
        integrator_tok = self._login("integrator")
        row = self.app.conn.execute(
            """
            SELECT p.id AS pond_id, p.code AS pond_code, d.id AS device_id
            FROM ponds p JOIN devices d ON d.pond_id = p.id
            ORDER BY p.code LIMIT 1
            """
        ).fetchone()
        self.assertIsNotNone(row)

        status, result = self._request(
            "POST",
            "/api/telemetry",
            {
                "pond_id": row["pond_code"],
                "device_id": row["device_id"],
                "do_mg_l": 5.4,
                "temp_c": 28.0,
                "ph": 7.2,
                "tds_ppm": 350,
            },
            {"Authorization": f"Bearer {integrator_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["pond"]["id"], row["pond_id"])

        other = self.app.conn.execute(
            "SELECT id FROM ponds WHERE id != ? ORDER BY id LIMIT 1",
            (row["pond_id"],),
        ).fetchone()
        status, _ = self._request(
            "POST",
            "/api/telemetry",
            {
                "pond_id": other["id"],
                "device_id": row["device_id"],
                "do_mg_l": 5.4,
            },
            {"Authorization": f"Bearer {integrator_tok}"},
        )
        self.assertEqual(status, 404)

    def test_telemetry_only_integrator_cannot_override_legacy_api_control_policy(self):
        token = self._login("integrator")
        status, _ = self._request(
            "POST",
            "/api/telemetry",
            {
                "pond_id": "P-01",
                "device_id": "dev-esp32-01",
                "do_mg_l": 7.0,
                "mode": "MANUAL",
                "manual_aerator_on": True,
                "fault_injected": True,
            },
            {"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(status, 200)
        pond = self.app.conn.execute(
            "SELECT mode, aerator_commanded, fault_active FROM ponds WHERE id = 'pond-01'"
        ).fetchone()
        self.assertEqual(pond["mode"], "AUTO")
        self.assertEqual(pond["aerator_commanded"], 0)
        self.assertEqual(pond["fault_active"], 0)

    def test_command_state_is_not_reported_as_physical_feedback(self):
        manager_tok = self._login("manager")
        status, result = self._request(
            "POST",
            "/api/ponds/pond-01/command",
            {"mode": "MANUAL", "target_state": True},
            {"Authorization": f"Bearer {manager_tok}"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["pond"]["aerator_commanded"], 1)
        self.assertEqual(result["pond"]["aerator_feedback"], "UNVERIFIED")

        status, overview = self._request(
            "GET",
            "/api/overview",
            headers={"Authorization": f"Bearer {manager_tok}"},
        )
        self.assertEqual(status, 200)
        command = overview["commands"][0]
        self.assertEqual(command["feedback_state"], "UNVERIFIED")
        self.assertIsNone(command["confirmed_at"])


    def test_legacy_command_feedback_labels_are_downgraded_on_migration(self):
        legacy_path = Path(self.tmpdir.name) / "legacy_feedback.db"
        conn = init_db(legacy_path, seed=True)
        # Simulate a database created by the released v1 application before v2 existed.
        conn.execute("DELETE FROM schema_migrations WHERE version >= 2")
        conn.execute("PRAGMA user_version = 1")
        conn.execute("UPDATE ponds SET aerator_feedback = 'CONFIRMED_ON' WHERE id = 'pond-03'")
        conn.execute("UPDATE readings SET aerator_feedback = 'CONFIRMED_ON'")
        conn.execute("UPDATE commands SET feedback_state = 'CONFIRMED_ON', confirmed_at = created_at")
        conn.commit()
        conn.close()

        migrated = init_db(legacy_path, seed=False)
        try:
            pond = migrated.execute(
                "SELECT aerator_feedback FROM ponds WHERE id = 'pond-03'"
            ).fetchone()
            reading = migrated.execute(
                "SELECT aerator_feedback FROM readings LIMIT 1"
            ).fetchone()
            command = migrated.execute(
                "SELECT feedback_state, confirmed_at FROM commands LIMIT 1"
            ).fetchone()
            self.assertEqual(pond["aerator_feedback"], "UNVERIFIED")
            self.assertEqual(reading["aerator_feedback"], "UNVERIFIED")
            self.assertEqual(command["feedback_state"], "UNVERIFIED")
            self.assertIsNone(command["confirmed_at"])
        finally:
            migrated.close()



    def test_csv_export_neutralizes_spreadsheet_formula_cells(self):
        self.app.conn.execute(
            "UPDATE ponds SET name = ?, species = ?, seed_batch_code = ? WHERE id = ?",
            ("=HYPERLINK(\"https://attacker.invalid\")", "+cmd|' /C calc'!A0", "\t@SUM(1,1)", "pond-01"),
        )
        self.app.conn.commit()

        report = self.app.export_report_csv("farm-mysuru-01")
        rows = list(csv.reader(report.splitlines()))
        pond_row = next(row for row in rows[1:] if row[0] == "P-01")
        self.assertEqual(pond_row[1], "'=HYPERLINK(\"https://attacker.invalid\")")
        self.assertEqual(pond_row[2], "'+cmd|' /C calc'!A0")
        self.assertEqual(pond_row[3], "'\t@SUM(1,1)")

    def test_calibration_audit_failure_rolls_back_measurement_record(self):
        technician = self.app.login("technician", "pondiq123")["user"]
        before = self.app.conn.execute("SELECT COUNT(*) FROM calibrations").fetchone()[0]
        heartbeat = dict(self.app.conn.execute("SELECT status, last_heartbeat FROM devices WHERE id='dev-esp32-01'").fetchone())
        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.app.record_calibration({"device_id": "dev-esp32-01", "reference_value": 8.0, "measured_value": 7.8}, technician)
        self.assertEqual(self.app.conn.execute("SELECT COUNT(*) FROM calibrations").fetchone()[0], before)
        self.assertEqual(dict(self.app.conn.execute("SELECT status, last_heartbeat FROM devices WHERE id='dev-esp32-01'").fetchone()), heartbeat)
        self.assertFalse(self.app.conn.in_transaction)

    def test_device_key_rotation_and_revocation_roll_back_when_audit_write_fails(self):
        admin = self.app.login("admin", "pondiq123")["user"]
        status, created = self.app.register_device(
            {"pond_id": "pond-01", "hardware_id": "ROLLBACK-DEVICE-KEY-01"}, admin
        )
        self.assertEqual(status, 201)
        device_id = created["device"]["id"]
        original_key = created["api_key_once"]

        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaisesRegex(RuntimeError, "audit unavailable"):
                self.app.rotate_device_key(device_id, admin)
        self.assertIsNotNone(self.app.authenticate_device(original_key), "Failed rotation must preserve the old credential")
        if hasattr(self.app.conn, "in_transaction"):
            self.assertFalse(self.app.conn.in_transaction)

        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaisesRegex(RuntimeError, "audit unavailable"):
                self.app.revoke_device_key(device_id, admin)
        self.assertIsNotNone(self.app.authenticate_device(original_key), "Failed revocation must preserve the active credential")
        if hasattr(self.app.conn, "in_transaction"):
            self.assertFalse(self.app.conn.in_transaction)

    def test_membership_creation_rolls_back_when_audit_write_fails(self):
        admin = self.app.login("admin", "pondiq123")["user"]
        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.app.create_farm_user(
                    "farm-mysuru-01", "rollback_user", "Rollback User",
                    "long-enough-password", "operator", admin,
                )
        self.assertIsNone(
            self.app.conn.execute("SELECT id FROM users WHERE username = ?", ("rollback_user",)).fetchone()
        )

    def test_membership_role_change_rolls_back_when_audit_write_fails(self):
        admin = self.app.login("admin", "pondiq123")["user"]
        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.app.update_farm_membership("farm-mysuru-01", "usr-operator", "manager", admin)
        role = self.app.conn.execute(
            "SELECT role FROM farm_memberships WHERE farm_id = ? AND user_id = ?",
            ("farm-mysuru-01", "usr-operator"),
        ).fetchone()["role"]
        self.assertEqual(role, "operator")

    def test_membership_removal_rolls_back_when_audit_write_fails(self):
        admin = self.app.login("admin", "pondiq123")["user"]
        operator_session = self.app.login("operator", "pondiq123")["token"]
        with patch("backend.server.append_audit", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.app.remove_farm_membership("farm-mysuru-01", "usr-operator", admin)
        membership = self.app.conn.execute(
            "SELECT 1 FROM farm_memberships WHERE farm_id = ? AND user_id = ?",
            ("farm-mysuru-01", "usr-operator"),
        ).fetchone()
        self.assertIsNotNone(membership)
        self.assertIsNotNone(self.app.authenticate_token(operator_session), "Failed membership removal must preserve the user's session")

    def test_audit_events_require_valid_farm_ownership(self):
        pond = self.app.conn.execute("SELECT id, farm_id FROM ponds LIMIT 1").fetchone()
        self.assertIsNotNone(pond)

        with self.assertRaisesRegex(ValueError, "associated with a farm"):
            append_audit(self.app.conn, "TEST", "tester", "operator", "missing tenant")

        with self.assertRaisesRegex(ValueError, "unknown pond"):
            append_audit(
                self.app.conn, "TEST", "tester", "operator", "unknown pond",
                pond_id="pond-does-not-exist",
            )

        self.app.conn.execute(
            "INSERT INTO farms (id, name, location, district, hatchery_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("farm-other-test", "Other farm", "Mysuru", "Mysuru", "Freshwater", "2026-01-01T00:00:00Z"),
        )
        with self.assertRaisesRegex(ValueError, "does not match"):
            append_audit(
                self.app.conn, "TEST", "tester", "operator", "cross-tenant pond audit",
                pond_id=pond["id"], farm_id="farm-other-test",
            )

        append_audit(
            self.app.conn, "TEST", "tester", "operator", "valid farm event",
            farm_id=pond["farm_id"],
        )
        self.app.conn.commit()
        saved = self.app.conn.execute(
            "SELECT farm_id FROM audit_logs WHERE summary = ?", ("valid farm event",)
        ).fetchone()
        self.assertEqual(saved["farm_id"], pond["farm_id"])

        append_audit(
            self.app.conn, "USER_ACTOR_TEST", "Karthik Gowda", "operator", "actor linked user event",
            farm_id=pond["farm_id"], actor_user_id="usr-operator",
        )
        append_audit(
            self.app.conn, "DEVICE_ACTOR_TEST", "PONDIQ-ESP32-01", "integrator", "actor linked device event",
            pond_id=pond["id"], actor_device_id="dev-esp32-01",
        )
        with self.assertRaisesRegex(ValueError, "user actor must be a member"):
            append_audit(
                self.app.conn, "INVALID_USER_ACTOR", "Karthik Gowda", "operator", "cross-farm user actor",
                farm_id="farm-other-test", actor_user_id="usr-operator",
            )
        with self.assertRaisesRegex(ValueError, "device actor must belong"):
            append_audit(
                self.app.conn, "INVALID_DEVICE_ACTOR", "PONDIQ-ESP32-01", "integrator", "cross-farm device actor",
                farm_id="farm-other-test", actor_device_id="dev-esp32-01",
            )
        with self.assertRaisesRegex(ValueError, "both a user and device actor"):
            append_audit(
                self.app.conn, "AMBIGUOUS_ACTOR", "ambiguous", "integrator", "two actor identities",
                farm_id=pond["farm_id"], actor_user_id="usr-operator", actor_device_id="dev-esp32-01",
            )
        user_actor = self.app.conn.execute(
            "SELECT actor_user_id, actor_device_id FROM audit_logs WHERE event_type='USER_ACTOR_TEST'"
        ).fetchone()
        self.assertEqual(user_actor["actor_user_id"], "usr-operator")
        self.assertIsNone(user_actor["actor_device_id"])
        device_actor = self.app.conn.execute(
            "SELECT actor_user_id, actor_device_id FROM audit_logs WHERE event_type='DEVICE_ACTOR_TEST'"
        ).fetchone()
        self.assertIsNone(device_actor["actor_user_id"])
        self.assertEqual(device_actor["actor_device_id"], "dev-esp32-01")

if __name__ == "__main__":
    unittest.main()
