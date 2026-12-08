# PondIQ — Production Readiness and Delivery Plan

**Status:** engineering prototype / hackathon demonstration. This document distinguishes implemented software from simulated hardware and work that still requires field validation.

## Verified implementation boundaries

| Area | Current state | What this does not prove |
|---|---|---|
| Landing page | Static HTML/CSS on Vercel (`https://pondiq.vercel.app`) | No live farm integration by itself |
| Operations application | Browser client using the Python HTTP API | Not a hardened multi-tenant commercial service |
| Backend | Hosted FastAPI/Uvicorn API on Render Free, Neon PostgreSQL persistence, Upstash Redis shared login throttling; local development retains SQLite | Single free instance with cold starts and no high availability; free-tier database lifetime/backup operations need active management; no production field validation |
| Seed data | Five illustrative ponds, devices, readings, users and alerts are available only in the local demo profile; production startup disables demo seeding | Hosted Neon database contains the separately bootstrapped PondIQ Demo Hatchery and first administrator; no synthetic pond records are claimed as live farm data |
| Simulator | Synthetic pond dynamics, injected faults and simulated commands | No physical DO probe, relay, aerator, or cloud telemetry |
| ESP32 firmware | Bench proof-of-concept using a potentiometer as a simulated DO input and LED as a relay indicator | No calibrated DO sensor or electrically isolated motor control |
| Control logic | Deterministic hysteresis, validation and fault-hold behavior | Thresholds are not universal aquaculture recommendations |
| Reports | Export of stored demonstration records | No independently verified energy savings or fish-health outcomes |

## Hosted evaluation deployment — 6 December 2026

- Frontend: `https://pondiq.vercel.app` (Vercel).
- API: `https://pondiq-api-gg5w.onrender.com` (Render Free, Singapore).
- Database: Neon PostgreSQL (Singapore); Redis: Upstash TLS endpoint.
- The API deployment reached `live`; `/api/health/ready` returned HTTP 200 and the browser-origin CORS preflight returned HTTP 200 for `https://pondiq.vercel.app`. The frontend runtime configuration points to the hosted API.
- A real Chromium browser opened `https://pondiq.vercel.app` and successfully fetched the hosted API health endpoint with `X-Farm-ID` and `X-Device-Key` headers. The same request from `https://example.com` was blocked by the browser's CORS enforcement. This confirms the configured browser/API origin boundary for unauthenticated health access; it does not verify authenticated farm workflows.
- The first farm and administrator were provisioned successfully through the one-time bootstrap endpoint (HTTP 201). Credentials are stored locally in `/home/psp/PondIQ-admin-credentials.txt` with mode `0600`; the bootstrap token was removed from the local secrets file and its hosted value cleared. The endpoint now rejects further bootstrap attempts (HTTP 404).
- The hosted Redis connection initially used Upstash's read-only `default_ro` ACL user. A dedicated `pondiq_app` ACL user was created with access limited to `~pondiq:login:*` and the required rate-limiter commands, and the Render Redis URL was updated. A deliberately invalid login now returns HTTP 401 rather than HTTP 503, and repeated invalid attempts for a disposable username are subsequently rejected with HTTP 429 and `Retry-After`, verifying both the Redis-backed reservation and enforcement paths. The administrator login/session workflow was subsequently verified end-to-end: login returned HTTP 200 with the expected admin role, `/api/auth/me` returned HTTP 200 with a matching identity, and logout returned HTTP 200. Broader authenticated farm workflows remain unverified.
- The hosted readiness endpoint verifies database and Redis PING, but not a full rate-limiter command round trip; the separate login probe was needed to verify the Redis ACL.
- Render Free can sleep after inactivity, has no persistent local filesystem, and can restart. The free Neon database has an expiry limit. This environment is suitable for a controlled evaluation/demo, not an always-on production service.
- The PostgreSQL backup/restore utility exists, but a scheduled encrypted off-host backup, retention policy, and verified restore drill have not yet been completed.

## MVP scope — simulation only

The current MVP acceptance target is a software-only demonstration. Use the browser digital twin and optional Wokwi virtual circuit; no physical ESP32 board, dissolved-oxygen probe, relay, motor, or aerator is required or included. Demonstrate synthetic telemetry, threshold decisions, fault injection/recovery, simulated command state, alert workflow, operator acknowledgement, and audit history. The physical hardware validation phase below is explicitly outside this MVP and must not be represented as implemented.

## Safety constraints

1. Treat all current thresholds as demonstration defaults. A qualified aquaculture and electrical-controls review must establish site-specific limits, response delays, equipment interlocks, and emergency procedures.
2. Do not connect the current LED output directly to a motor, mains circuit, contactor, or aerator. A real installation needs appropriately rated isolation, protection, enclosure, wiring, feedback sensing, and an independent emergency stop designed by qualified personnel.
3. A sensor fault currently holds the previous command. This is deterministic demo behavior, not a universally safe physical fallback. A real site must decide the safe state based on pond conditions, redundancy, equipment, and operator procedures.
4. Manual control must be authenticated, permission-checked, confirmed, time-stamped, and auditable. Physical equipment feedback must be measured independently of a software command.
5. The browser simulator and seeded readings are synthetic. Never present them as real telemetry or pilot evidence.

## Tenant isolation — foundation implemented; commercial multi-tenant readiness incomplete

The backend now has an explicit `farm_memberships` relation. Existing demo users are backfilled only into the original `farm-mysuru-01` tenant; the migration does not grant them access to any other farm. Authenticated sessions resolve their farm memberships, and the optional `X-Farm-ID` request header selects an active tenant only when it is present in that user's membership set. Cross-tenant selection is rejected.

The following server paths are now farm-scoped or membership-checked:
- Overview, pond lists, alert/device/calibration/command collections, handovers, audit entries associated with a pond, user directory, and CSV/JSON reports.
- Pond command/configuration/fault operations, alert acknowledgement/recovery, device registration/calibration/key rotation/revocation, handover creation, and user-authenticated telemetry ingestion.
- Device-key telemetry is pinned to the device's registered pond; caller-supplied pond or device identifiers cannot redirect a device credential to another resource. User telemetry device IDs must belong to the requested pond.
- Telemetry ingestion does not imply aerator-control authority: users without `command_aerator` cannot override operating mode or manual targets, and users without `manage_faults` cannot inject fault state. Device credentials are measurement-only and cannot override control mode, manual targets, or injected faults. Both the production ASGI API and legacy development server enforce this boundary, with regression tests.
- Global demo reset is disabled entirely in production (HTTP 403 and a defensive guard in the reset method); in non-production environments it is refused once more than one farm exists.

The current increment also implements farm-scoped account and membership administration:
- Farm membership creation, role changes, and removal now run inside SQLite transactions together with their audit writes; failures roll back the complete operation.
- Farm administrators can create a login for the active farm; new passwords must be at least 12 characters.
- Authorization roles are stored on each farm membership, allowing the same account to hold different roles at different farms.
- Administrators can change a member's active-farm role or remove only that farm membership; the account and other memberships remain intact.
- The last farm administrator cannot be demoted or removed.
- Membership creation, role changes, and removals write farm-owned audit events.
- The operations UI loads permissions for the selected farm and displays a farm switcher for multi-farm users.
- Role-boundary regression coverage now exercises every defined role against protected ASGI routes. The active farm membership role is authoritative even if the legacy global user role differs. Device inventory and calibration evidence are omitted from overview and JSON exports unless the membership has `view_devices`; corresponding UI tabs are permission-filtered. This narrows the exposed surface but does not replace a complete independent tenant/security review.
- Bidirectional ASGI tenant-isolation regression now checks cross-farm pond command/configuration/fault actions, alert acknowledgement, calibration, device registration/key rotation/revocation, membership changes, user lists, reports, and device-key telemetry. Handover requests containing a forged farm/pond ID remain pinned to the authenticated membership. These are focused regression cases, not exhaustive proof of commercial multi-tenant security.
- Stored-markup injection checks cover the operations dashboard's pond, alert, handover, device/calibration, report, access, and integrator views using hostile API fixture values in a real browser. The simulator event/pond renderers now escape dynamic content, the hardware lab event type is allowlisted, and chart labels use a risk-status allowlist. This is targeted regression coverage, not a substitute for a complete independent browser-security review or a deployed Content Security Policy assessment.
- Hash-based CSP coverage is checked for every inline script in `docs/**/*.html`; the policy allows the configured Render API and loopback hardware bridge without `unsafe-inline` or `unsafe-eval` in `script-src`. A live GET recheck on 8 December 2026 returned HTTP 200 with the hash-based CSP on both `https://pondiq.vercel.app/` and `/app/`; those responses also included HSTS, `nosniff`, frame denial and a strict referrer policy. The static Vercel response also emits `Access-Control-Allow-Origin: *`; this applies to the static frontend documents, not the API. The API CORS preflight was separately verified: `https://pondiq.vercel.app` received HTTP 200 with the exact allowed origin, while `https://example.com` received HTTP 400 without `Access-Control-Allow-Origin`.
- The ASGI API now emits HSTS (`max-age=31536000; includeSubDomains`) on normal and early 413 responses; the Caddy and Vercel profiles also set HSTS. A live GET of `https://pondiq-api-gg5w.onrender.com/api/health/ready` on 8 December 2026 returned HTTP 200 with HSTS, `nosniff`, frame denial, referrer policy and `Cache-Control: no-store`.

This is still an initial tenant-enforcement layer, **not a completed enterprise multi-tenant product**. Verified-email/account recovery flows, end-to-end MFA enrollment and login verification, farm creation/onboarding, scheduled off-host encrypted backups and recurring restore drills, broader two-tenant security assessment, and full independent security review remain open. The database now has an ordered `MIGRATIONS` registry, records applied versions in `schema_migrations` and `PRAGMA user_version`, applies pending migrations atomically under `BEGIN IMMEDIATE`, rejects inconsistent history, and refuses to start against a database version newer than the application supports. The registry currently contains v1 (baseline schema and legacy upgrades), v2 (actuator-feedback claim correction), v3 (reading provenance and device sequence idempotency), v4 (sensor identity and calibration evidence), v5 (reading salinity), v6 (human/device audit actor identifiers), v7 (MFA factor, pre-authentication challenge, and recovery-code persistence), and v8 (manual-reading provenance and consent-based pilot enquiries). Upgrade coverage now includes a frozen pre-registry v0 database from the original schema revision, upgraded through all eight current migrations with data-preservation and documented backfill assertions, alongside selected v3/v5/v6 upgrade-path tests, fresh-start, idempotency, and consistency checks. Independent frozen snapshots for each supported v1-v7 release and their real production data distributions remain outstanding. The TOTP, recovery-code hashing and MFA keyring primitives exist, but they are not yet connected to complete login/enrollment/recovery flows. A read-only `python -m backend.migrations status` and `python -m backend.migrations dry-run` CLI now reports applied history, pending versions, and consistency without modifying the database. SQLite now uses WAL mode, `synchronous=FULL`, and a bounded busy timeout. A verified online backup command is available with `python -m backend.backup create --source /data/pondiq.db --destination-dir /secure/backup/path`. A restore command now creates an integrity-checked copy at a separate destination using atomic publication and refuses overwrite by default. The no-overwrite path uses an atomic same-directory hard link to prevent a concurrent destination from being silently replaced. These commands do not schedule backups, encrypt or transfer them off-host, define retention, or verify tenant-level semantic consistency; those remain operator and engineering requirements. New audit writes now require a valid pond-owned farm or an explicit existing farm context; legacy orphan audit rows remain unassigned and are not attributed to a tenant without provenance. Keep the service private and do not onboard independent hatcheries until those items are complete. The unauthenticated `GET /api/overview` exposure is closed and regression-tested.

## Security blockers before any internet-facing deployment

- Local demo seed accounts share a published demonstration password. Production startup now disables demo seeding when `PONDIQ_ENV=production`; the one-time `python -m backend.bootstrap` command creates the first farm administrator on a new empty database. Never promote a seeded demo database into production, and never enable `--seed-demo-data` in production.
- New password hashes now use PBKDF2-HMAC-SHA256 with per-password random salts and a 310,000-iteration work factor; successful legacy logins are upgraded. Legacy fixed-salt SHA-256 verification remains temporarily enabled for migration and must be removed after all existing databases are migrated.
- Sessions expire after 12 hours and can be revoked through sign-out. Bearer tokens are stored server-side as SHA-256 verifiers; the operations browser keeps its raw bearer token only in page memory (not localStorage, sessionStorage, or cookies), so a reload requires a fresh sign-in. Logout clears the browser token and cached farm data even if the API is unreachable, but explicitly warns when server-side revocation could not be confirmed; the unrevoked server session then remains valid until expiry or another revocation event. A 401 response clears the active tenant context and cached protected data. Browser tests cover successful logout, failed logout transport, reload behavior, and session-expiry cleanup. A deployment that upgrades from the earlier plaintext-session build will require users to sign in again. Independent review of the browser authentication design, explicit session revocation policy, secure transport, and CSRF protection if cookie authentication is adopted remain outstanding.
- Device API keys are stored as SHA-256 verifiers (appropriate here because generated keys have high entropy), legacy plaintext keys are migrated on startup or first authentication, and newly issued keys are returned once. Admin/integrator device managers can rotate or revoke a key; both actions are audited and rotation invalidates the prior key immediately. A protected provisioning ceremony and device ownership controls remain production requirements.
- Baseline request and transport hardening is implemented: JSON bodies are capped at 1 MiB with malformed/truncated payload rejection; responses include `nosniff`, frame denial, referrer and permissions policies; JSON responses are non-cacheable; wildcard CORS is removed for the same-origin UI/API; static-file path containment uses resolved-path checks. Backend-served HTML pages now receive a hash-based script Content Security Policy (no inline-script wildcard); style attributes remain allowed for the current UI. CSV text cells are neutralized against spreadsheet-formula injection. The GitHub Pages static host does not receive these backend response headers and needs a separately reviewed host-level CSP strategy. These controls do not replace a production reverse proxy, TLS, WAF, or an independent security assessment.
- Login throttling uses Redis sorted-set sliding windows (8 failed attempts per IP/username and 30 per IP per 15 minutes) and is shared across application instances. Redis is isolated on a backend-only Compose network, is required in production, and login fails closed with HTTP 503 if the limiter is unavailable. The 64 MiB Redis instance uses `noeviction`, so memory exhaustion fails closed rather than silently dropping limit keys. Redis is intentionally ephemeral; a Redis restart clears the 15-minute counters. Forwarded client IPs are trusted only when the direct peer belongs to `PONDIQ_TRUSTED_PROXY_CIDRS`; the Compose profile now restricts this to the configured Caddy address as a single `/32`, rather than trusting every container on the front-network subnet. The `/api/health/ready` probe checks the database and verifies Redis liveness plus the actual atomic reserve/release Lua scripts used by login throttling. It uses unique short-lived probe keys, clears them after the check, and fails closed if the Redis script permissions are insufficient. HTTP access logs emit structured JSON with request IDs and omit query strings; expand this into security-event logging, monitoring/alerting, dependency scanning, and CSRF protections if cookie authentication is adopted. The user directory requires administrator permission. The demo reset endpoint is available only in non-production environments, and the reset method independently refuses production execution. The operations app and simulator no longer auto-login; simulator telemetry streaming requires an explicit account with an appropriate permission.
- Continue adversarially testing farm-level tenant isolation for every query, mutation, export, device-ingestion path, and error path; role checks alone are not tenant isolation.
- The production container uses FastAPI/Uvicorn behind Caddy and Redis for shared login throttling. Keep the ASGI service private behind the proxy and Redis private to the backend network; the standard-library server is retained for local development only.

## Delivery phases

### Phase 1 — Prototype correctness
- Validate controller configuration before applying automatic control.
- Test threshold boundaries, invalid sensor values, stale readings, and fault behavior.
- Run backend tests, browser JavaScript syntax checks, and an ESP32 firmware build in CI.
- Label synthetic values and simulated commands consistently in the interface.
- Remove claims that a command is physically confirmed unless independent feedback exists.

### Phase 2 — Operational workflow
- Complete alert acknowledgement, assignment, escalation, recovery verification, and closure.
- [x] Add risk-prioritised pond sorting and reading-age/source indicators to the operations worklist.
- [x] Show the latest recorded calibration timestamp and flag devices without a recent calibration record in the device table; do not infer a due date without a configured sensor-specific interval.
- [ ] Add configurable calibration intervals, calibration-due alerts, and deeper device diagnostics.
- Add mobile-first operator workflows and Kannada/English localisation.
- Add audit-safe exports and shift handover review.

### Phase 3 — Security and deployment
- [x] Add farm-membership tenant selection and tenant-scoped authorization for the current API resources and operations; commercial multi-tenant readiness remains incomplete.
- [x] Add session expiry/revocation, PBKDF2 password hashing, hashed device credentials, permission-checked membership administration, and Redis-backed shared login throttling.
- [x] Add the single-node TLS reverse-proxy deployment scaffold, ordered SQLite migrations, integrity-checked local backup/restore commands, and migration CLI.
- [ ] Add verified invitation/account recovery, MFA, managed secret rotation, encrypted off-host scheduled backups, recurring restore drills, and operational monitoring/alerting.
- [x] Add Playwright Chromium end-to-end coverage for the five guided simulator presets, hysteresis boundary, fault/recovery, simulated command controls, unauthenticated operations sign-in UI, and mobile simulator layout.
- [x] Add Python/ASGI API integration coverage, Docker/Caddy smoke tests, and ESP32 firmware compilation to CI.
- [ ] Add dependency/security scanning, firmware build artefact retention, broader historical-migration fixtures, and an independent security assessment.
- [x] Keep the backend deployment profile separate from the static GitHub Pages demo; no deployment is performed by the current PR workflow.

### Phase 4 — Physical hardware (post-MVP, not required for this demo)
- Select a supported DO probe and interface based on the actual water conditions and maintenance capability.
- Implement calibration records, temperature compensation where required by the instrument, freshness checks, plausibility checks, and sensor diagnostics.
- Validate the sensor against a suitable reference instrument across the intended operating range.
- Add isolated relay/contactor hardware, independent state feedback, electrical protection, watchdog behavior, and manual emergency control.
- Start in read-only observation mode. Do not automate live aeration until a site-specific hazard review and supervised commissioning are complete.

### Phase 5 — Field pilot and evidence
- Run a supervised pilot across representative ponds and operating conditions.
- Measure data completeness, sensor agreement, alert precision, acknowledgement time, recovery time, device uptime, aerator runtime, energy use, and operator workload.
- Compare against the farm's existing operating process.
- Publish only measured results, with sample size, dates, instruments, and limitations.

## Exit criteria for a real-world pilot

- [ ] Sensor model, calibration method, and reference comparison documented.
- [ ] Device identity and credential rotation tested.
- [ ] Network-loss behavior and local buffering tested.
- [ ] Independent aerator feedback verified.
- [ ] Electrical and operational safety review signed off.
- [ ] Alert acknowledgement and escalation tested with operators.
- [ ] Backup and restore drill completed.
- [ ] Observation-only pilot completed and results reviewed.
- [ ] Thresholds approved by qualified site personnel.

## Latest verified engineering status — 6 December 2026

The hosted evaluation deployment was rechecked on 6 December 2026. API readiness returned HTTP 200. The first farm and administrator were provisioned successfully through the one-time bootstrap endpoint (HTTP 201); subsequent bootstrap requests return HTTP 404 after bootstrap was disabled. The hosted Redis-backed login limiter was verified independently: invalid credentials returned HTTP 401 and repeated failed attempts for a disposable username returned HTTP 429 with `Retry-After`. The actual administrator login then returned HTTP 200 with role `admin`; `/api/auth/me` returned HTTP 200 and matched the authenticated administrator; logout returned HTTP 200. No password or bearer token was logged. These checks verify authentication/session lifecycle, but do not yet validate every authenticated farm workflow. Latest local test evidence from the PR branch after the simulator update: 125 passed and 9 skipped in 42.70 seconds. Subsequent isolated Docker-backed runs passed 8 PostgreSQL backend and Redis rate-limiter integration tests (0.49 seconds) and 4 PostgreSQL backup/restore tests (1.34 seconds) using a disposable PostgreSQL 16 instance and containerized `pg_dump`/`pg_restore` clients. This verifies the application backup/restore path against a local disposable database; a hosted Neon restore drill, encrypted off-host schedule, and retention policy remain outstanding. A local PlatformIO ESP32 firmware build completed successfully.

GitHub Actions run #498 for commit `d37d6feb96f062871a20fd932a4764ccd681863e` completed successfully: Python unit/integration and Chromium tests, JavaScript syntax checks, Compose validation, production image build, Caddy validation, Compose/Redis and production-container smoke tests, and ESP32 firmware compilation all passed. The deployment job was skipped by design. This result applies to that exact commit; later commits require their own CI run.

The latest continuation also serializes the schema-version read under SQLite's `BEGIN IMMEDIATE` reservation, serializes empty-database demo seeding, makes the migration CLI follow `PONDIQ_DB_PATH` by default, and restricts the Compose app's trusted proxy to the configured Caddy address as a single `/32`. Regression tests cover concurrent startup/seeding, migration CLI path selection, and the multi-farm reset guard. ASGI regression coverage for cross-farm alert, calibration, device administration, and report access is present in the branch; GitHub Actions runner startup failures currently prevent a fresh CI validation. The simulator now advances its diurnal model in deterministic five-minute substeps at 1x/5x/15x speed, avoiding skipped sunrise/sunset and controller transitions when accelerating time. Streaming labels are storage-neutral because the hosted API uses PostgreSQL while local development may use SQLite. Browser regression coverage verifies all three simulation speeds and the synthetic-data boundary.

## Current engineering change in this branch

The operations worklist now sorts ponds by fault/critical/warning/normal risk, then oldest observation, and displays reading age and reported source. The UI explicitly labels the prototype data boundary and avoids describing software aerator commands as verified physical relay states. The control engine now rejects non-finite, reversed, overlapping, or out-of-range hysteresis thresholds in AUTO mode and enters its existing fault-hold path. New unit tests cover invalid and valid custom threshold configurations. Password hashing now uses PBKDF2 with random salts for new hashes and upgrades legacy hashes after successful login. The UI no longer embeds the shared demo password and requires explicit sign-in; sessions expire after 12 hours and can be revoked. User-directory and demo-reset endpoints require administrator permission. Device API keys are stored as one-way hashes, shown once at issuance, and can now be rotated or revoked through permission-checked, audited endpoints. Tests verify that rotation invalidates the previous key and revocation blocks future device authentication. CI is extended to run on pull requests and to check Python unit/integration tests, Playwright Chromium browser flows, browser JavaScript syntax, container/Caddy smoke tests, and the PlatformIO ESP32 build before a main-branch deployment. The Playwright tests run against the static documentation host without credentials, backend, Redis, or physical hardware.


## Login abuse protection (engineering branch)

- Password-login failures are limited with a 15-minute sliding window: up to 8 failed attempts for the same normalized username from one client IP, and up to 30 failed attempts per client IP across usernames.
- Blocked attempts receive HTTP 429 and a `Retry-After` header. A successful login clears that IP/username failure bucket; the broader IP bucket expires naturally.
- The production Compose profile uses Redis sorted-set sliding windows as shared atomic state across application processes. Redis is private to the backend network and required at startup; login fails closed if it is unavailable. Redis is ephemeral, so counters reset on Redis restart. Trusted proxy handling is restricted to configured CIDRs. This is a shared rate limiter, not a substitute for MFA, WAF/edge controls, credential-stuffing detection, or security monitoring.
- This does not replace MFA, verified account recovery, credential-stuffing detection, edge/WAF controls, or security monitoring.


## Request-boundary hardening (engineering branch)

The backend now enforces a 1 MiB maximum JSON request body, rejects malformed lengths, truncated bodies, and non-object JSON payloads, and returns HTTP 413 for oversized requests. The latest self-hosted deployment profile keeps the application port private behind Caddy TLS termination; it remains a controlled single-node evaluation scaffold. JSON responses are marked `Cache-Control: no-store`. Static pages receive a hash-based Content Security Policy: inline scripts are authorized by per-document SHA-256 hashes, inline event-handler attributes are blocked, and `connect-src` is limited to the configured API origin plus the loopback hardware bridge. Inline styles remain allowed for the current UI's style attributes. Vercel headers are mirrored at the repository and `docs/` roots and regression-tested against every inline script. Responses also include baseline browser security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and a restrictive `Permissions-Policy`).

The hosted frontend and API are separate origins. Render's `PONDIQ_ALLOWED_ORIGINS` is configured for the exact production frontend origin `https://pondiq.vercel.app`; a live preflight accepts `POST` with `Authorization`, `Content-Type`, `X-Farm-ID`, and `X-Device-Key`, while an unlisted origin receives HTTP 400 without `Access-Control-Allow-Origin`. Credentials are disabled, methods are limited to `GET`, `POST`, and `OPTIONS`, and wildcard origins are rejected. Configuration now rejects paths, embedded credentials, malformed origins, and plain HTTP origins in production while normalizing a trailing slash/default port. Vercel preview origins are intentionally not allowlisted by default. Self-hosted deployments must configure their own exact HTTPS frontend origin; do not restore `Access-Control-Allow-Origin: *`. These controls do not replace TLS, a production reverse proxy, WAF/rate limiting, or a security assessment.


Static file serving also uses path-aware containment checks to prevent traversal into sibling directories whose names share the documentation directory prefix. This is covered by a regression test. The standard-library HTTP server remains a development/legacy entry point. The self-hosted profile uses FastAPI/Uvicorn behind Caddy, with Redis-backed shared login throttling. The deployment scaffold still requires operational hardening and independent security review before public production use.


## Tenant-owned audit event invariant (engineering branch)

New audit writes now require an existing farm context. Pond-linked events derive their tenant from the pond record; if a caller supplies a farm ID as well, it must match the pond's owning farm. Events for unknown ponds, unknown farms, or without either farm or pond context are rejected before insertion. Regression tests cover missing context, invalid pond references, cross-tenant mismatches, and valid farm-level events.

Historical audit rows that cannot be associated with a farm remain unassigned and are not surfaced in a tenant's audit view. They must be reviewed during a controlled migration; they are never guessed into a tenant. New authenticated human events now persist `actor_user_id`, and device-key telemetry events persist `actor_device_id`; the append helper validates that the identified actor belongs to the event farm. Historical and seed events retain null actor IDs because identity is not guessed from display names. The application exposes no audit-edit endpoint and writes events in the same transaction as consequential mutations, but database administrators can still alter records; this is not a tamper-evident or externally immutable audit ledger. Tamper evidence and independently retained audit copies remain production gates.


## Account password changes — implementation boundary

The ASGI API exposes authenticated self-service password changes at `POST /api/auth/change-password`. The caller must provide the current password, a new password of 12–200 characters that differs from the current value, and a valid active farm membership for the selected tenant. The password hash is account-global; the operation retains the current bearer session, revokes every other active session, and writes `ACCOUNT_PASSWORD_CHANGED` once for every current farm membership using that membership's role. All tenant audit writes share the same database transaction as the password update and session revocation. If any tenant audit write fails, the password update, all audit inserts and all session deletions roll back together. SQLite and PostgreSQL integration tests cover successful multi-farm auditing, role attribution, secret non-disclosure, session revocation and rollback on a later tenant audit failure. A failed current-password check or invalid new password leaves the account and sessions unchanged.

Successful login and logout now also write tenant-scoped `ACCOUNT_SESSION_CREATED` and `ACCOUNT_SESSION_REVOKED` audit events for each current farm membership. The session row change and corresponding audit events share one transaction: if any audit write fails, login does not leave a session behind and logout does not revoke a session without its audit record. Test coverage verifies that bearer tokens and passwords are not included in these event details. Failed login attempts remain represented by the rate limiter rather than the tenant audit ledger.

These are authenticated password-change and session-revocation paths; they are **not account recovery**. Migration v7 provides dormant MFA persistence tables, and `backend/mfa.py` provides RFC 6238 TOTP, AES-GCM seed encryption/keyring, and one-time recovery-code primitives. The primitives are not connected to end-to-end enrollment, login challenge, persisted replay prevention, recovery-code consumption, or account-recovery routes/UI. No verified reset token, verified email/SMS delivery, or administrator break-glass recovery flow is implemented. MFA remains unavailable; no partial enrollment or challenge control is exposed. The remaining policy and key-custody blockers are recorded in `docs/security-operations-audit.md`. Do not claim MFA or account recovery readiness.


## Latest verified engineering status — 8 December 2026

### Tinkercad Arduino Uno logic demo

The signed-in circuit `PondIQ - Water Quality Response Logic Demo` was directly rechecked at <https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard>. The canonical tab contains the 3,882-character PondIQ sketch (SHA-256 `f0856c8cd62b27f3d56b7e6bddf6ca744d8b8bbe72bed6d84494fc11bd0b7b28`), seven devices, 12 wire objects and seven electrical nets; collaboration pending operations were zero and connection status was `ok`. The simulation remained running at potentiometer position 0.85 (~7.65 mg/L synthetic input), AUTO, fault NO, command OFF. Live Serial Monitor checks passed for low-input ON, high-input OFF, hysteresis hold, manual override hold, return to AUTO, sensor-fault hold and fault clear. Captures are stored in `docs/demo/evidence/tinkercad/`. The project URL is an owner/editor link; public read-only sharing is not verified. The potentiometer is not a DO probe and the green LED is a software command indicator only.

### Automated and deployment validation

The complete prescribed suite was rerun with temporary, disposable PostgreSQL 16 and Redis 7 services, and temporary `pg_dump`/`pg_restore` wrappers:

- `./tools/run_integration_tests.sh` with an activated Python 3.15.2 `.venv`: **275 tests passed, zero skipped, zero failures** (80.040 seconds). This includes the frozen pre-versioned v0→v8 schema upgrade, SQLite and PostgreSQL multi-farm password-change audit/rollback tests, tenant-scoped login/logout audit and transaction rollback tests, PostgreSQL remote TLS policy checks, request-log correlation/duration/route-template redaction/secret-redaction coverage, hardware-bridge fault-settle regression, PostgreSQL persistence, a real custom-format backup/restore into a per-run unique restore database, Redis shared login-rate-limiter and Lua-readiness tests, and Playwright Chromium tests. The harness verified localhost-only ephemeral ports and tmpfs-only PostgreSQL/Redis storage, then removed its two labelled containers and private temporary directory. Focused verification also passed: SQLite session lifecycle **9/9**, disposable PostgreSQL multi-farm password-change audit/rollback **1/1**, and database migration tests **13/13**.
- The basic README command `env -u PONDIQ_TEST_POSTGRES_URL -u PONDIQ_TEST_REDIS_URL python -m unittest discover -s tests -v` ran **269 tests, skipped 10 PostgreSQL/Redis integration tests, and had zero failures** (78.994 seconds). The full integration command runs those services and client tools automatically.
- Focused password-audit regressions: SQLite session lifecycle **9/9 passed** (2.497 seconds); the disposable PostgreSQL multi-tenant audit/rollback test **1/1 passed** (0.742 seconds). The PostgreSQL test verifies a real first tenant audit insert rolls back when the next tenant audit fails, then verifies the successful two-tenant write and cleans up its unique test records.
- Final static checks on the feature worktree: `python -m compileall -q backend tools tests hardware/esp-emulator`, `python -m pip check`, `bash -n tools/run_integration_tests.sh`, `git diff --check`, and synchronized `vercel.json` / `docs/vercel.json` parity all passed.
- Operations-app form labelling was corrected across field readings, pond configuration, handovers, calibration, device registration, access provisioning and telemetry ingestion. A static contract test checks all 43 explicit `label for` targets and unique IDs; a Chromium browser test signs in and checks the rendered controls on five operations tabs. The changed inline app script's SHA-256 CSP hash was refreshed in both synchronized Vercel config files; the CSP contract test passes. This is targeted form-control labelling coverage, not a full WCAG 2.2 AA audit.
- `python -m compileall -q backend tools tests`, shared JavaScript syntax, and extracted app/simulator inline JavaScript syntax all passed in the preceding checkpoint. The Psycopg binary dependency was updated from 3.2.9 to 3.3.9 because the prior pin did not install on the workstation's Python 3.15; binary wheels were confirmed for Python 3.15 and the GitHub workflow's Python 3.11. The current checkpoint additionally has passing focused auth/TLS/log tests and the 275-test full harness, including all-farm password-change auditing on both SQLite and PostgreSQL, the frozen v0→v8 migration fixture, and Redis Lua-readiness probing.
- `pio run -e esp32s3_emu` completed successfully (ESP32-S3 firmware profile; separate from Tinkercad Uno). The live emulator fault-recovery sequence was re-run directly through the feature-worktree bridge source: low DO commanded the virtual output ON; injected fault held ON; high DO during fault continued to hold ON; clearing the fault in AUTO returned the output OFF. Final emulator state was connected, AUTO, fault clear, high synthetic DO and virtual output OFF. No physical actuator was connected or enabled.
- Docker production image build, `PONDIQ_DOMAIN=example.com docker compose config --quiet`, and Caddy validation passed. Caddy emitted a non-blocking formatting warning.
- Isolated Compose Redis+app smoke reached a healthy app and Redis PING. The rebuilt Python 3.11 production image (Psycopg 3.3.9) also passed a hardened smoke in an internal-only network: read-only filesystem, dropped capabilities, `no-new-privileges`, tmpfs-only `/data` and `/tmp`, Redis dependency, healthy Docker probe, `/api/health/ready` HTTP 200 and `/app/` hash-based CSP. No host port was published; the app/Redis containers and temporary network were removed.
- Live deployment recheck: Vercel landing/app HTTP 200 with CSP and HSTS; hosted API readiness HTTP 200 with HSTS and no-store. The exact production frontend origin received API CORS preflight HTTP 200; an unlisted example origin received HTTP 400 without an allow-origin response.
- Migration CLI status and dry-run were executed read-only. This clean worktree had no local `backend/pondiq.db`; status correctly reported a new database, current version 0 and registry latest version 8. No migration was applied to an existing database.

The above is local engineering evidence, **not a declaration of production readiness**.

### PR #8 hosted checks — 8 December 2026

PR [#8](https://github.com/PSP-YN/PondIQ/pull/8) remains open and unmerged on `feature/pond-tinkercad-canonical-sync-20261208`. The Vercel Preview deployment status was successful on the preceding PR head; the commit author matches the authenticated Vercel project member. Live Vercel CSP/HSTS, hosted API readiness/HSTS, and exact-origin CORS preflight checks returned the expected results.

GitHub Actions is **externally blocked before runner allocation**, not failing application tests. For each failed job below, GitHub reported `runner_id=0`, an empty runner name, no workflow steps (`steps=[]`), and a failure within approximately 2–3 seconds. The job log endpoint returned `BlobNotFound` because no runner log was produced:

- Run #617 (`47931073087`), initial head `87467326`: jobs `147019330516` and `147019650277` (two attempts).
- Run #618 (`47931346548`), PR head at attempt time `d42dd0f`: jobs `147020287862` and `147020701736` (two attempts).
- Run #619 (`47931555757`), `workflow_dispatch` on PR head at attempt time `d42dd0f`: job `147021047665`.
- Run #620 (`47937432958`), PR head at attempt time `f466d92`: job `147041705990` (attempt 1); failed before runner assignment with `runner_id=0` and `steps=[]`.
- Run #621 (`47937802030`), PR head `87960fde`: job `147042994193`; failed before runner assignment with `runner_id=0`, empty runner name and `steps=[]`; the log endpoint returned `BlobNotFound`.

All attempts ended before a runner was assigned; no tests executed in hosted CI. The same result on PR and manual-dispatch triggers indicates a GitHub-hosted runner/account entitlement blocker. Do not report this as a code/test failure or green CI. No extra GitHub token scopes, billing changes, payment methods, or self-hosted runners were configured.

Review services did not provide a full independent review: CodeRabbit posted a summary-only walkthrough with no inline findings and excluded the nine PNG evidence files through its path filter. Octopus Review reported that the organization had exhausted its review credits and did not produce a technical review. Independent human security review remains outstanding.

### Remaining release blockers / scope limits

- No physical DO probe has been bench-validated; no calibration/reference comparison or longitudinal field dataset exists.
- No supervised field pilot, independent customer validation, paying customer, signed contract or validated pricing exists. The Mysuru plan remains a proposed 90-day research programme; its targets are not results.
- MFA persistence and cryptographic primitives exist but the end-to-end enrollment/login/recovery flows are not integrated. Enrollment policy, verified account recovery, break-glass recovery and production encryption-key custody remain open. See `docs/security-operations-audit.md`.
- SQLite and PostgreSQL backup utilities are locally tested; remote PostgreSQL app and backup connections now reject TLS downgrade modes. Encrypted scheduled off-host backups, retention, hosted restore drills and operational ownership remain open. See `docs/runbooks/backup-operations.md` (operator procedure template only).
- Request logs now include correlation IDs, duration and status severity without request bodies or auth secrets. Readiness still checks only database query and Redis PING; service monitoring, metrics, alert routing, SLOs, incident response and tamper-evident external audit retention remain open.
- Browser tests cover key operability, keyboard-operable pond cards, mobile overflow, XSS and simulator behavior. A full WCAG 2.2 AA audit (including a screen-reader review and automated accessibility scan) has not been completed.
- Broad multi-tenant regression coverage exists, but it is not an independent security assessment. Historical migration fixtures, dependency scanning, credential/account lifecycle hardening and operational runbooks remain work items.
- No physical aerator actuation, independent actuator feedback or electrical/operational safety sign-off is validated. Production actuation remains disabled by default.
