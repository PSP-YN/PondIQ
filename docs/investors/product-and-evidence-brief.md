# PondIQ — Product and evidence brief

**Positioning:** A vendor-neutral operations and verification layer for freshwater hatcheries, connecting water-quality observations to accountable human response.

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

| Capability | Evidence boundary |
|---|---|
| Web landing page | Static website hosted with GitHub Pages |
| Operations UI | Browser application using the Python backend |
| Backend persistence | Python HTTP/JSON server with SQLite |
| Authentication | Password hashing, expiring/revocable sessions, permission checks |
| Farm access | Membership-based role model and scoped access foundations |
| Login abuse protection | Process-local sliding-window limiter; not distributed |
| Device credentials | High-entropy keys stored as SHA-256 verifiers; rotation/revocation |
| Control logic | Deterministic hysteresis validation and fault handling in software |
| Browser simulator | Synthetic pond readings and simulated actions |
| ESP32 prototype | Potentiometer input and LED indicator; no calibrated DO probe or real aerator |
| CI | Python tests, JavaScript syntax checks, firmware build |

The engineering branch CI run #178 passed the Python tests, three JavaScript syntax checks, and ESP32 firmware build. The deployment job was skipped because the branch is not the production branch.

## 4. What has not been proven

- No real hatchery pilot or independently measured field data.
- No installed or calibrated dissolved-oxygen probe in the current demonstration.
- No physical aerator actuation, independent relay feedback, or certified safety system. Software commands are explicitly labelled `UNVERIFIED`.
- No measured electricity savings, stock survival improvement, mortality reduction, or labour savings.
- No validated predictive model or production AI capability.
- No paying customers, signed contracts, recurring revenue, or customer retention evidence.
- No audited enterprise-grade multi-tenant security posture.

These are validation milestones, not features to imply in a pitch.

## 5. Differentiation hypothesis

PondIQ should not claim that it invented dissolved-oxygen sensing or automatic aeration. Existing vendors already sell aquaculture monitoring and control products. The proposed differentiation to test is a vendor-neutral operations layer that makes incidents, acknowledgements, device health, calibration, physical feedback, and shift handovers auditable across compatible equipment.

The hypothesis succeeds only if farms confirm that this workflow solves a costly problem better than their current vendor application, paper log, messaging group, or spreadsheet.

## 6. Judge demonstration script

1. Open the landing page and explain the problem hypothesis in one minute.
2. Open the simulator and explicitly label the values as synthetic.
3. Trigger a low-oxygen scenario and show risk prioritisation.
4. Inject a sensor fault and explain why data quality must be checked before automated control.
5. Open the operations app and sign in using a local demo account.
6. Show alert acknowledgement, audit trace, device management, and farm-specific role controls.
7. Show the ESP32/Wokwi proof-of-concept and state clearly that the potentiometer simulates the sensor and the LED represents a command.
8. Close with the pilot plan and the exact evidence required before live actuation.

Never stage synthetic values as a live farm dashboard.

## 7. Investor questions and credible answers

**Why now?** The product hypothesis is that affordable sensing and connected operations can make monitoring and response more traceable. Validate demand and deployment economics before claiming a market inflection.

**Why will customers pay?** Not yet established. Interview buyers, quantify current operating costs, and test paid pilots or letters of intent.

**Why not buy a sensor vendor's kit?** PondIQ proposes interoperability and workflow traceability across devices and roles. This must be demonstrated against actual vendor products and customer workflows.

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

PondIQ is building a vendor-neutral operations and verification layer that helps freshwater hatcheries turn pond observations into prioritised, accountable, and auditable responses—starting with read-only monitoring and proving safety and value before automation.
