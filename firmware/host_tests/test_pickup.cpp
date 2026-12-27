// Picked up or not (emoAutoStep() in firmware/wave_rover/eyes_emote.h, unchanged), on two recordings made on the unit on
// 2026-12-27 by polling T:126 (17..25 samples a second): three slow lifts, and one minute of knocks, pushes, turns and
// fiddling with all four wheels on the floor. data/*.csv: ms, ax, ay, az (mg), gx, gy, gz (deg/s), one line per sample.
// The board sees a sample every 10 ms, so the lines are joined up to that; jolts between polls are not in them.
#include <cstdio>
#include <string>
#include <vector>
#include "../wave_rover/eyes_emote.h"

static int bad = 0;
static void check(bool ok, const char* what) {
  if (!ok) { bad++; printf("  FAIL %s\n", what); }
}

struct Sample { float t, v[6]; };
struct Hold { float up, down; };

static std::vector<Sample> load(const char* name) {
  std::string path = __FILE__;
  path = path.substr(0, path.find_last_of("/\\") + 1) + "data/" + name;
  std::vector<Sample> out;
  FILE* f = fopen(path.c_str(), "r");
  if (!f) { return out; }
  Sample s;
  while (fscanf(f, "%f,%f,%f,%f,%f,%f,%f", &s.t, &s.v[0], &s.v[1], &s.v[2], &s.v[3], &s.v[4], &s.v[5]) == 7) {
    s.t *= 0.001f;
    out.push_back(s);
  }
  fclose(f);
  return out;
}

// Runs the engine over the samples, wheels at `wheels`, and returns when it said "picked up".
static std::vector<Hold> replay(const std::vector<Sample>& s, float wheels = 0) {
  std::vector<Hold> holds;
  if (s.size() < 2) { return holds; }
  emoInit(1); emoAutoInit();
  memset(&emoImu, 0, sizeof(emoImu));
  EmoIn in; memset(&in, 0, sizeof(in));
  in.volts = 12.0f; in.sinceCmdMs = 200; in.l = in.r = wheels;
  bool was = false;
  size_t j = 0;
  int ticks = (int)((s.back().t - s[0].t) * 100.0f);
  for (int i = 0; i < ticks; i++) {
    float t = s[0].t + i * 0.01f;
    while (j + 2 < s.size() && s[j + 1].t < t) { j++; }
    float u = (t - s[j].t) / (s[j + 1].t - s[j].t), v[6];
    for (int k = 0; k < 6; k++) { v[k] = s[j].v[k] + (s[j + 1].v[k] - s[j].v[k]) * u; }
    emoImuFeed(v[0], v[1], v[2], v[3], v[4], v[5], 0.01f);
    if (i % 4 != 3) { continue; }
    emoStep(in, EMO_TICK_MS * 0.001f);
    if (emoAuto.held && !was) { holds.push_back({t, 1e9f}); }
    if (!emoAuto.held && was) { holds.back().down = t; }
    was = emoAuto.held;
  }
  return holds;
}

// Level for 10 s, tipped over to `deg` in one second, then left there without a tremor.
static std::vector<Sample> tippedAndLeft(float deg) {
  std::vector<Sample> s;
  for (int i = 0; i < 2000; i++) {
    float t = i * 0.01f, a = emoClamp(t - 10.0f, 0.0f, 1.0f) * deg / 57.2958f;
    bool turning = t > 10.0f && t < 11.0f;
    s.push_back({t, {980.0f * sinf(a), 0, 980.0f * cosf(a), 0, turning ? deg : 0.0f, 0}});
  }
  return s;
}

int main() {
  std::vector<Sample> slow = load("pickup_slow_lifts.csv"), floor = load("pickup_floor_handling.csv");
  check(slow.size() > 1000 && floor.size() > 800, "the recordings load");

  std::vector<Hold> h = replay(slow);
  check(h.size() == 3, "three slow lifts: three pick-ups");
  if (h.size() == 3) {
    check(h[0].up > 8.0f && h[0].up < 10.5f && h[0].down < 16.5f, "first slow lift");
    check(h[1].up > 21.2f && h[1].up < 24.5f && h[1].down < 28.0f, "second slow lift, tipped 9 deg only (missed before)");
    check(h[2].up > 29.5f && h[2].up < 31.5f && h[2].down < 36.0f, "third slow lift");
  }
  check(replay(floor).empty(), "knocked, pushed, turned and pressed on the floor: not picked up");
  check(replay(slow, 0.3f).empty(), "nothing counts while the wheels are driven");
  check(replay(tippedAndLeft(4.0f)).empty(), "tipped 4 deg: not picked up");
  check(replay(tippedAndLeft(8.0f)).size() <= 1 && !emoAuto.held, "left still at 8 deg: not held for good");

  printf("pickup: %s\n", bad ? "FAILED" : "all passed");
  return bad ? 1 : 0;
}
