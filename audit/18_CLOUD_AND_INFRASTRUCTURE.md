# Cloud and Infrastructure — PondIQ

## Deployment topology described by repository
- Frontend: Vercel at `https://pondiq.vercel.app`.
- Hosted API: Render Free in Singapore, `https://pondiq-api-gg5w.onrender.com`.
- Database: Neon PostgreSQL in Singapore.
- Redis throttling: Upstash TLS.
- Static docs/simulator and hardware lab served alongside frontend.

These details are project-authored deployment evidence dated 6 Dec 2026; current status was not independently checked in this audit.

## Cost/operational implications
- Render Free has cold starts and no high-availability SLA; free-tier service/database lifecycle and backups need active management.
- Neon/Upstash free tier quotas and connection limits must be tracked; expected steady-state cost cannot be inferred without load and retention assumptions.
- The user prefers zero-cost/free-tier services. A free evaluation stack is acceptable for demo/pilot only if its limits are explicit; production may require a costed migration.

## Release gaps
- Dedicated production secrets and key rotation.
- Scheduled encrypted off-host backups and restore drill.
- Monitoring, alerting, SLOs and incident runbooks.
- Production MFA/account lifecycle.
- Database lifecycle and connection management under cold starts.
- Health readiness/route probes and recovery test.
- Clear separation of development, test, staging and production credentials/data.

## Recommendation
Keep the current modular architecture and free-tier demo for controlled testing, but do not market it as production service. Before paid pilot, designate a service owner, budget/quotas, backup/restore, monitoring and security incident process. Do not enable paid infrastructure without explicit cost approval.