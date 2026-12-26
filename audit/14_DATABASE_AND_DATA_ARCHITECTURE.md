# Database and Data Architecture — PondIQ

## Database topology
- Local development: SQLite.
- Hosted evaluation deployment documented: Neon PostgreSQL in Singapore.
- Shared login throttling documented: Upstash Redis over TLS.
- `backend/database.py`, `backend/postgres.py`, `backend/migrations.py`, `backend/backup.py` implement the persistence abstraction, migration and backup paths.

## Domain entities evidenced by README/data dictionary
Farms, farm users/roles, ponds, seed batches, devices, calibrations, readings, alerts, acknowledgements, commands, shift handovers, energy/runtime tracking and operational audit trail.

## Positive design signals
- Device API keys are hashed at rest, with one-time returned raw key and rotation behavior covered by tests.
- Observation contracts carry device/pond, observed and received time, sequence, units, quality and calibration provenance.
- Raw measurements and validated interpretations are intended to remain separate; duplicate sequence IDs should be idempotent.
- PostgreSQL/SQLite parity is supported through migration/backup code and test modules.

## Risks and work
- Verify every Postgres DDL/index/constraint and RLS/authorization path; no cross-farm test was executed in this audit.
- Test schema migration from all supported versions, partial migration failure and recovery.
- Define retention and deletion for operator/contact data and raw telemetry; agree site-data ownership and export.
- Scheduled encrypted backups and restore drills are release-gate requirements, not proven by a backup module existing.
- Ensure event history cannot be overwritten or confused with current derived status.
- Confirm timezones, clock skew, duplicate/out-of-order packets and late arrival semantics.