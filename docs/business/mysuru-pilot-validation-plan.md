# Mysuru pilot validation plan

**Purpose:** turn PondIQ from an engineering prototype into a customer-validated read-only workflow. This plan does not assume a physical device purchase by the project team or the pilot partner.

## Initial partner targets

1. Mysuru district fisheries office — request the correct extension route and permission to meet active pond operators. Official directory: https://mysore.nic.in/en/fisheries/ (listed office phone: 0821-2483533).
2. Mysore Fish FPCL, Matsyagiri FPCL and Sri Mathsya Siri Fish FPCL — names appear in the Karnataka government FPO list: https://watershed.karnataka.gov.in/storage/pdf-files/Mysuru_FPOList.pdf. Confirm current status, leader and member interests before assuming they can host a pilot.
3. The district plan lists 2 hatchery units, 3 seed production farms and 6 rearing centres; use the official fisheries office to seek permission to interview their operators.
4. KVK / university extension contacts — request introductions through official institutional channels. Do not invent individual contact details or scrape private-group member lists.

## Pilot design

- Stage 1: user interviews, observation of existing reading and shift-handover process.
- Stage 2: read-only software workflow with manual field entries sourced from an operator's existing meter, or an existing authorised gateway export.
- Stage 3: compare source readings and the PondIQ record; evaluate data quality, acknowledgement, action capture and handover.
- No live aerator control. No claim of preventing mortality. No replacing the operator's SOP or emergency response.

## Metrics and gates

| Metric | How to measure | Go/no-go signal |
|---|---|---|
| Sample provenance completeness | % readings with method, observed time, operator, calibration evidence | ≥80% on agreed sample set |
| Alert acknowledgement | Median time from alert to named acknowledgement | Measurable and improving vs partner baseline |
| Response evidence | % incidents with a corrective-action entry | ≥80% during pilot |
| Recovery verification | % incidents with subsequent valid reading and named verifier | ≥70% where follow-up measurement is possible |
| Handover completion | % shifts with a completed record | ≥80% |
| Adoption | Weekly active named operators / invited operators | ≥60% after onboarding |
| Commercial signal | Written continuation intent and budget owner | At least one credible paid-evaluation discussion |

These are proposed pilot acceptance targets, not current product results.

## 90-day programme

**Days 1–30:** 15–20 interviews, 2–3 partner organisations, process maps and a baseline. Obtain verbal feedback and written consent for any data collection.
**Days 31–60:** supervised read-only workflow trial at 1–2 sites. Weekly review of sample completeness, alert usefulness, operator effort and data accuracy compared with the partner's instrument.
**Days 61–90:** price testing, support-cost measurement, outcome analysis and a documented go/no-go decision. Do not progress to hardware switching unless the probe, front-end, enclosure, power and electrical safety design pass independent engineering review.

## Budget discipline

Use a no-hardware first pilot wherever partner instruments already exist. Budget travel, operator time, onboarding and secure data hosting after obtaining actual quotes. Treat probe procurement and electrical commissioning as a separate future capex decision. Do not use generic ₹3,000–₹5,000 sensor-kit blogs to represent a reliable calibrated DO installation; current probe listings range from ~₹16k for the DFRobot module to several lakh for YSI ODO variants.

## Data and consent

Collect only the fields required for the pilot. Obtain explicit permission before recording farm-specific readings, photos, location or named worker actions. The public web enquiry is for people who ask to be contacted; it is not a scraped lead list or marketing consent. Retain enquiry details for 90 days unless the submitter requests deletion sooner. Agree ownership, access, retention and permitted use of pilot telemetry before a site starts.
