# TATVA – National Hackathon 2026 Submission

## Project
**PondIQ — Aquaculture Operations & Response Assurance**

**Category:** Software Development · Open Problem Statement · Individual

- **Official event:** https://unstop.com/p/tatva-hackathon-2026-devharbour-1787978
- **Live demo:** https://pondiq.vercel.app (PondIQ primary deployment)
- **Simulator:** https://pondiq.vercel.app/simulator/
- **Protected operations app (account required):** https://pondiq.vercel.app/app/
- **Source code (pre-existing PondIQ codebase):** https://github.com/PSP-YN/PondIQ-TATVA-2026
- **Pitch deck:** [17-slide PowerPoint](../demo/PondIQ-Mysuru-Hackathon-Pitch.pptx) · [PDF](../demo/PondIQ-Mysuru-Hackathon-Pitch.pdf)
- **Judge pitch:** [60-second walkthrough script](../demo/tatva-judge-pitch.md)
- **Speaker notes:** [Slide-by-slide pitch notes](../demo/PondIQ-Mysuru-Pitch-Speaker-Notes.md)
- **Demo screenshots:** [Simulator](../demo/presentation-assets/simulator-pondiq.png) · [Hardware lab](../demo/presentation-assets/hardware-pondiq.png)
- **API readiness:** https://pondiq-api-gg5w.onrender.com/api/health/ready

## Submission description

PondIQ is a software operations layer for freshwater aquaculture teams. It explores how to connect water-quality observation validation with pond prioritisation, human acknowledgement, response records, recovery verification and shift handover. Its deterministic control logic distinguishes low readings from stale or invalid measurements. The backend implements a canonical sensor-observation contract and one read-only YSI ODO/T RTU gateway profile; integrations with additional commercial vendors are not yet validated. The browser simulator demonstrates five synthetic ponds and repeatable low-oxygen, stale-telemetry, sensor-failure, drift and equipment-unavailable scenarios. A versioned JSON export packages the selected synthetic scenario, thresholds, quality flags, decision reason and event trace with an unsigned SHA-256 checksum. The checksum is not a digital signature or proof of origin. No physical probe or aerator is connected, and no field outcomes or savings are claimed.

**Development tools:** Python, FastAPI, SQLite/PostgreSQL, Redis, HTML/CSS/JavaScript, ESP32/Wokwi, Playwright, Git/GitHub, Vercel and Render. The controller is deterministic and rule-based; PondIQ does not claim to use an AI/ML prediction model. ChatGPT was used for planning, code assistance and documentation; implementation and test results were checked locally.

## Open problem statement

**Problem hypothesis to validate:** freshwater hatchery teams may receive water-quality observations and alerts through separate devices, dashboards or informal shift communication. A low dissolved-oxygen (DO) reading is not, by itself, a completed response. The team needs to establish whether a measurement is valid and fresh, which pond needs attention first, who owns the incident, what response was recorded, whether recovery was verified, and what the next shift must know. This workflow hypothesis has not yet been validated through completed farm-operator interviews.

**Problem:** How might we make pond oxygen-risk monitoring explainable and operationally accountable without requiring a proprietary sensor ecosystem or unsafe autonomous equipment control?

## Proposed solution

PondIQ is designed as a vendor-neutral-in-design software layer that connects water-quality observations to a traceable pond-response workflow:

**Observe → Validate → Prioritise → Acknowledge → Respond → Verify → Handover**

The first release is dissolved-oxygen-first. It combines a multi-pond simulator, deterministic hysteresis and fault-interlock logic, a role-based operations application, an API/persistence layer, and an optional ESP32/Wokwi proof-of-concept. The system makes data provenance and equipment-feedback limits visible instead of presenting simulated or commanded states as verified physical outcomes. The canonical ingestion contract is vendor-neutral in design, but the current concrete hardware profile is YSI ODO/T RTU; cross-vendor compatibility remains future work.

## What is implemented

1. **Multi-pond monitoring:** five simulated ponds with DO, temperature, pH, TDS/EC, time-of-day and environmental context.
2. **Measurement-quality handling:** validity, stale telemetry, sensor-fault and injected-drift states are distinguished from low oxygen.
3. **Explainable control logic:** configurable lower/upper hysteresis thresholds; fault and stale-data interlocks; risk classification separate from control decisions.
4. **Operational workflow:** role-based access, pond priority queue, alert acknowledgement, response records, recovery verification, shift handover and audit history.
5. **Device and calibration records:** registered device identity, device-scoped credentials, calibration metadata and explicit unverified status.
6. **Evidence export (TATVA-specific improvement, 6 Dec 2026):** download a versioned JSON incident bundle for the selected simulator pond. It contains synthetic-data provenance, scenario, thresholds, modelled and reported DO, quality flags, decision reason, recent samples, event trace, fleet snapshot and an optional SHA-256 checksum. The checksum is unsigned and does not establish authenticity or immutability.
7. **Hardware demonstration:** compiled ESP32-S3 firmware is exercised through Wokwi / Espressif emulation. A separate Arduino Uno R3 Tinkercad starter sketch and wiring reference are supplied, and a user-supplied Tinkercad project URL is available, but its editor contents and simulation are not yet verified. Neither simulation has a physical DO probe, relay, motor or aerator connected. See [Tinkercad build guide](../../hardware/tinkercad/README.md) and [wiring reference](../hardware/pondiq-tinkercad-wiring.svg).

## Technical implementation

- **Frontend:** semantic HTML, CSS and browser JavaScript; responsive multi-pond simulator and operations interface.
- **Backend:** Python HTTP development server and FastAPI/Uvicorn ASGI service.
- **Persistence:** SQLite for local development; PostgreSQL for hosted evaluation; Redis-backed login throttling.
- **Security controls:** role-based access, tenant/farm scoping, hashed sessions and device credentials, request-size limits, rate limiting, audit events and security headers.
- **Edge proof-of-concept:** ESP32 firmware with a virtual Wokwi circuit.

## Market context and competitive position

NABARD's Mysuru District Potential Linked Credit Plan 2026–27 reports 229 fish ponds across 77 hectares, 7,047 fisheries families, 2 fish-seed hatchery units, 3 fish-seed production farms and 6 fish-rearing centres. These figures establish local fisheries context; they do not establish PondIQ's addressable market or willingness to pay.

Existing products already provide DO sensing, pond dashboards, alerting and automated aeration. AIOTA, BudMore and Eruvaka are examples. PondIQ should therefore be evaluated as an operational workflow layer around existing equipment, not as a novel DO monitor. Its canonical observation contract and one read-only YSI ODO/T RTU gateway profile are implemented; multi-vendor interoperability is not yet proven.

Desk research, competitor links, feasibility risks and threshold references: [Competitive and feasibility research](COMPETITIVE-RESEARCH.md).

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

- Separates measurement validity, biological risk, controller command, and physical equipment feedback.
- Uses explicit stale-data and sensor-fault interlocks rather than assuming every number is trustworthy.
- Treats an oxygen alert as the start of a traceable response workflow, not the end of the workflow.
- Focuses on the response workflow around existing probes/controllers rather than claiming to replace their sensing or automation.
- Adds a portable, inspectable synthetic incident bundle. This is an engineering convenience, not a proven market moat.

## Demonstration path

1. Open the simulator and select **P-03**.
2. Choose **Low DO event** to apply a repeatable 3.20 mg/L synthetic condition.
3. Inspect the risk band, hysteresis marker, controller decision reason and event trace.
4. Choose **Sensor failure** or **Stale telemetry** to see measurement-quality interlocks.
5. Choose **Sensor recovery** and then **High DO recovery** to inspect recovery behavior.
6. Select **Download incident evidence (JSON)** and inspect the exported bundle, including its provenance and digest metadata.
7. The Operations App is a protected application and requires an assigned account. The hosted judge walkthrough does not provide public demo credentials; local demo credentials must not be used against the hosted service. Review the implemented operations workflow in the source and automated tests if no account has been provisioned.

## Verification and evidence boundaries

- The project includes automated tests for controller thresholds, fault interlocks, API workflows, tenant boundaries, authentication, telemetry provenance, database migrations and frontend contracts.
- Hosted frontend routes and media return HTTP 200; API readiness returns HTTP 200. The hosted API CORS allowlist explicitly includes the TATVA frontend origin, and the Operations App now reports “API Ready · Sign in”.
- Local automated test suite: 173 tests ran; 168 passed and 5 optional PostgreSQL/Redis integration tests were skipped because those test services were not configured in the local run. Browser JavaScript syntax check passed, and the ESP32-S3 PlatformIO firmware build passed.
- Simulator readings, scenario inputs, controller outputs and Wokwi GPIO/LED states are synthetic. They are not real probe readings or physical aerator feedback.
- The prototype has not established field sensor accuracy, mortality reduction, energy savings, commercial adoption, willingness to pay, or a production SLA. The operator workflow is a problem hypothesis, not a completed field-discovery finding.
- The illustrative 4.0/5.2 mg/L control thresholds require site-specific validation. Production actuation is disabled by default. This project must not be connected to live aeration equipment.

## Existing-work disclosure

PondIQ is the product name used for this submission. The project includes software and engineering work developed before TATVA; the team discloses that prior work and separately describes the event-specific improvements. The TATVA Unstop listing text supplied for this entry explicitly permits pre-built projects when prior work is disclosed and meaningful improvements are demonstrated. Existing work includes the simulator, operations application, API, persistence layer, security controls, control logic, YSI gateway prototype and ESP32/Wokwi proof-of-concept. The TATVA-specific changes are the versioned simulator incident export, a recomputable unsigned checksum, explicit synthetic-data boundaries, deterministic guided-scenario recovery fixes with regression tests, and judge-facing competitive/feasibility research. The entry does not claim the entire platform was created during this event.

**Eligibility evidence:** the expanded TATVA Unstop listing explicitly states: “Pre-built projects are allowed, provided participants disclose existing work and demonstrate meaningful improvements or additions.” A screenshot of the expanded event-specific rule is preserved at [TATVA Unstop eligibility evidence](tatva-unstop-page-expanded.png). The organiser homepage's embedded general terms contain a broad originality clause with an exception where event-specific guidelines state otherwise; the TATVA-specific listing is the relevant exception. If the organiser interprets the rules differently, request written clarification before final adjudication.

## Future work

Bench validation with a selected dissolved-oxygen probe and calibrated reference; supervised read-only field pilot; longer-term sensor drift/freshness analysis; operator usability evaluation; backup/restore drills and independent security review. Autonomous aerator actuation remains outside this submission's demonstrated scope.
