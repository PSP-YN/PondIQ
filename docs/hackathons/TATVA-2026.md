# TATVA – National Hackathon 2026 Submission

## Project
**PondIQ — Explainable Pond Oxygen Risk & Response Evidence Platform**

**Category:** Software Development · Open Problem Statement · Individual

**Live demo:** https://pondiq-tatva-2026.vercel.app  
**Simulator:** https://pondiq-tatva-2026.vercel.app/simulator/  
**Operations workflow:** https://pondiq-tatva-2026.vercel.app/app/  
**Source code:** https://github.com/PSP-YN/PondIQ-TATVA-2026  
**Demo video:** [Silent 35-second simulator walkthrough](../demo/pondiq-tatva-demo.mp4)  **Demo screenshot:** [Simulator capture](../demo/pondiq-tatva-simulator.png)  **API readiness:** https://pondiq-api-gg5w.onrender.com/api/health/ready

## Submission description

PondIQ helps freshwater hatcheries move from isolated water-quality alerts to an explainable, accountable response process. It validates dissolved-oxygen observations for freshness and sensor faults, prioritises ponds by risk, and records acknowledgement, response, recovery verification and shift handover. A deterministic hysteresis controller makes each decision inspectable, while tenant-scoped roles, device identity and audit history support operational traceability. The browser simulator includes repeatable low-oxygen, stale-telemetry, sensor-failure, drift and equipment-unavailable scenarios. A TATVA-specific evidence export packages the selected scenario, synthetic-data provenance, thresholds, validation flags, decision reason, recent samples and event trace into versioned JSON with an optional SHA-256 digest. The platform is vendor-neutral and can be demonstrated without physical hardware. All simulator readings and outputs are clearly labelled synthetic; live actuation is disabled by default.

**Development tools:** Python, FastAPI, SQLite/PostgreSQL, Redis, HTML/CSS/JavaScript, ESP32/Wokwi, Playwright, Git/GitHub, Vercel and Render. ChatGPT was used for planning, code assistance and documentation; implementation and test results were checked locally.

## Open problem statement

Small and mid-sized freshwater hatcheries often operate with fragmented water-quality observations, informal alerts, and paper or chat-based shift communication. A low dissolved-oxygen (DO) reading is not, by itself, a completed response. Operators need to know whether a measurement is valid and fresh, which pond needs attention first, who acknowledged the incident, what response was recorded, whether recovery was verified, and what the next shift must know.

**Problem:** How might we make pond oxygen-risk monitoring explainable and operationally accountable without requiring a proprietary sensor ecosystem or unsafe autonomous equipment control?

## Proposed solution

PondIQ is a vendor-neutral software platform that connects water-quality observations to a traceable pond-response workflow:

**Observe → Validate → Prioritise → Acknowledge → Respond → Verify → Handover**

The first release is dissolved-oxygen-first. It combines a multi-pond simulator, deterministic hysteresis and fault-interlock logic, a role-based operations application, an API/persistence layer, and an optional ESP32/Wokwi proof-of-concept. The system makes data provenance and equipment-feedback limits visible instead of presenting simulated or commanded states as verified physical outcomes.

## What is implemented

1. **Multi-pond monitoring:** five simulated ponds with DO, temperature, pH, TDS/EC, time-of-day and environmental context.
2. **Measurement-quality handling:** validity, stale telemetry, sensor-fault and injected-drift states are distinguished from low oxygen.
3. **Explainable control logic:** configurable lower/upper hysteresis thresholds; fault and stale-data interlocks; risk classification separate from control decisions.
4. **Operational workflow:** role-based access, pond priority queue, alert acknowledgement, response records, recovery verification, shift handover and audit history.
5. **Device and calibration records:** registered device identity, device-scoped credentials, calibration metadata and explicit unverified status.
6. **Evidence export (TATVA-specific improvement, 6 Dec 2026):** download a versioned JSON incident evidence bundle for the selected simulator pond. It contains synthetic-data provenance, scenario, thresholds, modelled and reported DO, quality flags, decision reason, recent samples, event trace, fleet snapshot and a SHA-256 digest where the browser supports Web Crypto.
7. **Hardware demonstration:** ESP32 firmware and Wokwi circuit are optional simulation artefacts; no physical aerator is connected.

## Technical implementation

- **Frontend:** semantic HTML, CSS and browser JavaScript; responsive multi-pond simulator and operations interface.
- **Backend:** Python HTTP development server and FastAPI/Uvicorn ASGI service.
- **Persistence:** SQLite for local development; PostgreSQL for hosted evaluation; Redis-backed login throttling.
- **Security controls:** role-based access, tenant/farm scoping, hashed sessions and device credentials, request-size limits, rate limiting, audit events and security headers.
- **Edge proof-of-concept:** ESP32 firmware with a virtual Wokwi circuit.

## Architecture

```text
Synthetic simulator / authorised sensor gateway
                 |
                 v
     Observation + provenance contract
                 |
                 v
     Validation and freshness checks
                 |
                 v
  Risk classification + hysteresis logic
                 |
                 v
  Alert / acknowledgement / response record
                 |
                 v
     Recovery verification + handover
                 |
                 v
       Auditable operations history

Simulator state ----------------> Incident evidence JSON export
                                  (versioned + SHA-256 when available)
```

## Innovation and differentiation

- Treats an oxygen alert as the start of an accountable response, not the end of the workflow.
- Separates measurement validity, biological risk, controller command, and physical equipment feedback.
- Uses explicit stale-data and sensor-fault interlocks rather than assuming every number is trustworthy.
- Keeps the monitoring layer vendor-neutral and the software demonstration independent of physical hardware.
- Adds a portable, inspectable incident evidence bundle so a reviewer can reproduce and examine the exact simulated decision inputs and trace.

## Demonstration path

1. Open the simulator and select **P-03**.
2. Choose **Low DO event** to apply a repeatable 3.20 mg/L synthetic condition.
3. Inspect the risk band, hysteresis marker, controller decision reason and event trace.
4. Choose **Sensor failure** or **Stale telemetry** to see measurement-quality interlocks.
5. Choose **Sensor recovery** and then **High DO recovery** to inspect recovery behavior.
6. Select **Download incident evidence (JSON)** and inspect the exported bundle, including its provenance and digest metadata.
7. Open the Operations App to review acknowledgement, response, recovery-verification, handover and audit workflows. Demo credentials are documented in the repository README and are for local demonstration only.

## Verification and evidence boundaries

- The project includes automated tests for controller thresholds, fault interlocks, API workflows, tenant boundaries, authentication, telemetry provenance, database migrations and frontend contracts.
- Hosted frontend and API readiness endpoints are checked independently before submission.
- Simulator readings, scenario inputs, controller outputs and Wokwi GPIO/LED states are synthetic. They are not real probe readings or physical aerator feedback.
- The prototype has not established field sensor accuracy, mortality reduction, energy savings, commercial adoption or a production SLA.
- The illustrative 4.0/5.2 mg/L control thresholds require site-specific validation. Production actuation is disabled by default. This project must not be connected to live aeration equipment.

## Existing-work disclosure

PondIQ is a pre-existing engineering prototype developed before TATVA. The organiser's rules permit pre-built projects when existing work is disclosed and meaningful additions are demonstrated. For this TATVA entry, the simulator now includes a versioned incident-evidence export with provenance, validation details, decision trace and optional SHA-256 integrity metadata. The entry does not claim the entire platform was created during this event.

## Future work

Bench validation with a selected dissolved-oxygen probe and calibrated reference; supervised read-only field pilot; longer-term sensor drift/freshness analysis; operator usability evaluation; backup/restore drills and independent security review. Autonomous aerator actuation remains outside this submission's demonstrated scope.
