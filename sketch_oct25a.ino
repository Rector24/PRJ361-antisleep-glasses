#include <Wire.h>
#include <MPU6050.h>
#include <math.h>
 
// --------- CONFIG ---------
const int IR_PIN = A0;              // IR analog signal (AO)
const int BUZZER_PIN = 6;           // Active buzzer on D6
const bool ACTIVE_BUZZER = true;
 
// IR behavior (your readings: covered ~0–200, uncovered ~900+)
const int IR_COVERED_THRESHOLD = 300;      // covered if < 300 (tune 250–400 if needed)
const unsigned long IR_HOLD_MS   = 3000;   // 7 s covered -> start alarm
 
// Head tilt behavior (MPU6050)
MPU6050 mpu(0x68);                         // 0x69 if AD0 tied to VCC
float baselinePitch = 0.0f;
float pitchEMA = 0.0f;
const float ALPHA = 0.12f;                 // smoothing (0..1)
const float TILT_DELTA = 25.0f;            // degrees ABOVE baseline = head down (your mounting)
const unsigned long TILT_HOLD_MS  = 3000;  // 5 s down -> start alarm (set 10000 for 10 s)
const unsigned long TILT_LIFT_MS  = 800;   // 0.8 s head-up to stop tilt alarm
const unsigned long TILT_GRACE_MS = 600;   // allow up to 0.6 s wobble without resetting countdown
 
// Alarm + timing
enum AlarmCause { CAUSE_NONE, CAUSE_IR, CAUSE_TILT };
bool alarmOn = false;
AlarmCause cause = CAUSE_NONE;
 
// IR timer
unsigned long irStart = 0;
 
// Tilt timers (with grace)
unsigned long tiltStart = 1;        // when headDown first became true
unsigned long tiltFalseSince = 0;   // when headDown became false (to apply grace)
unsigned long tiltLiftStart = 0;    // head-up debounce while alarm caused by tilt
 
// Beep pattern
bool buzzing = false;
unsigned long phaseStart = 0;
const unsigned long BEEP_ON_MS  = 300;
const unsigned long BEEP_OFF_MS = 600;
 
inline void buzzerOn() {
  if (ACTIVE_BUZZER) digitalWrite(BUZZER_PIN, HIGH);
  else tone(BUZZER_PIN, 2000);
  buzzing = true;
  phaseStart = millis();
}
inline void buzzerOff() {
  if (ACTIVE_BUZZER) digitalWrite(BUZZER_PIN, LOW);
  else noTone(BUZZER_PIN);
  buzzing = false;
  phaseStart = millis();
}
 
void setup() {
  Serial.begin(115200);
  pinMode(BUZZER_PIN, OUTPUT);
  buzzerOff();
 
  Wire.begin();
  delay(100);
  mpu.initialize();
 
  // Calibrate baseline pitch (head UP for ~2s)
  Serial.println("MPU6050 calibration: head UP & still ~2s...");
  float sum = 0;
  for (int i = 0; i < 50; i++) {
    int16_t ax, ay, az, gx, gy, gz;
    mpu.getMotion6(&ax,&ay,&az,&gx,&gy,&gz);
    float axg=ax/16384.0f, ayg=ay/16384.0f, azg=az/16384.0f;
    // Your mounting: pitch increases (positive) when head tilts down
    float pitch = atan2f(axg, sqrtf(ayg*ayg + azg*azg)) * (180.0f/PI);
    sum += pitch;
    delay(40);
  }
  baselinePitch = sum / 50.0f;
  pitchEMA = baselinePitch;
 
  Serial.print("Baseline Pitch = ");
  Serial.println(baselinePitch);
  Serial.println("Rules: IR covered >=7s OR Tilt down >=5s -> ALARM. Stop: IR alarm on uncover; Tilt alarm on head-up.");
}
 
void loop() {
  unsigned long now = millis();
 
  // ---- IR CHECK ----
  int irVal = analogRead(IR_PIN);
  bool irCovered = (irVal < IR_COVERED_THRESHOLD);
 
  // ---- TILT CHECK ----
  int16_t ax, ay, az, gx, gy, gz;
  mpu.getMotion6(&ax,&ay,&az,&gx,&gy,&gz);
  float axg=ax/16384.0f, ayg=ay/16384.0f, azg=az/16384.0f;
  float pitch = atan2f(axg, sqrtf(ayg*ayg + azg*azg)) * (180.0f/PI);
 
  // Smooth
  pitchEMA = ALPHA * pitch + (1.0f - ALPHA) * pitchEMA;
 
  // HeadDown if pitch is above baseline + delta (for your mounting)
  bool headDownNow = (pitchEMA >= (baselinePitch + TILT_DELTA));
  bool headUpNow   = !headDownNow;
 
  // Maintain a robust "down" window with grace
  if (headDownNow) {
    if (tiltStart == 0) tiltStart = now;      // start counting down-time
    tiltFalseSince = 0;                        // clear grace while solidly down
  } else {
    if (tiltStart > 0) {
      if (tiltFalseSince == 0) tiltFalseSince = now;   // start grace gap
      if (now - tiltFalseSince > TILT_GRACE_MS) {
        // gap too long -> reset tilt countdown
        tiltStart = 0;
        tiltFalseSince = 0;
      }
    }
  }
 
  // ---- START ALARM RULES (when off) ----
  if (!alarmOn) {
    // IR path
    if (irCovered) {
      if (irStart == 0) irStart = now;
      if (now - irStart >= IR_HOLD_MS) {
        alarmOn = true;
        cause = CAUSE_IR;
        tiltLiftStart = 0;
        buzzerOn();
      }
    } else {
      irStart = 0;
    }
 
    // Tilt path (robust with grace)
    if (!alarmOn && tiltStart > 0 && (now - tiltStart >= TILT_HOLD_MS)) {
      alarmOn = true;
      cause = CAUSE_TILT;
      tiltLiftStart = 0;
      buzzerOn();
    }
  }
 
  // ---- STOP ALARM RULES (by cause) ----
  if (alarmOn) {
    if (cause == CAUSE_IR) {
      // IR alarm: stop when IR is uncovered
      if (!irCovered) {
        alarmOn = false;
        cause = CAUSE_NONE;
        irStart = 0;
        tiltStart = 0;
        tiltFalseSince = 0;
        tiltLiftStart = 0;
        buzzerOff();
      }
    } else if (cause == CAUSE_TILT) {
      // Tilt alarm: stop when head is UP for TILT_LIFT_MS (IR doesn't matter)
      if (headUpNow) {
        if (tiltLiftStart == 0) tiltLiftStart = now;
        if (now - tiltLiftStart >= TILT_LIFT_MS) {
          alarmOn = false;
          cause = CAUSE_NONE;
          irStart = 0;
          tiltStart = 0;
          tiltFalseSince = 0;
          tiltLiftStart = 0;
          buzzerOff();
        }
      } else {
        tiltLiftStart = 0; // still down; keep alarm
      }
    }
 
    // Beep pattern while on
    if (alarmOn) {
      unsigned long phase = now - phaseStart;
      if (buzzing && phase >= BEEP_ON_MS) buzzerOff();
      else if (!buzzing && phase >= BEEP_OFF_MS) buzzerOn();
    }
  }
 
  // ---- Debug ----
  Serial.print("IR="); Serial.print(irVal);
  Serial.print(" covered="); Serial.print(irCovered);
  Serial.print(" | pitchEMA="); Serial.print(pitchEMA);
  Serial.print(" base="); Serial.print(baselinePitch);
  Serial.print(" headDownNow="); Serial.print(headDownNow);
  Serial.print(" tilt_ms=");
  if (tiltStart == 0) Serial.print(0);
  else Serial.print(now - tiltStart);
  Serial.print(" alarm="); Serial.print(alarmOn);
  Serial.print(" cause=");
  if (cause == CAUSE_NONE) Serial.print("NONE");
  else if (cause == CAUSE_IR) Serial.print("IR");
  else Serial.print("TILT");
  Serial.println();
 
  delay(40); // ~25 Hz
}