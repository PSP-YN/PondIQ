# PondIQ no-card hosting plan

**Goal:** deploy the PondIQ API for a controlled demo without requiring a payment card or introducing a paid cloud dependency.

**Status:** architecture selected; backend persistence migration is a prerequisite. This document is not a claim that the API has been deployed.

## Selected services

| Component | Provider | Intended plan | Purpose |
|---|---|---|---|
| Browser frontend | Vercel | Existing project | Static HTML/CSS/JS |
| FastAPI API | Render | Free web service | API runtime |
| Relational database | Neon | Free Postgres | Persistent farm, user, session, pond, telemetry, alert and audit data |
| Rate limiter | Upstash | Free Redis | Shared atomic login-rate-limit state |

Official plan references:
- Render free deployment: https://render.com/docs/your-first-deploy
- Render free limitations: https://render.com/docs/free
- Neon pricing and free plan: https://neon.com/pricing
- Upstash Redis pricing: https://upstash.com/pricing/redis

## Why this stack

- Render documents a free web-service flow with no payment required. Its free service has 750 workspace instance-hours/month and sleeps after 15 minutes without inbound traffic.
- Neon documents a no-card Free plan with 1 GB per project and 100 compute-hours per month. Its compute scales to zero when idle.
- Upstash documents a no-card Free Redis database with a 250 MB data limit, 10 GB monthly bandwidth, and 500,000 commands per month.

This is appropriate for a student project, a demo, and controlled evaluation. It is not an always-on service, an SLA-backed deployment, or a production system for live hatchery operations.

## Critical data-persistence constraint

The main branch keeps SQLite for local development and self-hosted single-node use. PR #5 is merged and adds an optional psycopg-backed PostgreSQL adapter, ordered PostgreSQL schema migrations, request-boundary transaction handling, and a PostgreSQL 16 integration-test service in CI. The hosted service must use DATABASE_URL and must never use its Render filesystem SQLite file as the authoritative database.

PR #6 adds PostgreSQL custom-format backup/restore tooling and a real PostgreSQL restore integration test. Render Free web services have ephemeral filesystems and do not support persistent disks, so the hosted service must use Neon PostgreSQL and Upstash Redis.

**The application code is prepared for the no-card hosted path, but no API service has been provisioned yet.** Before using existing farm data or treating the hosted API as dependable:
1. Add a tested SQLite-to-PostgreSQL migration/export-import command if local SQLite data must be transferred. Verify row counts, foreign keys, indexes, and representative farm/user/pond/telemetry/alert/audit data before switching.
2. Run a backup and restore drill against the actual Neon project and encrypt backups before storing them off-host.
3. Verify connection behavior and rate-limit behavior on the actual Neon and Upstash free services.
4. Configure conservative database connections for the Render free service and Neon connection limits.
5. Run the complete hosted acceptance checklist below after the user has created the free Neon and Upstash resources.

PR #3, #5, and #6 are merged. The latest post-merge CI run passed the PostgreSQL integration and backup/restore tests, browser tests, Docker/Compose checks, Caddy validation, production-container smoke test, and ESP32 firmware build. The hosted API still needs Neon and Upstash resources before it can be deployed.

## Render API service configuration (after Neon and Upstash are configured)

- Repository: https://github.com/PSP-YN/PondIQ
- Branch: main
- Runtime: Docker
- Dockerfile: Dockerfile
- Docker context: repository root
- Plan: Free
- Region: Singapore (closest available listed Render region to Mysuru)
- Health check: /api/health/ready
- Required environment variables:
  - PONDIQ_ENV=production
  - DATABASE_URL (Neon pooled Postgres connection string)
  - PONDIQ_REDIS_URL (Upstash Redis TLS URL)
  - PONDIQ_ALLOWED_ORIGINS=https://pondiq.vercel.app,https://pondiq-tatva-2026.vercel.app,https://pondproof-tatva-2026.vercel.app
  - PONDIQ_TRUST_RENDER_CLIENT_IP=true (set only for this Render web-service deployment; uses Render's Cloudflare-overwritten CF-Connecting-IP header for login rate limiting).
  - PONDIQ_TRUSTED_PROXY_CIDRS only if the deployment topology requires it; trust only documented proxy ranges.
  - Any other required secrets must be generated and set in the provider dashboard, never committed to Git.
- Do not configure a local SQLite file path as the production database.
- Do not expose Redis or PostgreSQL credentials to browser code.

After Render provides the API HTTPS origin, set docs/assets/config.js to that exact origin and deploy the Vercel frontend. Keep FastAPI CORS limited to the exact production frontend origin.

## First administrator setup on Render Free

Render Free does not provide shell access to the running service. PondIQ therefore exposes a one-time, token-gated remote bootstrap endpoint at POST /api/bootstrap.

1. Generate a random token on your own computer: `openssl rand -hex 32`.
2. Set that value as the secret environment variable `PONDIQ_BOOTSTRAP_TOKEN` in the Render service. The Render Blueprint declares it as a manual secret.
3. In a local terminal, load the token without putting it in shell history and run the interactive bootstrap client:

   ```bash
   read -rsp "PondIQ bootstrap token: " PONDIQ_BOOTSTRAP_TOKEN
   export PONDIQ_BOOTSTRAP_TOKEN
   echo
   python tools/bootstrap_remote.py --api-url https://YOUR-RENDER-SERVICE.onrender.com
   unset PONDIQ_BOOTSTRAP_TOKEN
   ```

4. The script prompts for farm details, administrator username, display name, and a password. The password is entered with hidden terminal input and is sent only over HTTPS.
5. Remove `PONDIQ_BOOTSTRAP_TOKEN` from the Render service environment and redeploy.
6. Sign in through the Operations App. Do not create demo users or use the public demo password on the hosted service.

The endpoint is disabled when the token is absent, rejects incorrect tokens, and refuses to create a second farm or administrator. The database check is serialized across concurrent bootstrap requests. Never commit the token or paste it into a repository file.

## Free-tier operational limits

### Render
- Free web service sleeps after 15 minutes of inactivity and can take about a minute to wake.
- Free filesystem is ephemeral. Local SQLite and uploaded files are not persistent.
- Render may restart a free service at any time.
- Free web service capacity is limited to one instance.

### Neon
- Free compute has a monthly allowance and scales to zero.
- Free tier is suitable for development/evaluation; do not assume automatic production-grade backups or an SLA.
- Monitor compute hours, storage, connection count and egress.

### Upstash
- Free Redis has monthly command and bandwidth quotas.
- Redis is used for rate limiting only; loss of its cache state must not erase or corrupt application records.
- Configure TLS and keep credentials server-side.

## PostgreSQL backup and restore

The repository includes `tools/postgres_backup.py` (added in PR #6). Install PostgreSQL client utilities locally:

- Fedora: `sudo dnf install postgresql`
- Ubuntu: `sudo apt install postgresql-client`

Use a **direct** Neon connection URL for backup and restore, not the pooled application URL. Load credentials into terminal environment variables without writing them into shell history:

```bash
read -rsp "Direct source database URL: " PONDIQ_BACKUP_DATABASE_URL
export PONDIQ_BACKUP_DATABASE_URL
echo
python tools/postgres_backup.py backup
```

The script creates a custom-format archive under `backups/`, verifies it with `pg_restore --list`, and sets file permissions to owner-only. The archive is not encrypted at rest. Encrypt it before uploading or storing it off-host.

To test a restore, create a separate empty recovery database first, then:

```bash
read -rsp "Direct source database URL: " PONDIQ_BACKUP_DATABASE_URL
export PONDIQ_BACKUP_DATABASE_URL
echo
read -rsp "Direct target database URL: " PONDIQ_RESTORE_DATABASE_URL
export PONDIQ_RESTORE_DATABASE_URL
echo
python tools/postgres_backup.py restore \
  --archive backups/pondiq-YYYYMMDDTHHMMSSZ.dump \
  --confirm-target pondiq_restore_test
unset PONDIQ_BACKUP_DATABASE_URL PONDIQ_RESTORE_DATABASE_URL
```

The restore command requires the target database name as confirmation and refuses to restore into the same host/database as the declared source. It replaces existing objects in the target. Never point it at the live production database for a routine restore drill.

## Deployment acceptance checks

Do not call the deployment complete until all of these pass against the hosted environment:

1. /api/health/ready returns healthy only when required dependencies are reachable.
2. New administrator bootstrap works without demo credentials.
3. Login, logout, session expiry and revocation work across service restarts.
4. Farm membership and cross-farm isolation tests pass on PostgreSQL.
5. Pond creation, readings, alerts, acknowledgements, calibrations, commands and handovers persist after redeploy/restart.
6. CSV and JSON exports preserve tenant scope.
7. Rate limiting is shared across API process restarts through Upstash.
8. Unapproved browser origins receive no CORS permission.
9. A PostgreSQL backup is created and restored into a separate test database.
10. Synthetic simulator telemetry remains clearly labelled. No physical aerator control is enabled by this hosting work.

## User setup required

No Oracle account or payment card is needed for this path. The user will need free accounts for Neon and Upstash and must authorize Render's GitHub integration. Do not request or store passwords, database URLs, Redis tokens, or other secrets in chat or repository files.
