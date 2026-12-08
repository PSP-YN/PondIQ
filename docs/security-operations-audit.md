# PondIQ security and operations audit

**Audit date:** 8 December 2026
**Scope:** feature branch `feature/pond-tinkercad-canonical-sync-20261208`, PR #8
**Method:** route-to-persistence source inspection, schema/migration review, existing adversarial tests, targeted regression tests, and local integration validation. This is an engineering audit, not a penetration test, third-party security assessment, or production certification.

## Executive result

The reviewed authentication and tenant boundaries have a useful security foundation: salted PBKDF2 password hashes, hashed opaque bearer sessions, 12-hour expiry, active-user checks, dynamic farm-membership role resolution, fail-closed shared login throttling in production, tenant-pinned device credentials, and transaction-scoped audit events for consequential mutations. This checkpoint adds successful login/logout audit events, requires TLS for remote PostgreSQL application and backup connections, and extends request logs with duration and severity.

No complete MFA, account recovery, scheduled backup service, off-host storage, monitoring/alerting, or SLO implementation is claimed. Production readiness remains blocked.

## Threat model and reviewed paths

| Asset | Threat | Existing control / finding |
|---|---|---|
| User credentials | Database disclosure or offline guessing | New passwords use PBKDF2-HMAC-SHA256 with per-password random salts and 310,000 iterations. Legacy hashes remain temporarily accepted and are upgraded after successful authentication. |
| Browser sessions | Token disclosure or replay | Random 192-bit bearer token; SHA-256 digest stored in `sessions`; 12-hour expiry; user active flag and membership checked on authenticated requests. Frontend keeps the token in memory rather than browser storage. A compromised browser/XSS can still steal an in-memory bearer token. |
| Session revocation | Stolen or stale session remains usable | Logout deletes the hashed session. Password change requires a current farm membership, revokes every other session account-wide and keeps the current session. Its audit event is written in every current tenant under that tenant role. Membership removal revokes all sessions for that user so a later re-add cannot revive an old tenant context. |
| Login abuse | Brute force and credential stuffing | Shared Redis sliding-window limiter in production: 8 attempts per normalized username/IP and 30 attempts per IP in 15 minutes; returns 429/Retry-After and fails closed when Redis is unavailable. It is not a WAF or MFA substitute. |
| Tenant data | Guessing another farm's resource IDs | `X-Farm-ID` must belong to the authenticated user's membership set. Routes resolve current membership role and check pond, alert, and device ownership. Reverse-direction tenant tests cover foreign pond, alert, device, calibration, key, membership and report access. |
| Role escalation | Stale global role or unauthorized permission | Per-request role is read from `farm_memberships`, not the legacy global user role. Route permissions are checked on the server. Admin membership managers are permitted to assign the declared role set; independent review of business role policy remains advisable. |
| Device credential theft | Raw key database leakage or key reuse | Device API credentials are high entropy, stored as one-way hashes, returned once, and have audited rotate/revoke operations. Device-key telemetry is bound to the registered device and pond and cannot set control/fault fields. |
| Telemetry spoofing/replay | Cross-pond submissions, altered packet replay, stale/synthetic data | Device ownership and registered sensor identity are checked; `(device_id, sequence_id)` is idempotent and a different payload reusing a sequence returns 409. Stale, delayed, out-of-order, synthetic, invalid and unverified observations remain labelled. This does not establish probe accuracy or source authenticity beyond possession of the device key. |
| Audit integrity | Missing actor trace or modification by privileged DB operator | Tenant ownership and actor membership are validated on new audit writes. Consequential changes share a transaction with the audit write. The audit table is not tamper-evident or externally immutable; a database administrator can alter it. |

### Authentication and session lifecycle

- **Password verification:** `backend/database.py` supplies salted PBKDF2-HMAC-SHA256 verification and the legacy upgrade path. Login returns a generic invalid-credentials response for unknown/inactive users and bad passwords.
- **Session creation:** `backend/server.py:PondIQApp.login` creates a random opaque bearer token, persists only its SHA-256 digest and a 12-hour expiry, and now writes `ACCOUNT_SESSION_CREATED` for each current farm membership in the same transaction. Audit details contain expiry only, never the bearer token or password.
- **Expiry and revocation:** `authenticate_token` rejects absent, expired, or inactive-user sessions. Logout now deletes the session and writes `ACCOUNT_SESSION_REVOKED` in one transaction for each current farm membership. A failed audit write rolls back session creation or revocation; regression tests cover both cases.
- **Password change:** the authenticated self-service route requires the current password, a different 12–200 character new password, and a currently active selected farm membership. Because the password is account-global and revokes sessions globally, it writes `ACCOUNT_PASSWORD_CHANGED` in every current farm membership using that farm's role. The password hash update, deletion of other sessions and all tenant audit inserts share one transaction; any audit failure rolls the entire operation back. SQLite and PostgreSQL regressions verify per-tenant records, role attribution, token/password non-disclosure, revocation and rollback after a later tenant audit insert fails. This is not a reset/recovery flow.
- **Cookies and CSRF:** the reviewed API uses an explicit Authorization bearer header, not an ambient auth cookie; CORS disables credentials and allows only configured exact origins. Consequently the usual cookie-based CSRF precondition is absent. This does not protect against XSS, malicious extensions, browser compromise, or a leaked bearer token. The frontend's in-memory token is not a substitute for a future CSP/XSS and device-security assessment.
- **Invite/member lifecycle:** account creation is administrator-provisioned with a password supplied to the API; there is no invite delivery, verified email enrollment, password-reset token or self-service account recovery. Role changes are dynamically effective. Removing a membership revokes all sessions for the user.
- **API tokens:** no general long-lived user API-token management surface was found. Device credentials are a distinct scoped mechanism with hash-at-rest, one-time display, rotation and revocation.
- **Audit coverage:** login and logout are tenant-audited in every current membership. Password changes are account-global and now generate an actor-linked event in every current farm membership; membership and device operations also retain actor-linked audit events. Failed login attempts remain in the limiter, not the tenant audit ledger, to avoid high-volume credential and identity data in that ledger.

### MFA decision

**MFA is not integrated and will not be represented as available.** Migration v7 has dormant tables for active/pending factors, pre-auth challenges and recovery codes. `backend/mfa.py` implements TOTP, AES-GCM keyring encryption and high-entropy one-time recovery-code primitives, but those are not connected to login or account lifecycle routes.

A safe complete implementation needs the following policy and operational decisions before it can ship:

1. Decide which accounts must enroll (all accounts, farm admins only, or policy-defined groups), the enrollment grace period, and the behavior for existing sessions during enforcement.
2. Establish secure operator key provisioning, backup, rotation and recovery for `PONDIQ_MFA_ENCRYPTION_KEYS` and `PONDIQ_MFA_ACTIVE_KEY_VERSION`. A lost encryption key must not silently disable protection or make every factor unrecoverable.
3. Add current-password reauthentication, an encrypted pending seed with a short expiry, confirmation before enablement, and a transactionally persisted TOTP counter. The accepted time-step must advance atomically to prevent concurrent replay.
4. Create a short-lived, hashed, one-use pre-auth challenge. Password login for an MFA-enabled user must not issue a normal session until a valid TOTP or recovery code has been consumed.
5. Rate-limit challenges independently, cap failed attempts, expire and consume challenges atomically, and ensure TOTP/recovery attempts cannot race across concurrent workers.
6. Generate and display recovery codes once; store only salted hashes; consume one code once; make rotate/reissue invalidate all prior codes. Define a tested lost-device and administrator break-glass process that does not become an MFA bypass.
7. Add reauthenticated disable/rotate routes, session revocation policy, complete audit events, browser settings/challenge UI, accessibility and recovery tests.

No user-facing MFA switch or partial login challenge was added. The unresolved enrollment policy, verified account recovery and production key-custody/runbook are blockers, not implementation details to guess.

## Backups and recovery

### What exists and was inspected

- **SQLite:** `backend/backup.py` performs SQLite's online backup, integrity and foreign-key checks, creates temporary files with mode 0600, and atomically publishes without overwriting an existing backup by default. Restore verifies source and restored copies and requires explicit `replace=True` to overwrite a destination. This is a local file capability, not encryption.
- **PostgreSQL:** `tools/postgres_backup.py` runs custom-format `pg_dump`, validates the archive with `pg_restore --list`, uses a short-lived mode-0600 pgpass file, and has a separately confirmed restore path using a single transaction. Local integration tests restore to a unique disposable database.
- **Transport hardening added in this checkpoint:** application connections in `backend/postgres.py` and dump/restore URL parsing now default remote PostgreSQL endpoints to `sslmode=require`, reject remote `disable`, `allow` and `prefer`, and preserve explicit local loopback development modes. `require` encrypts transport but does not authenticate the server hostname/CA; production operators should configure `verify-full` with a trusted CA where supported.
- **Persistence paths:** self-hosted Compose mounts the app data volume and a local `./backups:/backups` directory. The hosted evaluation deployment uses managed PostgreSQL and Redis; no scheduled job or managed-provider backup configuration was verified in this audit.

### What is not implemented or proven

There is no configured backup schedule, retention/deletion policy, off-host destination, client-side archive encryption, backup-failure alert, hosted Neon restore drill, or accountable recovery operator. File permissions and TLS are not encryption at rest. A locally successful disposable PostgreSQL restore is not evidence that a hosted backup exists or can be recovered.

The provider-neutral operator procedure is in [Backup and restore operations](runbooks/backup-operations.md). It is guidance, not a configured scheduler or off-host pipeline. The operator must choose the destination, key custody, retention, RPO/RTO, alerts and restore owner before G3/G5 can pass.

## Observability and operations

- **Correlation:** each ASGI request receives a cryptographically random 16-byte request ID, returned as `X-Request-ID`.
- **Structured logs:** `pondiq.access` logs JSON with request ID, method, path, response status/bytes, client IP and (now) duration. 4xx records are warnings and 5xx records errors. Unhandled exceptions log request ID and exception type, not the exception text, request body, Authorization header, passwords or device keys. Oversized-request early responses are logged as warnings.
- **Privacy:** client IP is logged and is personal data in many jurisdictions; operators must restrict log access and define retention/deletion. The `path` field is the matched route template, not the raw URL, so resource IDs and capability-like path parameters are not copied into logs. Unmatched and pre-routing rejected requests use `<unmatched>`. Query strings, headers, payloads and credentials are omitted.
- **Health/readiness:** `/api/health` is a liveness response. `/api/health/ready` checks a database query and verifies Redis liveness plus the same atomic reserve/release Lua scripts used by login throttling. The probe uses unique short-lived keys, clears them after the check and fails closed when Redis ACLs deny the scripts. It does not test dependencies beyond the database and Redis or prove backup/restore capability.
- **Metrics/alerts/SLOs:** no application metrics endpoint, external synthetic monitoring, alert routing, defined SLO/error budget, incident rota or alert-driven recovery procedure was found. The request logs provide correlation, not monitoring by themselves.

## Tests and verification for this checkpoint

The code changes are covered by:
- Login/logout and password-change audit assertions, secret non-disclosure, and rollback tests when a later tenant audit append fails (SQLite and PostgreSQL).
- Remote PostgreSQL TLS default, downgrade rejection, accepted TLS modes, duplicate-`sslmode` rejection, local-loopback behavior, and application-connection policy tests.
- Request log correlation, duration, status, route-template redaction and secret-redaction checks; hardware-bridge fault-action timing regression.
- Existing session expiry, hashed bearer token, password-change/revocation, tenant-isolation, role-matrix, device ownership, telemetry provenance/idempotency, PostgreSQL backup/restore and Redis throttling tests.

The focused SQLite session lifecycle suite passed **9/9**; the focused disposable PostgreSQL multi-farm password-change test passed **1/1**. The full disposable integration harness passed **275 tests, 0 skipped, 0 failed** (80.040 seconds); the Quick Start suite ran **269 tests, skipped 10 PostgreSQL/Redis integration tests, and had 0 failures** (78.994 seconds). The full run includes the frozen pre-versioned v0→v8 upgrade regression and Redis Lua-readiness probe tests. The live firmware fault-recovery sequence also passed when called directly through the feature-worktree bridge source. GitHub Actions hosted runner entitlement and external review availability are tracked separately; a pre-runner failure is not an application test failure.

## Release impact

This audit does **not** mark PondIQ production-ready. MFA and recovery, encrypted scheduled off-host backups and hosted restore drills, monitoring/alerting/SLOs, independent security review, full WCAG 2.2 AA review, physical probe calibration, field consent/pilot evidence and any physical actuator safety approval remain open. Production actuation defaults are not changed by this checkpoint.
