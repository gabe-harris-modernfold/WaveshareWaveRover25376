// loop() as a table of tasks, each timed. Project addition, see CHANGES.md.
//
// loopTasks[] (wave_rover.ino) lists what loop() does, in order: a name, a function and how often it runs (0 = every
// pass). schedRun() is one pass. For every task it keeps the run count, total and longest time, which {"T":160}
// reports, and it writes the task's number into the black box before calling it (crash_box.h), so a crash record
// names the task that was running. Nothing is pre-empted: a task that blocks still blocks the pass, it just shows.
//
// A pass longer than LOOP_SLOW_MS is logged (at most once every 5 s) with the task that took longest.

#ifndef SCHED_H
#define SCHED_H

#define LOOP_SLOW_MS 250

struct LoopTask {
  const char* name;      // up to 7 characters
  void (*fn)();
  uint16_t everyMs;      // 0 = every pass
  uint32_t due;
  uint32_t runs;
  uint64_t sumUs;
  uint32_t maxUs;
};

extern LoopTask loopTasks[];
extern const uint8_t LOOP_TASK_N;

struct LoopStats {
  uint32_t passes;
  uint32_t maxUs;        // longest pass since boot or the last reset of the numbers
  uint32_t hz;           // passes in the last whole second
  uint32_t secStart, secPasses;
  uint32_t slow;         // passes over LOOP_SLOW_MS
  uint32_t slowLogAt;
};
LoopStats loopStats;

void guardBeat();        // guard.h

const char* loopStageName(uint8_t i) { return i < LOOP_TASK_N ? loopTasks[i].name : "?"; }

void schedResetStats() {
  for (uint8_t i = 0; i < LOOP_TASK_N; i++) { loopTasks[i].runs = 0; loopTasks[i].sumUs = 0; loopTasks[i].maxUs = 0; }
  loopStats.passes = 0;
  loopStats.maxUs = 0;
  loopStats.slow = 0;
}

void schedRun() {
  uint32_t passT0 = micros();
  uint32_t nowMs = millis();
  uint32_t worstUs = 0;
  uint8_t worst = 0;
  for (uint8_t i = 0; i < LOOP_TASK_N; i++) {
    LoopTask& t = loopTasks[i];
    if (t.everyMs) {
      if ((int32_t)(nowMs - t.due) < 0) { continue; }
      t.due += t.everyMs;
      if ((int32_t)(nowMs - t.due) >= 0) { t.due = nowMs + t.everyMs; }   // fell behind: no burst
    }
    bbStage(i);
    uint32_t t0 = micros();
    t.fn();
    uint32_t dt = micros() - t0;
    t.runs++;
    t.sumUs += dt;
    if (dt > t.maxUs) { t.maxUs = dt; }
    if (dt > worstUs) { worstUs = dt; worst = i; }
    if (dt > 2000) { nowMs = millis(); }
  }
  bbStage(BB_STAGE_IDLE);
  guardBeat();

  uint32_t passUs = micros() - passT0;
  loopStats.passes++;
  loopStats.secPasses++;
  if (passUs > loopStats.maxUs) { loopStats.maxUs = passUs; }
  if (passUs > bb.loopMaxUs) { bb.loopMaxUs = passUs; }
  nowMs = millis();
  if (nowMs - loopStats.secStart >= 1000) {
    loopStats.hz = loopStats.secPasses * 1000UL / (nowMs - loopStats.secStart);
    loopStats.secStart = nowMs;
    loopStats.secPasses = 0;
  }
  if (passUs > LOOP_SLOW_MS * 1000UL) {
    loopStats.slow++;
    if (logEvery(loopStats.slowLogAt, 5000)) {
      rlog(LOG_W, "slow pass %lu ms, %lu in %s (last cmd T:%d)", (unsigned long)(passUs / 1000),
           (unsigned long)(worstUs / 1000), loopTasks[worst].name, (int)bb.lastT);
    }
  }
}

#endif
