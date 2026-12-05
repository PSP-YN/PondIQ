# PondIQ architecture

See the [technology roadmap](engineering/technology-roadmap.md) and [product/evidence brief](investors/product-and-evidence-brief.md) for the current architecture boundary and delivery stages.

PondIQ is proposed as a vendor-neutral software and operations layer. Its production data path should use only documented, vendor-authorised interfaces from installed probes and controller equipment. Where a device cannot expose data safely or economically, a reference local gateway can be evaluated; the current ESP32 sketch is a simulation/bench reference, not a certified controller.

Logical flow:

1. Existing DO probe and supporting water-quality probes, or an authorised vendor gateway.
2. PondIQ adapter validates timestamps, units, range, freshness and device health.
3. Site-specific rules use expert-approved DO thresholds and hysteresis; sensor faults are explicit.
4. An approved local controller interface can expose aerator state/commands after safety review; manual override is retained.
5. Local buffering protects event history during connectivity loss.
6. Cloud service stores multi-pond history, alerts, acknowledgement and audit events.
7. Operator console links readings to pond, species/life stage, seed batch and shift context.

The Wokwi reference uses a potentiometer as simulated DO, an LED as the relay-command indicator, and buttons for fault/manual-mode scenarios. It does not validate a real probe, aerator, electrical isolation, water ingress protection, network reliability or field performance.
