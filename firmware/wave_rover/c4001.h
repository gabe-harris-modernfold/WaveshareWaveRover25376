// DFRobot SEN0610 C4001 24 GHz mmWave radar on the ESP32 I2C bus (P1 header), 0x2A. Project addition, see CHANGES.md.
//
// Command: {"T":150}         one reading in the radar's current mode
//          {"T":150,"m":0}   switch to presence mode first;  {"T":150,"m":1}  switch to speed-and-range mode first
// Reply:   presence mode: {"T":1010,"ok":1,"mode":0,"run":1,"pres":1}
//          speed mode:    {"T":1010,"ok":1,"mode":1,"run":1,"n":1,"range":1.23,"speed":-0.40,"energy":1234}
//          range in m, speed in m/s (signed; sign convention not checked), energy raw. "n" = targets seen; range/speed/energy
//          are only filled when n == 1, as in the DFRobot library. "started":1 if this call had to start the sensor.
//          {"T":150,"cfg":1}  also report the detection settings (read only), as "cfg":
//            speed mode:    {"thr":raw CFAR threshold (0.1 units),"min":cm,"max":cm,"micro":0|1}
//            presence mode: {"trig":0..9,"keep":0..9,"delay":0.01 s,"hold":0.5 s,"min":cm,"max":cm,"trange":cm}
//          {"T":150,"thr":n,"min":cm,"max":cm}  speed mode: set the threshold and range window (any subset; the others
//            are kept), {"T":150,"micro":0|1} micro-motion detection. Replies with "cfg". Without "save" they go to
//            the radar's RAM only and, measured 2026-12-20, change nothing: the module runs on the settings in its
//            own flash and reloads them on a restart.
//          "save":1 (with a write) also saves them to the module's flash (0x02 <- 0x5C, 500 ms, stops the motors),
//            as every DFRobot_C4001 setter does. PERSISTENT: survives power cycles. As found on this unit:
//            thr 10, min 0, max 1200, micro 1; saved since 2026-12-20: thr 40, micro 0. Write the as-found values
//            back with "save":1 to undo. Leave a few seconds after a save: the module went silent for 3-5 s.
//          {"T":150,"restart":1}  stop and start the radar (0x33, 0x55; about 0.4 s, stops the motors). Not saved.
// A mode change blocks about 1.5 s and a start about 0.2 s, so the motors are stopped first (stopMotorsForBlockingIO
// in tof_eyes.h). The mode is the radar's own setting: it may persist in the module ⚠️.
// Background reads: c4001Step() (used by sensor_poll.h) reads in the current mode and never changes it.
// Registers from DFRobot_C4001 (MIT): STATUS 0x00 (bit0 running, bit1 mode, bit7 init), CTRL0 0x01 (0x55 start,
// 0x33 stop), CTRL1 0x02 (0x3B change mode), RESULT 0x10 (presence bit0; speed mode: n, range, speed, energy, 7 bytes).

#define C4001_ADDR 0x2A

bool radOff = false;   // switched off with {"T":156,"rad":0} (sensor_sleep.h): stopped (CTRL0 0x33), not read

bool c4001ReadBytes(uint8_t reg, uint8_t* buf, uint8_t n) {
  Wire.beginTransmission(C4001_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) { return false; }
  if (Wire.requestFrom((uint16_t)C4001_ADDR, n, true) != n) { return false; }
  for (uint8_t i = 0; i < n; i++) { buf[i] = Wire.read(); }
  return true;
}

bool c4001Write(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(C4001_ADDR);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

int c4001Status() {
  uint8_t s;
  return c4001ReadBytes(0x00, &s, 1) ? s : -1;
}

// Latest reading (from either the command or the poller).
uint8_t radSt = 0;          // STATUS byte at the time of the reading
uint8_t radRes[7];          // RESULT: presence mode uses radRes[0] bit 0; speed mode all 7 bytes
bool radStarted = false;    // this reading had to start the sensor

// Read RESULT for the mode in radSt. Returns false on a bus error.
bool c4001ReadResult() {
  return c4001ReadBytes(0x10, radRes, ((radSt >> 1) & 1) ? 7 : 1);
}

void c4001Fill(JsonObject o) {
  int mode = (radSt >> 1) & 1;
  o["mode"] = mode;
  o["run"] = radSt & 1;
  o["init"] = (radSt >> 7) & 1;
  if (radStarted) { o["started"] = 1; }
  if (mode == 0) {
    o["pres"] = radRes[0] & 1;
  } else {
    o["n"] = radRes[0];
    if (radRes[0] == 1) {
      int16_t rng = (int16_t)(radRes[1] | (radRes[2] << 8));
      int16_t spd = (int16_t)(radRes[3] | (radRes[4] << 8));
      o["range"] = rng / 100.0;
      o["speed"] = spd / 100.0;
      o["energy"] = (uint16_t)(radRes[5] | (radRes[6] << 8));
    }
  }
}

// ---- Non-blocking stepper for the poller: reads in the radar's current mode, never changes the mode.
// If the radar is stopped it sends start and reads 200 ms later. Returns 1 new reading, 0 busy/idle, -1 bus error.
enum { RAD_IDLE, RAD_START_WAIT };
uint8_t radState = RAD_IDLE;
uint32_t radT0 = 0;

int c4001Step(bool due) {
  bool started = false;
  if (radState == RAD_START_WAIT) {
    if (millis() - radT0 < 200) { return 0; }
    radState = RAD_IDLE;
    started = true;
  } else if (!due) {
    return 0;
  }
  int st = c4001Status();
  if (st < 0) { return -1; }
  if (!(st & 0x01) && !started) {
    if (!c4001Write(0x01, 0x55)) { return -1; }
    radState = RAD_START_WAIT;
    radT0 = millis();
    return 0;
  }
  radSt = st;
  radStarted = started;
  return c4001ReadResult() ? 1 : -1;
}

void c4001Quiesce() {
  if (radState == RAD_START_WAIT) {
    uint32_t el = millis() - radT0;
    if (el < 200) { delay(200 - el); }
    radState = RAD_IDLE;
  }
}

// Detection settings: registers 0x20..0x26 (speed mode) or 0x20..0x2A (presence mode), from DFRobot_C4001.
bool c4001FillCfg(JsonObject o, int mode) {
  uint8_t b[11];
  if (mode == 1) {
    if (!c4001ReadBytes(0x20, b, 7)) { return false; }
    o["thr"] = b[0] | (b[1] << 8);
    o["min"] = b[2] | (b[3] << 8);
    o["max"] = b[4] | (b[5] << 8);
    o["micro"] = b[6];
  } else {
    if (!c4001ReadBytes(0x20, b, 11)) { return false; }
    o["trig"] = b[0];
    o["keep"] = b[1];
    o["delay"] = b[2];
    o["hold"] = b[3] | (b[4] << 8);
    o["min"] = b[5] | (b[6] << 8);
    o["max"] = b[7] | (b[8] << 8);
    o["trange"] = b[9] | (b[10] << 8);
  }
  return true;
}

// Speed-mode settings to RAM (never saved). Returns 0 ok, -3 bad value, -4 not in speed mode, -1 bus error.
int c4001WriteCfg(JsonDocument& cmd, int mode) {
  bool setThr = cmd["thr"].is<int>() || cmd["min"].is<int>() || cmd["max"].is<int>();
  bool setMicro = cmd["micro"].is<int>();
  if (!setThr && !setMicro) { return 0; }
  if (mode != 1) { return -4; }
  if (setThr) {
    uint8_t b[6];
    if (!c4001ReadBytes(0x20, b, 6)) { return -1; }
    long thr = cmd["thr"] | (long)(b[0] | (b[1] << 8));
    long mn = cmd["min"] | (long)(b[2] | (b[3] << 8));
    long mx = cmd["max"] | (long)(b[4] | (b[5] << 8));
    if (thr < 0 || thr > 65535 || mn < 0 || mx > 2500 || mn > mx) { return -3; }   // library limits
    Wire.beginTransmission(C4001_ADDR);
    Wire.write(0x20);
    Wire.write(thr & 0xFF); Wire.write(thr >> 8);
    Wire.write(mn & 0xFF);  Wire.write(mn >> 8);
    Wire.write(mx & 0xFF);  Wire.write(mx >> 8);
    if (Wire.endTransmission() != 0) { return -1; }
  }
  if (setMicro) {
    int m = cmd["micro"].as<int>();
    if (m != 0 && m != 1) { return -3; }
    if (!c4001Write(0x26, m)) { return -1; }
  }
  if (cmd["save"] | 0) {
    stopMotorsForBlockingIO();
    if (!c4001Write(0x02, 0x5C)) { return -1; }   // save config to the module's flash
    delay(500);
  }
  return 0;
}

void c4001Feedback(JsonDocument& cmd) {
  if (radOff) { projReply("{\"T\":1010,\"ok\":0,\"err\":-7}"); return; }   // switched off (T:156)
  int wantMode = cmd["m"] | -1;
  c4001Quiesce();
  int st = c4001Status();
  if (st < 0) { projReply("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }   // no ACK / bus error
  if (wantMode == 0 || wantMode == 1) {
    if (((st >> 1) & 1) != wantMode) {
      stopMotorsForBlockingIO();
      c4001Write(0x02, 0x3B);   // change mode (toggles presence <-> speed)
      delay(1500);
      st = c4001Status();
      if (st < 0 || ((st >> 1) & 1) != wantMode) {
        projReply("{\"T\":1010,\"ok\":0,\"err\":-2,\"status\":" + String(st) + "}");   // mode did not change
        return;
      }
    }
  }
  bool started = false;
  if (!(st & 0x01)) {           // not running: start it
    stopMotorsForBlockingIO();
    c4001Write(0x01, 0x55);
    delay(200);
    st = c4001Status();
    started = true;
    if (st < 0) { projReply("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }
  }
  radSt = st;
  radStarted = started;
  int mode = (st >> 1) & 1;
  int werr = c4001WriteCfg(cmd, mode);
  if (werr) { projReply("{\"T\":1010,\"ok\":0,\"err\":" + String(werr) + "}"); return; }
  if (cmd["restart"] | 0) {
    stopMotorsForBlockingIO();
    c4001Write(0x01, 0x33);   // stop
    delay(200);
    c4001Write(0x01, 0x55);   // start
    delay(200);
    st = c4001Status();
    if (st < 0) { projReply("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }
    radSt = st;
  }
  if (!c4001ReadResult()) { projReply("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }
  JsonDocument doc;
  doc["T"] = 1010;
  doc["ok"] = 1;
  c4001Fill(doc.as<JsonObject>());
  bool wantCfg = (cmd["cfg"] | 0) || cmd["thr"].is<int>() || cmd["min"].is<int>() || cmd["max"].is<int>() ||
                 cmd["micro"].is<int>();
  if (wantCfg && !c4001FillCfg(doc["cfg"].to<JsonObject>(), mode)) { doc["cfg"]["err"] = -1; }
  projReply(doc);
}
