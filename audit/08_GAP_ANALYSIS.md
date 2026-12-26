# Gap Analysis — PondIQ

## P0 — Before supervised field pilot
- **POND-P0-01: Real sensor bench validation.** Select one physical DO instrument, use its official register map, connect the gateway, verify power/RS-485 wiring through qualified personnel and compare measurements against a calibrated reference.
- **POND-P0-02: Calibration/freshness evidence.** Prove device time, observation time, receive time, source, calibration context, duplicate/out-of-order behavior and stale/missing readings using live data.
- **POND-P0-03: Production account and tenant security.** Run two-farm isolation tests, role tests, device-key rotation and production bootstrap/credential reset; verify no demo seed/credential leaks into production.
- **POND-P0-04: Safety boundary.** Keep actuation disabled; hazard analysis and qualified electrical engineering required before any command path reaches physical equipment.

## P1 — Before paid read-only pilot
- **POND-P1-01:** Run the full test suite and a release-commit CI run; production docs record prior GitHub runner startup failures.
- **POND-P1-02:** Schedule encrypted off-host backups; exercise restore and document RPO/RTO.
- **POND-P1-03:** Finish TOTP MFA enrollment/challenge/recovery and account recovery; cryptographic primitives alone are not account MFA.
- **POND-P1-04:** Independent security review, incident response and operator support ownership.
- **POND-P1-05:** Field pilot with read-only data, operator consent and measurable workflow outcomes.

## P2 — After evidence
- Add another vendor adapter only after the first one is field-proven.
- Expand pH/EC/TDS only after DO workflow value and integration economics are established.
- Add ML/advisory only with labelled longitudinal farm datasets and domain-reviewed acceptance.

## Non-goals
Do not build autonomous aerator switching, generic farm ERP, marketplace, AI fish-health diagnosis or mortality-reduction claims in the first commercial release.