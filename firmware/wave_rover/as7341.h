// AS7341 11-channel spectral sensor on the ESP32 I2C bus (P1 header), 0x39. Project addition, see CHANGES.md.
//
// Command: {"T":149}          one reading at the current gain
//          {"T":149,"g":n}    set gain first: n = 0..10 -> 0.5x 1x 2x 4x 8x 16x 32x 64x 128x 256x 512x
// Reply:   {"T":1009,"ok":1,"g":8,"ms":50,"max":18000,"F1":..,"F2":..,...,"F8":..,"clr":..,"nir":..,"sat":0}
//          F1 415, F2 445, F3 480, F4 515, F5 555, F6 590, F7 630, F8 680 nm; raw ADC counts.
//          "sat":1 if any channel hit "max" (lower the gain).
// Integration: ATIME 29, ASTEP 599 -> (29+1)*(599+1)*2.78 us = 50 ms per pass, two passes (F1-F4, then F5-F8).
// The white LED driver is switched off at init (CONFIG 0x70 bit 3 and LED 0x74 bit 7 cleared), never on here.
// Register map and SMUX tables from Adafruit_AS7341 (BSD, Copyright 2020 Bryan Siepert for Adafruit Industries).

#define AS7341_ADDR 0x39
#define AS7341_ATIME_VAL 29
#define AS7341_ASTEP_VAL 599

bool as7341Ready = false;
uint8_t as7341Gain = 8;   // 128x

bool asWrite(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(AS7341_ADDR);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

bool asReadBytes(uint8_t reg, uint8_t* buf, uint8_t n) {
  Wire.beginTransmission(AS7341_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) { return false; }
  if (Wire.requestFrom((uint16_t)AS7341_ADDR, n, true) != n) { return false; }
  for (uint8_t i = 0; i < n; i++) { buf[i] = Wire.read(); }
  return true;
}

int asRead(uint8_t reg) {
  uint8_t v;
  return asReadBytes(reg, &v, 1) ? v : -1;
}

bool asSetBits(uint8_t reg, uint8_t mask, bool on) {
  int v = asRead(reg);
  if (v < 0) { return false; }
  return asWrite(reg, on ? (v | mask) : (v & ~mask));
}

// SMUX routing (RAM 0x00..0x13), from Adafruit setup_F1F4_Clear_NIR / setup_F5F8_Clear_NIR.
const uint8_t SMUX_F1F4[20] = {0x30, 0x01, 0x00, 0x00, 0x00, 0x42, 0x00, 0x00, 0x50, 0x00,
                               0x00, 0x00, 0x20, 0x04, 0x00, 0x30, 0x01, 0x50, 0x00, 0x06};
const uint8_t SMUX_F5F8[20] = {0x00, 0x00, 0x00, 0x40, 0x02, 0x00, 0x10, 0x03, 0x50, 0x10,
                               0x03, 0x00, 0x00, 0x00, 0x24, 0x00, 0x00, 0x50, 0x00, 0x06};

int as7341Init() {
  int id = asRead(0x92);                        // WHOAMI
  if (id < 0) { return -1; }                    // no ACK
  if ((id & 0xFC) != (0x09 << 2)) { return -2; }
  if (!asSetBits(0x80, 0x01, true)) { return -1; }   // ENABLE.PON
  // LED off: bank 0x60-0x74 on (CFG0 bit 4), clear CONFIG.LED_SEL and LED.LED_ACT, bank off.
  bool ok = asSetBits(0xA9, 0x10, true) && asSetBits(0x70, 0x08, false) && asSetBits(0x74, 0x80, false) &&
            asSetBits(0xA9, 0x10, false);
  ok = ok && asWrite(0x81, AS7341_ATIME_VAL) && asWrite(0xCA, AS7341_ASTEP_VAL & 0xFF) &&
       asWrite(0xCB, AS7341_ASTEP_VAL >> 8) && asWrite(0xAA, as7341Gain);
  if (!ok) { return -1; }
  as7341Ready = true;
  return 0;
}

// Route one channel set through the SMUX and integrate once. Fills six counts (ADC0..ADC5).
int as7341Pass(const uint8_t* smux, uint16_t* out) {
  if (!asSetBits(0x80, 0x02, false)) { return -1; }          // SP_EN off before touching the SMUX
  if (!asWrite(0xAF, 2 << 3)) { return -1; }                  // CFG6: SMUX command = write from RAM
  for (uint8_t i = 0; i < 20; i++) { if (!asWrite(i, smux[i])) { return -1; } }
  if (!asSetBits(0x80, 0x10, true)) { return -1; }           // SMUXEN, self-clears when done
  uint32_t t0 = millis();
  while (true) {
    int en = asRead(0x80);
    if (en < 0) { return -1; }
    if (!(en & 0x10)) { break; }
    if (millis() - t0 > 200) { return -3; }                  // SMUX never finished
    delay(1);
  }
  if (!asSetBits(0x80, 0x02, true)) { return -1; }           // SP_EN: start integrating
  t0 = millis();
  while (true) {
    int st = asRead(0xA3);                                    // STATUS2.AVALID
    if (st < 0) { return -1; }
    if (st & 0x40) { break; }
    if (millis() - t0 > 1000) { return -4; }                 // no data
    delay(2);
  }
  uint8_t b[12];
  if (!asReadBytes(0x95, b, 12)) { return -1; }              // CH0..CH5, little-endian
  for (uint8_t k = 0; k < 6; k++) { out[k] = b[2 * k] | (b[2 * k + 1] << 8); }
  return 0;
}

void as7341Feedback(int gain) {
  int err = 0;
  if (!as7341Ready) { err = as7341Init(); }
  if (err == 0 && gain >= 0) {
    if (gain > 10) { gain = 10; }
    as7341Gain = gain;
    if (!asWrite(0xAA, as7341Gain)) { err = -1; }
  }
  uint16_t lo[6], hi[6];
  if (err == 0) { err = as7341Pass(SMUX_F1F4, lo); }
  if (err == 0) { err = as7341Pass(SMUX_F5F8, hi); }
  asSetBits(0x80, 0x02, false);                               // stop integrating
  if (err != 0) {
    if (err == -1) { as7341Ready = false; }                   // bus error: re-init next time
    Serial.println("{\"T\":1009,\"ok\":0,\"err\":" + String(err) + "}");
    return;
  }
  uint32_t maxc = (uint32_t)(AS7341_ATIME_VAL + 1) * (AS7341_ASTEP_VAL + 1);
  if (maxc > 65535) { maxc = 65535; }
  const char* nl[6] = {"F1", "F2", "F3", "F4", "clr", "nir"};
  const char* nh[4] = {"F5", "F6", "F7", "F8"};
  bool sat = false;
  String out = "{\"T\":1009,\"ok\":1,\"g\":" + String(as7341Gain) + ",\"ms\":" +
               String((AS7341_ATIME_VAL + 1) * (AS7341_ASTEP_VAL + 1) * 0.00278, 0) + ",\"max\":" + String(maxc);
  for (uint8_t k = 0; k < 4; k++) { out += ",\"" + String(nl[k]) + "\":" + String(lo[k]); }
  for (uint8_t k = 0; k < 4; k++) { out += ",\"" + String(nh[k]) + "\":" + String(hi[k]); }
  out += ",\"clr\":" + String(hi[4]) + ",\"nir\":" + String(hi[5]);
  for (uint8_t k = 0; k < 6; k++) { if (lo[k] >= maxc || hi[k] >= maxc) { sat = true; } }
  out += ",\"sat\":" + String(sat ? 1 : 0) + "}";
  Serial.println(out);
}
