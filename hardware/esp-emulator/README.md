# PondIQ hardware simulation — Espressif esp-emu

PondIQ's hardware firmware lab uses Espressif's official open-source emulator, Apache-2.0 licensed. Pin the v1.3.0 release for reproducibility.

- Source: https://github.com/espressif/esp-emulator
- Release: https://github.com/espressif/esp-emulator/releases/tag/v1.3.0
- Virtual parts guide: https://github.com/espressif/esp-emulator/blob/v1.3.0/docs/guides/PARTS.md
- License: Apache-2.0

## Compatibility boundary

The physical reference target remains the original ESP32 Dev Module (PlatformIO env esp32dev: GPIO34 ADC, GPIO26 LED, GPIO27 fault button, GPIO14 mode button).

esp-emu v1.3.0 supports the original ESP32 CPU, but its release notes explicitly say the original ESP32 SAR ADC is not modelled yet. The physical pin profile therefore cannot be honestly tested unchanged with the potentiometer input in this release.

The additional esp32s3_emu profile uses an ESP32-S3 DevKit map (ADC GPIO4, LED GPIO18, fault GPIO17, mode GPIO16). It compiles the same controller logic for the emulator. This is a simulation profile, not a claim that the physical board has changed to an S3.

## Virtual circuit

| Part | ESP32-S3 GPIO | Interaction |
|---|---:|---|
| Potentiometer (synthetic DO input, 0–9 mg/L scale) | 4 / ADC | set do_sensor position from 0 to 100 |
| Fault pushbutton (active-low) | 17 | press / release |
| Auto/manual pushbutton (active-low) | 16 | press / release |
| LED observer (active-high command indicator) | 18 | inspect aerator_led state |

The LED represents a software command only. It is not a relay, motor, mains switch or physical aerator.

## Build and run

Prerequisites: Fedora/Linux x86_64, Git, Rust/Cargo, wasm32-unknown-unknown, PlatformIO Core, Python 3, and Espressif esp-emu v1.3.0.

    rustup target add wasm32-unknown-unknown
    pio run -e esp32s3_emu
    ./tools/run_esp_emulator.sh

The helper expects esp-emu v1.3.0 to be installed and available as esp-emu or supplied via ESP_EMU. It fetches the pinned official source to build upstream potentiometer/button parts and PondIQ's small LED observer; generated source/build artifacts stay in the ignored .cache directory.

## Interactive controls

In a second terminal:

    nc 127.0.0.1 5556
    part do_sensor input set:position=20
    part aerator_led state

At 20%, the virtual potentiometer produces about 0.66 V, mapped by the demo firmware to about 1.8 mg/L; the illustrative low-DO rule should request aerator ON. Set position to 80% to exercise the high-DO recovery transition. Use fault_button and mode_button press/release commands for the other firmware states.

## What this proves — and what it does not

It can exercise the compiled ESP32-S3 firmware, ADC input path, button inputs, shared controller hysteresis, manual-mode behavior and command LED observer.

It does not validate the original ESP32 ADC peripheral in esp-emu v1.3.0, a real dissolved-oxygen probe, electrical isolation, relay contacts, aerator motor, waterproofing, EMC, RF/network reliability, calibration accuracy or field performance. Physical commissioning still requires the intended ESP32 board, real probe, isolated low-voltage relay interface and supervised safety testing.
