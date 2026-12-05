# PondIQ — Product requirements and operator experience

## 1. Product definition

PondIQ is a freshwater hatchery operations and verification platform. Its first commercial product hypothesis is read-only visibility plus accountable incident response across multiple ponds and shifts.

**Primary user outcome:** an operator can identify the most important pond issue, judge whether the data is current and trustworthy, record a response, and hand over unresolved work.

## 2. User roles

- Farm owner: site overview, risk trends, reports, membership governance.
- Hatchery manager: triage, escalation, staffing, handovers, incident review.
- Pond operator: pond status, alert acknowledgement, action checklist, shift notes.
- Technician: device health, calibration, diagnostics, service records.
- System administrator: user access and platform configuration.
- Equipment integrator: device registration, credentials, integration diagnostics.

Permissions must be explicit and farm-scoped. UI hiding is not authorization; every API request must independently enforce permissions and tenant ownership.

## 3. Core journeys

### Journey A — Start of shift
1. Authenticate.
2. Select the correct farm/site.
3. Review critical, warning, stale, and faulted ponds.
4. Review previous shift handover.
5. Confirm assigned open incidents.

### Journey B — Pond alert
1. Open alert and inspect timestamp, source, quality flags, and pond context.
2. Acknowledge the alert.
3. Follow the approved site procedure.
4. Record the action and responsible operator.
5. Verify the water observation and independent equipment state.
6. Close or escalate with reason.

### Journey C — Sensor maintenance
1. Identify offline, stale, drifting, or calibration-due device.
2. Inspect device identity and pond binding.
3. Record maintenance/calibration event.
4. Compare against an appropriate reference instrument.
5. Return to service only after the approved check.

### Journey D — Shift handover
1. Summarise open incidents and unresolved sensor faults.
2. Record actions taken and next action.
3. Identify owner and due time.
4. Incoming operator acknowledges receipt.

## 4. Functional requirements

- FR-001: represent farms, ponds, devices, sensors, and assignments.
- FR-002: store timestamped observations with units, source, and quality.
- FR-003: identify stale, missing, invalid, and out-of-range observations.
- FR-004: prioritise work using transparent, configurable rules.
- FR-005: support acknowledgement, assignment, escalation, recovery, and closure.
- FR-006: record operator, timestamp, reason, and configuration version for consequential actions.
- FR-007: support farm-specific memberships and permissions.
- FR-008: bind each device identity to its authorised pond/resource.
- FR-009: maintain calibration and maintenance history.
- FR-010: support shift handover with open work and owner.
- FR-011: export customer data in documented formats.
- FR-012: show simulator and demo data as synthetic.
- FR-013: support offline buffering and eventual ingestion in the edge roadmap.
- FR-014: distinguish command requested, command accepted, and physical feedback confirmed.
- FR-015: maintain a human override and site-approved safety procedure before any actuation.

## 5. Non-functional requirements

- Safety: no cloud-only emergency control; no live actuation before qualified review.
- Security: least privilege, tenant isolation, secure secrets, session lifecycle, device identity.
- Reliability: observable freshness, offline buffering, retry/idempotency.
- Performance: establish targets from pilot conditions; do not invent SLAs before measurement.
- Accessibility: keyboard operation, visible focus, semantic labels, adequate contrast, non-colour-only status.
- Localisation: Kannada and English first; preserve units and technical meaning.
- Usability: low cognitive load, clear status, short operator workflows, mobile-first layout.
- Data governance: ownership, consent, export, retention, deletion, and access logs.
- Maintainability: documented APIs, schema migrations, automated tests, reproducible builds.

## 6. UX and visual system

- Put urgent operational information before decorative analytics.
- Use consistent severity semantics with text and icon, not colour alone.
- Show data age and source adjacent to every critical reading.
- Distinguish live, delayed, synthetic, estimated, and unavailable data.
- Make the next action explicit; avoid vague status labels.
- Use large touch targets for field operators.
- Preserve keyboard navigation and focus visibility.
- Avoid dense tables on mobile; provide stacked cards and clear drill-down.
- Keep destructive actions separate and require confirmation.
- Localise navigation, errors, labels, and operator instructions—not just headings.
- Never use a green success state to imply physical recovery without measured feedback.

## 7. Product analytics and success measures

For each metric, define owner, event, denominator, and collection method:
- Percentage of expected readings received.
- Percentage of readings passing reference-quality checks.
- Device online rate and outage duration.
- Alert precision and recall after expert review.
- Time from alert to acknowledgement.
- Time from intervention to verified recovery.
- Shift handover completion and unresolved-item acknowledgement.
- Operator time per pond.
- Weekly active operators and workflow completion.
- Pilot conversion and renewal intent.

Do not claim improvement until a baseline and comparison method exist.

## 8. Out of scope for the current prototype

- Real sensor accuracy claims.
- Autonomous aerator control.
- AI/ML predictions.
- Guaranteed fish-health outcomes.
- Commercial SLAs.
- Regulatory compliance certification.
- Enterprise SSO and audited multi-region service.

These require separate validation and release gates.
