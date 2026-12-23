// Which speed the serial line runs at, and when it goes back. Project addition, see CHANGES.md.
// Plain C++ (no Arduino), so the PC checks in firmware/host_tests/ compile the same file. The port itself is
// switched in serial_link.h, which does what these functions return.
//
// The line starts at 115200 baud on every boot (the ESP32's boot messages are at 115200 too), so a restart always
// brings back a line anyone can talk to. A host asks for a faster speed with {"T":163,"baud":...}. Two things take
// the line back down without the host's help:
//
//   the trial: a new speed above 115200 has to carry one good command (a JSON line) within the trial time, or the
//     line returns to the speed it had. A host whose port cannot do the speed therefore loses the line for the
//     trial time only.
//   the junk rule: at a speed above 115200, bytes that are not text keep arriving while no good command has come for
//     BAUD_JUNK_QUIET_MS. That is what a host talking at another speed looks like (a serial monitor at 115200, a
//     bridge that restarted). The line returns to 115200, where such a host looks first.

#ifndef BAUD_TRIAL_H
#define BAUD_TRIAL_H

#include <stdint.h>

#define BAUD_DEFAULT 115200UL
#define BAUD_TRIAL_MS 3000UL
#define BAUD_TRIAL_MIN_MS 300UL
#define BAUD_TRIAL_MAX_MS 30000UL
#define BAUD_JUNK_BYTES 16
#define BAUD_JUNK_QUIET_MS 2000UL

// The speeds a host may ask for. The UART on the 40-pin header goes straight to the Pi (its PL011 does 3 Mbaud on
// the stock 48 MHz clock); through the board's USB bridge the bridge chip sets the limit.
static const uint32_t BAUD_RATES[] = {115200UL, 230400UL, 460800UL, 500000UL, 576000UL,
                                      921600UL, 1000000UL, 1500000UL, 2000000UL};
#define BAUD_RATE_N (sizeof(BAUD_RATES) / sizeof(BAUD_RATES[0]))

struct BaudTrial {
  uint32_t baud;      // the speed the port runs at
  uint32_t back;      // where it returns to when the trial fails
  uint32_t until;     // millis() at which the trial ends
  uint32_t goodAt;    // millis() of the last good command on serial (or of the last change of speed)
  uint16_t junk;      // bytes that are not text since the last good command
  bool trial;
};

inline bool baudAllowed(uint32_t baud) {
  for (uint8_t i = 0; i < BAUD_RATE_N; i++) { if (BAUD_RATES[i] == baud) { return true; } }
  return false;
}

inline void baudTrialInit(BaudTrial& t, uint32_t now) {
  t.baud = BAUD_DEFAULT;
  t.back = BAUD_DEFAULT;
  t.until = 0;
  t.goodAt = now;
  t.junk = 0;
  t.trial = false;
}

inline uint32_t baudTrialClampMs(long ms) {
  if (ms <= 0) { return BAUD_TRIAL_MS; }
  if ((uint32_t)ms < BAUD_TRIAL_MIN_MS) { return BAUD_TRIAL_MIN_MS; }
  if ((uint32_t)ms > BAUD_TRIAL_MAX_MS) { return BAUD_TRIAL_MAX_MS; }
  return (uint32_t)ms;
}

// A host asks for `baud`. True: switch the port to t.baud now. False: nothing to do (already there, or not a speed
// on the list). A change to 115200 needs no trial. A second request while a trial runs keeps the first one's `back`:
// that is still the last speed a command was seen at.
inline bool baudTrialRequest(BaudTrial& t, uint32_t baud, uint32_t now, uint32_t trialMs) {
  if (!baudAllowed(baud) || baud == t.baud) { return false; }
  if (!t.trial) { t.back = t.baud; }
  t.baud = baud;
  t.trial = baud != BAUD_DEFAULT;
  t.until = now + trialMs;
  t.goodAt = now;
  t.junk = 0;
  return true;
}

// A good command arrived on serial: the speed works.
inline void baudTrialGood(BaudTrial& t, uint32_t now) {
  t.trial = false;
  t.goodAt = now;
  t.junk = 0;
}

// Milliseconds of trial left, 0 when none runs.
inline uint32_t baudTrialLeft(const BaudTrial& t, uint32_t now) {
  if (!t.trial) { return 0; }
  int32_t left = (int32_t)(t.until - now);
  return left > 0 ? (uint32_t)left : 0;
}

// Call often. True, once: the trial ran out, switch the port to t.baud (now the speed from before).
inline bool baudTrialExpired(BaudTrial& t, uint32_t now) {
  if (!t.trial || (int32_t)(now - t.until) < 0) { return false; }
  t.trial = false;
  t.baud = t.back;
  t.goodAt = now;
  t.junk = 0;
  return true;
}

// One received byte. True, once: the junk rule fired, switch the port to t.baud (now 115200). Tab, CR and LF are
// text; UTF-8 inside a good command counts until that command's line end clears it, which is why the rule also
// needs the quiet time.
inline bool baudTrialByte(BaudTrial& t, uint8_t c, uint32_t now) {
  if (t.baud == BAUD_DEFAULT) { return false; }
  bool text = (c >= 0x20 && c < 0x7F) || c == '\n' || c == '\r' || c == '\t';
  if (text) { return false; }
  if (t.junk < 0xFFFF) { t.junk++; }
  if (t.junk < BAUD_JUNK_BYTES || (uint32_t)(now - t.goodAt) < BAUD_JUNK_QUIET_MS) { return false; }
  t.trial = false;
  t.back = BAUD_DEFAULT;
  t.baud = BAUD_DEFAULT;
  t.goodAt = now;
  t.junk = 0;
  return true;
}

#endif
