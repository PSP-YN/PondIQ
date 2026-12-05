# Browser-level end-to-end tests

PondIQ's no-hardware simulator and operations sign-in page are exercised with Playwright Chromium.

## Run locally

    python -m pip install -r requirements-dev.txt
    python -m playwright install chromium
    python -m unittest tests.test_simulator_browser -v

The test module starts a temporary static HTTP server rooted at `docs/` and launches a headless Chromium browser. It does not require credentials, a backend process, Redis, ESP32 hardware, or external APIs.

## Coverage

- All five guided simulator presets update the visible reading and telemetry preview.
- The 4.00 mg/L hysteresis boundary retains the previous simulated ON command.
- Sensor failure marks the reading invalid and retains the safety interlock state.
- Sensor recovery restores valid synthetic readings.
- High dissolved-oxygen preset evaluates the OFF threshold.
- The simulator continues to label physical feedback as unverified and disables backend streaming while unauthenticated.
- Play/pause, pond selection, AUTO/MANUAL mode, and manual simulated command controls work.
- The operations application renders an explicit sign-in form without embedded demo credentials and uses a single-column mobile workspace without horizontal overflow.
- The simulator uses a single-column layout at mobile width without horizontal page overflow.

## Boundaries

These are browser-level UI and client-state tests. They do not establish field sensor accuracy, physical actuator safety, hatchery outcomes, backend authorization under real deployment conditions, or production readiness. Backend API authorization and tenant isolation remain covered by Python integration tests. No physical hardware is required or implied.
