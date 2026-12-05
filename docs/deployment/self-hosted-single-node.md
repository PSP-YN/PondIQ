# PondIQ — Self-hosted single-node deployment profile

**Maturity:** deployment scaffold for controlled evaluation. This is not approval for unattended aerator control or a claim of commercial production readiness.

## What this stack provides

- A FastAPI application served by Uvicorn's ASGI server, running as non-root UID/GID 10001 with one worker (SQLite remains single-process).
- A private Redis service for shared, atomic login-throttling state; it is isolated on a backend-only Docker network and is not exposed to Caddy or the host.
- No published host port for the application API; only the reverse proxy can reach it on the private Docker bridge.
- Caddy terminates HTTPS, obtains and renews certificates automatically, and applies baseline browser security headers.
- Persistent SQLite data volume, read-only container root filesystem, dropped Linux capabilities for the app, and a readiness health check.
- Demo data disabled by default in production mode.
- Trusted forwarded-client-IP handling restricted to the configured Caddy static address as a single `/32`; do not broaden this to the full front-network subnet.
- Production startup fails closed if the configured Redis login-protection service is unavailable.
- A host-mounted directory for operator-created database backups.

## Host prerequisites

- A supported Linux server with Docker Engine and the Docker Compose plugin.
- A DNS name whose A/AAAA records point to the server.
- Inbound TCP ports 80 and 443 reachable for Caddy certificate issuance and HTTPS. UDP 443 is optional for HTTP/3.
- A non-overlapping Docker subnet. The default is `172.30.0.0/24`; change it in `.env` if it conflicts with the host network.

## Initial deployment

From a reviewed checkout of this repository:

1. Configure the domain and Docker network:
   ```bash
   cp .env.example .env
   $EDITOR .env
   ```
   Set `PONDIQ_DOMAIN` to the real DNS hostname. Do not leave the example domain in place.

2. Prepare the persistent backup directory. The application container runs as UID 10001:
   ```bash
   mkdir -p backups
   sudo chown 10001:10001 backups
   chmod 700 backups
   ```

3. Validate the Compose file and build the application image:
   ```bash
   docker compose config --quiet
   docker compose build
   ```

4. Create the first farm administrator. This prompts for the password without placing it in shell history or process arguments:
   ```bash
   docker compose run --rm app python -m backend.bootstrap \
     --db /data/pondiq.db \
     --farm-name "Your Hatchery" \
     --location "Your site location" \
     --district "Your district" \
     --hatchery-type "Freshwater hatchery" \
     --username "site_admin" \
     --display-name "Site Administrator"
   ```
   Bootstrap refuses to create another first administrator if the database already contains a farm or user.

5. Start the stack and verify health:
   ```bash
   docker compose up -d
   docker compose ps
   docker compose logs --tail=100 caddy app
   curl --fail https://YOUR_REAL_HOSTNAME/api/health/ready
   ```

The API container has no host-published port. Do not add one for convenience. Keep access through Caddy and the configured Docker network. Compose starts Redis first and waits for its health check. The container entry point is `uvicorn backend.asgi:app`; `python -m backend.server` remains the local development/legacy HTTP entry point.

## Backups

Create a consistent, integrity-checked backup:

```bash
docker compose exec app python -m backend.backup create \
  --source /data/pondiq.db \
  --destination-dir /backups
```

The backup command checks SQLite integrity and foreign-key consistency, publishes atomically, uses file mode `0600`, and refuses to overwrite an existing backup. It does **not** encrypt or transfer the file off-host. Configure an independent encrypted backup destination, retention, alerting, and scheduled backup jobs before storing operational data.

To exercise a restore without replacing the active database, restore into a separate file on the persistent volume:

```bash
docker compose exec app python -m backend.backup restore \
  --backup /backups/pondiq-YYYYMMDDTHHMMSSZ.sqlite3 \
  --destination /data/restore-drill/pondiq-restored.sqlite3
```

The restore command validates the source and restored database integrity and foreign keys, publishes the result atomically, and refuses to overwrite an existing destination unless `--replace` is explicitly supplied. Never restore over the live database while the app is running. Compare expected row counts and representative tenant-scoped queries, then record the drill result. This command does not schedule backups, encrypt them, or copy them off-host.

## Operations

- Inspect service state: `docker compose ps`
- Inspect logs: `docker compose logs --since=1h app caddy`
- Restart after a reviewed update: `docker compose pull && docker compose build --pull && docker compose up -d`
- Take and verify a backup before upgrades or schema changes.
- Do not run two application containers against the same SQLite database.
- Monitor free disk space, backup age, container health, TLS renewal, and application errors.

## Important limitations

This profile improves deployment isolation and TLS termination and serves the API through FastAPI/Uvicorn. It remains a single-node SQLite deployment with one ASGI worker. Login throttling is shared through Redis, but Redis is intentionally ephemeral and counters reset on restart. Do not increase worker count or run multiple replicas until database connection lifecycle, migration coordination, and concurrency behavior have been redesigned and load-tested. Verified email invitations, password reset, MFA, a general ordered migration runner, scheduled encrypted off-host backup automation, recurring restore drills, monitoring/alerting, and an independent security review remain incomplete.

The current ESP32 build is a bench proof-of-concept: potentiometer input and LED command indicator, not a calibrated DO sensor or a safe aerator controller. Keep all physical actuation disconnected. A real deployment requires a selected and calibrated probe, independent actuator feedback, qualified electrical design, site-specific operating limits, emergency stop, supervised commissioning, and a documented hazard review.

Use this stack for controlled software evaluation only until the remaining gates in [production readiness](../production-readiness.md) are closed.
