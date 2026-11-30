# PondIQ — Freshwater Hatchery Oxygen Safety & Operations

**Make for Mysuru 2026 · Challenge 03: Aeration Management for Fish Pond**

PondIQ is a proposed **vendor-neutral hatchery operations layer** for freshwater fish-seed farms and multi-pond hatcheries. It is designed to connect existing, supported water-quality probes and aerator controllers, then provide a hatchery-specific workflow for risk alerts, shift handovers, seed-batch context, action records and recovery verification.

> **Prototype boundary:** The browser console and ESP32/Wokwi controller are simulations. The ESP32 is a reference integration, not a claim that we have built a production hardware product. No real probe, pond, aerator, farm integration, field trial, customer commitment or measured savings are represented as completed. All displayed values and setpoints are illustrative.

## Why this problem

The challenge describes pond operators relying on periodic water-quality checks and manual aerator operation while dissolved oxygen can fall quickly, including early morning. NABARD's Mysuru District Potential Linked Credit Plan 2026–27 records 229 fish ponds covering 77 ha, 7,047 families engaged in fisheries, two fish-seed hatchery units, three fish-seed production farms and six fish-rearing centres. It also reports 129 lakh fingerlings locally produced and supplied in FY2024–25. These are local sector indicators, not PondIQ's addressable market or proof of willingness to pay.

## Why PondIQ cannot be another sensor box

The market already has direct products. Eruvaka describes PondGuard Neo DO/temperature sensing and PondLogs; BudMore describes multi-pond monitoring with offline storage and a separate DO-informed aeration controller; AIOTA describes a fish-pond system with DO/pH/temperature/ammonia, automatic aerator/feeder relays and freshwater/hatchery use cases. PondIQ will not claim to be first in monitoring or automatic aeration.

The startup thesis is therefore asset-light: integrate supported existing equipment where interfaces are available, then solve a validated operational workflow gap for freshwater seed farms. If operators say current products already solve that need, the correct decision is to partner, white-label or pivot — not to build a duplicate.

## Product direction

1. **Connect:** ingest DO as the primary aeration signal, with temperature, pH and TDS/EC as supporting context. Use vendor-authorised/documented interfaces; an ESP32 is the reference prototype path.
2. **Validate:** flag missing, stale, out-of-range or implausible readings and show sensor/device health.
3. **Contextualise:** attach pond, species, life stage, seed batch and operator shift information where customers confirm these fields matter.
4. **Respond:** generate transparent, configurable alerts and approved local actions; retain human acknowledgement and manual override.
5. **Audit:** link reading → alert → acknowledgement → controller state → recovery / incident closure.

DO thresholds must be set with fisheries specialists for species, life stage, biomass, stocking density and site conditions. The demo thresholds are not farm-operating advice. TDS/EC is context only and is not used as the aeration trigger.

## What's in this repository

- `demo/index.html` — browser-based interactive simulator.
- `firmware/pond_controller.ino` and `src/main.cpp` — ESP32 proof-of-concept, using a potentiometer as simulated DO, LED as relay-command indicator and pushbuttons for fault/manual-mode simulation.
- `diagram.json`, `sketch.ino`, `wokwi/` — Wokwi circuit files.
- `platformio.ini` — ESP32 build target.
- `tests/test_control_logic.py` — five unit tests for example state behaviour and sensor-fault handling.
- `docs/research-and-assumptions.md` — local context, competitors, assumptions and source links.
- `docs/submission-copy.md` — proposed text for the InUnity solution brief.
- `submission/` — pitch deck in PPTX/PDF and a standalone architecture image.

## Live demo

https://psp-yn.github.io/PondIQ/

## Run the browser demo locally

```bash
cd demo
python3 -m http.server 4173
```

Open http://localhost:4173. Lower DO below the illustrative ON point to see the risk state and simulated aerator command. Raise it above the recovery point to see the state clear. Inject a sensor fault to see fault handling. The network-loss toggle is a UI simulation, not a field connectivity test.

## Build the ESP32 firmware

```bash
pio run
```

The current firmware compiles for an ESP32 Dev Module. This verifies compilation only, not probe calibration, electrical safety or live aerator operation.

## Run the Wokwi simulation

1. Open https://wokwi.com/projects/new/esp32.
2. Paste the repository-root `sketch.ino` into the sketch editor.
3. Paste the repository-root `diagram.json` into the diagram editor.
4. Rotate the potentiometer to change simulated DO; red injects a sensor fault; blue toggles manual/auto mode.

The potentiometer is not a DO probe and the LED does not control a physical aerator.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Commercial thesis — to validate, not yet proven

**Beachhead hypothesis:** freshwater fish-seed hatcheries and multi-pond operators in Mysuru district.

**Proposed wedge:** equipment-vendor-neutral operations history, seed-batch/species context, shift handovers, local-language response workflow and incident-to-recovery audit. These are hypotheses; competitor demos and customer interviews must establish what is genuinely missing.

**Revenue hypothesis:** site software subscription + integration/commissioning + calibration and support services + multi-site reporting/API. Avoid making a new hardware kit the primary business until customers demonstrate that existing equipment cannot be integrated economically.

Customer value should be measured as:

`Net value = avoided stock loss + verified energy savings + operator time saved - integration, support and subscription cost`

No savings or mortality reduction should be claimed until measured in a pilot.

## Safety and deployment boundary

- Start in observe-only / shadow mode and compare readings with a calibrated reference meter and operator logs.
- Enable control only after calibration, interface verification, electrical isolation, enclosure/power review, manual override and site-specific limits are approved by qualified people.
- A sensor/device fault must never silently trigger an automatic aerator-OFF command. The final fallback policy must be agreed with the farm operator and fisheries expert.
- This prototype is not a certified safety controller and must not be used to control a live aerator.

## License

MIT. See [LICENSE](LICENSE).
