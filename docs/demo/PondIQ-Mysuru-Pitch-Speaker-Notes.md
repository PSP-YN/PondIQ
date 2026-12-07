# PondProof — Mysuru Hackathon Pitch Speaker Notes

**Deck:** PondIQ-Mysuru-Hackathon-Pitch.pptx (17 slides)
**Walkthrough:** PondIQ-Mysuru-Visual-Walkthrough.mp4 (34 seconds, silent, 1080p)
**Suggested spoken pitch:** 6–7 minutes

## Slide-by-slide narration

1. **Cover — 15 sec.** PondProof by PondIQ is a read-only operations layer for dissolved-oxygen observation and accountable response. This is an engineering prototype, not a field-proven aquaculture controller.

2. **Problem — 25 sec.** A water-quality reading is useful only when its method, timestamp, quality, response owner and later recovery evidence are preserved. These are discovery hypotheses; do not present them as verified local customer quotes.

3. **Mysuru evidence — 30 sec.** NABARD’s Mysuru District Potential Linked Credit Plan 2026–27 reports 229 fish ponds over 77 hectares. It also lists 7,047 fisheries families—3,997 full-time and 3,050 part-time—plus two fish-seed hatchery units, three seed-production farms and six rearing centres. For FY2024–25 it reports 129 lakh fingerlings locally produced and supplied. The family count includes the wider fisheries sector; it is not 7,047 pond-farming customers. The figures are a discovery baseline, not a current customer census.

4. **Customer — 20 sec.** The pond operator is the daily user; a farm or hatchery owner, FPO board or institutional programme may own the budget. Interviews must identify who actually approves purchases.

5. **Workflow — 20 sec.** Observe, validate, prioritise, acknowledge, respond, verify and hand over. The current release is read-only. A software command is never proof that an aerator physically ran.

6. **Website — 20 sec.** The landing page now states the actual scope, shows Mysuru context and includes an opt-in pilot enquiry. It asks for explicit contact consent and returns a one-time deletion token. The authorised admin inbox is behind role checks.

7. **Manual reading — 20 sec.** Operators can record a reading from their existing handheld DO meter, test kit or laboratory report. It is saved as LIVE_UNVERIFIED with calibration UNKNOWN unless calibration evidence exists. This is not a live probe sample and cannot change equipment state.

8. **Simulator — 25 sec.** The five-pond browser simulator lets judges exercise overfeed, aerator failure, stale telemetry and sensor drift without physical hardware. All values are synthetic.

9. **Hardware emulator — 30 sec.** Compiled ESP32-S3 firmware runs in Espressif’s emulator. The potentiometer is a synthetic DO input; at low simulated DO the GPIO command LED turns ON, a simulated sensor fault holds the previous command, and recovery turns the LED OFF. No calibrated probe, relay, mains circuit, motor or pond aerator is connected.

10. **Architecture — 20 sec.** Manual observations, approved vendor readings and emulator data are separate origins. Tenant and role checks, quality validation and audit history protect the workflow. Emulator data is rejected by the production API.

11. **Alternatives — 20 sec.** Handheld meters, existing aquaculture automation vendors and spreadsheets already serve the market. PondIQ should not claim to be first. The proposed wedge is an incident-response and handover layer around the equipment a farm already has.

12. **Hardware economics — 30 sec.** The DFRobot SEN0237-A is a galvanic probe kit, not an optical sensor; DigiKey India listed it around ₹16,148. The kit requires filling solution and membrane maintenance, plus calibration and temperature compensation. Cole-Parmer India lists a 1 m YSI ODO/T probe around ₹2.56 lakh and a 1 m YSI ODO/CT probe around ₹4.17 lakh. These are product listing prices, not installed-system BOMs. Enclosure, electrical isolation, controller, cable, calibration consumables, installation and service add cost.

13. **Business model — 25 sec.** ₹299 per pond per month is a pricing hypothesis to test, not a published price or proven willingness to pay. FPO group plans and integration services are possible later models.

14. **Go-to-market — 25 sec.** First, conduct 15–20 operator and buyer interviews. Next, shadow 1–2 sites using their existing instrument data. Then test ₹199, ₹299 and ₹499 per pond per month and decide based on adoption, support load and a written continuation signal.

15. **Impact — 20 sec.** SDG 2, 8, 9, 12 and 14 are intended alignment, not measured outcomes. Track sample provenance, acknowledgement time, documented actions, recovery evidence, handover completion, operator effort and renewal intent before claiming impact.

16. **Why no physical unit — 25 sec.** A low-cost MCU is not a calibrated water-quality system. A dependable installation needs a chosen probe, correct preparation, temperature compensation, calibration, maintenance, an outdoor enclosure, electrical protection, qualified commissioning and supervised site validation. The no-hardware simulator proves workflow and firmware logic only.

17. **Ask — 15 sec.** We need two design-partner sites or hatchery teams, 15–20 operator and buyer interviews, access to readings from existing instruments, and a fisheries/aquaculture mentor. The next milestone is a measured, read-only pilot—not autonomous aerator control.

## Verified research sources

- **Mysuru district fisheries context:** NABARD, Mysuru District Potential Linked Credit Plan 2026–27, §2.1.9, printed pages 77–78. The report states 229 fish ponds / 77 ha; 7,047 fisheries families (DAG 2023–24); two fish-seed hatchery units; three fish-seed production farms; six fish-rearing centres; and 129 lakh fingerlings locally produced and supplied in FY2024–25. [Official NABARD PDF](https://www.nabard.org/auth/writereaddata/tender/pub_0601260543582028.pdf).
- **Official Mysuru Fisheries Department contact route:** the district site lists the Senior Assistant Director, Department of Fisheries, K.R. Vanam, Mysuru, phone 0821-2483533. This is an introduction route, not a pilot endorsement. [District Fisheries Department](https://mysore.nic.in/en/fisheries/).
- **Fish FPO candidates:** the Karnataka government Mysuru FPO list rows 26–28 list Sri Mathsya Siri Fish FPCL (T. Narasipura), Mysore Fish FPCL (Mysore) and Matsyagiri FPCL (H.D. Kote) under Fisheries / AMRITH FPOs. Current activity, membership and willingness must be confirmed directly. [Government FPO PDF](https://watershed.karnataka.gov.in/storage/pdf-files/Mysuru_FPOList.pdf).
- **DFRobot galvanic DO probe kit:** [manufacturer product page](https://www.dfrobot.com/product-1628.html), [calibration reference](https://wiki.dfrobot.com/sen0237-a/), [two-point calibration guide](https://wiki.dfrobot.com/sen0237-a/docs/22521), and [DigiKey India SEN0237-A listing](https://www.digikey.in/en/products/detail/dfrobot/SEN0237-A/7897977).
- **YSI ODO/T 1 m product family:** [Cole-Parmer India listing](https://www.coleparmer.in/p/ysi-odo-t-optical-dissolved-oxygen-probe-and-cable-assemblies/73031).
- **YSI ODO/CT with conductivity, 1 m:** [Cole-Parmer India exact product](https://www.coleparmer.in/i/ysi-odo-ct-optical-dissolved-oxygen-probe-and-cable-assembly-with-conductivity-sensor-1-m-cable/5935378).
- **Privacy regulatory context:** Digital Personal Data Protection Rules, 2025, including phased commencement. [Official Gazette PDF](https://egazette.gov.in/WriteReadData/2025/267650.pdf).

## Evidence boundaries

No customer interviews, signed pilots, payments, measured cost savings, fish-survival improvement, sensor accuracy, independent actuator feedback or physical aerator control have been verified. Do not claim them. The presentation screenshots show the software demo, while emulator values are clearly synthetic.
