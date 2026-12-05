# PondIQ database migration policy

## Current implementation

The SQLite database records its schema level in `PRAGMA user_version` and keeps an audit row for applied schema levels in `schema_migrations`.

- Schema version **1** is the tracked baseline for the existing database layout and legacy-data upgrades.
- Baseline changes run under `BEGIN IMMEDIATE`, so the version record is committed only with the associated upgrade statements.
- Startup refuses a database whose `user_version` is greater than the version supported by the running application.
- Existing databases at version 0 are brought through the baseline upgrade and recorded as version 1.
- The existing SQLite online backup command is the required pre-upgrade safety measure.

This is not yet a general-purpose migration runner. Do not describe it as a complete migration history or assume that the application can downgrade a database.

## Rules for the next schema change

1. Back up the production database with `python -m backend.backup create --source /data/pondiq.db --destination-dir /secure/backup/path` and verify the resulting file.
2. Add a new ordered migration for version 2; do not edit the meaning of the already released version 1 baseline.
3. Apply the migration in a single explicit write transaction. Use `BEGIN IMMEDIATE` to serialize competing migration attempts.
4. Make data transformations deterministic, tenant-preserving, and safe for existing records. Never infer missing tenant ownership without provenance.
5. Insert the version 2 record into `schema_migrations` and update `PRAGMA user_version` only after every statement succeeds.
6. Add tests for: fresh database, upgrade from version 1, repeated startup, interrupted/failed migration rollback, preservation of tenant and audit invariants, and refusal by an older application to open a newer database.
7. Run the complete Python, browser-JavaScript, container, Caddy, and firmware CI suite before deployment.
8. Restore the backup into a separate database and verify integrity, foreign keys, row counts, and representative tenant-scoped queries before approving a production upgrade.

## Restore verification

Use the restore subcommand to create a separate, integrity-checked copy without touching the active database:

```bash
python -m backend.backup restore \\
  --backup /secure/backup/path/pondiq-YYYYMMDDTHHMMSSZ.sqlite3 \\
  --destination /secure/restore-drill/pondiq-restored.sqlite3
```

The command validates SQLite integrity and foreign-key consistency before and after restore, writes to a temporary file, publishes atomically, and refuses to overwrite an existing destination unless `--replace` is explicitly supplied. It does not perform tenant-level semantic validation; the operator must compare expected row counts and representative farm-scoped queries. Never point it at the active database path while the application is running.

## Compatibility and rollback

Schema changes must be forward-compatible with the deployed application during a rolling release, or the deployment must be performed as a coordinated maintenance window. Do not use `PRAGMA user_version` to downgrade a schema. Rollback means deploying a compatible prior application build against a database schema it supports, or restoring a verified pre-upgrade backup under an approved recovery procedure.

## Still required before production

- A formal ordered migration registry and CLI with dry-run/status output.
- Tested migrations from every supported historical database release.
- A migration lock and coordinated deployment behavior if multiple app processes are introduced.
- Backup encryption, off-host transfer, retention policy, scheduled backup automation, and recurring documented recovery drills.
- A supported production application server and database architecture review before horizontal scaling.
