// SEN0628 8x8 ToF and JD RGB Eyes on the ESP32 I2C bus (P1 header). Project addition, see CHANGES.md.
//
// ToF:   {"T":146}            -> {"T":1007,"ok":1,"d":[64 values, row-major Y0..Y7 x X0..X7]}
//        First call after an ESP32 boot asks for a frame: if the module is still in 8x8 mode (it keeps its mode
//        while powered, so after an ESP32 reset or reflash it usually is) that frame is used straight away. Only
//        if it is not (wrong length, failed status or timeout) is 8x8 mode set, which takes about 3.8 s in the
//        module plus the library's 5 s settle. The motors are stopped before any
//        blocking ToF transaction, because loop() (and so the heartbeat) does not run while it waits.
//        The background poller (sensor_poll.h) uses tofStep() instead, which never blocks.
//        Protocol from DFRobot_MatrixLidar (MIT, DFRobot 2024): send 55 <nH> <nL> <cmd> <args>, n = args + 1;
//        poll 1 byte until 0x53 (ok) or 0x63 (fail), then cmd echo, lenL, lenH, payload (reads of <= 32 bytes).
// Eyes:  {"T":147,"e":n}      -> {"T":1008,"e":n}   draw emote n (0 off, 1 happy, 2 sad, 3 angry, 4 surprised, 5 calm)
//        {"T":148,"i":0..17,"r":0..7,"g":0..7,"b":0..7}  one LED, for mapping the pixels
//        {"T":153,"p":"<frame>"}                          custom frame from the client, drawn now
//        {"T":153,"a":["<frame>",...],"ms":120,"n":0}     custom animation: up to 8 frames, ms per frame (>= 20),
//                                                         n loops (0 = repeat until the next eyes command); the last
//                                                         frame stays on after the final loop. "f":1 rewrites every
//                                                         LED (otherwise only LEDs that change are written).
//        A frame is a string of octal digits, three per LED in r g b order, each 0..7:
//          27 digits = 9 LEDs of the left eye (row-major, top-left first), mirrored onto the right eye;
//          54 digits = all 18 LEDs in index order (0..8 left eye, 9..17 right eye, each row-major).
//        Only LED indexes 0..17 are ever written: index 30 would change the eyes' I2C address in non-volatile memory.
//        These three commands draw exactly what they are told, so each one switches the emote engine off
//        (eyes_emote_ctrl.h, {"T":154}); {"T":154,"on":1} or {"T":154,"auto":1} hands the eyes back to it.

#define TOF_ADDR   0x30
#define EYES_ADDR  0x50
#define TOF_TIMEOUT_MS 1500        // per reply (library: 8000)
#define TOF_MODE_TIMEOUT_MS 8000   // set-mode reply
#define TOF_SETTLE_MS 5000         // the library waits 5 s after a successful mode change

bool tofModeSet = false;
bool tofProbed = false;            // the first-frame check (is the module already in 8x8?) has run since boot
uint16_t tofD[64];                 // latest frame (from either the command or the poller)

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

// After a status byte of 0x53/0x63: read cmd echo, length and payload. Returns the payload length (>= 0) on success,
// or -2 failed status (error code in payload[0]), -3 wrong cmd echo, -4 too long.
int tofReadReply(uint8_t cmd, uint8_t status, uint8_t* payload, uint16_t maxLen) {
  uint8_t hdr[3];
  tofRead(hdr, 3);
  if (hdr[0] != cmd) { return -3; }
  uint16_t len = hdr[1] | (hdr[2] << 8);
  if (len > maxLen) { return -4; }
  if (len > 0) { tofRead(payload, len); }
  return status == 0x53 ? (int)len : -2;
}

// Wait for the reply to cmd. Same returns as tofReadReply, plus -1 timeout.
int tofReceive(uint8_t cmd, uint8_t* payload, uint16_t maxLen, uint32_t timeoutMs) {
  uint32_t t0 = millis();
  uint8_t status = 0xFF;
  while (millis() - t0 < timeoutMs) {
    tofRead(&status, 1);
    if (status == 0x53 || status == 0x63) { break; }
    delay(17);
  }
  if (status != 0x53 && status != 0x63) { return -1; }
  return tofReadReply(cmd, status, payload, maxLen);
}

void tofStoreFrame(const uint8_t* p) {
  for (int k = 0; k < 64; k++) { tofD[k] = p[2 * k] | (p[2 * k + 1] << 8); }
}

// ---- Non-blocking ToF stepper for the poller. Call often; each call does at most one short transaction.
// Returns 1 when a new frame is in tofD, 0 while busy or idle, or a negative error as above (-5 no ACK,
// -7 wrong frame length). Error -7 clears tofModeSet so the next cycle sets 8x8 mode again.
enum { TOF_IDLE, TOF_MODE_WAIT, TOF_SETTLE, TOF_FRAME_WAIT };
uint8_t tofState = TOF_IDLE;
uint32_t tofT0 = 0, tofLastPoll = 0;
bool tofProbing = false;           // the frame in flight is the first-frame check: a bad reply is not an error

int tofStep(bool due) {
  uint32_t now = millis();
  switch (tofState) {
  case TOF_IDLE: {
    if (!due) { return 0; }
    if (!tofModeSet && !tofProbed) {   // already in 8x8 from before this boot? ask for a frame and see
      tofProbed = tofProbing = true;
      if (!tofSend(2, NULL, 0)) { tofProbing = false; return -5; }
      tofState = TOF_FRAME_WAIT;
    } else if (!tofModeSet) {
      const uint8_t args[4] = {0, 0, 0, 8};
      if (!tofSend(1, args, 4)) { return -5; }
      tofState = TOF_MODE_WAIT;
    } else {
      if (!tofSend(2, NULL, 0)) { return -5; }
      tofState = TOF_FRAME_WAIT;
    }
    tofT0 = tofLastPoll = now;
    return 0;
  }
  case TOF_SETTLE:
    if (now - tofT0 >= TOF_SETTLE_MS) { tofModeSet = true; tofState = TOF_IDLE; }
    return 0;
  default: {   // TOF_MODE_WAIT or TOF_FRAME_WAIT: poll the status byte every 17 ms, like the library
    if (now - tofLastPoll < 17) { return 0; }
    tofLastPoll = now;
    bool modeWait = (tofState == TOF_MODE_WAIT);
    uint8_t status;
    tofRead(&status, 1);
    if (status != 0x53 && status != 0x63) {
      if (now - tofT0 > (modeWait ? TOF_MODE_TIMEOUT_MS : TOF_TIMEOUT_MS)) {
        tofState = TOF_IDLE;
        if (tofProbing) { tofProbing = false; return 0; }   // no frame: set the mode on the next cycle
        return -1;
      }
      return 0;
    }
    uint8_t p[128];
    int len = tofReadReply(modeWait ? 1 : 2, status, p, sizeof(p));
    if (modeWait) {
      if (len < 0) { tofState = TOF_IDLE; return len; }
      tofState = TOF_SETTLE;
      tofT0 = millis();
      return 0;
    }
    tofState = TOF_IDLE;
    if (tofProbing) {                  // first-frame check: 128 bytes means 8x8 is already on
      tofProbing = false;
      if (len != 128) { return 0; }    // not in 8x8 (or not ready): set the mode on the next cycle
      tofModeSet = true;
      tofStoreFrame(p);
      return 1;
    }
    if (len < 0) { return len; }
    if (len != 128) { tofModeSet = false; return -7; }
    tofStoreFrame(p);
    return 1;
  }
  }
}

// Finish whatever the poller has in flight, so a blocking command starts from a clean state.
void tofQuiesce() {
  if (tofState == TOF_MODE_WAIT || tofState == TOF_FRAME_WAIT) {
    bool modeWait = (tofState == TOF_MODE_WAIT);
    uint8_t p[128];
    int r = tofReceive(modeWait ? 1 : 2, p, sizeof(p), modeWait ? TOF_MODE_TIMEOUT_MS : TOF_TIMEOUT_MS);
    tofState = TOF_IDLE;
    if (modeWait && r >= 0) { tofState = TOF_SETTLE; tofT0 = millis(); }
    if (!modeWait && tofProbing && r == 128) { tofModeSet = true; tofStoreFrame(p); }
    tofProbing = false;
  }
  if (tofState == TOF_SETTLE) {
    uint32_t el = millis() - tofT0;
    if (el < TOF_SETTLE_MS) { delay(TOF_SETTLE_MS - el); }
    tofModeSet = true;
    tofState = TOF_IDLE;
  }
}

// Set 8x8 ranging. Returns 0 on success, else the negative error from tofReceive (-5 no ACK).
int tofSetMode8x8() {
  const uint8_t args[4] = {0, 0, 0, 8};
  if (!tofSend(1, args, 4)) { return -5; }
  uint8_t p[8];
  int r = tofReceive(1, p, sizeof(p), TOF_MODE_TIMEOUT_MS);
  if (r < 0) { return r; }
  delay(TOF_SETTLE_MS);
  tofModeSet = true;
  return 0;
}

void tofFill(JsonObject o) {
  JsonArray d = o["d"].to<JsonArray>();
  for (int k = 0; k < 64; k++) { d.add(tofD[k]); }
}

void tofFrameFeedback() {
  stopMotorsForBlockingIO();
  tofQuiesce();
  int err = 0;
  uint8_t p[128];
  int len = -6;
  if (!tofModeSet && !tofProbed) {   // already in 8x8 from before this boot? ask for a frame and see
    tofProbed = true;
    if (tofSend(2, NULL, 0)) {
      len = tofReceive(2, p, sizeof(p), TOF_TIMEOUT_MS);
      if (len == 128) { tofModeSet = true; }
    }
  }
  if (!tofModeSet) { err = tofSetMode8x8(); len = -6; }
  if (err == 0 && len != 128) {
    if (!tofSend(2, NULL, 0)) { err = -5; }
    else {
      len = tofReceive(2, p, sizeof(p), TOF_TIMEOUT_MS);
      if (len != 128) { err = (len < 0) ? len : -7; }   // -7: wrong length
    }
  }
  if (err != 0) {
    projReply("{\"T\":1007,\"ok\":0,\"err\":" + String(err) + "}");
    return;
  }
  tofStoreFrame(p);
  String out = "{\"T\":1007,\"ok\":1,\"d\":[";
  for (int k = 0; k < 64; k++) {
    if (k) { out += ","; }
    out += String(tofD[k]);
  }
  out += "]}";
  projReply(out);
}

// ---- JD RGB Eyes: per-LED write is two bytes, (index << 3) | r, then (g << 4) | b; levels 0..7.
// eyesShown caches what each LED was last set to (9-bit r<<6 | g<<3 | b, 0xFFFF = unknown), so frames only
// rewrite the LEDs that change.
uint16_t eyesShown[18] = {0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF,
                          0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF};

bool eyesEngineOn = true;   // the emote engine (eyes_emote_ctrl.h) draws the eyes; the raw commands below clear it

bool eyesLed(uint8_t idx, uint8_t r, uint8_t g, uint8_t b) {
  if (idx > 17) { return false; }   // never index 30 (address change) or anything else above the 18 LEDs
  r &= 7; g &= 7; b &= 7;
  Wire.beginTransmission(EYES_ADDR);
  Wire.write((uint8_t)((idx << 3) | r));
  Wire.write((uint8_t)((g << 4) | b));
  bool ok = Wire.endTransmission() == 0;
  eyesShown[idx] = ok ? ((r << 6) | (g << 3) | b) : 0xFFFF;
  return ok;
}

// Draw 18 packed colours, writing only LEDs that differ from eyesShown (all of them if force).
// Returns the NACK count; *written gets the number of LEDs written.
int eyesDrawFrame(const uint16_t* px, bool force, int* written) {
  int fails = 0, w = 0;
  for (uint8_t i = 0; i < 18; i++) {
    if (!force && eyesShown[i] == px[i]) { continue; }
    w++;
    if (!eyesLed(i, (px[i] >> 6) & 7, (px[i] >> 3) & 7, px[i] & 7)) { fails++; }
  }
  if (written) { *written = w; }
  return fails;
}

// ---- Custom animation, played from loop() by eyesAnimTick().
#define EYES_MAX_FRAMES 8
uint16_t eyesAnim[EYES_MAX_FRAMES][18];
uint8_t eyesAnimN = 0, eyesAnimIdx = 0;
uint16_t eyesAnimMs = 100, eyesAnimLoops = 0, eyesAnimLoopsDone = 0;
uint32_t eyesAnimNext = 0;
bool eyesAnimOn = false;

void eyesAnimStop() { eyesAnimOn = false; }

void eyesAnimTick() {
  if (!eyesAnimOn || (int32_t)(millis() - eyesAnimNext) < 0) { return; }
  eyesDrawFrame(eyesAnim[eyesAnimIdx], false, NULL);
  eyesAnimNext += eyesAnimMs;
  if ((int32_t)(millis() - eyesAnimNext) > 0) { eyesAnimNext = millis() + eyesAnimMs; }   // fell behind: no burst
  if (++eyesAnimIdx >= eyesAnimN) {
    eyesAnimIdx = 0;
    if (eyesAnimLoops && ++eyesAnimLoopsDone >= eyesAnimLoops) { eyesAnimOn = false; }
  }
}

// Parse one frame string (see the header). Returns 0, or -1 wrong length, -2 a character other than 0..7.
int eyesParseFrame(const char* s, uint16_t* px) {
  if (!s) { return -1; }
  size_t len = strlen(s);
  if (len != 27 && len != 54) { return -1; }
  for (size_t k = 0; k < len; k++) { if (s[k] < '0' || s[k] > '7') { return -2; } }
  for (uint8_t i = 0; i < len / 3; i++) {
    uint16_t c = ((s[3 * i] - '0') << 6) | ((s[3 * i + 1] - '0') << 3) | (s[3 * i + 2] - '0');
    if (len == 54) { px[i] = c; }
    else {
      uint8_t row = i / 3, col = i % 3;
      px[i] = c;                              // left eye
      px[9 + row * 3 + (2 - col)] = c;        // right eye, mirrored like the built-in emotes
    }
  }
  return 0;
}

void eyesReplyError(const char* msg) {
  projReply("{\"T\":1008,\"ok\":0,\"err\":\"" + String(msg) + "\"}");
}

void eyesCustom(JsonDocument& cmd) {
  bool force = (cmd["f"] | 0) != 0;
  if (cmd["p"].is<const char*>()) {
    uint16_t px[18];
    int r = eyesParseFrame(cmd["p"], px);
    if (r == -1) { eyesReplyError("p: 27 or 54 digits"); return; }
    if (r == -2) { eyesReplyError("p: digits 0..7 only"); return; }
    eyesEngineOn = false;
    eyesAnimStop();
    int w = 0;
    int fails = eyesDrawFrame(px, force, &w);
    projReply("{\"T\":1008,\"ok\":" + String(fails == 0 ? 1 : 0) + ",\"w\":" + String(w) +
                   ",\"nack\":" + String(fails) + "}");
    return;
  }
  if (cmd["a"].is<JsonArray>()) {
    JsonArray a = cmd["a"];
    size_t n = a.size();
    if (n < 1 || n > EYES_MAX_FRAMES) { eyesReplyError("a: 1..8 frames"); return; }
    int ms = cmd["ms"] | 100;
    if (ms < 20 || ms > 10000) { eyesReplyError("ms: 20..10000"); return; }
    int loops = cmd["n"] | 0;
    if (loops < 0 || loops > 10000) { eyesReplyError("n: 0..10000"); return; }
    uint16_t frames[EYES_MAX_FRAMES][18];
    for (size_t k = 0; k < n; k++) {
      int r = eyesParseFrame(a[k].as<const char*>(), frames[k]);
      if (r != 0) { eyesReplyError(r == -1 ? "a: each frame 27 or 54 digits" : "a: digits 0..7 only"); return; }
    }
    eyesEngineOn = false;
    memcpy(eyesAnim, frames, sizeof(frames));
    eyesAnimN = n;
    eyesAnimIdx = 0;
    eyesAnimMs = ms;
    eyesAnimLoops = loops;
    eyesAnimLoopsDone = 0;
    if (force) { for (uint8_t i = 0; i < 18; i++) { eyesShown[i] = 0xFFFF; } }
    eyesAnimNext = millis();
    eyesAnimOn = true;
    eyesAnimTick();                           // first frame now
    projReply("{\"T\":1008,\"ok\":1,\"frames\":" + String(n) + ",\"ms\":" + String(ms) +
                   ",\"n\":" + String(loops) + "}");
    return;
  }
  eyesReplyError("need p or a");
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
    projReply("{\"T\":1008,\"ok\":0,\"err\":\"emote 0.." + String(EMOTE_COUNT - 1) + "\"}");
    return;
  }
  eyesEngineOn = false;
  eyesAnimStop();
  const Emote& m = EMOTES[e];
  uint16_t c = (m.r << 6) | (m.g << 3) | m.b;
  uint16_t px[18];
  for (uint8_t row = 0; row < 3; row++) {
    for (uint8_t col = 0; col < 3; col++) {
      uint16_t v = (m.mask & (1 << (row * 3 + col))) ? c : 0;
      px[row * 3 + col] = v;                  // left eye
      px[9 + row * 3 + (2 - col)] = v;        // right eye, mirrored
    }
  }
  int fails = eyesDrawFrame(px, true, NULL);  // emotes always rewrite every LED, as before
  projReply("{\"T\":1008,\"ok\":" + String(fails == 0 ? 1 : 0) + ",\"e\":" + String(e) +
                 ",\"nack\":" + String(fails) + "}");
}

void eyesSingleLed(int i, int r, int g, int b) {
  eyesEngineOn = false;
  eyesAnimStop();
  bool ok = (i >= 0 && i <= 17) && eyesLed((uint8_t)i, (uint8_t)r, (uint8_t)g, (uint8_t)b);
  projReply("{\"T\":1008,\"ok\":" + String(ok ? 1 : 0) + ",\"i\":" + String(i) + "}");
}
