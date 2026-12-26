# Testing and Quality Assurance — PondIQ

## Test files observed
The recursive `tests/` tree contains 28 modules, including `test_admin_routes.py`, `test_api_workflow.py`, `test_app_logic.py`, `test_asgi_server.py`, `test_backend_security.py`, `test_control_configuration.py`, `test_control_logic.py`, `test_database_backup.py`, `test_database_migrations.py`, `test_esp_emulator_profile.py`, `test_frontend_auth_contract.py`, `test_hardware_bridge.py`, `test_mfa_primitives.py`, `test_migrations_cli.py`, `test_password_hashing.py`, `test_postgres_backend.py`, `test_postgres_backup.py`, `test_production_bootstrap.py`, `test_rate_limiter_redis.py`, `test_remote_bootstrap.py`, `test_render_proxy_ip.py`, `test_self_service_signup.py`, `test_sensor_contracts.py`, `test_session_lifecycle.py`, `test_simulator_browser.py`, `test_telemetry_provenance.py` and `test_ysi_gateway.py`.

## Documented test claims
README and production docs describe extensive Python tests and browser checks, but exact latest full-suite result must be obtained by running the current release commit. No test suite was run in this audit session.

## Required commands / environment
- Determine CI configuration and locked Python dependencies from requirements files.
- Run `python -m unittest discover -s tests -v` or repository's actual documented runner in a clean virtual environment.
- Run type/static checks if configured.
- Run Postgres integration only against disposable database, never production.
- Run browser E2E against isolated test server.
- Hardware tests must use mocked serial or isolated bench rig; no live actuator.

## Missing evidence
- Independent YSI physical probe bench validation.
- Sensor reference accuracy/drift test across temperature/salinity.
- Field data quality, freshness, operator adoption and real shift workflow.
- Load/soak tests for device ingress, concurrent farms and Redis/DB outages.
- Physical actuation and electrical safety are explicitly out of MVP.