# Technical Architecture — PondIQ

## Current architecture
```mermaid
flowchart TD
  Probe[Existing DO probe] --> GW[Authorised vendor gateway / YSI read-only gateway prototype]
  GW -->|Versioned observation envelope| API[FastAPI / Uvicorn ASGI]
  API --> VAL[Identity, timestamp, units, range and freshness validation]
  VAL --> DB[(Neon Postgres hosted / SQLite local)]
  API --> RL[Upstash Redis login throttle]
  DB --> OPS[Static browser operations app]
  DB --> ALERT[Alert, acknowledgement, response, verify and handover]
  SIM[Browser simulator / ESP32 potentiometer] --> API
  CTRL[Control logic / actuator command demo] -. disabled in production .-> RELAY[No real actuation in MVP]
```

## Assessment
- The ASGI/legacy local server split allows local development and hosted production routing, but both paths must share behavior and tests.
- Canonical observation envelopes are a strong vendor adapter boundary: identity and pond association are server-authoritative, timestamps and units explicit, and sequence IDs idempotent.
- Vendor-specific YSI profile is read-only and verifies site-configured salinity before sending DO/temperature; it never writes configuration.
- The product's own architecture draws a clear line between observation, command requested, command accepted and independently verified physical actuator state.

## Recommended target
- Retain a modular monolith API, relational database and Redis throttling for early scale.
- Preserve immutable raw observations separately from versioned quality/risk interpretation.
- Keep device→pond binding server-authoritative and enforce tenant isolation in backend/service/database layers.
- Separate simulator, bench hardware, physical read-only gateway and actuation environment via distinct credentials and explicit configuration.
- If actuation is ever researched, use local controller interlocks, independent state feedback, manual override and emergency stop; do not expose relay control as a generic cloud toggle.
- Add metrics for gateway availability, read/parse failures, freshness, duplicate packets, reference agreement, alarm acknowledgement and restore recovery.