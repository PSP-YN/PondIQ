# Risk Register — PondIQ

| ID | Risk | Severity | Mitigation |
|---|---|---|---|
| PQ-R01 | Sensor accuracy/drift invalidates monitoring | Critical for field claims | Physical probe bench validation and reference comparison; explicit data quality states. |
| PQ-R02 | Firmware/relay command causes physical harm | Critical | Keep actuation disabled; hazard analysis, independent feedback, qualified design and commissioning. |
| PQ-R03 | Fault interlock holds prior OFF command | High | Do not rely on demo control logic for safety; define fail-safe state with domain/electrical experts. |
| PQ-R04 | Cross-farm IDOR or device credential compromise | High | Multi-farm integration tests, key rotation, server-authoritative device mapping, independent AppSec review. |
| PQ-R05 | No MFA/account recovery | High | Complete TOTP enrollment/challenge/recovery and session revocation before commercial deployment. |
| PQ-R06 | Backup/restore failure | High | Scheduled encrypted off-host backups, restore drills and documented RPO/RTO. |
| PQ-R07 | Hosted evaluation free-tier downtime | Medium | Explicit pilot SLA limits, health monitoring and recovery runbook; migrate only with cost approval. |
| PQ-R08 | Misleading fish-health or energy claims | High | Keep claims limited to measured telemetry/traceability; validate biological outcomes separately. |
| PQ-R09 | No customer willingness-to-pay | High | Interviews and paid read-only pilots before feature expansion. |
| PQ-R10 | Operator burden / alarm fatigue | Medium | Co-design alerts and SOP; measure precision and support time. |

Severity is preliminary; reassess likelihood/residual risk after live pilot and independent safety/security reviews.