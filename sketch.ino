#define PONDIQ_EMULATOR_S3
/*
 * PondIQ ESP32 controller proof-of-concept
 * GPIO34: potentiometer representing simulated DO (0-9 mg/L)
 * GPIO26: LED representing the simulated aerator command only (not a relay)
 * GPIO27: pushbutton to inject sensor fault (to GND)
 * GPIO14: pushbutton to toggle manual override / auto mode (to GND)
 * DEMO ONLY: thresholds are illustrative, not operating instructions.
 */
#include <Arduino.h>

#if defined(PONDIQ_EMULATOR_S3)
// esp-emu v1.3.0 does not model the original ESP32 SAR ADC.
// This emulator-only pin map keeps the controller logic shared.
constexpr int DO_PIN = 4;
constexpr int AERATOR_LED_PIN = 18;
constexpr int FAULT_BUTTON_PIN = 17;
constexpr int MODE_BUTTON_PIN = 16;
#else
// Physical ESP32 Dev Module reference pinout.
constexpr int DO_PIN = 34;
constexpr int AERATOR_LED_PIN = 26; // LED only; not a real relay driver
constexpr int FAULT_BUTTON_PIN = 27;
constexpr int MODE_BUTTON_PIN = 14;
#endif
constexpr float DO_ON_DEMO = 4.0f;
constexpr float DO_OFF_DEMO = 5.2f;
constexpr unsigned long SAMPLE_MS = 1000;
constexpr unsigned long DEBOUNCE_MS = 250;

bool aeratorCommand = false;
bool manualMode = false;
bool sensorFault = false;
bool lastFaultButton = HIGH;
bool lastModeButton = HIGH;
unsigned long lastModeChange = 0;
unsigned long lastSample = 0;

float readSimulatedDO() {
  int raw = analogRead(DO_PIN);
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
  pinMode(MODE_BUTTON_PIN, INPUT_PULLUP);
  digitalWrite(AERATOR_LED_PIN, LOW);
  Serial.println("PondIQ ESP32 controller demo booted.");
  Serial.println("Potentiometer = simulated DO; green LED = simulated relay command.");
  Serial.printf("GPIO%d = sensor fault; GPIO%d = toggle manual override / auto.\n", FAULT_BUTTON_PIN, MODE_BUTTON_PIN);
  Serial.println("Demo setpoints are illustrative. Configure with aquaculture experts.");
}

void loop() {
  const unsigned long now = millis();
  const bool faultButton = digitalRead(FAULT_BUTTON_PIN);
  const bool modeButton = digitalRead(MODE_BUTTON_PIN);

  if (modeButton == LOW && lastModeButton == HIGH && now - lastModeChange > DEBOUNCE_MS) {
    lastModeChange = now;
    manualMode = !manualMode;
    Serial.printf("MODE | %s\n", manualMode ? "MANUAL" : "AUTO");
    if (manualMode) {
      // Entering manual mode preserves the current state until an operator command.
      Serial.printf("MANUAL | current aerator state held=%s\n", aeratorCommand ? "ON" : "OFF");
    }
  }
  lastModeButton = modeButton;

  if (faultButton == LOW && lastFaultButton == HIGH) {
    sensorFault = !sensorFault;
    Serial.printf("SENSOR_FAULT | %s\n", sensorFault ? "INJECTED - reading untrusted" : "CLEARED - validate probe before resuming");
  }
  lastFaultButton = faultButton;

  if (now - lastSample < SAMPLE_MS) return;
  lastSample = now;
  const float doMgL = readSimulatedDO();

  if (manualMode) {
    Serial.printf("MANUAL | simulated DO=%.2f mg/L | aerator=%s\n",
                  doMgL, aeratorCommand ? "ON" : "OFF");
    return;
  }

  if (sensorFault) {
    // Never issue an automatic OFF command based on a stale/invalid sensor.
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
