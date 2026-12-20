"""Human sensing for the Rover Deck: the radar, the thermal array and the ToF followed over time.

perception.assess() judges one moment from one reading of each sensor. This module keeps a memory, so that:

- **Static heat is learned, not tracked.** While the rover is parked, each thermal pixel learns the room's own
  temperature (ThermalBackground). A radiator, a monitor or a sunny patch fades into the background over about a
  minute; a person shows as warm *against their own spot of the room*, not against the frame's median. A warm blob the
  radar backs (a seated person) learns ten times slower, so it is not absorbed.
- **The radar is smoothed and gated.** Readings are taken over a 1 s window (a share of hits, the median range and
  speed), as the 2026-12-20 walk tests advised. While the rover drives or turns, and for RAD_SETTLE_S after it stops,
  the radar is not believed: a presence radar on a moving base sees the whole room move.
- **Range comes from the best sensor that has it.** The ToF (about ±5 %) when it agrees, then the radar's smoothed
  range, then a rough range from the warm blob's width (a person is about PERSON_W_M wide).
- **Motion is measured, not taken from the radar's speed alone.** Open question 41: the radar's speed did not match
  how its range changed. The track's own range trend (ToF or smoothed radar) decides approaching / leaving, and the
  bearing's rate decides crossing.
- **The ToF learns the room too.** A zone that is now nearer than it used to be is something that moved in: with the
  radar, it gives a bearing when the thermal array has none (a warm room, a coat).
- **A track has a bearing that survives turns and gaps.** Between thermal frames and while nobody is seen, the gyro
  turns the bearing (gz, counter-clockwise positive, so a left turn moves a fixed person to the right), and the last
  sighting is kept for LOST_S.
- **Levels do not flicker.** A level steps up at once and steps down only after HOLD_S.

No pygame and no numpy, so the tests and deck/human_trials.py (recorded trials, replayed offline) call it directly.

Every threshold here is a first guess ⚠️ until the trials in docs/guides/human-sensing-trials.md have been run.
"""
import math
import statistics
from collections import deque
from typing import Optional

import perception as pc

# ---- thermal (AMG8833: 0.25 C steps, about 0.2 C pixel noise on the bench, 2026-12-19)
BG_TAU_S = 30.0          # the thermal background follows the room over about this long while parked
BG_SLOW = 10.0           # ... this many times slower under a warm blob the radar backs (a seated person stays)
BG_READY_S = 4.0         # parked this long before the background is used (until then: the frame's median)
FG_C = 1.0               # a pixel this far above its background is foreground (5 x the pixel noise)
BLOB_MIN_C = 1.5         # a blob's warmest pixel must rise this far to count
SKIN_C = 33.0            # skin's surface temperature: a room within CONTRAST_MIN_C of it hides people from thermal
CONTRAST_MIN_C = 4.0
PERSON_W_M = 0.45        # shoulder width, for a range from a blob's width ⚠️ rough
SIZE_RANGE_M = (0.4, 4.0)  # ... and the ranges that gives are kept inside these
# ---- ToF (SEN0628: about ±5 % from 0.2 to 3.5 m)
PERSON_W_RANGE = (0.15, 0.9)   # widths a person can show the ToF, m (side on .. arms out)
EDGE_W_M = 1.2           # ... up to this when they stand at the frame's edge (partly out of view)
DBG_TAU_S = 20.0         # the depth background follows the room over about this long while parked
NEW_M, NEW_K = 0.25, 0.15  # a zone this much nearer than its background (and this share of it) is new
# ---- radar (SEN0610 at thr 40, micro-motion off, 2026-12-20)
RAD_WIN_S = 1.0          # smoothing window
RAD_HIT = 0.5            # share of readings with a target in the window, for the radar to vote
RAD_SETTLE_S = 1.5       # after the rover stops, the radar is not believed for this long
# ---- the track
TREND_S = 2.0            # window for the range trend
APPROACH_MS = 0.15       # range changing faster than this, m/s: approaching or leaving
CROSS_DPS = 8.0          # bearing changing faster than this, deg/s: crossing
TURN_CONFIRM = 2        # this many distinct gyro samples at or over TURN_DPS in a row before it is believed (stamps["gz"])
TURN_DPS = 4.0           # gyro above this: the rover is turning (the gyro is about 0.3 deg/s off at rest)
RANGE_EASE = {"ToF": 0.8, "radar": 0.3, "size": 0.3}   # how far each new range moves the track's range
SAME_DEG = 25.0          # a blob within this of the track's bearing is the same person
HOLD_S = 1.5             # a level is held this long before it may drop
GAP_S = 2.0              # no update for this long: the backgrounds and the radar start afresh
LOST_S = 20.0            # a track not seen for this long is forgotten


def _median(vals):
    return statistics.median(vals) if vals else None


def size_range(width_cells: float) -> Optional[float]:
    """A rough range, m, for a person whose warm blob is `width_cells` thermal columns wide (7.5 deg each)."""
    if width_cells <= 0:
        return None
    half = math.radians(width_cells * pc.AMG_FOV / 8.0 / 2.0)
    r = PERSON_W_M / (2.0 * math.tan(min(half, math.radians(80))))
    return max(SIZE_RANGE_M[0], min(SIZE_RANGE_M[1], r))


def blobs(fg, t, cols: int = 8) -> list:
    """The warm areas of a frame: 4-connected pixels at least FG_C above their background, biggest first.

    fg: each pixel's rise above its background. t: the pixel temperatures (for the peak). Each blob: centre (col, row,
    weighted by rise), peak C, rise (the warmest pixel's rise), cells, width (columns, each filled by its share of the
    rise, in the widest row), mass (summed rise), human (no hotter than a person), idx (pixel indices)."""
    if fg is None or t is None:
        return []
    rows = len(fg) // cols
    seen, out = set(), []
    for i in range(len(fg)):
        if i in seen or fg[i] < FG_C:
            continue
        stack, cells = [i], []
        seen.add(i)
        while stack:
            j = stack.pop()
            cells.append(j)
            r, c = divmod(j, cols)
            for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                k = nr * cols + nc
                if 0 <= nr < rows and 0 <= nc < cols and k not in seen and fg[k] >= FG_C:
                    seen.add(k)
                    stack.append(k)
        rise = max(fg[j] for j in cells)
        if rise < BLOB_MIN_C:
            continue
        mass = sum(fg[j] for j in cells)
        width = max(sum(min(1.0, fg[j] / rise) for j in cells if j // cols == r) for r in {j // cols for j in cells})
        peak = max(t[j] for j in cells)
        out.append({"col": sum(fg[j] * (j % cols) for j in cells) / mass,
                    "row": sum(fg[j] * (j // cols) for j in cells) / mass,
                    "c": peak, "rise": rise, "cells": len(cells), "width": width, "mass": mass,
                    "human": peak <= pc.HUMAN_MAX_C, "idx": cells})
    out.sort(key=lambda b: -b["mass"])
    return out


def tof_object(cols, col: Optional[float] = None) -> Optional[dict]:
    """The nearest solid thing in the ToF columns (perception.tof_columns) around column `col` (0..7; None: the
    middle four), grown sideways over neighbouring columns at the same depth. Returns its range, the columns it spans,
    its width in metres, and whether a person could be that wide."""
    if not cols:
        return None
    if col is None:
        look = range(2, 6)
    else:
        mid = int(round(col))
        look = range(max(0, mid - 1), min(8, mid + 2))
    cand = [(cols[i], i) for i in look if cols[i] is not None]
    if not cand:
        return None
    m, i0 = min(cand)
    tol = max(pc.TOF_SAME_M, pc.TOF_SAME_K * m)
    lo = hi = i0
    while lo > 0 and cols[lo - 1] is not None and abs(cols[lo - 1] - m) <= tol:
        lo -= 1
    while hi < 7 and cols[hi + 1] is not None and abs(cols[hi + 1] - m) <= tol:
        hi += 1
    width = 2.0 * m * math.tan(math.radians((hi - lo + 1) * pc.TOF_FOV / 8.0 / 2.0))
    edges = (lo == 0) + (hi == 7)
    top = EDGE_W_M if edges == 1 else PERSON_W_RANGE[1]
    return {"m": m, "lo": lo, "hi": hi, "col": (lo + hi) / 2.0, "width": width,
            "person": PERSON_W_RANGE[0] <= width <= top}


class ThermalBackground:
    """Each thermal pixel's own idea of the room, learned while the rover is parked."""

    def __init__(self):
        self.bg: Optional[list] = None
        self.since = self.at = None

    def reset(self) -> None:
        self.bg, self.since, self.at = None, None, None

    def ready(self, now: float) -> bool:
        return self.bg is not None and now - self.since >= BG_READY_S

    def foreground(self, t, now: float) -> list:
        """Each pixel's rise above the background, or above the frame's median while there is none yet."""
        if self.ready(now) and len(self.bg) == len(t):
            return [v - b for v, b in zip(t, self.bg)]
        med = _median(t)
        return [v - med for v in t]

    def update(self, t, now: float, keep=()) -> None:
        """Learn from frame t (parked only: the caller resets while moving). keep: pixels that learn slowly."""
        if self.bg is None or len(self.bg) != len(t):
            med = _median(t)
            self.bg = [min(v, med + FG_C / 2.0) for v in t]    # what is warm at the start is not learned in
            self.since = self.at = now
            return
        a = max(0.0, min(1.0, now - self.at)) / BG_TAU_S
        self.at = now
        keep = set(keep)
        for i, v in enumerate(t):
            k = a / BG_SLOW if i in keep else a
            if v < self.bg[i]:
                k = min(1.0, 4.0 * k)                           # a spot that cooled is learned quickly
            self.bg[i] += (v - self.bg[i]) * k


class DepthBackground:
    """Each ToF zone's usual distance while parked; zones now much nearer are something that moved in."""

    def __init__(self):
        self.bg: Optional[list] = None
        self.since = self.at = None

    def reset(self) -> None:
        self.bg, self.since, self.at = None, None, None

    def ready(self, now: float) -> bool:
        return self.bg is not None and now - self.since >= BG_READY_S

    @staticmethod
    def _m(mm) -> float:
        return mm / 1000.0 if pc.tof_ok(mm) else pc.TOF_NONE_MM / 1000.0

    def new_columns(self, d, now: float, rows=(0, 8)) -> list:
        """The columns (0..7) with a zone much nearer than its background, in the rows looked at."""
        if d is None or not self.ready(now):
            return []
        out = []
        for col in range(8):
            for r in range(rows[0], rows[1]):
                i = r * 8 + col
                m, b = self._m(d[i]), self.bg[i]
                if pc.tof_ok(d[i]) and b - m >= max(NEW_M, NEW_K * b):
                    out.append(col)
                    break
        return out

    def update(self, d, now: float, keep_cols=()) -> None:
        if self.bg is None:
            self.bg = [self._m(v) for v in d]
            self.since = self.at = now
            return
        a = max(0.0, min(1.0, now - self.at)) / DBG_TAU_S
        self.at = now
        keep = set(keep_cols)
        for i, v in enumerate(d):
            m = self._m(v)
            k = a / BG_SLOW if (i % 8) in keep else a
            if m > self.bg[i]:
                k = min(1.0, 4.0 * k)                           # something left: the room behind is learned quickly
            self.bg[i] += (m - self.bg[i]) * k


class RadarFilter:
    """The radar over the last second or two: share of hits, median range and speed."""

    def __init__(self):
        self.buf: deque = deque()    # (stamp, mode, hit, range or None, speed or None)

    def reset(self) -> None:
        self.buf.clear()

    def add(self, stamp: float, rad: dict) -> None:
        mode = rad.get("mode")
        if self.buf and self.buf[-1][1] != mode:
            self.buf.clear()                                    # a mode change: the old readings mean something else
        hit = bool((mode == 1 and rad.get("n") == 1) or (mode == 0 and rad.get("pres")))
        rng = rad.get("range") if hit and mode == 1 and isinstance(rad.get("range"), (int, float)) else None
        spd = rad.get("speed") if hit and mode == 1 and isinstance(rad.get("speed"), (int, float)) else None
        self.buf.append((stamp, mode, hit, rng, spd))
        while self.buf and stamp - self.buf[0][0] > TREND_S:
            self.buf.popleft()

    def _win(self, now: float) -> list:
        return [b for b in self.buf if now - b[0] <= RAD_WIN_S]

    def mode(self) -> Optional[int]:
        return self.buf[-1][1] if self.buf else None

    def hit_rate(self, now: float) -> Optional[float]:
        w = self._win(now)
        return sum(b[2] for b in w) / len(w) if w else None

    def range(self, now: float) -> Optional[float]:
        return _median([b[3] for b in self._win(now) if b[3] is not None])

    def speed(self, now: float) -> Optional[float]:
        return _median([b[4] for b in self._win(now) if b[4] is not None])


def slope(pts) -> Optional[float]:
    """Least-squares slope of (t, value) points, or None with fewer than 4 points or under 0.8 s of them."""
    if len(pts) < 4 or pts[-1][0] - pts[0][0] < 0.8:
        return None
    n = len(pts)
    mt = sum(p[0] for p in pts) / n
    mv = sum(p[1] for p in pts) / n
    den = sum((p[0] - mt) ** 2 for p in pts)
    return sum((p[0] - mt) * (p[1] - mv) for p in pts) / den if den > 0 else None


class Tracker:
    """One person followed over time from the P1 sensors. Call update() every frame; it reads each sensor only when
    its stamp is new, and returns a dict with every key of perception.assess() plus the track's own."""

    def __init__(self):
        self.tbg, self.dbg, self.radar = ThermalBackground(), DepthBackground(), RadarFilter()
        self.reset()

    def reset(self) -> None:
        self.tbg.reset()
        self.dbg.reset()
        self.radar.reset()
        self.stamps: dict = {}
        self.at: Optional[float] = None
        self.parked_since: Optional[float] = None
        self._turn_run, self._turn_stamp = 0, None     # distinct gyro samples in a row at or over TURN_DPS; the last one's stamp
        self.blobs: list = []
        self.blob: Optional[dict] = None
        self.contrast: Optional[float] = None
        self.new_cols: list = []
        self.bearing: Optional[float] = None       # deg right of the nose
        self.bearing_rate = 0.0                    # deg/s
        self.bearing_at: Optional[float] = None
        self.range: Optional[float] = None
        self.range_src = ""
        self.ranges: deque = deque()               # (t, m) from the ToF or the radar, for the trend
        self.seen: Optional[float] = None          # when the track was last confirmed
        self.hist: deque = deque()                 # (t, agree)
        self.backed = False                        # the last fix had the radar and the thermal array agree
        self.out = self._blank()

    @staticmethod
    def _blank() -> dict:
        return {"agree": 0, "hold": 0, "level": pc.LEVELS[0], "what": "", "radar": False, "thermal": False,
                "tof": False, "range": None, "range_src": "", "speed": None, "motion": "", "bearing": None,
                "tof_m": None, "mode": None, "people": 0, "seen_s": None, "note": "", "range_rate": None,
                "bearing_rate": None, "blob": None, "obj": None, "parked": False, "learning": False, "radar_m": None,
                "notes": []}

    def _new(self, key: str, stamp) -> bool:
        if stamp is None or self.stamps.get(key) == stamp:
            return False
        self.stamps[key] = stamp
        return True

    def update(self, now: float, d=None, t=None, rad=None, stamps=None, parked: bool = True,
               gz: Optional[float] = None, rows=(0, 8)) -> dict:
        """d, t: the oriented ToF (mm) and thermal (C) frames or None; rad: the radar reading or None; stamps: when
        each of "tof", "amg", "rad" arrived (a reading is used once per stamp; None: every call is new); parked: the
        wheels are still (the gyro is also checked); gz: the gyro's z rate, deg/s, counter-clockwise positive."""
        stamps = stamps or {}
        if self.at is not None and now - self.at > GAP_S:     # not watched for a while (another page): the rover
            self.parked_since = None                          # may have moved, so the room is learned afresh
            self.tbg.reset()
            self.dbg.reset()
            self.radar.reset()
        dt = 0.0 if self.at is None else max(0.0, min(0.5, now - self.at))
        self.at = now
        gstamp = stamps.get("gz")
        if gz is None:
            self._turn_run = 0
        elif gstamp is None:                                  # a caller with no sample times: every call is believed
            self._turn_run = TURN_CONFIRM if abs(gz) >= TURN_DPS else 0
        elif gstamp != self._turn_stamp:                      # a new sample: one lone torn read does not make a turn
            self._turn_stamp = gstamp
            self._turn_run = self._turn_run + 1 if abs(gz) >= TURN_DPS else 0
        turning = self._turn_run >= TURN_CONFIRM
        parked = parked and not turning
        if parked:
            if self.parked_since is None:
                self.parked_since = now
        else:
            self.parked_since = None
            self.tbg.reset()
            self.dbg.reset()
            self.radar.reset()
        if turning and self.bearing is not None:
            self.bearing += gz * dt                       # a left turn (gz > 0) moves a fixed person to the right
        fresh = False
        if t is not None and self._new("amg", stamps.get("amg", now)):
            self._thermal(t, now, parked)
            fresh = True
        if d is not None and self._new("tof", stamps.get("tof", now)):
            if parked:
                self.new_cols = self.dbg.new_columns(d, now, rows)
                self.dbg.update(d, now, self._track_cols())
            else:
                self.new_cols = []
            fresh = True
        if rad is not None and self._new("rad", stamps.get("rad", now)):
            if parked:
                self.radar.add(stamps.get("rad", now), rad)
            fresh = True
        if t is None:
            self.blobs, self.blob = [], None
        gone = (rad is None and self.out["radar"]) or (t is None and self.out["thermal"]) \
            or (d is None and self.out["tof"])
        if fresh or gone or self.out["parked"] != parked:
            self._fuse(now, d, rad, parked, rows)
        return self._report(now)

    # ---- sensors
    def _thermal(self, t, now: float, parked: bool) -> None:
        fg = self.tbg.foreground(t, now) if parked else self.tbg.foreground(t, -1e9)
        self.blobs = blobs(fg, t)
        self.contrast = SKIN_C - _median(t)
        warm = [b for b in self.blobs if b["human"]]
        pick = None
        if warm and self.bearing is not None:
            near = min(warm, key=lambda b: abs(pc.bearing_of(b["col"], pc.AMG_FOV) - self.bearing))
            if abs(pc.bearing_of(near["col"], pc.AMG_FOV) - self.bearing) <= SAME_DEG:
                pick = near
        self.blob = pick or (warm[0] if warm else (self.blobs[0] if self.blobs else None))
        if parked:
            keep = self.blob["idx"] if (self.blob and self.blob["human"] and self.backed) else ()
            self.tbg.update(t, now, keep)

    def _track_cols(self) -> list:
        if self.bearing is None or not self.backed:
            return []
        c = (self.bearing / pc.TOF_FOV + 0.5) * 8.0 - 0.5
        return [i for i in range(8) if abs(i - c) <= 1.5]

    # ---- fusion
    def _fuse(self, now: float, d, rad, parked: bool, rows) -> None:
        settled = parked and self.parked_since is not None and now - self.parked_since >= RAD_SETTLE_S
        mode = self.radar.mode() if self.radar.buf else (rad.get("mode") if rad else None)
        rate = self.radar.hit_rate(now) if (settled and rad is not None) else None
        radar = bool(rate is not None and rate >= RAD_HIT)
        rng = self.radar.range(now) if (radar and mode == 1) else None
        spd = self.radar.speed(now) if (radar and mode == 1) else None
        blob = self.blob
        warm = bool(blob and blob["human"])
        cols = pc.tof_columns(d, rows) if d is not None else None
        tb = pc.bearing_of(blob["col"], pc.AMG_FOV) if blob else None
        obj, tof = None, False
        if cols:
            if blob:
                obj = tof_object(cols, (tb / pc.TOF_FOV + 0.5) * 8.0 - 0.5)
            elif self.new_cols:
                obj = tof_object(cols, sum(self.new_cols) / len(self.new_cols))
            else:
                obj = tof_object(cols)
        if obj:
            if rng is not None:
                tof = abs(obj["m"] - rng) <= max(0.4, 0.3 * rng)
            else:
                tof = warm and obj["person"]
            if tof and not warm and not self.new_cols:
                tof = False                              # the radar's range alone on a still wall: not enough
        agree = int(radar) + int(warm) + int(tof)
        self.backed = radar and warm
        # range: the ToF when it agrees, then the radar, then the warm blob's width
        if tof:
            dist, src = obj["m"], "ToF"
        elif rng is not None:
            dist, src = rng, "radar"
        elif warm:
            dist, src = size_range(blob["width"]), "size"
        else:
            dist, src = None, ""
        # bearing: the thermal blob, else the ToF object that agrees
        b = tb if warm else (pc.bearing_of(obj["col"], pc.TOF_FOV) if (tof and obj) else None)
        if b is not None and agree >= 1:
            if self.bearing is None or abs(b - self.bearing) > SAME_DEG or self.seen is None \
                    or now - self.seen > HOLD_S:
                self.bearing, self.bearing_rate = b, 0.0
            else:
                gap = max(1e-3, now - self.bearing_at) if self.bearing_at else None
                if gap:
                    self.bearing_rate += 0.5 * ((b - self.bearing) / gap - self.bearing_rate)
                self.bearing += 0.6 * (b - self.bearing)
            self.bearing_at = now
        if agree >= 1:
            self.seen = now
            if dist is not None:
                if src != self.range_src or self.range is None:
                    self.range = dist
                else:                                  # the ToF is good to about 5 %; the radar jumps 1-2 m
                    self.range += RANGE_EASE.get(src, 0.5) * (dist - self.range)
                self.range_src = src
                if src in ("ToF", "radar"):
                    self.ranges.append((now, dist))
        while self.ranges and now - self.ranges[0][0] > TREND_S:
            self.ranges.popleft()
        self.hist.append((now, agree))
        while self.hist and now - self.hist[0][0] > HOLD_S:
            self.hist.popleft()
        if radar and warm:
            what = "HUMAN"
        elif warm:
            what = "WARM BODY"
        elif radar:
            what = "MOVEMENT" if mode == 1 else "PRESENCE"
        elif blob:
            what = "HOT SPOT"
        else:
            what = ""
        notes = []
        if not parked:
            notes.append("RADAR PAUSED: DRIVING")
        elif not settled:
            notes.append("RADAR SETTLING")
        if parked and not self.tbg.ready(now):
            notes.append("LEARNING THE ROOM")
        if self.contrast is not None and self.contrast < CONTRAST_MIN_C:
            notes.append("ROOM TOO WARM FOR THERMAL")
        if self.new_cols and not agree:
            notes.append("SOMETHING MOVED IN")
        self.out = {"agree": agree, "what": what, "radar": radar, "thermal": warm, "tof": tof, "radar_m": rng,
                    "speed": spd, "tof_m": obj["m"] if obj else None, "mode": mode,
                    "people": sum(1 for x in self.blobs if x["human"]), "note": notes[0] if notes else "",
                    "notes": notes, "blob": blob, "obj": obj, "parked": parked,
                    "learning": parked and not self.tbg.ready(now)}

    def _report(self, now: float) -> dict:
        o = dict(self.out)
        hold = max((a for t, a in self.hist if now - t <= HOLD_S), default=0)
        o["hold"], o["level"] = hold, pc.LEVELS[hold]
        seen_s = None if self.seen is None else now - self.seen
        if seen_s is not None and seen_s > LOST_S:
            self.bearing = self.range = self.seen = self.bearing_at = None
            self.range_src, seen_s = "", None
            self.ranges.clear()
        live = seen_s is not None and seen_s <= HOLD_S
        aimed = self.bearing is not None and self.bearing_at is not None and now - self.bearing_at <= HOLD_S
        o["seen_s"] = seen_s
        o["bearing"] = self.bearing if aimed else None
        o["range"] = self.range if (live and self.range is not None) else None
        o["range_src"] = self.range_src if o["range"] is not None else ""
        o["last_bearing"], o["last_range"] = self.bearing, self.range
        rr = slope(list(self.ranges))
        o["range_rate"] = rr
        o["bearing_rate"] = self.bearing_rate if aimed else None
        if not o["agree"] and hold == 0 and seen_s is not None:
            o["what"] = f"LAST SEEN {seen_s:.0f} s AGO" if not o["what"] else o["what"]
        motion = ""
        if live:
            if rr is not None and abs(rr) >= APPROACH_MS:
                motion = f"{'APPROACHING' if rr < 0 else 'LEAVING'} {abs(rr):.1f} m/s"
            elif aimed and abs(self.bearing_rate) >= CROSS_DPS:
                motion = f"CROSSING {'RIGHT' if self.bearing_rate > 0 else 'LEFT'}"
            elif rr is not None or (o["speed"] is not None and abs(o["speed"]) < pc.STILL_MS):
                motion = "STILL"
            elif o["speed"] is not None:            # no trend yet: the radar's own (unreliable, Q41) speed
                motion = f"{'APPROACHING' if o['speed'] < 0 else 'LEAVING'} {abs(o['speed']):.1f} m/s?"
        o["motion"] = motion
        return o
