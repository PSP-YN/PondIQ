# Authentication and Authorization — PondIQ

## Evidence reviewed
- `backend/asgi.py`, `backend/server.py`, `backend/database.py`, `backend/bootstrap.py`, `backend/mfa.py`.
- `tests/test_backend_security.py`, `tests/test_password_hashing.py`, `tests/test_session_lifecycle.py`, `tests/test_self_service_signup.py`, `tests/test_mfa_primitives.py`.
- `docs/security/mfa-design.md`.

## Controls represented in source/tests
- Password hash helpers and session lifecycle.
- User roles across six hatchery roles: Farm Owner, Hatchery Manager, Pond Operator, Technician, System Administrator and Equipment Integrator.
- Device API keys stored as hashes; raw key returned once and can be rotated.
- First-admin bootstrap and self-service farm signup.
- Rate limiting backed by Redis for hosted deployment per docs.
- AES-256-GCM TOTP seed keyring primitives and schema migration.

## Critical boundary
MFA is **not enabled**. The MFA design explicitly says enrollment, confirmation, login challenge, recovery codes, replay counter persistence, UI and session issuance are not wired. Implemented crypto primitives do not equal MFA.

## Required checks
- Admin bootstrap one-time token lifecycle and removal.
- Password reset, account recovery, session revocation and lockout.
- Redis outage behavior must fail closed where abuse limits are security-critical.
- Test all six roles against every farm-scoped resource and global admin path.
- Verify cross-farm access is impossible without a matching membership and active farm context.
- Enable MFA only after full challenge/replay/recovery implementation and test.