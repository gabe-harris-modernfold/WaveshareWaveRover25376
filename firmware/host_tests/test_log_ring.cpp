// PC checks of firmware/wave_rover/log_ring.h, the event log's ring (the same file the firmware compiles).
// Run with: python firmware/host_tests/run.py
#define LOG_RING_BYTES 256            // small, so the ring wraps many times
#include "../wave_rover/log_ring.h"
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

static std::vector<std::string> readAll(const LogRing& r, uint32_t pos) {
  std::vector<std::string> out;
  char line[200];
  while (logRingLine(r, pos, line, sizeof(line))) { out.push_back(line); }
  return out;
}

int main() {
  static LogRing r;

  // fresh memory is not a valid ring; a reset one is
  memset(&r, 0xA5, sizeof(r));
  CHECK(!logRingValid(r));
  logRingReset(r);
  CHECK(logRingValid(r));
  CHECK(logRingOldest(r) == 0);
  CHECK(readAll(r, 0).empty());

  // a few lines, no wrap
  logRingWrite(r, "one\n", 4);
  logRingWrite(r, "two\n", 4);
  logRingWrite(r, "three\n", 6);
  auto a = readAll(r, 0);
  CHECK(a.size() == 3 && a[0] == "one" && a[1] == "two" && a[2] == "three");
  CHECK(logRingTail(r, 1) == 8);
  CHECK(logRingTail(r, 2) == 4);
  CHECK(logRingTail(r, 99) == 0);
  CHECK(readAll(r, logRingTail(r, 2)).size() == 2);

  // a cursor carried on: only what came after it
  uint32_t cur = r.total;
  logRingWrite(r, "four\n", 5);
  auto b = readAll(r, cur);
  CHECK(b.size() == 1 && b[0] == "four");

  // a line with no end yet is not handed out
  logRingWrite(r, "half", 4);
  CHECK(readAll(r, cur).size() == 1);
  logRingWrite(r, " done\n", 6);
  auto c = readAll(r, cur);
  CHECK(c.size() == 2 && c[1] == "half done");

  // many wraps: every line read is whole, in order, and the newest are all there
  logRingReset(r);
  char text[64];
  int last = 0;
  for (int i = 1; i <= 2000; i++) {
    int n = snprintf(text, sizeof(text), "%d line %.*s\n", i, i % 23, "abcdefghijklmnopqrstuvw");
    logRingWrite(r, text, (uint32_t)n);
    last = i;
    CHECK(logRingValid(r));
    if (i % 97 == 0) {
      auto v = readAll(r, 0);                       // a stale cursor (0) is moved up to the oldest whole line
      CHECK(!v.empty());
      int prev = 0;
      for (auto& s : v) {
        int k = atoi(s.c_str());
        CHECK(k > 0 && (prev == 0 || k == prev + 1));
        CHECK(s.find(" line ") != std::string::npos);
        prev = k;
      }
      CHECK(prev == last);
      auto t = readAll(r, logRingTail(r, 3));
      CHECK(t.size() == 3 && atoi(t[2].c_str()) == last && atoi(t[0].c_str()) == last - 2);
    }
  }

  // a cursor from the future (a stale one after a power cycle reset the ring) is treated as behind
  logRingReset(r);
  logRingWrite(r, "new\n", 4);
  auto d = readAll(r, 5000);
  CHECK(d.size() == 1 && d[0] == "new");

  // a line longer than the reader's buffer is cut, and the cursor still lands on the next line
  logRingReset(r);
  logRingWrite(r, "0123456789abcdefghij\n", 21);
  logRingWrite(r, "next\n", 5);
  uint32_t pos = 0;
  char small[8];
  CHECK(logRingLine(r, pos, small, sizeof(small)) && std::string(small) == "0123456");
  CHECK(logRingLine(r, pos, small, sizeof(small)) && std::string(small) == "next");
  CHECK(!logRingLine(r, pos, small, sizeof(small)));

  // a write longer than the ring keeps its end
  logRingReset(r);
  std::string big(600, 'x');
  big += "\ntail\n";
  logRingWrite(r, big.c_str(), (uint32_t)big.size());
  CHECK(logRingValid(r));
  auto e = readAll(r, 0);
  CHECK(!e.empty() && e.back() == "tail");

  // damage is noticed
  r.head = (r.head + 1) % LOG_RING_BYTES;
  CHECK(!logRingValid(r));

  printf(fails ? "%d check(s) failed\n" : "log_ring: all checks passed\n", fails);
  return fails ? 1 : 0;
}
