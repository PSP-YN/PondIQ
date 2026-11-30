# PondIQ — Freshwater Hatchery Aeration Operations

**Make for Mysuru 2026 · Challenge 03: Aeration Management for Fish Pond**

PondIQ is a proposed monitoring and aeration-operations platform for freshwater fish-seed farms and hatcheries. It combines water-quality telemetry, sensor-health checks, configurable risk rules, aerator command logging and a multi-pond operator dashboard.

> **Prototype status:** The browser console and ESP32/Wokwi controller are simulations. No real DO/pH/TDS probe, pond, aerator, farm integration, field trial, customer commitment or measured savings are represented as completed. All displayed values and setpoints are illustrative.

## Why this problem

The challenge describes pond operators relying on periodic water-quality checks and manual aerator operation while dissolved oxygen can fall quickly, including overnight. A missed event can stress stock and cause losses. The control loop must remain locally operable when connectivity fails, and the system must detect bad or stale sensor readings.

NABARD's Mysuru District Potential Linked Credit Plan 2026–27 records 229 fish ponds covering 77 ha, 7,047 families engaged in fisheries, three fish-seed production farms, six fish-rearing centres and two fish-seed hatchery units. These figures show a local fisheries base; they do not establish the addressable buyer count or willingness to pay for PondIQ.

## Product direction

1. **Sense:** Dissolved oxygen (primary aeration signal), temperature, pH and TDS/EC context.
2. **Validate:** Missing, stale, out-of-range or implausible readings raise sensor-health events.
3. **Decide:** Use transparent, configurable rules and hysteresis. Do not start with an unvalidated black-box prediction model.
4. **Act:** Send a local aerator command where a validated controller and electrical installation exist; keep manual override and local logs.
5. **Learn:** Record event → alert → acknowledgement → command → recovery so a pilot can measure whether the workflow improves operations.

DO thresholds must be set with fisheries specialists for species, life stage, biomass, stocking density and site conditions. The demo thresholds are not farm-operating advice. TDS is recorded as context and is not used as the aeration trigger.

## What is in this repository

- `demo/index.html` — browser-based interactive simulator. Open directly or run `python3 -m http.server 4173` inside the demo directory.
- `firmware/pond_controller.ino` — ESP32 proof-of-concept firmware. Potentiometer = simulated DO; LED = simulated aerator relay; pushbutton = injected sensor fault.
- `wokwi/diagram.json` — Wokwi wiring diagram.
- `tests/test_control_logic.py` — unit tests for the rule-state behaviour and sensor-fault handling.
- `docs/research-and-assumptions.md` — market, competition, technical assumptions and source links.
- `docs/submission-copy.md` — proposed text for the InUnity solution brief.
- `submission/` — pitch deck and cover/diagram assets created for submission.

## Live demo

GitHub Pages URL (once Pages deployment finishes): https://psp-yn.github.io/PondIQ/

## Run the browser demo

```bash
cd demo
python3 -m http.server 4173
```

Open http://localhost:4173.

Try lowering DO below the demo ON setpoint (4.0 mg/L) to see the aerator command. Raise it above the demo recovery setpoint (5.2 mg/L) to see the command turn off. Inject a sensor fault to see the warning and automatic-OFF inhibition. Simulate network loss to show the intended local/cloud separation; this browser toggle is a UI simulation, not a network-resilience test.

## Build the ESP32 firmware

PlatformIO is configured for the ESP32 Dev Module:

```bash
pio run
```

The current firmware build was compiled successfully on an ESP32 Dev Module target. This verifies compilation, not real probe calibration, electrical safety or live aerator operation.

## Run the Wokwi simulation

1. Open https://wokwi.com/projects/new/esp32.
2. Paste `firmware/pond_controller.ino` into the sketch.
3. Paste `wokwi/diagram.json` into the diagram editor.
4. Start simulation, rotate the potentiometer, and press the red fault button.

The LED represents the relay command only. It does not drive a real aerator or validate sensor calibration.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Commercial thesis — to validate, not yet proven

**Beachhead hypothesis:** freshwater fish-seed hatcheries and multi-pond operators in Mysuru district.

**Revenue hypothesis:** equipment/controller kit + commissioning + recurring monitoring/operations subscription + calibration and maintenance. Pricing must follow component quotations and actual buyer interviews.

**Potential wedge to test:** seed-batch-aware pond operations, auditable event-response workflows, calibration/maintenance history, Kannada-first operator experience and practical retrofit integration. Direct competitors already offer monitoring, aeration automation, multi-pond sensing and offline features; PondIQ is not claiming those capabilities are novel.

## Safety and deployment boundary

- Start with observe-only / shadow mode and compare alerts with a calibrated reference meter and operator logs.
- Automatic control should be enabled only after sensor calibration, electrical isolation, enclosure/IP rating, power-failure behaviour, manual override and site-specific thresholds are reviewed by qualified people.
- A sensor fault must never silently trigger an automatic aerator-OFF command. The final fallback policy must be defined with the farm operator and fisheries expert.
- This software prototype is not a certified safety controller and must not be used to control a live aerator.

## License

MIT. See [LICENSE](LICENSE).
