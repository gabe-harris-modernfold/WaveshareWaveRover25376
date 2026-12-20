"""In-between frames for the SCOPE page's thermal card, so the 8x8 AMG8833 picture flows at the app's 60 fps instead
of jumping each time a new frame arrives (about every 200 ms, perception.STREAM_MS["amg"]).

Each frame is split at its median into a still layer (the scene at and below the median) and a warm layer (what rises
above it), both upsampled to `sub` pixels per cell. Between readings the picture blends from what was on screen when
the newest frame arrived to the newest frame, over the measured frame interval. The warm layer also slides: the shift
is how far the hot spot (perception.hot_spot) moved, so a walking person glides across the card rather than fading out
in one place and in at the next. The crosshair, its temperature and the scope's bearing line follow the same blend.

Rules: the blend always ends on the newest real frame and stays there (no extrapolation); nothing older than
`fresh_s` is ever drawn (a frame after a long gap, a new flip or a new frame size starts afresh); the first frame is
shown as it is. Needs numpy; no pygame here, so the tests call it directly.

Checked only against the demo rover ⚠️: the real sensor's frame timing over HTTP and how a real person's blob moves
between frames have not been seen yet.
"""
import math
from collections import deque
from typing import Optional

import numpy as np

import perception as pc

SUB = 5                      # upsampled pixels per sensor cell (the card scales the result up again, smoothly)
MAX_SHIFT = 3.0              # cells: a hot spot that moved further than this is taken as a different one (no slide)
MIN_DUR, MAX_DUR = 0.05, 0.6  # s: the blend time, which is the measured frame interval, stays inside these
GAPS = 8                     # the interval is the mean of this many recent frame gaps


def _resample(a: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """a sampled at columns xs and rows ys (fractions allowed, clamped to the edges), bilinear. Separable: a pure
    shift or scale needs only one 1D blend per axis."""
    h, w = a.shape
    xs, ys = np.clip(xs, 0, w - 1), np.clip(ys, 0, h - 1)
    x0, y0 = np.floor(xs).astype(int), np.floor(ys).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = xs - x0, (ys - y0)[:, None]
    a = a[:, x0] * (1.0 - fx) + a[:, x1] * fx
    return a[y0, :] * (1.0 - fy) + a[y1, :] * fy


def _shift(a: np.ndarray, sx: float, sy: float) -> np.ndarray:
    """a moved sx pixels right and sy down (edges repeat)."""
    if abs(sx) < 1e-6 and abs(sy) < 1e-6:
        return a
    h, w = a.shape
    return _resample(a, np.arange(w) - sx, np.arange(h) - sy)


class _Layers:
    """One picture on the way: its still and warm layers (upsampled), where its marker is, its peak, and the time of
    the oldest reading in it."""
    __slots__ = ("med", "still", "warm", "mark", "peak", "hot", "oldest")

    def __init__(self, med, still, warm, mark, peak, hot, oldest):
        self.med, self.still, self.warm = med, still, warm
        self.mark, self.peak, self.hot, self.oldest = mark, peak, hot, oldest


class View:
    """What to draw now: img (rows*sub x cols*sub, deg C), the marker's (col, row) in cells, its deg C, whether it is
    a hot spot (perception.hot_spot) or only the warmest pixel, and how far the blend has got (0 old .. 1 newest)."""
    __slots__ = ("img", "col", "row", "peak", "hot", "k")

    def __init__(self, img, col, row, peak, hot, k):
        self.img, self.col, self.row, self.peak, self.hot, self.k = img, col, row, peak, hot, k


class HeatFlow:
    def __init__(self, fresh_s: float = pc.FRESH_S["amg"], interval_s: float = pc.STREAM_MS["amg"] / 1000.0,
                 sub: int = SUB):
        self.fresh_s, self.default_dur, self.sub = fresh_s, interval_s, sub
        self.gaps: deque = deque(maxlen=GAPS)
        self.reset()

    def reset(self) -> None:
        """Forget everything: the next frame is shown as it is."""
        self.a = self.b = None        # blending from a (what was on screen) to b (the newest frame)
        self.stamp = None             # when b arrived
        self.key = None               # (rows, cols, flip) of b
        self.shift = (0.0, 0.0)       # cells the warm layer travels from a to b
        self.dur = self.default_dur

    def interval(self) -> float:
        """The measured frame interval: the mean of the recent gaps, or the stream setting until there are some."""
        dur = sum(self.gaps) / len(self.gaps) if self.gaps else self.default_dur
        return min(MAX_DUR, max(MIN_DUR, dur))

    def _layers(self, stamp: float, vals: list, rows: int, cols: int) -> _Layers:
        g = np.asarray(vals, dtype=float).reshape(rows, cols)
        med = float(np.median(g))
        s = self.sub
        xs, ys = (np.arange(cols * s) + 0.5) / s - 0.5, (np.arange(rows * s) + 0.5) / s - 0.5
        still = _resample(np.minimum(g - med, 0.0), xs, ys)
        warm = _resample(np.maximum(g - med, 0.0), xs, ys)
        hot = pc.hot_spot(vals, cols)
        if hot:
            mark, peak = (hot["col"], hot["row"]), hot["c"]
        else:
            i = int(np.argmax(g))
            mark, peak = (float(i % cols), float(i // cols)), float(g.flat[i])
        return _Layers(med, still, warm, mark, peak, bool(hot), stamp)

    def push(self, stamp: float, vals: list, cols: int = 8, flip: str = "") -> None:
        """A frame (row-major, already turned by perception.orient) that arrived at `stamp`. The same stamp again is
        ignored, so the page can hand over the newest frame on every draw."""
        if stamp is None or not vals or len(vals) % cols:
            return
        rows = len(vals) // cols
        key = (rows, cols, flip)
        if stamp == self.stamp and key == self.key:
            return
        new = self._layers(stamp, vals, rows, cols)
        gap = stamp - self.stamp if self.stamp is not None else None
        dur = self.interval()
        if (self.b is None or key != self.key or gap is None or gap <= 0
                or gap > max(0.0, min(4.0 * dur, self.fresh_s - dur))):
            self.reset()              # first frame, new shape or flip, or a gap too long to blend across
            self.a = self.b = new
        else:
            self.gaps.append(gap)
            self.a, self.b = self._now(stamp), new
            dx, dy = new.mark[0] - self.a.mark[0], new.mark[1] - self.a.mark[1]
            slide = self.a.hot and new.hot and math.hypot(dx, dy) <= MAX_SHIFT
            self.shift = (dx, dy) if slide else (0.0, 0.0)
            self.dur = self.interval()
        self.stamp, self.key = stamp, key

    def _k(self, now: float) -> float:
        if self.a is self.b or now - self.a.oldest > self.fresh_s:
            return 1.0
        k = (now - self.stamp) / self.dur
        return 1.0 if k >= 0.999 else max(0.0, k)

    def _now(self, now: float) -> _Layers:
        """The picture on screen at `now`, as layers, so the next blend starts exactly where this one is."""
        a, b, k = self.a, self.b, self._k(now)
        if k >= 1.0:
            return b
        dx, dy = self.shift
        s = self.sub
        warm = ((1.0 - k) * _shift(a.warm, k * dx * s, k * dy * s)          # the old warm layer, carried forward
                + k * _shift(b.warm, (k - 1.0) * dx * s, (k - 1.0) * dy * s))  # the new one, coming from behind
        return _Layers(a.med + (b.med - a.med) * k, a.still + (b.still - a.still) * k, warm, self._mark(k),
                       a.peak + (b.peak - a.peak) * k, b.hot, a.oldest)

    def _mark(self, k: float) -> tuple:
        a, b = self.a.mark, self.b.mark
        if math.hypot(b[0] - a[0], b[1] - a[1]) > MAX_SHIFT:
            return b                  # a different spot: jump to it
        return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)

    def view(self, now: float) -> Optional[View]:
        """The picture for `now`, or None if there is no frame or the newest is older than fresh_s."""
        if self.b is None or now - self.stamp > self.fresh_s:
            return None
        k = self._k(now)
        p = self._now(now)
        return View(p.med + p.still + p.warm, p.mark[0], p.mark[1], p.peak, p.hot, k)


_LUT = np.array([pc.heat_colour(i / 255.0) for i in range(256)], dtype=np.uint8)


def rgb(img: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """img (deg C) in the iron palette, lo black to hi white: rows x cols x 3 bytes."""
    idx = np.clip((img - lo) * (255.0 / max(1e-6, hi - lo)) + 0.5, 0, 255).astype(np.uint8)
    return _LUT[idx]
