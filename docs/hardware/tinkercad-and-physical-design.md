# PondIQ physical hardware design and Tinkercad workflow

This document defines the future physical reference design for PondIQ and a Tinkercad workflow for presenting it. It does not change the current software-only MVP requirement.

## Important simulator boundary

Autodesk currently describes Tinkercad Circuits as simulating Arduino and micro:bit boards plus common circuit components. It does not document an ESP32-S3 simulation target. Therefore this project uses three separate artifacts:

- **Tinkercad 3D Design:** import the enclosure model from hardware/cad/, arrange the enclosure, sensor-probe placeholders, mounting pole and aerator representation, and refine the physical appearance.
- **Tinkercad Circuits (optional logic demonstration):** use the Arduino Uno sketch in hardware/tinkercad/pond_logic_demo.ino to demonstrate simple potentiometer/button/LED hysteresis logic. This is not ESP32 firmware and does not validate ESP32 electrical behavior.
- **Wokwi:** run the actual compiled ESP32-S3 firmware using the root diagram.json and wokwi.toml.

Do not describe an Uno circuit as an ESP32 simulation. Tinkercad Circuits cannot validate Wi-Fi, BLE, ESP32 ADC behavior, PondIQ production firmware, or a real DO probe.

## Product appearance

The intended installation has four physical zones:

1. **Water zone:** submersible dissolved-oxygen probe and temperature probe, with optional pH and EC/TDS probes. Each probe has its own sealed cable and strain relief. Keep probe bodies immersed only to the depth specified by their manufacturer.
2. **Controller zone:** a shaded, splash-protected IP-rated enclosure on a post above the maximum pond water level. The front panel has a status display, system/alert/aerator-command indicators, and a service access cover.
3. **Power and switching zone:** protected low-voltage supply, fused distribution, sensor-interface/conditioning boards, ESP32 controller, and an appropriately rated isolated contactor/relay interface. Keep mains switching segregated from extra-low-voltage sensor/control wiring.
4. **Aeration zone:** a separately protected aerator motor/pump. PondIQ's controller issues a low-voltage control request through an engineered isolation stage; the enclosure prototype's LED is only a command indicator.

The solar panel and battery are optional for remote sites, not assumed in the base installation.

## Reference architecture

    DO probe ─────────┐
    Temperature probe ├──> Sensor interface / signal conditioning
    pH probe ─────────┤             |
    EC/TDS probe ─────┘             v
                             ESP32 controller
                          +---------+---------+
                          v                   v
                    Telemetry/API        Local safety logic
                          |                   |
                    PondIQ operator UI   Isolated control output
                                              |
                                        Rated contactor
                                              |
                                         Aerator motor

    Protected DC supply -> fused low-voltage distribution -> controller + sensors

The current firmware proof-of-concept does not implement this full sensor stack. It reads one potentiometer as a synthetic DO input and drives one LED as an aerator-command indicator. The physical design above is a target architecture requiring component selection, electrical review, calibration, and field validation.

## Tinkercad 3D Design: build sequence

1. Open Tinkercad 3D Design at https://www.tinkercad.com/3d and create a new design named **PondIQ — Controller Enclosure & Pond Installation**.
2. Open hardware/cad/pondiq_controller_enclosure.scad in OpenSCAD and render/export the base and lid as separate STL files. The SCAD file contains a PART selector and exact export instructions in its header.
3. Import the base and lid STL files into Tinkercad as separate objects. Keep them separate so the lid can be moved to show the interior.
4. Add simple Tinkercad primitives to represent the internal layout: ESP32 development board, sensor-interface PCB, low-voltage power module, fused terminal block, and isolated relay/contactor interface. These are envelope placeholders, not validated footprints or wiring diagrams.
5. Add four probe placeholders (DO, temperature, pH, EC/TDS) and route their cable representations to separate enclosure glands. Keep the probe tips below the water surface and the enclosure above it.
6. Add a mounting post/bracket and a separate aerator/motor representation. Keep the mains motor wiring visually distinct from low-voltage sensor/control wiring.
7. Add labels for each component and use the design's front-panel cutouts for the display and indicators. A transparent cover is a visual presentation choice; it does not establish an IP rating.
8. Capture an overall pond-side view, an enclosure-front view, and an exploded/interior view for the project presentation.

For a whole-system presentation, also import hardware/cad/pondiq_pond_installation.scad as one reduced-scale STL. It shows the pond water volume, pole-mounted controller, four probe placeholders below the water surface, cable representations, aerator placeholder, and optional solar panel. Use the separate enclosure model when you need a closer interior/exploded view.\n\nThe SCAD model is a dimensioned starting envelope, not a certified enclosure. Check the actual selected ESP32 board, glands, display, connectors, thermal load, bend radii, mounting loads, and ingress-protection requirements before fabrication.

## Tinkercad Circuits: optional logic-only demonstration

Use an Arduino Uno R3, a 10 kΩ potentiometer, two normally-open pushbuttons, one green LED, and a 220 Ω resistor.

| Part | Uno connection | Purpose |
|---|---|---|
| Potentiometer end terminals | 5V and GND | Input range |
| Potentiometer wiper | A0 | Synthetic DO level |
| Fault button | D2 to GND | Toggle simulated sensor fault |
| AUTO/MANUAL button | D3 to GND | Toggle operating mode |
| Green LED anode | D9 through 220 Ω | Command-state indicator |
| Green LED cathode | GND | Return |

Copy hardware/tinkercad/pond_logic_demo.ino into the Tinkercad text editor. Start the simulation, open Serial Monitor, and move the potentiometer. The illustrative thresholds are ON below 4.0 mg/L and OFF above 5.2 mg/L, with hysteresis in between. Press the fault button to hold the current command and the mode button to enter/leave manual mode.

The Uno uses 5 V logic; the ESP32 uses 3.3 V logic. This circuit is only a logic demonstration. Never connect a 5 V Uno output directly to an ESP32 GPIO.

## Hardware bill of materials — selection criteria, not purchasing approval

| Subsystem | Reference item | Selection requirement |
|---|---|---|
| Controller | ESP32 development board | Confirm exact board, pinout, ADC limitations, power budget, and environmental enclosure |
| DO measurement | Dissolved-oxygen probe + transmitter/interface | Select a probe/transmitter with documented output, calibration procedure, temperature compensation, and water suitability |
| Temperature | Waterproof temperature probe + interface | Confirm range, accuracy, cable length, and isolation |
| pH | pH probe + high-impedance conditioning board | Use a compatible probe/interface; protect against ground loops |
| EC/TDS | EC probe + transmitter | Confirm cell constant, calibration solutions, temperature compensation |
| Power | Certified isolated DC supply | Size for controller, interfaces, indicators, and relay coil with margin |
| Switching | Rated contactor/relay with isolation | Must be selected for motor inrush, voltage/current, duty cycle, enclosure, and local electrical code |
| Protection | Fuse, terminal blocks, surge/transient protection | Coordinate with the selected supply, wiring, and loads |
| Enclosure | IP-rated UV-resistant enclosure | Select glands, gasket, mounting, condensation control, and thermal management together |
| Optional remote power | Solar panel + charge controller + battery | Size from measured duty cycle, autonomy target, site irradiance, and battery chemistry |

No exact sensor module, relay, fuse, conductor size, or motor rating is specified here. Those depend on the actual probe interfaces and aerator nameplate. Do not build mains wiring from a visual mock-up.


## Candidate sensor stack and ESP32-S3 signal compatibility

These are candidate modules for a later engineering prototype, not a final purchase list:

| Measurement | Candidate module | Manufacturer-published interface | Integration note |
|---|---|---|---|
| Dissolved oxygen | DFRobot Gravity SEN0237-A | 3.3–5.5 V supply; 0–3.0 V analog output | Requires probe preparation, temperature compensation, and calibration |
| pH | DFRobot Gravity SEN0161-V2 | 3.3–5.5 V supply; 0–3.0 V analog output | Two-point buffer calibration; probe care and cleaning required |
| EC | DFRobot Gravity DFR0300 (K=1 variant) | 3.0–5.0 V supply; 0–3.4 V analog output | EC excitation can interfere with other water-quality probes; use an appropriate isolation stage |
| Temperature | Waterproof DS18B20-compatible probe | 1-Wire digital interface | Verify probe encapsulation, cable quality, pull-up, and temperature calibration |

Manufacturer references:
- [DFRobot SEN0237-A dissolved oxygen sensor](https://wiki.dfrobot.com/sen0237-a/)
- [DFRobot SEN0161-V2 pH sensor](https://wiki.dfrobot.com/sen0161-v2)
- [DFRobot DFR0300 EC sensor](https://wiki.dfrobot.com/dfr0300/)
- [DFRobot DFR0504 analog signal isolator guide](https://wiki.dfrobot.com/dfr0504/docs/19034)

**Critical ESP32-S3 interface constraint:** Espressif documents an effective ADC measurement range of approximately 0–2.9 V at the highest attenuation setting for the ESP32-S3. The candidate DO and pH modules can output up to 3.0 V, and the EC module up to 3.4 V. Therefore none of these outputs should be wired directly to an ESP32-S3 ADC pin on the assumption that the board can safely read the full module range. Add a designed analog front-end (appropriate attenuation, buffering, filtering, protection and calibration) or a suitable external ADC/interface, and verify worst-case voltage before connection. See [Espressif ESP32-S3 hardware design guidelines](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html) and [ESP-IDF ADC documentation](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/peripherals/adc.html).

DFRobot's isolation documentation specifically explains that the EC sensor's high-frequency excitation can disturb pH measurement and demonstrates use of its analog signal isolator. Treat the EC isolation requirement as part of the sensor-interface design, not as an optional cosmetic accessory. The exact isolation topology and grounding scheme must be validated against the final selected modules.

The current Wokwi/ESP32 firmware demonstration still uses one potentiometer as a synthetic DO input. It does not yet read these candidate modules, perform their calibration curves, compensate DO for temperature, or implement the required analog isolation/conditioning.

## Commissioning gates before real pond use

- Confirm probe manufacturer instructions, calibration, and temperature compensation.
- Verify sensor signal ranges and electrical isolation with test equipment.
- Validate ADC scaling and sensor-fault detection against known reference solutions.
- Test controller behavior with a dummy low-voltage load before connecting any motor.
- Have a qualified electrical professional design and inspect mains switching, earthing, overcurrent protection, and enclosure segregation.
- Test watchdog behavior, network loss, stale readings, brownout, restart, relay failure, and manual emergency isolation.
- Conduct a supervised pond trial with independent DO measurement before enabling closed-loop aeration.
- Keep a physical manual override and independent aerator protection.

**Status:** visual reference design and simulator plan only. No physical installation, probe calibration, relay safety, or pond performance is certified by this documentation.
