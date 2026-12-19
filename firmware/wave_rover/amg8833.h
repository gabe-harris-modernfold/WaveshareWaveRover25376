// Panasonic AMG8833 Grid-EYE 8x8 thermal array on the ESP32 I2C bus (P1 header), 0x69 (AD0 high).
// Project addition, see CHANGES.md.
//
// Command: {"T":151}
// Reply:   {"T":1011,"ok":1,"th":24.31,"t":[64 pixel temperatures in deg C, row-major, pixel 0 first]}
//          "th" = the board thermistor (deg C). Pixel orientation on the rover is not checked yet.
// Background reads: amgStep() (used by sensor_poll.h) does the same without the 300 ms start-up wait blocking.
// Registers (Panasonic Grid-EYE spec): PCTL 0x00 (0x00 normal), RST 0x01 (0x3F initial reset), FPSC 0x02
// (0x00 = 10 fps), INTC 0x03 (0x00 interrupts off), TTHL/TTHH 0x0E/0x0F thermistor (12-bit sign-magnitude,
// 0.0625 C/LSB), pixels 0x80..0xFF (64 x 12-bit two's complement, little-endian, 0.25 C/LSB).

#define AMG8833_ADDR 0x69

bool amgReady = false;

bool amgWrite(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(AMG8833_ADDR);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

bool amgRead(uint8_t reg, uint8_t* buf, uint8_t n) {
  Wire.beginTransmission(AMG8833_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) { return false; }
  if (Wire.requestFrom((uint16_t)AMG8833_ADDR, n, true) != n) { return false; }
  for (uint8_t i = 0; i < n; i++) { buf[i] = Wire.read(); }
  return true;
}

// Start-up: normal mode, initial reset, interrupts off, 10 fps. The first full frame needs about 300 ms after this:
// Adafruit waits 100 ms, but on this unit the first frame after that was still partly zero (2026-12-19).
#define AMG_SETTLE_MS 300
bool amgStartInit() {
  return amgWrite(0x00, 0x00) &&   // normal mode
         amgWrite(0x01, 0x3F) &&   // initial reset
         amgWrite(0x03, 0x00) &&   // interrupts off
         amgWrite(0x02, 0x00);     // 10 fps
}

bool amgInit() {
  if (!amgStartInit()) { return false; }
  delay(AMG_SETTLE_MS);
  amgReady = true;
  return true;
}

// Latest frame (from either the command or the poller), raw: thermistor 12-bit sign-magnitude, pixels signed
// quarter-degrees.
uint16_t amgThRaw = 0;
int16_t amgPx[64];

bool amgReadFrame() {
  uint8_t th[2];
  uint8_t px[128];
  bool ok = amgRead(0x0E, th, 2);
  for (uint8_t c = 0; ok && c < 4; c++) {          // 4 reads of 32 bytes, the register auto-increments
    ok = amgRead(0x80 + 32 * c, px + 32 * c, 32);
  }
  if (!ok) { amgReady = false; return false; }      // bus error: re-init next time
  amgThRaw = (th[0] | (th[1] << 8)) & 0x0FFF;
  for (int k = 0; k < 64; k++) {
    int16_t raw = (px[2 * k] | (px[2 * k + 1] << 8)) & 0x0FFF;
    if (raw & 0x0800) { raw -= 0x1000; }           // 12-bit two's complement
    amgPx[k] = raw;
  }
  return true;
}

void amgFill(JsonObject o) {
  o["th"] = (amgThRaw & 0x07FF) * 0.0625 * ((amgThRaw & 0x0800) ? -1.0 : 1.0);
  JsonArray t = o["t"].to<JsonArray>();
  for (int k = 0; k < 64; k++) { t.add(amgPx[k] * 0.25); }
}

// ---- Non-blocking stepper for the poller. Returns 1 new frame, 0 busy/idle, -1 bus error.
enum { AMG_IDLE, AMG_SETTLE };
uint8_t amgState = AMG_IDLE;
uint32_t amgT0 = 0;

int amgStep(bool due) {
  if (amgState == AMG_SETTLE) {
    if (millis() - amgT0 < AMG_SETTLE_MS) { return 0; }
    amgState = AMG_IDLE;
    amgReady = true;
  }
  if (!due) { return 0; }
  if (!amgReady) {
    if (!amgStartInit()) { return -1; }
    amgState = AMG_SETTLE;
    amgT0 = millis();
    return 0;
  }
  return amgReadFrame() ? 1 : -1;
}

void amgQuiesce() {
  if (amgState == AMG_SETTLE) {
    uint32_t el = millis() - amgT0;
    if (el < AMG_SETTLE_MS) { delay(AMG_SETTLE_MS - el); }
    amgState = AMG_IDLE;
    amgReady = true;
  }
}

void amg8833Feedback() {
  amgQuiesce();
  if ((!amgReady && !amgInit()) || !amgReadFrame()) {
    amgReady = false;
    Serial.println("{\"T\":1011,\"ok\":0,\"err\":-1}");
    return;
  }
  JsonDocument doc;
  doc["T"] = 1011;
  doc["ok"] = 1;
  amgFill(doc.as<JsonObject>());
  serializeJson(doc, Serial);
  Serial.println();
}
