// I2C bus scan on the ESP32 bus (SDA 32 / SCL 33, which is also the P1 expansion header).
// Command:  {"T":145}
// Reply:    {"T":1006,"n":<count>,"addr":["0x0C","0x3C",...]}
// Probes 7-bit addresses 0x08..0x77 with a zero-length write and lists every one that ACKs.
// A zero-length write sends no register or data byte, so it changes nothing on the devices.
// Added to this project (not in vendor v0.9); see CHANGES.md.

void i2cScanFeedback() {
  String out = "{\"T\":" + String(FEEDBACK_I2C_SCAN) + ",\"addr\":[";
  int found = 0;
  for (uint8_t addr = 0x08; addr <= 0x77; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      char hex[7];
      snprintf(hex, sizeof(hex), "\"0x%02X\"", addr);
      if (found > 0) { out += ","; }
      out += hex;
      found++;
    }
  }
  out += "],\"n\":" + String(found) + "}";
  Serial.println(out);
}
