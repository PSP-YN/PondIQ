import base64
import hashlib
import json
import re
import unittest
from pathlib import Path


class TestOperationsFrontendAuthContract(unittest.TestCase):
    def test_vercel_csp_hashes_every_inline_script_and_limits_network_origins(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / "vercel.json").read_text(encoding="utf-8"))
        docs_config = json.loads((root / "docs" / "vercel.json").read_text(encoding="utf-8"))
        self.assertEqual(docs_config, config, "Vercel headers must remain synchronized for root-directory deployments")
        global_headers = next(item["headers"] for item in config["headers"] if item["source"] == "/(.*)")
        csp = next(item["value"] for item in global_headers if item["key"].lower() == "content-security-policy")
        script_policy = csp.split("script-src ", 1)[1].split(";", 1)[0]
        connect_policy = csp.split("connect-src ", 1)[1].split(";", 1)[0]
        self.assertIn("'self'", script_policy)
        self.assertNotIn("unsafe-inline", script_policy)
        self.assertNotIn("unsafe-eval", script_policy)
        self.assertIn("script-src-attr 'none'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("https://pondiq-api-gg5w.onrender.com", connect_policy)
        self.assertIn("http://127.0.0.1:8766", connect_policy)
        self.assertNotIn("*", connect_policy)
        render_config = (root / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("- key: PONDIQ_ALLOWED_ORIGINS\n        value: https://pondiq.vercel.app", render_config)
        self.assertNotIn("value: *", render_config)
        self.assertIn("dockerfilePath: ./Dockerfile", render_config)
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("uvicorn backend.asgi:app", dockerfile)

        for html_path in (root / "docs").rglob("*.html"):
            html = html_path.read_text(encoding="utf-8")
            for attrs, body in re.findall(r"<script\b([^>]*)>([\s\S]*?)</script>", html, re.I):
                if re.search(r"\bsrc\s*=", attrs, re.I) or not body.strip():
                    continue
                digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
                with self.subTest(page=str(html_path.relative_to(root)), digest=digest):
                    self.assertIn("'sha256-" + digest + "'", script_policy)

    def test_operations_form_labels_are_associated_with_unique_control_ids(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        all_ids = re.findall(r'\bid="([^"]+)"', html)
        id_counts = {value: all_ids.count(value) for value in set(all_ids)}

        label_targets = re.findall(r'<label\s+for="([^"]+)"', html)
        self.assertGreaterEqual(len(label_targets), 40)
        for target in label_targets:
            with self.subTest(label_target=target):
                self.assertEqual(id_counts.get(target), 1, f"Label target {target!r} must resolve to exactly one element ID")

        # The one intentionally implicit label wraps its checkbox control.
        implicit_labels = re.findall(r'<label(?![^>]*\bfor=)[^>]*>([\s\S]*?)</label>', html)
        self.assertEqual(len(implicit_labels), 1)
        self.assertIn('<input type="checkbox"', implicit_labels[0])

        required_pairs = {
            "manual-temp", "manual-ph", "manual-tds", "manual-observed-at", "manual-note",
            "pond-species", "pond-seed-batch", "pond-biomass", "pond-on-threshold", "pond-off-threshold",
            "handover-shift", "handover-incoming", "handover-priority-ponds", "handover-summary",
            "cal-device", "cal-parameter", "cal-reference", "cal-measured", "cal-method",
            "cal-reference-instrument", "cal-uncertainty", "cal-temperature", "cal-expires",
            "cal-evidence", "cal-notes", "device-pond", "device-hardware-id", "device-protocol",
            "device-firmware", "member-username", "member-display-name", "member-password",
            "member-role", "ingest-pond", "ingest-do", "ingest-temp", "ingest-ph", "ingest-tds",
        }
        self.assertTrue(required_pairs.issubset(set(label_targets)))

    def test_public_landing_page_prioritises_no_login_simulator(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<title>PondIQ — Aquaculture Operations &amp; Response Assurance</title>', html)
        self.assertIn('PondIQ is a read-only operations layer for freshwater hatcheries. It connects dissolved-oxygen observations', html)
        self.assertIn('It does not autonomously switch aerators', html)
        self.assertIn('Mysuru pilot discovery', html)
        self.assertIn('href="./simulator/" class="btn btn-primary">Explore the Pond Simulator', html)
        self.assertIn('Operations workspace · sign-in required', html)
        self.assertIn('Synthetic Demo Snapshot · Not Live Farm Data', html)
        self.assertNotIn('fetch("/api/overview")', html, "Public landing page must not request tenant data without authentication")

    def test_frontend_does_not_embed_demo_password(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("pondiq123", html)
        self.assertIn('id="login-form"', html)
        self.assertIn('id="login-password"', html)
        self.assertIn('id="btn-logout"', html)
        self.assertIn('id="device-key-result"', html)
        self.assertIn('result.api_key_once', html)

    def test_simulator_does_not_embed_credentials_or_auto_login(self):
        simulator = (Path(__file__).resolve().parents[1] / "docs" / "simulator" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("pondiq123", simulator)
        self.assertIn('id="sim-auth-form"', simulator)
        self.assertIn("async function signInSimulator", simulator)
        self.assertIn("async function ensureOperatorToken() {\n      return state.apiToken;", simulator)

    def test_simulator_exposes_repeatable_simulation_only_scenarios(self):
        simulator = (Path(__file__).resolve().parents[1] / "docs" / "simulator" / "index.html").read_text(encoding="utf-8")
        self.assertIn("SIMULATION ONLY — NO HARDWARE CONNECTED", simulator)
        for scenario in ("scenario-low-do", "scenario-threshold", "scenario-sensor-fault", "scenario-sensor-recovery", "scenario-high-do"):
            self.assertIn(f'id="{scenario}"', simulator)
        self.assertIn("physical_feedback: \"UNVERIFIED — simulation only\"", simulator)
        self.assertIn("no physical output", simulator)

    def test_simulator_exports_traceable_synthetic_incident_evidence(self):
        simulator = (Path(__file__).resolve().parents[1] / "docs" / "simulator" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="btn-export-evidence"', simulator)
        self.assertIn('schema: "pondiq.incident-evidence.v1"', simulator)
        self.assertIn('reported_sensor_do_mg_l: reportedDo', simulator)
        self.assertIn('decision_reason: p.lastDecision.decision_reason', simulator)
        self.assertIn('recent_samples: p.history.slice(-50)', simulator)
        self.assertIn('physical_feedback: "UNVERIFIED — simulation only"', simulator)
        self.assertIn('SHA-256 of the compact JSON payload before the integrity object was added', simulator)
        self.assertIn('SYNTHETIC — generated in the browser; not a field observation', simulator)

    def test_role_shortcuts_do_not_authenticate_automatically(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("only fills the username", html)
        self.assertNotIn("async function switchRole", html)

    def test_device_credential_management_exposes_rotation_and_revocation_actions(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-device-rotate=', html)
        self.assertIn('data-device-revoke=', html)
        self.assertIn('/rotate-key', html)
        self.assertIn('/revoke-key', html)
        self.assertIn('d.credential_status', html)

    def test_device_table_surfaces_latest_calibration_without_inventing_due_dates(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Latest calibration", html)
        self.assertIn("calibration.device_id === d.id", html)
        self.assertIn("No record", html)
        self.assertIn("verification_status", html)
        self.assertIn("RECORDED_UNVERIFIED", html)
        self.assertIn("does not invent a due date", html)
        self.assertIn('name="reference_instrument_id"', html)
        self.assertIn('name="evidence_ref"', html)

    def test_all_user_controlled_dashboard_fields_are_escaped_before_html_insertion(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        required_escapes = [
            'escapeHtml(appState.user ? appState.user.display_name : "—")',
            'escapeHtml(perms)',
            'escapeHtml(p.id)', 'escapeHtml(p.code)', 'escapeHtml(p.name)',
            'escapeHtml(p.species)', 'escapeHtml(p.seed_batch_code)',
            'escapeHtml(sel.species)', 'escapeHtml(sel.seed_batch_code)',
            'escapeHtml(a.severity)', 'escapeHtml(a.status)', 'escapeHtml(a.pond_code)',
            'escapeHtml(a.title)', 'escapeHtml(a.message)', 'escapeHtml(a.id)',
            'escapeHtml(h.shift_name)', 'escapeHtml(h.outgoing_user)',
            'escapeHtml(h.incoming_user)', 'escapeHtml(h.priority_ponds)', 'escapeHtml(h.summary)',
            'escapeHtml(d.id)', 'escapeHtml(d.hardware_id)', 'escapeHtml(d.pond_code)',
            'escapeHtml(c.notes || "")',
        ]
        for expression in required_escapes:
            with self.subTest(expression=expression):
                self.assertIn(expression, html)
        self.assertIn('encodeURIComponent(sel.id)', html)
        self.assertIn('encodeURIComponent(btn.dataset.ack)', html)
        self.assertIn('encodeURIComponent(button.dataset.deviceRotate)', html)
        actor_block = html.split('document.getElementById("actor-permissions").innerHTML = `', 1)[1].split('`;', 1)[0]
        self.assertNotIn('${appState.user.display_name}', actor_block)
        for unsafe in (
            '${p.name}', '${p.species}', '${p.seed_batch_code}', '${sel.species}',
            '${a.title}', '${a.message}', '${h.summary}', '${h.incoming_user}',
            '${d.hardware_id}',
        ):
            with self.subTest(unsafe=unsafe):
                self.assertNotIn(unsafe, html)

    def test_simulator_and_hardware_lab_escape_dynamic_event_and_pond_content(self):
        root = Path(__file__).resolve().parents[1]
        simulator = (root / "docs" / "simulator" / "index.html").read_text(encoding="utf-8")
        hardware = (root / "docs" / "hardware" / "lab.js").read_text(encoding="utf-8")
        for expression in (
            'escapeHtml(p.id)', 'escapeHtml(p.code)', 'escapeHtml(p.name)',
            'escapeHtml(p.risk)', 'escapeHtml(l.time)', 'escapeHtml(l.risk)', 'escapeHtml(l.msg)',
        ):
            with self.subTest(expression=expression):
                self.assertIn(expression, simulator)
        self.assertIn('esc(e.time)', hardware)
        self.assertIn('esc(e.title)', hardware)
        self.assertIn('esc(e.detail)', hardware)
        self.assertIn('["info","success","warning","fault"].includes(e.type)', hardware)

    def test_svg_chart_uses_allowlisted_risk_labels_and_finite_measurements(self):
        root = Path(__file__).resolve().parents[1]
        shared = (root / "docs" / "assets" / "shared.js").read_text(encoding="utf-8")
        self.assertIn('["Critical", "Warning", "Normal", "Fault"].includes(r.risk_status)', shared)
        self.assertIn('Number.isFinite(Number(r.do_mg_l))', shared)
        self.assertIn('(${riskLabel})', shared)

    def test_audit_actor_and_resource_fields_are_escaped_and_identity_linked(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('escapeHtml(l.actor_name)', html)
        self.assertIn('escapeHtml(l.actor_role)', html)
        self.assertIn('escapeHtml(l.event_type)', html)
        self.assertIn('escapeHtml(l.pond_id || "—")', html)
        self.assertIn('user:${l.actor_user_id}', html)
        self.assertIn('device:${l.actor_device_id}', html)
        self.assertNotIn('${l.actor_name}', html)

    def test_audit_history_label_does_not_claim_immutability(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('Auditable History (Latest ${logs.length} Events)', html)
        self.assertNotIn('Immutable Auditable History', html)

    def test_navigation_tabs_are_filtered_by_role_permissions(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('devices: "view_devices"', html)
        self.assertIn('reports: "view_reports"', html)
        self.assertIn('handovers: "create_handover"', html)
        self.assertIn('integrator: "ingest_telemetry"', html)
        self.assertIn('!tabPermissions[t.id] || hasPerm(tabPermissions[t.id])', html)

    def test_recovery_verification_button_requires_acknowledged_alert(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('a.status === "ACKNOWLEDGED" ? `<button', html)
        self.assertIn('data-verify="${escapeHtml(a.id)}"', html)

    def test_browser_auth_token_is_memory_only_and_logout_clears_cached_data(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("localStorage", html)
        self.assertNotIn("sessionStorage", html)
        self.assertNotIn("document.cookie", html)
        self.assertIn("function clearAuthenticatedState(message)", html)
        self.assertIn("appState.overview = null", html)
        self.assertIn("appState.deviceKeyOnce = null", html)
        self.assertIn("Your session expired. Sign in again to continue.", html)
        self.assertIn("Server revocation could not be confirmed", html)
        self.assertIn('class="card sign-in-required"', html)

    def test_calibration_table_marks_expired_verified_evidence_as_expired(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('c.verification_status === "VERIFIED" && c.expires_at', html)
        self.assertIn('expired ? "EXPIRED"', html)
        self.assertIn('!Number.isFinite(expiryTime)', html)
        self.assertIn('Calibration expiry has passed', html)

    def test_dashboard_distinguishes_out_of_order_history_from_latest_accepted_reading(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("p.latest_accepted_reading ||", html)
        shared = (root / "docs" / "assets" / "shared.js").read_text(encoding="utf-8")
        self.assertIn('reading.quality_status !== "OUT_OF_ORDER"', html)
        self.assertIn('latestReceived?.quality_status === "OUT_OF_ORDER"', html)
        self.assertIn('excluded from the current pond state', html)
        self.assertIn('Recent out-of-order packets (up to 24):', html)
        self.assertIn('r.quality_status === "OUT_OF_ORDER"', shared)
        self.assertIn('Out-of-order observation — excluded from pond state', shared)

    def test_alert_triage_ui_records_corrective_actions_separately(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-corrective-action="${escapeHtml(a.id)}"', html)
        self.assertIn("Record Corrective Action", html)
        self.assertIn("Describe the corrective action actually taken", html)
        self.assertIn("/corrective-action", html)
        self.assertIn("CORRECTIVE_ACTION_RECORDED", (Path(__file__).resolve().parents[1] / "backend" / "server.py").read_text(encoding="utf-8"))

    def test_operations_dashboard_exposes_data_boundary_and_triage_order(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "app" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Prototype data boundary", html)
        self.assertIn("Pond priority queue", html)
        self.assertIn("Fault: 0, Critical: 1, Warning: 2, Normal: 3", html)
        self.assertIn("hardware feedback unverified", html)
        self.assertIn("Source:", html)
        self.assertIn("const source = escapeHtml(latest?.source", html)
        self.assertIn("function escapeHtml(value)", html)
        self.assertIn('tabindex="0" role="button"', html)


if __name__ == "__main__":
    unittest.main()
