// Sensors on or off: each chip on the ESP32 I2C bus put into its own low-power mode, or woken again.
// Project addition, see CHANGES.md.
//
// Command: {"T":156}   report only
//          {"T":156,"amg":0|1,"as":0|1,"rad":0|1,"oled":0|1,"imu":0|1,"ina":0|1,"eyes":0|1}   0 = off, 1 = on; keys
//          left out keep their state; a key that asks for the state it is already in does nothing. Kept in RAM:
//          everything is on again after a reset (the OLED only for its first minute, below).
//          {"T":156,"all":0}   sleep mode: every key above off at once ("all":1 wakes them all). A key given with
//          "all" wins for that one, e.g. {"T":156,"all":0,"ina":1} keeps the battery voltage coming.
//          "tof":0 is refused (in "fail"): the SEN0628 has no low-power mode we know of. Unplug it to power it off.
// Reply:   {"T":1015,"ok":1,"amg":1,"as":1,"rad":1,"oled":1,"imu":1,"ina":1,"eyes":1,"tof":1}   1 = on, 0 = off
//          "ok":0 and "fail":["as",...] if a chip did not answer the change. The switch is set anyway: an "off"
//          sensor is not read whatever happened, and an "on" one starts over on its next read.
//
// What off means for each:
//   amg   AMG8833 sleep mode (PCTL 0x00 = 0x10; Grid-EYE spec: 4.5 mA normal, 0.2 mA sleep). On: normal mode,
//         50 ms wait (spec), then the next read does the full start-up (initial reset, 300 ms settle).
//   as    AS7341 LEDs off, then ENABLE 0x80 = 0 (PON clear: < 5 uA, datasheet). No light flashes while off. On: the
//         chip is set up again at once (PON, LEDs off, timing, gain).
//   rad   C4001 stop (CTRL0 0x01 = 0x33, as DFRobot_C4001 sensorStop). Not saved to the module's flash. Current
//         while stopped is not published (unmeasured). On: start (0x55); the first read follows the start.
//   oled  SSD1306 display off (0xAE) and charge pump off (0x8D 0x10), the datasheet's sleep sequence. The firmware
//         keeps drawing into the display RAM, so the screen is current when it is switched on (0x8D 0x14, 0xAF).
//         It also goes off by itself 1 min after boot (oled_ctrl.h, OLED_BLANK_MS) and then reads 0 here; "oled":1
//         lights it for good, also when sent within that minute.
//   imu   QMI8658C accelerometer + gyro disabled (CTRL7 = 0) and AK09918C power-down. Not read while off, so r/p/y,
//         a*, g*, m* stay at their last values (in T:1001, T:1002 and for the eyes' auto emote). On: both back to
//         their boot settings; reads resume 100 ms later (IMU_ctrl.h).
//   ina   INA219 power-down mode (INA219_WE powerDown). Not read while off: T:1001 "v" stays at its last value.
//         On: powerUp (the saved configuration) and an immediate read.
// The P1 sensors (amg, as, rad) answer their read commands (T:149, T:150, T:151) with "ok":0,"err":-7 while off,
// and the poller (T:152) skips them but keeps their interval, so switching one on resumes its reads. T:1001 and
// T:1012 carry "off":[...] while anything is off.
//   eyes  JD eyes: first a wind-down (owner: "an emote a few times indicating it is tired and going into sleep
//         mode"): tired, sleepy, tired, sleepy, asleep, about 12 s (EYES_WIND), then the emote engine off and all
//         18 LEDs dark, exactly as {"T":154,"on":0}. The reply says "eyes":0 at once and "wind":ms while the
//         wind-down plays. Any T:154 emote or switch, a raw eyes command, or "eyes":1 stops it (the eyes then stay
//         on). If the engine is already off (T:154 "on":0 or a raw eyes picture) they go dark at once. On: as
//         {"T":154,"on":1}, then a wake-up (EYES_WAKE: sleepy, surprised, curious, happy, about 9 s; "wake":ms in
//         the reply) with auto emote's idle clock started over, so it stays awake until it dozes again (2 min idle).
//         "eyes":1 during the wind-down turns it into the wake-up; "eyes":1 with the eyes already on plays it too
//         (e.g. to wake auto emote from "asleep").
//         The eyes chip has no sleep mode: dark LEDs are the saving. "eyes" in the reply is the emote engine's
//         state (T:1013 "on"), so it also reads 0 while a raw eyes command (T:147, T:148, T:153) owns the LEDs;
//         "eyes":0 darkens those too. Not in the "off" lists (T:1013 says it). Any T:154 or raw eyes command lights
//         them again.

#define FEEDBACK_SENSOR_POWER 1015

// Eyes sequences: each emote held by hand (as {"T":154,"e":n,"ms":0}) for its time, blending into the next. Emote
// names from eyes_emote.h EMO_NAME. The wind-down ends with the eyes dark; the wake-up lets auto emote carry on.
struct EyesStep { const char* emote; uint16_t ms; };
const EyesStep EYES_WIND[] = {{"tired", 2400}, {"sleepy", 2400}, {"tired", 2200}, {"sleepy", 2400}, {"asleep", 3000}};
const EyesStep EYES_WAKE[] = {{"sleepy", 2200}, {"surprised", 1300}, {"curious", 2400}, {"happy", 3000}};
#define EYES_N(a) ((int8_t)(sizeof(a) / sizeof(a[0])))
const EyesStep* eyesSeq = NULL;           // sequence playing, NULL = none
int8_t eyesSeqN = 0, eyesSeqStep = -1;    // its length; step playing, -1 = none
uint8_t eyesSeqId = 0, eyesWindPrev = 0;  // the emote set for this step; the emote shown before the wind-down
uint32_t eyesSeqAt = 0;                   // when this step ends

bool eyesWinding() { return eyesSeqStep >= 0 && eyesSeq == EYES_WIND; }
bool eyesWaking() { return eyesSeqStep >= 0 && eyesSeq == EYES_WAKE; }

uint32_t eyesSeqLeftMs() {
  if (eyesSeqStep < 0) { return 0; }
  int32_t left = (int32_t)(eyesSeqAt - millis());
  uint32_t ms = left > 0 ? left : 0;
  for (int8_t k = eyesSeqStep + 1; k < eyesSeqN; k++) { ms += eyesSeq[k].ms; }
  return ms;
}

void sensorPowerFill(JsonDocument& doc) {
  doc["amg"] = amgOff ? 0 : 1;
  doc["as"] = asOff ? 0 : 1;
  doc["rad"] = radOff ? 0 : 1;
  doc["oled"] = oledOff ? 0 : 1;
  doc["imu"] = imuOff ? 0 : 1;
  doc["ina"] = inaOff ? 0 : 1;
  doc["eyes"] = (eyesEngineOn && !eyesWinding()) ? 1 : 0;
  if (eyesWinding()) { doc["wind"] = eyesSeqLeftMs(); }
  if (eyesWaking()) { doc["wake"] = eyesSeqLeftMs(); }
  doc["tof"] = 1;
}

// Each returns true if the chip took the change.
bool amgPower(bool on) {
  if (on) {
    bool ok = amgWrite(0x00, 0x00);       // sleep -> normal; the spec waits 50 ms before the initial reset
    delay(50);
    amgReady = false;                     // next read: full start-up
    amgOff = false;
    return ok;
  }
  amgQuiesce();
  amgOff = true;
  amgReady = false;
  return amgWrite(0x00, 0x10);            // sleep mode
}

bool asPower(bool on) {
  if (on) {
    asOff = false;
    as7341Ready = false;
    return as7341Init() == 0;             // PON, LEDs off, timing and gain
  }
  as7341Quiesce();
  bool ok = asLedSet(0);                  // LEDs off while the chip can still be reached
  asOff = true;
  as7341Ready = false;
  return asWrite(0x80, 0x00) && ok;       // ENABLE: PON, SP_EN and the rest clear
}

bool radPower(bool on) {
  if (on) {
    radOff = false;
    return c4001Write(0x01, 0x55);        // start; the poller or T:150 waits for it to run
  }
  c4001Quiesce();
  radOff = true;
  return c4001Write(0x01, 0x33);          // stop
}

bool oledPower(bool on) {
  oledPanel(on);                          // oled_ctrl.h
  return i2cProbe(SCREEN_ADDRESS);        // the library does not report a failed command: check it answers
}

bool imuPower(bool on) {
  bool ok = imuPowerSet(on);
  imuOff = !on;
  if (on) { imuWakeAt = millis() + IMU_WAKE_MS; }
  return ok;
}

bool inaPower(bool on) {
  if (on) {
    ina219.powerUp();                     // writes back the configuration saved by powerDown
    inaOff = false;
    delay(1);                             // one 9-bit conversion is 84 us
    inaDataUpdate();
  } else {
    ina219.powerDown();                   // saves the configuration first, so never call it twice in a row
    inaOff = true;
  }
  return i2cProbe(INA219_ADDRESS);
}

// The same steps as {"T":154,"on":0} in eyesEmoteCmd (eyes_emote_ctrl.h).
void eyesGoDark() {
  eyesEngineOn = false;                   // always, so a raw eyes animation or frame is stopped and darkened too
  eyesAnimStop();
  eyesEmoteDark();
  emoFlashStop();
}

// Stops the sequence and lets go of its hand-held emote.
void eyesSeqStop() {
  eyesSeqStep = -1;
  if (emoAuto.manual == eyesSeqId) { emoAuto.manual = 0; }
}

void eyesSeqShow();

void eyesSeqStart(const EyesStep* seq, int8_t n) {
  eyesSeq = seq; eyesSeqN = n; eyesSeqStep = 0;
  eyesSeqShow();
}

// The wind-down's end: the emote shown before it put back for the next wake, then dark.
void eyesWindDone() {
  eyesSeqStop();
  emoAuto.shown = eyesWindPrev;
  eyesGoDark();
}

void eyesSeqShow() {
  int id = emoByName(eyesSeq[eyesSeqStep].emote);
  if (id < 1) {                           // name not in this engine: skip to the end
    if (eyesSeq == EYES_WIND) { eyesWindDone(); } else { eyesSeqStop(); }
    return;
  }
  emoManual(id, -1.0f);                   // held until changed
  eyesSeqId = (uint8_t)id;
  eyesSeqAt = millis() + eyesSeq[eyesSeqStep].ms;
}

// loop(): steps the sequence, non-blocking.
void sensorSleepLoop() {
  if (eyesSeqStep < 0) { return; }
  if (!eyesEngineOn || emoAuto.manual != eyesSeqId) { eyesSeqStep = -1; return; }   // something else took the eyes
  if ((int32_t)(millis() - eyesSeqAt) < 0) { return; }
  if (++eyesSeqStep < eyesSeqN) { eyesSeqShow(); return; }
  if (eyesSeq == EYES_WIND) { eyesWindDone(); }
  else { eyesSeqStop(); emoAuto.idleS = 0; }  // awake: auto emote carries on, its idle clock started over
}

// Off: the wind-down, then dark. On: the engine on and the wake-up, with auto emote's idle clock started over (it
// dozes after EMO_SLEEPY_S idle, so without this a long sleep would send it straight back to "asleep").
bool eyesPower(bool on) {
  if (on) {
    if (eyesWinding()) { eyesSeqStop(); }  // woken during the wind-down: the engine is still on
    if (!eyesEngineOn) { eyesAnimStop(); eyesEngineOn = true; emoBackoffUntil = 0; emoFails = 0; }
    emoAuto.idleS = 0;
    if (!eyesWaking() && i2cPresent(EYES_ADDR)) { eyesSeqStart(EYES_WAKE, EYES_N(EYES_WAKE)); }
  } else if (!eyesWinding()) {
    if (eyesWaking()) { eyesSeqStop(); }
    if (eyesEngineOn && i2cPresent(EYES_ADDR)) {
      emoFlashStop();
      eyesWindPrev = emoAuto.shown;
      eyesSeqStart(EYES_WIND, EYES_N(EYES_WIND));
    } else {
      eyesGoDark();
    }
  }
  return i2cProbe(EYES_ADDR);
}

void sensorPowerCmd(JsonDocument& cmd) {
  bool eyesOff = !eyesEngineOn || eyesWinding();
  struct { const char* key; bool* off; bool (*set)(bool); } sw[] = {
    {"amg", &amgOff, amgPower}, {"as", &asOff, asPower}, {"rad", &radOff, radPower},
    {"oled", &oledOff, oledPower}, {"imu", &imuOff, imuPower}, {"ina", &inaOff, inaPower},
    {"eyes", &eyesOff, eyesPower},
  };
  bool all = cmd["all"].is<int>();
  const char* failed[10];
  uint8_t nf = 0;
  for (auto& s : sw) {
    bool on;
    if (cmd[s.key].is<int>()) { on = cmd[s.key].as<int>() != 0; }
    else if (all) { on = cmd["all"].as<int>() != 0; }
    else { continue; }
    // The eyes act even when already so: off darkens a raw eyes picture too, on plays the wake-up (and restarts the
    // idle clock) even if the engine is on, unless that sequence is already playing.
    bool eyesForce = s.set == eyesPower && (on ? !eyesWaking() : !eyesWinding());
    if (s.set == oledPower) { oledBlankArmed = oledBlanked = false; }  // from here on this switch decides, not the timer
    if (on == !*s.off && !eyesForce) { continue; }  // already so
    if (!s.set(on)) { failed[nf++] = s.key; }
  }
  if (cmd["tof"].is<int>() && cmd["tof"].as<int>() == 0) { failed[nf++] = "tof"; }
  JsonDocument doc;
  doc["T"] = FEEDBACK_SENSOR_POWER;
  doc["ok"] = nf ? 0 : 1;
  if (nf) {
    JsonArray fail = doc["fail"].to<JsonArray>();
    for (uint8_t k = 0; k < nf; k++) { fail.add(failed[k]); }
  }
  sensorPowerFill(doc);
  projReply(doc);
}
