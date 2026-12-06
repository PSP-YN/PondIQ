# Tinkercad companion assets

PondIQ uses Tinkercad for the physical appearance and a limited Arduino logic demonstration. The ESP32-S3 firmware simulation remains in Wokwi.

## Assets

- pond_logic_demo.ino: Arduino Uno R3 logic-only sketch for Tinkercad Circuits.
- ../cad/pondiq_controller_enclosure.scad: parametric enclosure and internal layout reference. Export its base and lid separately to STL from OpenSCAD, then import them into Tinkercad 3D Design.\n- ../cad/pondiq_pond_installation.scad: complete reduced-scale pond-side concept with enclosure, submerged probe placeholders, cables, aerator and optional solar panel. Export this as one STL for a fast whole-system overview.

## Create the Tinkercad Circuits demo

1. Open https://www.tinkercad.com/circuits and create a new circuit.
2. Add Arduino Uno R3, breadboard, 10 kΩ potentiometer, two pushbuttons, green LED, and 220 Ω resistor.
3. Wire the parts exactly as shown in docs/hardware/tinkercad-and-physical-design.md.
4. Open the code editor, choose Text, replace the example with pond_logic_demo.ino, and start simulation.
5. Open Serial Monitor. Turn the potentiometer to test the synthetic DO value, then press the fault and mode buttons.

## Create the 3D product model

1. Open ../cad/pondiq_controller_enclosure.scad in OpenSCAD.
2. Set PART = "base", render with F6, export STL as pondiq-base.stl.
3. Set PART = "lid", render with F6, export STL as pondiq-lid.stl.
4. Import both STL files into a new Tinkercad 3D Design. Align the lid above the base for an exploded view, or lower it onto the base for the closed enclosure.
5. For a complete installation model, also open ../cad/pondiq_pond_installation.scad in OpenSCAD, render with F6, export as pondiq-pond-installation.stl, and import it into Tinkercad. This is a reduced-scale presentation model.\n6. Add Tinkercad labels and annotations to identify the DO, temperature, pH and EC/TDS probes, enclosure, ESP32 controller, power/sensor interface, isolated switching stage, and aerator. Add generic PCB/module blocks inside the open enclosure to illustrate the internal component layout.

The model dimensions and board blocks are illustrative. They are not checked against a selected manufacturer's mechanical drawings.

## Truthful demonstration labels

- Tinkercad Circuits: **Arduino logic demonstration (not ESP32 firmware)**.
- Tinkercad 3D Design: **PondIQ physical enclosure concept (not a certified IP-rated design)**.
- Wokwi: **ESP32-S3 firmware simulation**.
- Physical pond hardware: **not yet built or field-validated**.
