# PondIQ — UDI Product UI/UX Specification

**Status:** implementation brief for the current operations platform  
**Source:** local Universal Design Intelligence task context pack, Product UI/UX Playbook, Design Intelligence Engine, Visual Hierarchy and Layout field guide, and selected Refactoring UI chapter notes.  
**Evidence boundary:** repository inspection and source-backed design principles; no new farmer/operator interviews or usability study are claimed.

## Product and users

PondIQ is an aquaculture hatchery operations and oxygen-safety workflow. Primary users are pond operators, hatchery managers, farm owners, technicians and equipment integrators. Highest-risk tasks: recognise a deteriorating pond, acknowledge an alert, check sensor trustworthiness, verify recovery and maintain a traceable shift handover.

## Design thesis

**A calm, legible hatchery control room.** The interface should feel like a dependable field instrument: clear, precise, quiet and operational. It should not resemble a decorative consumer dashboard or generic analytics template.

- Light theme is the default for routine operations; dark theme remains available for low-light control rooms.
- Forest-green is the primary action colour; water/teal is supporting information; amber means warning; red means critical/fault. Never communicate state by colour alone.
- Inter and system fonts for Latin; Noto Sans Kannada fallback for Kannada strings. Numeric telemetry uses tabular figures.
- Restrained surfaces, thin separators, deliberate whitespace and minimal elevation. No purple/blue gradients, gratuitous glass or oversized decorative cards.
- Real timestamps, units, provenance and freshness accompany telemetry. Synthetic values are labelled as simulation data.

## Information architecture

1. **Overview:** hatchery status, priority ponds, critical alerts, device freshness and recent operator activity.
2. **Ponds & Control:** pond selection, DO trend, water-quality context, mode, aerator command, control reason and safety interlock.
3. **Alerts & Verification:** severity, source, timestamp, acknowledgement, response owner, equipment feedback and recovery evidence.
4. **Shift Handover:** unresolved risks, completed work, next actions, outgoing/incoming operator and audit trail.
5. **Devices & Calibration:** device identity, last-seen time, probe health, calibration history and fault recovery.
6. **Reports & Audit:** filterable events, readings, command history, exports and evidence provenance.
7. **Edge API Sandbox:** integration contract, device authentication and sample telemetry.
8. **Hardware Lab:** reproducible firmware simulation and the exact boundary between emulated and physical hardware.

## Critical interaction contracts

- Make the most urgent pond/action discoverable before secondary metrics.
- Show the control decision and its reason beside the DO reading; distinguish command state from verified physical equipment state.
- A stale, missing, out-of-range or faulted reading must never look normal.
- Manual override, reset, access changes and other high-impact actions need clear consequences, permission checks and confirmation where appropriate.
- Preserve operator recovery: actionable errors, retry guidance, visible loading/success/failure and no silent state changes.
- Keep simulated telemetry, hosted telemetry and physical device telemetry visually distinct.
- No demo control may imply it energizes a physical relay.

## Responsive and accessibility requirements

- Reflow intentionally from 320 CSS px to wide desktop; do not shrink a desktop dashboard onto mobile.
- Minimum 44–48 px practical touch targets, visible focus, semantic headings, labelled controls, keyboard operation and reduced-motion support.
- Use text + icon/shape + colour for status. Keep contrast legible in both themes and all control states.
- Test long pond names, Kannada labels, large numeric values, empty/loading/error/offline states and 200% zoom.
- Automated accessibility checks are necessary but not certification; manual keyboard and screen-reader checks remain required.

## Acceptance criteria

- Every visible action has a real outcome or is clearly disabled with an explanation.
- No fabricated live metrics, connectivity indicators or calibration due dates.
- Show data source, timestamp and freshness; expose the model boundary on simulator screens.
- The primary task—identify a priority pond, inspect its reading and understand the required response—works without navigating unrelated sections.
- Verify desktop, tablet and narrow mobile screenshots plus keyboard focus and functional regression tests before release.

## Explicit limitations

This is a design and implementation specification, not evidence of field validation. The current simulator remains a deterministic synthetic teaching model. The ESP32 sketch remains a proof-of-concept; no real dissolved-oxygen probe, isolated relay, aerator, electrical safety or hatchery field deployment is certified by these software checks.
