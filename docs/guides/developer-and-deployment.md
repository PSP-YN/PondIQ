# PondIQ — Developer and deployment guide

## 1. Repository map

- `backend/`: Python API, database, authentication, and control logic.
- `firmware/`: ESP32 proof-of-concept firmware and Wokwi circuit assets.
- `tests/`: Python unit and integration tests.
- `tools/`: development and validation scripts.
- `docs/index.html`, `docs/assets/`: GitHub Pages landing site.
- `docs/app/`: browser operations application.
- `docs/simulator/`: synthetic simulator.
- `docs/handbook/`, `docs/guides/`, `docs/engineering/`, `docs/product/`, `docs/business/`, `docs/investors/`: written documentation.

The `docs/` directory is also the GitHub Pages publishing root. Its HTML/JS application files are intentional runtime assets, not misplaced prose documentation.

## 2. Local prerequisites

- Python version compatible with the repository's CI workflow.
- Git.
- PlatformIO CLI / PlatformIO IDE for firmware build.
- A modern browser.

Check repository configuration and CI workflow for the currently pinned toolchain. Do not assume the host machine has the same versions as CI.

## 3. Run the backend and web app

From the repository root:

```bash
python -m backend.server --port 8080
```

Open:
- Landing site: http://127.0.0.1:8080/
- Simulator: http://127.0.0.1:8080/simulator/
- Operations app: http://127.0.0.1:8080/app/

Keep the backend bound to a trusted local interface for development. Do not expose the development server directly to the public internet.

## 4. Run tests

```bash
python -m unittest discover -s tests -v
```

CI additionally checks browser JavaScript syntax and builds the ESP32 firmware. Use the exact commands in `.github/workflows/` as the source of truth.

## 5. Demo credentials

The seeded demo accounts share a public demonstration password. These credentials are for a local demo only. Never reuse them, expose the seeded backend publicly, or treat the demo identity setup as production authentication. The UI requires explicit sign-in; role shortcuts only prefill a username.

## 6. Data and simulation boundary

- Browser simulator readings are synthetic.
- Seeded ponds, readings, alerts, and users are demonstration data.
- ESP32 proof-of-concept input is a potentiometer representing illustrative DO.
- LED output represents a command indicator, not an actual aerator or verified relay.
- Thresholds are demonstration values, not universal aquaculture recommendations.

Do not use the simulator to make real farm control decisions.

## 7. GitHub Pages

The public static website is published from `docs/`. Preserve these routes:
- `/`
- `/app/`
- `/simulator/`

Written handbook pages are stored alongside the site under dedicated subdirectories. Before changing publishing settings or moving application files, test all routes and relative asset paths on a branch preview.

The Python backend is not hosted by GitHub Pages. A public static site cannot provide the private API/database functionality by itself.

## 8. Safe contribution workflow

1. Create a feature branch.
2. Keep changes small and scoped.
3. Add or update tests for behavior changes.
4. Run Python tests and relevant browser/firmware checks.
5. Inspect the diff for secrets, demo claims, and tenant-scope omissions.
6. Update the relevant docs.
7. Open a pull request and wait for required CI/review.
8. Do not merge or deploy without the repository owner's approval.

## 9. Before any production deployment

Complete the blockers in [production readiness](../production-readiness.md) and the [technology roadmap](../engineering/technology-roadmap.md), including distributed throttling, verified account recovery/MFA, full tenant-isolation tests, production database migrations, backup/restore, monitoring, real probe validation, and safety review.
