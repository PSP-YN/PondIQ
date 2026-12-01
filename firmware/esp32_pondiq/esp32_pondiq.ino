/*
 * PondIQ Layer 2 — ESP32 Edge Controller Proof-of-Concept Firmware
 *
 * Hardware Mapping:
 *   - GPIO 34 (ADC1_CH6) : Potentiometer -> Simulated Dissolved Oxygen (0.0 - 9.0 mg/L)
 *   - GPIO 26 (Output)   : Green LED     -> Simulated Aerator Relay Command
 *   - GPIO 27 (Input PU) : Fault Button  -> Sensor Fault Injection Toggle
 *   - GPIO 14 (Input PU) : Mode Button   -> AUTO / MANUAL Mode Toggle
 *
 * Control & Safety Rules (matching backend/control_logic.py):
 *   - AUTO mode:
 *       * DO < 4.0 mg/L -> Request Aerator ON
 *       * 4.0 <= DO <= 5.2 mg/L -> Hold previous state (hysteresis)
 *       * DO > 5.2 mg/L -> Request Aerator OFF
 *   - Fault active:
 *       * Inhibit automatic OFF commands and hold previous aerator state.
 *   - Emits JSON telemetry packets over Serial (ready for HTTP/MQTT bridge).
 */

#include <Arduino.h>

const int PIN_DO_POT = 34;
const int PIN_AERATOR_LED = 26;
const int PIN_FAULT_BTN = 27;
const int PIN_MODE_BTN = 14;

const float AERATOR_ON_THRESHOLD = 4.0f;
const float AERATOR_OFF_THRESHOLD = 5.2f;
const float RISK_CRITICAL_THRESHOLD = 3.0f;
const float RISK_NORMAL_THRESHOLD = 4.5f;

bool autoMode = true;
bool faultInjected = false;
bool aeratorOn = false;

int lastFaultBtnState = HIGH;
int lastModeBtnState = HIGH;
unsigned long lastTelemetryMs = 0;
const unsigned long TELEMETRY_INTERVAL_MS = 1000;

float readSimulatedDO() {
  int raw = analogRead(PIN_DO_POT); // 0..4095 on ESP32 ADC
  return (raw / 4095.0f) * 9.0f;
}

const char* classifyRisk(float doVal, bool valid) {
  if (!valid) return "Fault";
  if (doVal < RISK_CRITICAL_THRESHOLD) return "Critical";
  if (doVal < RISK_NORMAL_THRESHOLD) return "Warning";
  return "Normal";
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_AERATOR_LED, OUTPUT);
  pinMode(PIN_FAULT_BTN, INPUT_PULLUP);
  pinMode(PIN_MODE_BTN, INPUT_PULLUP);
  digitalWrite(PIN_AERATOR_LED, LOW);

  Serial.println("{\"event\":\"pondiq_esp32_boot\",\"firmware\":\"v1.4.2-poc\"}");
}

void loop() {
  // Handle debounced button presses (active LOW)
  int faultBtn = digitalRead(PIN_FAULT_BTN);
  if (faultBtn == LOW && lastFaultBtnState == HIGH) {
    faultInjected = !faultInjected;
    delay(40);
  }
  lastFaultBtnState = faultBtn;

  int modeBtn = digitalRead(PIN_MODE_BTN);
  if (modeBtn == LOW && lastModeBtnState == HIGH) {
    autoMode = !autoMode;
    if (!autoMode) {
      // In MANUAL bench mode, toggling mode can keep current hold or allow serial command
      Serial.println("{\"event\":\"mode_changed\",\"mode\":\"MANUAL\"}");
    } else {
      Serial.println("{\"event\":\"mode_changed\",\"mode\":\"AUTO\"}");
    }
    delay(40);
  }
  lastModeBtnState = modeBtn;

  // Optional serial manual override commands: '1' -> ON, '0' -> OFF
  if (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (!autoMode && (cmd == '1' || cmd == '0')) {
      aeratorOn = (cmd == '1');
    }
  }

  float doVal = readSimulatedDO();
  bool sensorValid = !faultInjected && doVal >= 0.0f && doVal <= 20.0f;

  if (autoMode) {
    if (!sensorValid) {
      // Fault safety interlock: inhibit automatic OFF and hold previous aerator state
    } else if (doVal < AERATOR_ON_THRESHOLD) {
      aeratorOn = true;
    } else if (doVal > AERATOR_OFF_THRESHOLD) {
      aeratorOn = false;
    }
  }

  digitalWrite(PIN_AERATOR_LED, aeratorOn ? HIGH : LOW);

  unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    const char* risk = classifyRisk(doVal, sensorValid);
    Serial.print("{\"pond_id\":\"pond-03\",\"device_id\":\"PONDIQ-ESP32-03\",");
    if (sensorValid) {
      Serial.print("\"do_mg_l\":");
      Serial.print(doVal, 2);
      Serial.print(",");
    } else {
      Serial.print("\"do_mg_l\":null,");
    }
    Serial.print("\"fault_injected\":");
    Serial.print(faultInjected ? "true" : "false");
    Serial.print(",\"mode\":\"");
    Serial.print(autoMode ? "AUTO" : "MANUAL");
    Serial.print("\",\"aerator_command\":");
    Serial.print(aeratorOn ? "true" : "false");
    Serial.print(",\"risk_status\":\"");
    Serial.print(risk);
    Serial.println("\"}");
  }
  delay(25);
}
