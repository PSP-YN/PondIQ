# PondIQ — Self-hosted single-node deployment profile

**Maturity:** deployment scaffold for controlled evaluation. This is not approval for unattended aerator control or a claim of commercial production readiness.

## What this stack provides

- A Python application container running as non-root UID/GID 10001.
- No published host port for the application API; only the reverse proxy can reach it on the private Docker bridge.
- Caddy terminates HTTPS, obtains and renews certificates automatically, and applies baseline browser security headers.
- Persistent SQLite data volume, read-only container root filesystem, dropped Linux capabilities for the app, and a readiness health check.
- Demo data disabled by default in production mode.
- Trusted forwarded-client-IP handling restricted to the configured Docker network.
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

The API container has no host-published port. Do not add one for convenience. Keep access through Caddy and the configured Docker network.

## Backups

Create a consistent, integrity-checked backup:

```bash
docker compose exec app python -m backend.backup \
  --source /data/pondiq.db \
  --destination-dir /backups
```

The backup command checks SQLite integrity and foreign-key consistency and refuses to overwrite an existing backup. It does **not** encrypt or transfer the file off-host. Configure an independent encrypted backup destination, retention, alerting, and a recurring restore drill before storing operational data.

## Operations

- Inspect service state: `docker compose ps`
- Inspect logs: `docker compose logs --since=1h app caddy`
- Restart after a reviewed update: `docker compose pull && docker compose build --pull && docker compose up -d`
- Take and verify a backup before upgrades or schema changes.
- Do not run two application containers against the same SQLite database.
- Monitor free disk space, backup age, container health, TLS renewal, and application errors.

## Important limitations

This profile improves deployment isolation and TLS termination, but the backend still uses Python's standard-library `ThreadingHTTPServer`. That server is not yet replaced by a supported production application server, and the SQLite persistence model remains single-node. The login limiter is process-local. Verified email invitations, password reset, MFA, distributed rate limiting, schema-versioned migrations, off-host encrypted backup automation, tested restore procedures, monitoring/alerting, and an independent security review remain incomplete.

The current ESP32 build is a bench proof-of-concept: potentiometer input and LED command indicator, not a calibrated DO sensor or a safe aerator controller. Keep all physical actuation disconnected. A real deployment requires a selected and calibrated probe, independent actuator feedback, qualified electrical design, site-specific operating limits, emergency stop, supervised commissioning, and a documented hazard review.

Use this stack for controlled software evaluation only until the remaining gates in [production readiness](../production-readiness.md) are closed.
