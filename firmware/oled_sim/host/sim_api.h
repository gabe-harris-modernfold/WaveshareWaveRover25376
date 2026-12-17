// Simulator-only API: scene registration and telemetry knobs.
// Use it only inside `#ifdef OLED_SIM` blocks so scene files stay valid firmware code.
#pragma once

typedef void (*SimFn)();

void simRegisterScene(const char *name, const char *description, SimFn setup, SimFn loop);

// A knob writes a value into a sketch global before every loop() (and while a scene
// sits in delay()). The viewer shows it as a slider; `--set name=value` sets it from
// the command line. scene == nullptr makes it a global knob, shown for every scene.
void simRegisterKnob(const char *scene, const char *name, float min, float max, float def,
                     const char *unit, float *f, double *d, int *i);
float simKnob(const char *name); // current value, for sim-only code

struct SimSceneRegistrar {
  SimSceneRegistrar(const char *name, const char *description, SimFn setup, SimFn loop) {
    simRegisterScene(name, description, setup, loop);
  }
};
struct SimKnobRegistrar {
  SimKnobRegistrar(const char *scene, const char *name, float mn, float mx, float def, const char *unit, float *t) {
    simRegisterKnob(scene, name, mn, mx, def, unit, t, nullptr, nullptr);
  }
  SimKnobRegistrar(const char *scene, const char *name, float mn, float mx, float def, const char *unit, double *t) {
    simRegisterKnob(scene, name, mn, mx, def, unit, nullptr, t, nullptr);
  }
  SimKnobRegistrar(const char *scene, const char *name, float mn, float mx, float def, const char *unit, int *t) {
    simRegisterKnob(scene, name, mn, mx, def, unit, nullptr, nullptr, t);
  }
};

// OLED_SIM_SCENE(eyes, "Robot eyes", eyesSetup, eyesLoop);
// setup runs once after the firmware's init_oled(); loop runs repeatedly, like loop().
#define OLED_SIM_SCENE(id, description, setupFn, loopFn) \
  static SimSceneRegistrar oledSimScene_##id(#id, description, setupFn, loopFn)

// OLED_SIM_KNOB(eyes, mood, oledEyesMood, 0, 3, 0, "");   knob shown only for scene "eyes"
#define OLED_SIM_KNOB(scene, name, target, mn, mx, def, unit) \
  static SimKnobRegistrar oledSimKnob_##scene##_##name(#scene, #name, mn, mx, def, unit, &(target))

// OLED_SIM_GLOBAL_KNOB(voltage, loadVoltage_V, 8.0, 13.0, 11.1, "V");   shown for every scene
#define OLED_SIM_GLOBAL_KNOB(name, target, mn, mx, def, unit) \
  static SimKnobRegistrar oledSimKnob_global_##name(nullptr, #name, mn, mx, def, unit, &(target))
