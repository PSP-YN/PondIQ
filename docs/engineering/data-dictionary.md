# PondIQ — Data dictionary and event model

This document describes the current SQLite prototype schema and the recommended semantics for future ingestion and analytics. It is not a final production schema.

## 1. Entity relationships

```text
Farm
 ├── FarmMembership ── User ── Session
 └── Pond
      ├── Device
      │    └── Calibration
      ├── Reading
      ├── Alert
      ├── Command
      └── AuditEvent

Farm
 ├── ShiftHandover
 └── AuditEvent
```

A device is currently assigned to one pond. A user can belong to multiple farms, with a separate role per farm. Farm membership is the intended tenant boundary.

## 2. Current tables

| Table | Purpose | Important fields |
|---|---|---|
| farms | Customer farm/site | id, name, location, district, hatchery_type, created_at |
| users | Login identity | id, username, display_name, role, password_hash, active, created_at |
| sessions | Revocable login session | token, user_id, created_at, expires_at |
| farm_memberships | Tenant access and role | user_id, farm_id, role, created_at |
| ponds | Pond and operating context | id, farm_id, code, species, seed batch, stocking, biomass, volume, thresholds, mode, current values |
| devices | Gateway/probe identity | id, pond_id, hardware_id, protocol, firmware, status, heartbeat, key hash |
| calibrations | Calibration record | device_id, pond_id, parameter, reference/measured values, offset, performer, time |
| readings | Water observation and decision snapshot | pond_id, device_id, DO, temperature, pH, TDS, EC, valid, reason, risk, command/feedback, source, time |
| alerts | Incident lifecycle | pond_id, severity, title, message, status, trigger, acknowledgement, resolution, recovery |
| commands | Requested equipment action | pond_id, requester, mode, target, feedback state, reason, time |
| shift_handovers | Shift transfer record | farm_id, shift, outgoing/incoming user, priority ponds, summary, time |
| audit_logs | Operational event trail | farm_id, event type, pond, actor display name/role, optional actor_user_id or actor_device_id, summary, details, time |

## 3. Measurement semantics

| Field | Unit | Meaning and caution |
|---|---|---|
| do_mg_l | mg/L | Dissolved oxygen concentration; must include probe identity, timestamp, calibration and quality |
| temp_c | °C | Water temperature |
| ph | dimensionless | pH value; sensor method and calibration matter |
| tds_ppm | ppm | Total dissolved solids estimate; method and conversion factor must be documented |
| ec_us_cm | µS/cm | Electrical conductivity |
| recorded_at | UTC ISO-8601 | Backend recording time; production ingestion should separately retain device observation time and server receipt time |
| valid | boolean/integer | Validation outcome; not proof that the instrument is calibrated |
| validation_reason | text | Machine-readable or human-readable validation flags |
| source | text | Origin of observation; distinguish simulator, manual entry, and device |
| aerator_commanded | boolean/integer | Software command state; not proof of motor operation |
| aerator_feedback | enum/text | Current prototype always reports `UNVERIFIED`; command state is not physical feedback |

## 4. Recommended future observation envelope

For a versioned production ingestion schema, retain at least:

```json
{
  "schema_version":"1.0",
  "event_id":"unique-device-generated-id",
  "device_id":"registered-device-id",
  "pond_id":"server-resolved-pond-id",
  "observed_at":"2026-12-05T10:30:00Z",
  "sequence":12345,
  "measurements":{
    "do":{"value":5.1,"unit":"mg/L","quality":"VALID"},
    "temperature":{"value":28.4,"unit":"Cel","quality":"VALID"}
  },
  "calibration_id":"calibration-record-id",
  "firmware_version":"firmware-build-id"
}
```

The server must bind tenant, device and pond identity from trusted registration; the client-supplied pond ID is advisory at most. Validate event IDs, sequence numbers, timestamps, units, plausible ranges, and replay windows. Store raw payload and validated interpretation separately with access controls and retention policy.

## 5. Event semantics

Use separate event types for:
- `OBSERVATION_RECEIVED`: payload arrived at the service.
- `OBSERVATION_VALIDATED`: a named validation rule/version evaluated the payload.
- `ALERT_OPENED`, `ALERT_ACKNOWLEDGED`, `ALERT_ESCALATED`, `ALERT_RESOLVED`.
- `COMMAND_REQUESTED`, `COMMAND_ACCEPTED`, `COMMAND_REJECTED`, `COMMAND_TIMED_OUT`.
- `ACTUATOR_FEEDBACK_CHANGED`: independently measured physical state.
- `CALIBRATION_RECORDED`, `DEVICE_OFFLINE`, `DEVICE_ONLINE`.
- `HANDOVER_CREATED`, `MEMBERSHIP_CHANGED`.

A requested command, accepted command, and verified physical state are different facts. Never collapse them into one boolean. Legacy `CONFIRMED_ON/OFF` labels are migrated to `UNVERIFIED` because the prototype has no independent feedback channel.

## 6. Data integrity requirements

- Store UTC timestamps and preserve original device time.
- Store explicit units; do not infer them from field names alone.
- Preserve raw reading and transformed/compensated reading separately.
- Record calibration method, reference instrument, operator, date, and result.
- Record firmware, hardware, protocol, and schema version.
- Use idempotent event IDs and replay protection.
- Retain quality flags and missingness; do not silently impute safety data.
- Record rule/model version used to derive risk or recommendations.
- Keep an audit trail for access, configuration, calibration, and commands.
- Define retention, deletion, export, and consent policy with customers.

## 7. Production schema gaps

The current schema is missing or does not fully model separate device-observed and server-received timestamps, immutable raw payload storage, quality/uncertainty metadata, event idempotency, explicit organisation hierarchy, sensor/channel identity, probe calibration procedure metadata, independent actuator feedback, notification delivery state, and data-retention controls. Add these through reviewed migrations rather than ad hoc schema changes.
