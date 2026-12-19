// DFRobot SEN0610 C4001 24 GHz mmWave radar on the ESP32 I2C bus (P1 header), 0x2A. Project addition, see CHANGES.md.
//
// Command: {"T":150}         one reading in the radar's current mode
//          {"T":150,"m":0}   switch to presence mode first;  {"T":150,"m":1}  switch to speed-and-range mode first
// Reply:   presence mode: {"T":1010,"ok":1,"mode":0,"run":1,"pres":1}
//          speed mode:    {"T":1010,"ok":1,"mode":1,"run":1,"n":1,"range":1.23,"speed":-0.40,"energy":1234}
//          range in m, speed in m/s (signed; sign convention not checked), energy raw. "n" = targets seen; range/speed/energy
//          are only filled when n == 1, as in the DFRobot library. "started":1 if this call had to start the sensor.
// A mode change blocks about 1.5 s and a start about 0.2 s, so the motors are stopped first (stopMotorsForBlockingIO
// in tof_eyes.h). The mode is the radar's own setting: it may persist in the module ⚠️.
// Registers from DFRobot_C4001 (MIT): STATUS 0x00 (bit0 running, bit1 mode, bit7 init), CTRL0 0x01 (0x55 start,
// 0x33 stop), CTRL1 0x02 (0x3B change mode), RESULT 0x10 (presence bit0; speed mode: n, range, speed, energy, 7 bytes).

#define C4001_ADDR 0x2A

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

void c4001Feedback(int wantMode) {
  int st = c4001Status();
  if (st < 0) { Serial.println("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }   // no ACK / bus error
  if (wantMode == 0 || wantMode == 1) {
    if (((st >> 1) & 1) != wantMode) {
      stopMotorsForBlockingIO();
      c4001Write(0x02, 0x3B);   // change mode (toggles presence <-> speed)
      delay(1500);
      st = c4001Status();
      if (st < 0 || ((st >> 1) & 1) != wantMode) {
        Serial.println("{\"T\":1010,\"ok\":0,\"err\":-2,\"status\":" + String(st) + "}");   // mode did not change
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
    if (st < 0) { Serial.println("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }
  }
  int mode = (st >> 1) & 1;
  String out = "{\"T\":1010,\"ok\":1,\"mode\":" + String(mode) + ",\"run\":" + String(st & 1) +
               ",\"init\":" + String((st >> 7) & 1);
  if (started) { out += ",\"started\":1"; }
  if (mode == 0) {
    uint8_t r;
    if (!c4001ReadBytes(0x10, &r, 1)) { Serial.println("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }
    out += ",\"pres\":" + String(r & 1);
  } else {
    uint8_t b[7];
    if (!c4001ReadBytes(0x10, b, 7)) { Serial.println("{\"T\":1010,\"ok\":0,\"err\":-1}"); return; }
    out += ",\"n\":" + String(b[0]);
    if (b[0] == 1) {
      int16_t rng = (int16_t)(b[1] | (b[2] << 8));
      int16_t spd = (int16_t)(b[3] | (b[4] << 8));
      uint16_t en = b[5] | (b[6] << 8);
      out += ",\"range\":" + String(rng / 100.0, 2) + ",\"speed\":" + String(spd / 100.0, 2) + ",\"energy\":" + String(en);
    }
  }
  out += "}";
  Serial.println(out);
}
