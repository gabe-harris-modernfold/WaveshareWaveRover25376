// I2C bus scan on the ESP32 bus (SDA 32 / SCL 33, which is also the P1 expansion header).
// Command:  {"T":145}        full scan: probes 7-bit addresses 0x08..0x77
//           {"T":145,"q":1}  quick scan: probes only the addresses in I2C_KNOWN below (about ten times faster)
// Reply:    {"T":1006,"n":<count>,"addr":["0x0C",...],"name":["mag",...],"us":<scan time>,"q":0|1}
//           "name" runs parallel to "addr" ("?" for an address not in I2C_KNOWN); "us" is the time on the bus only.
//           "new"/"lost" list addresses that appeared or vanished since the previous scan (omitted when empty).
// A probe is a zero-length write: it sends no register or data byte, so it changes nothing on the devices.
// The result is kept in a presence map (i2cPresent), filled by a quick scan at boot and kept up to date by the
// sensor poller (sensor_poll.h), which marks a device absent when it stops answering and present when it answers.
// During a scan the Wire timeout drops from 50 ms to 5 ms, so a stuck bus costs at most 0.6 s, not 5.6 s.
// Added to this project (not in vendor v0.9); see CHANGES.md.

struct I2cKnown { uint8_t addr; const char* name; };
const I2cKnown I2C_KNOWN[] = {
  {0x0C, "mag"},      // AK09918C magnetometer (on board)
  {0x2A, "radar"},    // DFRobot C4001 SEN0610 mmWave radar (P1)
  {0x30, "tof"},      // DFRobot SEN0628 8x8 ToF (P1)
  {0x39, "spec"},     // AS7341 spectral sensor (P1)
  {0x3C, "oled"},     // SSD1306 128x32 OLED (on board)
  {0x40, "speech"},   // DFRobot DFR0760 speech synthesis module, I2C mode (P1)
  {0x42, "ina219"},   // INA219 battery monitor (on board)
  {0x50, "eyes"},     // JD RGB eyes (P1)
  {0x69, "thermal"},  // AMG8833 thermal array, AD0 high (P1)
  {0x6B, "imu"},      // QMI8658C IMU (on board)
  {0x77, "baro"},     // BMP280 (listed by Waveshare, not fitted on this unit)
};
const uint8_t I2C_KNOWN_N = sizeof(I2C_KNOWN) / sizeof(I2C_KNOWN[0]);

uint8_t i2cPresentMap[16];   // one bit per 7-bit address
bool i2cScanned = false;

bool i2cPresent(uint8_t addr) { return i2cPresentMap[addr >> 3] & (1 << (addr & 7)); }
uint32_t i2cLogAt = 0;
void i2cMark(uint8_t addr, bool on) {
  // project: a device that stops or starts answering goes into the event log (at most 3 lines a second).
  if (i2cScanned && on != i2cPresent(addr) && logEvery(i2cLogAt, 300)) {
    if (on) { rlog(LOG_I, "i2c: 0x%02X answers again", addr); }
    else    { rlog(LOG_W, "i2c: 0x%02X stopped answering", addr); }
  }
  if (on) { i2cPresentMap[addr >> 3] |= (1 << (addr & 7)); }
  else    { i2cPresentMap[addr >> 3] &= ~(1 << (addr & 7)); }
}

const char* i2cName(uint8_t addr) {
  for (uint8_t k = 0; k < I2C_KNOWN_N; k++) { if (I2C_KNOWN[k].addr == addr) { return I2C_KNOWN[k].name; } }
  return "?";
}

bool i2cProbe(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

// Probe either every address or only the known ones. Fills map, returns the time on the bus in us.
uint32_t i2cScanInto(uint8_t* map, bool quick) {
  memset(map, 0, 16);
  uint16_t oldTimeout = Wire.getTimeOut();
  Wire.setTimeOut(5);
  uint32_t t0 = micros();
  if (quick) {
    for (uint8_t k = 0; k < I2C_KNOWN_N; k++) {
      uint8_t a = I2C_KNOWN[k].addr;
      if (i2cProbe(a)) { map[a >> 3] |= (1 << (a & 7)); }
    }
  } else {
    for (uint8_t a = 0x08; a <= 0x77; a++) {
      if (i2cProbe(a)) { map[a >> 3] |= (1 << (a & 7)); }
    }
  }
  uint32_t us = micros() - t0;
  Wire.setTimeOut(oldTimeout);
  return us;
}

// Boot: quick scan so the presence map is ready before the first command. No serial output.
void i2cScanBoot() {
  i2cScanInto(i2cPresentMap, true);
  i2cScanned = true;
}

// project: boot is about 10 s shorter since the servo start-up is skipped (wave_rover.ino), so a module that is
// slow to start can miss the boot scan above. One more quick scan at I2C_LATE_SCAN_MS of uptime adds what has
// appeared since; it never takes a device off the map. Called once a second (diag.h).
#define I2C_LATE_SCAN_MS 15000UL
bool i2cLateDone = false;
void i2cScanLate() {
  if (i2cLateDone || millis() < I2C_LATE_SCAN_MS) { return; }
  i2cLateDone = true;
  uint8_t map[16];
  i2cScanInto(map, true);
  for (uint8_t a = 0x08; a <= 0x77; a++) {
    if ((map[a >> 3] & (1 << (a & 7))) && !i2cPresent(a)) {
      rlog(LOG_I, "i2c: 0x%02X (%s) appeared after the boot scan", a, i2cName(a));
      i2cPresentMap[a >> 3] |= (1 << (a & 7));
    }
  }
}

void i2cHexList(String& out, const char* key, const uint8_t* map, const uint8_t* other, bool inMapNotOther) {
  String list;
  for (uint8_t a = 0x08; a <= 0x77; a++) {
    bool inA = map[a >> 3] & (1 << (a & 7));
    bool inB = other[a >> 3] & (1 << (a & 7));
    if (inMapNotOther ? (inA && !inB) : inA) {
      char hex[7];
      snprintf(hex, sizeof(hex), "\"0x%02X\"", a);
      if (list.length()) { list += ","; }
      list += hex;
    }
  }
  if (list.length() || !inMapNotOther) { out += ",\"" + String(key) + "\":[" + list + "]"; }
}

void i2cScanFeedback(bool quick) {
  uint8_t map[16];
  uint32_t us = i2cScanInto(map, quick);
  uint8_t prev[16];
  memcpy(prev, i2cPresentMap, 16);
  if (quick) {
    // A quick scan says nothing about unknown addresses: keep what the last full scan found there.
    for (uint8_t a = 0x08; a <= 0x77; a++) {
      if (strcmp(i2cName(a), "?") == 0 && (prev[a >> 3] & (1 << (a & 7)))) { map[a >> 3] |= (1 << (a & 7)); }
    }
  }
  memcpy(i2cPresentMap, map, 16);
  i2cScanned = true;

  int n = 0;
  String names;
  for (uint8_t a = 0x08; a <= 0x77; a++) {
    if (map[a >> 3] & (1 << (a & 7))) {
      if (n++) { names += ","; }
      names += "\"" + String(i2cName(a)) + "\"";
    }
  }
  String out = "{\"T\":" + String(FEEDBACK_I2C_SCAN) + ",\"n\":" + String(n);
  i2cHexList(out, "addr", map, prev, false);
  out += ",\"name\":[" + names + "],\"us\":" + String(us) + ",\"q\":" + String(quick ? 1 : 0);
  i2cHexList(out, "new", map, prev, true);
  i2cHexList(out, "lost", prev, map, true);
  out += "}";
  projReply(out);
}
