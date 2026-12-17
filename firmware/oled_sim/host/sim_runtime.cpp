// OLED simulator runtime: virtual clock, I2C bus, emulated SSD1306, scene runner and
// the stdout/stdin protocol the viewer (oled_sim.py) speaks.
//
// stdout records, one per line:
//   S <name>\t<description>                 scene (with --list)
//   V <scene|*> <name> <min> <max> <default> <unit|->   knob
//   I <key> <value>                         info (scene name, i2c clock, ...)
//   F <ms> <flags> <contrast> <bus_us> <hex> frame: 512 bytes of panel pixels in SSD1306
//                                           buffer layout; flags bit0 display on, bit1 inverted,
//                                           bit2 scrolling; bus_us = total I2C busy time so far
//   L <text>                                a line the scene printed on Serial
//   Q <ms> <frames> <bus_us>                end of run
// stdin (only with --realtime): "set <name> <value>", "pause", "resume", "quit".
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#include "Arduino.h"
#include "SPI.h"
#include "Wire.h"
#include "sim_api.h"
#include "ssd1306_chip.h"

HardwareSerial Serial;
TwoWire Wire;
SPIClass SPI;

void simSketchSetup(); // sim_sketch.cpp: runs the firmware's init_oled()

namespace {

struct Scene {
  std::string name, description;
  SimFn setup, loop;
};
struct Knob {
  std::string scene, name, unit;
  float min, max, def, value;
  float *f;
  double *d;
  int *i;
};

std::vector<Scene> &scenes() { static std::vector<Scene> v; return v; }
std::vector<Knob> &knobs() { static std::vector<Knob> v; return v; }

const uint8_t kOledAddress = 0x3C;  // oled_ctrl.h SCREEN_ADDRESS
const double kLoopUs = 200.0;       // virtual cost of one loop() pass with nothing in it (assumption)
const double kI2cTxnOverheadUs = 60; // ESP32 I2C driver set-up per transaction (estimate, unmeasured)

double g_nowUs = 0;          // virtual time
double g_busUs = 0;          // total I2C busy time
uint64_t g_frames = 0;
bool g_realtime = false;
double g_endUs = 3e6;        // fast mode stops here
std::string g_scene;
std::chrono::steady_clock::time_point g_wallStart;
Ssd1306Chip g_chip;
uint32_t g_rng = 1;

std::mutex g_inMutex;
std::map<std::string, float> g_pendingSets;
std::atomic<bool> g_quit{false};
std::atomic<bool> g_paused{false};

void finish();

void emitFrame() {
  uint8_t px[Ssd1306Chip::kPanelW * Ssd1306Chip::kPanelH / 8];
  g_chip.panel(px);
  int flags = (g_chip.displayOn() ? 1 : 0) | (g_chip.inverted() ? 2 : 0) | (g_chip.scrolling() ? 4 : 0);
  static const char hex[] = "0123456789abcdef";
  char line[64 + sizeof px * 2 + 2];
  int n = snprintf(line, 64, "F %lu %d %u %lu ", (unsigned long)(g_nowUs / 1000), flags,
                   (unsigned)g_chip.contrast(), (unsigned long)g_busUs);
  for (uint8_t b : px) {
    line[n++] = hex[b >> 4];
    line[n++] = hex[b & 15];
  }
  line[n++] = '\n';
  fwrite(line, 1, (size_t)n, stdout);
  if (g_realtime) fflush(stdout);
  g_chip.takeFrame();
  ++g_frames;
}

void applyKnobs() {
  {
    std::lock_guard<std::mutex> lock(g_inMutex);
    for (auto &kv : g_pendingSets)
      for (auto &k : knobs())
        if (k.name == kv.first) k.value = kv.second;
    g_pendingSets.clear();
  }
  for (auto &k : knobs()) {
    if (k.f) *k.f = k.value;
    if (k.d) *k.d = k.value;
    if (k.i) *k.i = (int)lround(k.value);
  }
}

void pace() {
  if (!g_realtime) {
    if (g_nowUs >= g_endUs) finish();
    return;
  }
  if (g_quit) finish();
  if (g_paused) { // freeze virtual time; shift the wall-clock origin by the pause
    auto t0 = std::chrono::steady_clock::now();
    while (g_paused && !g_quit) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    g_wallStart += std::chrono::steady_clock::now() - t0;
    if (g_quit) finish();
  }
  applyKnobs();
  double wallUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - g_wallStart).count();
  if (g_nowUs > wallUs + 2000) std::this_thread::sleep_for(std::chrono::microseconds((long long)(g_nowUs - wallUs)));
}

void finish() {
  if (g_chip.dirty()) emitFrame();
  Serial.flush();
  printf("Q %lu %llu %lu\n", (unsigned long)(g_nowUs / 1000), (unsigned long long)g_frames, (unsigned long)g_busUs);
  fflush(stdout);
  std::_Exit(0); // a detached stdin reader may still be blocked in getline
}

void stdinReader() {
  std::string line;
  while (std::getline(std::cin, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line == "quit") break;
    if (line == "pause") { g_paused = true; continue; }
    if (line == "resume") { g_paused = false; continue; }
    if (line.rfind("set ", 0) == 0) {
      size_t sp = line.find(' ', 4);
      if (sp == std::string::npos) continue;
      std::lock_guard<std::mutex> lock(g_inMutex);
      g_pendingSets[line.substr(4, sp - 4)] = (float)atof(line.c_str() + sp + 1);
    }
  }
  g_quit = true;
}

void usage() {
  fprintf(stderr,
          "oled_sim --list | --scene NAME [--realtime] [--duration MS] [--set knob=value ...] [--seed N]\n");
}

} // namespace

// ---- registration -------------------------------------------------------------

void simRegisterScene(const char *name, const char *description, SimFn setup, SimFn loop) {
  scenes().push_back({name, description, setup, loop});
}

void simRegisterKnob(const char *scene, const char *name, float mn, float mx, float def, const char *unit,
                     float *f, double *d, int *i) {
  knobs().push_back({scene ? scene : "*", name, (unit && *unit) ? unit : "-", mn, mx, def, def, f, d, i});
}

float simKnob(const char *name) {
  for (auto &k : knobs())
    if (k.name == name) return k.value;
  return 0;
}

// Advance virtual time; drives hardware scroll and paces real-time runs.
void simAdvance(double us) {
  if (g_chip.scrolling()) {
    while (us > 0) {
      double step = us < 1000 ? us : 1000;
      g_nowUs += step;
      us -= step;
      g_chip.tick(step);
      if (g_chip.frameReady()) emitFrame();
    }
  } else {
    g_nowUs += us;
  }
  if (g_chip.frameReady()) emitFrame();
  pace();
}

// ---- Arduino core -------------------------------------------------------------

unsigned long millis() { return (unsigned long)(g_nowUs / 1000); }
unsigned long micros() { return (unsigned long)g_nowUs; }
void delay(unsigned long ms) {
  // Advance in slices so real-time knobs and scroll keep moving during long delays.
  while (ms) {
    unsigned long s = ms > 10 ? 10 : ms;
    simAdvance(s * 1000.0);
    ms -= s;
  }
}
void delayMicroseconds(unsigned int us) { simAdvance(us); }
void yield() {}
void pinMode(uint8_t, uint8_t) {}
void digitalWrite(uint8_t, uint8_t) {}
int digitalRead(uint8_t) { return LOW; }

long map(long x, long in_min, long in_max, long out_min, long out_max) {
  if (in_max == in_min) return out_min;
  return (x - in_min) * (out_max - out_min) / (in_max - in_min) + out_min;
}

static uint32_t nextRandom() { // xorshift32, deterministic per seed
  uint32_t x = g_rng ? g_rng : 1;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  return g_rng = x;
}
long random(long howbig) { return howbig <= 0 ? 0 : (long)(nextRandom() % (uint32_t)howbig); }
long random(long howsmall, long howbig) { return howsmall >= howbig ? howsmall : howsmall + random(howbig - howsmall); }
void randomSeed(unsigned long seed) { if (seed) g_rng = (uint32_t)seed; }

size_t HardwareSerial::write(uint8_t c) {
  if (c == '\n') {
    flush();
  } else if (c != '\r') {
    line_ += (char)c;
  }
  return 1;
}
void HardwareSerial::flush() {
  if (line_.empty()) return;
  // ::printf, not the inherited Print::printf (which would print into Serial itself).
  std::string out = "L " + line_ + "\n";
  line_.clear();
  fwrite(out.data(), 1, out.size(), stdout);
  if (g_realtime) fflush(stdout);
}

// ---- I2C bus ------------------------------------------------------------------

size_t TwoWire::write(uint8_t b) {
  if (len_ >= I2C_BUFFER_LENGTH) { overflow_ = true; return 0; }
  buf_[len_++] = b;
  return 1;
}
size_t TwoWire::write(const uint8_t *data, size_t n) {
  size_t k = 0;
  while (n--) k += write(*data++);
  return k;
}
uint8_t TwoWire::endTransmission(bool) {
  // Bus time: start + address byte + data bytes at 9 clocks each + stop, plus driver overhead.
  double us = ((double)(len_ + 1) * 9 + 2) * 1e6 / clock_ + kI2cTxnOverheadUs;
  uint8_t rc = 2; // NACK on address: no other I2C device is emulated
  if (addr_ == kOledAddress) {
    g_chip.i2cWrite(buf_, len_);
    rc = 0;
  }
  len_ = 0;
  g_busUs += us;
  simAdvance(us);
  return overflow_ ? 1 : rc;
}

// ---- main ---------------------------------------------------------------------

int main(int argc, char **argv) {
#ifdef _WIN32
  _setmode(_fileno(stdout), _O_BINARY);
#endif
  static char outBuf[1 << 16];
  setvbuf(stdout, outBuf, _IOFBF, sizeof outBuf);

  bool list = false;
  std::vector<std::pair<std::string, float>> sets;
  for (int a = 1; a < argc; ++a) {
    std::string arg = argv[a];
    auto next = [&]() -> std::string {
      if (a + 1 >= argc) { usage(); exit(2); }
      return argv[++a];
    };
    if (arg == "--list") list = true;
    else if (arg == "--scene") g_scene = next();
    else if (arg == "--realtime") g_realtime = true;
    else if (arg == "--duration") g_endUs = atof(next().c_str()) * 1000.0;
    else if (arg == "--seed") g_rng = (uint32_t)strtoul(next().c_str(), nullptr, 10);
    else if (arg == "--set") {
      std::string kv = next();
      size_t eq = kv.find('=');
      if (eq == std::string::npos) { usage(); return 2; }
      sets.push_back({kv.substr(0, eq), (float)atof(kv.c_str() + eq + 1)});
    } else { usage(); return 2; }
  }

  if (list) {
    for (auto &s : scenes()) printf("S %s\t%s\n", s.name.c_str(), s.description.c_str());
    for (auto &k : knobs())
      printf("V %s %s %g %g %g %s\n", k.scene.c_str(), k.name.c_str(), k.min, k.max, k.def, k.unit.c_str());
    fflush(stdout);
    return 0;
  }

  const Scene *scene = nullptr;
  for (auto &s : scenes())
    if (s.name == g_scene) scene = &s;
  if (!scene) {
    fprintf(stderr, "unknown scene '%s'; run with --list\n", g_scene.c_str());
    return 2;
  }

  for (auto &kv : sets) {
    bool found = false;
    for (auto &k : knobs())
      if (k.name == kv.first) { k.value = kv.second; found = true; }
    if (!found) fprintf(stderr, "warning: unknown knob '%s'\n", kv.first.c_str());
  }

  printf("I scene %s\n", scene->name.c_str());
  for (auto &k : knobs())
    if (k.scene == "*" || k.scene == scene->name)
      printf("V %s %s %g %g %g %s\n", k.scene.c_str(), k.name.c_str(), k.min, k.max, k.value, k.unit.c_str());
  fflush(stdout);

  if (g_realtime) std::thread(stdinReader).detach();
  g_wallStart = std::chrono::steady_clock::now();

  applyKnobs();
  Serial.begin(115200);
  simSketchSetup(); // the firmware's init_oled()
  scene->setup();
  for (;;) {
    applyKnobs();
    scene->loop();
    simAdvance(kLoopUs);
    if (g_chip.dirty()) emitFrame();
  }
}
