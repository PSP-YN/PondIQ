# Wokwi ESP32 controller simulation

The repository root contains `sketch.ino` and `diagram.json` for import into a Wokwi ESP32 project. The same files are also kept in this folder for reference.

## Controls
- Potentiometer signal → GPIO34: represents simulated dissolved oxygen from 0 to 9 mg/L.
- Green LED via resistor ← GPIO26: represents the aerator relay command only.
- Red pushbutton → GPIO27: injects / clears a simulated sensor fault.
- Blue pushbutton → GPIO14: toggles manual mode / automatic rule mode.

## Run
1. Open https://wokwi.com/projects/new/esp32.
2. Paste the repository-root `sketch.ino` into the code editor.
3. Paste the repository-root `diagram.json` into the diagram editor.
4. Start the simulation; rotate the potentiometer and test both buttons.

The potentiometer is not a DO probe and the LED does not control a physical aerator. Demo setpoints are illustrative only. Real deployment needs calibrated probes, expert-approved species/life-stage limits, isolated power electronics, protection, manual override and field commissioning.
