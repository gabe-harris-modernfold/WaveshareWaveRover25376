// Background sensor poller for the P1 sensors, feeding T:1001. Project addition, see CHANGES.md.
//
// Command: {"T":152,"tof":ms,"amg":ms,"as":ms,"rad":ms}   read interval per sensor, 0 = off (the boot default).
//          Keys left out keep their value; {"T":152} alone only reports.
//          Minimums: tof 100, amg 100 (the array runs at 10 fps), as 200 (two 50 ms integrations), rad 50; max 60000.
// Reply:   {"T":1012,"tof":ms,"amg":ms,"as":ms,"rad":ms,"fb":0|1,"fbms":n,"present":["tof",...],
//           "reads":{"tof":n,...},"errs":{"tof":n,...},"off":["amg",...]}
//          "off" (only when one is) lists the sensors switched off with {"T":156} (sensor_sleep.h): the poller skips
//          them but keeps their interval, so switching one back on resumes its reads.
//          "fb" is whether T:1001 is streaming ({"T":131,"cmd":1}) and "fbms" its extra delay ({"T":142,"cmd":ms}):
//          the readings only leave the board inside T:1001. "present" comes from the bus-scan presence map.
// T:1001:  each new reading rides once in the next T:1001, as an object under the sensor's key, with the same fields
//          as that sensor's own reply: "tof":{"d":[64]}, "amg":{"th":..,"t":[64]}, "as":{"g":..,"F1":..,...},
//          "rad":{"mode":..,...}. An error rides once as "tof":{"err":-5}; the sensor is then retried after
//          max(interval, 2 s). A sensor with no new reading since the last T:1001 is left out.
// Nothing here blocks: each sensor is a small state machine (tofStep, amgStep, as7341Step, c4001Step), stepped one
// sensor per loop() pass, so at most one multi-byte read (about 13 ms for a 128-byte frame at 100 kHz) lands in a
// pass. The radar is read in whatever mode it is in; the poller never changes the radar's mode or the AS7341 gain.
// The per-sensor commands (T:146, 149, 150, 151) still work: each first finishes its sensor's poller step in flight.
// The AS7341 is not read while an emote light flash is playing on its LEDs (asLedBusy): the reading waits for the end.
// Boot warm-up: sensorPollWarmBoot() (end of setup) gets the ToF into 8x8 mode in the background if it is present,
// so the first T:152 or T:146 does not wait for it. Warm-up readings are not sent (the interval is still 0).

enum { SP_TOF, SP_AMG, SP_AS, SP_RAD, SP_N };
const char* const SP_KEY[SP_N] = {"tof", "amg", "as", "rad"};
const uint8_t SP_ADDR[SP_N] = {TOF_ADDR, AMG8833_ADDR, AS7341_ADDR, C4001_ADDR};
const uint16_t SP_MIN_MS[SP_N] = {100, 100, 200, 50};
#define SP_MAX_MS 60000
#define SP_RETRY_MS 2000

struct SensorSlot {
  uint32_t interval;   // ms, 0 = off
  uint32_t nextDue;
  bool fresh;          // a reading not yet sent in T:1001
  bool errFresh;       // an error not yet sent
  bool warm;           // boot warm-up: run cycles with the interval at 0 until the sensor is ready
  int err;
  uint32_t reads, errors;
};
SensorSlot sp[SP_N];
uint8_t spTurn = 0;

void histPush(uint8_t s);   // sensor_hist.h: keeps each poller reading for 30 s

bool spIdle(uint8_t s) {
  switch (s) {
  case SP_TOF: return tofState == TOF_IDLE;
  case SP_AMG: return amgState == AMG_IDLE;
  case SP_AS:  return asState == AS_IDLE;
  default:     return radState == RAD_IDLE;
  }
}

// Switched off with {"T":156} (sensor_sleep.h): the poller leaves the sensor alone and keeps its interval, so
// switching it back on resumes the reads. The ToF has no off switch.
bool spOff(uint8_t s) {
  switch (s) {
  case SP_AMG: return amgOff;
  case SP_AS:  return asOff;
  case SP_RAD: return radOff;
  default:     return false;
  }
}

int spStep(uint8_t s, bool due) {
  switch (s) {
  case SP_TOF: return tofStep(due);
  case SP_AMG: return amgStep(due);
  case SP_AS:  return as7341Step(due);
  default:     return c4001Step(due);
  }
}

void spFill(uint8_t s, JsonObject o) {
  switch (s) {
  case SP_TOF: tofFill(o); break;
  case SP_AMG: amgFill(o); break;
  case SP_AS:  as7341Fill(o); break;
  default:     c4001Fill(o); break;
  }
}

// Called from loop(). Steps one sensor that is due or mid-cycle (a cycle in flight finishes even after the
// sensor is turned off); idle sensors that are not due are skipped without using the turn.
void sensorPoll() {
  for (uint8_t tries = 0; tries < SP_N; tries++) {
    uint8_t s = spTurn;
    spTurn = (spTurn + 1) % SP_N;
    bool idle = spIdle(s);
    uint32_t now = millis();
    bool due = idle && ((sp[s].interval && (int32_t)(now - sp[s].nextDue) >= 0) || sp[s].warm);
    if (s == SP_AS && asLedBusy) { due = false; }        // a light flash is playing: read when it is over
    if (spOff(s)) { due = false; }                       // switched off (T:156)
    if (idle && !due) { continue; }                      // nothing to do: give the turn to the next sensor
    if (due) { sp[s].nextDue = now + sp[s].interval; }   // start to start
    int r = spStep(s, due);
    if (sp[s].warm && (r < 0 || (s == SP_TOF && tofModeSet))) { sp[s].warm = false; }
    if (r == 1) {
      sp[s].reads++;
      sp[s].fresh = sp[s].interval != 0;
      if (sp[s].interval) { histPush(s); }             // warm-up readings are not kept
      i2cMark(SP_ADDR[s], true);
    } else if (r < 0) {
      sp[s].errors++;
      sp[s].err = r;
      sp[s].errFresh = sp[s].interval != 0;
      sp[s].nextDue = millis() + (sp[s].interval > SP_RETRY_MS ? sp[s].interval : SP_RETRY_MS);
      i2cMark(SP_ADDR[s], i2cProbe(SP_ADDR[s]));        // keep the presence map honest
    }
    return;
  }
}

// Called at the end of setup(), after the boot bus scan.
void sensorPollWarmBoot() {
  if (i2cPresent(TOF_ADDR)) { sp[SP_TOF].warm = true; }
}

// Called from baseInfoFeedback() (ugv_advance.h) just before T:1001 is serialised.
// "off" (only when one is): the sensors switched off with {"T":156} (sensor_sleep.h). For "imu" and "ina" it means
// r/p/y and v in this frame are frozen at their last readings.
void sensorStreamAppend(JsonDocument& doc) {
  if (amgOff || asOff || radOff || imuOff || inaOff || oledOff) {
    JsonArray off = doc["off"].to<JsonArray>();
    if (amgOff)  { off.add("amg"); }
    if (asOff)   { off.add("as"); }
    if (radOff)  { off.add("rad"); }
    if (imuOff)  { off.add("imu"); }
    if (inaOff)  { off.add("ina"); }
    if (oledOff) { off.add("oled"); }
  }
  for (uint8_t s = 0; s < SP_N; s++) {
    if (sp[s].fresh) {
      spFill(s, doc[SP_KEY[s]].to<JsonObject>());
      sp[s].fresh = false;
      sp[s].errFresh = false;
    } else if (sp[s].errFresh) {
      doc[SP_KEY[s]]["err"] = sp[s].err;
      sp[s].errFresh = false;
    }
  }
}

void sensorStreamConfig(JsonDocument& cmd) {
  for (uint8_t s = 0; s < SP_N; s++) {
    if (!cmd[SP_KEY[s]].is<int>()) { continue; }
    long v = cmd[SP_KEY[s]].as<long>();
    if (v <= 0) { v = 0; }
    else if (v < SP_MIN_MS[s]) { v = SP_MIN_MS[s]; }
    else if (v > SP_MAX_MS) { v = SP_MAX_MS; }
    if (v && !sp[s].interval) { sp[s].nextDue = millis(); }   // first read as soon as possible
    sp[s].interval = v;
    if (!v) { sp[s].fresh = false; sp[s].errFresh = false; }
  }
  JsonDocument doc;
  doc["T"] = FEEDBACK_SENSOR_STREAM;
  for (uint8_t s = 0; s < SP_N; s++) { doc[SP_KEY[s]] = sp[s].interval; }
  doc["fb"] = baseFeedbackFlow ? 1 : 0;
  doc["fbms"] = feedbackFlowExtraDelay;
  if (imuStreamMs) { doc["imums"] = imuStreamMs; }
  JsonArray pres = doc["present"].to<JsonArray>();
  for (uint8_t s = 0; s < SP_N; s++) { if (i2cPresent(SP_ADDR[s])) { pres.add(SP_KEY[s]); } }
  bool anyOff = false;
  for (uint8_t s = 0; s < SP_N; s++) { if (spOff(s)) { anyOff = true; } }
  if (anyOff) {
    JsonArray off = doc["off"].to<JsonArray>();
    for (uint8_t s = 0; s < SP_N; s++) { if (spOff(s)) { off.add(SP_KEY[s]); } }
  }
  JsonObject reads = doc["reads"].to<JsonObject>();
  JsonObject errs = doc["errs"].to<JsonObject>();
  for (uint8_t s = 0; s < SP_N; s++) { reads[SP_KEY[s]] = sp[s].reads; errs[SP_KEY[s]] = sp[s].errors; }
  projReply(doc);
}
