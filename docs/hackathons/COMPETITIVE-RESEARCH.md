# PondProof by PondIQ — TATVA competitive and feasibility research

**Research date:** 6 December 2026  
**Purpose:** distinguish implemented capability from competitor claims and unvalidated hypotheses. This is desk research, not customer discovery.

## 0. Naming and originality check

The name PondIQ already appears in aquaculture software search results, including a multi-pond management product at https://www.pondiq-app.com/ and an Australian aquaculture operations brand at https://ausaquaculture.com.au/about. This does not imply code copying, but creates a product-identity collision. The TATVA-facing product name is therefore **PondProof**; the existing source repository, API service and deployment identifiers retain PondIQ for continuity. A preliminary exact-name web search for PondProof did not surface a directly competing aquaculture product. This is not a trademark or legal clearance.

## 1. Problem framing

Freshwater aquaculture operations depend on dissolved oxygen (DO), but DO changes over the day and may fall before dawn. Established aquaculture guidance recommends routine monitoring and describes low-oxygen responses such as additional aeration, reducing feeding, and water exchange. FAO guidance identifies dawn oxygen as a useful indicator of minimum oxygen conditions.

The specific workflow problem PondProof is testing is narrower than “farmers need IoT monitoring”:

> When an observation is low, stale, implausible or unavailable, can a farm team consistently determine what is trustworthy, who owns the incident, what response was taken, and whether recovery was verified before handing over to the next shift?

This is a **problem hypothesis**, not a finding from completed farmer interviews. No customer interviews, field observations or willingness-to-pay validation are claimed.

## 2. Local problem context — Mysuru

NABARD's Mysuru Potential Linked Credit Plan 2026–27 reports:
- 229 fish ponds with a combined water-spread area of 77 hectares.
- 7,047 families engaged in fisheries (3,997 full-time and 3,050 part-time).
- 2 fish-seed hatchery units, 3 fish-seed production farms and 6 fish-rearing centres.
- 129 lakh fingerlings locally produced and supplied in FY 2024–25.

These figures establish a relevant local fisheries ecosystem. They do **not** establish the number of addressable PondProof customers, their sensor ownership, their software budget, or demand for a new product. The initial discovery target should be hatcheries, seed-production farms and rearing centres—not all fisheries families.

Source: NABARD, *Mysuru District Potential Linked Credit Plan 2026–27*, Fisheries section, printed pp. 77–78: https://www.nabard.org/auth/writereaddata/tender/pub_0601260543582028.pdf

## 3. Existing products and fair comparison

| Provider | Publicly described capabilities | Implication for PondProof |
|---|---|---|
| AIOTA Fish Pond Monitoring System | DO, pH, temperature and ammonia sensing; automated aerator and feeder control; trends, alerts and remote access; LoRa/GSM/Wi-Fi | Monitoring, alerting and automation are not new categories. |
| BudMore AM-WQ100 / MAUGRO | Multi-pond, multi-parameter monitoring; up to six ponds; offline data storage; remote dashboards; compatible automation products | Multi-pond dashboards and offline operation already exist commercially. |
| Eruvaka PondGuard / PondLogs | Optical DO and temperature monitoring; alerts; pond management, feeding/growth monitoring, alert management and sub-user management | Pond management and alert workflows also exist in established platforms. |

Primary product references:
- AIOTA solution: https://www.aiota.tech/solutions/fish-pond-monitoring-system
- BudMore monitor: https://budmore.com/water-quality-monitor-am-wq100/
- BudMore platform: https://budmore.com/
- Eruvaka: https://eruvaka.com/

This desk review does not prove that any provider lacks audit logs, incident exports, calibration controls, open APIs or human-response workflows. Product pages are not a complete technical teardown; unknown capabilities must not be presented as missing.

## 4. PondProof's actual position

PondProof is not a replacement for a probe, aerator controller or established farm-management platform. Its proposed value is a vendor-independent operational record around existing observations and response steps.

**Implemented in the repository:**
- Canonical observation envelope and validation rules.
- Generic decoded-Modbus normalization helper.
- One manufacturer-specific, read-only YSI ODO/T RTU gateway profile.
- Freshness, quality and tenant/device identity checks in the backend.
- Risk classification and deterministic hysteresis/fault interlocks.
- Alert acknowledgement, response, recovery verification, shift handover and audit-event workflows.
- Five-pond browser simulator and synthetic incident evidence JSON export.

**Not yet established:**
- Integration with multiple commercial vendors.
- Physical YSI probe commissioning or field accuracy.
- Real farm operator adoption or reduced response time.
- Lower mortality, improved feed conversion, energy savings or financial ROI.
- A tamper-proof or signed evidence ledger.
- A production SLA or certified safety controller.

The incident export carries a SHA-256 checksum over the payload before the checksum metadata is appended. It is an unsigned client-generated checksum, not a digital signature, immutable audit record or proof of who created the file.

## 5. Technical and operational feasibility

A software-first deployment could be feasible where a farm already has an accessible sensor gateway, documented protocol or authorised API. It avoids forcing a new probe/relay purchase for every pilot. The YSI ODO/T RTU reader is a read-only integration prototype with durable local outbox behaviour; it has not been tested against a physical probe in this project.

The primary feasibility risks are:
1. Existing probes may not expose an accessible, documented interface.
2. Probe cleaning, calibration, drift and replacement create ongoing operational work.
3. Connectivity and power interruptions require local buffering and clear stale-data handling.
4. Thresholds depend on species, life stage, temperature, salinity, biomass, stocking density and site practice.
5. Operators may not use an additional workflow unless it saves time or fits their current shift process.

A responsible pilot should begin with read-only observations and compare PondProof records with the farm's existing routine. Measure valid-data availability, reference-probe agreement, alert precision, acknowledgement time, recovery-verification completion, shift-handover completeness and operator workload. Do not claim fish-survival or energy benefits until a suitable controlled comparison exists.

## 6. Threshold references and safety

The simulator's 4.0 mg/L ON and 5.2 mg/L OFF values are illustrative demonstration thresholds, not universal recommendations or field settings. UF/IFAS guidance discusses emergency aeration below 4 mg/L; FAO pond-culture guidance lists 5 mg/L as a desirable dissolved-oxygen value and recommends routine dawn monitoring. These references support the need for monitoring, not the specific PondProof hysteresis configuration.

- UF/IFAS, *Dissolved Oxygen for Fish Production*: https://ask.ifas.ufl.edu/publication/fa002
- FAO, *Fish Culture in Undrainable Ponds — Water Quality*: https://www.fao.org/4/t0555e/T0555E09.htm
- NSW DPI, *Monitoring Dissolved Oxygen*: https://www.dpird.nsw.gov.au/dpi/fishing/aquaculture/resources/publications/water-quality/monitoring-disolved-oxygen

No physical aerator is connected. Production actuation is disabled by default. Site-specific thresholds, probe accuracy, electrical protection and independent actuator feedback require qualified validation.

## 7. TATVA demonstration narrative

1. Select P-03 and trigger the repeatable low-DO scenario.
2. Explain why the controller requests ON below the illustrative threshold.
3. Trigger stale telemetry and sensor failure; show that invalid observations are not treated as trustworthy low-oxygen measurements.
4. Restore the sensor and apply a high-DO recovery condition to demonstrate hysteresis.
5. Export the JSON incident evidence; show provenance, validation flags, decision reason, trace and recomputable checksum.
6. Explicitly state that this is synthetic data and no field or physical actuation claim is being made.

The public simulator is the primary judge-facing walkthrough and works without an account. The Operations App is protected and requires an assigned account; local demo credentials must not be used against the hosted service. Do not imply that an unauthenticated judge can complete the protected operations workflow.

## 8. Competitive claim to use

> Existing products already measure water quality and automate aeration. PondProof explores the operational layer around those systems: validating observation quality, recording the human response, verifying recovery and preserving a structured incident history. The software prototype demonstrates this workflow with synthetic data and one read-only YSI integration profile; broader vendor compatibility and field value remain to be validated.

This is a credible differentiation hypothesis. It is not a claim of a proven market moat.
