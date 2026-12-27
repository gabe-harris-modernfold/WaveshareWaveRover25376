// JD RGB Eyes emote engine on the ESP32: timing, I2C writes and {"T":154}. Project addition, see CHANGES.md.
// The engine itself (22 emotes, blending, auto emote) is eyes_emote.h, shared with the PC simulator.
//
// {"T":154}                       report only
// {"T":154,"auto":0|1}            auto emote off / on (on at boot): the rover picks the emote from what it is doing
// {"T":154,"e":1..22}             show an emote (or "name":"happy"). With auto on it holds for "ms" (default 6000,
//                                 0 = until the next T:154 that changes it) and auto then carries on; with auto off
//                                 it stays. The emote keeps animating either way.
// {"T":154,"on":0|1}              0: engine off and the eyes dark; 1: engine on again
// {"T":154,"br":0..100}           master brightness, percent (100 at boot)
// {"T":154,"fl":0|1}              light flashes off / on (on at boot), see below
// {"T":154,"flash":1..8}          play one light flash now (or a name: pop, heartbeat, triple, swell, flicker, fade,
//                                 landing, twinkle)
// {"T":154,"list":1}              adds "names": the 22 emote names in id order, and "flashes": the 8 flash names
// Reply: {"T":1013,"ok":1,"on":1,"auto":1,"e":7,"name":"scanning","why":"cruising","br":100,"present":1,"nack":0,
//         "fl":1,"fln":3,"led":1}
//        "nack" counts LED writes the eyes did not acknowledge since boot.
//        "fl" flashes switched on, "fln" flashes started since boot, "led" the AS7341 board is on the bus
//        ("lerr" is added once a write to its LEDs has failed: how many).
//        "why" is the reason auto picked it ("manual" when asked for by hand, "auto off" when auto is off,
//        "picked up" while the rover is off the ground).
//        Errors: {"T":1013,"ok":0,"err":"..."}; nothing changes.
// The raw eyes commands (T:147, T:148, T:153) switch the engine off so they own the LEDs; any T:154 with "on":1,
// "auto" or "e" switches it back on.
//
// Bus load: one engine step every EMO_TICK_MS (40 ms), at most EMO_WRITE_BUDGET (8) LED writes in a step, each two
// bytes (about 0.3 ms at 100 kHz), biggest changes first. Typical load is 10 to 190 LED writes a second, under 6 %
// of the bus (PC simulator, not measured on the unit). A NACK or bus error ends the step and the engine waits 1 s
// (10 s after five in a row) before it tries again, so a missing or stuck module cannot stall loop().
// Nothing here blocks or touches the motors.
//
// Light flashes: a short pattern on the two white LEDs of the AS7341 spectral board, at most 20 mA (AS_LED_MAX_MA).
// Auto emote fires one only with its "sparkle" moments (golden glittering eyes, at least 2 min apart, only with
// somebody in view: "sparkling for you"); events show on the eyes alone. Patterns and rules are in eyes_emote.h ("light flashes").
// They run only with auto emote on, the eyes engine on and no emote held by hand; "fl":0 switches them off. A level
// change is three short writes (about 1 ms).
// Picked up: while it is off the ground auto emote shows "alarmed" (flashing red crosses) over everything else, until
// it is set down (eyes_emote.h, emoAutoStep). That comes from the IMU samples fed below, so it needs the wheels
// stopped, and it does not run with an emote held by hand.
// Spectral readings stay clean: a flash ends a poller reading in flight (it is taken again straight after), the
// poller waits while a pattern plays, and T:149 switches the LEDs off for its own reading.

#include "eyes_emote.h"

#define EMO_SENSOR_FRESH_MS 2500      // a poller reading older than this is not used
#define EMO_TOF_XSIGN 1               // +1: ToF column 7 is on the rover's left. From the Deck's default flips, not checked on the rover.
#define EMO_TOF_ROW0 3                // raw ToF rows looked at for an obstacle (first, last)
#define EMO_TOF_ROW1 5
#define EMO_AMG_XSIGN (-1)            // -1: thermal column 0 is on the rover's left. Same caveat.
#define EMO_AMG_YSIGN (-1)            // -1: thermal row 7 is up.

uint32_t emoNextTick = 0, emoLastTick = 0, emoLastImu = 0, emoBackoffUntil = 0, emoProbeAt = 0;
uint8_t emoWait[18], emoFails = 0, emoShownId = 0;
uint32_t emoNacks = 0;                // LED writes the eyes did not acknowledge, since boot
uint32_t emoSeenReads[SP_N], emoSeenAt[SP_N];
bool emoStarted = false, emoWentDark = true;
uint32_t emoLedRetryAt = 0, emoLedErrs = 0;   // AS7341 white LEDs: no write before this time; writes that failed

void eyesEmoteSetup() {
  emoInit(esp_random());
  emoAutoInit();
  for (uint8_t s = 0; s < SP_N; s++) { emoSeenReads[s] = sp[s].reads; emoSeenAt[s] = 0; }
  emoNextTick = millis(); emoLastTick = emoNextTick; emoLastImu = micros();
  emoStarted = true;
}

bool emoSensorFresh(uint8_t s, uint32_t now) {
  if (sp[s].reads != emoSeenReads[s]) { emoSeenReads[s] = sp[s].reads; emoSeenAt[s] = now ? now : 1; }
  return emoSeenAt[s] != 0 && (now - emoSeenAt[s]) < EMO_SENSOR_FRESH_MS;
}

void emoFillInputs(EmoIn& in, uint32_t now) {
  memset(&in, 0, sizeof(in));
  in.l = constrain(emoPwmL / 255.0f, -1.0f, 1.0f);
  in.r = constrain(emoPwmR / 255.0f, -1.0f, 1.0f);
  in.sinceCmdMs = now - lastCmdRecvTime;
  in.hbTimeout = heartbeatStopFlag && in.sinceCmdMs > (uint32_t)(HEART_BEAT_DELAY > 0 ? HEART_BEAT_DELAY : 0);
  in.volts = loadVoltage_V;
  if (emoSensorFresh(SP_TOF, now)) {
    // The fourth-nearest valid pixel in raw rows 3..5, and the mean column of the four nearest. One close pixel is
    // not an obstacle: on the unit (2026-12-20, loose on the bench) raw rows 0..2 saw the floor at 50..190 mm and
    // rows 6..7 had stray 14..57 mm pixels while the real scene was at 550 mm. Rows to use depend on the mount.
    uint16_t near4[4] = {4000, 4000, 4000, 4000}; uint8_t col4[4] = {0, 0, 0, 0};
    for (uint8_t r = EMO_TOF_ROW0; r <= EMO_TOF_ROW1; r++) {
      for (uint8_t c = 0; c < 8; c++) {
        uint16_t d = tofD[r * 8 + c]; uint8_t cc = c;
        if (d < 20 || d >= 4000) { continue; }
        for (uint8_t k = 0; k < 4; k++) {           // keep the four smallest, sorted
          if (d < near4[k]) { uint16_t td = near4[k]; uint8_t tc = col4[k]; near4[k] = d; col4[k] = cc; d = td; cc = tc; }
        }
      }
    }
    if (near4[3] < 4000) {
      in.tofFresh = true; in.tofMm = near4[3];
      in.tofX = EMO_TOF_XSIGN * ((col4[0] + col4[1] + col4[2] + col4[3]) / 4.0f - 3.5f) / 3.5f;
    }
  }
  if (emoSensorFresh(SP_AMG, now)) {            // warmest pixel against the frame average
    int32_t sum = 0; int16_t hot = -32768; uint8_t at = 0;
    for (uint8_t i = 0; i < 64; i++) { sum += amgPx[i]; if (amgPx[i] > hot) { hot = amgPx[i]; at = i; } }
    in.amgFresh = true;
    in.amgHotC = (hot - sum / 64.0f) * 0.25f;
    in.amgX = EMO_AMG_XSIGN * ((at % 8) - 3.5f) / 3.5f;
    in.amgY = EMO_AMG_YSIGN * ((at / 8) - 3.5f) / 3.5f;
  }
  if (emoSensorFresh(SP_RAD, now)) {
    in.radFresh = true;
    in.radPresent = ((radSt >> 1) & 1) ? radRes[0] > 0 : (radRes[0] & 1);
  }
}

// Light flashes: put the level the engine wants on the AS7341 board's white LEDs. Called once per engine step.
void emoLedService(uint32_t now) {
  bool there = i2cPresent(AS7341_ADDR) && !asOff;   // switched off with T:156: no flashes
  asLedBusy = there && emoFlash.kind != 0;      // the poller holds its next spectral reading while a pattern plays
  uint8_t want = there ? emoFlash.ma : 0;
  if (asLedMa == 0xFF) { want = 0; }            // a write failed: get the LEDs off before anything else
  if (want == asLedMa || (int32_t)(now - emoLedRetryAt) < 0) { return; }
  if (want && asState != AS_IDLE) {             // a reading in flight would see the flash: drop it, take it after
    as7341Quiesce();
    sp[SP_AS].nextDue = now;
  }
  if (!asLedSet(want)) {
    emoLedErrs++;
    emoLedRetryAt = now + 2000;
    emoFlashStop();
  }
}

// Called every loop() pass.
void eyesEmoteLoop() {
  if (!emoStarted) { return; }
  uint32_t us = micros();
  float idt = (uint32_t)(us - emoLastImu) * 1e-6f;
  emoLastImu = us;
  if (idt > 0 && idt < 0.5f) { emoImuFeed(ax, ay, az, gx, gy, gz, idt); }

  uint32_t now = millis();
  if ((int32_t)(now - emoNextTick) < 0) { return; }
  float dt = (uint32_t)(now - emoLastTick) * 0.001f;
  emoLastTick = now;
  emoNextTick += EMO_TICK_MS;
  if ((int32_t)(now - emoNextTick) > 0) { emoNextTick = now + EMO_TICK_MS; }   // fell behind: no burst

  EmoIn in;
  emoFillInputs(in, now);
  emoFlash.hold = !eyesEngineOn;                // no auto flashes while the eyes engine is off
  emoShownId = emoStep(in, dt);                 // runs even while the eyes are off, so it is in step when they return
  if (emoAuto.held) { oledBlankRestart(); }     // picked up: light the OLED until 1 min after it is set down (oled_ctrl.h)
  emoLedService(now);

  if (!eyesEngineOn) { return; }
  if ((int32_t)(now - emoBackoffUntil) < 0) { return; }
  if (!i2cPresent(EYES_ADDR)) {                 // not seen at boot: look for it now and then
    if ((int32_t)(now - emoProbeAt) < 0) { return; }
    emoProbeAt = now + 5000;
    Wire.beginTransmission(EYES_ADDR);
    if (Wire.endTransmission() != 0) { return; }
    i2cMark(EYES_ADDR, true);
    for (uint8_t i = 0; i < 18; i++) { eyesShown[i] = 0xFFFF; }
  }
  uint16_t want[18]; uint8_t picks[18];
  emoQuantize(eyesShown, want);
  int n = emoPickWrites(eyesShown, want, emoWait, EMO_WRITE_BUDGET, picks);
  for (int k = 0; k < n; k++) {
    uint8_t i = picks[k];
    if (!eyesLed(i, (want[i] >> 6) & 7, (want[i] >> 3) & 7, want[i] & 7)) {
      if (emoFails < 255) { emoFails++; }
      emoNacks++;
      emoBackoffUntil = now + (emoFails >= 5 ? 10000 : 1000);
      if (emoFails >= 5) { i2cMark(EYES_ADDR, false); }
      return;
    }
  }
  if (n) { emoFails = 0; }
}

void eyesEmoteDark() {                          // all 18 off, once (about 5 ms of bus)
  uint16_t px[18];
  for (uint8_t i = 0; i < 18; i++) { px[i] = 0; }
  if (i2cPresent(EYES_ADDR)) { eyesDrawFrame(px, true, NULL); }
}

void eyesEmoteReply(bool list) {
  JsonDocument doc;
  doc["T"] = 1013;
  doc["ok"] = 1;
  doc["on"] = eyesEngineOn ? 1 : 0;
  doc["auto"] = emoAuto.on ? 1 : 0;
  doc["e"] = emoAuto.shown;
  doc["name"] = EMO_NAME[emoAuto.shown <= EMO_COUNT ? emoAuto.shown : 0];
  doc["why"] = emoWhy();
  doc["br"] = (int)(emo.masterTarget * 100.0f + 0.5f);
  doc["present"] = i2cPresent(EYES_ADDR) ? 1 : 0;
  doc["nack"] = emoNacks;
  doc["fl"] = emoFlash.on ? 1 : 0;
  doc["fln"] = emoFlash.count;
  doc["led"] = i2cPresent(AS7341_ADDR) ? 1 : 0;
  if (emoLedErrs) { doc["lerr"] = emoLedErrs; }
  if (list) {
    JsonArray names = doc["names"].to<JsonArray>();
    for (uint8_t i = 1; i <= EMO_COUNT; i++) { names.add(EMO_NAME[i]); }
    JsonArray flashes = doc["flashes"].to<JsonArray>();
    for (uint8_t i = 1; i <= FL_COUNT; i++) { flashes.add(FL_NAME[i]); }
  }
  projReply(doc);
}

void eyesEmoteError(const char* msg) {
  projReply("{\"T\":1013,\"ok\":0,\"err\":\"" + String(msg) + "\"}");
}

void eyesEmoteCmd(JsonDocument& cmd) {
  // check everything first, so a bad request changes nothing
  int e = 0;
  if (!cmd["e"].isNull()) {
    e = cmd["e"] | -1;
    if (e < 1 || e > EMO_COUNT) { eyesEmoteError("e: 1..22"); return; }
  } else if (cmd["name"].is<const char*>()) {
    e = emoByName(cmd["name"]);
    if (e < 1) { eyesEmoteError("name: not an emote (list:1 names them)"); return; }
  }
  long ms = cmd["ms"] | -1L;
  if (!cmd["ms"].isNull() && (ms < 0 || ms > 3600000L)) { eyesEmoteError("ms: 0..3600000"); return; }
  int br = cmd["br"] | -1;
  if (!cmd["br"].isNull() && (br < 0 || br > 100)) { eyesEmoteError("br: 0..100"); return; }
  int on = cmd["on"] | -1, aut = cmd["auto"] | -1;
  if (!cmd["on"].isNull() && on != 0 && on != 1) { eyesEmoteError("on: 0 or 1"); return; }
  if (!cmd["auto"].isNull() && aut != 0 && aut != 1) { eyesEmoteError("auto: 0 or 1"); return; }
  int fl = cmd["fl"] | -1, flash = 0;
  if (!cmd["fl"].isNull() && fl != 0 && fl != 1) { eyesEmoteError("fl: 0 or 1"); return; }
  if (!cmd["flash"].isNull()) {
    flash = cmd["flash"].is<const char*>() ? emoFlashByName(cmd["flash"]) : (cmd["flash"] | -1);
    if (flash < 1 || flash > FL_COUNT) { eyesEmoteError("flash: 1..8 or a name (list:1 names them)"); return; }
    if (emoFlash.kind || emoFlash.cool > 0) { eyesEmoteError("flash: one is playing"); return; }
  }

  if (br >= 0) { emo.masterTarget = br / 100.0f; }
  if (fl >= 0) { emoFlash.on = fl == 1; if (!emoFlash.on) { emoFlashStop(); } }
  if (flash > 0) { emoFlashPlay(flash, 1.0f); }
  if (aut >= 0) {
    emoAuto.on = aut == 1;
    if (aut == 1 && e == 0) {                             // back to auto now, not after a held emote runs out
      emoAuto.manual = 0;
      emoAuto.shown = emoAuto.trans ? emoAuto.trans : emoAuto.base;
    }
  }
  if (e > 0) {
    float hold = !emoAuto.on ? -1.0f : (ms < 0 ? 6.0f : (ms == 0 ? -1.0f : ms * 0.001f));
    emoManual(e, hold);
  }
  if (on == 0) {
    if (eyesEngineOn) { eyesEngineOn = false; eyesAnimStop(); eyesEmoteDark(); }
    emoFlashStop();
  } else if (on == 1 || aut >= 0 || e > 0) {
    if (!eyesEngineOn) { eyesAnimStop(); eyesEngineOn = true; emoBackoffUntil = 0; emoFails = 0; }
  }
  if (e > 0) { emoAuto.shown = (uint8_t)e; }
  eyesEmoteReply((cmd["list"] | 0) != 0);
}
