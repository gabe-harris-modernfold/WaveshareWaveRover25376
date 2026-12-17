// eyes: animated robot eyes for the 128x32 OLED (blink, glance, four moods).
// Firmware-ready: non-blocking, call oledEyesTick() from loop(); set oledEyesMood.
// Uses only Adafruit_GFX calls on the global `display` and millis()/random().

int oledEyesMood = 0; // 0 neutral, 1 happy, 2 sleepy, 3 angry

struct OledEyesState {
  float x = 0, y = 0;   // current gaze offset, px
  int tx = 0, ty = 0;   // gaze target
  unsigned long nextGlance = 0, nextBlink = 0, blinkStart = 0, lastFrame = 0;
  bool blinking = false;
};
static OledEyesState oledEyes;

static void oledEyesDrawOne(int cx, int cy, float open, bool left) {
  const int W = 28, H = 24, R = 7;
  int h = (int)(H * open);
  if (h < 2) h = 2;
  display.fillRoundRect(cx - W / 2, cy - h / 2, W, h, h / 2 < R ? h / 2 : R, SSD1306_WHITE);
  if (h < 8) return; // nearly closed: mood cut-outs would erase the whole eye
  switch (oledEyesMood) {
  case 1: // happy: a big rounded cut from below leaves a thin upward arc (^ ^)
    display.fillRoundRect(cx - W / 2 - 5, cy - h / 2 + 7, W + 10, H, 12, SSD1306_BLACK);
    break;
  case 2: // sleepy: heavy upper lid
    display.fillRect(cx - W / 2 - 1, cy - h / 2 - 1, W + 2, h / 2 + 1, SSD1306_BLACK);
    break;
  case 3: // angry: lids slant down towards the nose
    if (left)
      display.fillTriangle(cx - W / 2 - 1, cy - h / 2 - 1, cx + W / 2 + 1, cy - h / 2 - 1, cx + W / 2 + 1,
                           cy - h / 2 + 10, SSD1306_BLACK);
    else
      display.fillTriangle(cx - W / 2 - 1, cy - h / 2 - 1, cx + W / 2 + 1, cy - h / 2 - 1, cx - W / 2 - 1,
                           cy - h / 2 + 10, SSD1306_BLACK);
    break;
  }
}

void oledEyesTick() {
  unsigned long now = millis();
  if (now - oledEyes.lastFrame < 33) return; // about 30 fps
  oledEyes.lastFrame = now;

  if (now >= oledEyes.nextGlance) {
    oledEyes.tx = (int)random(-14, 15);
    oledEyes.ty = (int)random(-3, 4);
    oledEyes.nextGlance = now + (unsigned long)random(900, 3500);
  }
  oledEyes.x += (oledEyes.tx - oledEyes.x) * 0.3f;
  oledEyes.y += (oledEyes.ty - oledEyes.y) * 0.3f;

  float open = 1.0f;
  if (!oledEyes.blinking && now >= oledEyes.nextBlink) {
    oledEyes.blinking = true;
    oledEyes.blinkStart = now;
  }
  if (oledEyes.blinking) {
    unsigned long t = now - oledEyes.blinkStart;
    if (t < 70) open = 1.0f - t / 70.0f;
    else if (t < 170) open = (t - 70) / 100.0f;
    else {
      oledEyes.blinking = false;
      oledEyes.nextBlink = now + (unsigned long)random(1800, 5000);
    }
  }

  int gx = (int)lroundf(oledEyes.x), gy = (int)lroundf(oledEyes.y);
  display.clearDisplay();
  oledEyesDrawOne(64 - 24 + gx, 16 + gy, open, true);
  oledEyesDrawOne(64 + 24 + gx, 16 + gy, open, false);
  display.display();
}

#ifdef OLED_SIM
static void eyesSetup() { oledEyes = OledEyesState(); }
OLED_SIM_KNOB(eyes, mood, oledEyesMood, 0, 3, 0, "0-3");
OLED_SIM_SCENE(eyes, "Robot eyes: blink, glance, moods (knob: mood 0 neutral, 1 happy, 2 sleepy, 3 angry)",
               eyesSetup, oledEyesTick);
#endif
