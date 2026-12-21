// AS7341 11-channel spectral sensor on the ESP32 I2C bus (P1 header), 0x39. Project addition, see CHANGES.md.
//
// Command: {"T":149}          one reading at the current gain
//          {"T":149,"g":n}    set gain first: n = 0..10 -> 0.5x 1x 2x 4x 8x 16x 32x 64x 128x 256x 512x
//          {"T":149,"led":mA} light the board's white LEDs for this reading (4..20 mA, even), off again after.
//                             The reply then carries "led":mA.
// Reply:   {"T":1009,"ok":1,"g":8,"ms":50,"max":18000,"F1":..,"F2":..,...,"F8":..,"clr":..,"nir":..,"sat":0}
//          F1 415, F2 445, F3 480, F4 515, F5 555, F6 590, F7 630, F8 680 nm; raw ADC counts.
//          "sat":1 if any channel hit "max" (lower the gain).
// Integration: ATIME 29, ASTEP 599 -> (29+1)*(599+1)*2.78 us = 50 ms per pass, two passes (F1-F4, then F5-F8).
// Background reads: as7341Step() (used by sensor_poll.h) runs the same two passes without blocking.
// White LEDs: the chip's LDR current sink. Off at init (CONFIG 0x70 bit 3 and LED 0x74 bit 7 cleared). asLedSet()
// lights them: for a "led" reading, and for the emote light flashes (eyes_emote_ctrl.h). Readings without "led"
// are always taken with the LEDs off: a flash switches off for a T:149 and the poller waits for a flash to end.
// Register map and SMUX tables from Adafruit_AS7341 (BSD, Copyright 2020 Bryan Siepert for Adafruit Industries).

#define AS7341_ADDR 0x39
#define AS7341_ATIME_VAL 29
#define AS7341_ASTEP_VAL 599

#define AS_LED_MAX_MA 20  // project limit until the board's LED wiring and the 3.3 V rail are measured (sensors README)

bool as7341Ready = false;
uint8_t as7341Gain = 8;   // 128x
uint8_t asCfg0 = 0;       // CFG0 (0xA9) with the register-bank bit clear, read at init
uint8_t asLedMa = 0;      // LED current last written: 0 = off, 0xFF = not known (a write failed)
bool asLedArmed = false;  // CONFIG.LED_SEL set since the last init
bool asLedBusy = false;   // a light pattern is playing: the poller does not start a reading (sensor_poll.h)
bool asOff = false;       // switched off with {"T":156,"as":0} (sensor_sleep.h): PON clear, LEDs off, not read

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
  int cfg0 = asRead(0xA9);
  if (cfg0 < 0) { return -1; }
  asCfg0 = cfg0 & ~0x10;
  bool ok = asWrite(0xA9, asCfg0 | 0x10) && asSetBits(0x70, 0x08, false) && asSetBits(0x74, 0x80, false);
  ok = asWrite(0xA9, asCfg0) && ok;                  // the bank goes back whatever happened
  asLedArmed = false; asLedMa = ok ? 0 : 0xFF;
  ok = ok && asWrite(0x81, AS7341_ATIME_VAL) && asWrite(0xCA, AS7341_ASTEP_VAL & 0xFF) &&
       asWrite(0xCB, AS7341_ASTEP_VAL >> 8) && asWrite(0xAA, as7341Gain);
  if (!ok) { return -1; }
  as7341Ready = true;
  return 0;
}

// White LEDs: mA 0 = off, else 4..AS_LED_MAX_MA (the chip steps in 2 mA: LED register 0x74 bit 7 = on, bits 6:0 =
// (mA - 4) / 2; CONFIG 0x70 bit 3 hands the LDR pin to that register. Both sit in the 0x60-0x74 bank, behind CFG0
// bit 4. Datasheet register tables, hardware/datasheets/AS7341_amsOSRAM.pdf). Three short writes, about 1 ms.
bool asLedSet(uint8_t mA) {
  if (mA > AS_LED_MAX_MA) { mA = AS_LED_MAX_MA; }
  if (mA && mA < 4) { mA = 4; }
  if (asOff) { return mA == 0; }                   // switched off: the LEDs are already off, and stay off
  if (!as7341Ready && as7341Init() != 0) { asLedMa = 0xFF; return false; }
  bool ok = asWrite(0xA9, asCfg0 | 0x10);
  if (ok && mA && !asLedArmed) { ok = asSetBits(0x70, 0x08, true); asLedArmed = ok; }
  ok = ok && asWrite(0x74, mA ? (0x80 | ((mA - 4) / 2)) : 0x00);
  bool back = asWrite(0xA9, asCfg0);                 // the bank goes back whatever happened
  if (!back) { as7341Ready = false; }                // registers 0x80 and up may be out of reach: start over next time
  asLedMa = (ok && back) ? mA : 0xFF;
  return ok && back;
}

// One pass = route a channel set through the SMUX, then integrate once and read six counts (ADC0..ADC5).
// Split into steps so the poller (sensor_poll.h) can run a pass without blocking; as7341Pass() runs them in a row.
int asStartSmux(const uint8_t* smux) {
  if (!asSetBits(0x80, 0x02, false)) { return -1; }          // SP_EN off before touching the SMUX
  if (!asWrite(0xAF, 2 << 3)) { return -1; }                  // CFG6: SMUX command = write from RAM
  for (uint8_t i = 0; i < 20; i++) { if (!asWrite(i, smux[i])) { return -1; } }
  if (!asSetBits(0x80, 0x10, true)) { return -1; }           // SMUXEN, self-clears when done
  return 0;
}

int asSmuxDone() {                                            // 1 done, 0 not yet, -1 bus error
  int en = asRead(0x80);
  if (en < 0) { return -1; }
  return (en & 0x10) ? 0 : 1;
}

int asStartIntegration() { return asSetBits(0x80, 0x02, true) ? 0 : -1; }   // SP_EN

int asDataReady() {                                           // STATUS2.AVALID: 1 ready, 0 not yet, -1 bus error
  int st = asRead(0xA3);
  if (st < 0) { return -1; }
  return (st & 0x40) ? 1 : 0;
}

int asReadCounts(uint16_t* out) {
  uint8_t b[12];
  if (!asReadBytes(0x95, b, 12)) { return -1; }              // CH0..CH5, little-endian
  for (uint8_t k = 0; k < 6; k++) { out[k] = b[2 * k] | (b[2 * k + 1] << 8); }
  return 0;
}

int as7341Pass(const uint8_t* smux, uint16_t* out) {
  if (asStartSmux(smux) != 0) { return -1; }
  uint32_t t0 = millis();
  while (true) {
    int d = asSmuxDone();
    if (d < 0) { return -1; }
    if (d) { break; }
    if (millis() - t0 > 200) { return -3; }                  // SMUX never finished
    delay(1);
  }
  if (asStartIntegration() != 0) { return -1; }
  t0 = millis();
  while (true) {
    int r = asDataReady();
    if (r < 0) { return -1; }
    if (r) { break; }
    if (millis() - t0 > 1000) { return -4; }                 // no data
    delay(2);
  }
  return asReadCounts(out);
}

// Latest reading (from either the command or the poller): asLo = F1..F4, clear, NIR from pass 1; asHi = F5..F8,
// clear, NIR from pass 2. The clear and NIR reported are pass 2's, as before.
uint16_t asLo[6], asHi[6];
uint8_t asGainUsed = 8;

void as7341Fill(JsonObject o) {
  uint32_t maxc = (uint32_t)(AS7341_ATIME_VAL + 1) * (AS7341_ASTEP_VAL + 1);
  if (maxc > 65535) { maxc = 65535; }
  const char* nl[4] = {"F1", "F2", "F3", "F4"};
  const char* nh[4] = {"F5", "F6", "F7", "F8"};
  o["g"] = asGainUsed;
  o["ms"] = (int)((AS7341_ATIME_VAL + 1) * (AS7341_ASTEP_VAL + 1) * 0.00278 + 0.5);
  o["max"] = maxc;
  for (uint8_t k = 0; k < 4; k++) { o[nl[k]] = asLo[k]; }
  for (uint8_t k = 0; k < 4; k++) { o[nh[k]] = asHi[k]; }
  o["clr"] = asHi[4];
  o["nir"] = asHi[5];
  bool sat = false;
  for (uint8_t k = 0; k < 6; k++) { if (asLo[k] >= maxc || asHi[k] >= maxc) { sat = true; } }
  o["sat"] = sat ? 1 : 0;
}

// ---- Non-blocking stepper for the poller. Returns 1 when a new reading is in asLo/asHi, 0 busy or idle,
// negative error as in as7341Pass (-2 wrong chip ID from init).
enum { AS_IDLE, AS_SMUX1, AS_INT1, AS_SMUX2, AS_INT2 };
uint8_t asState = AS_IDLE;
uint32_t asT0 = 0, asLastPoll = 0;
uint16_t asLoStage[6];                                        // pass 1 counts until pass 2 is in

int as7341Fail(int err) {
  asSetBits(0x80, 0x02, false);
  asState = AS_IDLE;
  if (err == -1) { as7341Ready = false; }                     // bus error: re-init next time
  return err;
}

int as7341Step(bool due) {
  uint32_t now = millis();
  int r;
  switch (asState) {
  case AS_IDLE:
    if (!due) { return 0; }
    if (!as7341Ready) { r = as7341Init(); if (r != 0) { return r; } }
    if (asStartSmux(SMUX_F1F4) != 0) { return as7341Fail(-1); }
    asState = AS_SMUX1; asT0 = asLastPoll = now;
    return 0;
  case AS_SMUX1:
  case AS_SMUX2:
    r = asSmuxDone();
    if (r < 0) { return as7341Fail(-1); }
    if (!r) { return (now - asT0 > 200) ? as7341Fail(-3) : 0; }
    if (asStartIntegration() != 0) { return as7341Fail(-1); }
    asState = (asState == AS_SMUX1) ? AS_INT1 : AS_INT2; asT0 = asLastPoll = now;
    return 0;
  default:   // AS_INT1 / AS_INT2: 50 ms integration, check every 5 ms
    if (now - asLastPoll < 5) { return 0; }
    asLastPoll = now;
    r = asDataReady();
    if (r < 0) { return as7341Fail(-1); }
    if (!r) { return (now - asT0 > 1000) ? as7341Fail(-4) : 0; }
    if (asState == AS_INT1) {
      if (asReadCounts(asLoStage) != 0) { return as7341Fail(-1); }
      if (asStartSmux(SMUX_F5F8) != 0) { return as7341Fail(-1); }
      asState = AS_SMUX2; asT0 = asLastPoll = now;
      return 0;
    }
    if (asReadCounts(asHi) != 0) { return as7341Fail(-1); }
    memcpy(asLo, asLoStage, sizeof(asLo));
    asSetBits(0x80, 0x02, false);                             // stop integrating
    asGainUsed = as7341Gain;
    asState = AS_IDLE;
    return 1;
  }
}

// Abandon a poller pass in flight, so a blocking command starts from a clean state.
void as7341Quiesce() {
  if (asState != AS_IDLE) { asSetBits(0x80, 0x02, false); asState = AS_IDLE; }
}

void as7341Feedback(int gain, int led) {
  if (asOff) { projReply("{\"T\":1009,\"ok\":0,\"err\":-7}"); return; }    // switched off (T:156)
  as7341Quiesce();
  int err = 0;
  if (!as7341Ready) { err = as7341Init(); }
  if (err == 0 && asLedMa && led <= 0) { asLedSet(0); }       // a light flash is on: read in the dark
  if (err == 0 && led > 0 && !asLedSet(led)) { err = -1; }
  uint8_t lit = (err == 0 && led > 0) ? asLedMa : 0;
  if (err == 0 && gain >= 0) {
    if (gain > 10) { gain = 10; }
    as7341Gain = gain;
    if (!asWrite(0xAA, as7341Gain)) { err = -1; }
  }
  uint16_t lo[6], hi[6];
  if (err == 0) { err = as7341Pass(SMUX_F1F4, lo); }
  if (err == 0) { err = as7341Pass(SMUX_F5F8, hi); }
  asSetBits(0x80, 0x02, false);                               // stop integrating
  if (led > 0) { asLedSet(0); }
  if (err != 0) {
    if (err == -1) { as7341Ready = false; }                   // bus error: re-init next time
    projReply("{\"T\":1009,\"ok\":0,\"err\":" + String(err) + "}");
    return;
  }
  memcpy(asLo, lo, sizeof(lo));
  memcpy(asHi, hi, sizeof(hi));
  asGainUsed = as7341Gain;
  JsonDocument doc;
  doc["T"] = 1009;
  doc["ok"] = 1;
  as7341Fill(doc.as<JsonObject>());
  if (lit) { doc["led"] = lit; }
  projReply(doc);
}
