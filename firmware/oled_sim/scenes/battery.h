// battery: big battery gauge from the INA219 reading (loadVoltage_V, current_mA).
// Firmware-ready: non-blocking, call oledBatteryTick() from loop() after inaDataUpdate().
//
// Percent is a straight line from 9.0 V (UPS cutoff) to 12.6 V (full), see
// docs/subsystems/power/README.md. ⚠️ Li-ion discharge is not linear, and the reading
// sags under motor load, so treat it as a rough indication only.

const float OLED_BATT_EMPTY_V = 9.0f;
const float OLED_BATT_FULL_V = 12.6f;

static unsigned long oledBattLastFrame = 0;

int oledBatteryPercent(float volts) {
  float p = (volts - OLED_BATT_EMPTY_V) / (OLED_BATT_FULL_V - OLED_BATT_EMPTY_V) * 100.0f;
  if (p < 0) p = 0;
  if (p > 100) p = 100;
  return (int)lroundf(p);
}

void oledBatteryTick() {
  unsigned long now = millis();
  if (now - oledBattLastFrame < 200) return; // 5 fps is plenty for a gauge
  oledBattLastFrame = now;

  int pct = oledBatteryPercent(loadVoltage_V);
  bool low = pct < 15;
  bool blinkOff = low && ((now / 400) % 2 == 1);

  display.clearDisplay();

  // Battery outline 44x24 with a nub, at the left.
  const int bx = 1, by = 4, bw = 40, bh = 24;
  if (!blinkOff) {
    display.drawRoundRect(bx, by, bw, bh, 3, SSD1306_WHITE);
    display.fillRect(bx + bw, by + 7, 3, bh - 14, SSD1306_WHITE);
    int fill = (bw - 6) * pct / 100;
    if (fill > 0) display.fillRect(bx + 3, by + 3, fill, bh - 6, SSD1306_WHITE);
  }

  // Voltage, large.
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(2);
  display.setCursor(52, 2);
  display.print(loadVoltage_V, 1);
  display.print("V");

  // Percent and current, small.
  display.setTextSize(1);
  display.setCursor(52, 22);
  display.print(pct);
  display.print("% ");
  display.print(current_mA / 1000.0f, 2);
  display.print("A");
  if (low) {
    display.setCursor(110, 22);
    display.print("LOW");
  }
  display.setTextSize(1); // leave the stock text settings as init_oled() set them
  display.display();
}

#ifdef OLED_SIM
static void batterySetup() { oledBattLastFrame = 0; }
OLED_SIM_SCENE(battery, "Battery gauge from loadVoltage_V / current_mA (knobs: voltage, current)", batterySetup,
               oledBatteryTick);
#endif
