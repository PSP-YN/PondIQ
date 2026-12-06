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

The main branch keeps SQLite for local development and self-hosted single-node use. PR #5 adds an optional psycopg-backed PostgreSQL adapter, PostgreSQL schema migrations, request-boundary transaction handling, and a PostgreSQL 16 integration-test service in CI. Render Free web services have ephemeral filesystems and do not support persistent disks, so the hosted service must use DATABASE_URL and must never use its local SQLite file as the authoritative database.

**Do not provision or deploy the hosted API until PR #5 is merged with a successful PostgreSQL integration-test run.**

Remaining requirements before using existing farm data or treating the hosted API as dependable:
1. Add a tested, explicit SQLite-to-PostgreSQL migration/export-import command. Verify row counts, foreign keys, indexes, and representative farm/user/pond/telemetry/alert/audit data before switching.
2. Add PostgreSQL backup and restore workflows using pg_dump / pg_restore and test a restore into a separate database.
3. Verify connection behavior and rate-limit behavior on the actual Neon and Upstash free services.
4. Configure conservative database connections for the Render free service and Neon connection limits.
5. Run the complete hosted acceptance checklist below after the user has created the free Neon and Upstash resources.

PR #3 (merged) adds the frontend API-origin configuration and strict exact-origin CORS. PR #5 adds the PostgreSQL runtime adapter and Render service blueprint; it must pass CI before it is merged or deployed.

## Render API service configuration (after PostgreSQL support is merged)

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
  - PONDIQ_ALLOWED_ORIGINS=https://pondiq.vercel.app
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
