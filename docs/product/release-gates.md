# PondIQ release gates and evidence register

PondIQ uses evidence-based release states. Passing software tests does not establish sensor accuracy, electrical safety, biological benefit, or commercial demand.

| Gate | Required evidence | Current status |
|---|---|---|
| G0 — Reproducible software demo | Clean install, deterministic synthetic scenarios, automated tests, clear demo labels | Local validation complete: 272 tests, 0 skipped, 0 failed on Python 3.15.2 with disposable PostgreSQL 16/Redis 7; firmware, browser, frontend-label accessibility contracts, CSP, session/password-change multi-tenant audit and rollback, PostgreSQL TLS policy, live ESP32-S3 emulator fault/recovery and container checks passed. GitHub Actions on PR #8 is externally blocked before runner allocation. Vercel Preview previously succeeded on head `87960fd`; the new head's hosted result is pending verification. |
| G1 — Read-only product MVP | DO-only user workflow, measurement provenance/freshness, incident and handover traceability | Existing operations foundation; product simplification and data-contract work remain |
| G2 — Bench validated | Selected real probe, vendor interface, calibrated reference comparison, drift/fault tests | Not started / no selected production probe |
| G3 — Supervised pilot ready | Site consent, safety review, encrypted backups, restore drill, security review, operator SOP | Not ready |
| G4 — Pilot validated | Read-only field data, completeness/freshness, reference agreement, workflow adoption, buyer feedback | No field evidence |
| G5 — Commercial production | Support ownership, monitored service, SLOs, recovery, MFA/account lifecycle, tenant review, operational runbooks | Not ready |
| G6 — Actuation commissioning | Hazard analysis, independent feedback, local safety controls, qualified sign-off, farm approval | Explicitly disabled by default in production |

## Security and operations checkpoint — 8 December 2026

The route-to-persistence audit and adversarial test review are recorded in [`docs/security-operations-audit.md`](../security-operations-audit.md). The live ESP32-S3 emulator was exercised directly using `hardware/esp-emulator/bridge.py` from this feature worktree: low DO→ON; injected fault holds ON; high DO during fault still holds ON; clearing the fault in AUTO recovers OFF. Final state: high synthetic DO, AUTO, fault clear, virtual output OFF. Implemented in this checkpoint: tenant-scoped, transactionally coupled login/logout audit events; account-global password-change audit events in every current farm membership, with all audit writes, the password update and other-session revocation committed or rolled back atomically on both SQLite and PostgreSQL; remote PostgreSQL TLS enforcement for application and backup connections; and request-log duration/status severity with checks that resource identifiers, credentials, headers and request bodies are not logged. The full local integration harness passed 272/272 tests, including the hardware-bridge fault-settle and PostgreSQL multi-tenant password-change audit/rollback regressions. No new MFA flow, backup schedule, remote destination, monitoring service, SLO, production setting or actuation capability was added.

## Actuation feature gate

`PONDIQ_ENABLE_ACTUATION` defaults to `false` in production. Enabling it is not a certification or safety approval. It is permitted only for a separately controlled commissioning environment after the G6 evidence is reviewed and documented. The default development behavior exists solely to support simulator demonstrations.

## Investor evidence policy

Only claim capabilities that have reproducible evidence. Label simulated readings, bench prototypes, planned integrations, and field-validated performance separately. Do not claim paying customers, recurring revenue, retention, mortality reduction, energy savings, sensor accuracy, regulatory compliance, or production SLA without documented evidence.

## PR #8 verification and hosted CI status

PR [#8](https://github.com/PSP-YN/PondIQ/pull/8) is open and unmerged on branch `feature/pond-tinkercad-canonical-sync-20261208`.

- Basic Quick Start suite on Python 3.15.2, with integration URLs unset: **267 tests ran, 10 PostgreSQL/Redis integration tests skipped, 0 failures** (77.941 seconds).
- Local full integration suite: **272 passed, 0 skipped, 0 failed** on Python 3.15.2 with disposable PostgreSQL 16, Redis 7 and PostgreSQL 16 client containers (97.498 seconds). It includes auth-session and multi-farm password-change audit/rollback, PostgreSQL TLS policy, request-log route-template/secret-redaction and hardware-bridge fault-settle regression checks. The reproducible command is `./tools/run_integration_tests.sh`.
- Local Python compileall, JavaScript syntax, ESP32-S3 build, Docker image build, Compose/Caddy validation and container smoke tests passed.
- Vercel Preview was successful on the previous PR head `87960fd`; the security-checkpoint commit is awaiting its own hosted deployment result. Hosted frontend CSP/HSTS and API HSTS/readiness/CORS checks were verified on the previous head.
- GitHub Actions is **externally blocked before runner allocation**, not a code or test failure. The affected jobs completed in approximately 2–3 seconds with `runner_id=0`, an empty runner name and `steps=[]`; no workflow step started and the logs endpoint returned `BlobNotFound`.

| Run | Commit | Job IDs / attempts | Observed result |
|---|---|---|---|
| #617 — 47931073087 | Initial PR commit `87467326` | 147019330516 (attempt 1), 147019650277 (attempt 2) | Both failed before runner assignment; runner_id 0; no steps/logs |
| #618 — 47931346548 | PR head at attempt time `d42dd0f` | 147020287862 (attempt 1), 147020701736 (attempt 2) | Both failed before runner assignment; runner_id 0; no steps/logs |
| #619 — 47931555757 (`workflow_dispatch`) | PR head at attempt time `d42dd0f` | 147021047665 (attempt 1) | Failed before runner assignment; runner_id 0; no steps/logs |
| #620 — 47937432958 | PR head at attempt time `f466d92` | 147041705990 (attempt 1) | Failed before runner assignment; runner_id 0; no steps/logs |
| #621 — 47937802030 | PR head `87960fde` | 147042994193 | Failed before runner assignment; runner_id 0; no steps/logs; log endpoint `BlobNotFound` |

Do not classify these runs as failed application tests. Do not repeatedly rerun the same pre-runner failure. Resolution requires GitHub-hosted runner/account entitlement support outside this code change. No repository billing changes, extra token scopes, payment method, or self-hosted runner were configured.

Review coverage is limited: CodeRabbit returned a summary-only walkthrough with no inline findings and excluded the PNG evidence due to its path filter. Octopus Review did not produce a technical review because the organization reported that its review credits were exhausted. Neither bot provides an application-code finding to fix in this PR.

## Current known blockers

- No selected and bench-validated real dissolved-oxygen probe/interface; no calibration/reference comparison or longitudinal field dataset.
- No supervised field pilot, signed customer contract, paying customer, validated pricing, or independently measured product outcome.
- No independent actuator feedback or qualified electrical/safety commissioning; production actuation remains disabled by default.
- Evaluation hosting uses free-tier services and is not a production SLA.
- MFA persistence and TOTP/recovery-code primitives exist, but end-to-end enrollment, login verification and account-recovery flows are not integrated. The audit records enrollment-policy, recovery and key-custody blockers; no partial MFA UI is exposed (`docs/security-operations-audit.md`).
- Scheduled encrypted off-host backups, retention and hosted restore drills remain outstanding; PostgreSQL dump/restore has been exercised against a disposable local database only. Remote PostgreSQL connections now reject TLS downgrade modes. The backup runbook is an operator template, not an installed schedule (`docs/runbooks/backup-operations.md`).
- Independent security review, service monitoring/metrics/alerting/SLOs, broad commercial multi-tenant assurance and full WCAG 2.2 AA accessibility audit remain open.
- GitHub-hosted Actions runner allocation for PR #8 remains externally blocked as recorded above; local test validation is green.
