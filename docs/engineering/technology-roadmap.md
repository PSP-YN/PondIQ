# PondIQ — Technology and enterprise engineering roadmap

This document defines a staged architecture from the current prototype to a maintainable, secure, multi-site product. It is a target architecture, not a claim that every component is already implemented.

## 1. Current architecture

| Layer | Current implementation | Current limitation |
|---|---|---|
| Web | Static HTML/CSS/JS; GitHub Pages | Static site is not a secure backend host |
| Operations UI | Browser application | Needs browser E2E, accessibility, localisation coverage |
| API | FastAPI ASGI application served by Uvicorn in the container; standard-library HTTP server retained for local development | Single worker and SQLite; no horizontal scaling or independent security certification |
| Persistence | SQLite | Single-node prototype, migration/backup maturity incomplete |
| Identity | Password hashes, expiring/revocable sessions, Redis-backed shared login throttling | Recovery, MFA, browser token-storage hardening incomplete |
| Tenancy | Farm membership and active-farm role resolution | Broad adversarial and cross-tenant testing still required |
| Device identity | High-entropy API keys, hashed verifiers, rotation/revocation | Provisioning ceremony, secure element/rotation policy, fleet lifecycle incomplete |
| Edge | ESP32 bench sketch | Potentiometer and LED; no real probe or motor control |
| Control | Deterministic hysteresis and input validation | Thresholds and fallback require site-specific engineering approval |
| CI | Python tests, JS syntax checks, PlatformIO build | Need E2E, SAST/dependency scanning, firmware artefacts, release signing |

## 2. Target logical architecture

```text
[DO / temperature / pH probes]
             |
     [Vendor adapter / edge gateway]
             |
 [Validation + calibration + timestamp]
             |
 [Local buffer + deterministic safety logic]
             |
      [Authenticated ingestion]
             |
 [API gateway / identity / tenant policy]
             |
 [Time-series store] ---- [Relational operational DB]
             |                         |
 [Rules / alert engine]          [Audit/event ledger]
             |                         |
 [Notification adapters]        [Reporting/export]
             \                         /
              [Operator web/mobile application]
```

The local safety controller must remain able to operate safely without cloud connectivity. Cloud services support visibility, records, configuration governance, and analytics; they must not become the sole emergency control path.

## 3. Engineering principles

- Explicit interfaces and versioned schemas.
- Device identity independent of user identity.
- Tenant scope enforced in the data-access layer, not only in the UI.
- Least privilege and deny-by-default authorization.
- Read-only observation before control.
- Idempotent ingestion and command handling.
- UTC timestamps, explicit units, quality flags, and source metadata.
- Store-and-forward edge operation.
- Immutable or append-only audit semantics for consequential events.
- Observable services with traceable incident identifiers.
- Reproducible builds, automated tests, signed releases, and rollback.
- No secrets in source code, browser bundles, or public demo data.

## 4. Backend evolution

### Near term
- Extract a documented API contract (OpenAPI or equivalent).
- Add schema validation, consistent error envelopes, pagination, and idempotency keys. The prototype now rejects malformed/non-object JSON and caps request bodies at 1 MiB; this is a baseline, not a substitute for per-route schema validation.
- HTTP access logs now emit structured JSON request IDs, method, path without query parameters, status, response size, and client IP. Extend this into security/domain event telemetry with farm and actor correlation; never log secrets.
- Keep browser/API access same-origin by default; if a separately hosted client is introduced, use an explicit CORS origin allowlist rather than wildcard access.
- SQLite now uses WAL, `synchronous=FULL`, a bounded busy timeout, and an integrity-checked online backup command. `PRAGMA user_version` and `schema_migrations` now track the v1 baseline, run baseline upgrades transactionally, and reject newer schemas. Add an ordered migration registry/CLI, off-host encrypted backup scheduling, retention/alerting, and tested restore drills.
- Complete tenant scoping for every query, mutation, export, background job, and audit event.
- Add concurrency tests and transaction boundaries for membership changes, alerts, and commands.

### Production service
- A first single-node production serving profile now runs FastAPI/Uvicorn behind Caddy TLS termination. It intentionally uses one worker because the current application owns one shared SQLite connection; login throttling is shared through Redis. The development HTTP server remains for local use.
- Before multi-worker or multi-instance deployment, redesign database connection/session lifecycle, add migration coordination, and load-test concurrency.
- Use managed PostgreSQL for multi-instance transactional workloads; add a time-series extension only if measured query needs justify it.
- Redis-backed sorted-set login throttling is now implemented and shared across instances; the Compose profile isolates Redis on a backend-only network and fails closed if it becomes unavailable. Retain this shared backend when scaling.
- Add secret manager/KMS, key rotation, encrypted backups, and environment separation.
- Add worker queue/outbox pattern for notifications and reliable asynchronous processing.
- Use a supported identity provider or complete secure account lifecycle: verified invitations, password reset, MFA, session revocation, recovery codes, and admin controls.
- Define SLOs, on-call ownership, incident response, retention, and disaster recovery.

## 5. Tenant and authorization model

Canonical ownership chain:
- Organisation/customer account.
- Farm/site membership.
- Pond.
- Device assignment to pond.
- Sensor/channel.
- Observation and quality record.
- Alert/incident.
- Acknowledgement, command request, equipment feedback, and audit event.

Authorization checks must include:
1. Authenticated principal.
2. Active organisation/farm membership.
3. Permission for the action.
4. Resource ownership by the selected tenant.
5. Device-to-pond binding where a device credential is used.
6. State transition validity and idempotency.

Test cross-tenant access with two or more independently seeded farms for every resource class. Include list, detail, create, update, delete, export, search, background jobs, and indirect object references.

## 6. Data model and data quality

Minimum observation fields:
- tenant/farm, pond, device, sensor/channel identifiers.
- observed_at and received_at timestamps.
- value, unit, raw value if appropriate.
- calibration reference/version.
- quality status and validation flags.
- firmware, protocol, and schema version.
- source and connectivity state.

Separate:
- Raw observation (immutable).
- Validated observation (derived with rule version).
- Alert/incident state.
- Operator action.
- Command request.
- Physical feedback.
- Analytics result.

Never equate a software command with physical equipment state. A command can be accepted, rejected, timed out, or executed without confirmation; physical feedback must be separately measured.

## 7. Device and edge roadmap

### Hardware validation
- Select a commercially supported DO probe with documented output and maintenance requirements.
- Define calibration and temperature compensation requirements with the instrument vendor.
- Evaluate RS-485/Modbus, SDI-12, or vendor-authorised interface as appropriate to the selected probe.
- Design isolated power and communication, enclosure/IP rating, surge protection, grounding, and electrical safety with qualified engineers.
- Add independent relay/contactor feedback, emergency stop, manual override, and watchdog.
- Validate in a water test bench before field installation.

### Firmware reliability
- Signed/controlled firmware release process.
- Secure boot and flash encryption where hardware/platform support and lifecycle justify them.
- Per-device credentials, rotation, revocation, and provisioning audit.
- Monotonic sequence numbers and idempotent event identifiers.
- Local queue with bounded storage, backpressure, and replay after reconnection.
- Heartbeat, watchdog, brownout recovery, clock synchronisation, and fault diagnostics.
- Remote configuration with versioning, staged rollout, and rollback.
- No unsafe remote firmware update or actuator change without explicit policy and recovery strategy.

### Protocol strategy
Start with a documented adapter boundary. Support only protocols that a target device and customer authorise. Candidate integration paths include vendor HTTPS/MQTT APIs and industrial protocols such as Modbus RTU/TCP where applicable. Do not claim compatibility until each adapter passes hardware-in-loop tests.

## 8. Safety engineering

Before actuation:
- Define intended use, operating envelope, hazards, and foreseeable misuse.
- Perform hazard analysis (for example, FMEA/HAZOP appropriate to the system).
- Establish safe states with aquaculture and controls experts; there is no universal safe fallback for every pond.
- Validate sensor plausibility, stale data, drift, stuck values, and disagreement between redundant sensors.
- Separate control command, relay feedback, motor current/rotation feedback, and biological outcome.
- Keep local manual override and emergency stop.
- Use staged commissioning: bench → water test → shadow mode → supervised manual approval → limited controlled actuation.
- Record site approval, configuration version, commissioning evidence, and operator training.

The current prototype is not a certified safety controller. Do not connect the demonstration LED output to mains or motor equipment.

## 9. Security programme

Threat model:
- Credential stuffing and account takeover.
- Cross-tenant object access.
- Device key theft, replay, cloning, or misbinding.
- Malicious/compromised gateway.
- Forged or stale telemetry.
- Command replay or unauthorised control.
- Stored/reflected XSS and injection.
- Backup exposure and supply-chain compromise.
- Denial of service and alert flooding.
- Insider misuse and audit tampering.

Controls:
- MFA for privileged users, verified account recovery, session rotation/revocation.
- Distributed throttling and trusted proxy configuration.
- TLS in transit and encryption at rest with managed keys.
- Strict tenant-aware authorization and object-level tests.
- Device certificates or high-entropy keys with secure provisioning and revocation.
- Signed messages or authenticated transport; replay protection.
- CSP, security headers, input validation, output encoding, CSRF protection where relevant.
- Dependency scanning, secret scanning, SAST, SBOM, firmware provenance.
- Audit retention, alerting, incident response, vulnerability disclosure.
- Periodic independent penetration testing before broad commercial onboarding.

## 10. Reliability, observability, and SRE

Define and measure:
- API availability and latency.
- Ingestion success and end-to-end data freshness.
- Device online rate and reconnect duration.
- Queue depth and oldest unprocessed event.
- Alert delivery latency and acknowledgement latency.
- Command acceptance, timeout, and feedback-confirmation rates.
- Database backup age and restore success.
- Error budget and incident severity.

Build:
- Health/readiness endpoints.
- Metrics, structured logs, distributed tracing where useful.
- Alerting for data gaps, device offline, queue backlog, service failures, and backup failures.
- Runbooks for device outage, sensor drift, credential compromise, tenant access incident, and restore.
- Tested RPO/RTO targets agreed with customers.

## 11. Quality and release engineering

Required test layers:
1. Unit tests for control logic, validation, authorization, and calculations.
2. Integration tests for API, database, migrations, and device ingestion.
3. Multi-tenant isolation tests.
4. Browser end-to-end tests for sign-in, roles, farm switch, incident flow, and export.
5. Accessibility tests for keyboard, contrast, focus, labels, and screen readers.
6. Hardware-in-loop tests for sensor, communication loss, relay feedback, and power recovery.
7. Load and soak tests for ingestion and notification paths.
8. Security tests and independent review.
9. Backup/restore and disaster-recovery exercises.

Release gates:
- CI green.
- Migrations tested on copy of prior schema.
- Security/dependency scan reviewed.
- Firmware and backend versions compatible.
- Rollback and recovery tested.
- Changelog and operator-facing release notes published.

## 12. Deployment topology

**Prototype:** GitHub Pages static demo + private local Python server + SQLite.

**Pilot:** static/web application, production API service, managed relational database, TLS, shared rate-limit store, encrypted backups, monitored edge gateways, and a defined support owner.

**Scale:** regional deployment options, managed queues, tenant-aware observability, infrastructure-as-code, staged releases, disaster recovery, and customer-specific data residency where required.

Select cloud provider only after measuring latency, connectivity, data residency, cost, operational expertise, and customer requirements. Avoid premature microservices; a well-structured modular monolith is likely the simpler next step.

## 13. AI and analytics readiness

Do not introduce AI to compensate for missing or unreliable sensors. Build the data foundation first:
- Calibrated, labelled, representative longitudinal observations.
- Metadata for species, life stage, stocking, pond depth/volume, feed, weather, aerator capacity, and management actions where consented and available.
- Missingness, drift, sensor replacement, and farm-specific confounders recorded.
- Expert-reviewed event labels and train/validation/test separation by site and time.

Possible later use cases:
- Sensor anomaly detection.
- Data-quality and maintenance prediction.
- DO trend forecasting with calibrated uncertainty.
- Alert prioritisation.
- Explainable operational recommendations.

Model governance:
- Baselines before complex models.
- Site/time holdout evaluation.
- Calibration and drift monitoring.
- Human review and override.
- Documented limitations and safe fallback.
- No autonomous safety threshold changes.

## 14. Engineering maturity gates

| Gate | Required evidence |
|---|---|
| Prototype | Reproducible demo, tests, clear simulation boundary |
| Bench validated | Real probe/reference comparison and hardware-in-loop tests |
| Pilot ready | Safety review, read-only deployment, backup/restore, security review |
| Controlled operation | Independent feedback, supervised commissioning, approved procedures |
| Commercial service | Multi-tenant audit, MFA/recovery, SLOs, support, incident response |
| Enterprise | SSO where required, compliance programme, integration governance, DR exercises |

## 15. Recommended next engineering sequence

1. Update README and docs navigation to point to the new handbook.
2. Add complete API contract and data dictionary.
3. Expand two-farm isolation tests across every endpoint and export.
4. Add migrations, backup/restore automation, and integration tests.
5. Add verified invitations, password reset, MFA, and shared rate limiting.
6. Add device heartbeat, offline queue, and authenticated ingestion replay protection.
7. Select one real probe and implement read-only integration.
8. Add browser E2E, accessibility, dependency and security scans.
9. Complete pilot protocol and field measurement.
10. Reassess architecture only after load, customer, and reliability evidence.
