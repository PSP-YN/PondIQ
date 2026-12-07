# PondIQ — presentation pack

## What to open before presenting

- Main product overview: `http://127.0.0.1:8080/`
- Five-pond simulator: `http://127.0.0.1:8080/simulator/`
- Live ESP32-S3 hardware emulator: `http://127.0.0.1:8080/hardware/`
- Operations app: `http://127.0.0.1:8080/app/` (local seeded demo account: `operator`; public demo password: `pondiq123`)

Start the local pages and compiled-firmware simulation from the repository root:

```bash
./tools/start_hardware_lab.sh
```

The helper starts Espressif esp-emu v1.3.0, the loopback-only bridge and the local full-stack backend/frontend with a dedicated presentation SQLite database when needed. Confirm the hardware page says **Firmware live** before the judges arrive. If it says **Interactive preview**, it is not connected to compiled firmware. Check `/tmp/pondiq-esp-emulator.log` and `/tmp/pondiq-hardware-bridge.log`.

The local seeded demo account is public sample data, not a secret: use `operator` / `pondiq123` only against this loopback development instance. Do not use it on a public deployment. The local UI is configured to call the same-origin local API; deployed pages continue to use the hosted API.

## Four-minute demo script

### 0:00–0:35 — Problem

“Dissolved oxygen can fall quickly in aquaculture ponds. A number alone is not enough: operators need to know whether a reading is fresh and trustworthy, which pond needs attention first, who acknowledged the alert, what action was taken, and whether recovery was actually observed.”

### 0:35–1:10 — Product

“PondIQ is a dissolved-oxygen-first monitoring and operations platform. It validates telemetry quality and provenance, prioritises pond risk, records operator acknowledgement and corrective action, verifies recovery from subsequent readings, and preserves shift handover history. It is designed to work around existing equipment rather than lock a farm into one hardware vendor.”

### 1:10–2:10 — No-hardware pond simulation

1. Open the Pond Simulator and point out the five pond cards and the persistent **SIMULATION ONLY — NO HARDWARE CONNECTED** label.
2. Pause the simulation clock.
3. Select **Low DO event**. Explain the alert/risk transition and the illustrative ON threshold.
4. Select **Stale telemetry**. Point out that the last sensor value is frozen and marked stale even though the modelled water state continues to evolve.
5. Select **Aerator failure**. Show that a controller command can be ON while simulated aerator availability/effectiveness is false.
6. Select **Sensor drift**, then **Clear injected faults**. Explain the difference between reported sensor value and modelled water DO.
7. Export the incident evidence and mention that its SHA-256 digest is an unsigned checksum, not a digital signature.

### 2:10–3:15 — Compiled ESP32-S3 simulation

1. Open the Hardware Lab and confirm **Firmware live**.
2. Select **Low oxygen**. The virtual potentiometer moves to about 1.8 mg/L; the compiled firmware requests ON and the emulator observes the GPIO LED command.
3. Select **Inject sensor fault**. The firmware reports the fault and holds the previous command.
4. Clear the fault, then select **Recovery**. The virtual input moves to about 7.2 mg/L and the GPIO command LED turns OFF.
5. Optionally toggle MANUAL and return to AUTO.

Say explicitly: “This is compiled firmware running in Espressif's emulator. The potentiometer is a synthetic DO input and the LED is a GPIO command indicator. There is no physical probe, relay, motor or aerator connected.”

### 3:15–4:00 — Close

“PondIQ's differentiator is the operational chain from trustworthy observation to accountable human response and verified recovery—not just another sensor dashboard. This prototype demonstrates the software workflow and a reproducible embedded-control simulation. The next validation step is a supervised, read-only pilot with calibrated dissolved-oxygen probes before any physical actuation is considered.”

## Likely judge questions

**Is this real sensor data?** No. The five-pond simulator and ESP32 potentiometer input are synthetic. The UI and exported evidence label that provenance.

**Does it switch an actual aerator?** No. The firmware output is observed as an emulator LED/GPIO command. There is no relay or motor and no autonomous physical control is enabled for the product MVP.

**Why focus on dissolved oxygen?** DO is a time-sensitive operational signal. PondIQ makes freshness, plausibility, calibration status, provenance and operator response first-class instead of treating every numeric sample as equally trustworthy.

**How is it different from a generic IoT dashboard?** It records the full incident lifecycle: telemetry quality, risk, acknowledgement, corrective action, later valid recovery evidence, handover and audit events.

**Is the controller safe for production?** It is not certified or field-validated. The thresholds are illustrative; dwell timers, independent physical feedback, relay interlocks, calibrated probe integration and expert-approved species/life-stage profiles remain gates.

**Where is the AI?** Do not claim predictive AI. The current MVP uses deterministic, explainable rules and simulation models. The immediate priority is trustworthy measurement and operator workflow, not unsupported prediction claims.

## Five-minute preflight checklist

- [ ] Start `./tools/start_hardware_lab.sh` and verify **Firmware live**.
- [ ] Open the simulator and hardware lab in separate tabs before sharing the screen.
- [ ] Check low-oxygen ON, sensor-fault hold, and recovery OFF once.
- [ ] Return the hardware lab to AUTO, no fault, high-DO recovery input.
- [ ] Pause the pond simulator before guided scenarios.
- [ ] Keep the no-hardware / synthetic-data disclosures visible.
- [ ] Do not depend on a hosted production deployment for features that exist only on this unmerged branch.
- [ ] Do not show private credentials, `.env` files, API keys or test account passwords.

## Engineering status and limits

- Both PlatformIO firmware profiles compile: `esp32dev` and `esp32s3_emu`.
- The live browser-to-bridge-to-emulator workflow has been exercised for low DO, fault injection/clear, AUTO/MANUAL and recovery.
- The no-hardware browser simulator and backend workflow have automated regression coverage.
- The hardware simulator is a software emulator, not physical hardware validation.
- MFA seed-encryption primitives and persistence schema exist, but MFA enrollment, login challenge, recovery consumption and UI are not enabled.
- No pond field trial, calibrated probe accuracy study, physical aerator safety validation or production readiness claim is made.
