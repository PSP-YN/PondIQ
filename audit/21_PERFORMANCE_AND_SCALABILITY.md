# Performance and Scalability — PondIQ

## Current evidence
- Hosted evaluation architecture uses a single Render Free instance, Neon PostgreSQL and Upstash Redis per the production readiness document.
- Device polling gateway default interval is 30 seconds (minimum 5 seconds); each device produces one or more observations per interval.
- The application has no proven high-availability or large-scale load claim in inspected docs.

## Scaling risks
- Number of farms × ponds × devices × sampling interval determines ingest volume; store raw observations with retention/partitioning strategy.
- Long-lived API processes and connection pools need explicit tuning for free-tier PostgreSQL and Render cold starts.
- Browser dashboard polling/refresh must avoid repeated full-table reads and stale-state resets.
- Redis outage handling, DB reconnect and queue back-pressure require tests.
- Historical chart queries need time-window indexes and aggregation/downsampling at scale.

## Recommended strategy
- Pilot: one API instance + Postgres + Redis with conservative sampling and measured metrics.
- Early users: add ingest metrics, indexes, batched writes, queue only if needed, and per-farm quotas.
- Growing portfolio: partition/archive raw telemetry, add read replicas/aggregation and HA only when cost and load justify.
- Large operations: region/tenant isolation and device ingest gateways only after actual SLA and data volume demand.

No throughput, concurrency or latency benchmark was executed; estimates must remain assumptions until measured.