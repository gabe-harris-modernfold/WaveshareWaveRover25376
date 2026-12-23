// Black box and crash records. Project addition, see CHANGES.md and docs/subsystems/firmware/diagnostics.md.
//
// Black box: a small struct in RTC memory (kept over a reset, lost on a power cycle) that says what the board was
// doing: which loop() task was running, which command, the last command, free heap, battery voltage, wheel PWM,
// Wi-Fi state. loop() keeps it current (bbStage, bbCmdBegin/End every time; bbTick once a second from diag.h).
//
// Crash record: at boot, after a reset that was not asked for (panic, watchdog, brown-out) or when the core-dump
// partition holds a dump not seen before, crashBootRecord() writes /crash/<n>.json to LittleFS: the reset reason,
// the previous run's black box, the core dump's summary (crashed task, PC, backtrace addresses: the ESP-IDF core
// dump to flash is already on in core 2.0.11 and the default partition table has the 64 kB "coredump" partition)
// and the last lines of the event log from before the reset. The newest CRASH_KEEP records are kept. After
// CRASH_STREAK_MAX abnormal boots in a row no more files are written (a boot loop must not wear the flash) until
// the board has run for BB_HEALTHY_MS. {"T":162} lists and reads them; GET /coredump returns the raw dump;
// firmware/tools/crash.py does both and turns the addresses into source lines.

#ifndef CRASH_BOX_H
#define CRASH_BOX_H

#include <rom/rtc.h>
#include <esp_core_dump.h>
#include <esp_partition.h>
#include <esp_ota_ops.h>
#include <Preferences.h>

#if __has_include("build_id.h")
#include "build_id.h"   // written by firmware/tools/build.ps1, git-ignored
#endif
#ifndef BUILD_ID
#define BUILD_ID "unknown"
#endif

#define BB_MAGIC 0x42423033UL
#define BB_STAGE_IDLE 0xFF          // between loop() passes
#define BB_STAGE_SETUP 0xFE         // still in setup()
#define BB_HEALTHY_MS 60000UL       // running this long ends a run of crashes
#define CRASH_KEEP 6
#define CRASH_STREAK_MAX 5
#define CRASH_TAIL_LINES 24
#define CRASH_DIR "/crash"

enum { SRC_NONE, SRC_SERIAL, SRC_HTTP, SRC_ESPNOW, SRC_MISSION, SRC_N };
const char* const SRC_NAME[SRC_N] = {"", "serial", "http", "espnow", "mission"};
// Set by whoever is about to call jsonCmdReceiveHandler(), taken there (uart_ctrl.h). Not set = a mission step.
uint8_t cmdSrcNext = SRC_MISSION;

// Why the board restarted on purpose (bb.why, set just before the restart).
enum { BB_WHY_NONE, BB_WHY_CMD, BB_WHY_OTA, BB_WHY_ROLLBACK, BB_WHY_TEST, BB_WHY_N };
const char* const BB_WHY_NAME[BB_WHY_N] = {"", "T:600", "update", "rollback", "test"};

struct BlackBox {
  uint32_t magic;
  uint32_t boots;          // boots since the last power-on
  uint32_t streak;         // abnormal boots in a row
  char build[20];          // the build that wrote this box
  uint32_t upMs;           // millis() at the last tick
  uint32_t utc;            // epoch seconds at the last tick, 0 = clock not set
  uint32_t heap, heapMin;
  uint32_t loopMaxUs;      // longest loop() pass
  uint32_t lastCmdMs;      // millis() of the last command
  int16_t cmdT;            // command being run now, 0 = none
  int16_t lastT;
  int16_t mv;              // battery, mV
  int16_t pwmL, pwmR;
  int8_t rssi;
  uint8_t cmdSrc, lastSrc; // SRC_*
  uint8_t stage;           // loop() task running now, or BB_STAGE_*
  uint8_t sta;             // home Wi-Fi link up
  uint8_t why;             // BB_WHY_*
  uint8_t stall;           // guard.h: bit 0 the guard reset the board because loop() was stuck,
                           // bit 1 it had cut the motors and loop() never got to deal with that
};

RTC_NOINIT_ATTR BlackBox bb;
BlackBox bbPrev;                    // the previous run's box, as found at boot
bool bbPrevValid = false;
esp_reset_reason_t bootReason = ESP_RST_UNKNOWN;
uint8_t bootRtc[2] = {0, 0};        // raw ROM reset codes, core 0 and 1
uint32_t logPrevTail = 0;           // log position of the last lines written before this boot
int crashWritten = 0;               // number of the record written this boot, 0 = none

const char* loopStageName(uint8_t i);   // sched.h

const char* resetReasonName(esp_reset_reason_t r) {
  switch (r) {
  case ESP_RST_POWERON:   return "poweron";
  case ESP_RST_EXT:       return "ext";
  case ESP_RST_SW:        return "sw";
  case ESP_RST_PANIC:     return "panic";
  case ESP_RST_INT_WDT:   return "int_wdt";
  case ESP_RST_TASK_WDT:  return "task_wdt";
  case ESP_RST_WDT:       return "wdt";
  case ESP_RST_DEEPSLEEP: return "deepsleep";
  case ESP_RST_BROWNOUT:  return "brownout";
  case ESP_RST_SDIO:      return "sdio";
  default:                return "unknown";
  }
}

bool resetAbnormal(esp_reset_reason_t r) {
  return r == ESP_RST_PANIC || r == ESP_RST_INT_WDT || r == ESP_RST_TASK_WDT || r == ESP_RST_WDT ||
         r == ESP_RST_BROWNOUT;
}

inline void bbStage(uint8_t s) { bb.stage = s; }

inline void bbCmdBegin(int t, uint8_t src) {
  bb.cmdT = (int16_t)t;
  bb.cmdSrc = src;
}

inline void bbCmdEnd() {
  bb.lastT = bb.cmdT;
  bb.lastSrc = bb.cmdSrc;
  bb.lastCmdMs = millis();
  bb.cmdT = 0;
  bb.cmdSrc = SRC_NONE;
}

// Call just before a restart that is wanted, so the next boot does not report it as a crash.
void bbMarkRestart(uint8_t why) {
  bb.why = why;
  bb.upMs = millis();
}

// Once, early in setup() (after logSetup): read why we booted and take over the previous run's black box.
void bbSetup() {
  bootReason = esp_reset_reason();
  bootRtc[0] = (uint8_t)rtc_get_reset_reason(0);
  bootRtc[1] = (uint8_t)rtc_get_reset_reason(1);
  bbPrevValid = bb.magic == BB_MAGIC && bootReason != ESP_RST_POWERON;
  if (bbPrevValid) { bbPrev = bb; } else { memset(&bbPrev, 0, sizeof(bbPrev)); }
  bbPrev.build[sizeof(bbPrev.build) - 1] = 0;

  uint32_t boots = bbPrevValid ? bbPrev.boots + 1 : 1;
  uint32_t streak = bbPrevValid ? bbPrev.streak : 0;
  if (resetAbnormal(bootReason)) { streak++; } else { streak = 0; }
  memset(&bb, 0, sizeof(bb));
  bb.magic = BB_MAGIC;
  bb.boots = boots;
  bb.streak = streak;
  strlcpy(bb.build, BUILD_ID, sizeof(bb.build));
  bb.stage = BB_STAGE_SETUP;
  bb.heap = bb.heapMin = esp_get_free_heap_size();

  logPrevTail = logRingKept ? logRingTail(logRing, CRASH_TAIL_LINES) : logRing.total;
  char mark[96];
  snprintf(mark, sizeof(mark), "boot %lu %s build %s", (unsigned long)boots, resetReasonName(bootReason), BUILD_ID);
  logAppend('B', mark);
  if (bbPrevValid && bootReason == ESP_RST_SW && bbPrev.why == BB_WHY_NONE) {
    rlog(LOG_W, "restart by software, not announced (after %lu ms)", (unsigned long)bbPrev.upMs);
  }
}


// ---- core dump in flash

const esp_partition_t* crashDumpPart() {
  return esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_COREDUMP, NULL);
}

// A valid core dump is in flash: its flash address, size and the CRC32 stored at its end.
bool crashDumpInfo(size_t& addr, size_t& size, uint32_t& crc) {
  const esp_partition_t* part = crashDumpPart();
  if (!part || esp_core_dump_image_get(&addr, &size) != ESP_OK || size < 8 || size > part->size) { return false; }
  crc = 0;
  return esp_partition_read(part, addr - part->address + size - 4, &crc, 4) == ESP_OK;
}

uint32_t crashDumpSeen() {
  Preferences p;
  uint32_t v = 0;
  if (p.begin("diag", true)) { v = p.getUInt("dump", 0); p.end(); }
  return v;
}

void crashDumpMarkSeen(uint32_t crc) {
  Preferences p;
  if (p.begin("diag", false)) { p.putUInt("dump", crc); p.end(); }
}

void crashHex(char* out, size_t n, uint32_t v) { snprintf(out, n, "0x%08lx", (unsigned long)v); }

// Adds "dump": {...} from the core dump's summary. Returns false when the summary cannot be read.
bool crashDumpSummary(JsonObject o, size_t size) {
  esp_core_dump_summary_t* s = (esp_core_dump_summary_t*)malloc(sizeof(esp_core_dump_summary_t));
  if (!s) { return false; }
  bool ok = esp_core_dump_get_summary(s) == ESP_OK;
  if (ok) {
    char hex[12];
    s->exc_task[sizeof(s->exc_task) - 1] = 0;
    o["size"] = size;
    o["task"] = String(s->exc_task);
    crashHex(hex, sizeof(hex), s->exc_pc);
    o["pc"] = String(hex);
    o["cause"] = s->ex_info.exc_cause;
    crashHex(hex, sizeof(hex), s->ex_info.exc_vaddr);
    o["vaddr"] = String(hex);
    JsonArray bt = o["bt"].to<JsonArray>();
    uint32_t depth = s->exc_bt_info.depth > 16 ? 16 : s->exc_bt_info.depth;
    for (uint32_t i = 0; i < depth; i++) {
      crashHex(hex, sizeof(hex), s->exc_bt_info.bt[i]);
      bt.add(String(hex));
    }
    o["corrupt"] = s->exc_bt_info.corrupted ? 1 : 0;
    char elf[17];
    memcpy(elf, s->app_elf_sha256, 16);   // already hex text
    elf[16] = 0;
    for (uint8_t i = 0; i < 16; i++) { if (elf[i] && !isxdigit((unsigned char)elf[i])) { elf[i] = '?'; } }
    o["elf"] = String(elf);
  }
  free(s);
  return ok;
}


// ---- crash records in LittleFS

int crashFileNumber(const char* name) {   // "12.json" -> 12, anything else -> 0
  const char* base = strrchr(name, '/');
  base = base ? base + 1 : name;
  char* end = NULL;
  long n = strtol(base, &end, 10);
  return (n > 0 && n < 100000 && end && strcmp(end, ".json") == 0) ? (int)n : 0;
}

// Record numbers held, ascending. Returns the count (at most max).
int crashList(int* out, int max) {
  int k = 0;
  File dir = LittleFS.open(CRASH_DIR);
  if (!dir || !dir.isDirectory()) { return 0; }
  for (File f = dir.openNextFile(); f; f = dir.openNextFile()) {
    int n = crashFileNumber(f.name());
    f.close();
    if (n <= 0 || k >= max) { continue; }
    int i = k++;
    while (i > 0 && out[i - 1] > n) { out[i] = out[i - 1]; i--; }
    out[i] = n;
  }
  return k;
}

String crashPath(int n) { return String(CRASH_DIR) + "/" + String(n) + ".json"; }

int crashClear() {
  int nums[CRASH_KEEP + 8];
  int k = crashList(nums, CRASH_KEEP + 8);
  for (int i = 0; i < k; i++) { LittleFS.remove(crashPath(nums[i])); }
  return k;
}

void crashAddBox(JsonDocument& doc, const BlackBox& b) {
  doc["boot"] = b.boots;
  doc["build"] = String(b.build);
  doc["up"] = b.upMs;
  if (b.utc) { doc["utc"] = b.utc; }
  bool sameBuild = strcmp(b.build, BUILD_ID) == 0;   // task numbers belong to a build
  if (b.stage == BB_STAGE_IDLE) { doc["stage"] = "idle"; }
  else if (b.stage == BB_STAGE_SETUP) { doc["stage"] = "setup"; }
  else if (sameBuild) { doc["stage"] = loopStageName(b.stage); }
  else { doc["stage"] = String("#") + String(b.stage); }
  if (b.cmdT) {
    doc["cmd"]["T"] = b.cmdT;
    doc["cmd"]["src"] = SRC_NAME[b.cmdSrc < SRC_N ? b.cmdSrc : 0];
  }
  if (b.lastT) {
    doc["last"]["T"] = b.lastT;
    doc["last"]["src"] = SRC_NAME[b.lastSrc < SRC_N ? b.lastSrc : 0];
    doc["last"]["ms"] = b.lastCmdMs;
  }
  doc["heap"] = b.heap;
  doc["heap_min"] = b.heapMin;
  doc["v"] = b.mv / 1000.0f;
  doc["pwm"][0] = b.pwmL;
  doc["pwm"][1] = b.pwmR;
  doc["sta"] = b.sta;
  if (b.sta) { doc["rssi"] = b.rssi; }
  doc["loop_max"] = b.loopMaxUs / 1000;
  if (b.stall & 1) { doc["stall"] = 1; }
  if (b.stall & 2) { doc["cut"] = 1; }
}

// Once, in setup() after LittleFS is mounted. Writes a record if the last run ended badly.
void crashBootRecord() {
  size_t addr = 0, size = 0;
  uint32_t crc = 0;
  bool haveDump = crashDumpInfo(addr, size, crc);
  bool newDump = haveDump && crc != crashDumpSeen();
  bool abnormal = resetAbnormal(bootReason);
  if (!abnormal && !newDump) { return; }

  if (bbPrevValid && (bbPrev.stall & 1)) {
    rlog(LOG_E, "last run: loop stuck in %s, reset by the guard", bbPrev.stage == BB_STAGE_IDLE ? "idle" : "a task");
  }
  rlog(LOG_E, "last run ended in %s%s", resetReasonName(bootReason), newDump ? ", core dump saved" : "");
  if (bb.streak > CRASH_STREAK_MAX) {
    rlog(LOG_E, "crash %lu in a row: no record written", (unsigned long)bb.streak);
    return;
  }
  if (!flashStatus) { rlog(LOG_E, "no file system: crash record not written"); return; }

  JsonDocument doc;
  int nums[CRASH_KEEP + 8];
  int k = crashList(nums, CRASH_KEEP + 8);
  int n = k ? nums[k - 1] + 1 : 1;
  doc["n"] = n;
  doc["reason"] = resetReasonName(bootReason);
  doc["rst"][0] = bootRtc[0];
  doc["rst"][1] = bootRtc[1];
  doc["streak"] = bb.streak;
  if (!abnormal) {
    // The dump is from an earlier run (first boot of a build with crash records, or a record that could not be
    // written then): the black box no longer describes that run, so it is left out.
    doc["old"] = 1;
    doc["build"] = BUILD_ID;
  } else if (bbPrevValid) {
    crashAddBox(doc, bbPrev);
  } else {
    doc["box"] = 0;
  }
  if (newDump) {
    if (!crashDumpSummary(doc["dump"].to<JsonObject>(), size)) { doc["dump"]["size"] = size; }
  }
  JsonArray tail = doc["log"].to<JsonArray>();
  char line[LOG_LINE_MAX + 16];
  uint32_t pos = logPrevTail;
  while (abnormal && pos != logBootPos && logRingLine(logRing, pos, line, sizeof(line))) {
    if ((uint32_t)(logBootPos - pos) > LOG_RING_BYTES) { break; }   // ran into this boot's lines
    tail.add(String(line));
  }

  LittleFS.mkdir(CRASH_DIR);
  File f = LittleFS.open(crashPath(n), "w");
  if (!f) { rlog(LOG_E, "crash record %d: cannot open the file", n); return; }
  size_t wrote = serializeJson(doc, f);
  f.close();
  if (newDump) { crashDumpMarkSeen(crc); }
  crashWritten = n;
  rlog(LOG_W, "crash record %d written (%u bytes)", n, (unsigned)wrote);
  for (int i = 0; i + CRASH_KEEP <= k; i++) { LittleFS.remove(crashPath(nums[i])); }   // keep the newest
}

#endif
