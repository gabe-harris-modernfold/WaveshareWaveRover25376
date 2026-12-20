// Sensors on or off: each chip on the ESP32 I2C bus put into its own low-power mode, or woken again.
// Project addition, see CHANGES.md.
//
// Command: {"T":156}   report only
//          {"T":156,"amg":0|1,"as":0|1,"rad":0|1,"oled":0|1,"imu":0|1,"ina":0|1}   0 = off, 1 = on; keys left out
//          keep their state; a key that asks for the state it is already in does nothing. Kept in RAM: everything
//          is on again after a reset.
//          "tof":0 is refused (in "fail"): the SEN0628 has no low-power mode we know of. Unplug it to power it off.
// Reply:   {"T":1015,"ok":1,"amg":1,"as":1,"rad":1,"oled":1,"imu":1,"ina":1,"tof":1}   1 = on, 0 = off
//          "ok":0 and "fail":["as",...] if a chip did not answer the change. The switch is set anyway: an "off"
//          sensor is not read whatever happened, and an "on" one starts over on its next read.
//
// What off means for each:
//   amg   AMG8833 sleep mode (PCTL 0x00 = 0x10; Grid-EYE spec: 4.5 mA normal, 0.2 mA sleep). On: normal mode,
//         50 ms wait (spec), then the next read does the full start-up (initial reset, 300 ms settle).
//   as    AS7341 LEDs off, then ENABLE 0x80 = 0 (PON clear: < 5 uA, datasheet). No light flashes while off. On: the
//         chip is set up again at once (PON, LEDs off, timing, gain).
//   rad   C4001 stop (CTRL0 0x01 = 0x33, as DFRobot_C4001 sensorStop). Not saved to the module's flash. Current
//         while stopped is not published (unmeasured). On: start (0x55); the first read follows the start.
//   oled  SSD1306 display off (0xAE) and charge pump off (0x8D 0x10), the datasheet's sleep sequence. The firmware
//         keeps drawing into the display RAM, so the screen is current when it is switched on (0x8D 0x14, 0xAF).
//   imu   QMI8658C accelerometer + gyro disabled (CTRL7 = 0) and AK09918C power-down. Not read while off, so r/p/y,
//         a*, g*, m* stay at their last values (in T:1001, T:1002 and for the eyes' auto emote). On: both back to
//         their boot settings; reads resume 100 ms later (IMU_ctrl.h).
//   ina   INA219 power-down mode (INA219_WE powerDown). Not read while off: T:1001 "v" stays at its last value.
//         On: powerUp (the saved configuration) and an immediate read.
// The P1 sensors (amg, as, rad) answer their read commands (T:149, T:150, T:151) with "ok":0,"err":-7 while off,
// and the poller (T:152) skips them but keeps their interval, so switching one on resumes its reads. T:1001 and
// T:1012 carry "off":[...] while anything is off. The JD eyes are not a sensor: {"T":154,"on":0} darkens them.

#define FEEDBACK_SENSOR_POWER 1015

void sensorPowerFill(JsonDocument& doc) {
  doc["amg"] = amgOff ? 0 : 1;
  doc["as"] = asOff ? 0 : 1;
  doc["rad"] = radOff ? 0 : 1;
  doc["oled"] = oledOff ? 0 : 1;
  doc["imu"] = imuOff ? 0 : 1;
  doc["ina"] = inaOff ? 0 : 1;
  doc["tof"] = 1;
}

// Each returns true if the chip took the change.
bool amgPower(bool on) {
  if (on) {
    bool ok = amgWrite(0x00, 0x00);       // sleep -> normal; the spec waits 50 ms before the initial reset
    delay(50);
    amgReady = false;                     // next read: full start-up
    amgOff = false;
    return ok;
  }
  amgQuiesce();
  amgOff = true;
  amgReady = false;
  return amgWrite(0x00, 0x10);            // sleep mode
}

bool asPower(bool on) {
  if (on) {
    asOff = false;
    as7341Ready = false;
    return as7341Init() == 0;             // PON, LEDs off, timing and gain
  }
  as7341Quiesce();
  bool ok = asLedSet(0);                  // LEDs off while the chip can still be reached
  asOff = true;
  as7341Ready = false;
  return asWrite(0x80, 0x00) && ok;       // ENABLE: PON, SP_EN and the rest clear
}

bool radPower(bool on) {
  if (on) {
    radOff = false;
    return c4001Write(0x01, 0x55);        // start; the poller or T:150 waits for it to run
  }
  c4001Quiesce();
  radOff = true;
  return c4001Write(0x01, 0x33);          // stop
}

bool oledPower(bool on) {
  if (on) {
    display.ssd1306_command(SSD1306_CHARGEPUMP);
    display.ssd1306_command(0x14);
    display.ssd1306_command(SSD1306_DISPLAYON);
  } else {
    display.ssd1306_command(SSD1306_DISPLAYOFF);
    display.ssd1306_command(SSD1306_CHARGEPUMP);
    display.ssd1306_command(0x10);
  }
  oledOff = !on;
  return i2cProbe(SCREEN_ADDRESS);        // the library does not report a failed command: check it answers
}

bool imuPower(bool on) {
  bool ok = imuPowerSet(on);
  imuOff = !on;
  if (on) { imuWakeAt = millis() + IMU_WAKE_MS; }
  return ok;
}

bool inaPower(bool on) {
  if (on) {
    ina219.powerUp();                     // writes back the configuration saved by powerDown
    inaOff = false;
    delay(1);                             // one 9-bit conversion is 84 us
    inaDataUpdate();
  } else {
    ina219.powerDown();                   // saves the configuration first, so never call it twice in a row
    inaOff = true;
  }
  return i2cProbe(INA219_ADDRESS);
}

void sensorPowerCmd(JsonDocument& cmd) {
  struct { const char* key; bool* off; bool (*set)(bool); } sw[] = {
    {"amg", &amgOff, amgPower}, {"as", &asOff, asPower}, {"rad", &radOff, radPower},
    {"oled", &oledOff, oledPower}, {"imu", &imuOff, imuPower}, {"ina", &inaOff, inaPower},
  };
  const char* failed[8];
  uint8_t nf = 0;
  for (auto& s : sw) {
    if (!cmd[s.key].is<int>()) { continue; }
    bool on = cmd[s.key].as<int>() != 0;
    if (on == !*s.off) { continue; }      // already so
    if (!s.set(on)) { failed[nf++] = s.key; }
  }
  if (cmd["tof"].is<int>() && cmd["tof"].as<int>() == 0) { failed[nf++] = "tof"; }
  JsonDocument doc;
  doc["T"] = FEEDBACK_SENSOR_POWER;
  doc["ok"] = nf ? 0 : 1;
  if (nf) {
    JsonArray fail = doc["fail"].to<JsonArray>();
    for (uint8_t k = 0; k < nf; k++) { fail.add(failed[k]); }
  }
  sensorPowerFill(doc);
  projReply(doc);
}
