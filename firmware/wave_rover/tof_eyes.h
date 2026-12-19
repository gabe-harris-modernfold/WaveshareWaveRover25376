// SEN0628 8x8 ToF and JD RGB Eyes on the ESP32 I2C bus (P1 header). Project addition, see CHANGES.md.
//
// ToF:   {"T":146}            -> {"T":1007,"ok":1,"d":[64 values, row-major Y0..Y7 x X0..X7]}
//        First call sets 8x8 mode, which blocks about 5 s inside the module. The motors are stopped before any
//        ToF transaction, because loop() (and so the heartbeat) does not run while it waits.
//        Protocol from DFRobot_MatrixLidar (MIT, DFRobot 2024): send 55 <nH> <nL> <cmd> <args>, n = args + 1;
//        poll 1 byte until 0x53 (ok) or 0x63 (fail), then cmd echo, lenL, lenH, payload (reads of <= 32 bytes).
// Eyes:  {"T":147,"e":n}      -> {"T":1008,"e":n}   draw emote n (0 off, 1 happy, 2 sad, 3 angry, 4 surprised, 5 calm)
//        {"T":148,"i":0..17,"r":0..7,"g":0..7,"b":0..7}  one LED, for mapping the pixels
//        Only LED indexes 0..17 are ever written: index 30 would change the eyes' I2C address in non-volatile memory.

#define TOF_ADDR   0x30
#define EYES_ADDR  0x50
#define TOF_TIMEOUT_MS 1500        // per reply (library: 8000)
#define TOF_MODE_TIMEOUT_MS 8000   // set-mode reply

bool tofModeSet = false;

void stopMotorsForBlockingIO() {
  setGoalSpeed(0, 0);
  heartbeatStopFlag = true;
}

// Send one command packet. Returns true if the module ACKs.
bool tofSend(uint8_t cmd, const uint8_t* args, uint8_t nargs) {
  uint16_t n = nargs + 1;
  Wire.beginTransmission(TOF_ADDR);
  Wire.write(0x55);
  Wire.write((uint8_t)(n >> 8));
  Wire.write((uint8_t)(n & 0xFF));
  Wire.write(cmd);
  for (uint8_t i = 0; i < nargs; i++) { Wire.write(args[i]); }
  return Wire.endTransmission() == 0;
}

// Read n bytes in chunks of <= 32. Missing bytes read as 0xFF, like the library.
void tofRead(uint8_t* buf, uint16_t n) {
  uint16_t got = 0;
  while (got < n) {
    uint8_t chunk = (n - got) > 32 ? 32 : (n - got);
    Wire.requestFrom((uint16_t)TOF_ADDR, (uint8_t)chunk, true);
    for (uint8_t i = 0; i < chunk; i++) {
      int b = Wire.available() ? Wire.read() : -1;
      buf[got++] = (b < 0) ? 0xFF : (uint8_t)b;
    }
  }
}

// Wait for the reply to cmd. Returns payload length (>= 0) on success, or a negative error:
// -1 timeout, -2 failed status (error code in payload[0]), -3 wrong cmd echo, -4 too long.
int tofReceive(uint8_t cmd, uint8_t* payload, uint16_t maxLen, uint32_t timeoutMs) {
  uint32_t t0 = millis();
  uint8_t status = 0xFF;
  while (millis() - t0 < timeoutMs) {
    tofRead(&status, 1);
    if (status == 0x53 || status == 0x63) { break; }
    delay(17);
  }
  if (status != 0x53 && status != 0x63) { return -1; }
  uint8_t hdr[3];
  tofRead(hdr, 3);
  if (hdr[0] != cmd) { return -3; }
  uint16_t len = hdr[1] | (hdr[2] << 8);
  if (len > maxLen) { return -4; }
  if (len > 0) { tofRead(payload, len); }
  return status == 0x53 ? (int)len : -2;
}

// Set 8x8 ranging. Returns 0 on success, else the negative error from tofReceive (-5 no ACK).
int tofSetMode8x8() {
  const uint8_t args[4] = {0, 0, 0, 8};
  if (!tofSend(1, args, 4)) { return -5; }
  uint8_t p[8];
  int r = tofReceive(1, p, sizeof(p), TOF_MODE_TIMEOUT_MS);
  if (r < 0) { return r; }
  delay(5000);   // the library waits 5 s after a successful mode change
  tofModeSet = true;
  return 0;
}

void tofFrameFeedback() {
  stopMotorsForBlockingIO();
  int err = 0;
  if (!tofModeSet) { err = tofSetMode8x8(); }
  uint8_t p[128];
  int len = -6;
  if (err == 0) {
    if (!tofSend(2, NULL, 0)) { err = -5; }
    else {
      len = tofReceive(2, p, sizeof(p), TOF_TIMEOUT_MS);
      if (len != 128) { err = (len < 0) ? len : -7; }   // -7: wrong length
    }
  }
  if (err != 0) {
    Serial.println("{\"T\":1007,\"ok\":0,\"err\":" + String(err) + "}");
    return;
  }
  String out = "{\"T\":1007,\"ok\":1,\"d\":[";
  for (int k = 0; k < 64; k++) {
    uint16_t v = p[2 * k] | (p[2 * k + 1] << 8);
    if (k) { out += ","; }
    out += String(v);
  }
  out += "]}";
  Serial.println(out);
}

// ---- JD RGB Eyes: per-LED write is two bytes, (index << 3) | r, then (g << 4) | b; levels 0..7.
bool eyesLed(uint8_t idx, uint8_t r, uint8_t g, uint8_t b) {
  if (idx > 17) { return false; }   // never index 30 (address change) or anything else above the 18 LEDs
  Wire.beginTransmission(EYES_ADDR);
  Wire.write((uint8_t)((idx << 3) | (r & 7)));
  Wire.write((uint8_t)(((g & 7) << 4) | (b & 7)));
  return Wire.endTransmission() == 0;
}

// Emotes as 3x3 masks for the left eye (bit = row * 3 + col, row 0 at the top), mirrored for the right eye.
// Assumed layout: LEDs 0..8 left eye, 9..17 right eye, row-major. Not yet checked on the unit.
struct Emote { uint16_t mask; uint8_t r, g, b; };
const Emote EMOTES[] = {
  {0b000000000, 0, 0, 0},   // 0 off
  {0b000101010, 7, 5, 0},   // 1 happy: ^ arch (top middle, middle left and right), warm yellow
  {0b111010000, 0, 1, 7},   // 2 sad: bottom row + centre, blue
  {0b100010001, 7, 0, 0},   // 3 angry: diagonal brows slanting to the centre, red
  {0b111101111, 7, 7, 7},   // 4 surprised: ring, white
  {0b111111111, 0, 4, 4},   // 5 calm: full, soft cyan
};
const uint8_t EMOTE_COUNT = sizeof(EMOTES) / sizeof(EMOTES[0]);

void eyesEmote(int e) {
  if (e < 0 || e >= EMOTE_COUNT) {
    Serial.println("{\"T\":1008,\"ok\":0,\"err\":\"emote 0.." + String(EMOTE_COUNT - 1) + "\"}");
    return;
  }
  const Emote& m = EMOTES[e];
  int fails = 0;
  for (uint8_t row = 0; row < 3; row++) {
    for (uint8_t col = 0; col < 3; col++) {
      bool on = m.mask & (1 << (row * 3 + col));
      uint8_t r = on ? m.r : 0, g = on ? m.g : 0, b = on ? m.b : 0;
      if (!eyesLed(row * 3 + col, r, g, b)) { fails++; }             // left eye
      if (!eyesLed(9 + row * 3 + (2 - col), r, g, b)) { fails++; }   // right eye, mirrored
    }
  }
  Serial.println("{\"T\":1008,\"ok\":" + String(fails == 0 ? 1 : 0) + ",\"e\":" + String(e) +
                 ",\"nack\":" + String(fails) + "}");
}

void eyesSingleLed(int i, int r, int g, int b) {
  bool ok = (i >= 0 && i <= 17) && eyesLed((uint8_t)i, (uint8_t)r, (uint8_t)g, (uint8_t)b);
  Serial.println("{\"T\":1008,\"ok\":" + String(ok ? 1 : 0) + ",\"i\":" + String(i) + "}");
}
