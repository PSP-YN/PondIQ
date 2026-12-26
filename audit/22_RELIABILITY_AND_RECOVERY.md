# Reliability and Recovery — PondIQ

## Existing evidence
- `backend/backup.py`, SQLite/Postgres backup test modules and migration/recovery documentation exist.
- `docs/product/release-gates.md` explicitly says scheduled encrypted off-host backups and restore drills remain release blockers.
- `docs/production-readiness.md` notes the hosted stack has cold starts and is not high availability.

## Required reliability design
- Idempotent device event identity by `(device_id, sequence_id)` and explicit out-of-order handling.
- Local gateway bounded SQLite outbox and replay after network loss; verify no duplicate or missing event across restart.
- Observability for last received reading, device heartbeat, calibration expiry, API/DB/Redis health and alert delivery.
- Explicit degraded states: stale/unavailable/uncertain/synthetic, not a false green dashboard.
- Encrypted off-host backup, scheduled verification, recovery point objective, recovery time objective and restore exercise.
- Incident response with farm contact, escalation, rollback and stop-work criteria.

## Verdict
Recovery architecture is partially implemented/documented but commercial-grade operations are not evidenced. Do not promise uptime or data recovery until the end-to-end drill is recorded.