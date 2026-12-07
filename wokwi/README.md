# Wokwi ESP32-S3 controller simulation

The repository-root `sketch.ino` and `diagram.json` form a self-contained Wokwi ESP32-S3 circuit. The copies in this folder are kept identical for convenient import. The sketch defines `PONDIQ_EMULATOR_S3`, selecting the same GPIO map as the `esp32s3_emu` PlatformIO profile while retaining the same controller logic as the original ESP32 reference firmware.

## Controls

- Potentiometer signal → GPIO4 / ADC: synthetic dissolved-oxygen input from 0 to 9 mg/L.
- Green LED through 220 Ω resistor ← GPIO18: simulated aerator command indicator only.
- Red pushbutton → GPIO17: injects / clears a simulated sensor fault.
- Blue pushbutton → GPIO16: toggles MANUAL / AUTO mode.

## Run in Wokwi

1. Open https://wokwi.com/projects/new/esp32-s3.
2. Paste the repository-root `sketch.ino` into the code editor.
3. Paste the repository-root `diagram.json` into the diagram editor.
4. Start the simulation; rotate the potentiometer and test both buttons.
5. Watch the serial monitor for the sample, fault and mode transitions.

The potentiometer is not a calibrated DO probe and the LED does not drive a relay or physical aerator. Demo thresholds are illustrative. The original ESP32 Dev Module reference pin map remains in `src/main.cpp` under the `esp32dev` PlatformIO build profile. Neither simulation validates probe calibration, electrical isolation, motor switching, water chemistry or field performance.
