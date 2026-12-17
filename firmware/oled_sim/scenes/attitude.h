// attitude: artificial horizon from the IMU (icm_roll, icm_pitch, icm_yaw, degrees).
// Firmware-ready: non-blocking, call oledAttitudeTick() from loop() after updateIMUData().
// In the firmware, include it after ugv_config.h, which declares icm_*.
//
// ⚠️ The sign convention of the stock Mahony roll/pitch has not been checked on the
// robot; flip OLED_ATT_ROLL_SIGN / OLED_ATT_PITCH_SIGN if the horizon tilts the wrong way.
// Yaw is shown but is unreliable on the WAVE ROVER (docs/known-issues.md).

const float OLED_ATT_ROLL_SIGN = 1.0f;
const float OLED_ATT_PITCH_SIGN = 1.0f;
const float OLED_ATT_PX_PER_DEG = 0.5f; // horizon moves 1 px per 2 degrees of pitch
const float OLED_ATT_TILT_WARN_DEG = 30.0f; // example threshold, not a measured limit

static unsigned long oledAttLastFrame = 0;

void oledAttitudeTick() {
  unsigned long now = millis();
  if (now - oledAttLastFrame < 50) return; // 20 fps
  oledAttLastFrame = now;

  const int cx = 16, cy = 16, r = 15;
  float roll = (float)icm_roll * OLED_ATT_ROLL_SIGN * (float)DEG_TO_RAD;
  float d = (float)icm_pitch * OLED_ATT_PITCH_SIGN * OLED_ATT_PX_PER_DEG;
  // Horizon: passes through h, direction u. Ground is on the side of normal n.
  float ux = cosf(roll), uy = -sinf(roll);
  float nx = -uy, ny = ux; // points "down" (towards the ground) when level
  float hx = cx + nx * d, hy = cy + ny * d;

  display.clearDisplay();
  // Ground: dotted fill inside the circle.
  for (int y = cy - r; y <= cy + r; ++y)
    for (int x = cx - r; x <= cx + r; ++x) {
      int dx = x - cx, dy = y - cy;
      if (dx * dx + dy * dy > r * r) continue;
      float side = (x - hx) * nx + (y - hy) * ny;
      if (side > 0 && ((x + y) & 1) == 0) display.drawPixel(x, y, SSD1306_WHITE);
    }
  // Horizon line, clipped to the circle: solve |h + t*u - c|^2 = r^2.
  float px = hx - cx, py = hy - cy;
  float b = px * ux + py * uy, c = px * px + py * py - (float)(r * r);
  float disc = b * b - c;
  if (disc > 0) {
    float s = sqrtf(disc);
    float t0 = -b - s, t1 = -b + s;
    display.drawLine((int)lroundf(hx + t0 * ux), (int)lroundf(hy + t0 * uy), (int)lroundf(hx + t1 * ux),
                     (int)lroundf(hy + t1 * uy), SSD1306_WHITE);
  }
  display.drawCircle(cx, cy, r, SSD1306_WHITE);
  // Fixed "aircraft" marker, inverse so it shows on sky and ground.
  display.drawFastHLine(cx - 8, cy, 5, SSD1306_INVERSE);
  display.drawFastHLine(cx + 4, cy, 5, SSD1306_INVERSE);
  display.drawPixel(cx, cy, SSD1306_INVERSE);

  // Numbers on the right.
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(38, 0);
  display.printf("R %6.1f", icm_roll);
  display.setCursor(38, 11);
  display.printf("P %6.1f", icm_pitch);
  display.setCursor(38, 22);
  display.printf("Y %6.1f", icm_yaw);

  bool tilt = fabs(icm_roll) > OLED_ATT_TILT_WARN_DEG || fabs(icm_pitch) > OLED_ATT_TILT_WARN_DEG;
  if (tilt && (now / 300) % 2 == 0) {
    display.fillRect(94, 0, 34, 10, SSD1306_WHITE);
    display.setTextColor(SSD1306_BLACK);
    display.setCursor(96, 1);
    display.print("TILT");
    display.setTextColor(SSD1306_WHITE);
  } else if (!tilt && fabs(icm_roll) < 2 && fabs(icm_pitch) < 2) {
    display.setCursor(96, 11);
    display.print("LEVEL");
  }
  display.display();
}

#ifdef OLED_SIM
static void attitudeSetup() { oledAttLastFrame = 0; }
OLED_SIM_SCENE(attitude, "Artificial horizon from icm_roll / icm_pitch (knobs: roll, pitch, yaw)", attitudeSetup,
               oledAttitudeTick);
#endif
