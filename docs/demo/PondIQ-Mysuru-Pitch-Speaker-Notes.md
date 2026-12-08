# PondIQ — Mysuru Hackathon Pitch Notes

**Presentation:** PondIQ-Mysuru-Hackathon-Pitch.pptx
**Length:** 17 slides · 16:9
**Suggested delivery:** 7–8 minutes, followed by a live simulator walkthrough

## Core one-line proposition

PondIQ is a read-only operations layer for freshwater hatcheries. It connects dissolved-oxygen observations to data-quality checks, human acknowledgement, recorded response, recovery verification and shift handover — around the instruments farms already use.

## Slide-by-slide narration

### 1. PondIQ — from pond reading to accountable response (20 sec)

“PondIQ is focused on a practical operational question: when a pond reading needs attention, can the team tell whether that reading is trustworthy, who owns the response, what was actually done and whether recovery was later verified? We have built a software prototype to demonstrate that workflow. We are not presenting a field-proven sensor or an autonomous aerator controller.”

### 2. A reading is not a completed response (30 sec)

“Monitoring is one part of the job. A number by itself does not capture its source, method, freshness, calibration context, responsible operator or follow-up. The issue we want to validate is whether current records, separate dashboards and shift communication make this chain difficult to reconstruct. This is a problem hypothesis; we have not completed farmer interviews or collected customer quotes.”

### 3. Mysuru has a real aquaculture ecosystem (25 sec)

“NABARD’s Mysuru District Potential Credit Plan 2026–27 reports 229 fish ponds across 77 hectares. It lists two fish-seed hatchery units, three seed-production farms and six rearing centres. The report also records 7,047 families engaged in the wider fisheries sector. That last number is not a count of pond operators or software buyers. These statistics give us a local discovery starting point, not a total addressable market and not evidence of demand.”

### 4. PondIQ sits around existing instruments (25 sec)

“We are not trying to replace a farm’s existing meter, probe or aerator controller. The first release is read-only. It brings observations from an operator, a compatible read-only source or a synthetic simulator into one workflow. It checks data quality and freshness, prioritises pond risk and records what the human team did next. The command state and actual equipment feedback remain separate.”

### 5. Seven steps turn an observation into an incident record (30 sec)

“The sequence is observe, validate, prioritise, acknowledge, respond, verify and hand over. The difference is that response is not considered complete merely because an alert was generated or a software command was requested. We want a named owner, a recorded corrective action, a later verification and a useful handover to the next shift.”

### 6. Public product experience (20 sec)

“The public website explains the scope first and shows a five-pond synthetic fixture. The simulator can be opened without a login. The Operations App is a protected workspace and requires an assigned account; it is not the primary public judge flow. We have also provided a Kannada field guide for the operator-facing workflow.”

### 7. Repeatable simulator scenarios (35 sec)

“The simulator allows the judge to select a pond and trigger low oxygen, threshold boundaries, sensor failure, stale telemetry, drift, recovery, overfeeding or aerator-unavailable scenarios. You can observe the changed risk state and controller explanation, then export the incident evidence. All values on this page are synthetic. They are not connected to a real pond, probe or aerator.”

**Suggested live sequence:** Open https://pondiq.vercel.app/simulator/; pause the model; select P-03; choose Low DO; inspect the decision and trend; inject Sensor Failure or Stale Telemetry; restore the sensor; apply High DO Recovery; download the JSON evidence. Do not sign in to the hosted Operations App with local demo credentials.

### 8. Incident evidence export (25 sec)

“The exported JSON contains the schema version, synthetic provenance, scenario inputs, thresholds, validation flags, recent samples and decision/event trace. It also includes a SHA-256 checksum computed over the payload before the integrity object is added. That digest is unsigned and recomputable. It is not a digital signature, proof of origin or a tamper-proof ledger.”

### 9. Technical architecture (30 sec)

“The system separates three origins. Manual readings are explicitly marked unverified unless supporting calibration evidence exists. One YSI ODO/T RTU read-only gateway profile is implemented in the codebase, but it has not been commissioned against a physical probe in this project. Simulator and emulator inputs remain synthetic and are restricted from production physical telemetry. Observations pass identity, tenant, freshness and quality checks before being stored and used in the role-scoped operator workflow.”

### 10. Hardware proof-of-concept (40 sec)

“The ESP32-S3 proof-of-concept exercises compiled firmware using a potentiometer as a synthetic dissolved-oxygen input. GPIO 17 injects a sensor fault, GPIO 16 selects operating mode and GPIO 18 drives a green command LED. The LED represents a software output only; no relay, motor, mains circuit or physical aerator is attached.

“There are two different simulator tracks. The actual ESP32-S3 firmware is exercised through Wokwi and the Espressif emulator. Tinkercad Circuits is prepared as a separate Arduino Uno R3 logic-only demonstration with A0, D2, D3 and D9. The sketch and wiring reference are in the repository, but a saved/published Tinkercad project URL has not yet been created. We will not label that Arduino Uno sketch as an ESP32 simulation.”

### 11. Positioning in an established category (25 sec)

“DO monitoring and aeration automation already exist commercially. AIOTA, BudMore and Eruvaka are examples in this category. PondIQ should not claim that sensing, pond dashboards or alerts are new. Our hypothesis is that some farms may value a consistent incident and handover record around their existing equipment. Whether that is differentiated enough to matter commercially must be tested against current products and customer workflows.”

### 12. Business model hypothesis (25 sec)

“The model to test is per-pond software for individual farms, group agreements for FPOs and cooperatives, and onboarding or integration support where authorised instruments expose compatible data. ₹199, ₹299 and ₹499 per pond per month are price-test points, not established prices. The example annualised revenue arithmetic on the slide is illustrative only; we have no paying customers or validated willingness to pay.”

### 13. Ninety-day validation plan (30 sec)

“In the first 30 days, speak with 15 to 20 operators and buyers across two or three organisations and map how readings and handovers currently work. In days 31 to 60, run a supervised shadow workflow at one or two partner sites using existing instrument data. In days 61 to 90, evaluate data provenance, freshness, acknowledgement time, corrective-action records, recovery evidence, operator effort, support burden and price acceptance. Then make a written go/no-go decision.”

### 14. Current evidence maturity (30 sec)

“The software workflows and repeatable simulator are implemented. The compiled ESP32-S3 demonstration is emulated. These results do not establish physical sensor accuracy, probe calibration, independent actuator feedback, electrical safety, pilot adoption, energy savings, survival improvements or revenue. Production actuation is disabled by default. We are deliberately separating what the code demonstrates from what a field deployment must still prove.”

### 15. The ask (20 sec)

“We are asking for two design-partner sites or hatchery teams, 15 to 20 operator and buyer conversations, permission to compare existing instrument readings with the PondIQ record, and an aquaculture mentor to review the thresholds and pilot protocol. The next proof point is a supervised read-only pilot. We are not asking to control farm aerators.”

### 16. Sources and disclosure (10 sec)

“Our local context is from NABARD’s Mysuru district plan. Competitor references are public product descriptions. The implementation evidence is in the source repository and its release-gates register. PondIQ remains an engineering prototype at pre-pilot stage.”

### 17. Live demo links (10 sec)

“Use the links on this slide to inspect the public PondIQ website, interactive simulator and hardware lab. The Tinkercad URL was supplied for the Arduino Uno logic reference; its editor contents and simulation still need verification before we call that circuit complete.”

## Judge demo route

1. Open https://pondiq.vercel.app/.
2. Open https://pondiq.vercel.app/simulator/.
3. Show low DO, fault/stale telemetry and recovery scenarios.
4. Export the incident evidence JSON and explain the unsigned checksum.
5. Open https://pondiq.vercel.app/hardware/ only if there is time; distinguish the ESP32-S3 emulator from the Arduino Uno Tinkercad starter.
6. Use https://pondiq.vercel.app/kannada-field-guide/ to show operator-facing localisation.
7. Do not promise a judge that the protected Operations App can be entered without an assigned account.

## Sources

- **Mysuru fisheries context:** NABARD, Mysuru District Potential Linked Credit Plan 2026–27, Fisheries section, printed pages 77–78. Official PDF: https://www.nabard.org/auth/writereaddata/tender/pub_0601260543582028.pdf
- **Existing market categories:** AIOTA Fish Pond Monitoring: https://www.aiota.tech/solutions/fish-pond-monitoring-system ; BudMore Water Quality Monitor: https://budmore.com/water-quality-monitor-am-wq100/ ; Eruvaka: https://eruvaka.com/
- **Tinkercad project URL (user supplied; editor not yet verified):** https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard . This pitch uses the Arduino Uno logic-reference track only.
- **ESP32-S3 emulation:** https://wokwi.com/ and https://github.com/espressif/esp-emulator

## Evidence boundaries — never overclaim

- No completed farmer discovery or customer interviews.
- No signed design partners, paying customers, revenue or validated pricing.
- No physical dissolved-oxygen probe commissioned by this project.
- No independent aerator feedback, relay, motor, mains control or field safety validation.
- No measured survival improvement, mortality reduction, energy savings or financial ROI.
- The YSI ODO/T RTU profile is read-only software integration work; physical hardware compatibility is not established.
- Simulator thresholds (4.0 mg/L ON and 5.2 mg/L OFF) are illustrative demo setpoints, not universal farm recommendations.
- The SHA-256 incident digest is unsigned and does not establish authenticity or immutability.
