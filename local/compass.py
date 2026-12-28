"""Compass heading from the rover's magnetometer, smoothed with the gyro and calibrated on the fly.

The firmware's fused yaw is unusable (integral term reset every call, fixed dt, wrong hard-coded magnetometer offsets:
docs/subsystems/sensors/README.md), so the heading is worked out here from the raw T:1002 mx/my/gz.

- Axes: the magnetometer shares the accelerometer's axes, x backwards, y right, z up (six-face check 2026-12-18,
  robot-spec.md). The rover's nose is -x, so the heading of the nose, clockwise from magnetic north, is
  atan2(-my, -mx) after the hard-iron centre is taken off.
- Hard iron: the centre of the circle mx/my trace as the rover turns. Fitted from the 2026-12-18 floor spins (motors
  running, on the charger cord): (-3.0..-4.4, -26.7..-28.6) uT in all five runs, field radius 19-23 uT
  (data/chassis-baseline-2026-12-18). The desk fit without motors was (-4.7, -24.8). MAG_CENTRE is the floor value.
- The magnetometer reads whole uT only, about 3 degrees a step at a 20 uT field, and jumps near steel. So the heading
  follows the gyro (gz, counter-clockwise positive) between readings and is pulled toward the magnetometer by MAG_PULL
  each reading.
- Calibration: whenever the recent readings cover most of a full circle (a spin does it), the circle is fitted again
  and, if it fits well, becomes the centre.
- 2026-12-28, after the driver plate and motor card went on: the parked centre is (-11.7, -14.9) uT. The running motors
  shift the reading along x: a counter-clockwise spin fitted (-7.1, -14.1), a clockwise one (-17.0, -14.9). A fit from
  one spin is therefore about 5 uT out for a parked rover (up to 18 deg); the midpoint of a spin each way is right.
  MAG_CENTRE below is the 2026-12-18 value and out of date for that build: the apps keep the centre they fitted.
Magnetic north, not true north. Indoors, wiring and steel bend the field, so it is a guide ⚠️ (absolute heading not
yet checked against a real compass).
"""
import math
from collections import deque
from typing import Iterable, Optional, Tuple

MAG_CENTRE = (-4.0, -28.0)   # uT, hard-iron centre from the 2026-12-18 floor spins
MAG_PULL = 0.1               # each reading moves the heading this fraction of the way to the magnetometer's
FIT_EVERY = 40               # try a new calibration after this many readings
FIT_KEEP = 400               # readings kept for it
FIT_BINS, FIT_COVER = 36, 30  # 10-degree bins round the circle, at least this many filled
FIT_R = (10.0, 40.0)         # a believable horizontal field, uT (19-23 on the floor here)
FIT_RES = 3.0                # median distance from the circle, uT (1.0-2.5 in the floor fits)


def wrap180(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def mag_heading(mx: float, my: float, centre: Tuple[float, float] = MAG_CENTRE) -> float:
    """Heading of the rover's nose, degrees clockwise from magnetic north, 0..360."""
    return math.degrees(math.atan2(-(my - centre[1]), -(mx - centre[0]))) % 360.0


def fit_circle(pts: Iterable[Tuple[float, float]]) -> Optional[Tuple[float, float, float, float]]:
    """Least-squares circle (cx, cy, r, median residual). Algebraic fit, 3x3 solve by Cramer's rule (no numpy)."""
    pts = list(pts)
    n = len(pts)
    if n < 3:
        return None
    sx = sy = sxx = syy = sxy = sz = szx = szy = 0.0
    for x, y in pts:
        z = x * x + y * y
        sx, sy, sxx, syy, sxy = sx + x, sy + y, sxx + x * x, syy + y * y, sxy + x * y
        sz, szx, szy = sz + z, szx + z * x, szy + z * y
    a = [[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, float(n)]]
    b = [-szx, -szy, -sz]

    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))

    d = det(a)
    if abs(d) < 1e-9:
        return None
    sol = []
    for k in range(3):
        m = [row[:] for row in a]
        for i in range(3):
            m[i][k] = b[i]
        sol.append(det(m) / d)
    cx, cy = -sol[0] / 2.0, -sol[1] / 2.0
    r2 = cx * cx + cy * cy - sol[2]
    if r2 <= 0:
        return None
    r = math.sqrt(r2)
    res = sorted(abs(math.hypot(x - cx, y - cy) - r) for x, y in pts)
    return cx, cy, r, res[len(res) // 2]


class Compass:
    def __init__(self, centre: Tuple[float, float] = MAG_CENTRE):
        self.centre = (float(centre[0]), float(centre[1]))
        self.heading: Optional[float] = None   # degrees clockwise from magnetic north
        self.at = 0.0                          # time of the last reading
        self.fits = 0                          # calibrations taken this session
        self._pts: deque = deque(maxlen=FIT_KEEP)
        self._new = 0

    def update(self, mx, my, gz, now: float) -> None:
        if not isinstance(mx, (int, float)) or not isinstance(my, (int, float)):
            return
        m = mag_heading(mx, my, self.centre)
        if self.heading is None or now - self.at > 2.0:
            self.heading = m
        else:
            if isinstance(gz, (int, float)):
                self.heading -= gz * min(0.5, now - self.at)      # counter-clockwise gz turns the heading down
            self.heading = (self.heading + MAG_PULL * wrap180(m - self.heading)) % 360.0
        self.at = now
        self._pts.append((float(mx), float(my)))
        self._new += 1
        if self._new >= FIT_EVERY:
            self._new = 0
            self._calibrate()

    def _calibrate(self) -> None:
        f = fit_circle(self._pts)
        if f is None:
            return
        cx, cy, r, res = f
        bins = {int((math.degrees(math.atan2(y - cy, x - cx)) % 360.0) // (360.0 / FIT_BINS)) for x, y in self._pts}
        if len(bins) >= FIT_COVER and FIT_R[0] <= r <= FIT_R[1] and res <= FIT_RES:
            self.centre = (round(cx, 1), round(cy, 1))
            self.fits += 1
            self._pts.clear()
