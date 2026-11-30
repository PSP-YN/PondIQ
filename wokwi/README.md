# Wokwi controller simulation

1. Create a new ESP32 project at https://wokwi.com/projects/new/esp32.
2. Copy `firmware/pond_controller.ino` into the sketch editor.
3. Copy `wokwi/diagram.json` into the diagram editor.
4. Start simulation. Rotate the potentiometer to change simulated DO. Press the red pushbutton to inject a sensor fault. The green LED represents the aerator relay command.

The potentiometer does not measure dissolved oxygen. The ON/OFF values in this prototype are illustrative and must be configured with an aquaculture specialist for the species, life stage and site.
