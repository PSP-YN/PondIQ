/*
 * PondIQ controller proof-of-concept
 * Wokwi inputs: potentiometer on GPIO34 represents DO (0-9 mg/L).
 * LED on GPIO26 represents the aerator relay command.
 * Pushbutton on GPIO27 injects a simulated sensor-fault condition.
 * DEMO ONLY: thresholds are illustrative, not operating instructions.
 */
#include <Arduino.h>

constexpr int DO_PIN = 34;
constexpr int AERATOR_LED_PIN = 26;
constexpr int FAULT_BUTTON_PIN = 27;

constexpr float DO_ON_DEMO = 4.0f;
constexpr float DO_OFF_DEMO = 5.2f;
constexpr unsigned long SAMPLE_MS = 1000;

bool aeratorCommand = false;
bool lastFault = false;
unsigned long lastSample = 0;

float readSimulatedDO() {
  const int raw = analogRead(DO_PIN);
  return (static_cast<float>(raw) / 4095.0f) * 9.0f;
}

void setAerator(bool on, const char* reason) {
  if (aeratorCommand == on) return;
  aeratorCommand = on;
  digitalWrite(AERATOR_LED_PIN, aeratorCommand ? HIGH : LOW);
  Serial.printf("AERATOR_%s | %s\n", aeratorCommand ? "ON" : "OFF", reason);
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  pinMode(AERATOR_LED_PIN, OUTPUT);
  pinMode(FAULT_BUTTON_PIN, INPUT_PULLUP);
  digitalWrite(AERATOR_LED_PIN, LOW);
  Serial.println("PondIQ controller demo booted.");
  Serial.println("Potentiometer = simulated DO; LED = simulated relay output.");
  Serial.println("Setpoints are illustrative only; configure with aquaculture experts.");
}

void loop() {
  if (millis() - lastSample < SAMPLE_MS) return;
  lastSample = millis();

  const bool sensorFault = digitalRead(FAULT_BUTTON_PIN) == LOW;
  const float doMgL = readSimulatedDO();

  if (sensorFault && !lastFault) {
    Serial.println("SENSOR_FAULT | reading is untrusted; automatic OFF is inhibited.");
  } else if (!sensorFault && lastFault) {
    Serial.println("SENSOR_RESTORED | validate probe before resuming automation.");
  }
  lastFault = sensorFault;

  if (sensorFault) {
    // Do not issue an automatic OFF command using an invalid/stale sensor.
    Serial.printf("FAULT | DO sample %.2f mg/L ignored | aerator command held=%s\n",
                  doMgL, aeratorCommand ? "ON" : "OFF");
    return;
  }

  Serial.printf("SAMPLE | DO=%.2f mg/L | aerator=%s\n",
                doMgL, aeratorCommand ? "ON" : "OFF");

  if (doMgL < DO_ON_DEMO) {
    setAerator(true, "DO below illustrative ON setpoint");
  } else if (doMgL > DO_OFF_DEMO) {
    setAerator(false, "DO above illustrative recovery setpoint");
  }
}
