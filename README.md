# PondIQ

**Freshwater Hatchery Oxygen Safety and Operations Platform**
**Make for Mysuru 2026 · Challenge 03: Aeration Management for Fish Pond**

PondIQ is a proposed vendor-neutral operations layer for freshwater hatcheries. Its product hypothesis is to connect supported, documented existing pond equipment to an auditable workflow: sensor quality, explainable alerts, operator acknowledgement, shift handover, device state and recovery review.

## Public project links

- Website: https://psp-yn.github.io/PondIQ/
- Interactive simulator: https://psp-yn.github.io/PondIQ/simulator/
- Source repository: https://github.com/PSP-YN/PondIQ

## Repository contents

- `docs/index.html` - public product landing page.
- `docs/simulator/` - multi-pond interactive simulator using synthetic data.
- `firmware/`, `src/`, `sketch.ino`, `diagram.json`, `wokwi/` - ESP32 reference firmware and Wokwi circuit description.
- `tests/` - example controller state-machine unit tests.
- `demo/` - earlier single-pond browser demonstration.
- `tools/` - local build scripts for the pitch deck and supporting documents.

**Submission files are intentionally kept outside this public repository.** The private submission folder on the development laptop is `~/Downloads/PondIQ_Submission_Ready/`. It contains the introduction, methodology, problem scope, presentation, poster, architecture diagram and supporting documents as separate files.

## Verified prototype status

- Landing page and simulator are static web assets.
- Simulator readings, ponds and seed-batch labels are synthetic.
- ESP32 reference firmware compiles for the ESP32 Dev Module.
- Five example controller-state unit tests pass.
- Wokwi circuit files are prepared; a live Wokwi run is not claimed.
- No real DO/pH/TDS sensors, live aerator or vendor-device integration are connected.
- No farm pilot, paid customer, customer LOI, measured energy savings or fish-mortality reduction is claimed.

## Run locally

Start the website from the `docs` directory:

    cd docs
    python3 -m http.server 4173

Open:

- http://localhost:4173/
- http://localhost:4173/simulator/

Build the ESP32 reference firmware:

    pio run

Run the example tests:

    python3 -m unittest discover -s tests -v

## Product boundary

PondIQ does not claim that dissolved-oxygen sensing or automatic aeration is new. Commercial products already provide substantial overlapping capabilities. The differentiating workflow hypothesis must be validated against hatchery operators and their installed products.

The simulator does not measure real water. Its example setpoints are not operating recommendations. Actual thresholds require site- and species-specific approval. Any live aerator integration requires an authorised interface, calibrated sensors, qualified electrical review, manual override, local fallback behaviour and a field rollback plan.

## Submission materials

Submission documents and visual assets are not stored on GitHub. Keep the files in the separate `PondIQ_Submission_Ready` folder and upload only what the organiser's portal permits.
