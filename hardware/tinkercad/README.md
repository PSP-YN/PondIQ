# PondIQ — Tinkercad Arduino Uno starter

## Status

The repository contains a Tinkercad-ready **Arduino Uno R3 logic demonstration** (pond_logic_demo.ino) and a wiring reference (pond_logic_wiring.svg). The user has supplied this project URL: [https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard](https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard). The connected inspection session currently redirects to Tinkercad login, so the circuit canvas, saved wiring and simulation have not yet been verified. Treat this as a supplied project reference, not proof that the expected circuit is complete. Compare its wiring and sketch against this guide before using it as demo evidence.

This starter is **not** the ESP32-S3 firmware simulator. The compiled ESP32-S3 proof-of-concept uses the root diagram.json / wokwi.toml in Wokwi and the separate Espressif emulator profile.

## Open the simulator

Go to https://www.tinkercad.com/circuits, sign in and select **Create new Circuit**.

## Components

- Arduino Uno R3
- 10 kΩ potentiometer
- 2 pushbuttons
- 1 green LED
- 1 × 220 Ω resistor
- Breadboard and jumper wires

## Wiring

| Component | Connection |
|---|---|
| Potentiometer outer pin 1 | 5V |
| Potentiometer outer pin 2 | GND |
| Potentiometer middle pin (wiper) | A0 |
| Fault pushbutton | D2 to GND; sketch uses INPUT_PULLUP |
| AUTO / MANUAL pushbutton | D3 to GND; sketch uses INPUT_PULLUP |
| Green LED | D9 → 220 Ω resistor → LED anode; cathode → GND |

Use the labelled reference diagram in pond_logic_wiring.svg.

## Load the sketch

In Tinkercad, open **Code → Text**, replace the example content with pond_logic_demo.ino, and start the simulation. Open Serial Monitor to read the rule-engine trace.

## Demonstration sequence

1. Move the potentiometer slowly through the synthetic 0–9 mg/L range.
2. Below the illustrative 4.0 mg/L threshold, observe the command LED request state.
3. Between 4.0 and 5.2 mg/L, observe the hysteresis hold.
4. Above 5.2 mg/L, observe the recovery/off decision.
5. Press the fault button and confirm the fault interlock behavior.
6. Press the mode button to switch AUTO / MANUAL and inspect the serial trace.

These are software logic demonstrations only. The potentiometer is not a dissolved-oxygen probe; the LED is not a relay; the model has no connection to a pond or aerator.

## Project link and verification

User-supplied project URL: https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard

Open the project while signed in, confirm the Arduino Uno, potentiometer, D2/D3 buttons and D9 LED/resistor wiring, paste the current sketch, run the six demonstration checks, save, then test the viewer link in a separate signed-out browser. Do not report the circuit as complete until those checks pass.

## Physical ESP32-S3 path

For the actual compiled ESP32-S3 firmware profile, use the repo root diagram.json and wokwi.toml in Wokwi. The local firmware build command is:

    pio run -e esp32s3_emu

The project-specific pin map used by this simulation is documented in docs/hardware/README.md and the hardware lab page. No physical probe, relay, motor or mains equipment is connected.
