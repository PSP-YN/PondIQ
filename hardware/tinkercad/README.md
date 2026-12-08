# PondIQ — Tinkercad Arduino Uno logic demo

## Status: built and simulation-verified

The saved Tinkercad circuit **PondIQ - Water Quality Response Logic Demo** contains an Arduino Uno R3, a 10 kΩ potentiometer used as a synthetic dissolved-oxygen input, two pushbuttons, a green command LED, a 220 Ω series resistor, and a small breadboard. The sketch in this repository matches the Tinkercad Text-mode sketch and compiles in its Arduino environment.

**Shared viewer (unlisted Share link):** https://www.tinkercad.com/things/bd10jqiOdhh-pondiq-water-quality-response-logic-demo

**Owner/editor URL:** https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard

The design's Tinkercad Properties privacy is set to **Share link**: it is not listed publicly, but anyone holding the viewer URL can open the shared viewer. The viewer page states "Design is viewable by anyone with the link" and presents a **Tinker this** action (make a copy) rather than opening the owner's editor. A signed-out HTTP check redirected to Tinkercad login, so some viewers may be prompted to sign in before they can see the circuit. The dashboard labels the design **Shared Link**, not Public.

Do not distribute a URL created through **Send To → Invite people**. Tinkercad describes that separate collaboration link as allowing recipients to view and make changes to the original design. Keep the owner/editor URL for account-owner use only.

This is an **Arduino Uno logic-only demo**, not the ESP32-S3 firmware simulation. The ESP32-S3 profile remains the separate Wokwi / Espressif emulator path.

## Components and wiring

| Component | Connection |
|---|---|
| Arduino Uno R3 | 5 V logic board |
| 10 kΩ potentiometer | Outer terminal 0 → GND; outer terminal 1 → 5V; wiper → A0 |
| Fault pushbutton | D2 to GND; active-low `INPUT_PULLUP` |
| AUTO / MANUAL pushbutton | D3 to GND; active-low `INPUT_PULLUP` |
| Green LED | D9 → 220 Ω resistor → LED anode; LED cathode → GND |

The breadboard is used for the resistor placement and routing reference. See [the wiring diagram](../../docs/hardware/pondiq-tinkercad-wiring.svg).

The live [shared viewer](https://www.tinkercad.com/things/bd10jqiOdhh-pondiq-water-quality-response-logic-demo) displays the circuit preview. A captured viewer preview is stored at [pondiq-tinkercad-viewer-preview.png](../../docs/hardware/pondiq-tinkercad-viewer-preview.png). The editable vector wiring schematic remains [pondiq-tinkercad-wiring.svg](../../docs/hardware/pondiq-tinkercad-wiring.svg).

## Verified simulation scenarios

The simulation was run with the Serial Monitor open. The potentiometer value is converted to a synthetic 0–9 mg/L display value; the following checks passed:

| Scenario | Observed result |
|---|---|
| Low input, 2.70 mg/L | AUTO command switched ON |
| Hysteresis band, 4.50 mg/L | Prior command remained unchanged |
| Recovery, 7.65 mg/L | AUTO command switched OFF |
| D2 fault press | `SENSOR_FAULT | INJECTED`; fault state became YES |
| Low reading while faulted | Reading ignored; prior command held |
| D2 fault clear | Fault state cleared and AUTO decision resumed |
| D3 manual mode | MANUAL entered; command held when DO input rose to 7.65 mg/L |
| Return to AUTO | Recovery logic resumed and command switched OFF at 7.65 mg/L |

The saved circuit model was checked after editing: 7 devices, 12 wire objects, 7 electrical nets, and no pending collaboration operations. The Arduino sketch in the editor matched the Tinkercad-compatible source in this repository.

## Sketch compatibility

Tinkercad's compiler rejected an explicit `#include <Arduino.h>` and the Arduino `F()` / `__FlashStringHelper` usage from the original desktop-oriented sketch. The checked-in sketch therefore uses the Tinkercad editor's built-in Arduino declarations and ordinary string literals. This is an environment compatibility adjustment; the control logic and thresholds are unchanged.

## Important engineering boundary

- The potentiometer is a synthetic input, **not** a dissolved-oxygen probe.
- The 4.0 mg/L ON and 5.2 mg/L OFF thresholds are illustrative software values, not operating advice for a real pond.
- The green LED is a command indicator, **not** a relay, contactor, motor, or aerator output.
- This model does not test ESP32 ADC/Wi-Fi/BLE behavior, a physical probe, calibration, electrical safety, actuator feedback, or field operation.
- Do not connect prototype GPIO directly to mains, contactors, motors, or aerators.

## Separate ESP32-S3 simulation

The actual ESP32-S3 firmware profile uses the repository's root `diagram.json` and `wokwi.toml` in Wokwi or the local Espressif emulator. Build it with:

```bash
pio run -e esp32s3_emu
```

That path remains separate from this Arduino Uno Tinkercad demonstration.


## Live Tinkercad revalidation — 2026-12-08

The owner/editor circuit was opened in the authenticated Tinkercad session and revalidated against the checked-in sketch. The stored editor program had been the default LED blink example; it was replaced with `pond_logic_demo.ino` using Tinkercad Text mode. The editor's shared code document and Code property were checked against the sketch, and Tinkercad compiled and ran it successfully. The editor reported no unsaved changes after the update.

Live Serial Monitor checks:

| Test | Observed result |
|---|---|
| Initial high input, 8.46 mg/L | AUTO, command OFF |
| Low input, 2.16 mg/L | `COMMAND ON` |
| Hysteresis band, 4.50–5.04 mg/L after ON | Command remained ON |
| Recovery above 5.2 mg/L | `COMMAND OFF` |
| Fault injected while command ON, then input raised to 5.94 mg/L | Fault YES; command remained ON; samples ignored |
| Fault cleared at 5.94 mg/L | AUTO resumed and command switched OFF |
| MANUAL entered while command ON, then input raised to 5.94 mg/L | MANUAL held command ON |
| Return to AUTO at 5.94 mg/L | Command switched OFF |

Final live editor state during evidence capture: simulation running; DO 5.94 mg/L; AUTO; fault NO; command OFF.

Evidence images:
- `../../docs/hardware/pondiq-tinkercad-simulation-verified.png` — full circuit while simulation is running.
- `../../docs/hardware/pondiq-tinkercad-serial-monitor-verified.png` — Text-mode sketch and live Serial Monitor output.
- `../../docs/hardware/pondiq-tinkercad-led-on-verified.png` — low-DO state with the green command LED visibly ON and Serial Monitor reporting `command=ON`.

To demo: open the owner/editor URL above, click **Start Simulation** if stopped, open **Code**, choose **Text** if needed, and open **Serial Monitor**. Turn the potentiometer to vary the synthetic DO input; press the first pushbutton to inject/clear a sensor fault; press the second to switch AUTO/MANUAL. The potentiometer is not a physical DO probe and the LED is not an aerator driver. This remains an Arduino Uno logic demonstration, not ESP32 firmware execution.
