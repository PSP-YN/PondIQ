# PondIQ Hardware Lab

The hardware demonstration has two distinct environments:

1. **Wokwi** is the visual electronics simulator. It renders the ESP32-S3 board, potentiometer, pushbuttons, resistor and LED, and executes PondIQ's compiled firmware.
2. **Espressif esp-emu** is the local headless emulator used by the optional browser bridge for automated/control-path testing.
3. **PondIQ Hardware Lab** is a monitoring and explanation interface, not an electronics simulator.

## Run the circuit in Wokwi

The repository root contains `diagram.json` and `wokwi.toml`. The diagram is wired for the ESP32-S3 simulation profile in `platformio.ini`:

| Circuit part | ESP32-S3 GPIO | Purpose |
|---|---:|---|
| Potentiometer signal | GPIO 4 / ADC | Synthetic dissolved-oxygen input |
| Fault pushbutton | GPIO 17 | Inject / clear sensor fault |
| AUTO/MANUAL pushbutton | GPIO 16 | Toggle operating mode |
| Green LED + 220 Ω resistor | GPIO 18 | Aerator command indicator |

### VS Code workflow

1. Open the PondIQ repository root in VS Code.
2. Install the PlatformIO IDE extension and the Wokwi Simulator extension.
3. Build the exact simulation firmware:

   ```bash
   pio run -e esp32s3_emu
   ```

4. Press `Ctrl+Shift+P`, run **Wokwi: Start Simulator**, and use the rendered circuit.
5. Turn the potentiometer to test low-oxygen, hysteresis and recovery states. Press the red button to inject/clear a sensor fault and the blue button to switch AUTO/MANUAL.
6. Inspect the Wokwi serial monitor for firmware decision messages.

Wokwi uses the firmware produced by PlatformIO; it does not compile the source itself. Build before starting the simulator. The simulator configuration points to `.pio/build/esp32s3_emu/firmware.bin`.

Wokwi is free for personal use. A Wokwi account may be required for the online/IDE workflow. This repository configuration is ready for Wokwi for VS Code; a public Wokwi share URL still needs to be created from a Wokwi account.

## Hardware Lab web interface

The PondIQ Hardware Lab is a companion monitoring/explanation interface. It is not the circuit simulation itself. In the local loopback lab, an authenticated operator can optionally stream `ESP32_EMULATOR_SIM` observations to a selected test pond in the Operations API. The stream is synthetic and read-only; it never sends an aerator command. HTTPS-hosted pages cannot access the HTTP loopback bridge, so the live stream is intentionally local-only.

- Interactive preview works on the public Vercel deployment and without a local emulator. Its values and events are browser-side demonstrations only.
- Live firmware on the development laptop connects the browser to a loopback-only bridge. The bridge drives Espressif esp-emu v1.3.0 and reads virtual ADC/GPIO state.

## Start the local browser bridge (optional)

From the repository root:

    ./tools/start_hardware_lab.sh

Open http://127.0.0.1:8080/hardware/. The helper starts the emulator, loopback bridge, and a local full-stack PondIQ development server (including the seeded demo database) when they are not already running.

## Network boundary

The esp-emu control socket (127.0.0.1:5556) and HTTP bridge (127.0.0.1:8766) bind to loopback only. The bridge accepts browser origins only from http://127.0.0.1:8080 and http://localhost:8080. Do not bind either service to 0.0.0.0 or forward these ports.

A public HTTPS page cannot call an HTTP loopback bridge because browsers block mixed-content requests. It therefore runs interactive preview mode. To operate the compiled firmware in Wokwi, use the Wokwi simulator; to operate the esp-emu bridge, open the local HTTP page on the laptop.

## Evidence boundaries

The potentiometer maps ADC input to a synthetic 0–9 mg/L display value. It is not a real dissolved-oxygen probe. The LED is a GPIO command indicator, not an isolated relay or aerator motor. Thresholds are illustrative demo values. Neither Wokwi nor esp-emu validates water chemistry, probe calibration, mains safety or field reliability. Test the final circuit with physical hardware and qualified supervision before any real deployment.


## Tinkercad physical design companion

See [Tinkercad physical design and hardware reference](tinkercad-and-physical-design.md) for the full pond-side hardware concept, component zones, bill of materials, commissioning gates, and Tinkercad workflow. The companion files are in [hardware/tinkercad](../../hardware/tinkercad/README.md) and [hardware/cad](../../hardware/cad/pondiq_controller_enclosure.scad). Tinkercad Circuits is used only for an Arduino Uno logic demonstration; the ESP32-S3 firmware remains in Wokwi.


## Manufacturer-specific DO gateway prototype

The YSI ODO RTU profile and read-only Linux serial gateway are documented in ysi-odo-rtu-gateway.md. This is a separate physical-integration prototype; the Wokwi potentiometer remains synthetic and is not connected to this gateway. No physical probe has been tested.
