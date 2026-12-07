# PondIQ no-hardware MVP demo runbook

**Demo boundary:** This is a software-only prototype. All browser readings are synthetic, all controller outputs are simulated, and no physical sensor, ESP32 board, relay, motor, or aerator is required or controlled.

## Demo setup

1. Open the published project and select **Simulator**, or serve the repository's `docs/` folder using the developer guide.
2. Use the browser simulator in standalone mode. Backend persistence is optional for the first walkthrough.
3. Keep the simulation paused while explaining a scenario so values remain stable.
4. Select one pond card. The guided scenario buttons operate on the currently selected pond.
5. If demonstrating persisted workflows, start the local backend, sign in with a locally configured demo account, and explicitly enable telemetry streaming. Do not place credentials in slides or recordings.

## Repeatable walkthrough (about 5 minutes)

| Step | Action | Expected software behavior | What to explain |
|---|---|---|---|
| 1. Fleet overview | Open the simulator and inspect all pond cards | Synthetic pond states and risk indicators are visible | This is generated demo data, not live hatchery telemetry |
| 2. Low oxygen | Select a pond; choose **Low DO event** | Selected pond is set to 3.20 mg/L; configured hysteresis logic evaluates the simulated command | The threshold is an illustrative default, not an aquaculture prescription |
| 3. Boundary behavior | Choose **Threshold boundary** | Reading is set to 4.00 mg/L; hysteresis retains the prior simulated command at the ON boundary | Hysteresis avoids rapid command toggling around a threshold |
| 4. Sensor fault | Choose **Sensor failure** | Fault flag is raised; invalid sensing is surfaced and the fault-hold rule is exercised | Fault handling is simulated; holding the previous command is not claimed as a universally safe physical response |
| 5. Recovery | Choose **Sensor recovery** | Fault is cleared and a 4.40 mg/L synthetic reading is applied | Recovery re-enters normal validation and control evaluation |
| 6. High oxygen | Choose **High DO recovery** | Reading is set to 6.00 mg/L and the configured OFF threshold is evaluated | This demonstrates the opposite side of the hysteresis band |
| 7. Operational workflow | Open the operations app; inspect alerts, acknowledge an alert, verify recovery, and review audit history | Actions are permission-checked and recorded when backend persistence is enabled | The audit trail records software actions; it is not an independently certified immutable ledger |
| 8. Overfeeding load | Choose **Overfeeding load** and advance the model | Synthetic organic-load index increases respiration demand and decays over simulated time | This is a tunable teaching coefficient, not a validated feed-to-oxygen model |
| 9. Aerator failure | Choose **Aerator failure** | Controller command can be ON while simulated aerator availability is false and oxygen transfer remains zero | A command is not proof of equipment response |
| 10. Stale telemetry | Choose **Stale telemetry** | Frozen last sample is marked 600 seconds old and rejected by the 180-second freshness rule | Freshness is distinct from plausible numeric value |
| 11. Sensor drift | Choose **Sensor drift** | Reported DO differs from modelled water DO by an injected +2.00 mg/L bias | The bias is a test fault, not a calibrated drift prediction |
| 12. Clear injected faults | Choose **Clear injected faults** | Stale age, bias, feed-load injection and simulated aerator outage are cleared | Reset conditions before the next scenario |

## Virtual controller verification boundary

The browser and Python controller use the same demonstration hysteresis defaults:

- DO below 4.0 mg/L requests simulated ON.
- DO exactly 4.0 mg/L through exactly 5.2 mg/L holds the previous simulated command.
- DO above 5.2 mg/L requests simulated OFF.
- A stale sample older than 180 seconds, invalid reading, or invalid threshold profile activates the software interlock and holds the previous AUTO command.
- The simulated aerator contributes oxygen to the model only when both the command is ON and the simulated availability flag is true.

The browser tests exercise both sides of the hysteresis band, inclusive boundaries, stale-age boundary (180 seconds accepted; 181 seconds stale), invalid threshold ordering, and the distinction between command and simulated equipment availability. These are deterministic software tests, not a safety certification or proof that holding a previous command is safe for a physical installation.

No minimum ON/OFF dwell timer, physical feedback loop, relay interlock, or independently validated aquaculture control profile is implemented in this MVP. Do not infer those capabilities from the hysteresis demonstration.

## Deterministic simulation and endurance evidence

- One model tick represents five simulated minutes. A 24-hour run is 288 deterministic ticks; at 1x/5x/15x, the selected speed changes the number of five-minute substeps per browser timer callback, not the model equations.
- The browser regression suite runs a full simulated day twice from the same initial fixtures and compares the resulting pond state/decision summary. This verifies repeatability for the current deterministic model; it is not a stochastic or field-calibrated forecast.
- The endurance check verifies finite values, modelled DO bounds (1.2–8.6 mg/L), bounded in-memory history (28 samples), bounded event logs (30 entries), and completion within a generous local-browser test budget.
- Repeated stale-fault injection and repeated fault clearing are checked for idempotent resulting telemetry state. Backend API tests separately cover duplicate device-sequence delivery, stale-data persistence, alert acknowledgement, recovery verification, and handover audit ordering.
- The browser model currently contains no random-number generator, so a random seed is not applicable. Reproducibility is obtained from fixed initial fixtures, fixed inputs, and explicit simulation ticks.

These are software regression and local-browser endurance checks. They do not establish long-duration reliability in a deployed browser, biological accuracy, sensor accuracy, or hatchery outcomes.

## Optional backend persistence demonstration

1. Follow [Developer and deployment guide](../guides/developer-and-deployment.md) to start the local backend.
2. Sign in using a local test account. The simulator must not auto-authenticate.
3. Enable **Stream to SQLite Backend** only after sign-in and review the simulator's authentication status.
4. Apply one guided scenario and inspect the corresponding persisted reading/alert in the operations app.
5. Sign out and confirm that streaming is no longer enabled.

Do not use a public seeded demo password for a deployed environment. Production startup disables demo seeding; bootstrap a separate administrator for any private deployment.

## Optional Wokwi virtual circuit

The Wokwi circuit is an optional visual teaching aid, not a requirement for the MVP. Follow [Wokwi README](../../wokwi/README.md). The potentiometer is a synthetic dissolved-oxygen input and the LED is only a simulated command indicator. Wokwi does not validate real probe calibration, electrical isolation, motor switching, relay feedback, or aerator operation.


## One-hour presentation: live hardware-emulator setup

This is a local software simulation of compiled ESP32-S3 firmware. It is not a physical probe or aerator installation.

1. From the repository root, run `./tools/start_hardware_lab.sh`.
2. Open `http://127.0.0.1:8080/hardware/` on the same laptop. The helper starts the pinned Espressif emulator, the loopback-only HTTP bridge, and a local documentation server if they are not already running.
3. Wait for the connection pill to show **Firmware live**. If it shows **Interactive preview**, do not describe the page as live firmware; inspect `/tmp/pondiq-esp-emulator.log` and `/tmp/pondiq-hardware-bridge.log`.
4. Select **Low oxygen**. The potentiometer model moves to 20% (about 1.8 mg/L) and the compiled firmware should turn the green command LED ON.
5. Select **Sensor fault**. The firmware reports the fault and holds its previous command. Clear the fault before continuing.
6. Select **Recovery**. The input moves to 80% (about 7.2 mg/L) and the firmware should turn the command LED OFF.
7. Toggle AUTO/MANUAL once if time permits, then return to AUTO.
8. Explain that the LED is an observed emulator output for a GPIO command only. No physical relay, motor, mains circuit, probe calibration or pond response is tested.

The bridge is bound to `127.0.0.1` and permits only the local documentation origins. Do not expose it on a LAN or public interface.

## MVP acceptance checklist

- [ ] Landing page links to the simulator and operations app.
- [ ] Simulator visibly states **SIMULATION ONLY — NO HARDWARE CONNECTED**.
- [ ] Fleet cards render and pond selection works.
- [ ] All guided presets run without JavaScript errors, including overfeeding, aerator failure, stale telemetry and sensor drift.
- [ ] Stale telemetry freezes the last reported sample while modelled water conditions continue to evolve.
- [ ] Aerator command and simulated equipment availability/effectiveness are shown separately.
- [ ] The boundary preset demonstrates the documented hysteresis behavior.
- [ ] Sensor fault and recovery states are visibly distinguishable.
- [ ] The simulated output is labelled as a command/indicator, never confirmed physical feedback.
- [ ] Sign-in is explicit; no automatic demo login occurs.
- [ ] Backend streaming is opt-in and stops after sign-out.
- [ ] With backend enabled, alert acknowledgement, recovery verification, handover, and audit views work for the permitted role.
- [ ] Mobile layout remains usable at narrow viewport widths.
- [ ] No demo screen or pitch material describes synthetic values as field measurements or claims measured survival, energy, yield, or cost improvements.

## Claims to avoid

Do not claim that PondIQ has a calibrated dissolved-oxygen sensor, real-time field telemetry, autonomous physical aerator control, predictive AI, verified energy savings, improved survival rates, completed hatchery pilots, or commercial production readiness. Those require separate evidence and are outside this no-hardware MVP.
