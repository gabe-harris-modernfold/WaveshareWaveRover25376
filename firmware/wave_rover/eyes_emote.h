// JD RGB Eyes emote engine: 22 procedural emotes that blend into each other. Project addition, see CHANGES.md.
//
// This file is plain C++ (no Arduino calls), so the PC simulator (firmware/eyes_sim) compiles the same code.
// The Arduino side (timing, I2C writes, {"T":154}) is eyes_emote_ctrl.h.
//
// How a face is made:
//   An emote is not a list of frames. It is a POSE, a set of numbers: an eye shape (9 brightness values per eye), two
//   colours, how much of a moving bright pupil there is, lid droop, breathing depth and rate, blink rate, and a
//   weight for each of 13 effects (sparkle, orbit, sweep, heartbeat, tear, spiral, drain, flicker, zzz, ripple, wave,
//   nodding off, alarm). Changing emote blends every one of those numbers from the old pose to the new one, so any emote
//   fades into any other with no jump, and two effects overlap while one fades out and the other fades in.
//   About half of the changes also blink at the midpoint, the way a face does.
//   On top of the pose run parts that are random and never line up: gaze (saccades to random targets, eased by a
//   spring, so the pupil slides between LEDs through brightness), blinks (normal, slow, double), breathing whose
//   rate drifts, colour drifting between the two pose colours per LED, small gestures (glance, look around, squint,
//   widen, wink, eye roll, nod, head tilt, swell), and morphs between two or three shapes of the same emote.
//   None of the periods are tied to each other, so a face does not visibly repeat.
// Brightness: each LED has 8 levels per channel (0..7). The engine works in 0..1 and rounds with hysteresis
//   (emoQuantize), so a value resting between two levels does not chatter. Fades therefore step through up to 7
//   levels; a slow fade is one step every 60 ms or so.
// Auto emote (on at boot): emoAutoStep() picks the emote from what the rover is doing (see emoAutoStep).
// Light flashes: short patterns on the white LEDs of the AS7341 spectral board. Auto emote fires them only for its
//   "sparkle" moments, now and then, sparkling for somebody in view. See "light flashes" below.
// Picked up: while the rover is off the ground (lifted, carried, dropped) auto emote shows flashing red crosses
//   ("alarmed") over everything else, until it is set down again.
//   See "picked up and set down" in emoAutoStep.
//
// Layout assumed (the same as tof_eyes.h, not fully checked on the unit): LEDs 0..8 are the eye on the viewer's left,
// 9..17 the eye on the viewer's right, each row-major from the top-left as seen from the front.
// Gaze x is in the viewer's view: +1 is the viewer's right, which is the rover's left. Gaze y: +1 is down.

#ifndef EYES_EMOTE_H
#define EYES_EMOTE_H

#include <stdint.h>
#include <math.h>
#include <string.h>

#define EMO_COUNT 22          // emote ids 1..22; 0 is "none" (dark)
#define EMO_GAMMA 1.0f        // level = 7 * v^gamma. 1.0 = straight. Not tuned on the unit.
#define EMO_PI 3.14159265f
#define EMO_TICK_MS 40        // one engine step: 25 per second
#define EMO_WRITE_BUDGET 8    // most LEDs written in one step (about 0.3 ms of I2C each at 100 kHz)

enum {
  EMO_NONE = 0, EMO_CALM, EMO_HAPPY, EMO_EXCITED, EMO_LOVE, EMO_CURIOUS, EMO_THINKING, EMO_SCANNING, EMO_FOCUSED,
  EMO_SURPRISED, EMO_STARTLED, EMO_WARY, EMO_FRUSTRATED, EMO_ANGRY, EMO_SAD, EMO_SLEEPY, EMO_ASLEEP, EMO_DIZZY,
  EMO_TIRED, EMO_CONFUSED, EMO_DETERMINED, EMO_ALARMED, EMO_SPARKLE
};

static const char* const EMO_NAME[EMO_COUNT + 1] = {
  "none", "calm", "happy", "excited", "love", "curious", "thinking", "scanning", "focused", "surprised", "startled",
  "wary", "frustrated", "angry", "sad", "sleepy", "asleep", "dizzy", "tired", "confused", "determined", "alarmed", "sparkle"
};

enum { FX_SPARKLE, FX_ORBIT, FX_SWEEP, FX_HEART, FX_TEAR, FX_SPIRAL, FX_DRAIN, FX_FLICKER, FX_ZZZ, FX_PULSE, FX_WAVE,
       FX_NOD, FX_ALARM, FX_N };

enum { G_GLANCE = 1, G_LOOK = 2, G_SQUINT = 4, G_WIDEN = 8, G_WINK = 16, G_ROLL = 32, G_NOD = 64, G_TILT = 128,
       G_SWELL = 256, G_MORPH = 512, G_SWAP = 1024 };

// ---------------------------------------------------------------- small maths
static inline float emoClamp(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
static inline float emoLerp(float a, float b, float k) { return a + (b - a) * k; }
static inline float emoSmooth(float x) { x = emoClamp(x, 0.0f, 1.0f); return x * x * (3.0f - 2.0f * x); }
static inline float emoGauss(float d, float sigma) { return expf(-(d * d) / (2.0f * sigma * sigma)); }
static inline float emoTrap(float u, float edge) { return emoSmooth(u / edge) * emoSmooth((1.0f - u) / edge); }

static uint32_t emoRngS = 0x2545F491u;
static uint32_t emoSalt = 0;
static inline uint32_t emoRand() {
  uint32_t x = emoRngS; x ^= x << 13; x ^= x >> 17; x ^= x << 5; emoRngS = x; return x;
}
static inline float emoFrand() { return (float)(emoRand() >> 8) * (1.0f / 16777216.0f); }
static inline float emoRange(float lo, float hi) { return lo + (hi - lo) * emoFrand(); }
static inline bool emoChance(float p) { return emoFrand() < p; }
static inline float emoExp(float mean, float lo, float hi) {      // waiting time with a random spread
  return emoClamp(-mean * logf(1.0f - 0.999f * emoFrand()), lo, hi);
}
static inline uint32_t emoHash(uint32_t x) {
  x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16; return x;
}
// Smooth noise, 0..1, a different curve for each channel ch (and each boot, through emoSalt).
static float emoNoise(uint32_t ch, float t) {
  float f = floorf(t);
  uint32_t i = (uint32_t)(int32_t)f;
  float u = t - f; u = u * u * (3.0f - 2.0f * u);
  float a = (float)(emoHash(i * 0x9E3779B1u + ch * 0x85EBCA77u + emoSalt) >> 8) * (1.0f / 16777216.0f);
  float b = (float)(emoHash((i + 1u) * 0x9E3779B1u + ch * 0x85EBCA77u + emoSalt) >> 8) * (1.0f / 16777216.0f);
  return a + (b - a) * u;
}

// ---------------------------------------------------------------- pose
// Every member is a float, so two poses blend member by member (emoPoseLerp).
struct EmoPose {
  float shape[18];    // brightness of each LED, 0..1
  float a[3], b[3];   // the two colours the LEDs drift between
  float colMix;       // how far toward b the drift goes, 0..1
  float bright;       // overall brightness, 0..1
  float breathAmp;    // depth of the breathing dip, 0..1
  float breathHz;     // breaths per second
  float spot;         // 0 = flat shape, 1 = a bright pupil that moves inside the shape
  float spotSize;     // pupil radius in LED pitches
  float gazeRange;    // how far the wandering gaze goes, 0..1
  float gazeRate;     // new gaze targets per second
  float gazeY;        // where the gaze rests, +1 = down
  float lidTop;       // 0 open .. 1 closed (droop from the top)
  float blinkRate;    // blinks per second
  float shimmer;      // per-LED brightness wobble, 0..1
  float jitter;       // gaze shake, 0..1
  float googly;       // 0 = eyes move together, 1 = each eye wanders on its own
  float tempo;        // speed of the effects
  float fx[FX_N];     // effect weights
};
#define EMO_POSE_N (sizeof(EmoPose) / sizeof(float))

struct EmoMeta {       // per-emote values that are not blended
  float gestureRate;   // gestures per second
  uint16_t gestures;   // G_* bits allowed
  float fadeMs;        // nominal time to blend in
  float flash;         // brightness kick on entry, 0..1
  uint8_t variants;    // shapes to morph between
  bool asym;           // the two eyes differ
};

static void emoPoseLerp(EmoPose& out, const EmoPose& p, const EmoPose& q, float k) {
  const float* a = (const float*)&p; const float* b = (const float*)&q; float* o = (float*)&out;
  for (unsigned i = 0; i < EMO_POSE_N; i++) { o[i] = a[i] + (b[i] - a[i]) * k; }
}

// l: the eye on the viewer's left, 9 digits '0'..'9', row-major from the top-left. r: the other eye, or NULL to
// mirror l. flip mirrors the whole face left to right.
static void emoShape(EmoPose& p, const char* l, const char* r, bool flip) {
  float e[18];
  for (int i = 0; i < 9; i++) {
    int row = i / 3, col = i % 3;
    e[i] = (float)(l[i] - '0') / 9.0f;
    e[9 + i] = r ? (float)(r[i] - '0') / 9.0f : (float)(l[row * 3 + (2 - col)] - '0') / 9.0f;
  }
  for (int i = 0; i < 18; i++) {
    int eye = i / 9, row = (i % 9) / 3, col = i % 3;
    p.shape[i] = flip ? e[(1 - eye) * 9 + row * 3 + (2 - col)] : e[i];
  }
}

#define EMO_RGB(dst, r, g, bl) do { (dst)[0] = (r); (dst)[1] = (g); (dst)[2] = (bl); } while (0)

// The 22 emotes. variant picks one of the emote's shapes; flip mirrors the face.
static void emoBuild(int id, int variant, bool flip, EmoPose& p, EmoMeta& m) {
  memset(&p, 0, sizeof(p));
  EMO_RGB(p.a, 1, 1, 1); EMO_RGB(p.b, 1, 1, 1);
  p.bright = 1.0f; p.breathAmp = 0.12f; p.breathHz = 0.25f; p.spotSize = 0.7f; p.gazeRange = 0.6f;
  p.gazeRate = 0.5f; p.blinkRate = 0.22f; p.shimmer = 0.08f; p.tempo = 1.0f;
  m.gestureRate = 0.12f; m.gestures = G_SQUINT | G_SWELL; m.fadeMs = 500; m.flash = 0; m.variants = 1; m.asym = false;
  const char* L = "000000000"; const char* R = 0;
  int v = variant;
  switch (id) {
  case EMO_CALM:        // resting and attentive: a soft round eye whose pupil wanders
    m.variants = 3; v %= 3; L = v == 0 ? "595999595" : (v == 1 ? "494999494" : "999999999");
    EMO_RGB(p.a, 0.0f, 0.62f, 0.72f); EMO_RGB(p.b, 0.05f, 0.30f, 1.0f); p.colMix = 0.45f;
    p.spot = 0.75f; p.spotSize = 0.75f; p.gazeRange = 0.8f; p.gazeRate = 0.45f; p.breathAmp = 0.15f; p.breathHz = 0.22f;
    p.blinkRate = 0.25f; m.gestureRate = 0.16f; m.fadeMs = 600;
    m.gestures = G_GLANCE | G_LOOK | G_SQUINT | G_WIDEN | G_ROLL | G_NOD | G_TILT | G_SWELL | G_MORPH;
    break;
  case EMO_HAPPY:       // smiling arches with a wave of light running through them
    m.variants = 2; v %= 2; L = v == 0 ? "090909000" : "999909000";
    EMO_RGB(p.a, 1.0f, 0.72f, 0.0f); EMO_RGB(p.b, 1.0f, 0.42f, 0.0f); p.colMix = 0.5f;
    p.breathAmp = 0.18f; p.breathHz = 0.5f; p.shimmer = 0.12f; p.blinkRate = 0.2f;
    p.fx[FX_WAVE] = 0.5f; p.fx[FX_SPARKLE] = 0.25f; m.gestureRate = 0.22f;
    m.gestures = G_SQUINT | G_WINK | G_TILT | G_SWELL | G_MORPH;
    break;
  case EMO_EXCITED:     // wide, sparkling, colours racing
    m.variants = 3; v %= 3; L = v == 0 ? "999999999" : (v == 1 ? "909090909" : "090999090");
    EMO_RGB(p.a, 1.0f, 0.8f, 0.0f); EMO_RGB(p.b, 1.0f, 0.1f, 0.7f); p.colMix = 1.0f;
    p.breathAmp = 0.2f; p.breathHz = 1.4f; p.spot = 0.3f; p.gazeRange = 0.9f; p.gazeRate = 1.6f; p.shimmer = 0.25f;
    p.jitter = 0.25f; p.blinkRate = 0.45f; p.tempo = 1.6f; p.fx[FX_SPARKLE] = 1.0f; p.fx[FX_WAVE] = 0.5f;
    m.gestureRate = 0.5f; m.fadeMs = 300; m.flash = 0.4f;
    m.gestures = G_GLANCE | G_LOOK | G_WIDEN | G_WINK | G_ROLL | G_SWELL | G_MORPH;
    break;
  case EMO_LOVE:        // hearts beating lub-dub
    m.variants = 2; v %= 2; L = v == 0 ? "909999090" : "999999090";
    EMO_RGB(p.a, 1.0f, 0.0f, 0.3f); EMO_RGB(p.b, 1.0f, 0.2f, 0.1f); p.colMix = 0.5f;
    p.breathAmp = 0.05f; p.blinkRate = 0.15f; p.fx[FX_HEART] = 1.0f; p.fx[FX_SPARKLE] = 0.18f;
    m.gestureRate = 0.15f; m.fadeMs = 700; m.gestures = G_WINK | G_SWELL | G_TILT | G_MORPH | G_SQUINT;
    break;
  case EMO_CURIOUS:     // one eye wide, one narrowed, quick looks around; the wide eye swaps sides
    m.variants = 2; v %= 2; m.asym = true;
    L = "999999999"; R = v == 0 ? "050595050" : "000999000";
    EMO_RGB(p.a, 0.0f, 1.0f, 0.55f); EMO_RGB(p.b, 0.15f, 0.55f, 1.0f); p.colMix = 0.5f;
    p.spot = 0.85f; p.spotSize = 0.6f; p.gazeRange = 1.0f; p.gazeRate = 1.1f; p.blinkRate = 0.3f;
    m.gestureRate = 0.4f; m.fadeMs = 450;
    m.gestures = G_GLANCE | G_LOOK | G_WIDEN | G_NOD | G_TILT | G_SWAP | G_MORPH | G_ROLL;
    break;
  case EMO_THINKING:    // a dim ring with a bright dot circling it, now and then turning back
    m.variants = 2; v %= 2; L = v == 0 ? "333303333" : "222202222";
    EMO_RGB(p.a, 0.55f, 0.2f, 1.0f); EMO_RGB(p.b, 0.15f, 0.45f, 1.0f); p.colMix = 0.6f;
    p.breathAmp = 0.1f; p.breathHz = 0.3f; p.blinkRate = 0.15f; p.fx[FX_ORBIT] = 1.0f;
    m.gestureRate = 0.14f; m.fadeMs = 550; m.gestures = G_SQUINT | G_TILT | G_SWELL | G_MORPH;
    break;
  case EMO_SCANNING:    // a bar of light sweeping across both eyes, with pauses and double takes
    m.variants = 2; v %= 2; L = v == 0 ? "222222222" : "000333000";
    EMO_RGB(p.a, 0.1f, 1.0f, 0.2f); EMO_RGB(p.b, 0.6f, 1.0f, 0.0f); p.colMix = 0.4f;
    p.shimmer = 0.1f; p.blinkRate = 0.1f; p.fx[FX_SWEEP] = 1.0f;
    m.gestureRate = 0.12f; m.gestures = G_SQUINT | G_SWELL | G_MORPH | G_TILT;
    break;
  case EMO_FOCUSED:     // narrowed, a sharp bright pupil locked on, a ripple going out now and then
    m.variants = 2; v %= 2; L = v == 0 ? "090999090" : "050999050";
    EMO_RGB(p.a, 0.55f, 1.0f, 1.0f); EMO_RGB(p.b, 0.0f, 0.55f, 1.0f); p.colMix = 0.35f;
    p.spot = 1.0f; p.spotSize = 0.5f; p.gazeRange = 0.35f; p.gazeRate = 0.7f; p.breathAmp = 0.06f; p.blinkRate = 0.12f;
    p.fx[FX_PULSE] = 0.45f; m.gestureRate = 0.15f; m.fadeMs = 400;
    m.gestures = G_SQUINT | G_GLANCE | G_NOD | G_SWELL | G_MORPH;
    break;
  case EMO_SURPRISED:   // white rings, wide, a flash and a ripple on entry
    m.variants = 2; v %= 2; L = v == 0 ? "999909999" : "999999999";
    EMO_RGB(p.a, 1.0f, 1.0f, 1.0f); EMO_RGB(p.b, 0.55f, 0.85f, 1.0f); p.colMix = 0.4f;
    p.breathAmp = 0.05f; p.blinkRate = 0.05f; p.jitter = 0.08f; p.fx[FX_PULSE] = 0.8f;
    m.gestureRate = 0.25f; m.fadeMs = 140; m.flash = 0.6f; m.gestures = G_WIDEN | G_SWELL | G_MORPH | G_GLANCE;
    break;
  case EMO_STARTLED:    // a white flash, then orange, shaking, glancing everywhere
    m.variants = 2; v %= 2; L = v == 0 ? "999999999" : "999909999";
    EMO_RGB(p.a, 1.0f, 0.5f, 0.0f); EMO_RGB(p.b, 1.0f, 0.9f, 0.5f); p.colMix = 1.0f;
    p.spot = 0.5f; p.gazeRange = 1.0f; p.gazeRate = 3.0f; p.jitter = 1.0f; p.shimmer = 0.3f; p.blinkRate = 0.6f;
    p.tempo = 2.2f; p.fx[FX_FLICKER] = 0.5f; p.fx[FX_PULSE] = 0.6f;
    m.gestureRate = 0.8f; m.fadeMs = 80; m.flash = 1.0f; m.gestures = G_GLANCE | G_LOOK | G_WIDEN;
    break;
  case EMO_WARY:        // slits, the pupil sliding slowly from side to side
    m.variants = 2; v %= 2; L = v == 0 ? "000999000" : "000999555";
    EMO_RGB(p.a, 1.0f, 0.55f, 0.0f); EMO_RGB(p.b, 1.0f, 0.8f, 0.1f); p.colMix = 0.4f;
    p.spot = 0.9f; p.spotSize = 0.55f; p.gazeRange = 1.0f; p.gazeRate = 0.8f; p.breathAmp = 0.08f; p.blinkRate = 0.18f;
    m.gestureRate = 0.35f; m.fadeMs = 400; m.gestures = G_GLANCE | G_LOOK | G_SQUINT | G_TILT | G_MORPH;
    break;
  case EMO_FRUSTRATED:  // slanted brows, huffing: deep fast breaths
    m.variants = 2; v %= 2; L = v == 0 ? "900990099" : "000990999";
    EMO_RGB(p.a, 1.0f, 0.28f, 0.0f); EMO_RGB(p.b, 1.0f, 0.55f, 0.0f); p.colMix = 0.5f;
    p.breathAmp = 0.35f; p.breathHz = 0.7f; p.shimmer = 0.15f; p.blinkRate = 0.3f;
    p.fx[FX_FLICKER] = 0.15f; p.fx[FX_WAVE] = 0.3f;
    m.gestureRate = 0.3f; m.fadeMs = 450; m.gestures = G_SQUINT | G_TILT | G_SWELL | G_MORPH;
    break;
  case EMO_ANGRY:       // red under hard brows, flickering like embers
    m.variants = 2; v %= 2; L = v == 0 ? "900990999" : "900090009";
    EMO_RGB(p.a, 1.0f, 0.0f, 0.0f); EMO_RGB(p.b, 1.0f, 0.3f, 0.0f); p.colMix = 0.6f;
    p.breathAmp = 0.25f; p.breathHz = 1.1f; p.shimmer = 0.35f; p.blinkRate = 0.12f; p.tempo = 1.5f;
    p.fx[FX_FLICKER] = 0.45f;
    m.gestureRate = 0.3f; m.fadeMs = 300; m.flash = 0.3f; m.gestures = G_SQUINT | G_SWELL | G_MORPH | G_TILT;
    break;
  case EMO_SAD:         // drooping, dim blue, a tear running down now and then
    m.variants = 2; v %= 2; L = v == 0 ? "000090999" : "009099999";
    EMO_RGB(p.a, 0.0f, 0.18f, 1.0f); EMO_RGB(p.b, 0.0f, 0.5f, 0.9f); p.colMix = 0.4f;
    p.bright = 0.7f; p.breathAmp = 0.2f; p.breathHz = 0.15f; p.blinkRate = 0.12f; p.tempo = 0.7f;
    p.spot = 0.45f; p.gazeRange = 0.5f; p.gazeRate = 0.25f; p.gazeY = 0.5f;
    p.fx[FX_TEAR] = 1.0f; p.fx[FX_WAVE] = 0.2f;
    m.gestureRate = 0.1f; m.fadeMs = 900; m.gestures = G_SQUINT | G_SWELL | G_MORPH | G_TILT;
    break;
  case EMO_SLEEPY:      // lids sinking, then a jerk awake; slow blinks
    m.variants = 2; v %= 2; L = v == 0 ? "595999595" : "494999494";
    EMO_RGB(p.a, 1.0f, 0.5f, 0.1f); EMO_RGB(p.b, 1.0f, 0.25f, 0.0f); p.colMix = 0.5f;
    p.bright = 0.7f; p.spot = 0.6f; p.gazeRange = 0.4f; p.gazeRate = 0.15f; p.gazeY = 0.4f; p.lidTop = 0.45f;
    p.breathAmp = 0.3f; p.breathHz = 0.16f; p.blinkRate = 0.3f; p.tempo = 0.6f; p.fx[FX_NOD] = 1.0f;
    m.gestureRate = 0.08f; m.fadeMs = 1200; m.gestures = G_SQUINT | G_NOD | G_SWELL | G_MORPH;
    break;
  case EMO_ASLEEP:      // closed eyes, deep slow breathing, a dim "z" drifting up
    m.variants = 2; v %= 2; L = v == 0 ? "000909090" : "000000999";
    EMO_RGB(p.a, 0.28f, 0.2f, 1.0f); EMO_RGB(p.b, 0.1f, 0.4f, 0.8f); p.colMix = 0.5f;
    p.bright = 0.55f; p.breathAmp = 0.55f; p.breathHz = 0.13f; p.blinkRate = 0.0f; p.shimmer = 0.03f; p.tempo = 0.5f;
    p.fx[FX_ZZZ] = 1.0f; p.fx[FX_WAVE] = 0.2f;
    m.gestureRate = 0.03f; m.fadeMs = 1800; m.gestures = G_SWELL | G_MORPH;
    break;
  case EMO_DIZZY:       // two arcs spinning round each eye in opposite directions, eyes not in step
    m.variants = 2; v %= 2; L = v == 0 ? "999909999" : "595909595";
    EMO_RGB(p.a, 1.0f, 0.0f, 1.0f); EMO_RGB(p.b, 0.0f, 1.0f, 0.45f); p.colMix = 1.0f;
    p.jitter = 0.3f; p.googly = 1.0f; p.shimmer = 0.15f; p.blinkRate = 0.35f; p.tempo = 1.2f;
    p.fx[FX_SPIRAL] = 1.0f;
    m.gestureRate = 0.3f; m.fadeMs = 350; m.gestures = G_WIDEN | G_SWELL | G_MORPH | G_TILT;
    break;
  case EMO_TIRED:       // low battery: the eye drains row by row like a gauge, then pulses dim red
    m.variants = 2; v %= 2; L = v == 0 ? "999999999" : "595999595";
    EMO_RGB(p.a, 1.0f, 0.06f, 0.0f); EMO_RGB(p.b, 1.0f, 0.3f, 0.0f); p.colMix = 0.35f;
    p.bright = 0.6f; p.lidTop = 0.2f; p.breathAmp = 0.3f; p.breathHz = 0.2f; p.blinkRate = 0.2f; p.tempo = 0.7f;
    p.fx[FX_DRAIN] = 1.0f; p.fx[FX_FLICKER] = 0.12f;
    m.gestureRate = 0.08f; m.fadeMs = 900; m.gestures = G_SQUINT | G_SWELL | G_TILT | G_MORPH;
    break;
  case EMO_CONFUSED:    // link lost: mismatched eyes looking different ways, glitching, searching
    m.variants = 2; v %= 2; m.asym = true;
    L = v == 0 ? "999909999" : "595909595"; R = v == 0 ? "000090000" : "050595050";
    EMO_RGB(p.a, 1.0f, 0.6f, 0.0f); EMO_RGB(p.b, 0.3f, 0.35f, 1.0f); p.colMix = 1.0f;
    p.spot = 0.5f; p.gazeRange = 1.0f; p.gazeRate = 1.2f; p.googly = 1.0f; p.blinkRate = 0.35f;
    p.fx[FX_FLICKER] = 0.4f; p.fx[FX_SWEEP] = 0.25f;
    m.gestureRate = 0.45f; m.fadeMs = 400;
    m.gestures = G_GLANCE | G_LOOK | G_TILT | G_SWAP | G_ROLL | G_MORPH | G_WIDEN;
    break;
  case EMO_DETERMINED:  // hauling or flat out: lowered brow, bright core, pulsing forward, trembling a little
    m.variants = 2; v %= 2; L = v == 0 ? "000999999" : "900999999";
    EMO_RGB(p.a, 1.0f, 0.6f, 0.0f); EMO_RGB(p.b, 1.0f, 0.9f, 0.25f); p.colMix = 0.4f;
    p.spot = 0.7f; p.spotSize = 0.6f; p.gazeRange = 0.25f; p.gazeRate = 0.5f; p.jitter = 0.12f;
    p.breathAmp = 0.1f; p.breathHz = 0.9f; p.blinkRate = 0.1f; p.tempo = 1.5f;
    p.fx[FX_PULSE] = 0.5f; p.fx[FX_WAVE] = 0.25f;
    m.gestureRate = 0.2f; m.fadeMs = 350; m.gestures = G_SQUINT | G_SWELL | G_NOD | G_MORPH;
    break;
  case EMO_ALARMED:     // picked up: red crosses flashing, now together, now eye to eye, now stroke by stroke
    L = "909090909";
    EMO_RGB(p.a, 1.0f, 0.0f, 0.0f); EMO_RGB(p.b, 1.0f, 0.12f, 0.0f); p.colMix = 0.5f;
    p.breathAmp = 0.0f; p.blinkRate = 0.0f; p.shimmer = 0.18f; p.spot = 0.0f; p.gazeRange = 0.0f; p.tempo = 1.4f;
    p.fx[FX_ALARM] = 1.0f;
    m.gestureRate = 0.0f; m.gestures = 0; m.fadeMs = 60; m.flash = 0.45f;
    break;
  case EMO_SPARKLE:     // "sparkling for you": wide golden eyes full of glitter, a warm wave through them
    m.variants = 3; v %= 3; L = v == 0 ? "595999595" : (v == 1 ? "999999999" : "090999090");
    EMO_RGB(p.a, 1.0f, 0.68f, 0.0f); EMO_RGB(p.b, 1.0f, 0.88f, 0.35f); p.colMix = 0.6f;
    p.spot = 0.35f; p.spotSize = 0.8f; p.gazeRange = 0.5f; p.gazeRate = 0.7f;
    p.breathAmp = 0.15f; p.breathHz = 0.6f; p.shimmer = 0.2f; p.blinkRate = 0.25f; p.tempo = 1.3f;
    p.fx[FX_SPARKLE] = 1.0f; p.fx[FX_WAVE] = 0.35f;
    m.gestureRate = 0.3f; m.fadeMs = 350; m.flash = 0.5f;
    m.gestures = G_WIDEN | G_WINK | G_SWELL | G_TILT | G_MORPH;
    break;
  default:              // EMO_NONE: dark, nothing moving
    p.bright = 0.0f; p.blinkRate = 0.0f; p.breathAmp = 0.0f; p.shimmer = 0.0f;
    m.gestureRate = 0.0f; m.gestures = 0; m.fadeMs = 600;
    break;
  }
  emoShape(p, L, R, flip);
}

// ---------------------------------------------------------------- engine state
struct EmoEngine {
  float t;                           // seconds, wraps at 4096
  uint8_t id, variant; bool flip;
  EmoPose from, to, cur;
  EmoMeta meta;
  float trK, trDur;                  // blend progress 0..1 and its length in s
  float flash;                       // entry flash, decays
  float master, masterTarget;        // master brightness 0..1
  // gaze (g: both eyes; g2: the right eye's own wander, used by "googly")
  float gx, gy, gvx, gvy, tx, ty, gazeT;
  float g2x, g2y, g2vx, g2vy, t2x, t2y, gaze2T;
  float attX, attY, attW, attWTarget;   // where the caller wants the eyes to look, and how strongly
  // blink
  float blink[2], blinkT, blinkTimer, blinkClose, blinkHold, blinkOpen;
  uint8_t blinkPhase, blinkEyes, blinkAgain;
  float breathPh;
  // gesture
  uint16_t gType; float gTime, gDur, gA, gB, gNext; uint8_t gEye;
  // effects
  float spark[18];
  float orbPh, orbW, orbDir, orbDirT;
  float swP, swTarget, swPause, swSpeed;
  float heartPh;
  float tearY[2], tearV[2], tearT; int8_t tearCol[2];
  float spiPh;
  float drainL, drainT, drainRate, drainTop; uint8_t drainPhase;
  float flick[18];
  float zzzPh, zzzPause; uint8_t zzzEye;
  float pulseR, pulseT;
  float wavePh;
  float nodL, nodRate, nodPeak, nodT; uint8_t nodPhase;
  float alPh, alModeT; uint8_t alMode, alDbl;
  float rgb[18][3];                  // the frame, 0..1
};
static EmoEngine emo;

static void emoBlinkNow(float closeS, float holdS, float openS, uint8_t eyes) {
  emo.blinkPhase = 1; emo.blinkTimer = 0; emo.blinkClose = closeS; emo.blinkHold = holdS; emo.blinkOpen = openS;
  emo.blinkEyes = eyes;
}

// Start blending to an emote. fadeS < 0: the emote's own time, with a random spread.
static void emoGo(int id, int variant, bool flip, float fadeS, bool allowBlink) {
  EmoMeta m; EmoPose p;
  emoBuild(id, variant, flip, p, m);
  bool sameEmote = id == emo.id;
  emo.from = emo.cur; emo.to = p; emo.meta = m;
  emo.id = (uint8_t)id; emo.variant = (uint8_t)variant; emo.flip = flip;
  emo.trK = 0;
  emo.trDur = fadeS >= 0 ? fadeS : m.fadeMs * 0.001f * emoRange(0.8f, 1.5f);
  if (emo.trDur < 0.02f) { emo.trDur = 0.02f; }
  if (!sameEmote) {
    if (m.flash > emo.flash) { emo.flash = m.flash; }
    if (p.fx[FX_PULSE] > 0) { emo.pulseR = 0; emo.pulseT = emoRange(1.1f, 3.2f); }
    emo.gNext = emoRange(1.0f, 3.0f); emo.gType = 0;
    emo.gazeT = emoRange(0.1f, 0.6f);
  }
  // a blink through the change: closed at about the midpoint, so the new shape is what opens
  if (allowBlink && emo.trDur > 0.25f && emo.blinkPhase == 0 && emoChance(sameEmote ? 0.8f : 0.5f)) {
    float c = emo.trDur * 0.4f; if (c > 0.14f) { c = 0.14f; }
    emoBlinkNow(c, emo.trDur * 0.2f, emoRange(0.12f, 0.22f), 3);
  }
}

static void emoSet(int id) {
  if (id < 0 || id > EMO_COUNT) { return; }
  if (id == emo.id) { return; }
  EmoMeta m; EmoPose p;
  emoBuild(id, 0, false, p, m);
  emoGo(id, (int)(emoRand() % m.variants), m.asym ? emoChance(0.5f) : false, -1.0f, true);
}

static void emoInit(uint32_t seed) {
  memset(&emo, 0, sizeof(emo));
  emoRngS = seed ? seed : 0x2545F491u;
  emoSalt = emoHash(seed ^ 0xA5A5A5A5u);
  EmoMeta m;
  emoBuild(EMO_NONE, 0, false, emo.cur, m);
  emo.from = emo.cur; emo.to = emo.cur; emo.meta = m;
  emo.trK = 1; emo.trDur = 0.1f;
  emo.master = 1; emo.masterTarget = 1;
  emo.blinkT = 2; emo.gNext = 3; emo.orbDir = 1; emo.orbDirT = 4;
  emo.swTarget = 3.6f; emo.swP = -3.6f; emo.swSpeed = 8;
  emo.tearY[0] = emo.tearY[1] = 9; emo.tearT = 2;
  emo.drainL = 3; emo.drainT = 1; emo.drainRate = 0.8f; emo.drainTop = 3;
  emo.pulseR = 9; emo.pulseT = 2; emo.zzzPause = 1;
  emo.nodRate = 0.12f; emo.nodPeak = 0.5f;
}

static const int8_t EMO_RING[9] = {0, 1, 2, 7, -1, 3, 6, 5, 4};   // position round the outer ring, clockwise

static void emoSpring(float& x, float& v, float target, float omega, float dt) {
  for (int s = 0; s < 2; s++) {                // critically damped, two sub-steps
    float h = dt * 0.5f;
    v += (omega * omega * (target - x) - 2.0f * omega * v) * h;
    x += v * h;
  }
}

// One step of dt seconds: fills emo.rgb.
static void emoTick(float dt) {
  if (dt > 0.25f) { dt = 0.25f; }
  EmoEngine& e = emo;
  e.t += dt; if (e.t > 4096.0f) { e.t -= 4096.0f; }
  float t = e.t;

  // ---- blend toward the target pose
  if (e.trK < 1.0f) {
    e.trK += dt / e.trDur; if (e.trK > 1.0f) { e.trK = 1.0f; }
    emoPoseLerp(e.cur, e.from, e.to, emoSmooth(e.trK));
  }
  EmoPose& c = e.cur;
  float ft = dt * c.tempo * (0.75f + 0.5f * emoNoise(1, t * 0.21f));   // effect time: the tempo itself wanders
  e.flash *= expf(-dt / 0.22f);
  e.master += (e.masterTarget - e.master) * emoClamp(dt * 4.0f, 0.0f, 1.0f);

  // ---- gesture
  float mLid[2] = {0, 0}, mBr[2] = {1, 1}, wink[2] = {0, 0};
  float mAx = 0, mAy = 0, mAw = 0, mSpot = 1;
  if (e.gType == 0) {
    e.gNext -= dt;
    if (e.gNext <= 0 && e.meta.gestures && e.meta.gestureRate > 0.001f && e.trK >= 1.0f) {
      uint16_t pick = 0; int tries = 0;
      do { pick = (uint16_t)(1u << (emoRand() % 11)); } while (!(e.meta.gestures & pick) && ++tries < 40);
      if (e.meta.gestures & pick) {
        e.gType = pick; e.gTime = 0; e.gEye = (uint8_t)(emoRand() & 1);
        e.gA = emoChance(0.5f) ? 1.0f : -1.0f; e.gB = emoRange(-0.4f, 0.4f);
        switch (pick) {
        case G_GLANCE: e.gDur = emoRange(0.5f, 1.1f); break;
        case G_LOOK:   e.gDur = emoRange(1.6f, 2.6f); break;
        case G_SQUINT: e.gDur = emoRange(0.7f, 1.6f); break;
        case G_WIDEN:  e.gDur = emoRange(0.5f, 0.9f); break;
        case G_WINK:   e.gDur = emoRange(0.45f, 0.7f); break;
        case G_ROLL:   e.gDur = emoRange(0.8f, 1.3f); break;
        case G_NOD:    e.gDur = emoRange(0.5f, 0.8f); break;
        case G_TILT:   e.gDur = emoRange(1.2f, 2.4f); break;
        case G_SWELL:  e.gDur = emoRange(0.8f, 1.4f); e.gA = emoChance(0.6f) ? 0.28f : -0.35f; break;
        case G_MORPH:
          if (e.meta.variants > 1) {
            emoGo(e.id, (e.variant + 1 + (int)(emoRand() % (e.meta.variants - 1))) % e.meta.variants, e.flip,
                  emoRange(0.45f, 0.8f), emoChance(0.3f));
          }
          e.gType = 0; break;
        case G_SWAP:
          emoGo(e.id, e.variant, !e.flip, emoRange(0.4f, 0.7f), true);
          e.gType = 0; break;
        default: e.gType = 0; break;
        }
      }
      e.gNext = emoExp(1.0f / e.meta.gestureRate, 1.2f, 40.0f);
    }
  }
  if (e.gType) {
    e.gTime += dt;
    float u = e.gTime / e.gDur;
    if (u >= 1.0f) { e.gType = 0; }
    else {
      float env = emoTrap(u, 0.25f);
      switch (e.gType) {
      case G_GLANCE: mAx = e.gA; mAy = e.gB; mAw = env; break;
      case G_LOOK:   mAx = u < 0.42f ? e.gA : (u < 0.8f ? -e.gA : 0.0f); mAy = e.gB * 0.5f; mAw = emoTrap(u, 0.12f); break;
      case G_SQUINT: mLid[0] = mLid[1] = 0.38f * env; break;
      case G_WIDEN:  mBr[0] = mBr[1] = 1.0f + 0.3f * env; mSpot = 1.0f - 0.7f * env; break;
      case G_WINK:   wink[e.gEye] = emoTrap(u, 0.3f); break;
      case G_ROLL:   mAx = sinf(2 * EMO_PI * u) * e.gA; mAy = -cosf(2 * EMO_PI * u); mAw = emoTrap(u, 0.15f); break;
      case G_NOD:    mAy = 0.9f * sinf(2 * EMO_PI * u); mAx = 0; mAw = env; break;
      case G_TILT:   mBr[e.gEye] = 1.0f - 0.45f * env; mLid[e.gEye] = 0.3f * env; mBr[1 - e.gEye] = 1.0f + 0.12f * env; break;
      case G_SWELL:  mBr[0] = mBr[1] = 1.0f + e.gA * env; break;
      default: break;
      }
    }
  }

  // ---- blink
  if (e.blinkPhase == 0) {
    e.blinkT -= dt;
    if (e.blinkT <= 0) {
      if (c.blinkRate > 0.01f) {
        float k = emoRange(0.8f, 1.3f);
        if (c.lidTop > 0.3f || emoChance(0.12f)) { emoBlinkNow(0.16f * k, 0.12f * k, 0.30f * k, 3); }   // slow
        else {
          emoBlinkNow(0.07f * k, 0.03f * k, 0.12f * k, 3);
          if (emoChance(0.16f)) { e.blinkAgain = 1; }                                                    // double
        }
        e.blinkT = emoExp(1.0f / c.blinkRate, 0.7f, 14.0f);
      } else { e.blinkT = 1.0f; }
    }
  }
  float closure = 0;
  if (e.blinkPhase) {
    e.blinkTimer += dt;
    if (e.blinkPhase == 1) {
      closure = emoSmooth(e.blinkTimer / e.blinkClose);
      if (e.blinkTimer >= e.blinkClose) { e.blinkPhase = 2; e.blinkTimer = 0; }
    } else if (e.blinkPhase == 2) {
      closure = 1;
      if (e.blinkTimer >= e.blinkHold) { e.blinkPhase = 3; e.blinkTimer = 0; }
    } else {
      closure = 1.0f - emoSmooth(e.blinkTimer / e.blinkOpen);
      if (e.blinkTimer >= e.blinkOpen) {
        e.blinkPhase = 0; closure = 0;
        if (e.blinkAgain) { e.blinkAgain--; e.blinkT = emoRange(0.05f, 0.12f); }
      }
    }
  }
  e.blink[0] = (e.blinkEyes & 1) ? closure : 0.0f;
  e.blink[1] = (e.blinkEyes & 2) ? closure : 0.0f;

  // ---- gaze
  e.gazeT -= dt;
  if (e.gazeT <= 0) {
    if (emoChance(0.3f)) { e.tx = 0; e.ty = c.gazeY; }
    else { e.tx = emoRange(-1.0f, 1.0f) * c.gazeRange; e.ty = emoRange(-0.7f, 0.7f) * c.gazeRange + c.gazeY; }
    e.gazeT = emoExp(1.0f / (c.gazeRate + 0.02f), 0.15f, 6.0f);
  }
  e.gaze2T -= dt;
  if (e.gaze2T <= 0) {
    e.t2x = emoRange(-1.0f, 1.0f) * c.gazeRange; e.t2y = emoRange(-0.7f, 0.7f) * c.gazeRange + c.gazeY;
    e.gaze2T = emoExp(0.8f / (c.gazeRate + 0.02f), 0.15f, 5.0f);
  }
  e.attW += (e.attWTarget - e.attW) * emoClamp(dt * 5.0f, 0.0f, 1.0f);
  float wantX = emoLerp(emoLerp(e.tx, e.attX, e.attW), mAx, mAw);
  float wantY = emoLerp(emoLerp(e.ty, e.attY, e.attW), mAy, mAw);
  float omega = 16.0f;
  emoSpring(e.gx, e.gvx, wantX, omega, dt); emoSpring(e.gy, e.gvy, wantY, omega, dt);
  emoSpring(e.g2x, e.g2vx, e.t2x, omega, dt); emoSpring(e.g2y, e.g2vy, e.t2y, omega, dt);
  float jx = c.jitter * 0.9f * (emoNoise(7, t * 13.0f) - 0.5f);
  float jy = c.jitter * 0.9f * (emoNoise(8, t * 11.0f) - 0.5f);
  float eyeGx[2], eyeGy[2];
  eyeGx[0] = emoClamp(e.gx + jx, -1.15f, 1.15f); eyeGy[0] = emoClamp(e.gy + jy, -1.15f, 1.15f);
  eyeGx[1] = emoClamp(emoLerp(e.gx, e.g2x, c.googly) - jx, -1.15f, 1.15f);
  eyeGy[1] = emoClamp(emoLerp(e.gy, e.g2y, c.googly) + jy, -1.15f, 1.15f);

  // ---- breathing
  e.breathPh += c.breathHz * (0.8f + 0.4f * emoNoise(3, t * 0.1f)) * dt;
  if (e.breathPh > 1.0f) { e.breathPh -= 1.0f; }
  float breath = 1.0f - c.breathAmp * (0.5f - 0.5f * cosf(2 * EMO_PI * e.breathPh));

  // ---- effects: mul scales the shape, add lights LEDs in the emote colour, addW lights them white
  float mul[18], add[18], addW[18];
  for (int i = 0; i < 18; i++) { mul[i] = 1; add[i] = 0; addW[i] = 0; }
  float lidExtra = 0;
  float w;

  // sparkle: single LEDs flash and die away
  { float dec = expf(-dt / 0.16f);
    w = c.fx[FX_SPARKLE];
    for (int i = 0; i < 18; i++) { e.spark[i] *= dec; }
    if (w > 0.01f) {
      for (int n = 0; n < 2; n++) { if (emoChance(4.0f * w * dt * c.tempo)) { e.spark[emoRand() % 18] = 1.0f; } }
      for (int i = 0; i < 18; i++) { add[i] += w * 0.9f * e.spark[i]; addW[i] += w * 0.6f * e.spark[i] * e.spark[i]; }   // white at its peak, the emote colour as it dies
    }
  }
  // orbit: a comet round the ring, mirrored in the other eye; it turns back now and then
  w = c.fx[FX_ORBIT];
  if (w > 0.01f) {
    e.orbDirT -= dt;
    if (e.orbDirT <= 0) { if (emoChance(0.5f)) { e.orbDir = -e.orbDir; } e.orbDirT = emoRange(3.0f, 9.0f); }
    float target = e.orbDir * (0.7f + 0.7f * emoNoise(21, t * 0.3f));
    e.orbW += (target - e.orbW) * emoClamp(dt * 2.5f, 0.0f, 1.0f);
    e.orbPh += e.orbW * ft; e.orbPh -= floorf(e.orbPh);
    for (int i = 0; i < 18; i++) {
      int eye = i / 9, row = (i % 9) / 3, col = i % 3;
      int rp = EMO_RING[row * 3 + (eye ? 2 - col : col)];
      if (rp < 0) { mul[i] *= 1.0f - 0.6f * w; continue; }
      float d = rp / 8.0f - e.orbPh; d -= floorf(d + 0.5f);
      bool ahead = (d * e.orbW) > 0;
      add[i] += w * emoGauss(d, ahead ? 0.05f : 0.17f);
    }
  }
  // sweep: a bar crossing both eyes as one strip of six columns
  w = c.fx[FX_SWEEP];
  if (w > 0.01f) {
    if (e.swPause > 0) { e.swPause -= dt; }
    else {
      float step = e.swSpeed * ft;
      if (fabsf(e.swTarget - e.swP) <= step) {
        e.swP = e.swTarget; e.swTarget = -e.swTarget; e.swSpeed = emoRange(5.0f, 11.0f);
        if (emoChance(0.3f)) { e.swPause = emoRange(0.1f, 0.6f); }
      } else { e.swP += e.swTarget > e.swP ? step : -step; }
      if (emoChance(0.22f * dt)) { e.swTarget = -e.swTarget; e.swPause = emoRange(0.05f, 0.25f); }   // double take
    }
    for (int i = 0; i < 18; i++) {
      int eye = i / 9, col = i % 3;
      float sx = eye == 0 ? (float)col - 3.0f : (float)col + 1.0f;
      add[i] += w * emoGauss(sx - e.swP, 0.65f) * emoClamp(c.shape[i] * 4.5f, 0.0f, 1.0f);
    }
  }
  // heartbeat: lub-dub, and the gaps in the shape glow faintly on each beat
  w = c.fx[FX_HEART];
  if (w > 0.01f) {
    e.heartPh += (62.0f + 26.0f * emoNoise(24, t * 0.15f)) / 60.0f * ft; e.heartPh -= floorf(e.heartPh);
    float env = emoGauss(e.heartPh - 0.08f, 0.045f) + 0.65f * emoGauss(e.heartPh - 0.36f, 0.05f);
    for (int i = 0; i < 18; i++) {
      mul[i] *= emoLerp(1.0f, 0.5f + 0.7f * env, w);
      if (c.shape[i] < 0.15f) { add[i] += w * 0.22f * env; }
    }
  }
  // tear: a drop running down one column
  w = c.fx[FX_TEAR];
  if (w > 0.01f) {
    e.tearT -= dt;
    if (e.tearT <= 0) {
      int eye = (int)(emoRand() & 1);
      if (e.tearY[eye] > 3.2f) {
        e.tearCol[eye] = (int8_t)(emoChance(0.3f) ? 1 : (eye == 0 ? 0 : 2));
        e.tearY[eye] = 0.3f; e.tearV[eye] = 0.3f;
      }
      e.tearT = emoRange(2.2f, 6.5f);
    }
  }
  for (int eye = 0; eye < 2; eye++) {
    if (e.tearY[eye] > 3.2f) { continue; }
    e.tearV[eye] += 7.0f * ft; e.tearY[eye] += e.tearV[eye] * ft;
    for (int row = 0; row < 3; row++) {
      float g = emoClamp(w * 2.0f, 0.0f, 1.0f) * emoGauss((float)row - e.tearY[eye], 0.4f);
      add[eye * 9 + row * 3 + e.tearCol[eye]] += 1.2f * g; addW[eye * 9 + row * 3 + e.tearCol[eye]] += 0.35f * g;   // pale, in the emote colour
    }
  }
  // spiral: two arcs chasing round the ring, opposite ways in the two eyes
  w = c.fx[FX_SPIRAL];
  if (w > 0.01f) {
    e.spiPh += (1.1f + 0.9f * emoNoise(22, t * 0.4f)) * ft; e.spiPh -= floorf(e.spiPh);
    for (int i = 0; i < 18; i++) {
      int eye = i / 9, row = (i % 9) / 3, col = i % 3;
      int rp = EMO_RING[row * 3 + (eye ? 2 - col : col)];
      if (rp < 0) { continue; }
      float d1 = rp / 8.0f - e.spiPh; d1 -= floorf(d1 + 0.5f);
      float d2 = rp / 8.0f - e.spiPh - 0.5f; d2 -= floorf(d2 + 0.5f);
      float val = emoGauss(d1, 0.09f); float v2 = emoGauss(d2, 0.09f); if (v2 > val) { val = v2; }
      mul[i] *= emoLerp(1.0f, 0.12f + 0.88f * val, w);
    }
  }
  // drain: a gauge emptying from the top, a dim pulse on the last row, then a refill
  w = c.fx[FX_DRAIN];
  if (w > 0.01f) {
    float pulse = 1.0f;
    switch (e.drainPhase) {
    case 0: e.drainT -= dt; if (e.drainT <= 0) { e.drainPhase = 1; e.drainRate = emoRange(0.5f, 1.1f); } break;
    case 1: e.drainL -= e.drainRate * ft; if (e.drainL <= 0.9f) { e.drainL = 0.9f; e.drainPhase = 2; e.drainT = emoRange(1.5f, 3.5f); } break;
    case 2: e.drainT -= dt; { float s = sinf(2 * EMO_PI * 1.5f * e.drainT); pulse = 0.3f + 0.7f * s * s; }
            if (e.drainT <= 0) { e.drainPhase = 3; e.drainTop = emoChance(0.3f) ? 2.0f : 3.0f; } break;
    default: e.drainL += 6.0f * ft; if (e.drainL >= e.drainTop) { e.drainL = e.drainTop; e.drainPhase = 0; e.drainT = emoRange(0.8f, 2.0f); } break;
    }
    for (int i = 0; i < 18; i++) {
      int row = (i % 9) / 3;
      float lvl = emoClamp(e.drainL - (float)(2 - row), 0.0f, 1.0f);
      if (row == 2) { lvl *= pulse; }
      mul[i] *= emoLerp(1.0f, lvl, w);
    }
  }
  // flicker: an eye, a row or a few LEDs drop out for a moment
  { float dec = expf(-dt / 0.09f);
    w = c.fx[FX_FLICKER];
    for (int i = 0; i < 18; i++) { e.flick[i] *= dec; }
    if (w > 0.01f && emoChance(4.5f * w * dt * c.tempo)) {
      float s = emoRange(0.5f, 1.0f);
      int kind = (int)(emoRand() % 4), pick = (int)(emoRand() % 3);
      for (int i = 0; i < 18; i++) {
        bool hit = kind == 0 ? (i / 9 == (pick & 1)) : (kind == 1 ? true : (kind == 2 ? emoChance(0.3f) : ((i % 9) / 3 == pick)));
        if (hit) { e.flick[i] = s; }
      }
    }
    for (int i = 0; i < 18; i++) { mul[i] *= 1.0f - 0.85f * e.flick[i]; }
  }
  // zzz: a dim point drifting up and outward from a closed eye
  w = c.fx[FX_ZZZ];
  if (w > 0.01f) {
    if (e.zzzPause > 0) { e.zzzPause -= dt; }
    else {
      e.zzzPh += ft / 1.2f;
      if (e.zzzPh >= 1.0f) { e.zzzPh = 0; e.zzzPause = emoRange(0.8f, 3.0f); e.zzzEye = (uint8_t)(emoRand() & 1); }
      float u = e.zzzPh, y = 1.0f - 2.0f * u, x = e.zzzEye == 0 ? 1.0f - 2.0f * u : -1.0f + 2.0f * u;
      float env = sinf(EMO_PI * u) * 0.75f;
      for (int k = 0; k < 9; k++) {
        float dx = (float)(k % 3 - 1) - x, dy = (float)(k / 3 - 1) - y;
        add[e.zzzEye * 9 + k] += w * env * expf(-(dx * dx + dy * dy) / (2.0f * 0.45f * 0.45f));
      }
    }
  }
  // ripple: a ring spreading out from the centre of each eye
  w = c.fx[FX_PULSE];
  e.pulseT -= dt * c.tempo;
  if (e.pulseT <= 0) { if (w > 0.01f) { e.pulseR = 0; } e.pulseT = emoRange(1.1f, 3.2f); }
  if (e.pulseR < 2.4f) {
    e.pulseR += 3.6f * ft;
    float fade = emoClamp(1.0f - e.pulseR / 2.4f, 0.0f, 1.0f);
    for (int i = 0; i < 18; i++) {
      float lx = (float)(i % 3 - 1), ly = (float)((i % 9) / 3 - 1);
      float d = sqrtf(lx * lx + ly * ly);
      add[i] += emoClamp(w * 1.5f, 0.0f, 1.0f) * 0.8f * emoGauss(d - e.pulseR, 0.33f) * fade * (c.shape[i] > 0.05f ? 1.0f : 0.35f);
    }
  }
  // wave: brightness rolling across the face; its direction wanders
  w = c.fx[FX_WAVE];
  if (w > 0.01f) {
    e.wavePh += (1.3f + 0.8f * emoNoise(25, t * 0.2f)) * ft; e.wavePh -= floorf(e.wavePh);
    float dirx = emoNoise(26, t * 0.11f) * 2.0f - 1.0f, diry = emoNoise(27, t * 0.13f) * 2.0f - 1.0f;
    for (int i = 0; i < 18; i++) {
      int eye = i / 9, col = i % 3;
      float sx = eye == 0 ? (float)col - 3.0f : (float)col + 1.0f, ly = (float)((i % 9) / 3 - 1);
      mul[i] *= 1.0f + w * 0.42f * sinf(2 * EMO_PI * (e.wavePh - 0.22f * sx * dirx - 0.3f * ly * diry));
    }
  }
  // nodding off: the lids sink slowly, sometimes shut, then snap back open
  w = c.fx[FX_NOD];
  if (w > 0.01f) {
    if (e.nodPhase == 0) {
      e.nodL += e.nodRate * ft;
      if (e.nodL >= e.nodPeak) { e.nodL = e.nodPeak; e.nodPhase = 1; e.nodT = e.nodPeak > 0.8f ? emoRange(1.0f, 2.5f) : 0.05f; }
    } else if (e.nodPhase == 1) {
      e.nodT -= dt; if (e.nodT <= 0) { e.nodPhase = 2; }
    } else {
      e.nodL *= expf(-dt / 0.08f);
      if (e.nodL < 0.02f) {
        e.nodL = 0; e.nodPhase = 0; e.nodRate = emoRange(0.08f, 0.2f);
        e.nodPeak = emoChance(0.35f) ? 0.95f : emoRange(0.35f, 0.55f);
      }
    }
    lidExtra = w * e.nodL;
  } else { e.nodL = 0; e.nodPhase = 0; }
  // alarm: the shape flashes hard at about 3 Hz, its rate wandering, now and then a double flash. Which LEDs take turns
  // changes every few seconds: the whole face, the two eyes in turn (like a level crossing), or the two strokes of
  // each cross in turn. What is not lit keeps a dim ember, so the cross never quite goes out.
  w = c.fx[FX_ALARM];
  if (w > 0.01f) {
    e.alModeT -= dt;
    if (e.alModeT <= 0) {
      float r = emoFrand();
      e.alMode = (uint8_t)(r < 0.5f ? 0 : (r < 0.8f ? 1 : 2));
      e.alModeT = emoRange(1.5f, 4.5f);
    }
    e.alPh += (2.6f + 1.2f * emoNoise(28, t * 0.35f)) * dt;
    if (e.alPh >= 1.0f) { e.alPh -= floorf(e.alPh); e.alDbl = (uint8_t)(e.alMode == 0 && emoChance(0.18f)); }
    float ph = e.alPh;
    bool on = e.alDbl ? (ph < 0.2f || (ph >= 0.3f && ph < 0.5f)) : ph < 0.55f;
    float hi = 1.0f - 0.38f * emoSmooth((on ? ph : ph - 0.55f) / 0.55f);   // a bright snap that sags
    for (int i = 0; i < 18; i++) {
      int eye = i / 9, row = (i % 9) / 3, col = i % 3;
      bool lit;
      if (e.alMode == 1) { lit = on == (eye == 0); }
      else if (e.alMode == 2) { lit = row == 1 && col == 1 ? true : (on ? row == col : row == 2 - col); }
      else { lit = on; }
      mul[i] *= emoLerp(1.0f, lit ? hi : 0.12f, w);
    }
  }

  // ---- compose
  float colG = emoNoise(59, t * 0.17f);
  for (int i = 0; i < 18; i++) {
    int eye = i / 9, row = (i % 9) / 3, col = i % 3;
    float lx = (float)(col - 1), ly = (float)(row - 1);
    float dx = lx - eyeGx[eye], dy = ly - eyeGy[eye];
    float blob = expf(-(dx * dx + dy * dy) / (2.0f * c.spotSize * c.spotSize));
    float I = c.shape[i] * emoLerp(1.0f, 0.13f + 0.87f * blob, c.spot * mSpot);
    float lid = emoClamp(c.lidTop + lidExtra + mLid[eye], 0.0f, 1.0f);
    float cl = e.blink[eye] > wink[eye] ? e.blink[eye] : wink[eye];
    float vis;
    if (row == 0)      { vis = (1.0f - emoSmooth(lid / 0.45f)) * (1.0f - emoSmooth(cl / 0.6f)); }
    else if (row == 1) { vis = (1.0f - 0.85f * emoSmooth((lid - 0.45f) / 0.55f)) * (1.0f - 0.78f * emoSmooth((cl - 0.45f) / 0.55f)); }
    else               { vis = (1.0f - 0.3f * lid) * (1.0f - emoSmooth(cl / 0.6f)); }
    float br = c.bright * breath * mBr[eye] * (1.0f + 0.6f * e.flash);
    float shim = 1.0f + c.shimmer * 1.6f * (emoNoise(40 + i, t * 3.1f * c.tempo) - 0.5f);
    float v = emoClamp((I * mul[i] + add[i]) * vis * br * shim, 0.0f, 1.0f);
    float wv = emoClamp(addW[i] * vis * (c.bright > 0.3f ? 1.0f : c.bright / 0.3f), 0.0f, 1.0f);
    // steep, so an LED is mostly one colour or the other: a half-way mix of two hues turns grey at low levels
    float mix = c.colMix * emoClamp((0.5f * emoNoise(60 + i, t * 0.45f * c.tempo) + 0.75f * colG - 0.62f) * 8.0f + 0.5f, 0.0f, 1.0f);
    float fl = emoClamp(e.flash * 0.7f, 0.0f, 1.0f);
    for (int k = 0; k < 3; k++) {
      float col3 = emoLerp(emoLerp(c.a[k], c.b[k], mix), 1.0f, fl);
      e.rgb[i][k] = emoClamp((col3 * v + wv) * e.master, 0.0f, 1.0f);
    }
  }
}

// ---------------------------------------------------------------- output: 0..1 to LED levels
// shown[i] is what LED i shows now (r<<6 | g<<3 | b, 0xFFFF = unknown). want[i] gets what it should show: a channel
// moves only when the value is more than 0.62 of a level away from the level shown, so it does not chatter.
static void emoQuantize(const uint16_t* shown, uint16_t* want) {
  for (int i = 0; i < 18; i++) {
    uint16_t out = 0;
    for (int k = 0; k < 3; k++) {
      float x = emo.rgb[i][k];
      if (EMO_GAMMA != 1.0f) { x = powf(x, EMO_GAMMA); }
      x *= 7.0f;
      int lvl = (int)(x + 0.5f);
      if (shown[i] != 0xFFFF) {
        int p = (shown[i] >> (6 - 3 * k)) & 7;
        if (fabsf(x - (float)p) <= 0.62f) { lvl = p; }
      }
      if (lvl < 0) { lvl = 0; } if (lvl > 7) { lvl = 7; }
      out = (uint16_t)(out | (lvl << (6 - 3 * k)));
    }
    want[i] = out;
  }
}

// Pick up to budget LEDs to write this tick: the biggest changes first, and an LED that has waited gains priority
// each tick so a small change is never starved. wait[18] is kept by the caller between ticks. Returns the count.
static int emoPickWrites(const uint16_t* shown, const uint16_t* want, uint8_t* wait, int budget, uint8_t* picks) {
  int score[18]; int n = 0;
  for (int i = 0; i < 18; i++) {
    if (shown[i] == want[i]) { score[i] = -1; wait[i] = 0; continue; }
    int d = 99;
    if (shown[i] != 0xFFFF) {
      d = 0;
      for (int k = 0; k < 3; k++) {
        int a = (shown[i] >> (3 * k)) & 7, b = (want[i] >> (3 * k)) & 7;
        d += a > b ? a - b : b - a;
      }
    }
    score[i] = d + 2 * wait[i];
    if (wait[i] < 100) { wait[i]++; }
  }
  while (n < budget) {
    int best = -1;
    for (int i = 0; i < 18; i++) { if (score[i] >= 0 && (best < 0 || score[i] > score[best])) { best = i; } }
    if (best < 0) { break; }
    picks[n++] = (uint8_t)best; score[best] = -1; wait[best] = 0;
  }
  return n;
}

// ---------------------------------------------------------------- IMU summary
// Fed every loop() pass, read once per tick: a slow average of the accelerometer (which way is down), the biggest
// jolt away from that average since the last tick, the running vibration level, and the peak turn rate.
// For "picked up" also: how far each axis spread in the tick (from the sample before it, so a tick of one sample
// still counts), the mean turn rate in the tick (a lone torn gyro read barely moves it), the upward speed built up
// along the direction it last rested in (lifted), and the longest run of samples well under 1 g (falling).
#define EMO_LIFT_MPS 0.25f         // upward speed (m/s) that counts as lifted. Lifting it 20 cm in 0.7 s peaks near 0.6.
#define EMO_LIFT_LEAK_S 0.5f       // the speed estimate leaks away with this time constant, so a bias cannot build up
                                   // and a jolt, which pushes both ways, adds up to almost nothing
#define EMO_FALL_MG 400.0f         // |a| under this...
#define EMO_FALL_S 0.06f           // ...for this long: falling (dropped or thrown)

struct EmoImu {
  bool ok; float lx, ly, lz; float peak, vib, gyro; bool primed;
  float gRef;                        // |a| at rest, mg: learned while still (about 980 after the boot offsets)
  float rx, ry, rz;                  // which way is down at rest (unit vector), learned while still
  float px, py, pz;                  // the sample before
  float lo[3], hi[3]; bool spanOpen; // this tick's spread per axis
  float gSum; uint16_t gN;           // this tick's turn rates, for the mean
  float vUp, vMax;                   // upward speed, m/s (leaky), and its highest in this tick
  float downRun, downMax;
};
static EmoImu emoImu;

static void emoImuFeed(float axMg, float ayMg, float azMg, float gxD, float gyD, float gzD, float dt) {
  EmoImu& m = emoImu;
  float mag = sqrtf(axMg * axMg + ayMg * ayMg + azMg * azMg);
  if (!m.primed) {
    m.lx = axMg; m.ly = ayMg; m.lz = azMg; m.gRef = mag; m.px = axMg; m.py = ayMg; m.pz = azMg;
    if (mag > 300.0f) { m.rx = axMg / mag; m.ry = ayMg / mag; m.rz = azMg / mag; } else { m.rz = 1.0f; }
    m.primed = true;
  }
  if (!m.spanOpen) {
    m.lo[0] = m.hi[0] = m.px; m.lo[1] = m.hi[1] = m.py; m.lo[2] = m.hi[2] = m.pz; m.spanOpen = true;
  }
  float s3[3] = {axMg, ayMg, azMg};
  for (int k = 0; k < 3; k++) { if (s3[k] < m.lo[k]) { m.lo[k] = s3[k]; } if (s3[k] > m.hi[k]) { m.hi[k] = s3[k]; } }
  m.px = axMg; m.py = ayMg; m.pz = azMg;
  float up = axMg * m.rx + ayMg * m.ry + azMg * m.rz - m.gRef;     // mg along "up" at rest, gravity taken off
  m.vUp = m.vUp * expf(-dt / EMO_LIFT_LEAK_S) + up * 0.00980665f * dt;
  if (m.vUp > m.vMax) { m.vMax = m.vUp; }
  m.downRun = mag < EMO_FALL_MG ? m.downRun + dt : 0.0f;
  if (m.downRun > m.downMax) { m.downMax = m.downRun; }
  float k = dt / (0.5f + dt);
  m.lx += (axMg - m.lx) * k; m.ly += (ayMg - m.ly) * k; m.lz += (azMg - m.lz) * k;
  float dx = axMg - m.lx, dy = ayMg - m.ly, dz = azMg - m.lz;
  float dev = sqrtf(dx * dx + dy * dy + dz * dz);
  if (dev > m.peak) { m.peak = dev; }
  float kv = dt / (2.0f + dt);
  m.vib += (dev - m.vib) * kv;
  float g = sqrtf(gxD * gxD + gyD * gyD + gzD * gzD);
  if (g > m.gyro) { m.gyro = g; }
  m.gSum += g; if (m.gN < 65535) { m.gN++; }
  m.ok = true;
}

// ---------------------------------------------------------------- auto emote
// What the rover knows about itself, filled by the caller each tick.
struct EmoIn {
  float l, r;            // commanded wheels, -1..1 (PWM / 255)
  uint32_t sinceCmdMs;   // since the last motion command
  bool hbTimeout;        // the firmware heartbeat has stopped the motors (no motion command for HEART_BEAT_DELAY)
  float volts;           // battery, 0 = not known
  bool tofFresh; float tofMm; float tofX;                 // nearest thing ahead (mm) and where, viewer's x
  bool amgFresh; float amgHotC; float amgX, amgY;         // warmest thermal pixel above the average (deg C), where
  bool radFresh; bool radPresent;                         // radar: something there
};

struct EmoAuto {
  bool on;               // auto emote: pick the emote from EmoIn. Boot default true.
  uint8_t manual;        // emote asked for by {"T":154,"e":n}, 0 = none
  float manualLeft;      // seconds it still holds; < 0 = until changed
  uint8_t base; const char* why;
  uint8_t cand; float candT, baseAge;
  uint8_t trans, transNext; float transLeft, transNextS; const char* transWhy;
  float idleS, moveS, spinS, blockedS, lowS, upsideS, tiltS, handledS, shakeS, movingAgo, lostS, bumpCool, bumpHeat;
  float personGoneS, radGoneS, fidgetT, cruiseT, bootS, sparkleT;
  float heldS, stillS, contactS, tiltOffS, slowLiftS;   // picked up and set down
  uint8_t cruiseMood;
  bool linkLost, lowBatt, person, radWas, handledLatch, prevHb, held;
  uint8_t shown;
};
static EmoAuto emoAuto;

// ---------------------------------------------------------------- light flashes
// Short patterns on the two white LEDs of the AS7341 spectral board. Both LEDs share one current sink, so a pattern
// is one brightness over time: off, or 4..EMO_FLASH_MAX_MA in 2 mA steps. The engine only works out the level
// (emoFlash.ma); eyes_emote_ctrl.h writes it to the chip.
// What a flash means (owner, 2026-12-20): "look at me" or "I'm sparkling for you". So auto emote fires one only with
// its sparkle moments (golden glittering eyes, now and then, only with somebody in view, see emoAutoStep), never to mark a bump, a landing, a
// link drop or any other event: those show on the eyes alone. The patterns can still be played by hand (T:154 flash).
// Limits: a pattern has at most three pulses, 0.6 s of dark follows every pattern, auto flashes start at least
// EMO_FLASH_SPACING_S (2 min) apart (owner: no closer than that), and they draw on a budget (EMO_FLASH_BUDGET, one
// back every EMO_FLASH_REFILL_S). Each play varies its timing a little.
enum { FL_NONE = 0, FL_POP, FL_HEART, FL_TRIPLE, FL_SWELL, FL_FLICKER, FL_FADE, FL_LAND, FL_TWINKLE,
       FL_COUNT = FL_TWINKLE };

static const char* const FL_NAME[FL_COUNT + 1] = {"none", "pop", "heartbeat", "triple", "swell", "flicker", "fade",
                                                  "landing", "twinkle"};

#define EMO_FLASH_MAX_MA 20        // LED current at full level. Project limit for this board (sensors README).
#define EMO_FLASH_GAP_S 0.6f       // dark after a pattern before the next may start
#define EMO_FLASH_SPACING_S 120.0f // auto flashes start at least this far apart
#define EMO_FLASH_BUDGET 2.0f      // auto flashes in hand at most
#define EMO_FLASH_REFILL_S 60.0f   // seconds to earn one back

struct EmoFlash {
  bool on;               // the switch ({"T":154,"fl":0|1}), on at boot: auto emote may flash
  bool hold;             // set by the caller while the eyes engine is off: auto flashes are not started
  uint8_t kind;          // pattern playing, 0 = none
  float t, dur, gain, cool, tokens;
  float since;           // seconds since an auto flash last started
  float p[9];            // this play's timings and levels
  uint8_t ma;            // LED current wanted now: 0 = off, else 4..EMO_FLASH_MAX_MA
  uint32_t count;        // patterns started since boot
};
static EmoFlash emoFlash;

static void emoFlashInit() {
  memset(&emoFlash, 0, sizeof(emoFlash));
  emoFlash.on = true; emoFlash.tokens = EMO_FLASH_BUDGET; emoFlash.since = EMO_FLASH_SPACING_S;
}

static void emoFlashStop() {
  if (emoFlash.kind) { emoFlash.cool = EMO_FLASH_GAP_S; }
  emoFlash.kind = 0; emoFlash.ma = 0;
}

// Brightness 0..1 of the playing pattern at its time t.
static float emoFlashLevel(const EmoFlash& f) {
  float t = f.t; const float* p = f.p;
  switch (f.kind) {
  case FL_POP:                                   // one sharp pop and a short afterglow
    return t < 0.08f ? 1.0f : 0.4f;
  case FL_HEART: {                               // lub-dub: a soft pulse, then a stronger one that dies away
    if (t < 0.08f) { return 0.45f; }
    float u = t - p[0];
    if (u < 0) { return 0; }
    return u < 0.12f ? 1.0f : 0.8f * emoClamp(1.0f - (u - 0.12f) / 0.24f, 0.0f, 1.0f);
  }
  case FL_TRIPLE: {                              // three hard pops, the last one held longer
    for (int k = 0; k < 3; k++) {
      float u = t - k * p[0];
      if (u >= 0 && u < (k == 2 ? 0.16f : 0.08f)) { return 1.0f; }
    }
    return 0;
  }
  case FL_SWELL: {                               // lights come up and go down again
    float s = sinf(EMO_PI * emoClamp(t / f.dur, 0.0f, 1.0f));
    return s * sqrtf(s);
  }
  case FL_FLICKER: {                             // a failing lamp: three uneven stutters
    float at[3] = {0, p[0], p[0] + p[1]};
    for (int k = 0; k < 3; k++) {
      float u = t - at[k];
      if (u >= 0 && u < p[2 + k]) { return p[5 + k] * (u < 0.5f * p[2 + k] ? 1.0f : 0.55f); }
    }
    return 0;
  }
  case FL_FADE:                                  // on, then a long fade to dark
    return t < 0.08f ? 0.5f : 0.9f * emoClamp(1.0f - (t - 0.08f) / (f.dur - 0.08f), 0.0f, 1.0f);
  case FL_LAND: {                                // the thud of touching down: full at once, falling away, one small bounce
    if (t < 0.06f) { return 1.0f; }
    float thud = emoClamp(1.0f - (t - 0.06f) / p[0], 0.0f, 1.0f); thud *= thud;
    float b = t - p[1], bounce = 0;
    if (b >= 0) { bounce = b < 0.06f ? p[2] : p[2] * emoClamp(1.0f - (b - 0.06f) / 0.18f, 0.0f, 1.0f); }
    return thud > bounce ? thud : bounce;
  }
  case FL_TWINKLE: {                             // three quick glints at uneven times, the last the brightest
    float at[3] = {0, p[0], p[0] + p[1]};
    for (int k = 0; k < 3; k++) {
      float u = t - at[k];
      if (u >= 0 && u < p[2 + k]) { return k == 2 ? 1.0f : p[5 + k]; }
    }
    return 0;
  }
  }
  return 0;
}

static void emoFlashStart(uint8_t kind, float gain) {
  EmoFlash& f = emoFlash;
  f.kind = kind; f.t = 0; f.gain = emoClamp(gain, 0.0f, 1.0f); f.count++;
  switch (kind) {
  case FL_POP:     f.dur = 0.16f; break;
  case FL_HEART:   f.p[0] = emoRange(0.22f, 0.30f); f.dur = f.p[0] + 0.36f; break;
  case FL_TRIPLE:  f.p[0] = emoRange(0.34f, 0.42f); f.dur = 2.0f * f.p[0] + 0.16f; break;
  case FL_SWELL:   f.dur = emoRange(0.9f, 1.3f); break;
  case FL_FLICKER:
    f.p[0] = emoRange(0.34f, 0.46f); f.p[1] = emoRange(0.34f, 0.46f);
    for (int k = 0; k < 3; k++) { f.p[2 + k] = emoRange(0.08f, 0.20f); f.p[5 + k] = emoRange(0.4f, 1.0f); }
    f.p[5 + (emoRand() % 3)] = 1.0f;             // one of the three is always full
    f.dur = f.p[0] + f.p[1] + f.p[4];
    break;
  case FL_TWINKLE:
    f.p[0] = emoRange(0.28f, 0.55f); f.p[1] = emoRange(0.28f, 0.55f);
    for (int k = 0; k < 3; k++) { f.p[2 + k] = emoRange(0.05f, 0.11f); f.p[5 + k] = emoRange(0.35f, 0.75f); }
    f.dur = f.p[0] + f.p[1] + f.p[4];
    break;
  case FL_LAND:
    f.p[0] = emoRange(0.14f, 0.22f); f.p[1] = emoRange(0.26f, 0.34f); f.p[2] = emoRange(0.35f, 0.55f);
    f.dur = f.p[1] + 0.24f;
    break;
  default:         f.dur = emoRange(1.2f, 1.8f); break;   // FL_FADE
  }
}

// Play a pattern by hand. False if one is playing or has only just ended. Ignores the switch and the budget.
static bool emoFlashPlay(int kind, float gain) {
  if (kind < 1 || kind > FL_COUNT || emoFlash.kind || emoFlash.cool > 0) { return false; }
  emoFlashStart((uint8_t)kind, gain);
  return true;
}

static int emoFlashByName(const char* s) {
  if (!s) { return -1; }
  for (int i = 1; i <= FL_COUNT; i++) { if (strcmp(s, FL_NAME[i]) == 0) { return i; } }
  return -1;
}

// One step: the level of the pattern playing, as an LED current. Master brightness dims the flashes too.
static void emoFlashStep(float dt) {
  EmoFlash& f = emoFlash;
  f.tokens += dt / EMO_FLASH_REFILL_S; if (f.tokens > EMO_FLASH_BUDGET) { f.tokens = EMO_FLASH_BUDGET; }
  if (f.cool > 0) { f.cool -= dt; }
  if (f.since < 1e6f) { f.since += dt; }
  if (!f.kind) { f.ma = 0; return; }
  float x = emoFlashLevel(f) * f.gain * emo.masterTarget;
  f.ma = x < 0.07f ? 0 : (uint8_t)(4 + 2 * (int)(x * (EMO_FLASH_MAX_MA - 4) * 0.5f + 0.5f));
  f.t += dt;
  if (f.t >= f.dur) { f.kind = 0; f.cool = EMO_FLASH_GAP_S; }
}

// Auto emote asks for a flash here (only its sparkle moments do). Refused while flashes are switched off, the eyes
// engine is off, an emote is shown by hand, the rover is held, a pattern is playing or has only just ended, the last
// auto flash began under EMO_FLASH_SPACING_S ago, or the budget is spent.
static bool emoFlashAsk(uint8_t kind, float gain) {
  EmoFlash& f = emoFlash;
  if (!kind || !f.on || f.hold || !emoAuto.on || emoAuto.manual || emoAuto.held) { return false; }
  if (f.kind || f.cool > 0 || f.since < EMO_FLASH_SPACING_S || f.tokens < 1.0f) { return false; }
  f.tokens -= 1.0f; f.since = 0;
  emoFlashStart(kind, gain);
  return true;
}

static void emoAutoInit() {
  memset(&emoAuto, 0, sizeof(emoAuto));
  emoAuto.on = true; emoAuto.base = EMO_ASLEEP; emoAuto.why = "boot"; emoAuto.transWhy = "";
  emoAuto.personGoneS = 999; emoAuto.radGoneS = 999; emoAuto.fidgetT = 12; emoAuto.cruiseMood = EMO_HAPPY;
  emoAuto.movingAgo = 999;
  emoAuto.sparkleT = emoRange(60.0f, 180.0f);
  emoFlashInit();
}

// A passing emote for something that has just happened. Events show on the eyes only: no light flash.
static void emoTransient(uint8_t id, float secs, const char* why) {
  emoAuto.trans = id; emoAuto.transLeft = secs; emoAuto.transWhy = why; emoAuto.transNext = 0;
}

// Thresholds below are estimates, not tuned on the rover.
#define EMO_LOW_BATT_V 10.5f       // 3.5 V per cell: "tired". Clears above 10.9 V.
#define EMO_BUMP_MG 420.0f         // a jolt this far from the resting reading (and 5 x the running vibration)
#define EMO_HANDLED_DPS 40.0f      // turned by hand while the wheels are stopped
#define EMO_SHAKEN_DPS 220.0f
#define EMO_TILT_DEG 22.0f
#define EMO_NEAR_MM 150.0f         // ToF: something close ahead
#define EMO_WARM_C 4.0f            // thermal: a pixel this much above the frame average is somebody
#define EMO_SLEEPY_S 120.0f        // idle this long: sleepy
#define EMO_ASLEEP_S 300.0f        // and this long: asleep
#define EMO_STILL_DPS 1.5f         // a step is still when its mean turn rate is under this (on the floor 0.1..0.7 °/s
                                   // on the unit, 2026-12-20; held level in a hand 0.7..2.5 and mostly far more)...
#define EMO_STILL_MG 20.0f         // ...and no accelerometer axis spreads more than this (floor about 7 mg between
                                   // reads on the unit, a still hand 15..45)
#define EMO_LAND_MG 80.0f          // a step spreading this much while held: touching down (or a jerk in the hand)
#define EMO_LAND_SETTLE_S 0.07f    // still this long after a jolt: set down (two steps)
#define EMO_HELD_NOLAND_S 0.4f     // no set-down in the first moments: the grip settling is not a landing
#define EMO_LIFT_TILT_DEG 20.0f    // turned this far from how it last rested, and not still, for 0.3 s: picked up
#define EMO_SLOW_TILT_DEG 6.0f     // a slow lift never reaches EMO_LIFT_MPS, but a hand tips it: turned this far from how
#define EMO_SLOW_TILT_S 0.5f       // it last rested, and not still, for this long. On the unit, 2026-12-27: three slow
                                   // lifts tipped 9..75 deg (8 missed one); knocks, pushes and turns on the floor set
                                   // off 3 deg but not 4 (host_tests/test_pickup.cpp replays both recordings)
#define EMO_SPARKLE_S 150.0f       // sparkle moments: mean wait, counted only while somebody is in view (thermal),
                                   // at least EMO_FLASH_SPACING_S
#define EMO_HELD_MIN_S 0.6f        // held for less than this was a false alarm: no "set down" surprise

// Pick the emote. Returns the emote to show, sets emoAuto.why, and points the gaze (emo.att*).
static uint8_t emoAutoStep(const EmoIn& in, float dt) {
  EmoAuto& a = emoAuto; EmoImu& imu = emoImu;
  float l = in.l, r = in.r;
  bool moving = fabsf(l) + fabsf(r) > 0.06f;
  float v = 0.5f * (l + r), w = 0.5f * (r - l);
  bool wasAsleepish = a.base == EMO_SLEEPY || a.base == EMO_ASLEEP;
  a.bootS += dt;

  if (moving) {
    if (a.idleS > 20.0f && a.trans == 0) { emoTransient(EMO_EXCITED, 1.8f, "drive start"); }
    a.idleS = 0; a.moveS += dt; a.movingAgo = 0;
  } else { a.idleS += dt; a.moveS = 0; a.movingAgo += dt; }

  // link lost: the heartbeat stopped the motors while they were being driven
  if (in.hbTimeout && !a.prevHb && a.movingAgo < 0.5f) { a.linkLost = true; a.lostS = 0; }
  if (in.sinceCmdMs < 1000) { a.linkLost = false; }
  a.prevHb = in.hbTimeout;

  // battery
  if (in.volts > 5.0f) {
    if (in.volts < EMO_LOW_BATT_V) { a.lowS += dt; if (a.lowS > 15.0f) { a.lowBatt = true; } }
    else { a.lowS = 0; if (in.volts > EMO_LOW_BATT_V + 0.4f) { a.lowBatt = false; } }
  }

  // IMU events
  float tilt = 0; bool upside = false;
  if (imu.ok) {
    float n = sqrtf(imu.lx * imu.lx + imu.ly * imu.ly + imu.lz * imu.lz);
    if (n > 300.0f) { tilt = acosf(emoClamp(imu.lz / n, -1.0f, 1.0f)) * 57.2958f; upside = imu.lz < -500.0f; }
    a.bumpCool -= dt; a.bumpHeat -= dt / 8.0f; if (a.bumpHeat < 0) { a.bumpHeat = 0; }

    // picked up and set down. Held: lifted (upward speed over EMO_LIFT_MPS), dropped (well under 1 g), or turned well
    // away from how it last rested while being moved (a little is enough if it goes on: a slow lift). Only with the
    // wheels stopped for a second: driving shakes it too much to tell, and a drive command ends it. Set down: still for two steps within 0.5 s of a jolt, or still for
    // 1 s (put down gently). First tried on the unit 2026-12-20; thresholds are still estimates.
    float span = 0;
    for (int k = 0; k < 3; k++) { float d = imu.hi[k] - imu.lo[k]; if (d > span) { span = d; } }
    float mag = sqrtf(imu.px * imu.px + imu.py * imu.py + imu.pz * imu.pz);
    float gMean = imu.gN ? imu.gSum / imu.gN : 0.0f;
    bool quiet = gMean < EMO_STILL_DPS && span < EMO_STILL_MG;
    bool still = quiet && fabsf(mag - imu.gRef) < 50.0f;    // and not being pushed: |a| is what it is at rest
    a.stillS = still ? a.stillS + dt : 0;
    if (quiet && !a.held && mag > 300.0f) {           // learn how it rests, from the latest sample
      imu.gRef += (mag - imu.gRef) * (dt / (2.0f + dt));
      imu.rx = imu.px / mag; imu.ry = imu.py / mag; imu.rz = imu.pz / mag;
    }
    if (moving) { a.held = false; a.tiltOffS = 0; a.slowLiftS = 0; }
    else if (!a.held) {
      float off = 0;
      if (n > 300.0f) {
        off = acosf(emoClamp((imu.lx * imu.rx + imu.ly * imu.ry + imu.lz * imu.rz) / n, -1.0f, 1.0f)) * 57.2958f;
      }
      a.tiltOffS = (off > EMO_LIFT_TILT_DEG && !still) ? a.tiltOffS + dt : 0;
      a.slowLiftS = (off > EMO_SLOW_TILT_DEG && !still) ? a.slowLiftS + dt : 0;
      if (a.movingAgo > 1.0f && a.bootS > 3.0f &&
          (imu.vMax >= EMO_LIFT_MPS || imu.downMax >= EMO_FALL_S || a.tiltOffS > 0.3f ||
           a.slowLiftS > EMO_SLOW_TILT_S)) {
        a.held = true; a.heldS = 0; a.contactS = 99; a.tiltOffS = 0; a.slowLiftS = 0; a.stillS = 0;
        a.trans = 0; a.transNext = 0; a.shakeS = 0; a.handledS = 0; a.handledLatch = true;
        if (a.idleS > 30.0f) { a.idleS = 30.0f; }       // being picked up wakes it
      }
    } else {
      a.heldS += dt;
      a.contactS = span > EMO_LAND_MG ? 0 : a.contactS + dt;
      if (a.heldS >= EMO_HELD_NOLAND_S && ((a.contactS < 0.5f && a.stillS >= EMO_LAND_SETTLE_S) || a.stillS >= 1.0f)) {
        a.held = false;
        imu.lx = imu.px; imu.ly = imu.py; imu.lz = imu.pz;   // rest from here: the slow average would lag a turn in the hand
        imu.vUp = 0;
        a.bumpCool = 0.7f;                                    // and the thud is not a bump
        if (a.heldS >= EMO_HELD_MIN_S) {
          emoTransient(EMO_SURPRISED, 1.0f, "set down"); a.transNext = EMO_CURIOUS; a.transNextS = 3.0f;
        }
      }
    }

    if (!a.held) {
      float bumpAt = 5.0f * imu.vib > EMO_BUMP_MG ? 5.0f * imu.vib : EMO_BUMP_MG;
      if (imu.peak > bumpAt && a.bumpCool <= 0 && a.bootS > 3.0f) {
        a.bumpCool = 0.7f; a.bumpHeat += 1.0f;
        if (a.bumpHeat >= 2.4f) { emoTransient(EMO_ANGRY, 5.0f, "bumped again"); a.bumpHeat = 1.2f; }   // third in about 10 s
        else { emoTransient(EMO_STARTLED, 1.4f, "bump"); }
        if (a.idleS > 30.0f) { a.idleS = 30.0f; }           // a bump wakes it
      }
      // turned round by hand on the floor (no lift): surprised, then a look round
      if (!moving && a.idleS > 1.5f && imu.gyro > EMO_HANDLED_DPS) { a.handledS += dt; }
      else { a.handledS -= dt; if (a.handledS < 0) { a.handledS = 0; a.handledLatch = false; } }
      if (a.handledS > 0.25f && !a.handledLatch && a.trans != EMO_STARTLED && a.trans != EMO_ANGRY) {
        a.handledLatch = true;
        emoTransient(EMO_SURPRISED, 1.3f, "handled"); a.transNext = EMO_CURIOUS; a.transNextS = 4.0f;
        if (a.idleS > 30.0f) { a.idleS = 30.0f; }
      }
      if (!moving && imu.gyro > EMO_SHAKEN_DPS) { a.shakeS += dt; } else { a.shakeS -= 0.5f * dt; if (a.shakeS < 0) { a.shakeS = 0; } }
      if (a.shakeS > 0.7f) { emoTransient(EMO_DIZZY, 5.0f, "shaken"); a.shakeS = 0; }
    }
    a.upsideS = upside && !a.held ? a.upsideS + dt : 0;
    a.tiltS = (tilt > EMO_TILT_DEG && !upside && !a.held) ? a.tiltS + dt : 0;
    imu.peak = 0; imu.gyro = 0; imu.vMax = imu.vUp; imu.downMax = 0; imu.spanOpen = false; imu.gSum = 0; imu.gN = 0;
  }

  // people
  bool person = in.amgFresh && in.amgHotC > EMO_WARM_C;
  if (person) {
    if (!a.person && a.personGoneS > 20.0f && (a.trans == 0 || a.trans == EMO_SPARKLE)) { emoTransient(EMO_LOVE, 3.5f, "hello"); }
    a.personGoneS = 0;
    if (a.idleS > 30.0f) { a.idleS = 30.0f; }
  } else { a.personGoneS += dt; }
  a.person = person;
  bool rad = in.radFresh && in.radPresent;
  // radar presence flickers on and off, so it counts as news only after 20 s without it, and it never flashes
  if (rad && !a.radWas && !person && a.trans == 0 && !moving && a.radGoneS > 20.0f) {
    emoTransient(EMO_CURIOUS, 4.0f, "someone there");
    if (a.idleS > 30.0f) { a.idleS = 30.0f; }
  }
  a.radWas = rad;
  a.radGoneS = rad ? 0 : a.radGoneS + dt;

  // the standing state, most pressing first
  uint8_t cand = EMO_CALM; const char* why = "idle";
  float attX = 0, attY = 0, attW = 0;
  bool nearBy = in.tofFresh && in.tofMm < EMO_NEAR_MM;
  if (nearBy && moving && v > 0.1f) { a.blockedS += dt; } else { a.blockedS -= dt; if (a.blockedS < 0) { a.blockedS = 0; } }
  if (moving && fabsf(w) > 0.45f && fabsf(v) < 0.2f) { a.spinS += dt; } else { a.spinS -= 2.0f * dt; if (a.spinS < 0) { a.spinS = 0; } }
  if (a.linkLost) { a.lostS += dt; }

  if (a.upsideS > 0.4f) { cand = EMO_DIZZY; why = "upside down"; }
  else if (a.linkLost && a.lostS < 45.0f) { cand = EMO_CONFUSED; why = "link lost"; }
  else if (a.linkLost && a.lostS < 180.0f) { cand = EMO_SAD; why = "alone"; }
  else if (a.lowBatt) { cand = EMO_TIRED; why = "low battery"; }
  else if (nearBy) {
    if (a.blockedS > 2.0f) { cand = EMO_FRUSTRATED; why = "blocked"; } else { cand = EMO_WARY; why = "obstacle"; }
    attX = in.tofX; attW = 0.8f;
  }
  else if (a.tiltS > 0.8f) { cand = EMO_WARY; why = "tilted"; }
  else if (moving) {
    a.cruiseT -= dt;
    if (a.cruiseT <= 0) {
      static const uint8_t moods[8] = {EMO_HAPPY, EMO_HAPPY, EMO_HAPPY, EMO_CALM, EMO_CALM, EMO_SCANNING, EMO_FOCUSED, EMO_EXCITED};
      a.cruiseMood = moods[emoRand() % 8]; a.cruiseT = emoRange(8.0f, 20.0f);
    }
    if (a.spinS > 3.5f) { cand = EMO_DIZZY; why = "spinning"; }
    else if (fabsf(v) > 0.75f) { cand = EMO_DETERMINED; why = "full power"; }
    else if (v < -0.12f) { cand = EMO_WARY; why = "reversing"; }
    else if (person) { cand = EMO_FOCUSED; why = "tracking"; }
    else { cand = a.cruiseMood; why = "cruising"; }
    attX = emoClamp(w * 1.6f, -1.0f, 1.0f); attY = emoClamp(-0.4f * v, -0.5f, 0.5f);
    attW = fabsf(w) > 0.15f ? 0.85f : 0.35f;
    if (person) { attX = in.amgX; attY = in.amgY; attW = 0.85f; }
  }
  else if (person) { cand = EMO_HAPPY; why = "sees you"; attX = in.amgX; attY = in.amgY; attW = 0.85f; }
  else if (a.idleS > EMO_ASLEEP_S) { cand = EMO_ASLEEP; why = "asleep"; }
  else if (a.idleS > EMO_SLEEPY_S) { cand = EMO_SLEEPY; why = "dozing"; }
  else if (a.bootS < 2.5f) { cand = EMO_SLEEPY; why = "waking"; }
  else {
    a.fidgetT -= dt;
    if (a.fidgetT <= 0 && a.trans == 0) {
      static const uint8_t fid[8] = {EMO_CURIOUS, EMO_CURIOUS, EMO_THINKING, EMO_THINKING, EMO_HAPPY, EMO_SCANNING, EMO_FOCUSED, EMO_WARY};
      uint8_t f = fid[emoRand() % 8];
      emoTransient(f, emoRange(2.5f, 5.5f), "fidget");
      a.fidgetT = emoRange(10.0f, 35.0f);
    }
  }
  // sparkle moments: now and then, with somebody in view (the thermal camera sees them: radar alone is not "in view")
  // while it is awake, stopped and content, the eyes go golden and glittering, look at them, and the spectral board's
  // LEDs twinkle: "sparkling for you". Nobody in view: no sparkle, and the wait does not count down (owner,
  // 2026-12-20). The only auto flash there is.
  if (person && !moving && !a.held && (cand == EMO_CALM || cand == EMO_HAPPY) && a.bootS > 20.0f) {
    a.sparkleT -= dt;
    if (a.sparkleT <= 0 && a.trans == 0) {
      emoTransient(EMO_SPARKLE, emoRange(4.0f, 6.5f), "sparkling for you");
      float r = emoFrand();
      emoFlashAsk(r < 0.55f ? FL_TWINKLE : (r < 0.8f ? FL_SWELL : FL_HEART), 1.0f);
      a.sparkleT = emoExp(EMO_SPARKLE_S, EMO_FLASH_SPACING_S, 2.5f * EMO_SPARKLE_S);
    }
  }
  if (person && attW > 0 && (a.trans == EMO_LOVE || a.trans == EMO_SPARKLE)) { attW = 0.85f; }
  emo.attX = attX; emo.attY = attY; emo.attWTarget = attW;

  // change the standing state once the new one has lasted a moment and the old one has had its time
  a.baseAge += dt;
  if (cand != a.base) {
    if (cand != a.cand) { a.cand = cand; a.candT = 0; }
    a.candT += dt;
    bool urgent = cand == EMO_DIZZY || cand == EMO_CONFUSED || cand == EMO_WARY || cand == EMO_DETERMINED;
    if (a.candT > 0.3f && (a.baseAge > 1.2f || urgent)) {
      bool waking = wasAsleepish && cand != EMO_SLEEPY && cand != EMO_ASLEEP && a.bootS > 3.0f;
      a.base = cand; a.why = why; a.baseAge = 0;
      if (waking && a.trans == 0) { emoTransient(EMO_SURPRISED, 1.1f, "woken"); }
    }
  } else { a.cand = cand; a.candT = 0; a.why = why; }

  // a passing emote on top of the standing one
  if (a.trans) {
    a.transLeft -= dt;
    if (a.transLeft <= 0) {
      if (a.transNext) { a.trans = a.transNext; a.transLeft = a.transNextS; a.transNext = 0; a.transWhy = "looking"; }
      else { a.trans = 0; }
    }
  }
  if (a.held) { return EMO_ALARMED; }       // off the ground: over everything else
  return a.trans ? a.trans : a.base;
}

// One engine step with auto or manual selection. Returns the emote shown.
static uint8_t emoStep(const EmoIn& in, float dt) {
  EmoAuto& a = emoAuto;
  uint8_t pick = emoAutoStep(in, dt);       // always runs, so its timers are right when auto is switched back on
  emoFlashStep(dt);
  if (a.manual) {
    if (a.manualLeft >= 0) { a.manualLeft -= dt; if (a.manualLeft < 0) { a.manual = 0; } }
  }
  if (a.manual) { pick = a.manual; emo.attWTarget = 0; }
  else if (!a.on) { pick = a.shown ? a.shown : (uint8_t)EMO_CALM; emo.attWTarget = 0; }
  a.shown = pick;
  emoSet(pick);
  emoTick(dt);
  return pick;
}

// Why the emote shown was picked.
static const char* emoWhy() {
  EmoAuto& a = emoAuto;
  if (a.manual) { return "manual"; }
  if (!a.on) { return "auto off"; }
  if (a.held) { return "picked up"; }
  return a.trans ? a.transWhy : a.why;
}

// Show an emote by hand. holdS < 0: until changed. With auto on it returns to auto after holdS.
static void emoManual(int id, float holdS) {
  if (id < 1 || id > EMO_COUNT) { return; }
  emoAuto.manual = (uint8_t)id; emoAuto.manualLeft = holdS;
}

static int emoByName(const char* s) {
  if (!s) { return -1; }
  for (int i = 0; i <= EMO_COUNT; i++) { if (strcmp(s, EMO_NAME[i]) == 0) { return i; } }
  return -1;
}

#endif
