import asyncio
import contextlib
import io
import json
import os
import ipaddress
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx

from backend.asgi import create_asgi_app
from backend.database import ROLE_PERMISSIONS, SCHEMA_VERSION, get_connection, hash_password, init_db
from backend.server import PondIQApp, RateLimitUnavailable, build_content_security_policy
from backend.migrations import main as migration_cli_main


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

    def test_access_log_has_request_correlation_duration_and_no_auth_secrets(self):
        supplied_password = "pondiq123"
        with self.assertLogs("pondiq.access", level="INFO") as captured:
            response = self._request(
                "POST", "/api/auth/login",
                json={"username": "operator", "password": supplied_password},
            )
        self.assertEqual(response.status_code, 200, response.text)
        request_id = response.headers["X-Request-ID"]
        entries = [json.loads(record.getMessage()) for record in captured.records]
        entry = next(item for item in entries if item.get("event") == "http_request")
        self.assertEqual(entry["request_id"], request_id)
        self.assertEqual(entry["path"], "/api/auth/login")
        self.assertEqual(entry["status"], 200)
        self.assertIsInstance(entry["duration_ms"], (int, float))
        self.assertGreaterEqual(entry["duration_ms"], 0)
        combined = "\n".join(record.getMessage() for record in captured.records)
        self.assertNotIn(supplied_password, combined)
        self.assertNotIn(response.json()["token"], combined)
        self.assertNotIn("Authorization", combined)

    def test_access_log_uses_route_template_not_sensitive_resource_id_or_headers(self):
        enquiry_id = "private-enquiry-id-7f17b7b9"
        deletion_token = "private-deletion-token-4cf1d59b"
        with self.assertLogs("pondiq.access", level="WARNING") as captured:
            response = self._request(
                "DELETE",
                f"/api/pilot-interest/{enquiry_id}",
                headers={"X-Deletion-Token": deletion_token},
            )
        self.assertEqual(response.status_code, 404)
        entries = [json.loads(record.getMessage()) for record in captured.records]
        entry = next(item for item in entries if item.get("event") == "http_request")
        self.assertEqual(entry["path"], "/api/pilot-interest/{enquiry_id}")
        combined = "\n".join(record.getMessage() for record in captured.records)
        self.assertNotIn(enquiry_id, combined)
        self.assertNotIn(deletion_token, combined)
        self.assertNotIn("X-Deletion-Token", combined)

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
        self.assertEqual(response.headers.get("Strict-Transport-Security"), "max-age=31536000; includeSubDomains")

    def test_asgi_corrective_action_route_records_audited_operator_action(self):
        integrator = self._login("integrator")
        operator = self._login("operator")
        low = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "do_mg_l": 2.1, "temp_c": 29.0, "source": "WEB_SIMULATOR",
                  "actor_user_id": "usr-admin", "actor_device_id": "dev-esp32-04"},
            headers={"Authorization": f"Bearer {integrator}"},
        )
        self.assertEqual(low.status_code, 200, low.text)
        alert_id = low.json()["alert_created_id"]
        ack = self._request(
            "POST", f"/api/alerts/{alert_id}/acknowledge",
            json={"note": "SIMULATED: acknowledged"},
            headers={"Authorization": f"Bearer {operator}"},
        )
        self.assertEqual(ack.status_code, 200, ack.text)
        action_text = "SIMULATED: <script>alert(1)</script> virtual aeration response"
        action = self._request(
            "POST", f"/api/alerts/{alert_id}/corrective-action",
            json={"action": action_text},
            headers={"Authorization": f"Bearer {operator}"},
        )
        self.assertEqual(action.status_code, 201, action.text)
        self.assertEqual(action.json()["action"], action_text)
        overview = self._request(
            "GET", "/api/overview", headers={"Authorization": f"Bearer {operator}"}
        )
        triggered = next(log for log in overview.json()["audit_logs"] if log["event_type"] == "ALERT_TRIGGERED")
        self.assertEqual(triggered["actor_user_id"], "usr-integrator")
        self.assertIsNone(triggered["actor_device_id"])
        event = next(log for log in overview.json()["audit_logs"] if log["event_type"] == "CORRECTIVE_ACTION_RECORDED")
        self.assertIn(action_text, event["summary"])
        self.assertEqual(event["actor_user_id"], "usr-operator")
        self.assertIsNone(event["actor_device_id"])
        page = self._request("GET", "/app/")
        self.assertIn("escapeHtml(l.summary)", page.text)


    def test_asgi_manual_field_reading_is_audited_and_read_only(self):
        token = self._login("operator")
        before = self.pond_app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        response = self._request("POST", "/api/readings/manual", json={
            "pond_id": "pond-01", "do_mg_l": 5.8,
            "measurement_method": "HANDHELD_DO_METER",
        }, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 200, response.text)
        reading = response.json()["reading"]
        self.assertEqual(reading["quality_status"], "LIVE_UNVERIFIED")
        self.assertEqual(reading["measurement_method"], "HANDHELD_DO_METER")
        self.assertEqual(reading["recorded_by_user_id"], "usr-operator")
        after = self.pond_app.conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
        self.assertEqual(after, before)
        bad = self._request("POST", "/api/readings/manual", json={
            "pond_id": "pond-01", "do_mg_l": 5.8,
            "measurement_method": "UNKNOWN",
        }, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(bad.status_code, 400)

    def test_asgi_pilot_enquiry_consent_admin_inbox_and_token_deletion(self):
        payload = {
            "contact_name": "Mysuru hatchery operator", "email": "operator@example.test",
            "preferred_contact": "EMAIL", "district": "Mysuru",
            "farm_type": "HATCHERY", "pond_count": 3,
            "biggest_challenge": "MULTI_POND_RECORDS", "consent": True,
        }
        denied = self._request("POST", "/api/pilot-interest", json={**payload, "consent": False})
        self.assertEqual(denied.status_code, 400)
        created = self._request("POST", "/api/pilot-interest", json=payload)
        self.assertEqual(created.status_code, 201, created.text)
        token = created.json()["deletion_token"]
        enquiry_id = created.json()["id"]
        owner = self._login("owner")
        self.assertEqual(self._request("GET", "/api/pilot-interest", headers={"Authorization": f"Bearer {owner}"}).status_code, 403)
        admin = self._login("admin")
        inbox = self._request("GET", "/api/pilot-interest", headers={"Authorization": f"Bearer {admin}"})
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(len(inbox.json()["enquiries"]), 1)
        self.pond_app.environment = "production"
        denied_production = self._request("GET", "/api/pilot-interest", headers={"Authorization": f"Bearer {admin}"})
        self.assertEqual(denied_production.status_code, 403)
        self.pond_app.environment = "development"
        updated = self._request("POST", f"/api/pilot-interest/{enquiry_id}/status", json={"status": "QUALIFIED"}, headers={"Authorization": f"Bearer {admin}"})
        self.assertEqual(updated.status_code, 200)
        wrong = self._request("DELETE", f"/api/pilot-interest/{enquiry_id}", headers={"X-Deletion-Token": "bad-token-value-123456789012345678"})
        self.assertEqual(wrong.status_code, 404)
        deleted = self._request("DELETE", f"/api/pilot-interest/{enquiry_id}", headers={"X-Deletion-Token": token})
        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.json()["deleted"])

    def test_role_permissions_are_enforced(self):
        token = self._login("owner")
        response = self._request(
            "POST", "/api/ponds/pond-01/command",
            json={"mode": "MANUAL", "target_state": True},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("required_permission", response.json())

    def test_role_permission_matrix_denies_unauthorized_sensitive_routes(self):
        integrator_token = self._login("integrator")
        low_do = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "do_mg_l": 2.0,
                  "source": "ROLE_MATRIX_TEST", "sequence_id": "role-matrix-low-do"},
            headers={"Authorization": f"Bearer {integrator_token}"},
        )
        self.assertEqual(low_do.status_code, 200, low_do.text)
        alert_id = low_do.json()["alert_created_id"]
        self.assertIsNotNone(alert_id)

        protected_routes = [
            ("GET", "/api/users", "manage_users", None),
            ("POST", "/api/users", "manage_users",
             {"username": "role_matrix_user", "display_name": "Role Matrix User", "password": "long-enough-test-password", "role": "operator"}),
            ("POST", "/api/memberships", "manage_users", {"user_id": "usr-owner", "role": "manager"}),
            ("POST", "/api/reset-demo", "manage_users", {}),
            ("POST", "/api/devices", "manage_devices", {"pond_id": "pond-01", "hardware_id": "ROLE-MATRIX-DEVICE"}),
            ("POST", "/api/devices/dev-esp32-01/rotate-key", "manage_devices", {}),
            ("POST", "/api/calibrations", "calibrate_sensor", {"device_id": "dev-esp32-01", "reference_value": 8.0, "measured_value": 7.9}),
            ("POST", "/api/handovers", "create_handover", {"summary": "role matrix test"}),
            ("POST", "/api/ponds/pond-01/command", "command_aerator", {"mode": "MANUAL", "target_state": True}),
            ("POST", "/api/ponds/pond-01/config", "configure_pond", {"on_threshold": 3.8, "off_threshold": 5.4}),
            ("POST", "/api/ponds/pond-01/fault", "manage_faults", {"active": True, "reason": "role matrix test"}),
            ("POST", f"/api/alerts/{alert_id}/acknowledge", "ack_alert", {"note": "role matrix test"}),
            ("POST", f"/api/alerts/{alert_id}/corrective-action", "ack_alert", {"action": "role matrix test"}),
            ("POST", f"/api/alerts/{alert_id}/verify", "verify_recovery", {"note": "role matrix test"}),
            ("GET", "/api/reports/export", "export_reports", None),
        ]

        for role in sorted(ROLE_PERMISSIONS):
            token = self._login(role)
            headers = {"Authorization": f"Bearer {token}"}
            overview = self._request("GET", "/api/overview", headers=headers)
            self.assertEqual(overview.status_code, 200, overview.text)
            if "view_devices" in ROLE_PERMISSIONS[role]:
                self.assertTrue(overview.json()["devices"], role)
            else:
                self.assertEqual(overview.json()["devices"], [], role)
                self.assertEqual(overview.json()["calibrations"], [], role)
            if "export_reports" in ROLE_PERMISSIONS[role]:
                exported = self._request("GET", "/api/reports/export?format=json", headers=headers)
                self.assertEqual(exported.status_code, 200, exported.text)
                if "view_devices" not in ROLE_PERMISSIONS[role]:
                    self.assertEqual(exported.json()["devices"], [], role)
                    self.assertEqual(exported.json()["calibrations"], [], role)
            for method, path, required_permission, payload in protected_routes:
                if required_permission in ROLE_PERMISSIONS[role]:
                    continue
                with self.subTest(role=role, method=method, path=path, permission=required_permission):
                    response = self._request(method, path, json=payload, headers=headers)
                    self.assertEqual(response.status_code, 403, response.text)
                    self.assertEqual(response.json().get("required_permission"), required_permission)

    def test_active_farm_membership_role_overrides_legacy_global_user_role(self):
        manager_token = self._login("manager")
        with self.pond_app.lock, self.pond_app.conn:
            self.pond_app.conn.execute(
                "UPDATE users SET role = 'owner' WHERE id = 'usr-manager'"
            )
        response = self._request(
            "GET", "/api/auth/me", headers={"Authorization": f"Bearer {manager_token}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["user"]["role"], "manager")
        self.assertIn("command_aerator", response.json()["user"]["permissions"])
        self.assertNotIn("manage_users", response.json()["user"]["permissions"])

    def test_readiness_returns_503_when_redis_is_unavailable(self):
        from unittest.mock import patch

        with patch.object(
            self.pond_app.login_limiter,
            "ready",
            side_effect=RateLimitUnavailable("redis down"),
        ):
            response = self._request("GET", "/api/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "not_ready")

    def test_static_html_receives_hash_based_csp(self):
        response = self._request("GET", "/app/")
        self.assertEqual(response.status_code, 200)
        csp = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertRegex(csp, r"script-src 'self' 'sha256-[A-Za-z0-9+/]+=*'")
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("script-src-attr 'none'", csp)
        self.assertIn("https://pondiq-api-gg5w.onrender.com", csp)
        self.assertIn("http://127.0.0.1:8766", csp)

    def test_csp_allows_only_configured_https_origins_and_local_http_bridge(self):
        with patch.dict(os.environ, {"PONDIQ_CSP_CONNECT_ORIGINS": "https://metrics.example, http://untrusted.example"}):
            csp = build_content_security_policy("<html><script>void 0;</script></html>")
        connect = csp.split("connect-src ", 1)[1].split(";", 1)[0]
        self.assertIn("https://metrics.example", connect)
        self.assertNotIn("http://untrusted.example", connect)
        self.assertIn("http://127.0.0.1:8766", connect)

    def test_oversized_body_is_rejected_before_json_parsing(self):
        response = self._request(
            "POST", "/api/auth/login",
            content=b" " * (1024 * 1024 + 1),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertIn("1 MiB", response.json()["error"])
        self.assertEqual(response.headers.get("Strict-Transport-Security"), "max-age=31536000; includeSubDomains")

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

    def test_login_fails_closed_when_shared_rate_limiter_is_unavailable(self):
        from unittest.mock import patch

        with patch.object(
            self.pond_app.login_limiter,
            "check",
            side_effect=RateLimitUnavailable("redis down"),
        ):
            response = self._request(
                "POST", "/api/auth/login",
                json={"username": "operator", "password": "pondiq123"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("temporarily unavailable", response.json()["error"])

    def test_unknown_api_endpoint_returns_json_404(self):
        response = self._request("GET", "/api/not-a-route")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"], "Unknown endpoint /api/not-a-route")

    def test_demo_reset_is_disabled_in_production(self):
        token = self._login("admin")
        self.pond_app.demo_reset_enabled = False
        before = self.pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
        response = self._request(
            "POST", "/api/reset-demo",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(response.json()["error"], "Demo reset is disabled in production")
        after = self.pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
        self.assertEqual(after, before)
        with self.assertRaises(PermissionError):
            self.pond_app.reset_demo()


    def test_device_telemetry_alert_recovery_and_handover_route_parity(self):
        admin_token = self._login("admin")
        operator_token = self._login("operator")
        manager_token = self._login("manager")
        technician_token = self._login("technician")

        status = self._request(
            "POST", "/api/devices",
            json={"pond_id": "pond-01", "hardware_id": "ASGI-ESP32-TEST01"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(status.status_code, 201, status.text)
        device_id = status.json()["device"]["id"]
        device_key = status.json()["api_key_once"]

        critical = self._request(
            "POST", "/api/telemetry",
            json={"do_mg_l": 2.4, "temp_c": 28.5, "ph": 7.2, "tds_ppm": 350,
                  "actor_user_id": "usr-admin", "actor_device_id": "dev-esp32-04"},
            headers={"X-Device-Key": device_key},
        )
        self.assertEqual(critical.status_code, 200, critical.text)
        self.assertEqual(critical.json()["pond"]["aerator_feedback"], "UNVERIFIED")
        alert_id = critical.json()["alert_created_id"]
        self.assertIsNotNone(alert_id)

        acknowledged = self._request(
            "POST", f"/api/alerts/{alert_id}/acknowledge",
            json={"note": "Operator inspected pond"},
            headers={"Authorization": f"Bearer {operator_token}"},
        )
        self.assertEqual(acknowledged.status_code, 200, acknowledged.text)

        recovered = self._request(
            "POST", "/api/telemetry",
            json={"do_mg_l": 5.6, "temp_c": 28.0, "ph": 7.3, "tds_ppm": 348},
            headers={"X-Device-Key": device_key},
        )
        self.assertEqual(recovered.status_code, 200, recovered.text)

        verified = self._request(
            "POST", f"/api/alerts/{alert_id}/verify",
            json={"note": "Recovery verified against current reading"},
            headers={"Authorization": f"Bearer {operator_token}"},
        )
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(verified.json()["alert"]["status"], "RESOLVED")

        calibration = self._request(
            "POST", "/api/calibrations",
            json={
                "device_id": device_id,
                "parameter": "DO (mg/L)",
                "reference_value": 8.2,
                "measured_value": 8.05,
                "notes": "ASGI route contract test",
            },
            headers={"Authorization": f"Bearer {technician_token}"},
        )
        self.assertEqual(calibration.status_code, 201, calibration.text)

        handover = self._request(
            "POST", "/api/handovers",
            json={
                "shift_name": "Day to Night",
                "incoming_user": "Night operator",
                "priority_ponds": "P-01",
                "summary": "ASGI route contract test",
            },
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        self.assertEqual(handover.status_code, 201, handover.text)

        overview = self._request(
            "GET", "/api/overview",
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        event_rows = overview.json()["audit_logs"]
        events = {event["event_type"] for event in event_rows}
        self.assertIn("ALERT_TRIGGERED", events)
        self.assertIn("RECOVERY_VERIFIED", events)
        self.assertIn("CALIBRATION", events)
        self.assertIn("SHIFT_HANDOVER", events)
        triggered = next(event for event in event_rows if event["event_type"] == "ALERT_TRIGGERED")
        self.assertEqual(triggered["actor_device_id"], device_id)
        self.assertIsNone(triggered["actor_user_id"])
        verified_event = next(event for event in event_rows if event["event_type"] == "RECOVERY_VERIFIED")
        self.assertEqual(verified_event["actor_user_id"], "usr-operator")
        calibration_event = next(event for event in event_rows if event["event_type"] == "CALIBRATION")
        self.assertEqual(calibration_event["actor_user_id"], "usr-tech")
        handover_event = next(event for event in event_rows if event["event_type"] == "SHIFT_HANDOVER")
        self.assertEqual(handover_event["actor_user_id"], "usr-manager")
        registration_event = next(event for event in event_rows if event["event_type"] == "DEVICE_REGISTERED")
        self.assertEqual(registration_event["actor_user_id"], "usr-admin")

    def test_membership_and_device_key_lifecycle_routes(self):
        admin_token = self._login("admin")
        created = self._request(
            "POST", "/api/users",
            json={
                "username": "asgi_member",
                "display_name": "ASGI Member",
                "password": "a-strong-test-password",
                "role": "operator",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        user_id = created.json()["user"]["id"]
        with self.pond_app.lock, self.pond_app.conn:
            self.pond_app.conn.execute(
                """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ("farm-session-survivor", "Surviving Membership Farm", "Test", "Test District",
                 "Freshwater", "2026-12-06T00:00:00Z"),
            )
            self.pond_app.conn.execute(
                """INSERT INTO farm_memberships (user_id, farm_id, role, created_at)
                   VALUES (?, ?, ?, ?)""",
                (user_id, "farm-session-survivor", "operator", "2026-12-06T00:00:00Z"),
            )
        member_login = self._request(
            "POST", "/api/auth/login",
            json={"username": "asgi_member", "password": "a-strong-test-password"},
        )
        self.assertEqual(member_login.status_code, 200, member_login.text)
        member_token = member_login.json()["token"]
        member_headers = {"Authorization": f"Bearer {member_token}", "X-Farm-ID": "farm-mysuru-01"}
        ambiguous_headers = {"Authorization": f"Bearer {member_token}"}
        self.assertEqual(self._request("GET", "/api/overview", headers=ambiguous_headers).status_code, 401)

        changed = self._request(
            "POST", "/api/memberships",
            json={"user_id": user_id, "role": "owner"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        denied_after_downgrade = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.0},
            headers=member_headers,
        )
        self.assertEqual(denied_after_downgrade.status_code, 401, denied_after_downgrade.text)

        changed = self._request(
            "POST", "/api/memberships",
            json={"user_id": user_id, "role": "manager"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        allowed_after_upgrade = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.0,
                  "source": "MEMBERSHIP_SESSION_TEST", "sequence_id": "membership-session-upgrade"},
            headers=member_headers,
        )
        self.assertEqual(allowed_after_upgrade.status_code, 200, allowed_after_upgrade.text)

        removed = self._request(
            "POST", f"/api/memberships/{user_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(removed.status_code, 200, removed.text)
        survivor_headers = {
            "Authorization": f"Bearer {member_token}",
            "X-Farm-ID": "farm-session-survivor",
        }
        denied_after_removal = self._request("GET", "/api/overview", headers=survivor_headers)
        self.assertEqual(denied_after_removal.status_code, 401, denied_after_removal.text)
        # Re-creating the removed membership must not resurrect the old token.
        with self.pond_app.lock, self.pond_app.conn:
            self.pond_app.conn.execute(
                "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, ?, ?)",
                (user_id, "farm-mysuru-01", "manager", "2026-12-06T00:00:00Z"),
            )
        old_token_after_readd = self._request("GET", "/api/overview", headers=member_headers)
        self.assertEqual(old_token_after_readd.status_code, 401, old_token_after_readd.text)
        fresh_login = self._request(
            "POST", "/api/auth/login",
            json={"username": "asgi_member", "password": "a-strong-test-password"},
        )
        self.assertEqual(fresh_login.status_code, 200, fresh_login.text)
        fresh_headers = {
            "Authorization": f"Bearer {fresh_login.json()['token']}",
            "X-Farm-ID": "farm-mysuru-01",
        }
        fresh_access = self._request("GET", "/api/overview", headers=fresh_headers)
        self.assertEqual(fresh_access.status_code, 200, fresh_access.text)
        denied_telemetry_after_removal = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": "dev-esp32-01", "do_mg_l": 6.0},
            headers=member_headers,
        )
        self.assertEqual(denied_telemetry_after_removal.status_code, 401, denied_telemetry_after_removal.text)

        registered = self._request(
            "POST", "/api/devices",
            json={"pond_id": "pond-01", "hardware_id": "ASGI-KEY-TEST01"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(registered.status_code, 201, registered.text)
        device_id = registered.json()["device"]["id"]
        first_key = registered.json()["api_key_once"]
        first_ingest = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": device_id, "do_mg_l": 6.2,
                  "source": "DEVICE_CREDENTIAL_LIFECYCLE", "sequence_id": "key-lifecycle-before-rotation"},
            headers={"X-Device-Key": first_key},
        )
        self.assertEqual(first_ingest.status_code, 200, first_ingest.text)

        rotated = self._request(
            "POST", f"/api/devices/{device_id}/rotate-key",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(rotated.status_code, 200, rotated.text)
        second_key = rotated.json()["api_key_once"]
        self.assertNotEqual(first_key, second_key)
        self.assertIsNone(self.pond_app.authenticate_device(first_key))
        self.assertIsNotNone(self.pond_app.authenticate_device(second_key))
        old_key_denied = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": device_id, "do_mg_l": 6.1},
            headers={"X-Device-Key": first_key},
        )
        self.assertEqual(old_key_denied.status_code, 401, old_key_denied.text)
        new_key_ingest = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": device_id, "do_mg_l": 6.1,
                  "source": "DEVICE_CREDENTIAL_LIFECYCLE", "sequence_id": "key-lifecycle-after-rotation"},
            headers={"X-Device-Key": second_key},
        )
        self.assertEqual(new_key_ingest.status_code, 200, new_key_ingest.text)

        revoked = self._request(
            "POST", f"/api/devices/{device_id}/revoke-key",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(revoked.status_code, 200, revoked.text)
        self.assertIsNone(self.pond_app.authenticate_device(second_key))
        revoked_key_denied = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "device_id": device_id, "do_mg_l": 6.1},
            headers={"X-Device-Key": second_key},
        )
        self.assertEqual(revoked_key_denied.status_code, 401, revoked_key_denied.text)


    def test_ingestion_only_user_cannot_override_control_policy_or_fault_state(self):
        token = self._login("integrator")
        response = self._request(
            "POST", "/api/telemetry",
            json={
                "pond_id": "P-01",
                "device_id": "dev-esp32-01",
                "do_mg_l": 7.0,
                "mode": "MANUAL",
                "manual_aerator_on": True,
                "fault_injected": True,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        pond = self.pond_app.conn.execute(
            "SELECT mode, aerator_commanded, fault_active FROM ponds WHERE id = 'pond-01'"
        ).fetchone()
        self.assertEqual(pond["mode"], "AUTO")
        self.assertEqual(pond["aerator_commanded"], 0)
        self.assertEqual(pond["fault_active"], 0)

    def test_device_credential_cannot_override_control_policy_or_fault_state(self):
        from backend.database import hash_device_api_key

        api_key = "pond-device-test-key-with-sufficient-entropy"
        self.pond_app.conn.execute(
            "UPDATE devices SET api_key = '', api_key_hash = ? WHERE id = 'dev-esp32-01'",
            (hash_device_api_key(api_key),),
        )
        self.pond_app.conn.commit()
        response = self._request(
            "POST", "/api/telemetry",
            json={
                "pond_id": "pond-01",
                "device_id": "dev-esp32-01",
                "do_mg_l": 7.0,
                "mode": "MANUAL",
                "manual_aerator_on": True,
                "fault_injected": True,
            },
            headers={"X-Device-Key": api_key},
        )
        self.assertEqual(response.status_code, 200, response.text)
        pond = self.pond_app.conn.execute(
            "SELECT mode, aerator_commanded, fault_active FROM ponds WHERE id = 'pond-01'"
        ).fetchone()
        self.assertEqual(pond["mode"], "AUTO")
        self.assertEqual(pond["aerator_commanded"], 0)
        self.assertEqual(pond["fault_active"], 0)

    def test_asgi_tenant_switch_cannot_read_or_ingest_into_another_farm(self):
        manager_token = self._login("manager")
        with self.pond_app.lock, self.pond_app.conn:
            self.pond_app.conn.execute(
                """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ("farm-isolated-test", "Isolated Test Farm", "Test", "Test District",
                 "Freshwater", "2026-12-06T00:00:00Z"),
            )
            self.pond_app.conn.execute(
                """INSERT INTO farm_memberships (user_id, farm_id, role, created_at)
                   VALUES (?, ?, ?, ?)""",
                ("usr-manager", "farm-isolated-test", "manager", "2026-12-06T00:00:00Z"),
            )

        ambiguous_tenant = self._request(
            "GET", "/api/overview", headers={"Authorization": f"Bearer {manager_token}"}
        )
        self.assertEqual(ambiguous_tenant.status_code, 401, ambiguous_tenant.text)

        invalid_tenant = self._request(
            "GET", "/api/overview",
            headers={"Authorization": f"Bearer {manager_token}", "X-Farm-ID": "farm-not-a-member"},
        )
        self.assertEqual(invalid_tenant.status_code, 401, invalid_tenant.text)

        isolated_headers = {
            "Authorization": f"Bearer {manager_token}",
            "X-Farm-ID": "farm-isolated-test",
        }
        overview = self._request("GET", "/api/overview", headers=isolated_headers)
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual(overview.json()["ponds"], [])

        cross_tenant_ingest = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "do_mg_l": 4.8, "temp_c": 27.0, "ph": 7.2},
            headers=isolated_headers,
        )
        self.assertEqual(cross_tenant_ingest.status_code, 404, cross_tenant_ingest.text)


    def test_asgi_tenant_isolation_covers_alerts_devices_calibration_and_exports(self):
        technician_token = self._login("technician")
        admin_token = self._login("admin")
        now = "2026-12-06T00:00:00Z"
        with self.pond_app.lock, self.pond_app.conn:
            self.pond_app.conn.execute(
                """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ("farm-asgi-isolated", "ASGI Isolated Farm", "Test", "Test District",
                 "Freshwater", now),
            )
            self.pond_app.conn.execute(
                """INSERT INTO ponds (
                    id, farm_id, code, name, species, seed_batch_code,
                    stocking_count, biomass_kg, volume_m3, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("pond-asgi-isolated", "farm-asgi-isolated", "ISO-01",
                 "Isolated Pond", "Carp", "ISO-BATCH", 1000, 100.0, 80.0, now),
            )
            self.pond_app.conn.execute(
                """INSERT INTO devices (
                    id, pond_id, hardware_id, device_type, protocol,
                    firmware_version, status, api_key, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("dev-asgi-isolated", "pond-asgi-isolated", "ASGI-ISO-ESP32",
                 "ESP32", "HTTP-JSON", "test", "ONLINE", "", now),
            )
            self.pond_app.conn.execute(
                """INSERT INTO alerts (
                    pond_id, severity, title, message, status, do_at_trigger, triggered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                ("pond-asgi-isolated", "Warning", "Isolated alert",
                 "Tenant boundary regression", "OPEN", 4.0, now),
            )
        alert_id = self.pond_app.conn.execute(
            "SELECT id FROM alerts WHERE pond_id = 'pond-asgi-isolated'"
        ).fetchone()["id"]
        tenant_b_users = [
            ("usr-asgi-b-manager", "asgi_b_manager", "Tenant B Manager", "manager"),
            ("usr-asgi-b-admin", "asgi_b_admin", "Tenant B Admin", "admin"),
            ("usr-asgi-b-tech", "asgi_b_tech", "Tenant B Technician", "technician"),
        ]
        with self.pond_app.lock, self.pond_app.conn:
            for user_id, username, display_name, role in tenant_b_users:
                self.pond_app.conn.execute(
                    """INSERT INTO users (id, username, display_name, role, password_hash, active, created_at)
                       VALUES (?, ?, ?, ?, ?, 1, ?)""",
                    (user_id, username, display_name, role, hash_password("pondiq123"), now),
                )
                self.pond_app.conn.execute(
                    "INSERT INTO farm_memberships (user_id, farm_id, role, created_at) VALUES (?, ?, ?, ?)",
                    (user_id, "farm-asgi-isolated", role, now),
                )

        auth_tech = {"Authorization": f"Bearer {technician_token}"}
        auth_admin = {"Authorization": f"Bearer {admin_token}"}
        response = self._request(
            "POST", f"/api/alerts/{alert_id}/acknowledge",
            json={"note": "must not cross farm"}, headers=auth_tech,
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self._request(
            "POST", "/api/calibrations",
            json={"device_id": "dev-asgi-isolated", "reference_value": 8.0,
                  "measured_value": 7.8, "parameter": "DO (mg/L)"},
            headers=auth_tech,
        )
        self.assertEqual(response.status_code, 404, response.text)

        for action in ("rotate-key", "revoke-key"):
            response = self._request(
                "POST", f"/api/devices/dev-asgi-isolated/{action}",
                json={}, headers=auth_admin,
            )
            self.assertEqual(response.status_code, 404, response.text)

        response = self._request(
            "POST", "/api/devices",
            json={"pond_id": "pond-asgi-isolated", "hardware_id": "ASGI-UNAUTHORIZED"},
            headers=auth_admin,
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self._request(
            "GET", "/api/reports/export?format=json", headers=auth_admin,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn(
            "pond-asgi-isolated",
            [pond["id"] for pond in response.json()["ponds"]],
        )
        response = self._request("GET", "/api/reports/export", headers=auth_admin)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("Isolated Pond", response.text)

        # Repeat the attacks in the opposite direction with valid Tenant B roles.
        manager_b = self._login("asgi_b_manager")
        admin_b = self._login("asgi_b_admin")
        tech_b = self._login("asgi_b_tech")
        auth_manager_b = {"Authorization": f"Bearer {manager_b}"}
        auth_admin_b = {"Authorization": f"Bearer {admin_b}"}
        auth_tech_b = {"Authorization": f"Bearer {tech_b}"}

        foreign_farm_selection = self._request(
            "GET", "/api/overview",
            headers={**auth_manager_b, "X-Farm-ID": "farm-mysuru-01"},
        )
        self.assertEqual(foreign_farm_selection.status_code, 401, foreign_farm_selection.text)
        own_overview = self._request("GET", "/api/overview", headers=auth_manager_b)
        self.assertEqual(own_overview.status_code, 200, own_overview.text)
        self.assertEqual([p["id"] for p in own_overview.json()["ponds"]], ["pond-asgi-isolated"])
        self.assertEqual(own_overview.json()["devices"], [])
        self.assertEqual(own_overview.json()["calibrations"], [])

        users_a = self._request("GET", "/api/users", headers=auth_admin)
        self.assertEqual(users_a.status_code, 200, users_a.text)
        self.assertFalse(any(u["id"].startswith("usr-asgi-b-") for u in users_a.json()["users"]))

        # Tenant B cannot mutate or inspect Tenant A resources by guessing their IDs.
        integrator_a = self._login("integrator")
        low_a = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-01", "do_mg_l": 2.0,
                  "source": "REVERSE_TENANT_ISOLATION_TEST", "sequence_id": "reverse-tenant-low-a"},
            headers={"Authorization": f"Bearer {integrator_a}"},
        )
        self.assertEqual(low_a.status_code, 200, low_a.text)
        alert_a = low_a.json()["alert_created_id"]
        self.assertIsNotNone(alert_a)

        for path, payload, headers in (
            ("/api/ponds/pond-01/command", {"mode": "MANUAL", "target_state": True}, auth_manager_b),
            ("/api/ponds/pond-01/config", {"on_threshold": 3.8, "off_threshold": 5.4}, auth_manager_b),
            ("/api/ponds/pond-01/fault", {"active": True, "reason": "cross tenant"}, auth_tech_b),
            ("/api/calibrations", {"device_id": "dev-esp32-01", "reference_value": 8.0, "measured_value": 7.9}, auth_tech_b),
            ("/api/devices", {"pond_id": "pond-01", "hardware_id": "CROSS-TENANT-DEVICE"}, auth_admin_b),
            (f"/api/alerts/{alert_a}/acknowledge", {"note": "cross tenant"}, auth_manager_b),
        ):
            response = self._request("POST", path, json=payload, headers=headers)
            self.assertEqual(response.status_code, 404, f"{path}: {response.text}")

        for action in ("rotate-key", "revoke-key"):
            response = self._request(
                "POST", f"/api/devices/dev-esp32-01/{action}", json={}, headers=auth_admin_b,
            )
            self.assertEqual(response.status_code, 404, response.text)

        cross_farm_membership_update = self._request(
            "POST", "/api/memberships",
            json={"user_id": "usr-owner", "role": "operator"}, headers=auth_admin_b,
        )
        self.assertEqual(cross_farm_membership_update.status_code, 404, cross_farm_membership_update.text)
        cross_farm_membership_removal = self._request(
            "POST", "/api/memberships/usr-owner", json={}, headers=auth_admin_b,
        )
        self.assertEqual(cross_farm_membership_removal.status_code, 404, cross_farm_membership_removal.text)

        rotate_a = self._request(
            "POST", "/api/devices/dev-esp32-01/rotate-key", json={}, headers=auth_admin,
        )
        self.assertEqual(rotate_a.status_code, 200, rotate_a.text)
        key_a = rotate_a.json()["api_key_once"]
        cross_farm_device_packet = self._request(
            "POST", "/api/telemetry",
            json={"pond_id": "pond-asgi-isolated", "device_id": "dev-asgi-isolated", "do_mg_l": 6.0},
            headers={"X-Device-Key": key_a},
        )
        self.assertEqual(cross_farm_device_packet.status_code, 403, cross_farm_device_packet.text)

        # Handover creation is pinned to the authenticated membership; payload farm IDs are ignored.
        handover = self._request(
            "POST", "/api/handovers",
            json={"summary": "Tenant B handover", "farm_id": "farm-mysuru-01", "pond_id": "pond-01"},
            headers=auth_manager_b,
        )
        self.assertEqual(handover.status_code, 201, handover.text)
        self.assertEqual(handover.json()["handover"]["farm_id"], "farm-asgi-isolated")

        audit_a = self._request("GET", "/api/overview", headers=auth_admin)
        audit_b = self._request("GET", "/api/overview", headers=auth_admin_b)
        self.assertEqual(audit_a.status_code, 200, audit_a.text)
        self.assertEqual(audit_b.status_code, 200, audit_b.text)
        self.assertTrue(all(event["farm_id"] == "farm-mysuru-01" for event in audit_a.json()["audit_logs"]))
        self.assertTrue(all(event["farm_id"] == "farm-asgi-isolated" for event in audit_b.json()["audit_logs"]))
        self.assertTrue(any(event["event_type"] == "SHIFT_HANDOVER" for event in audit_b.json()["audit_logs"]))

        users_b = self._request("GET", "/api/users", headers=auth_admin_b)
        self.assertEqual(users_b.status_code, 200, users_b.text)
        self.assertTrue(all(u["id"].startswith("usr-asgi-b-") for u in users_b.json()["users"]))
        export_b = self._request("GET", "/api/reports/export?format=json", headers=auth_admin_b)
        self.assertEqual(export_b.status_code, 200, export_b.text)
        self.assertNotIn("pond-01", [p["id"] for p in export_b.json()["ponds"]])

    def test_demo_reset_refuses_multiple_farms_without_deleting_data(self):
        admin_token = self._login("admin")
        with self.pond_app.lock, self.pond_app.conn:
            self.pond_app.conn.execute(
                """INSERT INTO farms (id, name, location, district, hatchery_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ("farm-preserve-test", "Preserve Test Farm", "Test", "Test District",
                 "Freshwater", "2026-12-06T00:00:00Z"),
            )

        before = self.pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
        response = self._request(
            "POST", "/api/reset-demo",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        after = self.pond_app.conn.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(before, 2)
        self.assertEqual(after, before)
        self.assertIsNotNone(
            self.pond_app.conn.execute(
                "SELECT 1 FROM farms WHERE id = 'farm-preserve-test'"
            ).fetchone()
        )

    def test_concurrent_initializers_apply_schema_migrations_once(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "concurrent-init.db"
            initial = get_connection(database_path)
            initial.close()
            start = threading.Barrier(2)

            def initialize():
                start.wait(timeout=5)
                connection = init_db(database_path, seed=True)
                try:
                    return int(connection.execute("PRAGMA user_version").fetchone()[0])
                finally:
                    connection.close()

            with ThreadPoolExecutor(max_workers=2) as executor:
                versions = list(executor.map(lambda _index: initialize(), range(2)))

            self.assertEqual(versions, [SCHEMA_VERSION, SCHEMA_VERSION])
            verify = get_connection(database_path)
            try:
                applied = verify.execute(
                    "SELECT version FROM schema_migrations ORDER BY version"
                ).fetchall()
                self.assertEqual([row["version"] for row in applied], list(range(1, SCHEMA_VERSION + 1)))
                self.assertEqual(verify.execute("SELECT COUNT(*) FROM farms").fetchone()[0], 1)
                self.assertEqual(verify.execute("SELECT COUNT(*) FROM users").fetchone()[0], 6)
            finally:
                verify.close()


    def test_migration_cli_defaults_to_configured_database_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            configured_path = Path(temp_dir) / "production.db"
            output = io.StringIO()
            with patch.dict(os.environ, {"PONDIQ_DB_PATH": str(configured_path)}):
                with contextlib.redirect_stdout(output):
                    result = migration_cli_main(["status"])

            self.assertEqual(result, 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report["database"], str(configured_path.resolve()))
            self.assertEqual(report["status"], "new_database")
            self.assertFalse(configured_path.exists())

    def test_migration_cli_explicit_database_overrides_environment(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            configured_path = Path(temp_dir) / "environment.db"
            explicit_path = Path(temp_dir) / "explicit.db"
            output = io.StringIO()
            with patch.dict(os.environ, {"PONDIQ_DB_PATH": str(configured_path)}):
                with contextlib.redirect_stdout(output):
                    result = migration_cli_main(["dry-run", "--database", str(explicit_path)])

            self.assertEqual(result, 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report["database"], str(explicit_path.resolve()))
            self.assertEqual(report["mode"], "read-only-dry-run")


    def test_logout_endpoint_revokes_token_and_auth_me_rejects_it(self):
        token = self._login("operator")
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self._request("GET", "/api/auth/me", headers=headers).status_code, 200)
        logged_out = self._request("POST", "/api/auth/logout", json={}, headers=headers)
        self.assertEqual(logged_out.status_code, 200, logged_out.text)
        self.assertEqual(logged_out.json(), {"ok": True})
        self.assertEqual(self._request("GET", "/api/auth/me", headers=headers).status_code, 401)
        self.assertEqual(self._request("POST", "/api/auth/logout", json={}, headers=headers).status_code, 401)

    def test_configured_cors_allows_only_the_exact_frontend_origin(self):
        with patch.dict(os.environ, {
            "PONDIQ_ENV": "development",
            "PONDIQ_ALLOWED_ORIGINS": "https://pondiq.vercel.app",
        }):
            app = create_asgi_app(self.pond_app)

        async def send(origin):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.get("/api/health", headers={"Origin": origin})

        allowed = asyncio.run(send("https://pondiq.vercel.app"))
        rejected = asyncio.run(send("https://unlisted.example"))

        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(
            allowed.headers.get("Access-Control-Allow-Origin"),
            "https://pondiq.vercel.app",
        )
        self.assertFalse(allowed.headers.get("Access-Control-Allow-Credentials"))
        self.assertEqual(rejected.status_code, 200)
        self.assertIsNone(rejected.headers.get("Access-Control-Allow-Origin"))

    def test_configured_cors_preflight_accepts_browser_api_headers(self):
        with patch.dict(os.environ, {
            "PONDIQ_ENV": "development",
            "PONDIQ_ALLOWED_ORIGINS": "https://pondiq.vercel.app",
        }):
            app = create_asgi_app(self.pond_app)

        async def send(origin):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.options(
                    "/api/auth/login",
                    headers={
                        "Origin": origin,
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "authorization,content-type,x-farm-id,x-device-key",
                    },
                )

        response = asyncio.run(send("https://pondiq.vercel.app"))
        rejected = asyncio.run(send("https://unlisted.example"))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "https://pondiq.vercel.app",
        )
        methods = response.headers.get("Access-Control-Allow-Methods", "")
        self.assertIn("POST", methods)
        self.assertIn("GET", methods)
        self.assertIn("DELETE", methods)
        allowed_headers = response.headers.get("Access-Control-Allow-Headers", "").lower()
        self.assertIn("authorization", allowed_headers)
        self.assertIn("x-farm-id", allowed_headers)
        self.assertIn("x-device-key", allowed_headers)
        self.assertIn("x-deletion-token", allowed_headers)
        self.assertFalse(response.headers.get("Access-Control-Allow-Credentials"))
        self.assertEqual(response.headers.get("Strict-Transport-Security"), "max-age=31536000; includeSubDomains")
        self.assertEqual(rejected.status_code, 400)
        self.assertIsNone(rejected.headers.get("Access-Control-Allow-Origin"))

    def test_cors_normalizes_trailing_slash_and_rejects_path_or_credentials(self):
        with patch.dict(os.environ, {
            "PONDIQ_ENV": "development",
            "PONDIQ_ALLOWED_ORIGINS": "https://pondiq.vercel.app:443/",
        }):
            app = create_asgi_app(self.pond_app)

        async def send(origin):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.get("/api/health", headers={"Origin": origin})

        normalized = asyncio.run(send("https://pondiq.vercel.app"))
        self.assertEqual(normalized.headers.get("Access-Control-Allow-Origin"), "https://pondiq.vercel.app")

        for invalid in (
            "https://pondiq.vercel.app/app", "https://user@pondiq.vercel.app",
            "https://*.example.com", "https://pondiq.vercel.app?x=1", "https://pondiq.vercel.app#frag",
        ):
            with self.subTest(invalid=invalid), patch.dict(os.environ, {
                "PONDIQ_ENV": "development", "PONDIQ_ALLOWED_ORIGINS": invalid,
            }):
                with self.assertRaisesRegex(RuntimeError, "exact origins"):
                    create_asgi_app(self.pond_app)

    def test_production_cors_rejects_plain_http_origins(self):
        with patch.dict(os.environ, {
            "PONDIQ_ENV": "production", "PONDIQ_ALLOWED_ORIGINS": "http://pondiq.vercel.app",
        }):
            with self.assertRaisesRegex(RuntimeError, "must use HTTPS"):
                create_asgi_app(self.pond_app)

    def test_configured_cors_rejects_wildcard_origin(self):
        with patch.dict(os.environ, {
            "PONDIQ_ENV": "development",
            "PONDIQ_ALLOWED_ORIGINS": "*",
        }):
            with self.assertRaisesRegex(RuntimeError, "explicit origins"):
                create_asgi_app(self.pond_app)


class TestPasswordChangeEndpoint(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.pond_app = PondIQApp(db_path=Path(self.tmpdir.name) / "pw.db")
        self.asgi_app = create_asgi_app(self.pond_app)

    def tearDown(self):
        self.pond_app.close()
        self.tmpdir.cleanup()

    def request(self, method, path, token=None, payload=None):
        async def run():
            transport = httpx.ASGITransport(app=self.asgi_app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                return await client.request(method, path, headers=headers, json=payload)
        return asyncio.run(run())

    def login(self):
        response = self.request("POST", "/api/auth/login", payload={"username": "operator", "password": "pondiq123"})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["token"]

    def test_password_change_revokes_other_sessions_and_keeps_current_session(self):
        token_a, token_b = self.login(), self.login()
        response = self.request("POST", "/api/auth/change-password", token_a, {
            "current_password": "pondiq123", "new_password": "N3w-PondIQ-2026!"
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revoked_other_sessions"], 1)
        self.assertEqual(self.request("GET", "/api/auth/me", token_a).status_code, 200)
        self.assertEqual(self.request("GET", "/api/auth/me", token_b).status_code, 401)
        self.assertEqual(self.request("POST", "/api/auth/login", payload={
            "username": "operator", "password": "pondiq123"
        }).status_code, 401)
        self.assertEqual(self.request("POST", "/api/auth/login", payload={
            "username": "operator", "password": "N3w-PondIQ-2026!"
        }).status_code, 200)
        audit = self.request("GET", "/api/overview", token_a).json()["audit_logs"]
        self.assertTrue(any(item["event_type"] == "ACCOUNT_PASSWORD_CHANGED" for item in audit))

    def test_password_change_rejects_weak_or_unchanged_password(self):
        token = self.login()
        for candidate in ("short", "pondiq123"):
            response = self.request("POST", "/api/auth/change-password", token, {
                "current_password": "pondiq123", "new_password": candidate
            })
            self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
