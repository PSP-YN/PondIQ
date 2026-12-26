# File Inventory — PondIQ

Recursive tree at inspected source head: 208 entries, `truncated=false`.

Key areas:
- `backend/`: ASGI, legacy server, DB/Postgres, migrations, backup, bootstrap, MFA, control logic and sensor contracts/gateway.
- `firmware/`: ESP32 controller sketches and Wokwi files.
- `docs/product/`, `docs/hardware/`, `docs/engineering/`, `docs/security/`, `docs/privacy/`, `docs/business/`, `docs/deployment/`, `docs/testing/`, `docs/investors/`, `docs/demo/`.
- `tests/`: 28 modules covering backend routes, auth, database, backup, migrations, sensor, YSI, emulator, simulator, hardware bridge and security.
- `requirements.txt`, `requirements-dev.txt`, `requirements-gateway.txt`.
- `audit/00_EXECUTIVE_SUMMARY.md` and detailed reports in this directory.

Not every file in the recursive tree was opened. The inventory is structural evidence, not a completed code review.