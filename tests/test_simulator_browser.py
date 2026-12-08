"""Browser-level smoke tests for the no-hardware PondIQ simulator.

Run with:
    python -m playwright install chromium
    python -m unittest tests.test_simulator_browser -v
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from backend.server import build_content_security_policy


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class TestSimulatorBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_socket = socket.socket()
        cls.server_socket.bind(("127.0.0.1", 0))
        cls.port = cls.server_socket.getsockname()[1]
        cls.server_socket.close()
        cls.server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "http.server",
                str(cls.port),
                "--bind",
                "127.0.0.1",
                "--directory",
                str(DOCS),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            cls.server.terminate()
            raise RuntimeError("Static documentation server did not start")
        cls.playwright: Playwright = sync_playwright().start()
        cls.browser: Browser = cls.playwright.chromium.launch(headless=True)
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.terminate()
        try:
            cls.server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.server.kill()
            cls.server.wait(timeout=5)

    def setUp(self):
        self.page: Page = self.browser.new_page(viewport={"width": 1440, "height": 1000})
        self.page_errors: list[str] = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.page.goto(f"{self.base_url}/simulator/", wait_until="networkidle")
        self.page.locator("#pond-cards [data-pond]").first.wait_for()
        self.assertEqual(self.page.locator("#pond-cards [data-pond]").count(), 5)

    def tearDown(self):
        self.page.close()

    def packet(self) -> dict:
        return json.loads(self.page.locator("#json-preview").inner_text())

    def test_guided_scenarios_update_state_and_never_claim_physical_feedback(self):
        self.page.locator("#scenario-low-do").click()
        low = self.packet()
        self.assertAlmostEqual(low["do_mg_l"], 3.2)
        self.assertTrue(low["aerator_command"])
        self.assertFalse(low["fault_injected"])
        self.assertIn("Low DO preset", self.page.locator("#scenario-feedback").inner_text())

        self.page.locator("#scenario-threshold").click()
        boundary = self.packet()
        self.assertEqual(boundary["do_mg_l"], 4.0)
        self.assertTrue(boundary["aerator_command"], "Hysteresis must retain ON at the 4.00 mg/L boundary")

        self.page.locator("#scenario-stale").click()
        stale = self.packet()
        self.assertEqual(stale["stale_seconds"], 600)
        self.assertEqual(stale["risk_status"], "Fault")

        self.page.locator("#scenario-sensor-fault").click()
        fault = self.packet()
        self.assertIsNone(fault["do_mg_l"])
        self.assertTrue(fault["fault_injected"])
        self.assertEqual(fault["stale_seconds"], 0, "Fault preset must not retain an earlier stale-data condition")
        self.assertEqual(fault["physical_feedback"], "UNVERIFIED — simulation only")
        self.assertIn("Fault active", self.page.locator("#esp-led-text").inner_text())

        self.page.locator("#scenario-sensor-recovery").click()
        recovered = self.packet()
        self.assertEqual(recovered["do_mg_l"], 4.4)
        self.assertFalse(recovered["fault_injected"])
        self.assertEqual(recovered["stale_seconds"], 0, "Sensor recovery must clear stale telemetry")
        self.assertEqual(recovered["quality_status"], "VALID_SYNTHETIC")
        self.assertNotIn("SENSOR_STALE", recovered["quality_flags"])
        self.assertEqual(recovered["physical_feedback"], "UNVERIFIED — simulation only")

        self.page.locator("#scenario-high-do").click()
        high = self.packet()
        self.assertEqual(high["do_mg_l"], 6.0)
        self.assertFalse(high["aerator_command"])
        self.assertIn("High DO preset", self.page.locator("#scenario-feedback").inner_text())

        self.assertIn("SIMULATION ONLY — NO HARDWARE CONNECTED", self.page.locator("body").inner_text())
        self.assertEqual(self.page.locator("#btn-sync-toggle").is_disabled(), True)
        self.assertEqual(self.page.locator("#sim-auth-status").inner_text(), "Not signed in")
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_incident_evidence_export_contains_provenance_trace_and_digest(self):
        self.page.locator("#btn-play").click()  # freeze the simulation clock
        self.page.locator("#scenario-low-do").click()
        with self.page.expect_download() as download_info:
            self.page.locator("#btn-export-evidence").click()
        download = download_info.value
        evidence_path = download.path()
        self.assertIsNotNone(evidence_path)
        evidence = json.loads(Path(evidence_path).read_text(encoding="utf-8"))
        self.assertEqual(evidence["schema"], "pondiq.incident-evidence.v1")
        self.assertEqual(evidence["scenario"], "low-do")
        self.assertEqual(evidence["provenance"], "SYNTHETIC — generated in the browser; not a field observation. Pond, species, batch and biomass metadata are fictional demo fixtures.")
        self.assertAlmostEqual(evidence["pond"]["reported_sensor_do_mg_l"], 3.2)
        self.assertIn("decision_reason", evidence["pond"])
        self.assertTrue(evidence["trace"]["recent_samples"])
        self.assertEqual(evidence["pond"]["physical_feedback"], "UNVERIFIED — simulation only")
        self.assertEqual(evidence["integrity"]["algorithm"], "SHA-256")
        self.assertEqual(len(evidence["integrity"]["digest_hex"]), 64)
        self.assertIn("Unsigned client-generated checksum", evidence["integrity"]["authenticity"])
        digest_matches = self.page.evaluate(
            """async (raw) => {
              const evidence = JSON.parse(raw);
              const expected = evidence.integrity.digest_hex;
              delete evidence.integrity;
              const bytes = await crypto.subtle.digest(
                "SHA-256", new TextEncoder().encode(JSON.stringify(evidence))
              );
              const actual = Array.from(new Uint8Array(bytes), (byte) =>
                byte.toString(16).padStart(2, "0")
              ).join("");
              return actual === expected;
            }""",
            Path(evidence_path).read_text(encoding="utf-8"),
        )
        self.assertTrue(digest_matches, "Exported SHA-256 checksum must recompute from the payload")
        self.assertIn("Evidence exported", self.page.locator("#evidence-export-status").inner_text())
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_simulator_cards_and_event_log_escape_injected_markup(self):
        payload = '<img src=x onerror="window.__simXss=true">'
        self.page.evaluate("""(payload) => {
          state.ponds[0].name = payload;
          state.ponds[0].code = payload;
          state.ponds[0].risk = payload;
          state.ponds[0].logs = [{time: payload, risk: payload, msg: payload}];
          renderAll();
        }""", payload)
        self.assertEqual(self.page.locator("img[src='x']").count(), 0)
        self.assertFalse(self.page.evaluate("window.__simXss === true"))

    def test_extended_fault_and_process_scenarios_are_explicit_and_recoverable(self):
        self.page.locator("#btn-play").click()  # keep the scenario deterministic

        self.page.locator("#scenario-overfeed").click()
        overfeed = self.packet()
        self.assertGreater(overfeed["feed_load_index"], 0)
        before = overfeed["estimated_water_do_mg_l"]
        self.page.evaluate("stepSimulation()")
        after = self.packet()["estimated_water_do_mg_l"]
        self.assertLess(after, before, "Elevated feed load must increase simulated oxygen demand")

        self.page.locator("#scenario-aerator-failure").click()
        failed_aerator = self.packet()
        self.assertTrue(failed_aerator["aerator_command"])
        self.assertFalse(failed_aerator["simulated_aerator_available"])
        self.assertFalse(failed_aerator["simulated_aerator_effective"])
        self.assertIn("unavailable", self.page.locator("#esp-led-text").inner_text().lower())

        self.page.locator("#scenario-stale").click()
        stale = self.packet()
        self.assertEqual(stale["stale_seconds"], 600)
        self.assertEqual(stale["risk_status"], "Fault")
        self.assertIn("SENSOR_STALE", stale["quality_flags"])
        frozen_sensor_value = stale["do_mg_l"]
        modelled_water_value = stale["estimated_water_do_mg_l"]
        self.page.evaluate("stepSimulation()")
        stale_after_tick = self.packet()
        self.assertEqual(stale_after_tick["do_mg_l"], frozen_sensor_value)
        self.assertNotEqual(stale_after_tick["estimated_water_do_mg_l"], modelled_water_value)
        self.assertIn("STALE TELEMETRY", self.page.locator("#simulation-integrity").inner_text())

        self.page.locator("#scenario-drift").click()
        drift = self.packet()
        self.assertAlmostEqual(drift["sensor_bias_mg_l"], 2.0)
        self.assertAlmostEqual(
            drift["do_mg_l"] - drift["estimated_water_do_mg_l"], 2.0, places=2
        )
        self.assertIn("SENSOR BIAS INJECTED", self.page.locator("#simulation-integrity").inner_text())

        self.page.locator("#scenario-clear-faults").click()
        recovered = self.packet()
        self.assertEqual(recovered["stale_seconds"], 0)
        self.assertEqual(recovered["sensor_bias_mg_l"], 0)
        self.assertEqual(recovered["feed_load_index"], 0)
        self.assertTrue(recovered["simulated_aerator_available"])
        self.assertEqual(recovered["quality_status"], "VALID_SYNTHETIC")
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_virtual_controller_hysteresis_faults_and_threshold_validation(self):
        decisions = self.page.evaluate("""() => {
          const decide = (doValue, previous, extra = {}) => evaluatePondControl({
            do_mg_l: doValue,
            previous_aerator_on: previous,
            ...extra,
          });
          return {
            belowOn: decide(3.99, false),
            onBoundaryOff: decide(4.00, false),
            onBoundaryOn: decide(4.00, true),
            inBandOn: decide(4.60, true),
            offBoundaryOn: decide(5.20, true),
            aboveOff: decide(5.21, true),
            stale: decide(3.0, false, { stale_seconds: 181 }),
            freshBoundary: decide(3.0, false, { stale_seconds: 180 }),
            invalidThresholds: decide(8.0, true, { on_threshold: 5.5, off_threshold: 4.5 }),
          };
        }""")
        self.assertTrue(decisions["belowOn"]["aerator_command"])
        self.assertFalse(decisions["onBoundaryOff"]["aerator_command"])
        self.assertTrue(decisions["onBoundaryOn"]["aerator_command"])
        self.assertTrue(decisions["inBandOn"]["aerator_command"])
        self.assertTrue(decisions["offBoundaryOn"]["aerator_command"])
        self.assertFalse(decisions["aboveOff"]["aerator_command"])
        self.assertEqual(decisions["stale"]["risk_status"], "Fault")
        self.assertFalse(decisions["stale"]["validation"]["valid"])
        self.assertTrue(decisions["freshBoundary"]["validation"]["valid"])
        self.assertTrue(decisions["invalidThresholds"]["interlock_active"])
        self.assertTrue(decisions["invalidThresholds"]["aerator_command"])
        self.assertIn("CONTROL_THRESHOLDS_INVALID", decisions["invalidThresholds"]["validation"]["flags"])
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_simulated_aerator_availability_gates_oxygen_transfer(self):
        self.page.locator("#btn-play").click()  # pause wall-clock ticking
        result = self.page.evaluate("""() => {
          const pond = getSelectedPond();
          state.weather = "cloudy";
          state.minutesOfDay = 0;
          pond.do = 3.8;
          pond.temp = 26;
          pond.respRate = 0;
          pond.feedLoad = 0;
          pond.fault = false;
          pond.staleSeconds = 0;
          pond.sensorBias = 0;
          pond.aeratorOn = true;
          pond.aeratorAvailable = false;
          const unavailableBefore = pond.do;
          stepSimulation();
          const unavailableAfter = pond.do;
          pond.do = 3.8;
          pond.aeratorOn = true;
          pond.aeratorAvailable = true;
          stepSimulation();
          return { unavailableBefore, unavailableAfter, availableAfter: pond.do };
        }""")
        self.assertAlmostEqual(result["unavailableAfter"], result["unavailableBefore"], places=2)
        self.assertGreater(result["availableAfter"], result["unavailableAfter"])
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_simulation_speed_advances_exact_five_minute_substeps(self):
        self.page.locator("#btn-play").click()  # pause wall-clock ticking

        self.page.locator("#sim-speed").select_option("1")
        self.page.evaluate("stepSimulation()")
        self.assertEqual(self.page.locator("#clock-label").inner_text(), "05:20")

        self.page.locator("#btn-reset").click()
        self.page.locator("#sim-speed").select_option("5")
        self.page.evaluate("stepSimulation()")
        self.assertEqual(self.page.locator("#clock-label").inner_text(), "05:40")

        self.page.locator("#btn-reset").click()
        self.page.locator("#sim-speed").select_option("15")
        self.page.evaluate("stepSimulation()")
        self.assertEqual(self.page.locator("#clock-label").inner_text(), "06:30")
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_simulator_streaming_copy_does_not_assume_sqlite_storage(self):
        self.assertIn("Stream synthetic telemetry to API", self.page.locator("#btn-sync-toggle").inner_text())
        self.assertNotIn("SQLite", self.page.locator("body").inner_text())
        self.assertIn("SIMULATION ONLY — NO HARDWARE CONNECTED", self.page.locator("body").inner_text())

    def test_controls_and_pond_selection_remain_operable(self):
        self.page.locator("#btn-play").click()
        self.assertEqual(self.page.locator("#btn-play").inner_text(), "Resume Simulation")
        self.page.locator("#btn-play").click()
        self.assertEqual(self.page.locator("#btn-play").inner_text(), "Pause Simulation")

        self.page.locator('#pond-cards [data-pond]').nth(1).click()
        self.assertEqual(self.page.locator("#sel-code").inner_text(), "P-02")
        self.page.locator("#btn-esp-mode").click()
        self.assertEqual(self.page.locator("#esp-mode-pill").inner_text(), "MANUAL")
        self.assertTrue(self.page.locator("#manual-controls").is_visible())
        self.page.locator("#btn-manual-relay").click()
        self.assertIn("Simulated command state:", self.page.locator("#esp-led-text").inner_text())
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_operations_app_distinguishes_ready_backend_from_unauthenticated_session(self):
        health_requests = []
        overview_requests = []
        self.page.route(
            "**/api/health/ready",
            lambda route: (health_requests.append(route.request.url), route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"status": "ready", "service": "PondIQ"}),
            )),
        )
        self.page.on(
            "request",
            lambda request: overview_requests.append(request.url)
            if request.url.endswith("/api/overview") else None,
        )
        self.page.goto(f"{self.base_url}/app/", wait_until="networkidle")
        self.assertEqual(len(health_requests), 1)
        self.assertEqual(overview_requests, [], "Unauthenticated startup must not request protected overview data")
        self.assertEqual(self.page.locator("#conn-badge").inner_text(), "API Ready · Sign in")
        self.assertFalse(self.page.locator("#offline-banner").is_visible())
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_operations_app_renders_explicit_sign_in_without_demo_password(self):
        self.page.goto(f"{self.base_url}/app/", wait_until="networkidle")
        self.page.locator("#login-form").wait_for()
        self.assertTrue(self.page.locator("#login-username").is_visible())
        self.assertTrue(self.page.locator("#login-password").is_visible())
        self.assertFalse(self.page.locator("#btn-logout").is_visible())
        self.assertFalse(self.page.locator("#signed-in-panel").is_visible())
        self.assertFalse(self.page.locator("#signup-form").is_visible())
        self.assertNotIn("pondiq123", self.page.locator("body").inner_text().lower())
        self.page.locator("#btn-show-signup").click()
        self.assertTrue(self.page.locator("#signup-form").is_visible())
        self.assertFalse(self.page.locator("#login-form").is_visible())
        self.assertFalse(self.page.locator("#demo-role-shortcuts").is_visible())
        self.assertTrue(self.page.locator("#signup-name").is_visible())
        self.assertTrue(self.page.locator("#signup-farm").is_visible())
        self.page.locator("#btn-show-login").click()
        self.assertTrue(self.page.locator("#login-form").is_visible())
        self.assertFalse(self.page.locator("#signup-form").is_visible())
        self.page.set_viewport_size({"width": 390, "height": 844})
        app_columns = self.page.locator(".app-shell").evaluate(
            "(element) => getComputedStyle(element).gridTemplateColumns"
        )
        self.assertNotIn("260px", app_columns, f"Expected the desktop sidebar column to collapse on mobile, got {app_columns}")
        app_dimensions = self.page.evaluate(
            "() => ({viewport: document.documentElement.clientWidth, content: document.documentElement.scrollWidth})"
        )
        self.assertLessEqual(
            app_dimensions["content"],
            app_dimensions["viewport"] + 2,
            f"Unexpected operations-app horizontal overflow: {app_dimensions}",
        )
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_farm_admin_login_shows_account_panel_and_guided_first_pond_flow(self):
        farm = {"farm_id": "farm-test", "farm_name": "Demo Aquaculture Farm", "role": "farm_admin"}
        permissions = ["manage_ponds", "manage_devices", "view_devices", "manage_users", "view_reports", "create_handover"]
        user = {"id": "user-test", "username": "farm_admin", "display_name": "Demo Farm Admin", "role": "farm_admin", "farm_roles": [farm], "permissions": permissions}
        overview = {
            "farm": {"name": "Demo Aquaculture Farm", "district": "Mysuru"},
            "ponds": [], "alerts": [], "devices": [], "calibrations": [], "handovers": [],
            "summary": {"total_ponds": 0, "risk_counts": {}, "active_aerators": 0, "open_alerts": 0,
                        "acknowledged_alerts": 0, "total_energy_kwh": 0, "total_biomass_kg": 0},
        }
        self.page.route("**/api/health/ready", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "ready"})))
        self.page.route("**/api/auth/login", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"token": "test-session", "user": user})))
        self.page.route("**/api/auth/me", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"user": user})))
        self.page.route("**/api/overview", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(overview)))
        self.page.route("**/api/users", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"users": []})))
        self.page.route("**/api/auth/logout", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True})))
        self.page.goto(f"{self.base_url}/app/", wait_until="networkidle")
        self.page.locator("#login-username").fill("farm_admin")
        self.page.locator("#login-password").fill("not-a-real-password")
        self.page.locator("#btn-login").click()
        self.page.locator("#first-pond-form").wait_for()
        self.assertFalse(self.page.locator("#login-form").is_visible())
        self.assertFalse(self.page.locator("#signup-form").is_visible())
        self.assertTrue(self.page.locator("#signed-in-panel").is_visible())
        self.assertTrue(self.page.locator("#btn-logout").is_visible())
        self.assertIn("Demo Farm Admin", self.page.locator("#signed-in-panel").inner_text())
        self.assertIn("Demo Aquaculture Farm", self.page.locator("#signed-in-panel").inner_text())
        tabs = self.page.locator("#tab-bar .tab-btn").all_text_contents()
        self.assertEqual(tabs, ["Ponds & Control", "Alerts & Verification", "Shift Handover", "Devices & Calibration", "Reports & Audit", "Farm Access"])
        self.assertIn("Connect a monitoring device", self.page.locator("#tab-content").inner_text())
        self.page.locator('#tab-bar .tab-btn', has_text="Farm Access").click()
        self.page.locator('#farm-user-form').wait_for()
        role_options = self.page.locator('#farm-user-form select[name="role"] option').evaluate_all(
            "items => items.map(option => ({value:option.value,label:option.textContent.trim()}))"
        )
        self.assertIn({"value":"farm_admin","label":"Farm Owner / Admin"}, role_options)
        self.assertNotIn("admin", [option["value"] for option in role_options])
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_first_pond_inputs_survive_background_overview_refresh(self):
        farm = {"farm_id": "farm-test", "farm_name": "Demo Aquaculture Farm", "role": "farm_admin"}
        permissions = ["manage_ponds", "manage_devices", "view_devices", "manage_users", "view_reports", "create_handover"]
        user = {"id": "user-test", "username": "farm_admin", "display_name": "Demo Farm Admin", "role": "farm_admin", "farm_roles": [farm], "permissions": permissions}
        overview = {
            "farm": {"name": "Demo Aquaculture Farm", "district": "Mysuru"},
            "ponds": [], "alerts": [], "devices": [], "calibrations": [], "handovers": [],
            "summary": {"total_ponds": 0, "risk_counts": {}, "active_aerators": 0, "open_alerts": 0,
                        "acknowledged_alerts": 0, "total_energy_kwh": 0, "total_biomass_kg": 0},
        }
        self.page.route("**/api/health/ready", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "ready"})))
        self.page.route("**/api/auth/login", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"token": "test-session", "user": user})))
        self.page.route("**/api/auth/me", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"user": user})))
        self.page.route("**/api/overview", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(overview)))
        self.page.route("**/api/users", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"users": []})))
        self.page.goto(f"{self.base_url}/app/", wait_until="networkidle")
        self.page.locator("#login-username").fill("farm_admin")
        self.page.locator("#login-password").fill("not-a-real-password")
        self.page.locator("#btn-login").click()
        self.page.locator("#first-pond-form").wait_for()

        self.page.locator("#first-pond-name").fill("North Nursery Pond")
        self.page.locator("#first-pond-count").fill("12500")
        self.page.locator("#first-pond-species").fill("Rohu")
        self.page.locator("#first-pond-volume").fill("320")
        self.page.wait_for_timeout(6500)  # exceed the six-second production polling interval

        self.assertEqual(self.page.locator("#first-pond-name").input_value(), "North Nursery Pond")
        self.assertEqual(self.page.locator("#first-pond-count").input_value(), "12500")
        self.assertEqual(self.page.locator("#first-pond-species").input_value(), "Rohu")
        self.assertEqual(self.page.locator("#first-pond-volume").input_value(), "320")
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_mobile_layout_uses_single_column_without_page_overflow(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.page.wait_for_timeout(150)
        columns = self.page.locator(".sim-layout").evaluate(
            "(element) => getComputedStyle(element).gridTemplateColumns"
        )
        self.assertEqual(len(columns.split()), 1, f"Expected one mobile column, got {columns}")
        dimensions = self.page.evaluate(
            """() => ({
              viewport: document.documentElement.clientWidth,
              content: document.documentElement.scrollWidth,
              overflowing: [...document.querySelectorAll("body *")]
                .map((element) => ({
                  tag: element.tagName,
                  id: element.id,
                  className: typeof element.className === "string" ? element.className : "",
                  right: Math.round(element.getBoundingClientRect().right),
                  width: Math.round(element.getBoundingClientRect().width),
                }))
                .filter((item) => item.right > window.innerWidth + 2)
                .slice(0, 12),
            })"""
        )
        self.assertLessEqual(
            dimensions["content"],
            dimensions["viewport"] + 2,
            f"Unexpected horizontal page overflow: {dimensions}",
        )
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")


    def test_deterministic_24_hour_run_is_repeatable_and_bounded(self):
        self.page.locator("#btn-play").click()  # pause wall-clock ticking
        self.page.locator("#sim-speed").select_option("1")

        def run_day():
            return self.page.evaluate("""() => {
              const started = performance.now();
              for (let tick = 0; tick < 288; tick += 1) stepSimulation();
              const elapsedMs = performance.now() - started;
              const snapshot = {
                clock: formatClock(state.minutesOfDay),
                ponds: state.ponds.map((pond) => ({
                  code: pond.code,
                  do: pond.do,
                  risk: pond.risk,
                  command: pond.aeratorOn,
                  available: pond.aeratorAvailable,
                  historyLength: pond.history.length,
                  logLength: pond.logs.length,
                  decisionFlags: [...(pond.lastDecision.validation.flags || [])],
                })),
              };
              const finite = state.ponds.every((pond) =>
                Number.isFinite(pond.do) && Number.isFinite(pond.temp) &&
                pond.do >= 1.2 && pond.do <= 8.6 &&
                pond.history.length <= 28 && pond.logs.length <= 30 &&
                pond.history.every((sample) => sample.do_mg_l === null || Number.isFinite(sample.do_mg_l))
              );
              return { snapshot, elapsedMs, finite };
            }""")

        first = run_day()
        self.assertEqual(first["snapshot"]["clock"], "05:15", "288 five-minute ticks must complete exactly 24 simulated hours")
        self.assertTrue(first["finite"], "All pond values and retained traces must remain finite and bounded")
        self.assertLess(first["elapsedMs"], 15000, f"A deterministic 24-hour simulation took too long: {first['elapsedMs']:.0f} ms")
        self.assertTrue(all(item["historyLength"] <= 28 and item["logLength"] <= 30 for item in first["snapshot"]["ponds"]))

        self.page.locator("#btn-reset").click()
        second = run_day()
        self.assertEqual(second["snapshot"], first["snapshot"], "Same initial fixtures and inputs must produce the same 24-hour trace summary")
        self.assertTrue(second["finite"])
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")

    def test_repeated_fault_injection_and_clear_are_idempotent(self):
        self.page.locator("#btn-play").click()  # pause wall-clock ticking
        self.page.locator("#scenario-stale").click()
        first = self.packet()
        self.page.locator("#scenario-stale").click()
        repeated = self.packet()
        self.assertEqual(repeated["stale_seconds"], first["stale_seconds"])
        self.assertEqual(repeated["do_mg_l"], first["do_mg_l"])
        self.assertEqual(repeated["quality_flags"], first["quality_flags"])

        self.page.locator("#scenario-clear-faults").click()
        cleared_once = self.packet()
        self.page.locator("#scenario-clear-faults").click()
        cleared_twice = self.packet()
        for key in ("stale_seconds", "sensor_bias_mg_l", "feed_load_index", "simulated_aerator_available", "quality_status", "quality_flags"):
            self.assertEqual(cleared_twice[key], cleared_once[key], f"Clearing faults twice must be idempotent for {key}")
        self.assertEqual(cleared_twice["stale_seconds"], 0)
        self.assertEqual(cleared_twice["quality_status"], "VALID_SYNTHETIC")
        self.assertEqual(self.page_errors, [], f"Browser errors: {self.page_errors}")


if __name__ == "__main__":
    unittest.main()


class TestOperationsDashboardXSS(unittest.TestCase):
    """Exercise untrusted farm data through the actual operations dashboard DOM."""

    @classmethod
    def setUpClass(cls):
        cls.server_socket = socket.socket()
        cls.server_socket.bind(("127.0.0.1", 0))
        cls.port = cls.server_socket.getsockname()[1]
        cls.server_socket.close()
        cls.server = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(cls.port), "--bind", "127.0.0.1", "--directory", str(DOCS)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            cls.server.terminate()
            raise RuntimeError("Static documentation server did not start")
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True)
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.terminate()
        try:
            cls.server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.server.kill()
            cls.server.wait(timeout=5)

    def setUp(self):
        self.page: Page = self.browser.new_page(viewport={"width": 1440, "height": 1000})
        self.page_errors: list[str] = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.payload = '<img src=x onerror="window.__xssFired=true">'
        self.expire_overview = False
        self.fail_logout = False
        self.user = {
            "id": "usr-admin-xss", "username": self.payload,
            "display_name": self.payload, "role": "admin", "active": True,
            "permissions": [
                "view_ponds", "view_alerts", "view_audit", "view_devices", "view_reports",
                "export_reports", "manage_users", "manage_devices", "calibrate_sensor",
                "create_handover", "ingest_telemetry", "command_aerator", "configure_pond",
                "manage_faults", "ack_alert", "verify_recovery",
            ],
            "farm_ids": ["farm-xss"],
            "farm_roles": [{"farm_id": "farm-xss", "farm_name": self.payload, "role": "admin"}],
        }
        self.overview = {
            "farm": {"id": "farm-xss", "name": self.payload, "district": self.payload},
            "capabilities": {"actuation_enabled": False, "telemetry_mode": "READ_ONLY"},
            "summary": {
                "total_ponds": 1, "risk_counts": {"Normal": 1, "Warning": 0, "Critical": 0, "Fault": 0},
                "active_aerators": 0, "open_alerts": 1, "acknowledged_alerts": 0,
                "total_energy_kwh": 0, "total_biomass_kg": 100, "server_time": "2026-12-07T00:00:00Z",
            },
            "ponds": [{
                "id": "pond-xss", "code": self.payload, "name": self.payload,
                "species": self.payload, "seed_batch_code": self.payload,
                "stocking_count": 100, "biomass_kg": 100, "volume_m3": 50,
                "current_do": 5.8, "current_temp": 28.0, "current_ph": 7.2, "current_tds": 300,
                "current_risk": "Normal", "fault_active": False, "aerator_commanded": False,
                "mode": "AUTO", "on_threshold": 4.0, "off_threshold": 5.2,
                "aerator_kw": 1.0, "energy_kwh": 0.0, "runtime_hours": 0.0,
                "last_reading_at": "2026-12-07T00:00:00Z",
                "latest_accepted_reading": {"source": self.payload, "quality_status": "VALID", "calibration_status": "SYNTHETIC", "observed_at": "2026-12-07T00:00:00Z"},
                "recent_readings": [{"do_mg_l": 5.8, "valid": 1, "risk_status": "Normal", "quality_status": "VALID", "observed_at": "2026-12-07T00:00:00Z", "aerator_commanded": False}],
            }],
            "alerts": [{
                "id": 41, "pond_id": "pond-xss", "pond_code": self.payload,
                "severity": "Critical", "status": "OPEN", "title": self.payload,
                "message": self.payload, "triggered_at": "2026-12-07T00:00:00Z",
                "acknowledged_by": None, "ack_note": None, "resolved_by": None,
                "recovery_do": None, "recovery_note": None,
            }],
            "handovers": [{
                "id": 51, "shift_name": self.payload, "outgoing_user": self.payload,
                "incoming_user": self.payload, "priority_ponds": self.payload,
                "summary": self.payload, "created_at": "2026-12-07T00:00:00Z",
            }],
            "devices": [{
                "id": "device-xss", "hardware_id": self.payload, "pond_code": self.payload,
                "pond_name": self.payload, "protocol": self.payload, "sensor_vendor": self.payload,
                "sensor_model": self.payload, "sensor_serial": self.payload, "sensor_interface": self.payload,
                "status": "ONLINE", "credential_status": "ACTIVE", "last_heartbeat": "2026-12-07T00:00:00Z",
            }],
            "calibrations": [{
                "id": 61, "device_id": "device-xss", "hardware_id": self.payload,
                "pond_code": self.payload, "parameter": self.payload, "offset_value": 0.1,
                "verification_status": "RECORDED_UNVERIFIED", "reference_instrument_id": self.payload,
                "method": self.payload, "performed_by": self.payload, "notes": self.payload,
                "calibrated_at": "2026-12-07T00:00:00Z", "expires_at": None,
            }],
            "audit_logs": [{
                "id": 71, "event_type": "TEST_EVENT", "pond_id": self.payload,
                "actor_name": self.payload, "actor_role": self.payload,
                "actor_user_id": self.payload, "actor_device_id": None,
                "summary": self.payload, "created_at": "2026-12-07T00:00:00Z",
            }],
            "commands": [],
        }
        self.users = [{
            "id": "usr-xss", "username": self.payload, "display_name": self.payload,
            "role": "operator", "active": True,
        }]

        def api_route(route):
            request = route.request
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
                    "Access-Control-Allow-Headers": "Authorization,Content-Type,X-Farm-ID",
                })
                return
            path = request.url.split("?", 1)[0]
            if path.endswith("/api/health/ready"):
                body = {"status": "ready"}
            elif path.endswith("/api/auth/login") or path.endswith("/api/auth/me"):
                body = {"token": "test-token", "user": self.user}
            elif path.endswith("/api/auth/logout") and self.fail_logout:
                route.fulfill(status=503, content_type="application/json", body=json.dumps({"error": "Temporary outage"}), headers={"Access-Control-Allow-Origin": "*"})
                return
            elif path.endswith("/api/auth/logout"):
                body = {"ok": True}
            elif path.endswith("/api/overview") and self.expire_overview:
                route.fulfill(status=401, content_type="application/json", body=json.dumps({"error": "Session expired"}), headers={"Access-Control-Allow-Origin": "*"})
                return
            elif path.endswith("/api/overview"):
                body = self.overview
            elif path.endswith("/api/users"):
                body = {"users": self.users}
            else:
                body = {"error": "Unexpected API call in XSS browser test"}
                route.fulfill(status=404, content_type="application/json", body=json.dumps(body), headers={"Access-Control-Allow-Origin": "*"})
                return
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body), headers={"Access-Control-Allow-Origin": "*"})

        def app_route(route):
            response = route.fetch()
            headers = dict(response.headers)
            html = (DOCS / "app" / "index.html").read_text(encoding="utf-8")
            headers["content-security-policy"] = build_content_security_policy(html)
            route.fulfill(response=response, headers=headers)

        self.page.route("https://pondiq-api-gg5w.onrender.com/api/**", api_route)
        self.page.route("**/app/", app_route)
        self.page.goto(f"{self.base_url}/app/", wait_until="networkidle")

    def _sign_in_to_dashboard(self):
        self.page.locator("#login-username").fill("admin")
        self.page.locator("#login-password").fill("test-password")
        self.page.locator("#btn-login").click()
        self.page.locator("#pond-list").wait_for()

    def test_logout_clears_cached_farm_data_and_token_is_not_persisted(self):
        self._sign_in_to_dashboard()
        before = self.page.evaluate("""() => ({
          hasToken: Boolean(appState.token),
          hasOverview: Boolean(appState.overview),
          localStorageKeys: localStorage.length,
          sessionStorageKeys: sessionStorage.length,
          cookie: document.cookie,
        })""")
        self.assertTrue(before["hasToken"])
        self.assertTrue(before["hasOverview"])
        self.assertEqual(before["localStorageKeys"], 0)
        self.assertEqual(before["sessionStorageKeys"], 0)
        self.assertNotIn("test-token", before["cookie"])

        self.page.locator("#btn-logout").click()
        self.page.locator("#tab-content .sign-in-required").wait_for()
        after = self.page.evaluate("""() => ({
          token: appState.token, user: appState.user, farmId: appState.activeFarmId,
          overview: appState.overview, users: appState.users.length,
          deviceKey: appState.deviceKeyOnce, localStorageKeys: localStorage.length,
          sessionStorageKeys: sessionStorage.length,
        })""")
        self.assertIsNone(after["token"])
        self.assertIsNone(after["user"])
        self.assertIsNone(after["farmId"])
        self.assertIsNone(after["overview"])
        self.assertEqual(after["users"], 0)
        self.assertIsNone(after["deviceKey"])
        self.assertEqual(after["localStorageKeys"], 0)
        self.assertEqual(after["sessionStorageKeys"], 0)
        self.assertEqual(self.page.locator("#kpi-strip").inner_text(), "")
        self.assertEqual(self.page.locator("#tab-bar button").count(), 0)
        self.assertNotIn(self.payload, self.page.locator("#tab-content").inner_text())

        self.page.reload(wait_until="networkidle")
        self.page.locator("#tab-content .sign-in-required").wait_for()
        self.assertFalse(self.page.evaluate("Boolean(appState.token || appState.overview)"))

    def test_logout_network_failure_still_clears_browser_and_warns_about_server_revocation(self):
        self._sign_in_to_dashboard()
        self.fail_logout = True
        self.page.locator("#btn-logout").click()
        self.page.locator("#tab-content .sign-in-required").wait_for()
        state = self.page.evaluate("({token: appState.token, user: appState.user, overview: appState.overview})")
        self.assertIsNone(state["token"])
        self.assertIsNone(state["user"])
        self.assertIsNone(state["overview"])
        toast = self.page.locator("#toast-stack .toast.warning").last
        toast.wait_for()
        self.assertIn("Server revocation could not be confirmed", toast.inner_text())
        self.assertNotIn(self.payload, self.page.locator("#tab-content").inner_text())

    def test_401_expiry_clears_cached_dashboard_and_tenant_context(self):
        self._sign_in_to_dashboard()
        self.expire_overview = True
        self.page.evaluate("async () => { try { await apiFetch('/api/overview'); } catch (_) {} }")
        self.page.locator("#tab-content .sign-in-required").wait_for()
        state = self.page.evaluate("""() => ({
          token: appState.token, user: appState.user, overview: appState.overview,
          farmId: appState.activeFarmId, users: appState.users.length,
          deviceKey: appState.deviceKeyOnce,
        })""")
        self.assertIsNone(state["token"])
        self.assertIsNone(state["user"])
        self.assertIsNone(state["overview"])
        self.assertIsNone(state["farmId"])
        self.assertEqual(state["users"], 0)
        self.assertIsNone(state["deviceKey"])
        self.assertEqual(self.page.locator("#kpi-strip").inner_text(), "")
        self.assertEqual(self.page.locator("#tab-bar button").count(), 0)
        self.assertNotIn(self.payload, self.page.locator("#tab-content").inner_text())

    def test_untrusted_farm_data_never_executes_markup_across_dashboard_tabs(self):
        self.page.locator("#login-username").fill("admin")
        self.page.locator("#login-password").fill("test-password")
        self.page.locator("#btn-login").click()
        self.page.locator("#pond-list").wait_for()

        for tab in ("alerts", "handovers", "devices", "reports", "access", "integrator", "ponds"):
            self.page.locator(f"#tab-bar [data-tab='{tab}']").click()
            self.page.wait_for_timeout(40)
            self.assertEqual(self.page.locator("img[src='x']").count(), 0, f"unexpected image element in {tab}")
            self.assertFalse(self.page.evaluate("window.__xssFired === true"), f"script executed in {tab}")

        self.assertEqual(self.page.locator("#tab-content img").count(), 0)
        self.assertFalse(self.page_errors, "dashboard raised browser exceptions: " + "; ".join(self.page_errors))

    def tearDown(self):
        self.page.close()
