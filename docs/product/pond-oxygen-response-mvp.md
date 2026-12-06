# PondIQ 1.0 — Dissolved-Oxygen Monitoring & Response MVP

**Product stage:** engineering prototype. **Commercial mode:** read-only monitoring. No field accuracy, customer outcome, safety certification, or production SLA is claimed.

## Product thesis

Freshwater hatcheries need a reliable operational record connecting dissolved-oxygen (DO) observations to human response. PondIQ will make the quality and age of every observation explicit, prioritise potential oxygen incidents, and preserve acknowledgement, action, recovery verification, and shift handover across compatible equipment.

## Narrow initial customer and use case

Discovery hypothesis: start with freshwater hatcheries and multi-pond farms that already measure DO but may coordinate responses across instruments, vendor portals, paper logs, messaging groups, or spreadsheets. This workflow fragmentation has not yet been validated through operator interviews. The initial workflow is trustworthy periodic/continuous DO visibility plus accountable incident response—not a replacement aerator controller, full farm ERP, or AI prediction product.

## MVP workflow

1. **Observe:** ingest a DO value with device, pond, observed time, received time, unit, source, and sequence identity.
2. **Validate:** classify missing, stale, implausible, duplicate, out-of-order, uncalibrated, and device-fault observations. Preserve raw observations; never silently overwrite them.
3. **Prioritise:** apply a farm-approved threshold profile with a version identifier. Thresholds are configuration, not universal fish-health advice.
4. **Acknowledge:** assign an incident to a named operator with a timestamp and note.
5. **Respond:** record the action taken under the farm's existing SOP. PondIQ does not issue physical actuation in the MVP.
6. **Verify:** use subsequent valid readings and operator evidence to record whether the condition recovered. Do not equate an aerator command with physical operation.
7. **Handover:** carry unresolved incidents, sensor faults, and next actions into the next shift.

## Data trust contract

Every displayed measurement must expose: `value`, `unit`, `observed_at`, `received_at`, `age`, `source`, `device_id`, `quality_status`, `quality_flags`, and `calibration_status` where available. Distinguish `LIVE_VERIFIED`, `LIVE_UNVERIFIED`, `DELAYED`, `STALE`, `INVALID`, `SYNTHETIC`, and `UNAVAILABLE`. The current browser simulator and potentiometer firmware are synthetic/bench-only and cannot satisfy `LIVE_VERIFIED`.

Raw observation records are immutable. Validation and risk classifications are derived, versioned records. Late or duplicate packets must be idempotent. Device identity and pond binding are server-authoritative; client payloads cannot choose another tenant's resource.

## Release boundaries

### Included
- DO-first pond overview and trend history.
- Device connectivity and data-freshness status.
- Calibration/maintenance records and quality flags.
- Transparent threshold profiles and incident history.
- Alert acknowledgement, action notes, recovery verification, and handover.
- Farm-scoped roles, audit history, and data export.
- Vendor adapter interface with one validated integration at a time.

### Deferred
- Autonomous aerator control, remote relay switching, and cloud emergency control.
- Predictive ML, mortality reduction claims, feed optimisation, and energy savings claims.
- pH/EC/TDS product expansion until DO pilot economics and integration are proven.
- Full ERP, marketplace, inventory, and generic farm-management features.

## Hardware strategy

Prefer reading from existing vendor-authorised DO probes/controllers through documented interfaces. Select a single reference DO instrument and one gateway path only after customer discovery and bench compatibility tests. The ESP32 potentiometer/Wokwi/Tinkercad demonstrations are not sensor integrations. Do not connect prototype GPIO to mains, contactors, motors, or aerators. Any future actuation requires a separate hazard analysis, qualified electrical design, independent actuator feedback, local override/emergency stop, and supervised commissioning.

## MVP acceptance gates

- Reference comparison protocol agreed with the probe vendor and hatchery; error and drift acceptance limits defined before testing.
- Missing, stale, duplicate, out-of-order, implausible, and calibration-due cases correctly surfaced.
- At least two independent farms pass tenant-isolation integration tests before multi-customer onboarding.
- Device reconnect and replay are idempotent and preserve observed time.
- Operator can complete acknowledge → action → verify → handover with a complete audit trail.
- Pilot runs read-only alongside existing farm procedures; no control action depends on PondIQ.
- Backup restore, incident response, account recovery, security review, and support ownership are demonstrated before commercial production service.

## Commercial validation

Interview hatchery owners, managers, operators, and technicians before selecting a pricing unit. Test willingness to pay for per-site and per-pond pricing against actual alternatives and installation/maintenance cost. A pilot is not product-market fit. Do not present TAM, savings, mortality reduction, accuracy, or retention as facts without sourced and measured evidence.


### Telemetry ordering policy

PondIQ compares each observation timestamp with the latest previously retained non-`OUT_OF_ORDER` observation for that pond, across its registered devices. An older observation is retained in reading history with quality status `OUT_OF_ORDER` and flag `OUT_OF_ORDER`, but it is excluded from operational pond-state changes, device heartbeat/status changes, controller decisions, alerts, commands, and audit side effects. It does not advance the pond's accepted-observation timestamp. A subsequent newer observation is processed normally. This policy assumes source clocks are sufficiently synchronized; it is not a clock-synchronization service. Source timestamps remain subject to timezone and future-skew validation.


### Telemetry transaction boundary

A telemetry ingest and its operational side effects are one database transaction. SQLite begins with `BEGIN IMMEDIATE` so separate local processes serialize pond-state decisions; PostgreSQL locks the target pond row with `FOR UPDATE` so independent API workers serialize updates for the same pond. Reading persistence, pond state, device heartbeat, command/alert records, and audit events commit together. An exception rolls the transaction back; a later request must not commit partial work from the failed ingest. SQLite rollback and two-connection ordering are covered by automated tests. PostgreSQL rollback and two-worker row-lock ordering have also passed against a disposable PostgreSQL 16 instance; the hosted Neon service still requires its own release-gate verification.


### Device sequence-idempotency policy

A supplied `(device_id, sequence_id)` is an idempotency key. A replay whose compact canonical JSON payload hash matches the stored `payload_sha256` returns the original reading without repeating side effects. Reusing that key with a different payload returns HTTP 409 with code `SEQUENCE_REUSE_CONFLICT`; it does not overwrite the original reading or change pond state. The SHA-256 value is an integrity comparison, not a digital signature or proof of device authenticity.


### Operations overview read model

The overview API keeps the rolling 24-event reading history separate from `latest_accepted_reading`. The latter is selected from the latest non-`OUT_OF_ORDER` observation and remains available even when rejected packets fill the entire recent-history window. The dashboard uses that accepted reading for source, quality, and calibration metadata while retaining rejected packets as visible history markers.


### Membership and device-credential lifecycle

Authenticated requests resolve the user's current farm membership and role; permissions are not frozen at login. A role downgrade applies to an existing session on its next request. Removing any farm membership revokes all of that user's active sessions, including sessions that could otherwise continue through another farm membership; re-adding a membership does not revive an old token. Device-key rotation invalidates the previous key immediately and returns the replacement once; revocation clears the active key. Rotation and revocation changes are committed with their audit event so an audit-write failure leaves the previous credential state intact. Automated ASGI tests exercise existing-session downgrade, upgrade, and removal, plus HTTP telemetry rejection after key rotation and revocation.


### Audit-coupled write atomicity

Operator actions that mutate pond configuration or command state, acknowledge/resolve alerts, record corrective actions or calibrations, register devices, rotate/revoke credentials, and create handovers execute inside a database transaction with their audit event. If audit persistence fails, the operational mutation is rolled back rather than left pending for a later request to commit. Failure-injection coverage currently exercises telemetry, calibration, credentials, membership changes, and session revocation; other audited workflows share the same transaction boundary and remain candidates for additional targeted failure tests.


### Calibration evidence status

A technician-entered calibration is always `RECORDED_UNVERIFIED`; it is not promoted by the act of saving. Only an independently verified record may carry `VERIFIED`. If a verified record's explicit expiry has passed or is malformed, telemetry reports `EXPIRED` rather than silently downgrading it to an ordinary unverified record, and the operations table displays an expiry warning. Synthetic seed records remain `SYNTHETIC`. No calibration due date is invented when an expiry is absent.

### Recovery-verification integrity

An alert must be acknowledged before recovery can be verified. Verification uses the latest valid, accepted pond DO reading and requires that reading to be at or after the alert trigger; `OUT_OF_ORDER`, stale, invalid, and faulted readings cannot prove recovery. A client-supplied `recovery_do` is only a consistency check against the accepted reading, never an evidence source. Force verification is disabled. The prototype 4.0 mg/L check is not a site-approved biological threshold, and software verification does not confirm physical aerator operation.
