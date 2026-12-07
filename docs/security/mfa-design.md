# PondIQ MFA design and implementation boundary


## Encrypted TOTP seed storage

`backend.mfa.MFAKeyring` provides AES-256-GCM authenticated encryption for pending and active TOTP seeds. The environment variables are `PONDIQ_MFA_ENCRYPTION_KEYS` (JSON object mapping key version to base64-encoded 32-byte key) and `PONDIQ_MFA_ACTIVE_KEY_VERSION`. Generate a key outside the application with `openssl rand -base64 32`, store it in the deployment secret manager, and never commit it or put it in the database. Keep old versions available while ciphertexts still reference them; switch the active version only after the new key is installed on every application instance.

Ciphertexts include a fresh 96-bit nonce and are authenticated against the key version, user ID, and TOTP purpose. A missing key, unknown version, modified ciphertext, or user-ID mismatch raises an error; callers must fail closed and must not bypass MFA. This checkpoint supplies encryption primitives only: MFA enrollment, confirmation, login challenges, recovery-code consumption, and user-facing MFA settings are not enabled yet.

## Scope

PondIQ's next authentication control is account-level TOTP MFA (RFC 6238), with
one-time recovery codes. The implementation currently contains standards-based cryptographic primitives in
`backend/mfa.py` and an additive persistence migration (schema version 7) in
`backend/database.py`. The schema is deliberately dormant: versioned AES-256-GCM seed-encryption primitives are implemented, but login, enrollment,
challenge expiry/consumption, recovery-code use, UI, and session issuance are not wired
to it. MFA is **not enabled** for any account.

## Required security properties before activation

1. **Seed confidentiality:** use the implemented versioned AES-256-GCM keyring to
   encrypt pending and active TOTP seeds at rest with a managed secret. Never store the
   seed plaintext, place it in logs, include it in API responses after enrollment, or
   reuse the database encryption key for unrelated purposes. Key rotation and loss
   procedures must be documented and tested before production enablement.
2. **Two-phase enrollment:** require an authenticated session plus recent password
   verification; create a pending seed; display its provisioning URI/seed once; enable
   MFA only after a valid TOTP is confirmed. Expire abandoned enrollment state.
3. **Login challenge:** password verification for an MFA-enabled account must create
   only a short-lived, opaque pre-authentication challenge. It must not create a normal
   session or expose farm data until TOTP or a valid recovery code is verified.
4. **Replay resistance:** persist the accepted TOTP counter and atomically reject any
   counter less than or equal to the last accepted counter. `verify_totp` returns the
   matching counter but does not persist it; application code must do so transactionally.
5. **Abuse controls:** apply shared, fail-closed rate limits to MFA challenges and
   recovery attempts, scoped by challenge and account. Do not clear IP-level login
   failures simply because a second factor succeeds.
6. **Recovery codes:** generate high-entropy one-time codes, display them once, store
   only salted hashes, and consume each code atomically. Recovery use must be audited
   and trigger notification/step-up policy. Regeneration invalidates all prior codes.
7. **Credential changes:** password change, MFA disable, seed replacement, and recovery
   code regeneration require recent step-up authentication. Revoke other sessions and
   outstanding pre-authentication challenges after security-sensitive changes.
8. **Audit and privacy:** record enrollment, enable/disable, failed challenge, recovery
   use, and credential changes without logging codes, seeds, provisioning URIs, or
   passwords.

## Threats and mitigations

| Threat | Required mitigation |
|---|---|
| Password compromise | MFA challenge before session issuance |
| TOTP replay within the 30-second window | Atomic monotonic accepted-counter check |
| Online code guessing | Shared fail-closed per-account and per-challenge throttling |
| Database read compromise | Authenticated encryption for TOTP seeds; salted hashes for recovery codes |
| Lost authenticator | One-time recovery codes, explicit audit trail, controlled recovery policy |
| Enrollment hijack | Recent password confirmation and confirmation-code step |
| Stolen pre-auth token | High-entropy opaque token, hash at rest, short expiry, single use |
| Session fixation / stale sessions | New random session after successful challenge; revoke old sessions on security changes |
| Secret/key loss | Documented backup, rotation, and recovery procedure; never silently disable MFA |

## Compatibility and rollout gates

- Schema version 7 creates `user_mfa`, `auth_challenges`, and `mfa_recovery_codes`; version 8 adds operator reading provenance and consent-based pilot enquiry storage.
  The migration has been exercised against SQLite and a disposable PostgreSQL 16 instance.
- Every further schema change must use the append-only migration registry and work on
  SQLite and the PostgreSQL adapter.
- The login response contract and browser flow must be upgraded together; a backend
  challenge without a working first-party UI is not a releasable feature.
- Add RFC test vectors, replay/concurrency tests, challenge expiry tests, recovery
  single-use tests, rate-limit tests, and rollback tests before wiring routes.
- The migration does not create any `user_mfa` rows, so all existing accounts remain
  password-only and no login behavior changes.
- Keep MFA disabled until the complete flow passes end-to-end tests. No email/SMS
  password-reset flow is implied; account recovery remains a separate, unimplemented
  capability requiring a verified delivery channel and one-time token lifecycle.
