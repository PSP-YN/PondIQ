# PondIQ — Hosted API deployment (Oracle Cloud Always Free profile)

**Purpose:** connect the existing Vercel static frontend to the FastAPI backend without moving the SQLite database into a serverless runtime.

**Maturity:** controlled evaluation only. This is not a production approval, an SLA, or permission to connect physical aeration equipment.

## Architecture

- Frontend: Vercel static project, root directory `docs/`.
- API: this repository's FastAPI application (`backend.asgi:app`) on one Linux VM.
- Persistence: SQLite on the VM's persistent Docker volume at `/data/pondiq.db`.
- Login throttling: private Redis container on the same VM.
- TLS/reverse proxy: Caddy; only ports 80/443 are public.
- Browser requests: `docs/assets/config.js` points to the API HTTPS origin. FastAPI CORS accepts only the exact Vercel origin configured in `PONDIQ_ALLOWED_ORIGINS`.

The current backend deliberately uses one Uvicorn worker and one SQLite node. Do not scale it horizontally or put the SQLite file on a network filesystem.

## Why a VM instead of Vercel Functions

The backend is a long-running ASGI application with SQLite persistence, startup migrations, a local persistent data volume, and a Redis dependency for production login throttling. Vercel remains the static frontend host; the backend runs on a VM designed for persistent services.

## Compute profile

Oracle documents Always Free compute resources, including an aggregate allowance for Ampere A1 instances equivalent to up to 2 OCPUs and 12 GB RAM, plus 200 GB of combined block-volume storage in the tenancy's home region. Availability is region-dependent; an `out of host capacity` error means capacity is not currently available. Oracle also documents reclamation of idle Always Free instances, so this should not be treated as guaranteed hosting.

References:
- [Oracle Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- [Oracle Free Tier account terms](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm)

Suggested starting size for this prototype: **1 OCPU, 6 GB RAM, 50 GB boot volume, Ubuntu 24.04 ARM64**. The app, Redis, and Caddy are small; retain headroom for OS updates and backups. The VM.Standard.A1.Flex allowance is shared across all eligible instances in the tenancy.

## Provisioning checklist

1. Create an Oracle Cloud account and select the tenancy's home region. Create an Always Free-eligible Ampere A1 VM using Ubuntu 24.04 ARM64. Do not select paid shapes or paid storage.
2. Assign a reserved public IPv4 address. Record the public IP.
3. In the VM's network security list or network security group, allow:
   - TCP 22 from your own public IP only (SSH).
   - TCP 80 from the internet (Caddy HTTP challenge and redirect).
   - TCP 443 from the internet (HTTPS).
   - Do **not** expose TCP 8080, TCP 6379, or any database port.
4. Optionally use a DNS name such as `api.example.com` and point its A record at the reserved IP. If you do not own a domain, an IP-based hostname such as `<PUBLIC-IP>.sslip.io` can be used for evaluation; verify DNS resolution before relying on it. A real domain is preferable for a long-lived service.
5. Install Docker Engine and the Docker Compose plugin using Docker's official Ubuntu instructions: [Install Docker Engine](https://docs.docker.com/engine/install/ubuntu/).
6. Clone this repository onto the VM and enter the repository directory.
7. Copy `.env.example` to `.env`. Set:
   - `PONDIQ_DOMAIN` to the exact DNS hostname from step 4.
   - `PONDIQ_ALLOWED_ORIGINS=https://pondiq.vercel.app`.
   - Keep the Docker subnet and Caddy address defaults unless they conflict with the VM's network.
8. Create the first farm administrator using the interactive bootstrap command in [the single-node deployment runbook](./self-hosted-single-node.md). Do not use the public demo accounts or seed demo data.
9. Run `docker compose config --quiet`, then `docker compose build`, then `docker compose up -d`.
10. Verify `docker compose ps`, `docker compose logs --tail=100 caddy app`, and `curl --fail https://YOUR_API_HOST/api/health/ready`. Confirm the API is reachable only through Caddy on 443; Redis and app port 8080 must remain private.

## Connect the Vercel frontend

After the API hostname has a valid HTTPS certificate:

1. Edit `docs/assets/config.js` and set:
   ```js
   window.PONDIQ_CONFIG = Object.freeze({
     apiBaseUrl: "https://YOUR_API_HOST",
   });
   ```
2. Commit and push the change to `main`. Vercel's Git integration should build a new static production deployment.
3. Keep `PONDIQ_ALLOWED_ORIGINS` on the VM set to the exact frontend origin, normally `https://pondiq.vercel.app`. Add another exact origin only if you intentionally serve the app from that Vercel alias or a custom frontend domain.
4. Verify from the deployed site:
   - The landing page backend status changes from offline to reachable.
   - The Operations App can sign in with the administrator created during bootstrap.
   - `/api/auth/me`, overview, farm-scoped operations, and CSV/JSON exports work.
   - The simulator can sign in and stream only synthetic readings.
   - An unlisted browser origin receives no CORS permission.
5. Do not use the public demo password on the hosted service. Keep the administrator password unique and store it in a password manager.

The browser config file contains only a public API URL. Never put passwords, device keys, database credentials, or other secrets in `docs/assets/config.js`.

## Operations and recovery

Use the backup and restore commands in [the single-node deployment runbook](./self-hosted-single-node.md). The existing backup command creates an integrity-checked local backup but does not encrypt it, transfer it off-host, schedule it, or test tenant-level recovery. Before storing real hatchery data, configure encrypted off-host backups, retention, backup-age alerting, and recurring restore drills.

Keep the VM patched. Restrict SSH. Monitor disk usage, service health, TLS renewal, and logs. Do not expose Redis or the Uvicorn port. Do not enable unattended aerator actuation.

## Known limitations

- Oracle Always Free capacity is not guaranteed in every region, and idle instances may be reclaimed under Oracle's published policy.
- This profile remains a single-node SQLite deployment with one Uvicorn worker.
- CORS is origin control, not user authentication; all API authorization and farm membership checks remain mandatory.
- The static Vercel deployment is not a backend host. The API VM must be running for login, persistent operations, and telemetry.
- MFA, account recovery, scheduled encrypted off-host backups, restore drills, monitoring/alerting, and independent security assessment remain incomplete.
- All current sensor readings in the simulator are synthetic. No real probe, actuator, hatchery pilot, or measured savings are represented.
