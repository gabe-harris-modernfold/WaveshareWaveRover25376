"""Rover Console: every reading kept over time, for the graphs.

Each channel is kept twice: sample by sample for the last RAW_S seconds, and as one-second averages for the last
hour. A graph of up to RAW_S draws the samples; a longer one draws the averages. The feed's worker thread adds, the
window reads. No Qt here (numpy only), so the tests use it directly.
"""
import csv
import math
import threading
from collections import deque

import numpy as np

RAW_S = 130.0                 # samples are kept this long (the 2 s, 10 s and 60 s and 2 min graphs)
BIN_S = 1.0
LONG_S = 3600.0               # one-second averages are kept this long
GAP_S = 3.0                   # a pause in readings at least this long breaks a line
WRAPS = {"hdg", "y", "f_hdg", "m_hdg", "g_hdg"}   # compass-like, 0..360: averaged round the circle, lines broken where they wrap


class History:
    def __init__(self):
        self._lock = threading.Lock()
        self._raw: dict = {}          # channel -> deque of (t, v)
        self._bins: dict = {}         # channel -> deque of (bin middle, mean)
        self._acc: dict = {}          # channel -> [bin start, sum, n, sin sum, cos sum]
        self._last: dict = {}         # channel -> (t, v)

    def add(self, t: float, ch: str, v) -> None:
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            return
        v = float(v) % 360.0 if ch in WRAPS else float(v)
        with self._lock:
            prev = self._last.get(ch)
            if prev is not None and t < prev[0]:
                return                                   # never a line back in time
            q = self._raw.setdefault(ch, deque())
            q.append((t, v))
            while q and t - q[0][0] > RAW_S:
                q.popleft()
            self._last[ch] = (t, v)
            acc = self._acc.get(ch)
            if acc is not None and t >= acc[0] + BIN_S:  # the open second is over: keep its average
                self._bins.setdefault(ch, deque(maxlen=int(LONG_S / BIN_S) + 10)).append(
                    (acc[0] + BIN_S / 2.0, self._mean(ch, acc)))
                acc = None
            if acc is None:
                acc = self._acc[ch] = [math.floor(t / BIN_S) * BIN_S, 0.0, 0, 0.0, 0.0]
            a = math.radians(v)
            acc[1] += v
            acc[2] += 1
            acc[3] += math.sin(a)
            acc[4] += math.cos(a)

    @staticmethod
    def _mean(ch: str, acc: list) -> float:
        if ch in WRAPS:                                  # 359 and 1 average to 0, not 180
            return math.degrees(math.atan2(acc[3], acc[4])) % 360.0
        return acc[1] / acc[2]

    def last(self, ch: str, now: float = None, fresh: float = None):
        """The newest value, or None (also when it is older than `fresh` seconds)."""
        hit = self._last.get(ch)
        if hit is None or (fresh is not None and now - hit[0] > fresh):
            return None
        return hit[1]

    def age(self, ch: str, now: float):
        hit = self._last.get(ch)
        return None if hit is None else now - hit[0]

    def points(self, ch: str, now: float, span: float) -> list:
        """The raw (t, v) samples of the last span seconds (span <= RAW_S)."""
        with self._lock:
            return [p for p in self._raw.get(ch, ()) if now - p[0] <= span]

    def channels(self) -> list:
        return sorted(self._last)

    def series(self, ch: str, now: float, span: float) -> tuple:
        """(seconds before now as negative numbers, values) for the last `span` seconds, with a NaN wherever the
        line has to break: a pause in the readings, or a compass channel crossing north."""
        with self._lock:
            if span <= RAW_S:
                pts = [p for p in self._raw.get(ch, ()) if now - p[0] <= span + 0.5]
            else:
                pts = [p for p in self._bins.get(ch, ()) if now - p[0] <= span + BIN_S]
                acc = self._acc.get(ch)
                if acc is not None and acc[2]:
                    pts.append((min(now, acc[0] + BIN_S / 2.0), self._mean(ch, acc)))
        if not pts:
            return np.empty(0), np.empty(0)
        t = np.fromiter((p[0] for p in pts), float, len(pts)) - now
        v = np.fromiter((p[1] for p in pts), float, len(pts))
        if len(t) > 1:
            dt = np.diff(t)
            cut = dt > max(GAP_S, 4.0 * float(np.median(dt)))
            if ch in WRAPS:
                cut |= np.abs(np.diff(v)) > 180.0
            at = np.nonzero(cut)[0] + 1
            if len(at):
                t = np.insert(t, at, t[at])
                v = np.insert(v, at, np.nan)
        return t, v

    def stats(self, ch: str, now: float, span: float) -> dict:
        """min, max, mean, sd, n and readings a second over the last span seconds (raw samples, so span <= RAW_S)."""
        with self._lock:
            vals = [p[1] for p in self._raw.get(ch, ()) if now - p[0] <= span]
            first = next((p[0] for p in self._raw.get(ch, ()) if now - p[0] <= span), None)
        if not vals:
            return {"n": 0}
        a = np.asarray(vals)
        took = max(1e-6, now - first)
        return {"n": len(vals), "min": float(a.min()), "max": float(a.max()), "mean": float(a.mean()),
                "sd": float(a.std()), "hz": (len(vals) - 1) / took if len(vals) > 1 else 0.0}

    def export_csv(self, path, now: float, wall: float) -> int:
        """Every channel's one-second averages as one table (a row a second, wall-clock time first). Returns the
        number of rows written."""
        with self._lock:
            cols = sorted(self._bins)
            rows: dict = {}
            for ch in cols:
                for t, v in self._bins[ch]:
                    rows.setdefault(round(t - BIN_S / 2.0), {})[ch] = v
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["unix_s"] + cols)
            for sec in sorted(rows):
                w.writerow([f"{wall - (now - sec):.0f}"] + [f"{rows[sec][c]:.6g}" if c in rows[sec] else "" for c in cols])
        return len(rows)


def fit_range(values, min_span: float, floor0: bool = False) -> tuple:
    """(low, high) round the values with a fifth spare each side, at least min_span tall; floor0 keeps it at or
    above zero (a time or a count cannot be negative)."""
    lo, hi = float(np.nanmin(values)), float(np.nanmax(values))
    span = max(min_span, (hi - lo) * 1.4)
    mid = (lo + hi) / 2.0
    lo, hi = mid - span / 2.0, mid + span / 2.0
    if floor0 and lo < 0.0:
        lo, hi = 0.0, hi - lo
    return lo, hi
