// Byte ring of text lines that can live in memory the bootloader does not clear. Project addition, see CHANGES.md.
// Plain C++ (no Arduino), so the PC checks in firmware/host_tests/ compile the same file.
//
// Lines are appended whole ("... \n"). Positions are absolute: `total` counts every byte ever written, so a reader
// keeps a cursor across wrap-arounds (and, when the ring sits in RTC memory, across resets). A reader that fell
// behind is moved up to the oldest line still held.

#ifndef LOG_RING_H
#define LOG_RING_H

#include <stdint.h>
#include <string.h>

#ifndef LOG_RING_BYTES
#define LOG_RING_BYTES 4096
#endif
#define LOG_RING_MAGIC 0x524C4F47UL   // "RLOG"

struct LogRing {
  uint32_t magic;
  uint32_t cap;
  uint32_t head;    // next byte to write, 0..cap-1
  uint32_t total;   // bytes written since the ring was reset
  char buf[LOG_RING_BYTES];
};

inline bool logRingValid(const LogRing& r) {
  return r.magic == LOG_RING_MAGIC && r.cap == LOG_RING_BYTES && r.head == r.total % LOG_RING_BYTES;
}

inline void logRingReset(LogRing& r) {
  r.magic = LOG_RING_MAGIC;
  r.cap = LOG_RING_BYTES;
  r.head = 0;
  r.total = 0;
  memset(r.buf, 0, sizeof(r.buf));
}

// Append n bytes. A write longer than the ring keeps its last LOG_RING_BYTES - 1 bytes.
inline void logRingWrite(LogRing& r, const char* s, uint32_t n) {
  if (n >= LOG_RING_BYTES) { s += n - (LOG_RING_BYTES - 1); n = LOG_RING_BYTES - 1; }
  uint32_t first = LOG_RING_BYTES - r.head;
  if (first > n) { first = n; }
  memcpy(r.buf + r.head, s, first);
  memcpy(r.buf, s + first, n - first);
  r.head = (r.head + n) % LOG_RING_BYTES;
  r.total += n;
}

inline char logRingAt(const LogRing& r, uint32_t pos) {   // pos absolute, inside the held window
  uint32_t back = r.total - pos;                          // 1..cap bytes before head
  return r.buf[(r.head + LOG_RING_BYTES - (back % LOG_RING_BYTES)) % LOG_RING_BYTES];
}

// Absolute position of the first whole line still held.
inline uint32_t logRingOldest(const LogRing& r) {
  if (r.total <= LOG_RING_BYTES) { return 0; }
  uint32_t pos = r.total - LOG_RING_BYTES;                // the oldest byte held: probably mid-line
  while (pos != r.total && logRingAt(r, pos) != '\n') { pos++; }
  return pos != r.total ? pos + 1 : pos;
}

// Position `lines` whole lines back from the end (the oldest held line if there are fewer).
inline uint32_t logRingTail(const LogRing& r, uint32_t lines) {
  uint32_t oldest = logRingOldest(r);
  uint32_t pos = r.total;
  if (pos == oldest) { return pos; }
  pos--;                                                  // the final '\n'
  while (pos != oldest) {
    if (logRingAt(r, pos - 1) == '\n') { if (--lines == 0) { break; } }
    pos--;
  }
  return pos;
}

// Copy the next whole line at `pos` (without its '\n', NUL-terminated, cut to max - 1 chars) and advance pos.
// A pos behind the held window is moved up to the oldest line. Returns false when there is no whole line left.
inline bool logRingLine(const LogRing& r, uint32_t& pos, char* out, uint32_t max) {
  uint32_t oldest = logRingOldest(r);
  if ((uint32_t)(r.total - pos) > (uint32_t)(r.total - oldest)) { pos = oldest; }   // behind, or a stale cursor
  uint32_t p = pos, n = 0;
  while (p != r.total) {
    char c = logRingAt(r, p++);
    if (c == '\n') {
      out[n] = 0;
      pos = p;
      return true;
    }
    if (n + 1 < max) { out[n++] = c; }
  }
  return false;                                           // a line still being written, or the end
}

#endif
