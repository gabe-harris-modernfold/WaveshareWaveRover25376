// PC checks of firmware/wave_rover/baud_trial.h, the rules for the serial line's speed (the same file the firmware
// compiles). Run with: python firmware/host_tests/run.py
#include "../wave_rover/baud_trial.h"
#include <cstdio>

static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

// What a host talking at 115200 looks like to a port at 921600: mostly bytes that are not text.
static bool feedJunk(BaudTrial& t, int n, uint32_t now) {
  bool fired = false;
  for (int i = 0; i < n; i++) { fired = baudTrialByte(t, (uint8_t)(i % 2 ? 0x00 : 0xF8), now) || fired; }
  return fired;
}

int main() {
  BaudTrial t;

  // boot: 115200, no trial, and nothing moves it by itself
  baudTrialInit(t, 1000);
  CHECK(t.baud == 115200 && !t.trial && baudTrialLeft(t, 1000) == 0);
  CHECK(!baudTrialExpired(t, 999999));
  CHECK(!feedJunk(t, 500, 999999));                 // junk at 115200 changes nothing
  CHECK(t.baud == 115200);

  // only speeds on the list, and the same speed again is no change
  CHECK(!baudTrialRequest(t, 123456, 1000, BAUD_TRIAL_MS));
  CHECK(!baudTrialRequest(t, 0, 1000, BAUD_TRIAL_MS));
  CHECK(!baudTrialRequest(t, 115200, 1000, BAUD_TRIAL_MS));
  CHECK(t.baud == 115200 && !t.trial);

  // a faster speed goes on trial; a good command in time keeps it
  CHECK(baudTrialRequest(t, 921600, 1000, 3000));
  CHECK(t.baud == 921600 && t.back == 115200 && t.trial);
  CHECK(baudTrialLeft(t, 1000) == 3000 && baudTrialLeft(t, 3500) == 500);
  CHECK(!baudTrialExpired(t, 3999));
  baudTrialGood(t, 2000);
  CHECK(!t.trial && baudTrialLeft(t, 2000) == 0);
  CHECK(!baudTrialExpired(t, 999999));
  CHECK(t.baud == 921600);

  // back to 115200 needs no trial
  CHECK(baudTrialRequest(t, 115200, 5000, 3000));
  CHECK(t.baud == 115200 && !t.trial);

  // nobody answers at the new speed: back to the speed from before, once
  CHECK(baudTrialRequest(t, 460800, 10000, 3000));
  baudTrialGood(t, 10100);
  CHECK(baudTrialRequest(t, 2000000, 11000, 1000));
  CHECK(t.back == 460800);
  CHECK(!baudTrialExpired(t, 11999));
  CHECK(baudTrialExpired(t, 12000));
  CHECK(t.baud == 460800 && !t.trial);
  CHECK(!baudTrialExpired(t, 13000));

  // a second request during a trial keeps the last speed a command was seen at
  CHECK(baudTrialRequest(t, 921600, 20000, 3000));   // from 460800, on trial
  CHECK(baudTrialRequest(t, 1000000, 20500, 3000));  // e.g. over HTTP, the first still unanswered
  CHECK(t.back == 460800 && t.baud == 1000000);
  CHECK(baudTrialExpired(t, 23500));
  CHECK(t.baud == 460800);

  // the trial time is kept within its limits, and millis() rolling over does not end a trial early
  CHECK(baudTrialClampMs(0) == BAUD_TRIAL_MS && baudTrialClampMs(-5) == BAUD_TRIAL_MS);
  CHECK(baudTrialClampMs(1) == BAUD_TRIAL_MIN_MS && baudTrialClampMs(9999999) == BAUD_TRIAL_MAX_MS);
  CHECK(baudTrialClampMs(1500) == 1500);
  baudTrialInit(t, 0xFFFFFF00UL);
  CHECK(baudTrialRequest(t, 921600, 0xFFFFFF00UL, 1000));
  CHECK(!baudTrialExpired(t, 0xFFFFFFF0UL));
  CHECK(!baudTrialExpired(t, 0x00000010UL));
  CHECK(baudTrialLeft(t, 0x00000010UL) == 1000 - 0x110);
  CHECK(baudTrialExpired(t, 0x00000300UL));
  CHECK(t.baud == 115200);

  // the junk rule: a host at another speed, and no good command for 2 s, brings the line back to 115200
  baudTrialInit(t, 0);
  CHECK(baudTrialRequest(t, 921600, 0, 3000));
  baudTrialGood(t, 100);
  CHECK(!feedJunk(t, 100, 1500));                    // junk, but a command came 1.4 s ago: noise, not a lost host
  CHECK(t.baud == 921600);
  baudTrialGood(t, 1600);                            // a good command clears the count
  CHECK(t.junk == 0);
  CHECK(!feedJunk(t, BAUD_JUNK_BYTES - 1, 5000));    // too few bytes
  CHECK(baudTrialByte(t, 0x80, 5000));               // the sixteenth, 3.4 s after the last command
  CHECK(t.baud == 115200 && !t.trial && t.back == 115200);
  CHECK(!feedJunk(t, 100, 9000));                    // fires once

  // text is never junk, whatever the quiet time
  baudTrialInit(t, 0);
  CHECK(baudTrialRequest(t, 921600, 0, 3000));
  baudTrialGood(t, 10);
  const char* line = "{\"T\":1,\"L\":0.1,\"R\":0.1}\r\n\tnot json at all ~";
  for (int k = 0; k < 50; k++) {
    for (const char* p = line; *p; p++) { CHECK(!baudTrialByte(t, (uint8_t)*p, 60000)); }
  }
  CHECK(t.baud == 921600 && t.junk == 0);

  // during a trial the junk rule can also end it, to 115200
  baudTrialInit(t, 0);
  CHECK(baudTrialRequest(t, 921600, 0, 30000));
  CHECK(!feedJunk(t, 100, 1999));
  CHECK(feedJunk(t, 1, 2000));
  CHECK(t.baud == 115200 && !t.trial);
  CHECK(!baudTrialExpired(t, 40000));

  // every speed on the list is allowed, the boot speed among them
  for (unsigned i = 0; i < BAUD_RATE_N; i++) { CHECK(baudAllowed(BAUD_RATES[i])); }
  CHECK(baudAllowed(BAUD_DEFAULT) && !baudAllowed(9600) && !baudAllowed(3000000));

  printf(fails ? "%d check(s) failed\n" : "baud_trial: all checks passed\n", fails);
  return fails ? 1 : 0;
}
