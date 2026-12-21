// PC harness for the JD eyes emote engine: compiles firmware/wave_rover/eyes_emote.h unchanged and prints what the
// 18 LEDs would show, step by step, after the same rounding and write budget the firmware uses.
//
//   eyes_sim emote <id> <seconds> <seed>        one emote held by hand (blends in from dark)
//   eyes_sim cycle <seconds_each> <seed>        all 22 in turn, to see the blends
//   eyes_sim tour <seed>                        auto emote through a scripted day (drive, bump, link loss, sleep,
//                                               picked up and set down...)
//   eyes_sim idle <seconds> <seed>              auto emote, rover sitting still
//   eyes_sim company <seconds> <seed>           sitting still, a person in view for 400 s then gone 400 s, repeating
//                                               (radar sees somebody throughout)
//   eyes_sim flash <seconds> <seed>             light flashes asked for by hand as fast as they are accepted
//
// One line per step: <ms> <emote id> <54 octal digits: r g b for LEDs 0..17> <LEDs written> <light mA> <flash> <why>
// <light mA> is the current wanted on the AS7341 board's white LEDs (0 = off), <flash> the pattern playing or "-".
#include <stdio.h>
#include <stdlib.h>
#include "../wave_rover/eyes_emote.h"

static uint16_t shown[18];
static uint8_t waitq[18];
static uint32_t nowMs = 0;

static uint8_t flashWas = 0;     // the pattern that set emoFlash.ma in the step just run

static uint8_t step(const EmoIn& in, float dt) {
  uint8_t id = emoStep(in, dt);
  flashWas = emoFlash.ma ? (emoFlash.kind ? emoFlash.kind : flashWas) : emoFlash.kind;
  return id;
}

static void out(uint8_t id) {
  uint16_t want[18]; uint8_t picks[18];
  emoQuantize(shown, want);
  int n = emoPickWrites(shown, want, waitq, EMO_WRITE_BUDGET, picks);
  for (int k = 0; k < n; k++) { shown[picks[k]] = want[picks[k]]; }
  char line[64];
  for (int i = 0; i < 18; i++) {
    uint16_t c = shown[i] == 0xFFFF ? 0 : shown[i];
    line[3 * i] = (char)('0' + ((c >> 6) & 7)); line[3 * i + 1] = (char)('0' + ((c >> 3) & 7)); line[3 * i + 2] = (char)('0' + (c & 7));
  }
  line[54] = 0;
  printf("%u %d %s %d %d %s %s\n", (unsigned)nowMs, (int)id, line, n, (int)emoFlash.ma,
         flashWas ? FL_NAME[flashWas] : "-", emoWhy());
}

static void idleIn(EmoIn& in) {
  memset(&in, 0, sizeof(in));
  in.sinceCmdMs = 200; in.volts = 12.3f;
}

int main(int argc, char** argv) {
  if (argc < 2) { fprintf(stderr, "usage: eyes_sim emote|cycle|tour|idle|flash ...\n"); return 2; }
  const char* mode = argv[1];
  const float dt = EMO_TICK_MS * 0.001f;
  for (int i = 0; i < 18; i++) { shown[i] = 0; }
  if (!strcmp(mode, "emote") && argc >= 5) {
    int id = atoi(argv[2]); float secs = (float)atof(argv[3]);
    emoInit((uint32_t)strtoul(argv[4], 0, 10)); emoAutoInit();
    emoAuto.on = false; emoManual(id, -1);
    EmoIn in; idleIn(in);
    for (float t = 0; t < secs; t += dt, nowMs += EMO_TICK_MS) { emoImuFeed(0, 0, 980, 0, 0, 0, dt); out(step(in, dt)); }
    return 0;
  }
  if (!strcmp(mode, "cycle") && argc >= 4) {
    float each = (float)atof(argv[2]);
    emoInit((uint32_t)strtoul(argv[3], 0, 10)); emoAutoInit();
    emoAuto.on = false;
    EmoIn in; idleIn(in);
    for (int id = 1; id <= EMO_COUNT; id++) {
      emoManual(id, -1);
      for (float t = 0; t < each; t += dt, nowMs += EMO_TICK_MS) { emoImuFeed(0, 0, 980, 0, 0, 0, dt); out(step(in, dt)); }
    }
    return 0;
  }
  if (!strcmp(mode, "idle") && argc >= 4) {
    float secs = (float)atof(argv[2]);
    emoInit((uint32_t)strtoul(argv[3], 0, 10)); emoAutoInit();
    EmoIn in; idleIn(in);
    for (float t = 0; t < secs; t += dt, nowMs += EMO_TICK_MS) { emoImuFeed(0, 0, 980, 0, 0, 0, dt); out(step(in, dt)); }
    return 0;
  }
  if (!strcmp(mode, "company") && argc >= 4) {   // sitting still; a person in view, then gone, then back, and so on
    float secs = (float)atof(argv[2]);
    emoInit((uint32_t)strtoul(argv[3], 0, 10)); emoAutoInit();
    for (float t = 0; t < secs; t += dt, nowMs += EMO_TICK_MS) {
      EmoIn in; idleIn(in);
      bool there = fmodf(t, 800.0f) < 400.0f;                  // in view for 400 s, then 400 s alone
      if (there) { in.amgFresh = true; in.amgHotC = 6.5f; in.amgX = 0.3f; in.amgY = -0.2f; }
      in.radFresh = true; in.radPresent = true;                // radar says somebody is about the whole time
      emoImuFeed(0, 0, 980, 0, 0, 0, dt); out(step(in, dt));
    }
    return 0;
  }
  if (!strcmp(mode, "flash") && argc >= 4) {
    float secs = (float)atof(argv[2]);
    emoInit((uint32_t)strtoul(argv[3], 0, 10)); emoAutoInit();
    EmoIn in; idleIn(in);
    for (float t = 0; t < secs; t += dt, nowMs += EMO_TICK_MS) {
      emoFlashPlay(1 + (int)(emoRand() % FL_COUNT), 1.0f);     // refused while one plays or has just ended
      emoImuFeed(0, 0, 980, 0, 0, 0, dt); out(step(in, dt));
    }
    return 0;
  }
  if (!strcmp(mode, "tour") && argc >= 3) {
    emoInit((uint32_t)strtoul(argv[2], 0, 10)); emoAutoInit();
    uint32_t lastCmd = 0; bool cmds = true;
    for (float t = 0; t < 735.0f; t += dt, nowMs += EMO_TICK_MS) {
      EmoIn in; idleIn(in);
      float ax = 0, ay = 0, az = 980, gyro = 0;
      float l = 0, r = 0;
      if (t >= 25 && t < 40)   { l = 0.40f + 0.2f * sinf(t); r = 0.40f - 0.2f * sinf(t); }    // cruising, weaving
      if (t >= 40 && t < 46)   { l = r = 0.95f; }                                              // flat out
      if (t >= 46 && t < 52)   { l = r = -0.35f; }                                             // reversing
      if (t >= 52 && t < 59)   { l = -0.7f; r = 0.7f; }                                        // spinning on the spot
      if (t >= 62 && t < 62.05f) { ax = 900; }                                                 // one bump
      if ((t >= 70 && t < 70.05f) || (t >= 71.5f && t < 71.55f) || (t >= 73 && t < 73.05f)) { ax = 900; }   // three bumps
      if (t >= 82 && t < 84)   { gyro = 60; }                                                  // turned round by hand
      if (t >= 92 && t < 94)   { gyro = 300; }                                                 // shaken
      if (t >= 102 && t < 106) { az = -980; }                                                  // upside down
      if (t >= 112 && t < 125) { l = r = 0.4f; }                                               // driving...
      cmds = !(t >= 118 && t < 290);                                                           // ...and the link drops
      if (t >= 295 && t < 306) { l = r = 0.3f; in.tofFresh = true; in.tofMm = 90; in.tofX = 0.6f; }   // pushing a wall
      if (t >= 312 && t < 322) { in.amgFresh = true; in.amgHotC = 6.5f; in.amgX = -0.7f; in.amgY = -0.3f; }   // a person
      if (t >= 326 && t < 330) { in.radFresh = true; in.radPresent = true; }                   // radar only
      if (t >= 334 && t < 362) { in.volts = 10.2f; }                                           // low battery
      if (t >= 367 && t < 369) { ax = 500; ay = 850; az = 0; }                                 // tipped on its side
      // 369..700: left alone -> sleepy -> asleep;  700: driven again
      if (t >= 700 && t < 710) { l = r = 0.3f; }
      // 714: picked up (pushed up, slowing at the top), held and turned a little in the hand, lowered, set down at 720.3
      if (t >= 714 && t < 714.3f) { az = 980 + 350; gyro = 8; }
      if (t >= 714.3f && t < 714.6f) { az = 980 - 250; gyro = 10; }
      if (t >= 714.6f && t < 720.3f) {
        ax = 150 + 70 * sinf(9.1f * t); ay = 40 * sinf(6.3f * t); az = 965 + 30 * sinf(11.7f * t); gyro = 12 + 6 * sinf(2.3f * t);
      }
      if (t >= 720.3f && t < 720.34f) { ax = 200; az = 980 + 600; gyro = 25; }                // touching down
      if (cmds) { lastCmd = nowMs; }
      bool hb = (nowMs - lastCmd) > 3000;
      if (hb) { l = r = 0; }
      in.l = l; in.r = r; in.sinceCmdMs = nowMs - lastCmd; in.hbTimeout = hb;
      emoImuFeed(ax, ay, az, gyro, 0, 0, dt);
      out(step(in, dt));
    }
    return 0;
  }
  fprintf(stderr, "bad arguments\n");
  return 2;
}
