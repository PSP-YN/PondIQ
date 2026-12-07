# PondIQ / PondProof — Mysuru market and business model

**Evidence cut-off:** 7 December 2026
**Status:** desk research and commercial hypotheses; no customer interviews, paid deployments or field outcomes have yet been verified.

## Executive decision

Position PondIQ first as a **read-only dissolved-oxygen observation and incident-response workflow** for freshwater pond operators, hatcheries and producer groups. Do not sell an inexpensive DO probe or promise autonomous aeration. Integrate with a farm's existing, calibrated instrument where the farm can provide readings or an approved gateway. Sell the operational record: freshness and provenance, triage, acknowledgement, corrective-action capture, later recovery evidence and shift handover.

The local evidence supports a focused Mysuru discovery programme, not a claim of a large proven market. NABARD's Mysuru District Potential Linked Credit Plan 2026–27 reports 229 fish ponds over 77 hectares, alongside 7,047 fisheries families. The families count includes more than pond aquaculture and is not a customer count. The report also lists 2 hatchery units, 3 seed-production farms and 6 rearing centres; these are potentially more concentrated discovery targets than the broader family figure.

## Local market evidence and limits

| Published district indicator | Reported figure | What it means for PondIQ |
|---|---:|---|
| Fish ponds | 229 | A useful first-pass ceiling for identified pond units in this district dataset, not 229 qualified buyers. |
| Water spread | 77 ha | Indicates a relatively small, distributed pond base; multi-site support and low-touch onboarding matter. |
| Fisheries families | 7,047 | Sector context only. Do not multiply this by a device price; not all are pond farmers or decision-makers. |
| Hatchery units / seed farms / rearing centres | 2 / 3 / 6 | Prioritise these as structured operator interviews, subject to confirming current activity. |
| Fingerlings produced/supplied in FY 2024–25 | 129 lakh | Indicates a local seed-production ecosystem; not evidence of PondIQ demand. |

Primary local source: [NABARD, Mysuru District Potential Linked Credit Plan 2026–27, Fisheries section, pp. 77–78](https://www.nabard.org/auth/writereaddata/tender/pub_0601260543582028.pdf). District statistics in the report cite DAG 2023–24; do not present them as a live 2026 census.

The [Mysuru District Fisheries Department page](https://mysore.nic.in/en/fisheries/) is the official introduction route; it lists the Senior Assistant Director, Department of Fisheries, Madhava Hostel opposite the Veterinary Hospital Compound, K.R. Vanam, Mysuru 570008, phone 0821-2483533. Ask for the current extension / farmer-meeting route; do not assume a listed office contact is a pilot endorsement. Government FPO listings include **Mysore Fish FPCL**, **Matsyagiri FPCL** and **Sri Mathsya Siri Fish FPCL** ([Karnataka government FPO list](https://watershed.karnataka.gov.in/storage/pdf-files/Mysuru_FPOList.pdf)). The list does not prove current activity, membership, purchase authority or willingness to pilot; verify all four in direct outreach.

At the state level, the PIB reported Karnataka inland fish production of 4.37 lakh tonnes for FY 2024–25; this establishes sector context, not a PondIQ serviceable market ([PIB fisheries release, 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2225760&lang=13&reg=22)).

## Customer, user and payer map

| Segment | Daily user | Economic buyer / approver | Job to validate | Initial priority |
|---|---|---|---|---|
| Multi-pond farm / hatchery | Pond operator, night-shift operator, technician | Farm owner / hatchery manager | See which pond reading is stale or risky; preserve who responded and what happened next. | Highest |
| Small pond farmer | Farmer / family operator | Farmer or family business | Keep a simple reading and incident log; receive a clear next-step reminder. | High after usability testing |
| Fish FPO / cooperative | Field coordinator, member operators | FPO board / cooperative leader | Consolidate pond visits and operator records without taking over farm equipment. | High as a distribution and training channel |
| Fisheries office / KVK / university | Extension officer / researcher | Institution / project lead | Observe anonymised workflow adoption and data quality in a supervised pilot. | Partner channel, not initial payer |
| Sensor / aeration integrator | Installer / service engineer | Integrator business | Use a vendor-neutral incident and service record around supported instruments. | Later channel |

### Public user groups and outreach

No specific public Mysuru WhatsApp group, membership count or farmer conversation has been independently verified. Do not claim access to closed groups or scrape personal phone numbers. Ask the District Fisheries Office and the FPO representatives above for permission to attend an existing meeting or be introduced to interested operators. Other routes: KVK extension meetings, local hatchery/seed-rearing visits, fisheries market visits and farmer training events. Share the pilot-enquiry page and let the person opt in; do not bulk-add contacts to WhatsApp.

### Pain-point hypotheses to test (not customer quotes)

1. A daily handheld reading leaves long unobserved periods, especially outside staffed hours.
2. The value, instrument, calibration status, sampling location and time are not always preserved together.
3. When a low reading occurs, the next shift may not know who acknowledged it or what was done.
4. In multi-pond operations, a manager must prioritise which pond needs a re-check first.
5. Operators may be reluctant to pay for another sensor platform if they already own a handheld meter or an aerator controller.

The [Digital Personal Data Protection Rules, 2025](https://egazette.gov.in/WriteReadData/2025/267650.pdf) require clear purpose-specific notice and a usable rights/withdrawal mechanism, with staggered commencement provisions. PondIQ's current enquiry form is an engineering MVP; obtain privacy/legal review and a staffed grievance route before commercial launch. The first product test is not "will a farmer buy IoT?" It is whether a named operator and manager will consistently use the observation, response and handover workflow with the instruments they already trust.

## Competitors and alternatives

| Alternative | Strength | Gap PondIQ could test (not assume) |
|---|---|---|
| Manual handheld DO meter + notebook / spreadsheet | Familiar, direct measurement; no new platform dependency. | Readings and responses may be fragmented between people and shifts. Validate locally. |
| Hanna portable DO instruments | Established measurement instruments. | An instrument by itself is not a farm-wide incident and handover workflow. [Hanna India listing](https://www.hannainstruments.in/dissolved-oxygen-meter.html). |
| DFRobot SEN0237-A galvanic DO probe kit | Integration-friendly development component. | Requires system design, integration and field calibration; a module is not a certified farm-ready system. Retail listings below show this is not a ₹150 probe. |
| YSI ODO / ODO-T instruments | Higher-end instrument / probe pathway. | Procurement cost can dominate a small deployment. Verify specification, interface and service plan with supplier. |
| Agrinovo, BudMore, Eruvaka and other aquaculture automation vendors | Existing vendors already serve parts of the monitoring, control or farm-management need. | PondIQ should not claim to be first. Compete on an independently testable workflow and integration fit, not an unproven lower price. |

### Current India price checks (not a bill of materials)

| Example | Public listing checked for this research | Price shown |
|---|---|---:|
| DFRobot SEN0237-A galvanic probe + signal-converter kit | [DigiKey India exact SKU](https://www.digikey.in/en/products/detail/dfrobot/SEN0237-A/7897977) | ₹16,147.95 (listing snapshot; retrieved 7 Dec 2026) |
| YSI ODO/T probe, 1 m cable | [Cole-Parmer India model family](https://www.coleparmer.in/p/ysi-odo-t-optical-dissolved-oxygen-probe-and-cable-assemblies/73031) | ₹256,000 (listing snapshot) |
| YSI ODO/CT with conductivity, 1 m cable | [Cole-Parmer India exact option](https://www.coleparmer.in/i/ysi-odo-ct-optical-dissolved-oxygen-probe-and-cable-assembly-with-conductivity-sensor-1-m-cable/5935378) | ₹417,000 (listing snapshot) |

These are listing snapshots, may change, and are not necessarily equivalent products or complete systems. Validate the exact model, cable length, temperature/salinity compensation, interface, calibration solution, warranty, import duties, taxes, delivery and service. **Do not use the old ₹150–500 DO probe assumption.** An ESP32 board may be inexpensive; a trustworthy water-quality probe is not.

## Product proposition and boundaries

**Current MVP:** multi-pond software, observation validation and provenance, stale/out-of-order handling, risk prioritisation, named acknowledgement, corrective-action record, recovery verification, shift handover, audit history, operator-entered readings and opt-in synthetic emulator telemetry.

**Not a current capability:** calibrated live sensor acquisition, verified physical aerator feedback, safe mains/relay switching, autonomous aeration, predictive AI, field-validated fish survival improvement, energy savings or an SLA.

The ESP32-S3 lab runs compiled firmware in Espressif's emulator. Its potentiometer is a synthetic 0–9 mg/L input and its LED is a GPIO command observer. The browser can optionally send a labelled `ESP32_EMULATOR_SIM` observation to the test farm. That is an integration demonstration, not physical data.

## Business model — hypotheses to test

1. **Software-first farm subscription:** charge per pond or per site for the operations workflow, records, alerts and reporting. Hypothesis for price testing: ₹299 per pond per month (not an approved price, not validated willingness to pay).
2. **FPO / cooperative plan:** annual group subscription and onboarding workshop priced by member sites and support load; quote only after interviews.
3. **Institutional pilot:** time-limited evaluation with KVK, university, fisheries office or hatchery partner. Paid scope, data ownership and support must be agreed in writing.
4. **Integration / service channel:** paid onboarding, data integration and support via qualified sensor or aeration partners. Hardware sale is not required for the first MVP.

### Small, transparent revenue scenarios

Use the 229 listed ponds only as a **district discovery ceiling**. At a hypothetical ₹299 per pond per month:

| Hypothetical paying ponds | Annual recurring revenue before costs |
|---:|---:|
| 23 (~10% of listed ponds) | ₹82,524 |
| 57 (~25%) | ₹2,04,516 |
| 115 (~50%) | ₹4,12,620 |
| 229 (100%; unrealistic ceiling) | ₹8,21,652 |

This is arithmetic, not TAM/SAM/SOM or a sales forecast. It excludes the possibility that some listed ponds are inactive, unsuitable, unwilling to pay or already served. It also excludes hosting, support, travel, onboarding, tax, payment costs, sensor integration and sales acquisition. A district-only pond subscription is unlikely to sustain a full company by itself; expansion must be evidence-led into adjacent districts and institutional channels.

### Hardware economics and why the software-first sequence is rational

A low-cost controller board does not make a low-cost dependable DO installation. The DFRobot SEN0237-A is a galvanic probe kit, not an optical sensor; it lists at about ₹16.1k. Its manufacturer calls out fill solution and membrane maintenance (monthly solution replacement; membrane cap replacement every 1–2 months in muddy water or 4–5 months in clean water), plus calibration and temperature compensation. A YSI ODO/CT probe listing is ₹4.17 lakh for the 1 m variant. Add enclosure, power protection, waterproof connectors, mounting, cable, calibration consumables, communications, commissioning and service. No accurate all-in BOM or gross margin can be claimed without a chosen instrument, electrical design, supplier quotes and bench validation.

**Recommended offer initially:** software works with operator-entered readings or a customer's already-owned instrument; a future gateway is an optional integration quote, never bundled as a cheap sensor promise. Do not control a customer's mains aerator from this prototype.

## Environmental and economic measurement plan

Map to SDG 2 (food security), SDG 8 (productive work), SDG 9 (resilient infrastructure), SDG 12 (responsible production) and SDG 14 (aquatic ecosystems) only as intended alignment. Do not claim quantified impact before a pilot.

Measure during a supervised pilot: proportion of samples with a timestamp and method; stale/out-of-order rate; time from observation to acknowledgement; percentage of incidents with a corrective-action note; percentage with subsequent valid recovery evidence; handover completion; operator time spent on records; data availability; user return rate; and self-reported willingness to pay. Energy savings and avoided fish mortality require separate measured baselines and a study design; a software alert alone is not proof.

## 30 / 60 / 90-day validation gates

- **Days 1–30 — discovery:** 15–20 interviews across 2 hatcheries/seed farms, 5–8 pond operators, 2 FPO/cooperative representatives and 2 extension/institutional contacts. Observe the current process with permission. Ask for last incident examples, instrument used, reading cadence, staffing, recordkeeping, decision authority and budget owner. Gate: at least 5 operators confirm the same workflow gap and 2 agree to test the software with their existing instruments.
- **Days 31–60 — shadow workflow:** 1–2 partner sites use manual field entries or their existing export in parallel with their current process. No control commands. Review data quality, response workflow and handover with the supervisor weekly. Gate: at least 80% of agreed sample entries have method/time captured, and operators complete acknowledgement/action/handover without one-to-one prompting.
- **Days 61–90 — pilot decision:** compare workflow completion and operator effort with baseline, interview the payer, test ₹199/₹299/₹499 per pond per month price cards, and document integration requirements. Gate: at least one written pilot continuation or paid evaluation proposal, a named budget owner, documented support burden and a clear sensor-validation pathway. Otherwise reposition or stop.

### Interview questions

1. Walk through the last time you measured low DO. What was the instrument and when was the reading taken?
2. How do you know the meter was calibrated and where the sample was collected?
3. Who decides what happens, who acknowledges it and how does the next shift find the record?
4. How many ponds are actively managed and how are they prioritised?
5. What do you already pay for instruments, data, aeration electricity and maintenance?
6. Would you use a software-only log/alert layer with your current meter? What would make it not worth using?
7. Who signs off on a purchase and which budget does it come from?
8. At ₹199 / ₹299 / ₹499 per pond per month, what would you keep, reject or expect to be included?

## Safety, privacy and governance

Keep the MVP read-only. Field entry is operator-reported, not probe-verified. The pilot enquiry form requires explicit contact consent, stores a hashed one-time deletion token and purges expired records when the intake or admin inbox is accessed. Immediate token-based deletion is available. This lazy-expiry mechanism needs a scheduled purge job before claiming strict 90-day deletion in production. Do not store scraped group membership or non-consenting contacts. A real hardware phase needs a documented sensor specification, calibration/temperature compensation, enclosure and ingress rating, isolation/protection design, certified electrician review, independent equipment feedback, manual override, watchdog/failure behaviour, farm SOP and supervised commissioning before any actuation.

## Source register

- [NABARD Mysuru District Potential Linked Credit Plan 2026–27](https://www.nabard.org/auth/writereaddata/tender/pub_0601260543582028.pdf), Fisheries section, pp. 77–78; local pond/family/hatchery/rearing statistics cite DAG 2023–24.
- [Mysuru District Fisheries Department](https://mysore.nic.in/en/fisheries/), official contact route.
- [Karnataka government district FPO list](https://watershed.karnataka.gov.in/storage/pdf-files/Mysuru_FPOList.pdf).
- [PIB, Karnataka inland fish production FY 2024–25](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2225760&lang=13&reg=22).
- [DFRobot SEN0237-A](https://www.dfrobot.com/product-1628.html) (manufacturer specification) and [DigiKey India SKU listing](https://www.digikey.in/en/products/detail/dfrobot/SEN0237-A/7897977).
- [DigiKey India](https://www.digikey.in/) and [MG Super Labs](https://www.mgsuperlabs.com/) (current retailer listings; verify exact SKU and stock).
- [YSI ODO/T product family listing](https://www.coleparmer.in/p/ysi-odo-t-optical-dissolved-oxygen-probe-and-cable-assemblies/73031) and [YSI ODO/CT 1 m listing](https://www.coleparmer.in/i/ysi-odo-ct-optical-dissolved-oxygen-probe-and-cable-assembly-with-conductivity-sensor-1-m-cable/5935378) (model/cable-dependent prices; neither is an installed system cost).
- [Agrinovo case study](https://agrinovo.io/case-studies/pond-aerator-remote-control-dissolved-oxygen/), [BudMore AC-AA100](https://budmore.com/aeration-controller-ac-aa100/) and [Eruvaka](https://www.eruvaka.com/) (vendor descriptions, not independent comparative testing).
