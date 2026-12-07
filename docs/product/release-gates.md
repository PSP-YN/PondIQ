# PondIQ release gates and evidence register

PondIQ uses evidence-based release states. Passing software tests does not establish sensor accuracy, electrical safety, biological benefit, or commercial demand.

| Gate | Required evidence | Current status |
|---|---|---|
| G0 — Reproducible software demo | Clean install, deterministic synthetic scenarios, automated tests, clear demo labels | Local validation complete 8 Dec 2026: 256 tests, zero skips, firmware/container/browser checks passed; feature-PR GitHub Actions must still pass on the exact PR commit |
| G1 — Read-only product MVP | DO-only user workflow, measurement provenance/freshness, incident and handover traceability | Existing operations foundation; product simplification and data-contract work remain |
| G2 — Bench validated | Selected real probe, vendor interface, calibrated reference comparison, drift/fault tests | Not started / no selected production probe |
| G3 — Supervised pilot ready | Site consent, safety review, encrypted backups, restore drill, security review, operator SOP | Not ready |
| G4 — Pilot validated | Read-only field data, completeness/freshness, reference agreement, workflow adoption, buyer feedback | No field evidence |
| G5 — Commercial production | Support ownership, monitored service, SLOs, recovery, MFA/account lifecycle, tenant review, operational runbooks | Not ready |
| G6 — Actuation commissioning | Hazard analysis, independent feedback, local safety controls, qualified sign-off, farm approval | Explicitly disabled by default in production |

## Actuation feature gate

`PONDIQ_ENABLE_ACTUATION` defaults to `false` in production. Enabling it is not a certification or safety approval. It is permitted only for a separately controlled commissioning environment after the G6 evidence is reviewed and documented. The default development behavior exists solely to support simulator demonstrations.

## Investor evidence policy

Only claim capabilities that have reproducible evidence. Label simulated readings, bench prototypes, planned integrations, and field-validated performance separately. Do not claim paying customers, recurring revenue, retention, mortality reduction, energy savings, sensor accuracy, regulatory compliance, or production SLA without documented evidence.

## Current known blockers

- No selected and bench-validated real dissolved-oxygen probe/interface; no calibration/reference comparison or longitudinal field dataset.
- No supervised field pilot, signed customer contract, paying customer, validated pricing, or independently measured product outcome.
- No independent actuator feedback or qualified electrical/safety commissioning; production actuation remains disabled by default.
- Evaluation hosting uses free-tier services and is not a production SLA.
- MFA persistence and TOTP/recovery-code primitives exist, but end-to-end enrollment, login verification and account-recovery flows are not integrated.
- Scheduled encrypted off-host backups, retention and recurring hosted restore drills remain outstanding; the PostgreSQL backup/restore utility has been exercised only against a disposable local database.
- Independent security review, service monitoring/alerting/SLOs, broad commercial multi-tenant assurance and full WCAG 2.2 AA accessibility audit remain open.
- Local feature-branch validation has passed; a fresh GitHub Actions run on the exact feature PR commit must complete successfully before merge.

- No selected and bench-validated real dissolved-oxygen probe/interface.
- No real sensor calibration/reference comparison or longitudinal field dataset.
- No customer pilot, signed contract, paid conversion, or validated pricing.
- No independent actuator feedback or qualified electrical/safety commissioning.
- Evaluation hosting uses free-tier services and is not a production SLA.
- No selected and bench-validated real dissolved-oxygen probe/interface.
- No real sensor calibration/reference comparison or longitudinal field dataset.
- No customer pilot, signed contract, paid conversion, or validated pricing.
- No independent actuator feedback or qualified electrical/safety commissioning.
- Evaluation hosting uses free-tier services and is not a production SLA.
- MFA persistence and TOTP/recovery-code primitives exist, but end-to-end enrollment/login/recovery flows are not integrated; verified account recovery, scheduled encrypted off-host backups/restore drills, independent security review, service monitoring/SLOs, and broader multi-farm security assessment remain release blockers.
- Browser tests cover key flows and responsive layout, but a full WCAG 2.2 AA accessibility audit is outstanding.
- GitHub Actions previously had runner startup failures before steps; a fresh feature-PR run must complete successfully before merge.
