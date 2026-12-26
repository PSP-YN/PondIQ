# Cybersecurity Audit — PondIQ

**Scope:** source and documentation review; not a penetration test or electrical safety review.

## Positive controls identified
- FastAPI CORS origin parser rejects wildcard, path, credential and non-HTTPS production origins.
- Production ASGI has request size limits, trusted proxy/IP handling and CSP construction through shared server utilities.
- Device API key storage uses a hash and tests confirm API responses do not expose key/hash; raw key is returned once.
- Device key rotation invalidates the old credential in tests.
- Redis-backed rate limiting, password hashing and session lifecycle have dedicated test modules.
- YSI gateway only reads Modbus input/holding registers to validate salinity and read observations; no register writes/relay commands in this module.
- Production actuation environment variable defaults false per `docs/product/release-gates.md`.

## Findings
- **POND-SEC-01 (High): no independent security review.** G3/G5 gates require external security review; it is not evidenced as completed.
- **POND-SEC-02 (High): MFA not operational.** Keyring primitives exist but login challenges/enrollment/recovery not connected; do not claim MFA protection.
- **POND-SEC-03 (High): physical actuation safety.** Fault logic holds previous command and is explicitly not physically certified. A prior OFF state could remain OFF under sensor fault; it is not a safe actuator design. Actuation must stay disabled until hazard analysis, feedback and qualified sign-off.
- **POND-SEC-04 (High): physical sensor validation absent.** Mocked gateway tests and simulator do not establish actual probe/serial behavior, wiring or water-quality accuracy.
- **POND-SEC-05 (High): scheduled encrypted off-host backup/restore incomplete.** Release gates mark this as blocker.
- **POND-SEC-06 (Medium): hosted free-tier evaluation stack lacks production SLA/HA.** Cold starts, database lifecycle and backups require operations ownership.
- **POND-SEC-07 (Medium): demo seed identities must be isolated.** Test fixture uses known demo password; production docs say demo seeding disabled. Verify production deployment cannot run seed path.
- **POND-SEC-08 (Medium): tenant isolation and wider multi-farm coverage need explicit tests.** Release gates ask for at least two farms before onboarding multiple customers.

## Threat model
Assets: pond readings, farm location, operator identities, device keys, calibration records, control commands, handover logs, enquiry contact data and cloud credentials. Threat actors: compromised user/device, malicious tenant, internet attacker, insider, physical tampering, faulty/forged sensor and network adversary. Entry points: user login, API session, device ingestion, public enquiry, bootstrap, CORS/proxy, serial gateway and firmware.

## Required verification
Run all tests; independent web/API review; device key and user session abuse tests; cross-farm IDOR tests; CORS/proxy tests; rate-limit outage tests; production secret/backup review; physical electrical and probe safety review.