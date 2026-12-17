// hw_scroll: the SSD1306's built-in hardware scroll. The chip moves the picture by itself,
// with no I2C traffic, so it costs the ESP32 nothing while it runs. The catch: the chip
// shifts its RAM as it scrolls, so call stopscroll() and redraw with display() afterwards
// (Adafruit and the datasheet both say this).
// Firmware-ready: non-blocking, call oledScrollDemoTick() from loop().

static unsigned long oledScrollStart = 0;
static int oledScrollPhase = -1;

static void oledScrollDraw() {
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(2);
  display.setCursor(4, 0);
  display.print("WAVE ROVER");
  display.setTextSize(1);
  display.setCursor(4, 22);
  display.print("hardware scroll demo");
  display.display();
}

void oledScrollDemoTick() {
  unsigned long t = millis() - oledScrollStart;
  int phase = (int)(t / 3000) % 5; // right, left, diagonal right, diagonal left, still
  if (phase == oledScrollPhase) return;
  oledScrollPhase = phase;
  display.stopscroll();
  oledScrollDraw(); // RAM was shifted by the previous scroll
  switch (phase) {
  case 0: display.startscrollright(0x00, 0x0F); break;
  case 1: display.startscrollleft(0x00, 0x0F); break;
  case 2: display.startscrolldiagright(0x00, 0x07); break;
  case 3: display.startscrolldiagleft(0x00, 0x07); break;
  default: break;
  }
}

#ifdef OLED_SIM
static void scrollSetup() {
  oledScrollStart = millis();
  oledScrollPhase = -1;
}
OLED_SIM_SCENE(hw_scroll, "SSD1306 hardware scroll: right, left, diagonal (chip-side, no I2C traffic)",
               scrollSetup, oledScrollDemoTick);
#endif
