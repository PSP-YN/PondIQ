# Feature Inventory — PondIQ

| Feature | Evidence | Status |
|---|---|---|
| Landing page and product website | `docs/index.html`, `docs/assets/` | IMPLEMENTED; hosting status is project-reported, not rechecked here |
| Multi-pond simulator | `docs/simulator/`, browser tests | IMPLEMENTED AS SIMULATOR; values are synthetic |
| Role-based operations app | `docs/app/`, API and role definitions | IMPLEMENTED IN PROTOTYPE; six roles documented; live user journeys not independently rerun |
| Farm/pond/device management | `backend/server.py`, DB/migrations, signup tests | PARTIALLY COMPLETE; production multi-farm validation remains |
| DO-first observation validation | `backend/control_logic.py`, sensor contracts | IMPLEMENTED IN CODE; threshold/fault policies are not biological recommendations |
| Alert and response acknowledgement | backend/API/workflow tests | IMPLEMENTED IN PROTOTYPE; real farm adoption unverified |
| Shift handover and audit history | backend persistence/API/docs | IMPLEMENTED IN PROTOTYPE; operational process not field validated |
| ESP32 control demo | `firmware/`, Wokwi | SIMULATION/BENCH ONLY; potentiometer simulates DO, LED simulates output |
| Read-only YSI ODO/T gateway | `backend/sensors/ysi_gateway.py`, `docs/hardware/ysi-odo-rtu-gateway.md` | SOFTWARE PROTOTYPE; mocked transport tests, no physical probe |
| Device API keys | `backend/database.py`, tests | HASHED AT REST / RETURNED ONCE by code and test definitions; no test rerun |
| MFA | `backend/mfa.py`, `docs/security/mfa-design.md` | PRIMITIVES IMPLEMENTED; enrollment/login/recovery are not wired; not enabled |
| Hosted deployment | production readiness guide | HISTORICAL DEPLOYMENT CLAIM, dated 6 Dec 2026; current live status not checked |
| Autonomous aerator control | product/release gates | DISABLED BY DEFAULT; no commissioning approval |
| AI prediction / mortality reduction | product docs | NOT PART OF MVP; no validated model |

## Explicitly not established
- Physical probe accuracy, calibration, long-term drift, water ingress, power/electrical safety or installation qualification.
- Any fish mortality reduction, energy savings, feed conversion improvement or biological outcome.
- A production SLA, high availability, independent penetration test or paying farm customer.