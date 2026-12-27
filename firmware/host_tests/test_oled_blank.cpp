// The OLED's blank timer (firmware/wave_rover/oled_ctrl.h) on a fake clock and a fake SSD1306.
// oledBlankRestart() is what a pick-up (eyes_emote_ctrl.h, every step while held), {"T":3} and {"T":-3} call.
#include <cstdint>
#include <cstdio>
#include <string>

typedef uint8_t byte;
struct String {
  std::string s;
  String() {}
  String(const char* c) : s(c) {}
  String(float v) : s(std::to_string(v)) {}
  String operator+(const String& o) const { String r; r.s = s + o.s; return r; }
  bool operator!=(const String& o) const { return s != o.s; }
  bool operator==(const String& o) const { return s == o.s; }
};
static String operator+(const char* a, const String& b) { return String(a) + b; }

static uint32_t fakeMs = 0;
static unsigned long millis() { return fakeMs; }
#define F(x) x
struct { void println(const char*) {} } Serial;
struct { } Wire;
static float loadVoltage_V = 12.0f;
static void inaDataUpdate() {}

#define SSD1306_SWITCHCAPVCC 2
#define SSD1306_WHITE 1
#define SSD1306_CHARGEPUMP 0x8D
#define SSD1306_DISPLAYON 0xAF
#define SSD1306_DISPLAYOFF 0xAE
struct Adafruit_SSD1306 {
  bool lit = true;
  int cmds = 0;
  template <class W> Adafruit_SSD1306(int, int, W*, int) {}
  bool begin(int, int) { return true; }
  void ssd1306_command(uint8_t c) { cmds++; if (c == 0xAF) { lit = true; } if (c == 0xAE) { lit = false; } }
  void clearDisplay() {}
  void setTextSize(int) {}
  void setTextColor(int) {}
  void setCursor(int, int) {}
  void println(const String&) {}
  void print(const String&) {}
  void display() {}
};

#include "../wave_rover/oled_ctrl.h"

static int bad = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); bad++; } } while (0)

static void run(uint32_t ms, bool held) {       // the loop: a held check every 40 ms, the OLED task every 500 ms
  for (uint32_t end = fakeMs + ms; (int32_t)(fakeMs - end) < 0; fakeMs += 20) {
    if (held && fakeMs % 40 == 0) { oledBlankRestart(); }
    if (fakeMs % 500 == 0) { oledBlankTick(); }
  }
}
static void reset() { fakeMs = 0; display.lit = true; oledOff = oledBlanked = false; oledBlankArmed = true; oledBlankAt = OLED_BLANK_MS; }

int main() {
  reset();
  run(59000, false); CHECK(display.lit);
  run(2000, false);  CHECK(!display.lit && oledOff);

  run(1000, true);   CHECK(display.lit && !oledOff);          // picked up: lit
  int c = display.cmds;
  run(90000, true);  CHECK(display.lit && display.cmds == c);  // held for longer than the timer: stays lit, no bus traffic
  run(59000, false); CHECK(display.lit);                       // set down: a full minute from there
  run(2000, false);  CHECK(!display.lit);
  run(500, true);    CHECK(display.lit);                       // and again
  run(61000, false); CHECK(!display.lit);

  reset();                                                     // picked up in the first minute: the minute starts over
  run(50000, false); run(1000, true); run(58000, false); CHECK(display.lit);
  run(3000, false);  CHECK(!display.lit);

  reset(); oledBlankArmed = false; oledPanel(false);           // {"T":156,"oled":0}: a pick-up leaves it off
  run(5000, true);   CHECK(!display.lit);
  reset(); oledBlankArmed = false; oledPanel(true);            // {"T":156,"oled":1}: a pick-up does not start the timer
  run(1000, true); run(90000, false); CHECK(display.lit);

  printf("oled_blank: %s\n", bad ? "FAILED" : "all checks passed");
  return bad != 0;
}
