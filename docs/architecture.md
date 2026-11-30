# PondIQ architecture

See `submission/PondIQ_System_Architecture.png` and slide 7 of the deck.

The ESP32 local loop reads the calibrated DO probe and auxiliary context probes, validates sensor status, applies expert-approved site configuration, updates an isolated relay output where commissioned, and logs every state change. A cloud service synchronises readings and events for multi-pond visibility. Local control must not depend on the cloud.

Wokwi substitutes a potentiometer for the DO probe and an LED for the relay output. The simulation cannot validate a real DO sensor, aerator, electrical isolation, water ingress protection or field reliability.
