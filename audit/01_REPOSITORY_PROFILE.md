# Repository Profile — PondIQ

## Identity
- Repository: `PSP-YN/PondIQ`; public; default branch `main`; not archived.
- Source baseline before audit note: `7fc4acfacd70` (9 Dec 2026). Audit summary commit: `3b8231bb095a` (26 Dec 2026).
- Repository size reported by GitHub: 16,955 KB. Recursive tree: 208 entries, not truncated.

## Product identity
PondIQ is an aquaculture operations and response-assurance engineering prototype for freshwater hatcheries. The narrow intended commercial MVP is read-only dissolved-oxygen (DO) observation quality, freshness, alert acknowledgement, response evidence, recovery verification and shift handover.

## Technology profile
- Python 3 backend: legacy standard-library HTTP server for local development and FastAPI/Uvicorn ASGI entry point for production.
- SQLite for local development; Neon PostgreSQL for hosted persistence; Upstash Redis for shared login throttling according to deployment docs.
- Static HTML/CSS/JavaScript operator app and simulator under `docs/`.
- ESP32 firmware/Wokwi/Tinkercad simulation; read-only Linux YSI ODO/T Modbus RTU gateway prototype.
- Python standard library/unit tests, plus gateway dependencies isolated in `requirements-gateway.txt`.

## Important structure
- `backend/`: ASGI, HTTP server, database, migrations, bootstrap, backup, MFA primitives, control logic and sensor adapters.
- `firmware/`: ESP32 controller sketches and Wokwi simulator.
- `tools/`: gateway execution and support tools.
- `docs/product`, `docs/hardware`, `docs/engineering`, `docs/security`, `docs/privacy`, `docs/business`, `docs/deployment`, `docs/testing`, `docs/investors`, `docs/demo`.
- `tests/`: 28 named Python/browser/gateway/security test modules were visible in the recursive tree.

## Explicit product boundary
Current release is an engineering prototype; commercial MVP is read-only. The simulator uses synthetic values and the ESP32 potentiometer/LED is a bench demo. It is not a calibrated DO sensor, certified controller or proven farm installation.