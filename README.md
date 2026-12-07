# PondIQ — Aquaculture Operations & Response Assurance

> **From pond reading to accountable response.**

PondIQ is an engineering prototype of a vendor-neutral-in-design monitoring and operations layer for freshwater hatcheries. The current hardware integration is one read-only YSI ODO/T RTU gateway profile; additional vendor adapters and field compatibility remain unvalidated. The first product focuses on trustworthy dissolved-oxygen (DO) observations and accountable pond-response workflows: Observe → Validate → Prioritise → Acknowledge → Respond → Verify → Handover. The current release remains an engineering prototype; the commercial MVP is read-only.

1. **Layer 1 — Water-Quality Sensing**: Multi-pond telemetry for Dissolved Oxygen (`mg/L`), Temperature (`°C`), pH, and TDS/EC (`ppm` / `µS/cm`), with synthetic diurnal patterns in the interactive simulator.
2. **Layer 2 — Edge Controller**: ESP32 proof-of-concept firmware (`src/main.cpp`) with two explicit pin maps: the physical ESP32 Dev Module profile and an ESP32-S3 simulation profile. The Wokwi circuit (`diagram.json`) runs the compiled `esp32s3_emu` firmware with GPIO 4 DO potentiometer, GPIO 18 aerator LED, GPIO 17 fault button, and GPIO 16 mode button.
3. **Layer 3 — Control & Safety Logic**: Deterministic hysteresis controller (`ON < 4.0 mg/L`, `Hold 4.0–5.2 mg/L`, `OFF > 5.2 mg/L`), distinct UI risk bands (`Critical < 3.0`, `Warning 3.0–4.49`, `Normal >= 4.5`, `Fault`), and sensor-fault interlock (blocks threshold decisions and holds the previous command in this demo; this behavior is not certified as physically safe).
4. **Layer 4 — Backend & Persistence**: Python HTTP+JSON development server (`backend/server.py`) plus FastAPI/Uvicorn production ASGI entry point (`backend/asgi.py`). Local development uses SQLite; the hosted API uses Neon PostgreSQL and Upstash Redis-backed login throttling. Persistence covers farms, ponds, seed batches, devices, calibrations, readings, alerts, acknowledgements, commands, shift handovers, energy/runtime tracking, and an operational audit trail with role-based access control.
5. **Layer 5 — Operator Application & Simulator**:
   - **Landing Page** (`docs/index.html` / `/`)
   - **Interactive Multi-Pond Simulator** (`docs/simulator/index.html` / `/simulator/`)
   - **Role-Based Operations App** (`docs/app/index.html` / `/app/`) supporting all 6 hatchery roles: Farm Owner, Hatchery Manager, Pond Operator, Technician, System Administrator, and Equipment Integrator.

## Product scope — PondIQ 1.0

The first commercial product is deliberately narrow: DO-first monitoring, measurement quality/freshness, calibration history, incident acknowledgement, response records, recovery verification, and shift handover. Existing vendor-authorised sensors and gateways are preferred over proprietary hardware lock-in.

The software MVP and repeatable demo do not require physical hardware. Browser and Wokwi simulations use synthetic readings and simulated outputs; they are not real DO probes, aerator feedback, or field validation. Real sensor integration is a separate bench-validated step before a supervised field pilot. Do not wire this prototype to live aerators or mains equipment. Production actuation is disabled by default with `PONDIQ_ENABLE_ACTUATION=false`; enabling this flag is not a safety approval.

See [PondIQ 1.0 product definition](docs/product/pond-oxygen-response-mvp.md) and [release gates/evidence register](docs/product/release-gates.md).

## Quick Start

### 1. Prepare the Python environment

Use Python 3.12 or newer. From the repository root:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Install the Playwright Chromium browser once for a new environment (or after upgrading Playwright):

```bash
python -m playwright install chromium
```

Keep the virtual environment activated for the commands below. On a fresh Linux machine, Playwright may also require its system browser libraries. See the [browser E2E test guide](docs/testing/browser-e2e.md).

### 2. Run the local development demo

```bash
python -m backend.server --port 8080
```

Then open:
- Landing Page: `http://127.0.0.1:8080/`
- Interactive Simulator: `http://127.0.0.1:8080/simulator/`
- Operations App: `http://127.0.0.1:8080/app/`

### 3. Run automated tests

**Basic local suite** — no PostgreSQL or Redis services are started. PostgreSQL persistence/backup and Redis integration tests are skipped unless their test endpoints and PostgreSQL client tools are configured:

```bash
python -m unittest discover -s tests -v
```

**Full integration suite** — starts disposable PostgreSQL 16 and Redis 7 Docker containers, then runs the same complete test discovery with all integration paths enabled:

```bash
./tools/run_integration_tests.sh
```

Requirements: Linux Docker Engine running and the Python virtual environment above activated. The script uses random container names, Docker-assigned ports bound only to `127.0.0.1`, temporary credentials, and tmpfs-only database storage. See the [local integration-test guide](docs/testing/local-integration-tests.md) for its isolation model and cleanup behaviour. It creates no Docker volumes and removes only its own labelled containers and temporary files on exit. It refuses to run if `PONDIQ_TEST_POSTGRES_URL` or `PONDIQ_TEST_REDIS_URL` is already set, so it cannot silently target an externally configured test database. PostgreSQL 16 client commands are provided through disposable containers; no host `pg_dump`/`pg_restore` installation is required. Do not stop or remove the test containers manually while the script is running.

### 4. Demo Role Credentials
All demo accounts use password `pondiq123` (role shortcuts only prefill the username; sign-in remains explicit):
- `operator` (Pond Operator)
- `manager` (Hatchery Manager)
- `owner` (Farm Owner)
- `technician` (Technician)
- `admin` (System Administrator)
- `integrator` (Equipment Integrator)

> **Demo-only security warning:** Seeded accounts share a demonstration password that is visible in the public source. The operations UI now requires explicit sign-in and no longer embeds that password. Use these credentials only with a local demo instance; do not expose this backend to the internet. Session tokens expire after 12 hours, and user-directory access plus demo reset are restricted to administrators. Device API keys are now stored as one-way hashes, and newly issued keys are shown once at registration. This does not by itself make the backend production hardened.

> **Important Safety Notice:** Demonstration thresholds (`4.0–5.2 mg/L`) and fault-hold behaviors are illustrative and must be validated with site-specific engineering review and physical safeguards before controlling live hatchery equipment. The browser simulator uses synthetic readings; the ESP32 proof-of-concept uses a potentiometer and LED, not a real DO probe or aerator.

## Hosted evaluation deployment

- Frontend: https://pondiq.vercel.app
- Legacy TATVA deployment alias: https://pondproof-tatva-2026.vercel.app (hostname only; product identity remains PondIQ)
- TATVA public source (PondIQ codebase): https://github.com/PSP-YN/PondIQ-TATVA-2026
- TATVA competitive research: [competitor comparison, Mysuru context and feasibility boundaries](docs/hackathons/COMPETITIVE-RESEARCH.md)
- TATVA judge pitch: [60-second live demo script](docs/demo/tatva-judge-pitch.md)
- API: https://pondiq-api-gg5w.onrender.com
- Hosted persistence: Neon PostgreSQL; shared login throttling: Upstash Redis
- API readiness was verified with HTTP 200 on 6 December 2026. The initial hosted farm and administrator have been provisioned. Hosted Redis-backed login throttling was verified with HTTP 401 and HTTP 429 responses, and the actual administrator login, `/api/auth/me` identity match, and logout each succeeded (HTTP 200). Broader authenticated farm workflows remain to be tested.
- Render Free may sleep after inactivity and the free Neon database has a limited lifetime. This is an evaluation deployment, not a high-availability or production SLA. See [the no-card hosting runbook](docs/deployment/no-card-hosting.md).

## Authentication and demo roles

The operations app and simulator backend streaming require explicit username/password sign-in. Role shortcuts only prefill the username field; they do not sign in automatically. The simulator remains usable without signing in, but it cannot stream telemetry until an authorised session is established. Seeded demo usernames are `owner`, `manager`, `operator`, `technician`, `admin`, and `integrator`. The shared demo password is intentionally treated as public sample data and must never be reused outside a local demonstration. Sign out revokes the current session; sessions expire after 12 hours. Only administrators can access the user directory or reset seeded demo data.

The older standalone page under the repository's top-level demo directory is a historical prototype. The current TATVA judge walkthrough is the five-pond simulator under docs/simulator/.

## No-hardware demo guide

Follow the [Mysuru market and business model](docs/research/mysuru-market-and-business-model.md), [90-day pilot validation plan](docs/business/mysuru-pilot-validation-plan.md), and [Kannada operator field guide](docs/kannada-field-guide/index.html). The public landing page now includes a consent-based pilot enquiry form; its global prospect inbox is restricted to the designated platform admin. Production must configure `PONDIQ_PILOT_ADMIN_USER_IDS`; without it the inbox fails closed. Manual field observations are operator-labelled and the emulator can stream clearly labelled synthetic samples to a selected test pond. The [Mysuru hackathon pitch](docs/demo/PondIQ-Mysuru-Hackathon-Pitch.pptx), [PDF version](docs/demo/PondIQ-Mysuru-Hackathon-Pitch.pdf), and [slide-by-slide speaker notes](docs/demo/PondIQ-Mysuru-Pitch-Speaker-Notes.md) are in docs/demo/. Current screenshots: [landing page](docs/demo/presentation-assets/landing-pondiq.png), [interactive simulator](docs/demo/presentation-assets/simulator-pondiq.png), and [hardware lab with wiring reference](docs/demo/presentation-assets/hardware-pondiq.png).

Follow the [software-only MVP demo runbook](docs/demo/no-hardware-mvp-runbook.md) for the repeatable low-oxygen, threshold-boundary, sensor-fault, recovery, alert, and audit walkthrough plus its acceptance checklist. For a presentation-ready local full-stack server and live compiled ESP32-S3 emulator, run `./tools/start_hardware_lab.sh` and use the [presentation pack](docs/demo/one-hour-presentation-pack.md). See the [browser E2E test guide](docs/testing/browser-e2e.md) for automated Chromium coverage. The Wokwi circuit is optional and virtual only. To run it in the actual electronics simulator, follow [the Wokwi Hardware Simulation guide](docs/hardware/README.md).

## Product and engineering readiness

The current hosted deployment is an evaluation environment, not a commercial production service. Field accuracy, sensor integration, electrical safety, customer demand, and measured business outcomes are not established. The release-gates register identifies evidence required before each maturity step.


See [Production Readiness, Safety Boundaries & Field Validation](docs/production-readiness.md) for the implemented-vs-simulated feature boundary, security blockers, delivery phases, and pilot exit criteria. The [self-hosted single-node runbook](docs/deployment/self-hosted-single-node.md) uses FastAPI/Uvicorn behind Caddy and is a controlled-evaluation deployment scaffold, not a declaration of commercial production readiness. The [no-card hosting plan](docs/deployment/no-card-hosting.md) documents a Render + Neon + Upstash evaluation deployment and its PostgreSQL migration gate. The [Oracle Cloud guide](docs/deployment/hosted-api-oracle-cloud.md) remains an optional alternative. Database versioning status and upgrade rules are in the [database migration policy](docs/engineering/database-migrations.md).


## TATVA – National Hackathon 2026

PondIQ is submitted as an open-problem solution for explainable pond oxygen-risk monitoring and accountable response workflows. The TATVA-specific improvement adds a versioned JSON incident-evidence export to the simulator, including synthetic-data provenance, validation flags, controller decision trace, recent samples and an unsigned, recomputable SHA-256 checksum.

See [TATVA submission brief, architecture, demo path and pre-existing-work disclosure](docs/hackathons/TATVA-2026.md). See the [TATVA competitive and feasibility research](docs/hackathons/COMPETITIVE-RESEARCH.md) for competitor evidence, local market context and explicit feasibility boundaries.

[Open the current PondIQ simulator screenshot](docs/demo/presentation-assets/simulator-pondiq.png) · [Open the current PondIQ hardware-lab screenshot](docs/demo/presentation-assets/hardware-pondiq.png). The older pre-redesign recordings are retained under docs/demo/archive/ and are not the current pitch assets.

## Documentation and startup plan

The structured documentation hub is at [PondIQ Handbook](docs/handbook/index.md). It includes the [startup and commercialisation plan](docs/business/startup-and-commercialisation-plan.md), [judge and investor evidence brief](docs/investors/product-and-evidence-brief.md), [technology roadmap](docs/engineering/technology-roadmap.md), [product requirements](docs/product/product-requirements.md), [developer/deployment guide](docs/guides/developer-and-deployment.md), [API reference](docs/engineering/api-reference.md), [data dictionary](docs/engineering/data-dictionary.md), and [supervised pilot protocol](docs/business/pilot-protocol.md).

**Current stage:** engineering prototype / pre-pilot. There are no verified field outcomes, paying customers, measured savings, or production-ready autonomous aeration claims. Read the release-gates and production-readiness documents before presenting or deploying the project.


- External Wokwi electronics simulation: `diagram.json`, `wokwi.toml`, and [Wokwi setup guide](docs/hardware/README.md). The optional Espressif esp-emu bridge remains documented in [hardware/esp-emulator](hardware/esp-emulator/README.md).


## Physical hardware concept

The Tinkercad Arduino Uno R3 logic demonstration is built and simulation-verified in the [PondIQ Tinkercad circuit](https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard) (saved title: **PondIQ - Water Quality Response Logic Demo**). It uses a synthetic potentiometer input on A0, an active-low fault button on D2, an active-low AUTO/MANUAL button on D3, and a green command-indicator LED on D9 through 220 Ω. Verified Serial Monitor scenarios: 3.15 mg/L → AUTO command ON; 7.65 mg/L → OFF; 4.50 mg/L → retain prior OFF state; manual override retained ON at 7.65 mg/L; returning to AUTO at 7.65 mg/L → OFF; injected sensor fault held the previous ON command while readings changed; clearing the fault at 7.65 mg/L resumed AUTO and turned the command OFF. Final saved simulator state: potentiometer position 0.85 (approximately 7.65 mg/L), AUTO, fault NO, command OFF, simulation running, collaboration pending 0 and connection `ok`. The supplied URL is an owner/editor link; a read-only public viewer link has not been verified and public sharing remains disabled. See the [wiring reference](docs/hardware/pondiq-tinkercad-wiring.svg), [live-exported Arduino sketch](hardware/tinkercad/pond_logic_demo.ino), [build and test guide](hardware/tinkercad/README.md), and [captured Tinkercad evidence](docs/demo/evidence/tinkercad/README.md). This is an Arduino Uno logic-only simulation, separate from the ESP32-S3 firmware path (`diagram.json`, Wokwi / Espressif esp-emu). The potentiometer is not a physical DO probe; the LED indicates a software command only and is not an aerator driver. No probe accuracy, calibration, field operation, independent actuator feedback, or physical safety has been validated.
