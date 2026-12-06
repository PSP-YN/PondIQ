/*
 * PondIQ - Tinkercad logic-only demonstration
 * Target: Arduino Uno R3 in Tinkercad Circuits.
 * NOT the ESP32 firmware; does not model ESP32 electrical behavior.
 *
 * A0: potentiometer mapped to synthetic DO (0..9 mg/L)
 * D2: active-low fault toggle button to GND
 * D3: active-low AUTO/MANUAL toggle button to GND
 * D9: green LED through 220 ohm resistor to GND (command indicator only)
 *
 * Illustrative thresholds: ON below 4.0 mg/L, OFF above 5.2 mg/L.
 * Hysteresis band holds the prior output. LED is not an aerator driver.
 */
#include <Arduino.h>

constexpr uint8_t DO_PIN = A0;
constexpr uint8_t FAULT_BUTTON_PIN = 2;
constexpr uint8_t MODE_BUTTON_PIN = 3;
constexpr uint8_t COMMAND_LED_PIN = 9;
constexpr float DO_ON_DEMO = 4.0f;
constexpr float DO_OFF_DEMO = 5.2f;
constexpr unsigned long SAMPLE_INTERVAL_MS = 1000;
constexpr unsigned long DEBOUNCE_MS = 50;

bool aeratorCommand = false;
bool manualMode = false;
bool sensorFault = false;
bool lastFaultReading = HIGH, stableFaultButton = HIGH;
bool lastModeReading = HIGH, stableModeButton = HIGH;
unsigned long faultDebounceAt = 0, modeDebounceAt = 0, lastSampleAt = 0;

float readSyntheticDO() {
  return (static_cast<float>(analogRead(DO_PIN)) / 1023.0f) * 9.0f;
}

void setCommand(bool on, const __FlashStringHelper* reason) {
  if (aeratorCommand == on) return;
  aeratorCommand = on;
  digitalWrite(COMMAND_LED_PIN, aeratorCommand ? HIGH : LOW);
  Serial.print(F("COMMAND "));
  Serial.print(aeratorCommand ? F("ON") : F("OFF"));
  Serial.print(F(" | "));
  Serial.println(reason);
}

void onFaultPress() {
  sensorFault = !sensorFault;
  Serial.print(F("SENSOR_FAULT | "));
  Serial.println(sensorFault ? F("INJECTED - sample ignored") :
                               F("CLEARED - validate sensor before resuming"));
}

void onModePress() {
  manualMode = !manualMode;
  Serial.print(F("MODE | "));
  Serial.println(manualMode ? F("MANUAL - output held") : F("AUTO"));
}

void updateButton(uint8_t pin, bool& lastReading, bool& stableState,
                  unsigned long& debounceAt, void (*onPress)()) {
  const bool reading = digitalRead(pin);
  if (reading != lastReading) debounceAt = millis();
  if (millis() - debounceAt >= DEBOUNCE_MS && reading != stableState) {
    stableState = reading;
    if (stableState == LOW) onPress();
  }
  lastReading = reading;
}

void setup() {
  pinMode(FAULT_BUTTON_PIN, INPUT_PULLUP);
  pinMode(MODE_BUTTON_PIN, INPUT_PULLUP);
  pinMode(COMMAND_LED_PIN, OUTPUT);
  digitalWrite(COMMAND_LED_PIN, LOW);
  Serial.begin(9600);
  Serial.println(F("PondIQ Uno logic demo. Potentiometer = synthetic DO input."));
  Serial.println(F("Green LED = command indicator only; not a relay or motor."));
  Serial.println(F("Thresholds are illustrative, not pond operating instructions."));
}

void loop() {
  updateButton(FAULT_BUTTON_PIN, lastFaultReading, stableFaultButton,
               faultDebounceAt, onFaultPress);
  updateButton(MODE_BUTTON_PIN, lastModeReading, stableModeButton,
               modeDebounceAt, onModePress);

  const unsigned long now = millis();
  if (now - lastSampleAt < SAMPLE_INTERVAL_MS) return;
  lastSampleAt = now;
  const float doMgL = readSyntheticDO();

  Serial.print(F("DO=")); Serial.print(doMgL, 2);
  Serial.print(F(" mg/L | mode=")); Serial.print(manualMode ? F("MANUAL") : F("AUTO"));
  Serial.print(F(" | fault=")); Serial.print(sensorFault ? F("YES") : F("NO"));
  Serial.print(F(" | command=")); Serial.println(aeratorCommand ? F("ON") : F("OFF"));

  if (manualMode) {
    Serial.println(F("MANUAL: current command held; no automatic change."));
    return;
  }
  if (sensorFault) {
    Serial.println(F("FAULT: reading ignored; current command held."));
    return;
  }
  if (doMgL < DO_ON_DEMO) {
    setCommand(true, F("DO below illustrative ON setpoint"));
  } else if (doMgL > DO_OFF_DEMO) {
    setCommand(false, F("DO above illustrative recovery setpoint"));
  }
  // Between 4.0 and 5.2 mg/L: retain previous command (hysteresis).
}
