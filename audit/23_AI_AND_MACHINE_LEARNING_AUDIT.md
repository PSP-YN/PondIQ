# AI and Machine Learning Audit — PondIQ

## Current product boundary
The DO-first MVP is deterministic and read-only. The inspected README and product docs explicitly defer predictive ML and fish mortality reduction claims. No operational AI model was identified as part of the MVP.

## Appropriate future use
- anomaly triage only after labelled sensor/farm context exists;
- explanation of observation quality and missingness;
- trend summaries constrained to measured data;
- maintenance suggestions based on manufacturer-approved guidance.

## Safety and evidence requirements
- A model must not replace farm thresholds or operator SOP.
- Do not train from synthetic simulator data as if it were biological field data.
- Use pond/farm-grouped temporal splits to avoid same-pond leakage.
- Validate calibration, domain shift, sensor quality and uncertainty; abstain on insufficient data.
- Keep any actuation outside an AI agent; deterministic qualified local controls only.

## Verdict
AI is not required for the first commercial MVP and is best deferred until paid field pilots supply reliable longitudinal data.