// Wall-clock time for the ESP32: SNTP sync over the STA Wi-Fi link, or a time pushed by the host.
// Project addition, see CHANGES.md and docs/subsystems/communication/json-command-set.md.
//
// The board has no RTC chip, so the clock starts at 1970 on power-up. ntpTick() (called from loop()) starts the
// ESP-IDF SNTP client the first time the rover is joined to a network in STA or AP+STA mode; after that lwIP polls
// the server itself, once an hour. Nothing blocks: the first sync lands a few seconds after the link comes up.
// In AP-only mode there is no route to a time server; the host can set the clock with "epoch" instead.
// The clock survives a soft reset (T:600) but not a power cycle.
//
// {"T":155}                                  status only
// {"T":155,"srv":"192.168.1.10"}             time server (name or IP), saved to NVS; restarts SNTP
// {"T":155,"tz":"EST5EDT,M3.2.0,M11.1.0"}    POSIX TZ string for "local" in T:1014, saved to NVS (default "<-04>4", UTC-4)
// {"T":155,"on":0}                           SNTP off (saved); "on":1 back on
// {"T":155,"epoch":1766234567.25}            set the clock from the host (UTC seconds, fraction allowed)
// {"T":155,"sync":1}                         ask for a sync now
// Reply: {"T":1014,"ok":1,"on":1,"run":1,"sta":1,"valid":1,"src":"ntp","epoch":1766234567.250,
//         "local":"2026-12-20 09:42:47","tz":"<-04>4","srv":"pool.ntp.org","age":12,"n":3}
//   run: SNTP client started; sta: STA link up; valid: clock is after 2024-01-01;
//   src: what last set the clock this boot ("ntp", "host" or "" if neither); age: seconds since then (-1 if never);
//   n: SNTP syncs this boot.  T:1001 also carries "utc" once valid=1 (ntpAppend).  Errors: {"T":1014,"ok":0,"err":"..."}; nothing changes.

#include <Preferences.h>
#include <time.h>
#include <sys/time.h>
#include "esp_sntp.h"

const char* NTP_DEFAULT_SRV = "pool.ntp.org";
const char* NTP_DEFAULT_TZ = "<-04>4";   // owner, 2026-12-20: local time is UTC-4 (fixed, no daylight saving)
const time_t NTP_VALID_AFTER = 1704067200;   // 2024-01-01T00:00:00Z: anything earlier is the power-up clock

char ntpSrv[64];
char ntpTz[64];
bool ntpOn = true;
bool ntpRunning = false;
unsigned long ntpNextCheck = 0;

volatile uint32_t ntpSyncCount = 0;
volatile uint32_t ntpLastSetMs = 0;   // millis() when the clock was last set this boot
volatile uint8_t ntpSrc = 0;          // 0 none, 1 ntp, 2 host


void ntpSyncCb(struct timeval* tv) {   // runs in the lwIP task
  ntpLastSetMs = millis();
  ntpSrc = 1;
  ntpSyncCount = ntpSyncCount + 1;
}


bool ntpTextOk(const char* s) {   // printable ASCII, no quotes or backslashes (it is echoed in JSON)
  size_t n = strlen(s);
  if (n == 0 || n >= 64) { return false; }
  for (size_t i = 0; i < n; i++) {
    if (s[i] < 0x21 || s[i] > 0x7E || s[i] == '"' || s[i] == '\\') { return false; }
  }
  return true;
}


void ntpSave() {
  Preferences p;
  if (!p.begin("ntp", false)) { return; }
  p.putString("srv", ntpSrv);
  p.putString("tz", ntpTz);
  p.putBool("on", ntpOn);
  p.end();
}


void ntpLoad() {
  strlcpy(ntpSrv, NTP_DEFAULT_SRV, sizeof(ntpSrv));
  strlcpy(ntpTz, NTP_DEFAULT_TZ, sizeof(ntpTz));
  Preferences p;
  if (p.begin("ntp", true)) {   // read-only open fails cleanly when the namespace does not exist yet
    String s = p.getString("srv", NTP_DEFAULT_SRV);
    String z = p.getString("tz", NTP_DEFAULT_TZ);
    ntpOn = p.getBool("on", true);
    p.end();
    if (ntpTextOk(s.c_str())) { strlcpy(ntpSrv, s.c_str(), sizeof(ntpSrv)); }
    if (ntpTextOk(z.c_str())) { strlcpy(ntpTz, z.c_str(), sizeof(ntpTz)); }
  }
}


bool ntpStaUp() {
  return WiFi.status() == WL_CONNECTED;   // only the STA interface reports WL_CONNECTED
}


void ntpStart() {
  sntp_set_time_sync_notification_cb(ntpSyncCb);
  configTzTime(ntpTz, ntpSrv);   // stops a running client first, then starts polling (non-blocking)
  ntpRunning = true;
}


void ntpStop() {
  if (sntp_enabled()) { sntp_stop(); }
  ntpRunning = false;
}


// once, from setup(): load the settings and apply the time zone (the clock itself waits for the link)
void ntpSetup() {
  ntpLoad();
  setenv("TZ", ntpTz, 1);
  tzset();
}


// from loop(): start SNTP the first time the STA link is up. Checks once a second.
void ntpTick() {
  unsigned long now = millis();
  if ((long)(now - ntpNextCheck) < 0) { return; }
  ntpNextCheck = now + 1000;
  if (ntpOn && !ntpRunning && ntpStaUp()) { ntpStart(); }
}


// T:1001 gets "utc" (UTC seconds with milliseconds), only once the clock is valid; frames before that are unchanged.
// No local time here: the T:131 stream is serial-bound (~7.9 kB/s), so every byte costs frame rate. The host derives
// local time from utc; T:1014 reports it.
void ntpAppend(JsonDocument& doc) {
  struct timeval tv;
  gettimeofday(&tv, NULL);
  if (tv.tv_sec < NTP_VALID_AFTER) { return; }
  char buf[24];
  snprintf(buf, sizeof(buf), "%lu.%03lu", (unsigned long)tv.tv_sec, (unsigned long)(tv.tv_usec / 1000));
  doc["utc"] = serialized(String(buf));
}


void ntpError(const char* msg) {
  projReply("{\"T\":1014,\"ok\":0,\"err\":\"" + String(msg) + "\"}");
}


void ntpStatus() {
  struct timeval tv;
  gettimeofday(&tv, NULL);
  bool valid = tv.tv_sec >= NTP_VALID_AFTER;

  JsonDocument doc;
  doc["T"] = FEEDBACK_NTP;
  doc["ok"] = 1;
  doc["on"] = ntpOn ? 1 : 0;
  doc["run"] = ntpRunning ? 1 : 0;
  doc["sta"] = ntpStaUp() ? 1 : 0;
  doc["valid"] = valid ? 1 : 0;
  doc["src"] = ntpSrc == 1 ? "ntp" : (ntpSrc == 2 ? "host" : "");
  doc["epoch"] = serialized(String((double)tv.tv_sec + tv.tv_usec / 1e6, 3));
  if (valid) {
    struct tm lt;
    localtime_r(&tv.tv_sec, &lt);
    char buf[24];
    strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M:%S", &lt);
    doc["local"] = String(buf);   // String: always copied (buf goes out of scope)
  } else {
    doc["local"] = "";
  }
  doc["tz"] = ntpTz;
  doc["srv"] = ntpSrv;
  doc["age"] = ntpSrc ? (long)((millis() - ntpLastSetMs) / 1000) : -1;
  doc["n"] = ntpSyncCount;
  projReply(doc);
}


void ntpCmd(JsonDocument& cmd) {
  // check everything first, so a bad field changes nothing
  const char* srv = cmd["srv"].is<const char*>() ? cmd["srv"].as<const char*>() : nullptr;
  const char* tz = cmd["tz"].is<const char*>() ? cmd["tz"].as<const char*>() : nullptr;
  if (!cmd["srv"].isNull() && !(srv && ntpTextOk(srv))) { ntpError("srv: 1..63 printable chars"); return; }
  if (!cmd["tz"].isNull() && !(tz && ntpTextOk(tz))) { ntpError("tz: POSIX TZ string, 1..63 chars"); return; }
  if (!cmd["on"].isNull() && !cmd["on"].is<int>()) { ntpError("on: 0 or 1"); return; }
  if (!cmd["epoch"].isNull()) {
    if (!cmd["epoch"].is<double>() || cmd["epoch"].as<double>() < (double)NTP_VALID_AFTER
        || cmd["epoch"].as<double>() > 4.0e9) {
      ntpError("epoch: UTC seconds after 2024-01-01"); return;
    }
  }

  bool save = false, restart = false;
  if (srv && strcmp(srv, ntpSrv) != 0) { strlcpy(ntpSrv, srv, sizeof(ntpSrv)); save = true; restart = true; }
  if (tz && strcmp(tz, ntpTz) != 0) {
    strlcpy(ntpTz, tz, sizeof(ntpTz));
    setenv("TZ", ntpTz, 1);
    tzset();
    save = true;
  }
  if (cmd["on"].is<int>()) {
    bool on = cmd["on"].as<int>() != 0;
    if (on != ntpOn) { ntpOn = on; save = true; restart = true; }
  }
  if (save) { ntpSave(); }

  if (cmd["epoch"].is<double>()) {
    double e = cmd["epoch"].as<double>();
    struct timeval tv;
    tv.tv_sec = (time_t)e;
    tv.tv_usec = (suseconds_t)((e - (double)tv.tv_sec) * 1e6);
    settimeofday(&tv, NULL);
    ntpLastSetMs = millis();
    ntpSrc = 2;
  }

  bool syncNow = (cmd["sync"] | 0) != 0;
  if (!ntpOn) {
    if (ntpRunning) { ntpStop(); }
  } else if ((restart || syncNow) && ntpStaUp()) {
    ntpStart();   // a restart sends a request at once
  } else if (restart && ntpRunning) {
    ntpStop();    // no link now: ntpTick() starts it with the new server when the link comes up
  }
  ntpStatus();
}
