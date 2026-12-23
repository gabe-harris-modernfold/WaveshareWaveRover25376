// Motor guard: the motion failsafe when loop() is not running. Project addition, see CHANGES.md.
//
// The firmware's heartbeat stop (heartBeatCtrl, movtion_module.h) lives in loop(), so anything that blocks loop()
// (a stuck I2C bus, a long HTTP transfer, a Wi-Fi join, a bug) used to leave the wheels running (defect F2). This is
// a 50 ms esp_timer callback, in its own task, that applies the same rule from outside:
//
//   loop() silent for GUARD_STALL_MS, a drive command in force (the heartbeat has not stopped it) and the last
//   motion command older than HEART_BEAT_DELAY  ->  all four H-bridge inputs low (the TB6612 outputs switch off).
//
// loop() then finds guardTripped, stops properly and logs it. With loop() healthy the guard never acts: the
// heartbeat stops the motors first, at exactly HEART_BEAT_DELAY. A heartbeat set to <= 0 ({"T":136}, defect F1)
// switches this off as well, as it does the heartbeat.
//
// Missions keep their vendor behaviour: a step may start the wheels and a later step stop them, with loop() not
// running in between. missionPlay() and the mission delay (T:111) call guardBeat(), so the guard does not cut in.
//
// Second rule: no sign of life at all for guardResetMs (2 min) means loop() is stuck for good. The guard marks the
// black box and calls abort(): the board saves a core dump, reboots and writes a crash record (crash_box.h). Long
// jobs that are fine (an update's upload, a Wi-Fi join) call guardAlive(), which feeds only this rule.

#ifndef GUARD_H
#define GUARD_H

#include <esp_timer.h>

#define GUARD_PERIOD_MS 50
#define GUARD_STALL_MS 300
#define GUARD_RESET_MS 120000UL

volatile uint32_t guardBeatMs = 0;      // last loop() pass or mission step
volatile uint32_t guardAliveMs = 0;     // last sign of life of any kind
volatile uint32_t guardResetMs = GUARD_RESET_MS;
volatile bool guardTripped = false;
volatile uint32_t guardTripStall = 0;   // how long loop() had been silent when the guard cut the motors
volatile uint32_t guardStallMax = 0;    // longest silence the guard has seen
uint32_t guardTrips = 0;
bool guardOn = false;
esp_timer_handle_t guardTimer = nullptr;

void guardBeat() {
  uint32_t now = millis();
  guardBeatMs = now;
  guardAliveMs = now;
}

void guardAlive() { guardAliveMs = millis(); }

void guardTimerCb(void*) {
  uint32_t now = millis();
  int32_t sinceBeat = (int32_t)(now - guardBeatMs);   // negative: loop() beat after `now` was read
  uint32_t stall = sinceBeat > 0 ? (uint32_t)sinceBeat : 0;
  if (stall > guardStallMax) { guardStallMax = stall; }
  if (stall > GUARD_STALL_MS && !heartbeatStopFlag && HEART_BEAT_DELAY > 0 &&
      (uint32_t)(now - lastCmdRecvTime) > (uint32_t)HEART_BEAT_DELAY + GUARD_STALL_MS &&
      (int32_t)(now - lastCmdRecvTime) > 0) {
    digitalWrite(AIN1, LOW);
    digitalWrite(AIN2, LOW);
    digitalWrite(BIN1, LOW);
    digitalWrite(BIN2, LOW);
    if (!guardTripped) { guardTripStall = stall; guardTripped = true; }
    bb.stall |= 2;                      // in the black box until loop() has dealt with it
  }
  if ((uint32_t)(now - guardAliveMs) > guardResetMs && (int32_t)(now - guardAliveMs) > 0) {
    bb.stall |= 1;
    bb.upMs = now;
    abort();
  }
}

// Once, at the end of setup().
void guardStart() {
  guardBeat();
  esp_timer_create_args_t args = {};
  args.callback = guardTimerCb;
  args.dispatch_method = ESP_TIMER_TASK;
  args.name = "guard";
  if (esp_timer_create(&args, &guardTimer) == ESP_OK &&
      esp_timer_start_periodic(guardTimer, GUARD_PERIOD_MS * 1000ULL) == ESP_OK) {
    guardOn = true;
  } else {
    rlog(LOG_E, "guard: timer did not start, no failsafe outside loop()");
  }
}

// Every loop() pass: finish what the guard started.
void guardLoop() {
  if (!guardTripped) { return; }
  uint32_t stall = guardTripStall;
  guardTripped = false;
  bb.stall &= ~2;
  guardTrips++;
  setGoalSpeed(0, 0);
  heartbeatStopFlag = true;
  rlog(LOG_E, "guard: loop() silent %lu ms with a drive command in force, motors cut", (unsigned long)stall);
}

#endif
