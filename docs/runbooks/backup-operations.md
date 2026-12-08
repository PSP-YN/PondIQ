# Backup and restore operations

**Status:** operator procedure template only. PondIQ has local SQLite and PostgreSQL backup/restore utilities; this document does not configure a scheduler, remote destination, encryption key, retention, monitoring or recovery owner.

## Current capabilities

### SQLite

The online backup utility creates a consistent copy, runs SQLite integrity and foreign-key checks, publishes atomically, and creates private backup files with mode 0600. It refuses to overwrite an existing artifact by default.

Create a local backup:

```sh
umask 077
python -m backend.backup create \
  --source /data/pondiq.db \
  --destination-dir /secure-local/pondiq-backups
```

Restore to a new, inactive destination (do not point this at the active database):

```sh
python -m backend.backup restore \
  --backup /secure-local/pondiq-backups/pondiq-YYYYMMDDTHHMMSSZ.sqlite3 \
  --destination /restore/pondiq-restore.sqlite3
```

The restore command refuses to overwrite an existing path unless the operator explicitly supplies `--replace`. Use a separate, inactive destination for a drill. Stop application writers before replacing any database file.

### PostgreSQL

The utility creates a custom-format dump, checks its archive directory, and writes a mode-0600 file. Credentials are supplied through an environment variable and a short-lived mode-0600 pgpass file; do not place a database URL in command arguments or shell history. Use a secret manager or a protected operator environment file with restrictive permissions.

Example shape (the URL value is deliberately omitted):

```sh
export PONDIQ_BACKUP_DATABASE_URL='<direct PostgreSQL URL from secret storage>'
python tools/postgres_backup.py backup --output /secure-local/pondiq-backups/pondiq-YYYYMMDDTHHMMSSZ.dump
```

Restore into a **separate, isolated target database**. The confirmation value must exactly equal the target database name. Restore uses `pg_restore --clean --if-exists` and replaces objects in that target database:

```sh
export PONDIQ_BACKUP_DATABASE_URL='<source PostgreSQL URL from secret storage>'
export PONDIQ_RESTORE_DATABASE_URL='<separate restore-target URL from secret storage>'
python tools/postgres_backup.py restore \
  --archive /secure-local/pondiq-backups/pondiq-YYYYMMDDTHHMMSSZ.dump \
  --confirm-target '<exact separate target database name>'
```

Do not restore against the live production database as a routine drill. Provision an isolated target and verify it can be discarded without affecting production.

## Transport and encryption

Remote PostgreSQL application and backup connections now require TLS by default; remote `sslmode=disable`, `allow` and `prefer` are rejected. `sslmode=require` encrypts the connection but does not verify the server identity. Prefer `sslmode=verify-full` with the correct CA trust configuration where the provider supports it. Keep TLS required even for private network traffic unless a separately reviewed transport-security design says otherwise.

The current backup programs do **not** encrypt SQLite files or PostgreSQL archives at rest. Mode 0600 is access control, not encryption. Before uploading backups off-host, encrypt client-side using an organization-approved KMS or public-key encryption mechanism. Keep encryption/decryption keys outside the backup destination and test key recovery. Never commit secrets or backup artifacts to Git.

## Required operator decisions before scheduling

1. Name the service owner and secondary recovery contact.
2. Select an off-host destination with least-privilege write/read identities, encryption at rest, versioning or immutability, and access logging.
3. Define backup frequency and a measurable recovery-point objective (RPO); do not assume an interval that has not been accepted by the farm/operator.
4. Define recovery-time objective (RTO), restore ordering, data consistency checks and who is authorized to declare recovery complete.
5. Define retention by operational, contractual and legal requirements; include deletion verification and protection from ransomware/credential compromise.
6. Schedule the backup using an operator-owned scheduler (for example, the host's approved timer/job service or a managed scheduler). Configure a failure alarm and an alarm for backup age beyond the agreed interval.
7. Store run metadata: timestamp, source identifier, schema version, artifact size, checksum, encryption-key identifier (never key material), destination version/object ID, and outcome.
8. Test recovery in an isolated environment at an agreed cadence. A successful dump command or archive listing is not a restore drill.

## Restore-drill checklist

- [ ] Confirm the backup object is present, recent enough for the agreed RPO, and readable.
- [ ] Verify the checksum before decryption and the authenticated encryption tag after decryption.
- [ ] Restore only to a newly provisioned isolated database or inactive SQLite path.
- [ ] Confirm schema migration version and basic table integrity.
- [ ] Compare expected tenant counts and representative data timestamps without exposing personal data.
- [ ] Start the application against the isolated restore and verify health/readiness.
- [ ] Exercise a read-only authenticated workflow using a dedicated test identity; do not connect hardware or enable actuation.
- [ ] Record elapsed restore time, gaps, failures, evidence and remediation.
- [ ] Securely dispose of temporary credentials, plaintext archives and the drill database under the retention policy.

## Current evidence boundary

The repository's disposable PostgreSQL integration harness exercised a custom-format backup and restore to a per-run unique database, then removed that test database. SQLite online backup and restore have separate integrity and file-permission tests. These prove local utility behavior only. No hosted Neon restore, encrypted off-host artifact, scheduler, retention job, alert or production RPO/RTO has been configured or verified.
