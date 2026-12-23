"""Sensor history for the Rover Deck's DATA page.

Every reading the rover sends is kept twice: sample by sample for the last few seconds (the page's 2 s graphs), and
as one-second averages for the last 10 minutes (the 10 min graphs). The link's worker thread adds; the UI reads.
"""
import math
import threading
from collections import deque

SHORT_S = 2.0                 # the upper graph on each card
LONG_S = 600.0                # the lower graph: 10 minutes
BIN_S = 1.0                   # ... as one-second averages
KEEP_S = SHORT_S + 1.0        # raw samples are kept this long
GAP_S = 3.0                   # a pause in readings this long breaks the 10 min line (the link was down)
SLOW_S = 60.0                 # the upper graph of a card whose readings come seconds apart (SLOW_GROUPS)
SLOW_GAP_S = 10.0             # ... and the pause that breaks their lines
SLOW_FRESH_S = 8.0            # ... and how long their newest reading stays on the card (others: FRESH_S)
FRESH_S = 3.0

X_COL, Y_COL, Z_COL = (255, 96, 80), (90, 220, 110), (80, 160, 255)   # axes: x red, y green, z blue
YEL, CYAN, ORANGE, GREY = (250, 200, 20), (70, 210, 230), (255, 150, 40), (172, 162, 136)

# One card per group: (key, title, unit, decimals, tightest range, ((channel, label, colour), ...)).
# Channels are T:1001 / T:1002 field names, plus "hdg" (the Deck's compass), "wl"/"wr" (the wheel power sent, %),
# "rssi_deck"/"rssi_rover" (each end's Wi-Fi signal: wifi_signal.py and the link's T:405) and "rtt" (how long each
# command and its reply took, link.py).
GROUPS = (
    ("v", "VOLTS", "V", 2, 0.05, (("v", "", YEL),)),
    ("att", "ROLL, PITCH", "deg", 1, 2.0, (("r", "roll", YEL), ("p", "pitch", CYAN))),
    ("hdg", "HEADING", "deg", 0, 10.0, (("hdg", "compass", YEL), ("y", "fw yaw", GREY))),
    ("temp", "ESP32 CHIP", "C", 1, 0.5, (("temp", "", ORANGE),)),
    ("gyro", "GYRO", "deg/s", 1, 5.0, (("gx", "x", X_COL), ("gy", "y", Y_COL), ("gz", "z", Z_COL))),
    ("acc", "ACCEL", "mg", 0, 20.0, (("ax", "x", X_COL), ("ay", "y", Y_COL), ("az", "z", Z_COL))),
    ("mag", "MAGNETOMETER", "uT", 0, 5.0, (("mx", "x", X_COL), ("my", "y", Y_COL), ("mz", "z", Z_COL))),
    ("wheel", "WHEEL POWER", "%", 0, 5.0, (("wl", "L", YEL), ("wr", "R", CYAN))),
    ("sig", "WI-FI SIGNAL", "dBm", 0, 10.0, (("rssi_deck", "deck", YEL), ("rssi_rover", "rover", CYAN))),
    ("rtt", "ROUND TRIP", "ms", 0, 40.0, (("rtt", "", ORANGE),)),
)
SLOW_GROUPS = {"sig"}          # a reading every 2 s or so: the upper graph shows SLOW_S of one-second averages
SLOW_CHANNELS = {"rssi_deck", "rssi_rover"}
UNSIGNED = {"v", "temp", "hdg", "rtt"}   # cards whose readings are written without a sign
FLOOR0 = {"rtt"}               # cards whose graphs never go below zero
WRAPS = {"hdg", "y"}           # compass-like: 0..360, averaged round the circle, lines broken where they wrap
FRAME_KEYS = ("v", "r", "p", "y", "temp", "ax", "ay", "az", "gx", "gy", "gz", "mx", "my", "mz")


def fit_range(values, min_span: float, prev=None, ease: float = 0.15) -> tuple:
    """(low, high) around the values with a fifth spare at each side, at least min_span tall. With prev, the last
    view, it eases toward that, except that it widens at once so no reading is ever off the graph."""
    vmin, vmax = min(values), max(values)
    span = max(min_span, (vmax - vmin) * 1.4)
    mid = (vmin + vmax) / 2.0
    lo, hi = mid - span / 2.0, mid + span / 2.0
    if prev is None:
        return lo, hi
    plo, phi = prev
    return min(plo + ease * (lo - plo), vmin), max(phi + ease * (hi - phi), vmax)


def runs(pts, wrap: bool = False, gap: float = 0.0) -> list:
    """Split (t, v) points into the runs a line may join: at None, at a time gap longer than gap (if set) and, for
    a wrapping channel, where it jumps across 0/360."""
    out, cur, last = [], [], None
    for t, v in pts:
        if v is None:
            if cur:
                out.append(cur)
            cur, last = [], None
            continue
        if last is not None and ((gap and t - last[0] > gap) or (wrap and abs(v - last[1]) > 180.0)):
            out.append(cur)
            cur = []
        cur.append((t, v))
        last = (t, v)
    if cur:
        out.append(cur)
    return out


class SensorLog:
    def __init__(self):
        self._lock = threading.Lock()
        self.short: dict = {}      # channel -> deque of (t, value), the last KEEP_S seconds
        self.long: dict = {}       # channel -> deque of (bin middle t, mean or None for a gap), up to LONG_S
        self._acc: dict = {}       # channel -> [bin start, sum, n, sin sum, cos sum]
        self.latest: dict = {}     # channel -> (t, value)

    def add(self, t: float, ch: str, v) -> None:
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            return
        v = float(v) % 360.0 if ch in WRAPS else float(v)
        with self._lock:
            prev = self.latest.get(ch)
            if prev is not None and t < prev[0]:
                return                                          # out of order: never draw a line back in time
            q = self.short.setdefault(ch, deque())
            q.append((t, v))
            while q and t - q[0][0] > KEEP_S:
                q.popleft()
            self.latest[ch] = (t, v)
            self._bin(ch, t, v)

    def add_frame(self, t: float, msg: dict) -> None:
        """Every sensor field of a T:1001 or T:1002 frame."""
        for k in FRAME_KEYS:
            if k in msg:
                self.add(t, k, msg[k])

    def _bin(self, ch: str, t: float, v: float) -> None:
        acc = self._acc.get(ch)
        q = self.long.setdefault(ch, deque(maxlen=int(LONG_S / BIN_S) + 20))
        if acc is not None and t >= acc[0] + BIN_S:            # the open second is over: keep its average
            q.append((acc[0] + BIN_S / 2.0, self._mean(ch, acc)))
            if t - (acc[0] + BIN_S) > (SLOW_GAP_S if ch in SLOW_CHANNELS else GAP_S):
                q.append((acc[0] + BIN_S, None))               # readings stopped for a while: break the line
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
        if ch in WRAPS:                                         # 359 and 1 average to 0, not 180
            return math.degrees(math.atan2(acc[3], acc[4])) % 360.0
        return acc[1] / acc[2]

    def recent(self, ch: str, now: float, span: float = SHORT_S) -> list:
        """The raw samples of the last span seconds (a little more, so the line reaches the graph's left edge)."""
        with self._lock:
            return [(t, v) for t, v in self.short.get(ch, ()) if now - t <= span + 0.3]

    def history(self, ch: str, now: float, span: float = LONG_S) -> list:
        """The one-second averages of the last span seconds, the open second included. None marks a gap."""
        with self._lock:
            out = [(t, v) for t, v in self.long.get(ch, ()) if now - t <= span + BIN_S]
            acc = self._acc.get(ch)
            if acc is not None and acc[2]:
                out.append((min(now, acc[0] + BIN_S / 2.0), self._mean(ch, acc)))
            return out

    def last(self, ch: str):
        with self._lock:
            return self.latest.get(ch)
