# PondIQ Hardware Lab

The Hardware Lab has two modes:

- Interactive preview works on the public Vercel deployment and without a local emulator. Its values and events are browser-side demonstrations only.
- Live firmware on the development laptop connects the browser to a loopback-only bridge. The bridge drives Espressif esp-emu v1.3.0 and reads virtual ADC/GPIO state.

## Start on Fedora / Linux

From the repository root, run:

    ./tools/start_hardware_lab.sh

Open http://127.0.0.1:8080/hardware/. The existing PondIQ local web server should already be running on port 8080. The helper starts the emulator if needed and then starts the bridge.

## Network boundary

The emulator control socket (127.0.0.1:5556) and HTTP bridge (127.0.0.1:8766) bind to loopback only. The bridge accepts browser origins only from http://127.0.0.1:8080 and http://localhost:8080. Do not bind either service to 0.0.0.0 or forward these ports.

A public HTTPS page cannot call an HTTP loopback bridge because browsers block mixed-content requests. It therefore runs interactive preview mode. To operate compiled firmware, open the local HTTP page on the laptop.

## Judge demonstration sequence

1. Open local Hardware Lab and confirm Firmware live.
2. Select Low oxygen. The potentiometer moves to 20% and firmware should request aerator LED ON.
3. Select Hysteresis hold. The signal enters the 4.0–5.2 mg/L band; previous output should remain unchanged.
4. Select Recovery. The signal moves to 80% and firmware should request aerator LED OFF.
5. Select Sensor fault. The fault input toggles; controller holds its previous output.
6. Switch to MANUAL and back to AUTO; inspect the decision trace and event stream.

## Evidence boundaries

The potentiometer maps ADC input to a synthetic 0–9 mg/L display value. It is not a real dissolved-oxygen probe. The LED is a GPIO observer, not an isolated relay or aerator motor. Thresholds are illustrative demo values. This simulation does not validate water chemistry, probe calibration, mains safety or field reliability.
