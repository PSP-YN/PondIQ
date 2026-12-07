# PondIQ HTTP API reference

**Status:** documentation of the current prototype implementation, not a production API stability guarantee.  
**Base URL (local):** `http://127.0.0.1:8080`  
**Transport:** HTTP JSON in the local development server. The self-hosted deployment serves the FastAPI ASGI application through Uvicorn behind Caddy TLS termination; do not expose the application port directly.

## 1. Conventions

- JSON request bodies use `Content-Type: application/json`.
- User endpoints authenticate with `Authorization: Bearer <session-token>`.
- Farm-scoped user requests must send `X-Farm-ID: <farm-id>` when a user belongs to more than one farm. Single-farm users may omit it.
- Device ingestion authenticates with `X-Device-Key: <device-key>`.
- Do not put credentials in query strings or logs.
- API errors generally return `{"error":"..."}`; some responses include additional machine-readable fields.
- The API currently uses HTTP 200/201/204/400/401/403/404/409/413/429/503 depending on route and condition.
- The prototype is same-origin by default and does not emit CORS allow headers. If a separately hosted client is introduced, configure a specific origin allowlist; wildcard CORS is not supported.

## 2. Authentication and identity

### POST `/api/auth/login`

Public login endpoint.

Request:
```json
{"username":"operator","password":"<local-demo-password>"}
```

Success (200): `{"token":"...","user":{...}}`

Failure:
- 401: invalid username/password.
- 429: login throttled; includes `retry_after_seconds` and `Retry-After`.
- 503: shared Redis login protection is unavailable; production fails closed rather than accepting an unprotected login.

Login limit: 8 failures per IP/normalized username and 30 failures per IP within 15 minutes. The local development server uses an in-memory sliding window; production uses shared Redis sorted-set windows. The production Redis service is isolated on the private backend network and uses a no-eviction memory policy. Redis is intentionally ephemeral: a Redis restart clears recent counters. If Redis is unavailable or cannot record a failed attempt, login returns 503 rather than silently bypassing the control.

### GET `/api/auth/me`

Requires bearer token and an active farm context. Returns the current user, active membership role, permissions, and farm memberships.

### POST `/api/auth/logout`

Requires the current bearer token. Revokes the session. Returns `{"ok":true}`; returns 401 if already invalid/expired.

### POST `/api/auth/change-password`

Requires an authenticated bearer token. Request: `{"current_password":"...","new_password":"..."}`. The new password must contain 12–200 characters and differ from the current password. A successful change updates the password hash, retains the current session, revokes all other sessions for the account, and records `ACCOUNT_PASSWORD_CHANGED` in the active farm audit trail. Returns the number of other sessions revoked. Incorrect current password returns 403; invalid new-password policy returns 400. This is not a password-reset or account-recovery endpoint.

## 3. Health and farm overview

### GET `/api/health`

Public liveness-style response:
```json
{"status":"ok","service":"PondIQ","time":"<UTC timestamp>"}
```

This indicates that the API process is responding; it does not prove that operational dependencies are ready.

### GET `/api/health/ready`

Public readiness probe. Checks the SQLite connection and the configured Redis login-protection dependency. Returns 200 with `{"status":"ready",...}` when both are reachable, or 503 with `{"status":"not_ready",...}` when a dependency check fails. The Docker health check uses this endpoint.

### GET `/api/overview`

Permission: `view_ponds`. Requires active farm context. Returns the farm overview, pond summaries, recent readings, alerts, devices, handovers, and audit records as currently assembled by the backend.

## 4. Farm membership administration

### GET `/api/users`

Permission: `manage_users`. Returns users belonging to the active farm and available role names.

### POST `/api/users`

Permission: `manage_users`. Creates a user and membership in the active farm.

Request:
```json
{
  "username":"new-operator",
  "display_name":"New Operator",
  "password":"<at-least-12-characters>",
  "role":"operator"
}
```

Supported roles: `owner`, `manager`, `operator`, `technician`, `admin`, `integrator`.

### POST `/api/memberships`

Permission: `manage_users`. Changes an existing user's role in the active farm.

Request: `{"user_id":"usr-...","role":"technician"}`

### POST `/api/memberships/{user_id}`

Permission: `manage_users`. Removes that user's membership from the active farm only. The user account and memberships in other farms are retained. A user cannot remove their own active membership. The last farm administrator cannot be demoted or removed.

## 5. Device lifecycle

### POST `/api/devices`

Permission: `manage_devices`. Registers a device to a pond in the active farm.

Request:
```json
{"pond_id":"pond-01","hardware_id":"SITE-GATEWAY-001","device_type":"ESP32 Edge Gateway","protocol":"HTTP-JSON","firmware_version":"prototype"}
```

Success (201) returns device metadata and `api_key_once`. Store this key securely; it is not returned again.

### POST `/api/devices/{device_id}/rotate-key`

Permission: `manage_devices`. Replaces the device credential and returns the new key once.

### POST `/api/devices/{device_id}/revoke-key`

Permission: `manage_devices`. Revokes the active credential while retaining device history.

## 6. Telemetry ingestion

### POST `/api/telemetry`

Accepts either a valid device key or an authenticated user with telemetry ingestion, aerator-control, or fault-management permission. These permissions are evaluated independently; telemetry ingestion alone does not grant control authority.

Device-authenticated request:
```json
{
  "do_mg_l": 5.1,
  "temp_c": 28.4,
  "ph": 7.2,
  "tds_ppm": 340
}
```

Headers: `X-Device-Key: <device-key>`

Optional fields may include `ec_us_cm` and `source`. User-authenticated requests may identify a pond by ID or code, and an optional device ID must belong to that pond. Only users with `command_aerator` may supply `mode` or `manual_aerator_on`; only users with `manage_faults` may supply `fault_injected`. Device credentials are measurement-only: device identity and pond binding come from the registered credential, and caller-supplied mode, manual target, and fault-injection fields are discarded. A device key cannot submit for another pond or impersonate another device.

Success returns the persisted reading and deterministic decision/alert information. The API stores command state separately from actuator feedback. In the current prototype, `aerator_feedback` and command `feedback_state` remain `UNVERIFIED`; `confirmed_at` remains null. A command response is not proof that physical equipment changed state. A future feedback channel must independently measure relay/motor state before any physical-confirmation status is recorded.

## 7. Pond operations

All pond routes require the relevant permission and active-farm ownership.

### POST `/api/ponds/{pond_id}/command`

Permission: `command_aerator`.

Request fields currently used by the backend include `mode` (`AUTO` or `MANUAL`) and `target_state` (boolean). A command record is not proof of physical actuation.

### POST `/api/ponds/{pond_id}/config`

Permission: `configure_pond`.

Supports pond configuration including `on_threshold`, `off_threshold`, `species`, `seed_batch_code`, `stocking_count`, `biomass_kg`, and `aerator_kw`. Hysteresis validation requires the ON threshold to be strictly lower than the OFF threshold. Values are prototype defaults and require site-specific review.

### POST `/api/ponds/{pond_id}/fault`

Permission: `manage_faults`.

Request: `{"fault_active":true}` or `{"fault_active":false,"do_mg_l":5.1}`. This is a software fault-injection/technician workflow in the prototype, not a hardware diagnostic protocol.

## 8. Alerts and recovery

### POST `/api/alerts/{alert_id}/acknowledge`

Permission: `ack_alert`.

Request: `{"note":"Inspection started"}`

### POST `/api/alerts/{alert_id}/verify`

Permission: `verify_recovery`.

Request: `{"note":"Subsequent accepted reading confirms recovery"}`

The alert must already be acknowledged. Recovery DO is derived from the latest accepted pond telemetry; a caller-supplied value is only accepted if it matches that reading. A subsequent valid, fault-free reading at or above the prototype 4.0 mg/L check is required. Force verification is not supported. The threshold is prototype behaviour, not a universal biological safety standard. Software verification does not prove physical aerator operation; feedback remains unverified.

## 9. Calibration, handover, and reports

### POST `/api/calibrations`

Permission: `calibrate_sensor`.

Request:
```json
{
  "device_id":"dev-...",
  "parameter":"DO (mg/L)",
  "reference_value":8.2,
  "measured_value":8.05,
  "notes":"Reference comparison details"
}
```

The prototype records the difference as an offset. It does not implement a complete vendor-specific calibration procedure or certify sensor accuracy.

### POST `/api/handovers`

Permission: `create_handover`.

Request fields: `shift_name`, `incoming_user`, `priority_ponds`, `summary`. Summary is required.

### GET `/api/reports/export?format=csv`

Permission: `export_reports`. Returns a CSV overview for the active farm.

### GET `/api/reports/export?format=json`

Permission: `export_reports`. Returns the active-farm overview JSON.

### POST `/api/reset-demo`

Permission: `manage_users`. Destructive demo-only operation. Always refused with 403 when `PONDIQ_ENV=production`; in non-production environments it is also refused with 409 if more than one farm exists. The reset method enforces the production restriction independently of the HTTP route.

## 10. Role-to-permission matrix

| Role | Main permissions |
|---|---|
| owner | View ponds/alerts/audit/reports; export reports |
| manager | View, acknowledge/verify alerts, command aerator, configure pond, handover, audit, reports/export |
| operator | View, acknowledge/verify alerts, command aerator, handover, audit |
| technician | View, acknowledge alerts, calibrate sensors, manage faults, view devices, audit |
| admin | View, configure pond, manage users/devices, view devices/audit/reports, export |
| integrator | View ponds/devices, ingest telemetry, manage devices, audit |

The exact permission sets are defined in `backend/database.py`; this table is a human-readable summary. The overview API also filters device inventory and calibration evidence unless the active farm membership has `view_devices`; hiding a navigation tab is not treated as an authorization boundary. The same projection is applied to JSON report exports.
New audit events include `actor_user_id` for authenticated human actions or `actor_device_id` for device-key telemetry. Historical and seeded events may have neither; no identity is inferred from display-name text. Actor IDs are checked against the event farm before insertion.

## 11. Known API limitations before production

- No versioned `/v1` namespace or published OpenAPI schema yet.
- No verified invitation, password reset, MFA, or enterprise SSO.
- Login limiter is process-local, not distributed.
- Development server and SQLite are not a multi-instance production topology.
- Cross-origin browser access is disabled by default; add only an explicit origin allowlist if the deployment requires it.
- JSON request bodies are capped at 1 MiB; malformed lengths, truncated bodies, and non-object JSON are rejected. Per-route schema validation, pagination, and uniform error contracts remain incomplete.
- Health endpoint is liveness-only.
- No production notification delivery contract or webhook retry semantics.
- No complete device heartbeat/offline-buffer protocol.
- No real probe adapter or hardware-confirmed actuator feedback.
- Tenant-scoped authorization requires broader endpoint-by-endpoint adversarial tests.

Treat this reference as a snapshot of current code. Update it whenever route behaviour or permissions change.
