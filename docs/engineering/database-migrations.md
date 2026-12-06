# PondIQ database migration policy

## Current implementation

The SQLite database records its schema level in `PRAGMA user_version` and each applied migration in `schema_migrations`. `backend.database.MIGRATIONS` is an ordered registry of `(version, description, apply_function)` entries.

- Version **1** is the tracked baseline for the existing schema and pre-versioned legacy-data upgrades.
- Version **2** removes legacy `CONFIRMED_ON` / `CONFIRMED_OFF` actuator-feedback claims and clears their confirmation timestamps because software commands are not independent physical feedback.
- Version **3** adds observation/receipt timestamps, quality and calibration provenance, and device sequence idempotency.
- Version **4** adds vendor-neutral sensor identity and calibration-evidence metadata.
- Version **5** stores salinity context on oxygen readings.
- Version **6** adds optional `actor_user_id` and `actor_device_id` columns and indexes to audit events; new IDs are validated against the event farm, while historical rows remain unattributed rather than being guessed.
- Startup applies every pending registry entry in ascending order under one `BEGIN IMMEDIATE` transaction.
- A migration record and `PRAGMA user_version` update commit atomically with the migration's schema/data changes.
- A missing history record for a version already claimed by `user_version` is treated as an inconsistent database and startup is refused.
- Startup refuses a database whose `user_version` is greater than the version supported by the running application.
- Existing pre-versioned databases at version 0 are brought through the v1 baseline and recorded.
- The existing SQLite online backup command is the required pre-upgrade safety measure.

The registry currently contains v1 through v6. Version 1 is the baseline for pre-versioned databases; version 2 is the corrective upgrade for databases that had already recorded v1 before the feedback-safety correction. Focused upgrade tests cover v3-to-current and v5-to-v6, but this is not a downgrade engine or a substitute for fixtures from every supported historical release.

## Read-only status and dry-run inspection

Inspect a database without initializing it or applying changes:

```bash
python -m backend.migrations status --database /data/pondiq.db
python -m backend.migrations dry-run --database /data/pondiq.db
```

Both commands open existing files in SQLite read-only mode. `status` reports the applied history and consistency; `dry-run` reports the same state plus pending migration versions and descriptions. For a missing database, the dry-run lists the full baseline plan without creating a file. Exit code `2` indicates unsupported schema or inconsistent migration history. These commands do not apply migrations; normal application startup remains the migration runner for the current single-worker deployment.

## Rules for the next schema change

1. Back up the production database with `python -m backend.backup create --source /data/pondiq.db --destination-dir /secure/backup/path` and verify the resulting file.
2. Append a new migration with the next integer version and a dedicated apply function to `MIGRATIONS`; do not edit the meaning of the released v1 baseline.
3. Keep migration versions contiguous and ascending. The registry is the source of truth for the supported schema version.
4. Apply the migration in a single explicit write transaction. Startup uses `BEGIN IMMEDIATE` to serialize competing migration attempts.
5. Make data transformations deterministic, tenant-preserving, and safe for existing records. Never infer missing tenant ownership without provenance.
6. The runner inserts each migration record and updates `PRAGMA user_version` only after that migration function succeeds; the full pending sequence commits atomically.
7. Add tests for: fresh database, upgrade from every supported version, repeated startup, interrupted/failed migration rollback, missing/inconsistent history, preservation of tenant and audit invariants, and refusal by an older application to open a newer database.
7. Run the complete Python, browser-JavaScript, container, Caddy, and firmware CI suite before deployment.
8. Restore the backup into a separate database and verify integrity, foreign keys, row counts, and representative tenant-scoped queries before approving a production upgrade.

## Restore verification

Use the restore subcommand to create a separate, integrity-checked copy without touching the active database:

```bash
python -m backend.backup restore \\
  --backup /secure/backup/path/pondiq-YYYYMMDDTHHMMSSZ.sqlite3 \\
  --destination /secure/restore-drill/pondiq-restored.sqlite3
```

The command validates SQLite integrity and foreign-key consistency before and after restore, writes to a temporary file, publishes atomically, and refuses to overwrite an existing destination unless `--replace` is explicitly supplied. No-overwrite publication uses a same-directory hard link so a destination created concurrently cannot be silently replaced. It does not perform tenant-level semantic validation; the operator must compare expected row counts and representative farm-scoped queries. Never point it at the active database path while the application is running.

## Compatibility and rollback

Schema changes must be forward-compatible with the deployed application during a rolling release, or the deployment must be performed as a coordinated maintenance window. Do not use `PRAGMA user_version` to downgrade a schema. Rollback means deploying a compatible prior application build against a database schema it supports, or restoring a verified pre-upgrade backup under an approved recovery procedure.

## Still required before production

- A separately coordinated migration command and deployment lock for multi-process deployments.
- Tested migrations from every supported historical database release; current focused coverage includes fresh-start, idempotency, consistency, v3-to-current, and v5-to-v6 upgrade paths, but not every historical release fixture.
- A migration lock and coordinated deployment behavior if multiple app processes are introduced.
- Backup encryption, off-host transfer, retention policy, scheduled backup automation, and recurring documented recovery drills.
- A supported production application server and database architecture review before horizontal scaling.
