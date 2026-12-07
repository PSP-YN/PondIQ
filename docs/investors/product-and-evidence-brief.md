# PondIQ — Product and evidence brief

**Product identity:** PondIQ. This brief distinguishes pre-existing engineering work, event-specific improvements, synthetic demonstrations and unverified future claims.

**Positioning hypothesis:** A vendor-neutral-in-design operations layer for freshwater hatcheries, connecting water-quality observation quality to accountable human response. The current hardware path includes one read-only YSI ODO/T RTU profile; multi-vendor compatibility is not proven.

**Stage:** Engineering prototype / hackathon demonstration. No commercial traction or field outcomes are asserted in this brief.

## 1. The problem hypothesis

Freshwater hatcheries and fish farms manage multiple ponds, water-quality checks, aeration equipment, maintenance, and shift handovers. The operational hypothesis is that fragmented readings and informal response records make it difficult to answer four questions reliably:

1. Which pond needs attention first?
2. Is the reading trustworthy and current?
3. Who acknowledged the issue, and what action was taken?
4. Did the equipment and water condition recover?

This is a hypothesis to validate with hatchery owners, managers, operators, and technicians. Do not present it as a quantified industry-wide finding until interviews and baseline observations support it.

## 2. The product

PondIQ is designed around a traceable workflow:

**Observe → Validate → Prioritise → Acknowledge → Respond → Verify → Handover**

Core product modules:
- Multi-pond overview with risk-prioritised work queue.
- Water-quality observation history and source/freshness metadata.
- Alert acknowledgement and recovery workflow.
- Pond, device, calibration, and seed-batch context.
- Farm membership and farm-specific role permissions.
- Device credential issuance, rotation, and revocation.
- Shift handover and audit history.
- Simulator for demonstration, training, and fault-scenario testing.
- ESP32 bench proof-of-concept for illustrating edge control logic.

## 3. What is actually demonstrated

| Capability | Current evidence and boundary |
|---|---|
| Public frontend | Static HTML/CSS/JavaScript on Vercel; landing page, simulator and protected operations app |
| Operations UI | Role-based browser application; hosted API connectivity is configured, but protected operations require an assigned account |
| Backend | FastAPI/Uvicorn ASGI service; standard-library HTTP server retained for local development |
| Persistence | SQLite for local development; PostgreSQL for hosted evaluation; Redis-backed login throttling |
| Authentication and authorisation | Salted PBKDF2 password hashes, expiring/revocable sessions, farm-scoped role checks and device-scoped credentials |
| Abuse and request controls | Redis sliding-window login limiter, request-size limits, explicit CORS origins and baseline security headers |
| Device credentials | High-entropy keys stored as SHA-256 verifiers; issuance-once, rotation and revocation flows |
| Control logic | Deterministic hysteresis validation and sensor-fault/stale-data interlocks in software; no live aerator actuation |
| Browser simulator | Five fictional ponds, repeatable synthetic scenarios, quality/freshness interlocks and evidence export |
| Incident evidence | Versioned JSON with synthetic provenance and an unsigned, recomputable SHA-256 checksum; not a signature or immutable ledger |
| Sensor integration | Canonical observation contract, generic decoded-Modbus normalizer and one read-only YSI ODO/T RTU profile; no physical probe test |
| ESP32/Wokwi | Potentiometer input and LED command indicator; no calibrated DO probe or real aerator |
| Automated tests | Python/API/security/browser tests, JavaScript syntax checks and firmware build; see the current TATVA submission brief for the latest run |

The hosted operations API is reachable from the TATVA frontend after adding its exact origin to the CORS allowlist. This does not provide a public judge account; protected workflows remain login-gated.

## 4. What has not been proven

- No real hatchery pilot or independently measured field data.
- No installed or calibrated dissolved-oxygen probe in the current demonstration.
- No physical aerator actuation, independent relay feedback, or certified safety system. Software commands are explicitly labelled `UNVERIFIED`.
- No measured electricity savings, stock survival improvement, mortality reduction, or labour savings.
- No validated predictive model or production AI capability; the current controller is deterministic and rule-based.
- No paying customers, signed contracts, recurring revenue, or customer retention evidence.
- No audited enterprise-grade multi-tenant security posture.

These are validation milestones, not features to imply in a pitch.

## 5. Differentiation hypothesis

PondIQ should not claim that it invented dissolved-oxygen sensing, pond dashboards, alerting or automatic aeration. AIOTA, BudMore and Eruvaka publicly describe products in these categories, and some also describe pond/alert-management workflows. The differentiation hypothesis to test is a vendor-neutral-in-design operations layer that makes observation quality, incident acknowledgement, response, recovery verification and shift handovers traceable across compatible equipment. Only one concrete YSI ODO/T RTU gateway profile is implemented; integrations with additional commercial vendors are unvalidated. See docs/hackathons/COMPETITIVE-RESEARCH.md for sourced desk research.

The hypothesis succeeds only if farms confirm that this workflow solves a costly problem better than their current vendor application, paper log, messaging group, or spreadsheet.

## 6. Judge demonstration script

1. Open the landing page and explain the problem hypothesis in one minute.
2. Open the simulator and explicitly label the values as synthetic.
3. Trigger a low-oxygen scenario and show risk prioritisation.
4. Inject a sensor fault and explain why data quality must be checked before automated control.
5. Export the synthetic incident JSON and explain that its SHA-256 value is an unsigned checksum, not a signature.
6. The hosted Operations App is protected and requires an assigned account; do not present local demo credentials as hosted credentials. If an account is not provisioned for the judge, use the public simulator and source/tests as the evaluation path.
7. Show the ESP32/Wokwi proof-of-concept only if time permits; state clearly that the potentiometer simulates the sensor and the LED represents a command.
8. Close with the read-only pilot plan and evidence required before any live actuation.

Never stage synthetic values as a live farm dashboard.

## 7. Investor questions and credible answers

**Why now?** The product hypothesis is that affordable sensing and connected operations can make monitoring and response more traceable. Validate demand and deployment economics before claiming a market inflection.

**Why will customers pay?** Not yet established. Interview buyers, quantify current operating costs, and test paid pilots or letters of intent.

**Why not buy a sensor vendor's kit?** Existing vendor products already provide sensing and automation, and some include pond and alert workflows. PondIQ proposes a workflow layer around compatible existing equipment; customer demand and cross-vendor integration must be demonstrated before this is a reason to buy.

**What is the moat?** No defensible moat has been proven. Potential defensibility could come from trusted integrations, deployment know-how, workflow adoption, longitudinal operational data with consent, and validated reliability—not generic AI claims.

**What is the biggest risk?** Incorrect or stale sensor data combined with unsafe actuation. The staged plan begins with read-only observation and requires independent physical feedback and qualified safety review before control.

**What would funding unlock?** A tightly scoped discovery and supervised pilot: customer research, approved probe integration, reference measurements, security review, deployment reliability, and evidence collection. Funding should be tied to milestones, not a premature scale-up.

## 8. Evidence room checklist

Before an investor or judging meeting, assemble:
- A reproducible demo and a clean demo environment.
- Architecture and threat-model diagrams.
- Test report and CI links.
- Hardware bill of materials and interface documentation.
- Interview notes with consent and anonymised customer details.
- Pilot protocol, baseline method, and scorecard.
- Competitor comparison based on current product documentation.
- Pricing experiments and buyer feedback.
- Financial model with explicit assumptions and scenario ranges.
- IP ownership, open-source licence, third-party dependency, and data-rights review.

## 9. One-sentence pitch

PondIQ is prototyping a vendor-neutral-in-design operations layer that helps freshwater hatcheries turn water-quality observations into prioritised, accountable responses—starting with read-only monitoring, one YSI gateway profile and explicit evidence boundaries before any automation.
