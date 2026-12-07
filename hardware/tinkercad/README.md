# PondIQ — Tinkercad Arduino Uno starter

## Status

The repository contains a Tinkercad-ready **Arduino Uno R3 logic demonstration** (pond_logic_demo.ino) and a wiring reference (pond_logic_wiring.svg). It does **not** contain a saved Tinkercad circuit ID or share URL yet. Tinkercad circuits are created and saved in a signed-in Tinkercad account; build the circuit from this guide, then create a share link from Tinkercad.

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

## Generate the Tinkercad share URL

After constructing and naming the circuit in your signed-in account, use Tinkercad's **Share** action and select the access setting appropriate for your presentation. Copy the generated URL into the project README and judge notes only after testing that it opens for a viewer. Do not invent a share URL from the source files.

## Physical ESP32-S3 path

For the actual compiled ESP32-S3 firmware profile, use the repo root diagram.json and wokwi.toml in Wokwi. The local firmware build command is:

    pio run -e esp32s3_emu

The project-specific pin map used by this simulation is documented in docs/hardware/README.md and the hardware lab page. No physical probe, relay, motor or mains equipment is connected.
