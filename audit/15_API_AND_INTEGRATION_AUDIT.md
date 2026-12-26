# API and Integration Audit — PondIQ

## API implementation
- Production application entry point: `backend/asgi.py` (FastAPI/Uvicorn).
- Local development/legacy entry point: `backend/server.py` (standard-library HTTP server).
- API contract documentation: `docs/engineering/api-reference.md`.
- Device ingestion authenticates using `X-Device-Key`; user endpoints use bearer session tokens; farm selection may use `X-Farm-ID`.

## Sensor integrations
- Vendor-neutral canonical envelope with schema version, registered device/pond, sequence ID, observation time, sensor identity, DO measurement, optional temperature/salinity and quality flags.
- Generic Modbus adapter is intentionally limited; manufacturer-specific register map, scaling, signedness and function code must come from documentation.
- YSI ODO/T profile decodes DO Float32 at input registers 0x0002–0x0003 and temperature at 0x0006–0x0007; reads configured salinity at holding registers 0x0400–0x0401 and refuses submission if it does not match site-confirmed salinity. Gateway is read-only.

## API risks / validation
- Confirm local HTTP server and ASGI behavior match for auth, rate limit, errors, CORS, validation and audit.
- Run the exact API acceptance matrix on a disposable database and production-like deployment.
- Verify device replay/idempotency, sequence conflicts, key revocation, stale clocks and pond/device mismatch.
- CORS uses explicit allowed origins in ASGI; production requires HTTPS; no wildcard origins should be accepted.
- Check reverse proxy trust and client IP parsing; deployment sits behind a TLS proxy.

## Limitations
No live authenticated farm workflow or physical gateway transaction was re-run in this audit. The YSI adapter tests are described as mocked transport tests.