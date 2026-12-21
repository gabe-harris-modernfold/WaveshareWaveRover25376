// DFRobot DFR0760 Gravity speech synthesis module on P1 (I2C mode, 0x40). Project addition, see CHANGES.md.
// Command:  {"T":159,"say":"text"}   queue English text (appended to anything still queued; ASCII only, other
//                                    bytes become spaces). One command carries about 230 characters (the command
//                                    document is 256 bytes), so send a long text as several commands.
//           {"T":159,"v":0..9}       volume, {"T":159,"s":0..9} speed, {"T":159,"t":0..9} tone: sent as the module's
//                                    own text tags ([vN] [sN] [tN]) ahead of whatever is queued next
//           {"T":159,"stop":1}       stop speaking and drop the queue
//           {"T":159}                status only
// Reply:    {"T":1018,"ok":1,"st":"idle|ack|talk","left":<chars queued>,"q":<queue size>,"err":<count>}
//           ok 0 with "msg" on a bad field or a full queue (nothing queued then).
//
// Wire protocol, from DFRobot_SpeechSynthesis_V2 (github.com/DFRobot/DFRobot_SpeechSynthesis_V2, the I2C path):
//   text frame   FD LEN_HI LEN_LO 01 04 <bytes>   LEN = 2 + n, encoding 04 as the library's speak(String) uses;
//                header in one transmission, the text in transmissions of at most 28 bytes
//   status       write FD 00 01 21, read 1 byte: 0x4F ('O') = idle
//   stop         FD 00 01 02
//   After a frame the module answers a plain 1-byte read with 0x41 ('A') once it has taken it.
// The library blocks until each word is spoken. Here it is a state machine stepped from loop(): send a chunk (a
// sentence or a line, at most SPK_CHUNK chars), wait for 'A' (5 s at most), 100 ms, then ask the status every
// 60 ms until idle (60 s at most), then the next chunk. One step costs a few hundred microseconds of bus time.

const uint8_t SPK_ADDR = 0x40;
const uint16_t SPK_QUEUE = 1024;
const uint8_t SPK_CHUNK = 160;

char spkQ[SPK_QUEUE + 1];
uint16_t spkLen = 0;            // chars queued in spkQ (not yet sent)
enum SpkState : uint8_t { SPK_IDLE, SPK_ACK, SPK_SETTLE, SPK_TALK };
SpkState spkState = SPK_IDLE;
uint32_t spkT0 = 0, spkPoll = 0;
uint16_t spkErr = 0;
bool spkWoken = false;

bool spkFrame(uint8_t cmd, const uint8_t* data, uint16_t n, bool text) {
  uint16_t len = text ? 2 + n : 1;
  uint8_t head[5] = {0xFD, (uint8_t)(len >> 8), (uint8_t)(len & 0xFF), cmd, 0x04};
  Wire.beginTransmission(SPK_ADDR);
  Wire.write(head, text ? 5 : 4);
  if (Wire.endTransmission() != 0) { return false; }
  for (uint16_t i = 0; i < n; i += 28) {
    uint16_t k = (n - i < 28) ? n - i : 28;
    Wire.beginTransmission(SPK_ADDR);
    Wire.write(data + i, k);
    if (Wire.endTransmission() != 0) { return false; }
  }
  return true;
}

int spkRead() {
  if (Wire.requestFrom(SPK_ADDR, (uint8_t)1) != 1) { return -1; }
  return Wire.read();
}

// Next chunk: up to and including the first sentence end or newline within SPK_CHUNK, else the last space.
uint16_t spkChunkLen() {
  uint16_t lim = spkLen < SPK_CHUNK ? spkLen : SPK_CHUNK;
  for (uint16_t i = 0; i < lim; i++) {
    char c = spkQ[i];
    if (c == '\n' || ((c == '.' || c == '!' || c == '?' || c == ';') && (i + 1 >= spkLen || spkQ[i + 1] == ' ' || spkQ[i + 1] == '\n'))) {
      return i + 1;
    }
  }
  if (spkLen <= SPK_CHUNK) { return spkLen; }
  for (uint16_t i = lim; i > 0; i--) { if (spkQ[i - 1] == ' ') { return i; } }
  return lim;
}

void spkDrop(uint16_t n) {
  memmove(spkQ, spkQ + n, spkLen - n);
  spkLen -= n;
  spkQ[spkLen] = 0;
}

bool spkAppend(const char* s) {
  uint16_t n = strlen(s);
  if (spkLen + n + 1 > SPK_QUEUE) { return false; }
  if (spkLen > 0 && spkQ[spkLen - 1] != ' ' && spkQ[spkLen - 1] != '\n') { spkQ[spkLen++] = ' '; }
  for (uint16_t i = 0; i < n; i++) {
    uint8_t c = (uint8_t)s[i];
    spkQ[spkLen++] = (c == '\n' || (c >= 0x20 && c < 0x7F)) ? (char)c : ' ';
  }
  spkQ[spkLen] = 0;
  return true;
}

void speechLoop() {
  uint32_t now = millis();
  switch (spkState) {
    case SPK_IDLE: {
      if (spkLen == 0 || !i2cPresent(SPK_ADDR)) { return; }
      if (!spkWoken) {          // the library's begin() sends 0xAA before talking to the module
        Wire.beginTransmission(SPK_ADDR); Wire.write(0xAA); Wire.endTransmission();
        spkWoken = true; spkT0 = now; return;
      }
      if (now - spkT0 < 50) { return; }
      uint16_t n = spkChunkLen();
      // skip chunks that are only spaces/newlines
      bool blank = true;
      for (uint16_t i = 0; i < n; i++) { if (spkQ[i] != ' ' && spkQ[i] != '\n') { blank = false; break; } }
      if (!blank && !spkFrame(0x01, (const uint8_t*)spkQ, n, true)) { spkErr++; spkT0 = now; return; }
      spkDrop(n);
      if (blank) { return; }
      spkState = SPK_ACK; spkT0 = spkPoll = now;
      return;
    }
    case SPK_ACK:
      if (now - spkPoll < 20) { return; }
      spkPoll = now;
      if (spkRead() == 0x41 || now - spkT0 > 5000) { spkState = SPK_SETTLE; spkT0 = now; }
      return;
    case SPK_SETTLE:
      if (now - spkT0 >= 100) { spkState = SPK_TALK; spkT0 = spkPoll = now; }
      return;
    case SPK_TALK: {
      if (now - spkPoll < 60) { return; }
      spkPoll = now;
      const uint8_t q[4] = {0xFD, 0x00, 0x01, 0x21};
      Wire.beginTransmission(SPK_ADDR); Wire.write(q, 4);
      bool sent = Wire.endTransmission() == 0;
      if ((sent && spkRead() == 0x4F) || now - spkT0 > 60000) { spkState = SPK_IDLE; spkT0 = now; }
      return;
    }
  }
}

void speechReply(bool ok, const char* msg) {
  static const char* ST[] = {"idle", "ack", "ack", "talk"};
  JsonDocument r;
  r["T"] = 1018;
  r["ok"] = ok ? 1 : 0;
  if (msg) { r["msg"] = msg; }
  r["st"] = ST[spkState];
  r["left"] = spkLen;
  r["q"] = SPK_QUEUE;
  r["err"] = spkErr;
  if (!i2cPresent(SPK_ADDR)) { r["absent"] = 1; }
  projReply(r);
}

void speechCmd(JsonDocument& cmd) {
  const char* keys[] = {"v", "s", "t"};
  for (const char* k : keys) {
    if (!cmd[k].isNull() && !(cmd[k].is<int>() && cmd[k].as<int>() >= 0 && cmd[k].as<int>() <= 9)) {
      speechReply(false, "v/s/t: 0..9"); return;
    }
  }
  if (!cmd["say"].isNull() && !cmd["say"].is<const char*>()) { speechReply(false, "say: text"); return; }
  if (cmd["stop"].is<int>() && cmd["stop"].as<int>() != 0) {
    spkLen = 0; spkQ[0] = 0;
    spkFrame(0x02, nullptr, 0, false);
    spkState = SPK_IDLE; spkT0 = millis();
  }
  char tags[16] = "";
  for (const char* k : keys) {
    if (cmd[k].is<int>()) { char t[5]; snprintf(t, sizeof t, "[%c%d]", k[0], cmd[k].as<int>()); strcat(tags, t); }
  }
  const char* say = cmd["say"].is<const char*>() ? cmd["say"].as<const char*>() : "";
  if (spkLen + strlen(tags) + strlen(say) + 2 > SPK_QUEUE) { speechReply(false, "queue full"); return; }
  if (tags[0]) { spkAppend(tags); }
  if (say[0]) { spkAppend(say); }
  speechReply(true, nullptr);
}
