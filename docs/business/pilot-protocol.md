# PondIQ — Supervised read-only pilot protocol

**Purpose:** establish whether PondIQ can collect trustworthy observations and improve operational traceability at a real freshwater hatchery.

**Pilot mode:** read-only monitoring and workflow observation. No automated aerator control and no change to the farm's existing safety procedures.

## 1. Entry criteria

Do not start field installation until:
- A farm owner/authorised manager agrees in writing.
- A named site operator and technical contact are assigned.
- Site permission, data ownership, consent, retention, and access terms are documented.
- Probe manufacturer documentation and installation requirements are reviewed.
- Qualified personnel approve electrical installation, enclosure, power, grounding, and water exposure.
- A reference instrument and calibration method are agreed.
- The farm's existing emergency and aeration procedures remain primary.
- A risk assessment and stop-work procedure are approved.

## 2. Pilot questions

1. Can the selected sensor produce stable readings under site conditions?
2. How closely do readings agree with an appropriate calibrated reference instrument?
3. Are readings received with adequate completeness and freshness?
4. Can operators distinguish valid, stale, missing, and faulted data?
5. Does the prioritised incident workflow fit actual shift routines?
6. Does the system reduce manual reporting friction or improve handover completeness?
7. Is the buyer willing to pay for continued service after seeing evidence?

## 3. Stages

### Stage 0 — Baseline and site survey
- Map pond IDs, species/life stage, operating routines, aerator equipment, sensor placement, connectivity, and power.
- Record existing monitoring frequency and response workflow.
- Agree baseline metrics and reference sampling.
- Document current alarms and escalation procedure.

### Stage 1 — Bench verification
- Test probe in controlled conditions.
- Compare against reference instrument across the manufacturer's recommended range.
- Record temperature, calibration, response time, repeatability, drift, and fault behaviour.
- Verify gateway timestamps, units, identity, and network loss recovery.

### Stage 2 — Shadow/read-only installation
- Install under qualified supervision.
- Keep PondIQ output advisory and separate from existing controls.
- Compare readings with reference samples at agreed intervals.
- Record outages, stale data, fouling, cleaning, recalibration, and operator feedback.
- Do not trigger physical control actions from PondIQ.

### Stage 3 — Workflow evaluation
- Train operators on status meaning, acknowledgement, incident notes, and handover.
- Observe use during actual shifts.
- Record false alarms, missed events, time to acknowledge, handover completeness, and support burden.
- Interview users and buyer at midpoint and exit.

### Stage 4 — Evaluation and decision
- Analyse sensor agreement and data completeness.
- Review incidents and operator adoption.
- Compare baseline with pilot period using an agreed method.
- Decide stop, iterate, extend, or prepare a separately approved controlled-control study.

## 4. Measurement plan

| Metric | Definition | Evidence |
|---|---|---|
| Data completeness | Valid received observations / expected observations | Device and server event logs |
| Data freshness | Time from observation to availability in dashboard | Device and server timestamps |
| Reference agreement | Difference between probe and reference under documented conditions | Paired measurements |
| Drift | Change in reference difference over time | Repeated paired checks |
| Device availability | Time gateway/probe is healthy and connected / scheduled time | Heartbeat and site log |
| Alert precision | Expert-confirmed relevant alerts / reviewed alerts | Reviewed incident register |
| Acknowledgement time | Alert open to operator acknowledgement | Event timestamps |
| Handover completion | Open issues with owner and next action / open issues at shift end | Handover review |
| Operator usability | Task completion and structured feedback | Observation and interviews |
| Service burden | Installation, calibration, and support hours per site | Time log |

Set target thresholds with the farm, sensor vendor, and domain adviser before the pilot. Do not invent universal accuracy or availability targets.

## 5. Stop conditions

Immediately suspend the PondIQ pilot workflow if:
- Sensor readings are implausible, stale, or disagree materially with reference.
- Electrical, enclosure, water ingress, or equipment safety concern arises.
- Device identity or data integrity is uncertain.
- Alerts create confusion with the farm's existing alarm system.
- Operators believe the system has actuated equipment when it has not.
- Site owner withdraws consent or required access is unavailable.

The farm's existing procedures and equipment remain authoritative. Escalate any water-quality concern through the farm's established process.

## 6. Data governance

The pilot agreement must specify:
- Farm ownership/control of site operational data.
- Pond, device, and operator data collected.
- Purpose and access scope.
- Retention and deletion dates.
- Export format and handover at pilot end.
- Whether anonymised aggregate use is permitted (opt-in, not assumed).
- Incident notification and security contact.
- Public case-study permission as a separate explicit approval.

Do not publish farm names, location details, readings, photos, or operator quotes without permission.

## 7. Pilot deliverables

- Site survey and risk assessment.
- Sensor/gateway installation record.
- Calibration and reference-comparison log.
- Data completeness/freshness report.
- Incident and handover workflow evaluation.
- Operator feedback summary.
- Cost-to-serve and installation time.
- Risks, limitations, and corrective actions.
- Signed exit review and next-step decision.

## 8. Pilot success decision

A pilot is promising only if the measurement quality is acceptable for the intended read-only use, operators can interpret the interface, workflow adoption is demonstrated, the buyer sees a concrete operational benefit, and delivery cost is understood. A successful read-only pilot does not authorise automatic actuation; that requires a separate safety case, engineering review, physical feedback, and commissioning approval.
