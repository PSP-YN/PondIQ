# PondProof — 60-second TATVA judge pitch

## 0–10 seconds: problem

“Dissolved oxygen can fall before dawn, but a sensor alert alone does not tell a hatchery team whether the reading is trustworthy, who responded, or whether the pond recovered.”

## 10–20 seconds: solution

“PondProof is an operations layer that connects observation validation, pond prioritisation, human acknowledgement, response records, recovery verification and shift handover. It is designed to work around existing equipment rather than replace every probe or controller.”

## 20–42 seconds: live demonstration

“Here is pond P-03. I trigger a repeatable low-oxygen event. The deterministic controller explains why it requests an ON command. Now I inject stale telemetry: the reading is no longer treated as fresh. I inject a sensor fault: the system holds the previous command rather than trusting an invalid measurement. I restore the sensor and demonstrate the high-oxygen hysteresis recovery.”

## 42–52 seconds: evidence

“I export the incident as versioned JSON. It records synthetic-data provenance, thresholds, quality flags, the decision reason and event trace. The SHA-256 value is an unsigned checksum, not a digital signature.”

## 52–60 seconds: credibility

“This is an engineering prototype, not a field-validated safety controller. The browser demo uses synthetic data; the underlying PondIQ codebase includes one read-only YSI ODO/T gateway profile, but no physical probe or aerator is connected. Our next step is a supervised read-only hatchery pilot.”

## Judge demo checklist

- Use the public simulator without signing in.
- Pause the simulation clock before triggering presets, so the scenario remains stable while explaining it.
- Use P-03 and demonstrate low DO, stale telemetry, sensor fault, sensor recovery, high-DO recovery and evidence export.
- Keep the synthetic-data and no-physical-actuation boundary visible.
- Do not claim AI prediction, real sensor accuracy, reduced fish mortality, energy savings, commercial customers or a production SLA.
- The Operations App is protected and requires an assigned account; do not present local demo credentials as hosted credentials.
