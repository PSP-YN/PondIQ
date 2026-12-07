# Tinkercad evidence record — PondIQ Arduino Uno logic demo

**Circuit:** PondIQ - Water Quality Response Logic Demo
**Editor URL:** <https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard> (owner/editor; public read-only access not verified)
**Capture date:** 8 December 2026
**Canonical circuit sketch:** 3,882 characters; SHA-256 `f0856c8cd62b27f3d56b7e6bddf6ca744d8b8bbe72bed6d84494fc11bd0b7b28`

## Captures

| File | What the capture shows |
|---|---|
| [tinkercad-circuit-final-state.png](tinkercad-circuit-final-state.png) | Full Arduino Uno, potentiometer, two pushbuttons, LED, resistor, breadboard and visible wiring in the signed-in Tinkercad editor |
| [tinkercad-sketch-serial-final-state.png](tinkercad-sketch-serial-final-state.png) | Canonical PondIQ sketch in the Text editor and live Serial Monitor showing the final 7.65 mg/L / AUTO / no-fault / command-OFF state |
| [tinkercad-test-low-do-on.png](tinkercad-test-low-do-on.png) | 3.15 mg/L synthetic input; AUTO command ON |
| [tinkercad-test-high-do-off.png](tinkercad-test-high-do-off.png) | 7.65 mg/L synthetic input; AUTO command OFF |
| [tinkercad-test-hysteresis-hold-off.png](tinkercad-test-hysteresis-hold-off.png) | 4.50 mg/L after OFF; hysteresis retains OFF |
| [tinkercad-test-manual-override-hold-on.png](tinkercad-test-manual-override-hold-on.png) | MANUAL at 7.65 mg/L; prior ON command is held |
| [tinkercad-test-return-auto-off.png](tinkercad-test-return-auto-off.png) | Return to AUTO at 7.65 mg/L; command OFF |
| [tinkercad-test-fault-hold-on.png](tinkercad-test-fault-hold-on.png) | Fault asserted while ON; high input is ignored and ON is held |
| [tinkercad-test-fault-clear-auto-off.png](tinkercad-test-fault-clear-auto-off.png) | Fault cleared at 7.65 mg/L; AUTO resumes and turns command OFF |

All images are direct screenshots of the actual editor, not recreated circuit illustrations. They were captured while the Tinkercad simulation was running. The full circuit screenshot uses the wider canvas view with the code panel hidden; the editor was subsequently restored to its code-and-serial view. The transient screenshots cover the low/high thresholds, hysteresis retention, manual override, AUTO return, and fault hold/clear paths. The canonical custom-sketch tab was used for every capture; the three default-blink duplicate tabs were left untouched.

## Test record

The scenario results below were exercised against the live Tinkercad simulation and checked in the Serial Monitor. Individual screenshots are linked above for the low/high threshold, hysteresis, manual override, AUTO return, fault hold and fault clear states.

| Scenario | Verified result |
|---|---|
| Synthetic DO at 3.15 mg/L | AUTO command ON |
| Synthetic DO at 7.65 mg/L | AUTO command OFF |
| Synthetic DO at 4.50 mg/L after the prior OFF state | Hysteresis retained OFF |
| Manual mode, rising to 7.65 mg/L | Manual override retained ON |
| Switch back to AUTO at 7.65 mg/L | Command OFF |
| Fault injected while ON | Fault asserted; changing readings ignored and prior ON command held |
| Fault cleared at 7.65 mg/L | AUTO resumed; command OFF |
| Final restored state | Potentiometer position 0.85 (~7.65 mg/L), AUTO, fault NO, command OFF; simulation running |

## Circuit integrity snapshot

- 7 devices
- 12 wire objects
- 7 electrical nets
- Collaboration operations pending: 0
- Editor collaboration connection: `ok`
- Circuit title confirmed in the editor: `PondIQ - Water Quality Response Logic Demo`
- Three other browser tabs for this design contained the default blink sketch; they were left untouched. The single canonical custom-sketch tab was the source for the checked-in sketch.

## Limits

This is a software logic simulation. The potentiometer is not a DO probe; its mapped mg/L values are synthetic. The LED only represents a command state; it is not an actuator and provides no equipment feedback. No bench calibration, field trial, aerator control, electrical safety, or biological outcome is validated by these captures.
