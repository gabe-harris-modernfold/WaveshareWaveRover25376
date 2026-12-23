// Diagnostics commands: board health, the event log, crash records. Project addition, see CHANGES.md and
// docs/subsystems/firmware/diagnostics.md.
//
// {"T":160}                  health -> {"T":1019,...}: build, uptime, why it booted, loop rate and longest pass, the time
//                            each loop() task takes, heap, serial and command counters, IMU read mode and errors,
//                            battery voltage / current / power, motor guard, Wi-Fi, log levels, crash record count
// {"T":160,"rst":1}          the same, then the loop and task timings start again from zero
// {"T":160,"tasks":0}        without the per-task list
// {"T":160,"i2c":0|1}        IMU reads at 100 kHz (0) or 400 kHz (1, the boot default; i2c_fast.h), for this boot.
//                            Reported as imu.khz; imu.fell = 1 when it went back to 100 kHz on its own
// {"T":160,"nap":0|1}        the web server's 1 ms sleep in every loop() pass with no client waiting: 0 drops it
//                            (the boot default since 2026-12-23: loop() runs flat out, about 7350 passes a second
//                            against 930, with no difference in current that could be measured), 1 puts it back;
//                            for this boot. Reported as loop.nap
//
// {"T":161}                  event log -> {"T":1020,"lines":[[ms,"W","text"],...],"next":pos,"more":0|1,...}
//                            Lines from before the last reset are kept (RTC memory); a "B" line marks each boot.
//   "n":k                    the last k lines; with "since": the first k after it
//   "since":pos              only lines after that position ("next" of an earlier reply)
//   "boot":1                 only this boot's lines
//   "lvl":1..4               only lines at least that severe (1 error, 2 warning, 3 info, 4 debug)
//   "keep":1..4              level kept in the log from now on (3 at boot); "echo":0..4 level also sent on serial as
//                            it happens (2 at boot, 0 none)
//   "clr":1                  empty the log
//   Over serial a request without "n" gets the last LOG_SERIAL_LINES lines; over HTTP all of them (streamed).
//
// {"T":162}                  crash records -> {"T":1021,"boot":{...},"dump":{...},"recs":[{...},...]}
// {"T":162,"n":k}            one record in full -> {"T":1021,"ok":1,"rec":{...}} (see crash_box.h for the fields)
// {"T":162,"clr":1}          delete the records; with "dump":1 also erase the core dump in flash
// {"T":162,"nonce":1}        the list, plus a single-use "nonce" for GET /coredump (below)
// {"T":162,"test":"panic","sure":1}   crash on purpose, to check all of this: "panic" (bad pointer), "abort",
//                            "int_wdt" (interrupts off), "stall" (loop() stuck; the guard resets it after 3 s).
//                            Refused while the wheels are driven or a new build is on trial.
// The raw core dump: GET /coredump?sig=<hex> (http_server.h). A dump holds the stacks of every task, which can
// contain secrets (the update key while a signature is checked, Wi-Fi passwords), so it is only given out over the
// home network and against a signature made with the update key (ota_update.h):
//   sig = HMAC-SHA256(key, "wave-rover-dump1|" + nonce), nonce from {"T":162,"nonce":1}, good for CRASH_NONCE_MS.
// firmware/tools/crash.py wraps all of it.
// Errors: {"T":1019|1020|1021,"ok":0,"err":"..."}.

#define LOG_SERIAL_LINES 20
#define DIAG_LOW_V 9.9f            // warn below this on battery (the UPS cuts out near 9 V)
#define DIAG_LOW_HEAP 20000UL

uint32_t serBad = 0;               // serial lines that were not JSON
uint32_t serOvf = 0;               // serial lines longer than the line buffer
uint32_t httpBad = 0;              // /js requests that were not JSON
uint32_t cmdCount[SRC_N] = {0, 0, 0, 0, 0};
uint32_t bootReadyMs = 0;          // millis() at the end of setup()
int crashCount = 0;                // crash records in flash
uint32_t diagHeapWarnAt = 0, diagVoltWarnAt = 0;
const char* crashTestKind = nullptr;
uint32_t crashTestAt = 0;
volatile uint32_t crashTestAddr = 0;


// Every second: battery and temperature (they used to be read every 10 s, by the OLED code: defect F13).
void powerLoop() {
  inaDataUpdate();
  espTempC = temperatureRead();
}


// Every second: keep the black box current, and say so when the board is running out of something.
void diagTick() {
  uint32_t heap = esp_get_free_heap_size();
  bb.upMs = millis();
  bb.heap = heap;
  bb.heapMin = esp_get_minimum_free_heap_size();
  bb.mv = (int16_t)constrain(loadVoltage_V * 1000.0f, -32000.0f, 32000.0f);
  bb.pwmL = (int16_t)emoPwmL;
  bb.pwmR = (int16_t)emoPwmR;
  bb.sta = WiFi.status() == WL_CONNECTED ? 1 : 0;
  bb.rssi = bb.sta ? (int8_t)constrain(WiFi.RSSI(), -127, 0) : 0;
  time_t t = time(NULL);
  bb.utc = t >= NTP_VALID_AFTER ? (uint32_t)t : 0;
  if (bb.streak && bb.upMs > BB_HEALTHY_MS) { bb.streak = 0; }
  i2cScanLate();

  if (heap < DIAG_LOW_HEAP && logEvery(diagHeapWarnAt, 60000)) {
    rlog(LOG_W, "heap low: %lu free, %lu at worst", (unsigned long)heap, (unsigned long)bb.heapMin);
  }
  if (!inaOff && loadVoltage_V > 5.0f && loadVoltage_V < DIAG_LOW_V && logEvery(diagVoltWarnAt, 60000)) {
    rlog(LOG_W, "battery low: %.2f V", loadVoltage_V);
  }

  if (crashTestKind && (int32_t)(millis() - crashTestAt) >= 0) {
    const char* kind = crashTestKind;
    crashTestKind = nullptr;
    rlog(LOG_W, "crash test: %s", kind);
    if (strcmp(kind, "panic") == 0) { *(volatile int*)crashTestAddr = 42; }
    else if (strcmp(kind, "abort") == 0) { abort(); }
    else if (strcmp(kind, "int_wdt") == 0) { portDISABLE_INTERRUPTS(); while (true) {} }
    else { guardResetMs = 3000; while (true) {} }   // "stall": the guard ends it
  }
}


void diagError(int t, const char* msg) {
  projReply("{\"T\":" + String(t) + ",\"ok\":0,\"err\":\"" + String(msg) + "\"}");
}


bool loopNap = false;              // the web server sleeps 1 ms in a pass with no client waiting (http_server.h)
void loopNapSet(bool on);          // http_server.h

void diagCmd(JsonDocument& cmd) {
  if (!cmd["i2c"].isNull()) {
    i2cFastOn = (cmd["i2c"] | 0) != 0;
    i2cFastFell = false;
    i2cFastFails = 0;
    rlog(LOG_I, "i2c: IMU reads at %d kHz", i2cFastOn ? 400 : 100);
  }
  if (!cmd["nap"].isNull()) {
    loopNapSet((cmd["nap"] | 1) != 0);
    rlog(LOG_I, "loop: 1 ms nap per pass %s", loopNap ? "on" : "off");
  }
  JsonDocument doc;
  doc["T"] = FEEDBACK_DIAG;
  doc["ok"] = 1;
  doc["build"] = BUILD_ID;
  doc["up"] = millis() / 1000;
  JsonObject boot = doc["boot"].to<JsonObject>();
  boot["n"] = bb.boots;
  boot["reason"] = resetReasonName(bootReason);
  boot["ms"] = bootReadyMs;
  if (bb.streak) { boot["streak"] = bb.streak; }
  if (crashWritten) { boot["crash"] = crashWritten; }
  JsonObject lp = doc["loop"].to<JsonObject>();
  lp["hz"] = loopStats.hz;
  lp["max_ms"] = serialized(String(loopStats.maxUs / 1000.0f, 1));
  lp["slow"] = loopStats.slow;
  lp["n"] = loopStats.passes;
  lp["nap"] = loopNap ? 1 : 0;
  doc["heap"] = esp_get_free_heap_size();
  doc["heap_min"] = esp_get_minimum_free_heap_size();
  doc["heap_blk"] = heap_caps_get_largest_free_block(MALLOC_CAP_8BIT);
  JsonObject ser = doc["ser"].to<JsonObject>();
  ser["bad"] = serBad;
  ser["ovf"] = serOvf;
  ser["drop"] = serDropped;
  ser["fb"] = fbSent;
  ser["baud"] = serBaud.baud;
  if (serBaud.trial) { ser["trial"] = baudTrialLeft(serBaud, millis()); }
  if (imuStreamMs || imuFbSent) {
    ser["imu"] = imuFbSent;
    ser["imu_skip"] = imuFbSkipped;
  }
  JsonObject cm = doc["cmd"].to<JsonObject>();
  for (uint8_t s = SRC_SERIAL; s < SRC_N; s++) { cm[SRC_NAME[s]] = cmdCount[s]; }
  cm["bad_http"] = httpBad;
  if (espNowDropped) { cm["espnow_drop"] = espNowDropped; }
  cm["last"] = bb.lastT;
  JsonObject im = doc["imu"].to<JsonObject>();
  ImuDiag id = imuDiagGet();
  im["mode"] = !id.found ? "none" : id.sync ? "lock" : "plain";
  im["n"] = id.reads;
  im["err"] = id.errs;
  im["skip"] = id.skips;
  im["mag_err"] = id.magErrs;
  im["khz"] = i2cFastOn ? 400 : 100;
  if (i2cFastFell) { im["fell"] = 1; }
  if (imuFailStreak >= IMU_FAIL_SLOW) { im["down"] = 1; }
  JsonObject pw = doc["pwr"].to<JsonObject>();
  pw["v"] = serialized(String(loadVoltage_V, 2));
  pw["ma"] = serialized(String(current_mA, 0));
  pw["mw"] = serialized(String(power_mW, 0));
  JsonObject gd = doc["guard"].to<JsonObject>();
  gd["on"] = guardOn ? 1 : 0;
  gd["trips"] = guardTrips;
  gd["stall"] = guardStallMax;
  JsonObject wf = doc["wifi"].to<JsonObject>();
  bool sta = WiFi.status() == WL_CONNECTED;
  wf["sta"] = sta ? 1 : 0;
  if (sta) { wf["rssi"] = WiFi.RSSI(); }
  wf["drops"] = wifiDropCount;
  JsonObject lg = doc["log"].to<JsonObject>();
  lg["keep"] = logKeep;
  lg["echo"] = logEcho;
  lg["err"] = logCount[LOG_E];
  lg["warn"] = logCount[LOG_W];
  lg["pos"] = logRing.total;
  doc["crashes"] = crashCount;
  if ((cmd["tasks"] | 1) != 0) {
    JsonArray tasks = doc["tasks"].to<JsonArray>();
    for (uint8_t i = 0; i < LOOP_TASK_N; i++) {
      JsonArray row = tasks.add<JsonArray>();
      row.add(loopTasks[i].name);
      row.add(loopTasks[i].runs);
      row.add(loopTasks[i].runs ? (uint32_t)(loopTasks[i].sumUs / loopTasks[i].runs) : 0);
      row.add(loopTasks[i].maxUs);
    }
  }
  projReply(doc);
  if ((cmd["rst"] | 0) != 0) {
    schedResetStats();
    guardStallMax = 0;
  }
}


// ---- event log, {"T":161}

struct LogReq { uint32_t from; uint16_t max; uint8_t lvl; };
LogReq logReq = {0, 0, LOG_D};

void logWrite(Print& out) {
  char line[LOG_LINE_MAX + 16];
  uint32_t pos = logReq.from;
  uint16_t n = 0;
  bool more = false;
  out.print("{\"T\":");
  out.print(FEEDBACK_LOG);
  out.print(",\"ok\":1,\"boot\":");
  out.print(bb.boots);
  out.print(",\"now\":");
  out.print(millis());
  histPrintUtc(out);
  out.print(",\"keep\":");
  out.print(logKeep);
  out.print(",\"echo\":");
  out.print(logEcho);
  out.print(",\"lines\":[");
  while (true) {
    uint32_t next = pos;
    portENTER_CRITICAL(&logMux);
    bool got = logRingLine(logRing, next, line, sizeof(line));
    portEXIT_CRITICAL(&logMux);
    if (!got) { break; }
    if (logReq.max && n >= logReq.max) { more = true; break; }
    pos = next;
    uint32_t ms; char letter; const char* text;
    if (!logSplit(line, ms, letter, text) || logLevelOf(letter) > logReq.lvl) { continue; }
    if (n++) { out.print(','); }
    out.print('[');
    out.print(ms);
    out.print(",\"");
    out.print(letter);
    out.print("\",\"");
    logPrintJsonText(out, text);
    out.print("\"]");
  }
  out.print("],\"n\":");
  out.print(n);
  out.print(",\"next\":");
  out.print(pos);
  out.print(",\"more\":");
  out.print(more ? 1 : 0);
  out.print('}');
}

void logCmd(JsonDocument& cmd) {
  int keep = cmd["keep"] | -1, echo = cmd["echo"] | -1, lvl = cmd["lvl"] | (int)LOG_D;
  if (!cmd["keep"].isNull() && (keep < LOG_E || keep > LOG_D)) { diagError(FEEDBACK_LOG, "keep: 1..4"); return; }
  if (!cmd["echo"].isNull() && (echo < 0 || echo > LOG_D)) { diagError(FEEDBACK_LOG, "echo: 0..4"); return; }
  if (lvl < LOG_E || lvl > LOG_D) { diagError(FEEDBACK_LOG, "lvl: 1..4"); return; }
  long n = cmd["n"] | 0L;
  if (n < 0 || n > 65535) { diagError(FEEDBACK_LOG, "n: 0..65535"); return; }
  if (keep >= 0) { logKeep = (uint8_t)keep; }
  if (echo >= 0) { logEcho = (uint8_t)echo; }
  if ((cmd["clr"] | 0) != 0) {
    portENTER_CRITICAL(&logMux);
    logRingReset(logRing);
    portEXIT_CRITICAL(&logMux);
    logBootPos = logEchoPos = 0;
  }
  bool hasSince = cmd["since"].is<long>() || cmd["since"].is<unsigned long>();
  if (!projHttp && n == 0) { n = LOG_SERIAL_LINES; }
  logReq.lvl = (uint8_t)lvl;
  logReq.max = (uint16_t)n;
  if (hasSince) {
    logReq.from = cmd["since"].as<unsigned long>();
  } else {
    logReq.from = n ? logRingTail(logRing, (uint32_t)n) : logRingOldest(logRing);
    logReq.max = 0;                                     // the tail is already cut to n
    if ((cmd["boot"] | 0) != 0 && (uint32_t)(logRing.total - logReq.from) > (uint32_t)(logRing.total - logBootPos)) {
      logReq.from = logBootPos;
    }
  }
  projStream(logWrite);
}


// ---- crash records, {"T":162}

int crashReq = 0;   // record to send

#define CRASH_NONCE_MS 60000UL
char crashNonce[33] = "";
uint32_t crashNonceAt = 0;

// For GET /coredump: is `sigHex` the signature of the current nonce? The nonce is used up either way.
bool crashSigOk(const char* sigHex, const char*& err) {
  if (!otaKeySet) { err = "no key: set one over USB first (ota.py setkey)"; return false; }
  if (crashNonce[0] == 0 || millis() - crashNonceAt > CRASH_NONCE_MS) { crashNonce[0] = 0; err = "no fresh nonce"; return false; }
  String msg = String("wave-rover-dump1|") + crashNonce;
  crashNonce[0] = 0;
  uint8_t want[32], got[32];
  if (!otaHexDecode(sigHex, want, sizeof(want))) { err = "bad sig"; return false; }
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), otaKey, sizeof(otaKey),
                  (const uint8_t*)msg.c_str(), msg.length(), got);
  if (!otaSameBytes(got, want, sizeof(got))) { err = "signature does not match the key"; return false; }
  return true;
}

void crashRecWrite(Print& out) {
  File f = LittleFS.open(crashPath(crashReq), "r");
  if (!f) {
    out.print("{\"T\":1021,\"ok\":0,\"err\":\"no such record\"}");
    return;
  }
  out.print("{\"T\":1021,\"ok\":1,\"rec\":");
  uint8_t buf[256];
  size_t got;
  while ((got = f.read(buf, sizeof(buf))) > 0) { out.write(buf, got); }
  f.close();
  out.print('}');
}

void crashReplyList(bool withNonce) {
  JsonDocument doc;
  doc["T"] = FEEDBACK_CRASH;
  doc["ok"] = 1;
  if (withNonce) {
    uint8_t r[16];
    esp_fill_random(r, sizeof(r));
    otaHexEncode(r, sizeof(r), crashNonce);
    crashNonceAt = millis();
    doc["nonce"] = crashNonce;
  }
  JsonObject boot = doc["boot"].to<JsonObject>();
  boot["n"] = bb.boots;
  boot["reason"] = resetReasonName(bootReason);
  boot["rst"][0] = bootRtc[0];
  boot["rst"][1] = bootRtc[1];
  if (crashWritten) { boot["crash"] = crashWritten; }
  size_t addr = 0, size = 0;
  uint32_t crc = 0;
  if (crashDumpInfo(addr, size, crc)) {
    doc["dump"]["size"] = size;
    doc["dump"]["seen"] = crc == crashDumpSeen() ? 1 : 0;
  } else {
    doc["dump"]["size"] = 0;
  }
  JsonArray recs = doc["recs"].to<JsonArray>();
  JsonDocument filter;
  const char* const keys[] = {"n", "reason", "utc", "up", "build", "stage", "stall"};
  for (const char* k : keys) { filter[k] = true; }
  filter["dump"]["task"] = true;
  filter["dump"]["pc"] = true;
  filter["cmd"]["T"] = true;
  int nums[CRASH_KEEP + 8];
  int k = crashList(nums, CRASH_KEEP + 8);
  crashCount = k;
  for (int i = 0; i < k; i++) {
    File f = LittleFS.open(crashPath(nums[i]), "r");
    if (!f) { continue; }
    JsonDocument rec;
    DeserializationError err = deserializeJson(rec, f, DeserializationOption::Filter(filter));
    f.close();
    JsonObject o = recs.add<JsonObject>();
    if (err) { o["n"] = nums[i]; o["bad"] = 1; continue; }
    o.set(rec.as<JsonObject>());
  }
  projReply(doc);
}

void crashCmd(JsonDocument& cmd) {
  if (cmd["test"].is<const char*>()) {
    const char* kind = cmd["test"];
    const char* const kinds[] = {"panic", "abort", "int_wdt", "stall"};
    const char* found = nullptr;
    for (const char* k : kinds) { if (strcmp(kind, k) == 0) { found = k; } }
    if (!found) { diagError(FEEDBACK_CRASH, "test: panic, abort, int_wdt or stall"); return; }
    if ((cmd["sure"] | 0) != 1) { diagError(FEEDBACK_CRASH, "test crashes the board: add sure:1"); return; }
    if (otaMoving()) { diagError(FEEDBACK_CRASH, "wheels are driven: stop first"); return; }
    if (otaPending) { diagError(FEEDBACK_CRASH, "a new build is on trial: accept it first"); return; }
    setGoalSpeed(0, 0);          // zero power, but a drive command stays "in force" if one was: sent just after a
                                 // {"T":1,"L":0,"R":0}, the stall test also shows the motor guard cutting in
    crashTestKind = found;
    crashTestAt = millis() + 300;    // after this reply has gone out
    projReply("{\"T\":1021,\"ok\":1,\"test\":\"" + String(found) + "\"}");
    return;
  }
  if ((cmd["clr"] | 0) != 0) {
    crashClear();
    crashCount = 0;
    if ((cmd["dump"] | 0) != 0) { esp_core_dump_image_erase(); }
  }
  if (!cmd["n"].isNull()) {
    crashReq = cmd["n"] | 0;
    if (crashReq <= 0 || !LittleFS.exists(crashPath(crashReq))) { diagError(FEEDBACK_CRASH, "no such record"); return; }
    projStream(crashRecWrite);
    return;
  }
  crashReplyList((cmd["nonce"] | 0) == 1);
}


// Once, at the end of setup().
void diagSetup() {
  int nums[CRASH_KEEP + 8];
  crashCount = crashList(nums, CRASH_KEEP + 8);
  bootReadyMs = millis();
  rlog(LOG_I, "ready in %lu ms, heap %lu, %d crash record%s", (unsigned long)bootReadyMs,
       (unsigned long)esp_get_free_heap_size(), crashCount, crashCount == 1 ? "" : "s");
}
