// Event log. Project addition, see CHANGES.md and docs/subsystems/firmware/diagnostics.md.
//
// rlog(LOG_W, "text %d", x) appends one line to a 4 kB ring that sits in RTC memory, which a reset does not clear
// (only a power cycle does). So after a crash, a watchdog or a brown-out the lines written before it are still
// there, followed by the new boot's lines; {"T":161} reads them and a crash record keeps a copy (crash_box.h).
//
// Levels: 1 error, 2 warning, 3 info, 4 debug. Lines up to logKeep (default 3) go into the ring. Lines up to logEcho
// (default 2) are also sent on serial, as {"T":1020,"ms":<board ms>,"l":"W","m":"<text>"}, from loop() and only when
// the serial buffer has room, so logging never blocks. rlog() may be called from any task (not from an interrupt).
//
// A line in the ring is "<board ms> <E|W|I|D|B> <text>\n"; B marks a boot ("boot 12 poweron build 1cf6b21").
// Keep texts short and without quotes: about 80 lines fit.

#ifndef ROVER_LOG_H
#define ROVER_LOG_H

#include <stdarg.h>
#include "log_ring.h"

enum { LOG_E = 1, LOG_W = 2, LOG_I = 3, LOG_D = 4 };
#define LOG_LINE_MAX 160

RTC_NOINIT_ATTR LogRing logRing;
portMUX_TYPE logMux = portMUX_INITIALIZER_UNLOCKED;
uint8_t logKeep = LOG_I;
uint8_t logEcho = LOG_W;
uint32_t logEchoPos = 0;          // lines before this position have been considered for serial
uint32_t logBootPos = 0;          // where this boot's lines start
uint32_t logCount[5] = {0, 0, 0, 0, 0};   // lines written this boot, by level
bool logRingKept = false;         // the ring held lines from before this boot

const char LOG_LETTER[6] = {'?', 'E', 'W', 'I', 'D', 'B'};

// Once, first thing in setup(): keep the ring if it is intact, else start a new one.
void logSetup() {
  logRingKept = logRingValid(logRing);
  if (!logRingKept) { logRingReset(logRing); }
  logBootPos = logEchoPos = logRing.total;
}

void logAppend(char letter, const char* text) {
  char line[LOG_LINE_MAX + 16];
  int n = snprintf(line, sizeof(line), "%lu %c ", (unsigned long)millis(), letter);
  for (const char* p = text; *p && n < (int)sizeof(line) - 2; p++) {
    char c = *p;
    line[n++] = (c < 0x20 || c > 0x7E) ? ' ' : c;   // one printable line, whatever was passed in
  }
  line[n++] = '\n';
  portENTER_CRITICAL(&logMux);
  logRingWrite(logRing, line, (uint32_t)n);
  portEXIT_CRITICAL(&logMux);
}

void rlog(uint8_t lvl, const char* fmt, ...) __attribute__((format(printf, 2, 3)));
void rlog(uint8_t lvl, const char* fmt, ...) {
  if (lvl < LOG_E || lvl > LOG_D) { lvl = LOG_I; }
  if (lvl > logKeep && lvl > logEcho) { return; }   // the ring holds whatever either level asks for
  logCount[lvl]++;
  char text[LOG_LINE_MAX];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(text, sizeof(text), fmt, ap);
  va_end(ap);
  logAppend(LOG_LETTER[lvl], text);
}

// True at most once per `everyMs` for the caller's `last` (0 = never yet): for events that can repeat fast.
bool logEvery(uint32_t& last, uint32_t everyMs) {
  uint32_t now = millis();
  if (last != 0 && now - last < everyMs) { return false; }
  last = now ? now : 1;
  return true;
}

uint8_t logLevelOf(char letter) {
  switch (letter) {
  case 'E': return LOG_E;
  case 'W': return LOG_W;
  case 'I': return LOG_I;
  case 'D': return LOG_D;
  default:  return LOG_I;   // boot marks count as info
  }
}

// Split "<ms> <L> <text>" in place. Returns false for a line that is not in that form (ring damage).
bool logSplit(char* line, uint32_t& ms, char& letter, const char*& text) {
  char* sp = strchr(line, ' ');
  if (!sp || sp == line || sp[1] == 0 || sp[2] != ' ') { return false; }
  ms = strtoul(line, NULL, 10);
  letter = sp[1];
  text = sp + 3;
  return true;
}

void logPrintJsonText(Print& out, const char* s) {   // the ring holds printable ASCII only
  for (; *s; s++) {
    if (*s == '"' || *s == '\\') { out.print('\\'); }
    out.print(*s);
  }
}

// Called every loop() pass: sends lines not yet sent on serial, while the serial buffer has room.
void logEchoLoop() {
  char line[LOG_LINE_MAX + 16];
  for (uint8_t k = 0; k < 4 && logEchoPos != logRing.total; k++) {
    if (Serial.availableForWrite() < LOG_LINE_MAX + 64) { return; }
    uint32_t pos = logEchoPos;
    portENTER_CRITICAL(&logMux);
    bool got = logRingLine(logRing, pos, line, sizeof(line));
    portEXIT_CRITICAL(&logMux);
    if (!got) { return; }
    logEchoPos = pos;
    uint32_t ms; char letter; const char* text;
    if (!logSplit(line, ms, letter, text) || logLevelOf(letter) > logEcho) { continue; }
    Serial.print("{\"T\":1020,\"ms\":");
    Serial.print(ms);
    Serial.print(",\"l\":\"");
    Serial.print(letter);
    Serial.print("\",\"m\":\"");
    logPrintJsonText(Serial, text);
    Serial.println("\"}");
  }
}

#endif
