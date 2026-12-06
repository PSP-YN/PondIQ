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
        self.assertTrue(self.page.locator("#btn-logout").is_visible())
        self.assertNotIn("pondiq123", self.page.locator("body").inner_text().lower())
        self.page.set_viewport_size({"width": 390, "height": 844})
        app_columns = self.page.locator(".app-shell").evaluate(
            "(element) => getComputedStyle(element).gridTemplateColumns"
        )
        self.assertEqual(len(app_columns.split()), 1, f"Expected one operations column on mobile, got {app_columns}")
        app_dimensions = self.page.evaluate(
            "() => ({viewport: document.documentElement.clientWidth, content: document.documentElement.scrollWidth})"
        )
        self.assertLessEqual(
            app_dimensions["content"],
            app_dimensions["viewport"] + 2,
            f"Unexpected operations-app horizontal overflow: {app_dimensions}",
        )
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
