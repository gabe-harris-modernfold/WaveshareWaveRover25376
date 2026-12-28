"""Point clouds from the front ToF sensor (DFRobot SEN0628, VL53L7CX, 8 x 8 zones, 60 x 60 degrees).

What is here (spec: docs/project/tof-point-cloud-spec.md):
  ToFMount        where the sensor sits and how its readings are corrected
  frame_points    one frame -> up to 64 Points in base_link
  Stack           the middle of N frames a zone, with the spread (the rover parked)
  SpinCloud       a turn on the spot -> an all-round cloud: heading from the gyro, the loop closed on what the start and
                  the end both saw, the frames' age fitted from the frames taken standing still
  outline, openings, height_grid, obstacles, changed, warm      what is worked out from a cloud
  write_ply, write_pcd, read_ply                                files
  Scene, synth_frame, synth_spin                                made-up rooms, for the tests and the demo

Frames (REP-103): base_link has x ahead, y left, z up, its origin on the floor under the point the rover turns about
(taken as the chassis centre ⚠️ not measured). A heading is degrees counter-clockwise (to the left) of where the nose
pointed when the scan began, which is how the gyro's z axis counts.

A reading is the distance along the sensor's own axis, not along the zone's line of sight (rover 2026-12-23), so a
zone at az right of the axis and el above it reading a metres sits at (a, -a tan az, a tan el) in the sensor's frame.

Plain Python, standard library only: the Console, the CLI and the ROS node all use this file. Nothing here talks to
the rover. The sorting of zones into wall, floor, overhead, drop and the rover itself follows deck/perception.py
tof_zones (core cannot import the Deck's code; core/tests/test_tof_cloud.py checks the two agree).
"""
import bisect
import math
import random
import statistics
from dataclasses import dataclass, fields, replace
from typing import NamedTuple, Optional

NONE_MM = 4000            # the module's "no target" value
MIN_MM = 20               # readings under this are the rover's own body
OVER_M = 0.25             # a thing whose underside is higher than this is overhead (deck/perception.py TOF_OVER_M)
FLOOR_K = (0.8, 1.25)     # a floor zone reads between its nearest and furthest floor (TOF_FLOOR_K)
SPILL_M = 0.20            # a near return right beside a zone that sees the rover is the rover too (TOF_SPILL_M)
STILL_DPS = 3.0           # the gyro within this of its rest value: standing still
MOVE_DPS = 8.0            # ... and past this: turning
EDGE_DPS = 1.5            # ... and a turn begins and ends where the rate crosses this
GAP_S = 4.0               # turns the same way with pauses shorter than this are one scan (a step scan's stops)
KINDS = ("wall", "floor", "over", "drop", "self")
SOLID = ("wall", "over")  # kinds that are things standing round the rover, not the floor


# ------------------------------------------------------------------------------------------------ the mounting


@dataclass(frozen=True)
class ToFMount:
    """Where the ToF sits and how a reading is corrected. Defaults: the leaned hood on the rover since 2026-12-23."""
    pitch_deg: float = 13.0     # how far above level it looks. Measured 11.0 to 13.5 (walls, floor); 13.0 in use
    height_m: float = 0.100     # the chip above the floor (floor row, 2026-12-23)
    x0_m: float = 0.0615        # the chip ahead of the chassis centre: the CAD's figure (hood_sensors.tof_frame),
    #                             the model drawn from the drawing, not measured on the part ⚠️
    y0_m: float = 0.0           # ... and to its left
    flip: str = "hv"            # how the raw frame is turned so row 0 looks up and column 0 left
    fov_deg: float = 60.0       # across the 8 zones; even 7.5 degree steps assumed ⚠️ (ST's zone map not used)
    offset_mm: float = 11.7     # reading = scale x distance + offset (three walls, 2026-12-23)
    scale: float = 0.9996
    own_m: float = 0.10         # a return nearer than this ahead of the sensor is the rover itself
    lag_s: float = 0.15         # how old a frame is when the board stamps it ⚠️ a guess until a spin has fitted it

    @classmethod
    def load(cls, path) -> "ToFMount":
        """From a file of `name: value` lines (local/config/tof.yaml). Unknown names are an error: a misspelt one
        would otherwise be ignored and the default used without a word."""
        known = {f.name: f.type for f in fields(cls)}
        got = {}
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.split("#", 1)[0].strip()
                if not line:
                    continue
                name, sep, value = line.partition(":")
                name, value = name.strip(), value.strip().strip("\"'")
                if not sep or name not in known:
                    raise ValueError(f"{path}, line {n}: unknown setting {name!r}")
                got[name] = value if name == "flip" else float(value)
        return cls(**got)


def orient(vals, flip: str = "") -> Optional[list]:
    """An 8 x 8 frame turned to how the sensor sits: "t" swaps rows and columns, then "h" mirrors left-right and "v"
    top-bottom. None if it is not 64 numbers. (deck/perception.py orient.)"""
    if not isinstance(vals, (list, tuple)) or len(vals) != 64:
        return None
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return None
    rows = [list(vals[r * 8:r * 8 + 8]) for r in range(8)]
    if "t" in flip:
        rows = [list(col) for col in zip(*rows)]
    if "h" in flip:
        rows = [row[::-1] for row in rows]
    if "v" in flip:
        rows = rows[::-1]
    return [v for row in rows for v in row]


def unorient(vals, flip: str = "") -> list:
    """The raw frame that orient(.., flip) turns into vals."""
    rows = [list(vals[r * 8:r * 8 + 8]) for r in range(8)]
    if "v" in flip:
        rows = rows[::-1]
    if "h" in flip:
        rows = [row[::-1] for row in rows]
    if "t" in flip:
        rows = [list(col) for col in zip(*rows)]
    return [v for row in rows for v in row]


def zone_angles(row: int, col: int, fov: float = 60.0) -> tuple:
    """(degrees right of the axis, degrees above the axis) of a zone's middle in the turned frame."""
    step = fov / 8.0
    return (col - 3.5) * step, (3.5 - row) * step


# ------------------------------------------------------------------------------------------------ points


class Point(NamedTuple):
    x: float                    # metres ahead (of the turning centre; of where the nose pointed at the scan's start)
    y: float                    # metres to the left
    z: float                    # metres above the floor
    range: float                # the reading along the sensor's axis after the correction, mm
    row: int                    # the zone it came from, in the turned frame
    col: int
    w: float                    # how wide the patch is that the zone covers there, metres
    kind: str                   # "wall", "floor", "over" (overhead), "drop"
    t: Optional[float] = None   # board time of the frame, ms
    n: int = 1                  # readings combined (stack, step scan)
    sd: float = 0.0             # ... and their spread, mm
    temp: Optional[float] = None  # the thermal pixel looking the same way, deg C


def distance_m(mm: float, mount: ToFMount) -> float:
    """A raw reading as metres along the sensor's axis."""
    return (mm - mount.offset_mm) / mount.scale / 1000.0


def place(a: float, row: int, col: int, mount: ToFMount, heading_deg: float = 0.0) -> tuple:
    """(x, y, z) in base_link of a zone reading a metres, the rover turned heading_deg to the left of the scan's
    start. The sensor is placed first and the rover turned after: the sensor swings round the turning centre."""
    az, el = zone_angles(row, col, mount.fov_deg)
    p = math.radians(mount.pitch_deg)
    sx, sy, sz = a, -a * math.tan(math.radians(az)), a * math.tan(math.radians(el))
    x = mount.x0_m + sx * math.cos(p) - sz * math.sin(p)
    y = mount.y0_m + sy
    z = mount.height_m + sx * math.sin(p) + sz * math.cos(p)
    if heading_deg:
        h = math.radians(heading_deg)
        x, y = x * math.cos(h) - y * math.sin(h), x * math.sin(h) + y * math.cos(h)
    return x, y, z


def sort_zones(d: list, mount: ToFMount) -> list:
    """What each zone of a turned frame looks at: 64 of "wall", "floor", "over", "drop", "self", or None where it
    read nothing. The rules of deck/perception.py tof_zones, less its "nothing read where the floor must be" drop
    (a zone that read nothing gives no point)."""
    step, half, lean = mount.fov_deg / 8.0, mount.fov_deg / 2.0, mount.pitch_deg
    out, ahead, near_far = [], [], []
    for i, mm in enumerate(d):
        row = i // 8
        el = math.radians((3.5 - row) * step)
        x = mm / 1000.0 * math.cos(math.radians(lean) + el) / math.cos(el)     # straight ahead of the sensor
        hi = math.radians(half - row * step + lean)                            # the zone's top edge above level
        lo = hi - math.radians(step)
        near = mount.height_m / math.tan(-lo) if lo < -1e-9 else 0.0
        far = 0.0 if not near else mount.height_m / math.tan(-hi) if hi < -1e-9 else math.inf
        ahead.append(x)
        near_far.append((near, far))
        if not 0 < mm < NONE_MM:
            out.append(None)
        elif x < mount.own_m:
            out.append("self")
        elif not near:
            out.append("over" if mount.height_m + x * math.tan(lo) > OVER_M else "wall")
        elif x < FLOOR_K[0] * near:
            out.append("wall")
        elif x > FLOOR_K[1] * far:
            out.append("drop")
        else:
            out.append("floor")

    def same(i: int, j: int) -> bool:
        return abs(ahead[i] - ahead[j]) <= max(0.15, 0.15 * ahead[i])

    for i in range(55, -1, -1):                 # overhead with a wall right under it at that distance: the wall goes on up
        if out[i] == "over" and out[i + 8] == "wall" and same(i, i + 8):
            out[i] = "wall"
    for i in range(8, 64):                      # a floor zone reading past its floor under a wall: the wall's foot
        if out[i] == "drop" and any(out[j] == "wall" and same(i, j) for j in range(i % 8, i, 8)):
            out[i] = "floor"
    for i in [k for k, v in enumerate(out) if v == "self"]:     # near returns round a blocked zone: the rover too
        for j in (i - 9, i - 8, i - 7, i - 1, i + 1, i + 7, i + 8, i + 9):
            if 0 <= j < 64 and abs(j % 8 - i % 8) <= 1 and out[j] == "wall":
                reach = max(SPILL_M, FLOOR_K[0] * near_far[j][0]) if j // 8 == i // 8 else SPILL_M
                if ahead[j] < reach:
                    out[j] = "self"
    return out


def frame_points(frame, mount: ToFMount, t: Optional[float] = None, heading_deg: float = 0.0, oriented: bool = False,
                 temps=None, n=None, sd=None) -> list:
    """One frame as Points. frame: the 64 readings as the module sends them (or already turned: oriented=True).
    temps: the thermal frame turned the same way, deg C. n, sd: per zone, from a Stack. Zones that read nothing,
    under MIN_MM, or the rover itself give no point."""
    d = frame if oriented else orient(frame, mount.flip)
    if d is None or len(d) != 64:
        return []
    kinds = sort_zones(d, mount)
    patch = 2.0 * math.tan(math.radians(mount.fov_deg / 16.0))       # a zone's width per metre along the axis
    out = []
    for i, mm in enumerate(d):
        if kinds[i] in (None, "self") or not MIN_MM <= mm < NONE_MM:
            continue
        a = distance_m(mm, mount)
        if a <= 0:
            continue
        row, col = divmod(i, 8)
        x, y, z = place(a, row, col, mount, heading_deg)
        out.append(Point(x, y, z, a * 1000.0, row, col, a * patch, kinds[i], t, n[i] if n else 1, sd[i] if sd else 0.0,
                         temps[i] if temps else None))
    return out


def sensor_points(frame, mount: ToFMount, oriented: bool = False) -> list:
    """One frame in the sensor's own frame (tof_link: x out of the chip, y left, z up), for a ROS PointCloud2 whose
    place on the rover the URDF gives: (x, y, z, metres along the axis, zone 0..63) per zone that read something
    other than the rover itself. The mounting is used only to tell which zones see the rover and for the correction."""
    d = frame if oriented else orient(frame, mount.flip)
    if d is None or len(d) != 64:
        return []
    kinds = sort_zones(d, mount)
    out = []
    for i, mm in enumerate(d):
        if kinds[i] in (None, "self") or not MIN_MM <= mm < NONE_MM:
            continue
        a = distance_m(mm, mount)
        if a <= 0:
            continue
        az, el = zone_angles(i // 8, i % 8, mount.fov_deg)
        out.append((a, -a * math.tan(math.radians(az)), a * math.tan(math.radians(el)), a, i))
    return out


POINT_STEP = 20           # bytes a point in pack_points: x, y, z, range as float32, zone as uint8, three spare
POINT_FIELDS = (("x", 0, "f"), ("y", 4, "f"), ("z", 8, "f"), ("range", 12, "f"), ("zone", 16, "B"))


def pack_points(points: list) -> bytes:
    """sensor_points() as the little-endian data of a sensor_msgs/PointCloud2 (POINT_FIELDS, POINT_STEP)."""
    import struct
    return b"".join(struct.pack("<ffffB3x", *p) for p in points)


def misses(frame, mount: ToFMount, heading_deg: float = 0.0, oriented: bool = False) -> list:
    """Bearings (degrees left of the scan's start) in which a zone looking level or up read nothing: looked at, and
    nothing came back. That is an opening, a far or dark wall, or glass; it is not proof of free space."""
    d = frame if oriented else orient(frame, mount.flip)
    if d is None:
        return []
    step, half = mount.fov_deg / 8.0, mount.fov_deg / 2.0
    out = []
    for i, mm in enumerate(d):
        row, col = divmod(i, 8)
        if mm >= NONE_MM and half - (row + 1) * step + mount.pitch_deg >= -1e-9:
            out.append((heading_deg - (col - 3.5) * step, row))
    return out


# ------------------------------------------------------------------------------------------------ stack


class Stack:
    """The middle of the last `size` frames, zone by zone, for a parked rover. A zone counts if it read something in
    at least `share` of them; its spread is over those readings."""

    def __init__(self, mount: ToFMount, size: int = 16, share: float = 0.5):
        self.mount, self.size, self.share = mount, size, share
        self.frames: list = []
        self.t: Optional[float] = None

    def add(self, frame, t: Optional[float] = None, oriented: bool = False) -> bool:
        d = frame if oriented else orient(frame, self.mount.flip)
        if d is None or len(d) != 64:
            return False
        self.frames.append(list(d))
        del self.frames[:-self.size]
        self.t = t
        return True

    def __len__(self) -> int:
        return len(self.frames)

    @property
    def full(self) -> bool:
        return len(self.frames) >= self.size

    def middle(self) -> tuple:
        """(64 middle readings mm, NONE_MM where the zone seldom read; readings used per zone; their spread, mm)."""
        mid, n, sd = [], [], []
        for i in range(64):
            ok = [f[i] for f in self.frames if 0 < f[i] < NONE_MM]
            if not self.frames or len(ok) < self.share * len(self.frames):
                mid.append(NONE_MM)
                n.append(len(ok))
                sd.append(0.0)
                continue
            mid.append(statistics.median(ok))
            n.append(len(ok))
            sd.append(statistics.pstdev(ok) if len(ok) > 1 else 0.0)
        return mid, n, sd

    def points(self, temps=None, heading_deg: float = 0.0) -> list:
        mid, n, sd = self.middle()
        return frame_points(mid, self.mount, self.t, heading_deg, oriented=True, temps=temps, n=n, sd=sd)


# ------------------------------------------------------------------------------------------------ heading


def gyro_bias(imu_rows: list) -> float:
    """The gyro's rest value on z, deg/s: the middle of the samples that look still. 0 if it never rested."""
    gz = [r[9] for r in imu_rows if len(r) >= 10]
    still = [g for g in gz if abs(g) < STILL_DPS]
    return statistics.median(still) if len(still) >= 10 else 0.0


class Track:
    """Heading against board time from the ring's IMU rows ([t ms, r, p, y, ax, ay, az, gx, gy, gz, ...]): gz less its
    rest value, summed. Degrees to the left of the first sample."""

    def __init__(self, imu_rows: list, bias: Optional[float] = None):
        rows = sorted((r for r in imu_rows if len(r) >= 10), key=lambda r: r[0])
        self.bias = gyro_bias(rows) if bias is None else bias
        self.t = [float(r[0]) for r in rows]
        self.rate = [r[9] - self.bias for r in rows]
        self.h = [0.0] * len(rows)
        for i in range(1, len(rows)):
            self.h[i] = self.h[i - 1] + (self.rate[i] + self.rate[i - 1]) / 2.0 * (self.t[i] - self.t[i - 1]) / 1000.0

    def _at(self, vals: list, t: float) -> float:
        if not self.t:
            return 0.0
        i = bisect.bisect_right(self.t, t)
        if i <= 0:
            return vals[0]
        if i >= len(self.t):
            return vals[-1]
        t0, t1 = self.t[i - 1], self.t[i]
        k = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
        return vals[i - 1] + k * (vals[i] - vals[i - 1])

    def heading(self, t: float) -> float:
        return self._at(self.h, t)

    def rate_at(self, t: float) -> float:
        return self._at(self.rate, t)

    def still(self, t: float, back_s: float = 0.4) -> bool:
        """Standing still at t and for back_s before it (a frame is some of that old)."""
        lo = bisect.bisect_left(self.t, t - back_s * 1000.0)
        hi = bisect.bisect_right(self.t, t + 50.0)
        return hi > lo and all(abs(r) < STILL_DPS for r in self.rate[lo:hi])

    def turns(self) -> list:
        """The turns in the recording: (t start, t end, degrees turned, + to the left), in order. Stretches turning
        the same way with pauses under GAP_S between them are one turn. A turn runs from where the rate leaves rest
        to where it is back (EDGE_DPS), so the run-up and the run-down count."""
        out, run = [], None
        for i, r in enumerate(self.rate):
            if abs(r) < MOVE_DPS:
                continue
            way = 1 if r > 0 else -1
            if run and run[2] == way and self.t[i] - self.t[run[1]] <= GAP_S * 1000.0:
                run[1] = i
            else:
                if run:
                    out.append(run)
                run = [i, i, way]
        if run:
            out.append(run)
        turns = []
        for a, b, way in out:
            while a > 0 and self.rate[a - 1] * way >= EDGE_DPS:
                a -= 1
            while b + 1 < len(self.rate) and self.rate[b + 1] * way >= EDGE_DPS:
                b += 1
            if b > a:
                turns.append((self.t[a], self.t[b], self.h[b] - self.h[a]))
        return turns


# ------------------------------------------------------------------------------------------------ lining clouds up


def _profile(points: list) -> dict:
    """row -> (bearings, radii) of the solid points, sorted by bearing (degrees left, 0..360), seen from the origin."""
    rows: dict = {}
    for p in points:
        if p.kind in SOLID:
            rows.setdefault(p.row, []).append((math.degrees(math.atan2(p.y, p.x)) % 360.0, math.hypot(p.x, p.y)))
    out = {}
    for row, pts in rows.items():
        pts.sort()
        out[row] = ([b for b, _ in pts], [r for _, r in pts])
    return out


def _radius_at(prof: tuple, bearing: float, reach: float) -> Optional[float]:
    """The profile's radius at a bearing, between its two neighbours, if both are within `reach` degrees."""
    bs, rs = prof
    n = len(bs)
    if n < 2:
        return None
    i = bisect.bisect_left(bs, bearing) % n
    j = (i - 1) % n
    da, db = (bs[i] - bearing) % 360.0, (bearing - bs[j]) % 360.0
    if da > reach or db > reach:
        return None
    k = db / (da + db) if da + db > 1e-9 else 0.0
    return rs[j] + k * (rs[i] - rs[j])


class Offset(NamedTuple):
    deg: float          # turn b this far to the left and it lies on a
    cost: float         # the middle mismatch there, as a share of the range
    pairs: int          # points of b that had a neighbour in a
    sharp: float        # how much worse the fit is elsewhere (middle cost over the search less the best): near 0 says
    #                     the scene does not fix the bearing (a round room, an empty one)


def yaw_offset(a: list, b: list, span: float = 15.0, step: float = 0.5, reach: float = 6.0, least: int = 12) -> Optional[Offset]:
    """How far cloud b must be turned about the origin to lie on cloud a, both taken from the same spot. Row by row
    (a row looks at one height band) b's solid points are compared with a's radius at the same bearing; the turn with
    the smallest middle mismatch wins. None when the two share too little."""
    pa = _profile(a)
    pb = [(p.row, math.degrees(math.atan2(p.y, p.x)), math.hypot(p.x, p.y)) for p in b if p.kind in SOLID and p.row in pa]
    if len(pb) < least:
        return None

    def cost(deg: float):
        miss = []
        for row, bearing, r in pb:
            ra = _radius_at(pa[row], (bearing + deg) % 360.0, reach)
            if ra is not None and ra > 0 and r > 0:
                miss.append(abs(math.log(r / ra)))
        return (statistics.median(miss), len(miss)) if len(miss) >= least else None

    tried = []
    k = -span
    while k <= span + 1e-9:
        c = cost(k)
        if c:
            tried.append((c[0], k, c[1]))
        k += step
    if len(tried) < 5:
        return None
    best = min(tried)
    deg = best[1]
    lo, hi = cost(deg - step), cost(deg + step)
    if lo and hi and lo[0] + hi[0] - 2 * best[0] > 1e-12:           # the bottom of the curve through the three
        deg += step * 0.5 * (lo[0] - hi[0]) / (lo[0] + hi[0] - 2 * best[0])
    return Offset(deg, best[0], best[2], statistics.median(c for c, _, _ in tried) - best[0])


# ------------------------------------------------------------------------------------------------ spin


SHARP_MIN = 0.01          # a line-up whose fit is not at least this much better than elsewhere is not believed
CLOSE_WIN = 60.0          # the loop is closed on the frames of the first and the last this many degrees
CLOSE_MIN = 330.0         # ... of a turn at least this long


class SpinCloud:
    """An all-round cloud from a turn on the spot.

    tof_rows: [[t ms, [64 mm]], ...] and imu_rows as the board's rings give them (T:158), on one clock.
    which: which turn of the recording (see Track.turns); default the longest.
    lag_s: how old a frame is when stamped; None takes the mount's.
    fit: close the loop and fit the lag from the data where the scene allows it.
    still_only: use only frames taken standing still (a step scan), the middle of each stop's frames.

    After it is made: points; turn_deg as the gyro counted it; close_deg, how far the end had to be turned to lie on
    the start (None: no closing possible); scale applied to every heading; lag_s used and lag_fit (None: not fitted);
    frames [(t, heading, "still" or "moving")]; misses [(bearing, row)]."""

    def __init__(self, tof_rows: list, imu_rows: list, mount: ToFMount, which: Optional[int] = None,
                 lag_s: Optional[float] = None, fit: bool = True, still_only: bool = False, amg_rows: Optional[list] = None,
                 amg_flip: str = "v"):
        self.mount, self.still_only = mount, still_only
        self.track = Track(imu_rows)
        self.turns = self.track.turns()
        self.points, self.frames, self.misses = [], [], []
        self.turn_deg = self.rate_dps = 0.0
        self.close: Optional[Offset] = None
        self.close_deg: Optional[float] = None
        self.lag: Optional[Offset] = None
        self.lag_fit: Optional[float] = None
        self.scale, self.lag_s = 1.0, mount.lag_s if lag_s is None else lag_s
        self.note = ""
        if not self.turns:
            self.note = "the recording holds no turn"
            return
        self.which = max(range(len(self.turns)), key=lambda i: abs(self.turns[i][2])) if which is None else which
        self.t0, self.t1, self.turn_deg = self.turns[self.which]
        self._amg = sorted(((r[0], orient(r[2], amg_flip)) for r in (amg_rows or []) if len(r) >= 3), key=lambda r: r[0])
        pre = self.turns[self.which - 1][1] if self.which > 0 else -math.inf
        post = self.turns[self.which + 1][0] if self.which + 1 < len(self.turns) else math.inf
        lo, hi = max(self.t0 - 1500.0, (pre + self.t0) / 2.0), min(self.t1 + 1500.0, (post + self.t1) / 2.0)
        self._rows = [(float(r[0]), r[1]) for r in sorted(tof_rows, key=lambda r: r[0])
                      if lo <= r[0] <= hi and orient(r[1], mount.flip) is not None]
        moving = [abs(self.track.rate_at(t)) for t, _ in self._rows if abs(self.track.rate_at(t)) >= MOVE_DPS]
        self.rate_dps = statistics.median(moving) if moving else 0.0
        self._build()
        if fit:
            self._close()
            self._build()
            if not still_only and lag_s is None and self._fit_lag():
                self._build()
                self._close()                   # the still frames at each end moved against the rest: close it again
                self._build()

    # ---- placing frames
    def _heading(self, t: float) -> float:
        return (self.track.heading(t - self.lag_s * 1000.0) - self.track.heading(self.t0)) * self.scale

    def _temps(self, t: float) -> Optional[list]:
        if not self._amg:
            return None
        i = bisect.bisect_left([r[0] for r in self._amg], t)
        near = min(self._amg[max(0, i - 1):i + 1], key=lambda r: abs(r[0] - t))
        return near[1] if abs(near[0] - t) <= 400.0 else None

    def _frame(self, t: float, frame) -> tuple:
        h = self._heading(t)
        return h, frame_points(frame, self.mount, t, h, temps=self._temps(t))

    def _build(self) -> None:
        self.points, self.frames, self.misses = [], [], []
        self._sets = {"still": [], "moving": []}        # [(heading, points)]
        if self.still_only:
            return self._build_stops()
        for t, frame in self._rows:
            h, pts = self._frame(t, frame)
            state = "still" if self.track.still(t) else "moving"
            self.frames.append((t, h, state))
            self._sets[state].append((h, pts))
            self.points += pts
            self.misses += misses(frame, self.mount, h)

    def _build_stops(self) -> None:
        """A step scan: frames taken standing still, grouped by stop, each stop the middle of its frames."""
        stops: list = []
        for t, frame in self._rows:
            if not self.track.still(t):
                continue
            h = self._heading(t)
            if stops and abs(stops[-1][0] - h) <= 2.0:
                stops[-1][1].add(frame, t)
            else:
                stops.append((h, Stack(self.mount, size=64)))
                stops[-1][1].add(frame, t)
        for h, stack in stops:
            pts = stack.points(self._temps(stack.t), h)
            self.frames.append((stack.t, h, "still"))
            self._sets["still"].append((h, pts))
            self.points += pts
            self.misses += misses(stack.middle()[0], self.mount, h, oriented=True)

    # ---- the loop
    def _close(self) -> None:
        """What the first frames saw, the last frames see again one turn on: the bearing that lines the two up is how
        far the gyro's count is out, and every heading is scaled to take it out."""
        total = self.turn_deg * self.scale
        if abs(self.turn_deg) < CLOSE_MIN:
            self.note = f"a turn of {abs(self.turn_deg):.0f} degrees: too short to close the loop"
            return
        every = self._sets["still"] + self._sets["moving"]
        early = [p for h, pts in every if abs(h) <= CLOSE_WIN for p in pts]
        late = [p for h, pts in every if abs(h) >= abs(total) - CLOSE_WIN for p in pts]
        off = yaw_offset(early, late)
        if off is None or off.sharp < SHARP_MIN:
            self.note = "the start and the end share too little to close the loop"
            return
        self.close = off
        true_turn = total + off.deg
        self.scale = true_turn / self.turn_deg
        self.close_deg = true_turn - self.turn_deg      # in all, however many passes it took

    def _fit_lag(self) -> bool:
        """A frame taken standing still shows things where they are; one taken turning shows them late by its age
        times the turn rate. The turn that lays the moving frames on the still ones, over the turn rate, is the age."""
        still = self._sets["still"]
        if not still or self.rate_dps < MOVE_DPS:
            return False
        way = 1.0 if self.turn_deg > 0 else -1.0

        def near_still(h: float) -> bool:
            return any(abs((h - hs + 180.0) % 360.0 - 180.0) <= 50.0 for hs, _ in still)

        fast = [(h, pts) for (t, h, state), (_, pts) in zip([f for f in self.frames if f[2] == "moving"], self._sets["moving"])
                if abs(self.track.rate_at(t)) >= 0.7 * self.rate_dps and near_still(h)]
        off = yaw_offset([p for _, pts in still for p in pts], [p for _, pts in fast for p in pts])
        if off is None or off.sharp < SHARP_MIN:
            return False
        # The moving frames sit at heading(t - lag): turning them on by `deg` is a lag shorter by deg / rate.
        fitted = self.lag_s - off.deg / (way * self.rate_dps * self.scale)
        if not 0.0 <= fitted <= 0.6:
            self.note = f"the frame age fitted as {fitted * 1000:.0f} ms: not believed, {self.lag_s * 1000:.0f} ms kept"
            return False
        self.lag, self.lag_fit, self.lag_s = off, fitted, fitted
        return True

    def summary(self) -> dict:
        return {"points": len(self.points), "frames": len(self.frames),
                "still_frames": sum(1 for f in self.frames if f[2] == "still"),
                "turn_deg": round(self.turn_deg, 2), "rate_dps": round(self.rate_dps, 1),
                "seconds": round((self.t1 - self.t0) / 1000.0, 1) if self.turns else 0.0,
                "gyro_bias_dps": round(self.track.bias, 3),
                "close_deg": None if self.close_deg is None else round(self.close_deg, 2),
                "close_cost": None if self.close is None else round(self.close.cost, 4),
                "scale": round(self.scale, 5), "lag_s": round(self.lag_s, 3),
                "lag_fit_s": None if self.lag_fit is None else round(self.lag_fit, 3),
                "turns_in_recording": len(self.turns), "note": self.note}


# ------------------------------------------------------------------------------------------------ worked out from a cloud


def outline(points: list, looked: Optional[list] = None, bin_deg: float = 5.0) -> list:
    """The room as seen from above: for every bin_deg of bearing (left of the scan's start, from 0) the nearest solid
    thing's distance from the turning centre in metres, math.inf where the sensor looked and nothing came back
    (`looked`: SpinCloud.misses), None where it did not look."""
    n = int(round(360.0 / bin_deg))
    out: list = [None] * n
    for bearing, _ in looked or []:
        out[int((bearing % 360.0) / bin_deg) % n] = math.inf
    for p in points:
        if p.kind == "wall":
            k = int((math.degrees(math.atan2(p.y, p.x)) % 360.0) / bin_deg) % n
            r = math.hypot(p.x, p.y)
            out[k] = r if out[k] is None else min(out[k], r)
    return out


def openings(line: list, width: float = 0.23, far: float = 3.5) -> list:
    """Ways out of an outline: runs of bearings with nothing nearer than `far`, at least `width` metres across between
    the things either side. Each is (bearing of its middle, degrees across, metres across or None when it is open all
    round). Widest first. "Nothing came back" may also be a dark or far wall ⚠️."""
    n = len(line)
    step = 360.0 / n
    free = [v is not None and v >= far for v in line]
    if all(free):
        return [(0.0, 360.0, None)]
    first = free.index(False)
    out, run = [], 0
    for j in range(1, n + 1):
        i = (first + j) % n
        if free[i]:
            run += 1
            continue
        if run:
            posts = [v for v in (line[(i - run - 1) % n], line[i]) if v is not None and v < far]
            across = 2.0 * min(posts, default=far) * math.sin(math.radians(min(run * step, 180.0) / 2.0))
            if across >= width:
                out.append((((i - run / 2.0) * step) % 360.0, run * step, across))
        run = 0
    return sorted(out, key=lambda o: -o[2])


def height_grid(points: list, cell: float = 0.1) -> dict:
    """(ix, iy) -> (lowest z, highest z, points) per `cell` metres square of floor: what a costmap takes."""
    out: dict = {}
    for p in points:
        k = (math.floor(p.x / cell), math.floor(p.y / cell))
        lo, hi, n = out.get(k, (p.z, p.z, 0))
        out[k] = (min(lo, p.z), max(hi, p.z), n + 1)
    return out


def obstacles(points: list) -> list:
    """Things standing in a frame or stack cloud: groups of neighbouring zones on one surface. Each a dict with its
    nearest x, the middle y, width and the bottom and top z (metres, the zones' patches counted in) and how many zones.
    No finer than a zone. Nearest first."""
    at = {(p.row, p.col): p for p in points if p.kind in SOLID}
    seen, out = set(), []
    for key in sorted(at):
        if key in seen:
            continue
        group, todo = [], [key]
        seen.add(key)
        while todo:
            k = todo.pop()
            p = at[k]
            group.append(p)
            for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                q = at.get((k[0] + dr, k[1] + dc))
                if q and (k[0] + dr, k[1] + dc) not in seen and \
                        abs(q.range - p.range) <= max(250.0, 0.15 * min(q.range, p.range)):
                    seen.add((k[0] + dr, k[1] + dc))
                    todo.append((k[0] + dr, k[1] + dc))
        y0, y1 = min(p.y - p.w / 2 for p in group), max(p.y + p.w / 2 for p in group)
        out.append({"zones": len(group), "x": min(p.x for p in group), "y": (y0 + y1) / 2.0, "width": y1 - y0,
                    "z0": max(0.0, min(p.z - p.w / 2 for p in group)), "z1": max(p.z + p.w / 2 for p in group),
                    "kind": "over" if all(p.kind == "over" for p in group) else "wall"})
    return sorted(out, key=lambda o: o["x"])


def changed(before: list, after: list, cell: float = 0.2) -> tuple:
    """(points of `after` with nothing of `before` near them, points of `before` with nothing of `after`): what came
    and what went between two scans from one spot. "Near" is the same or a neighbouring cell of `cell` metres; set it
    no finer than the patch width at the ranges that matter."""
    def cells(points):
        return {(math.floor(p.x / cell), math.floor(p.y / cell), math.floor(p.z / cell)) for p in points if p.kind in SOLID}

    def lone(points, others):
        out = []
        for p in points:
            if p.kind not in SOLID:
                continue
            k = (math.floor(p.x / cell), math.floor(p.y / cell), math.floor(p.z / cell))
            if not any((k[0] + i, k[1] + j, k[2] + m) in others for i in (-1, 0, 1) for j in (-1, 0, 1) for m in (-1, 0, 1)):
                out.append(p)
        return out

    return lone(after, cells(before)), lone(before, cells(after))


def warm(points: list, delta_c: float = 2.5, max_c: float = 40.0) -> Optional[dict]:
    """The warm thing in a cloud that carries thermal pixels: points at least delta_c above the cloud's middle
    temperature (and no hotter than max_c: a mug or a lamp is not a person). Its range, bearing, width and how high it
    reaches. An idea from the spec, not tried on a person ⚠️; the thermal array's left-right is unchecked too."""
    temps = [p.temp for p in points if p.temp is not None]
    if len(temps) < 8:
        return None
    mid = statistics.median(temps)
    hot = [p for p in points if p.temp is not None and mid + delta_c <= p.temp <= max_c and p.kind in SOLID]
    if not hot:
        return None
    near = min(hot, key=lambda p: math.hypot(p.x, p.y))
    return {"points": len(hot), "range": math.hypot(near.x, near.y),
            "bearing": statistics.median(math.degrees(math.atan2(p.y, p.x)) for p in hot),
            "width": max(p.y + p.w / 2 for p in hot) - min(p.y - p.w / 2 for p in hot),
            "top": max(p.z + p.w / 2 for p in hot), "bottom": max(0.0, min(p.z - p.w / 2 for p in hot)),
            "temp": max(p.temp for p in hot), "over": max(p.temp for p in hot) - mid}


def _solve3(m: list, b: list) -> Optional[list]:
    a = [row[:] + [v] for row, v in zip(m, b)]
    for k in range(3):
        piv = max(range(k, 3), key=lambda r: abs(a[r][k]))
        if abs(a[piv][k]) < 1e-12:
            return None
        a[k], a[piv] = a[piv], a[k]
        for r in range(k + 1, 3):
            f = a[r][k] / a[k][k]
            a[r] = [x - f * y for x, y in zip(a[r], a[k])]
    x = [0.0, 0.0, 0.0]
    for k in (2, 1, 0):
        x[k] = (a[k][3] - sum(a[k][j] * x[j] for j in range(k + 1, 3))) / a[k][k]
    return x


def fit_flat(points: list, up: bool = False) -> Optional[dict]:
    """The flat surface through points, least squares: a wall ahead as x = a + b y + c z, or with up=True a floor as
    z = a + b x + c y. Returns the surface's distance at the origin's line ("at": a), how far it leans ("yaw_deg" and
    "lean_deg" for a wall, "pitch_deg" and "roll_deg" for a floor), the points' rms distance from it in metres, and
    how many points; "c" holds the three numbers of the fit. None for fewer than 4 points or points in one line."""
    if len(points) < 4:
        return None
    rows = [((1.0, p.x, p.y), p.z) if up else ((1.0, p.y, p.z), p.x) for p in points]
    m = [[sum(q[i] * q[j] for q, _ in rows) for j in range(3)] for i in range(3)]
    c = _solve3(m, [sum(q[i] * v for q, v in rows) for i in range(3)])
    if c is None:
        return None
    k = math.sqrt(1.0 + c[1] * c[1] + c[2] * c[2])
    rms = math.sqrt(sum((v - sum(a * b for a, b in zip(c, q))) ** 2 for q, v in rows) / len(rows)) / k
    out = {"at": c[0], "rms": rms, "points": len(rows), "c": tuple(c)}
    if up:
        out.update(pitch_deg=math.degrees(math.atan(c[1])), roll_deg=math.degrees(math.atan(c[2])))
    else:
        out.update(yaw_deg=math.degrees(math.atan(c[1])), lean_deg=math.degrees(math.atan(c[2])))
    return out


def wall_distance(fit: dict, mount: ToFMount) -> float:
    """How far a fit_flat wall is from the sensor, metres, at right angles to the wall (what a tape from the sensor's
    face to the wall measures)."""
    a, b, c = fit["c"]
    return (a + b * mount.y0_m + c * mount.height_m - mount.x0_m) / math.sqrt(1.0 + b * b + c * c)


def bounds(points: list) -> Optional[tuple]:
    """((x min, x max), (y min, y max), (z min, z max)) or None for no points."""
    if not points:
        return None
    return tuple((min(p[i] for p in points), max(p[i] for p in points)) for i in range(3))


# ------------------------------------------------------------------------------------------------ files


_FIELDS = ("x", "y", "z", "range", "row", "col", "w", "kind", "t", "n", "sd", "temp")
_NAN = float("nan")


def _row(p: Point) -> list:
    return [p.x, p.y, p.z, p.range, p.row, p.col, p.w, KINDS.index(p.kind), 0.0 if p.t is None else p.t, p.n, p.sd,
            _NAN if p.temp is None else p.temp]


def _text(v) -> str:
    return str(v) if isinstance(v, int) else "nan" if v != v else f"{v:.4f}"


def height_rgb(z: float, lo: float = 0.0, hi: float = 2.0) -> tuple:
    """A colour for a height: blue at the floor through green to red at `hi` metres."""
    k = 0.0 if hi <= lo else max(0.0, min(1.0, (z - lo) / (hi - lo)))
    stops = ((0.0, (48, 86, 214)), (0.25, (0, 168, 190)), (0.5, (60, 190, 70)), (0.75, (240, 190, 40)), (1.0, (226, 60, 50)))
    for (k0, c0), (k1, c1) in zip(stops, stops[1:]):
        if k <= k1:
            f = (k - k0) / (k1 - k0)
            return tuple(int(round(a + f * (b - a))) for a, b in zip(c0, c1))
    return stops[-1][1]


def write_ply(path, points: list, comments: tuple = ()) -> None:
    """ASCII PLY (MeshLab, CloudCompare): position, a colour by height, and the fields of a Point. kind is a number:
    0 wall, 1 floor, 2 overhead, 3 drop. t is the frame's board time in ms (0 if unknown); temp is nan without one."""
    head = ["ply", "format ascii 1.0", "comment WAVE ROVER ToF cloud (core/wave_rover/tof_cloud.py)",
            "comment metres, x ahead, y left, z up from the floor; kind 0 wall 1 floor 2 overhead 3 drop"]
    head += ["comment " + str(c).replace("\n", " ").encode("ascii", "replace").decode() for c in comments]
    head += [f"element vertex {len(points)}", "property float x", "property float y", "property float z",
             "property uchar red", "property uchar green", "property uchar blue", "property float range",
             "property uchar row", "property uchar col", "property float w", "property uchar kind", "property double t",
             "property ushort n", "property float sd", "property float temp", "end_header"]
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(head) + "\n")
        for p in points:
            r = _row(p)
            f.write(" ".join(_text(v) for v in r[:3] + list(height_rgb(p.z)) + r[3:]) + "\n")


def write_pcd(path, points: list) -> None:
    """ASCII PCD (PCL, ROS tools), the same fields without the colour."""
    names = ("x", "y", "z", "range", "row", "col", "w", "kind", "t", "n", "sd", "temp")
    kinds = "F F F F U U F U F U F F"
    sizes = "4 4 4 4 1 1 4 1 8 2 4 4"
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("# .PCD v0.7 - WAVE ROVER ToF cloud; metres, x ahead, y left, z up; kind 0 wall 1 floor 2 overhead 3 drop\n"
                f"VERSION 0.7\nFIELDS {' '.join(names)}\nSIZE {sizes}\nTYPE {kinds}\nCOUNT {' '.join('1' * len(names))}\n"
                f"WIDTH {len(points)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(points)}\nDATA ascii\n")
        for p in points:
            f.write(" ".join(_text(v) for v in _row(p)) + "\n")


def read_ply(path) -> list:
    """The Points of a PLY written by write_ply (or any ASCII PLY with x, y, z: the other fields then take defaults)."""
    names, count, out = [], 0, []
    with open(path, encoding="ascii", errors="replace") as f:
        if f.readline().strip() != "ply":
            raise ValueError(f"{path}: not a PLY file")
        for line in f:
            part = line.split()
            if part[:2] == ["format", "ascii"] or not part:
                continue
            if part[0] == "format":
                raise ValueError(f"{path}: only ASCII PLY is read")
            if part[:2] == ["element", "vertex"]:
                count = int(part[2])
            elif part[0] == "property" and len(part) == 3:
                names.append(part[2])
            elif part[0] == "end_header":
                break
        for _ in range(count):
            v = dict(zip(names, f.readline().split()))
            temp = float(v.get("temp", "nan"))
            kind = int(float(v.get("kind", 0)))
            out.append(Point(float(v["x"]), float(v["y"]), float(v["z"]), float(v.get("range", 0.0)), int(v.get("row", 0)),
                             int(v.get("col", 0)), float(v.get("w", 0.0)), KINDS[kind] if 0 <= kind < 4 else "wall",
                             float(v["t"]) if float(v.get("t", 0.0)) else None, int(v.get("n", 1)), float(v.get("sd", 0.0)),
                             None if temp != temp else temp))
    return out


# ------------------------------------------------------------------------------------------------ made-up rooms


class Box(NamedTuple):
    x0: float
    x1: float
    y0: float
    y1: float
    z0: float
    z1: float


@dataclass
class Scene:
    """A made-up room for tests and the demo: a floor, four walls round the origin (metres ahead, behind, to the left
    and to the right of it), doorways in them, boxes standing in it, or a round wall instead of the four."""
    ahead: float = 2.0
    behind: float = 1.5
    left: float = 1.8
    right: float = 1.2
    ceiling: float = 2.4
    doors: tuple = ()           # (wall, from, to): "ahead"/"behind" walls measured along y, "left"/"right" along x
    door_top: float = 2.0
    boxes: tuple = ()
    round_m: float = 0.0        # > 0: a round room of this radius instead of the four walls
    reach: float = 3.5

    def cast(self, o: tuple, d: tuple) -> Optional[float]:
        """How far along d (any length) from o the first surface is, in units of d; None if nothing within reach."""
        hits = []
        if d[2] < -1e-9:
            hits.append(-o[2] / d[2])
        if d[2] > 1e-9:
            hits.append((self.ceiling - o[2]) / d[2])
        if self.round_m > 0:
            a = d[0] * d[0] + d[1] * d[1]
            b = 2.0 * (o[0] * d[0] + o[1] * d[1])
            c = o[0] * o[0] + o[1] * o[1] - self.round_m ** 2
            disc = b * b - 4 * a * c
            if a > 1e-12 and disc >= 0:
                hits.append((-b + math.sqrt(disc)) / (2 * a))
        else:
            for wall, axis, at in (("ahead", 0, self.ahead), ("behind", 0, -self.behind), ("left", 1, self.left),
                                   ("right", 1, -self.right)):
                if abs(d[axis]) < 1e-9:
                    continue
                s = (at - o[axis]) / d[axis]
                if s <= 1e-9:
                    continue
                along, up = o[1 - axis] + s * d[1 - axis], o[2] + s * d[2]
                if not any(w == wall and a <= along <= b and up <= self.door_top for w, a, b in self.doors):
                    hits.append(s)
        for bx in self.boxes:
            lo, hi = 0.0, math.inf
            for axis, (a, b) in enumerate(((bx.x0, bx.x1), (bx.y0, bx.y1), (bx.z0, bx.z1))):
                if abs(d[axis]) < 1e-12:
                    if not a <= o[axis] <= b:
                        lo, hi = 1.0, 0.0
                    continue
                s0, s1 = sorted(((a - o[axis]) / d[axis], (b - o[axis]) / d[axis]))
                lo, hi = max(lo, s0), min(hi, s1)
            if lo <= hi and lo > 1e-9:
                hits.append(lo)
        hits = [s for s in hits if s > 1e-9]
        return min(hits) if hits else None


def synth_frame(scene: Scene, mount: ToFMount, heading_deg: float = 0.0, noise: float = 0.0, rng=None) -> list:
    """The frame the module would send (raw order) with the rover at the origin of `scene`, turned heading_deg to the
    left. Each zone reads where its middle ray lands (a real zone averages over its 7.5 degrees). noise: 1 sigma as a
    share of the range."""
    rng = rng or random
    p, h = math.radians(mount.pitch_deg), math.radians(heading_deg)
    ox, oy = mount.x0_m * math.cos(h) - mount.y0_m * math.sin(h), mount.x0_m * math.sin(h) + mount.y0_m * math.cos(h)
    out = []
    for i in range(64):
        az, el = zone_angles(i // 8, i % 8, mount.fov_deg)
        sy, sz = -math.tan(math.radians(az)), math.tan(math.radians(el))
        bx, bz = math.cos(p) - sz * math.sin(p), math.sin(p) + sz * math.cos(p)
        d = (bx * math.cos(h) - sy * math.sin(h), bx * math.sin(h) + sy * math.cos(h), bz)
        s = scene.cast((ox, oy, mount.height_m), d)          # d has 1 along the sensor's axis, so s is the reading
        if s is None or s > scene.reach:
            out.append(NONE_MM)
            continue
        mm = s * 1000.0 * (1.0 + (rng.gauss(0.0, noise) if noise else 0.0)) * mount.scale + mount.offset_mm
        out.append(int(round(max(1.0, min(NONE_MM - 1, mm)))))
    return unorient(out, mount.flip)


def synth_spin(scene: Scene, mount: ToFMount, turn_deg: float = 365.0, rate_dps: float = 40.0, lag_s: float = 0.15,
               still_s: float = 1.5, frame_ms: int = 200, imu_ms: int = 100, gyro_bias: float = 0.3,
               gyro_scale: float = 1.0, noise: float = 0.0, steps: int = 0, stop_s: float = 1.0, seed: int = 1) -> tuple:
    """(tof rows, imu rows) as the board's rings would hold them for a turn on the spot: standing still, turning
    turn_deg at rate_dps (negative turn_deg: to the right), standing still again. A frame stamped at t shows the
    scene as it was lag_s earlier. steps > 0: a step scan, the turn made in that many moves with stop_s between."""
    rng = random.Random(seed)
    way = 1.0 if turn_deg >= 0 else -1.0
    ramp = 0.3                                              # seconds to reach the turn rate
    moves = max(1, steps)
    each = abs(turn_deg) / moves
    run = max(each / rate_dps - ramp, 0.0) + 2 * ramp       # one move's duration (a trapezoid of rate)
    peak = each / (run - ramp)

    def rate(t: float) -> float:
        t -= still_s
        if t < 0:
            return 0.0
        k, at = divmod(t, run + (stop_s if steps else 0.0))
        if k >= moves or at >= run:
            return 0.0
        return way * peak * min(1.0, at / ramp, (run - at) / ramp)

    total = still_s + moves * run + (moves - 1) * (stop_s if steps else 0.0) + still_s
    dt, heading, t = 0.005, [0.0], 0.0
    while t < total + 1.0:
        heading.append(heading[-1] + rate(t + dt / 2) * dt)
        t += dt

    def heading_at(t: float) -> float:
        return heading[max(0, min(len(heading) - 1, int(round(t / dt))))]

    start = 100000
    imu = [[start + ms, 0.0, 0.0, 0.0, 0, 0, 1000, 0.0, 0.0,
            round(rate(ms / 1000.0) * gyro_scale + gyro_bias + rng.gauss(0.0, 0.05), 3), 0, 0, 0]
           for ms in range(0, int(total * 1000) + 1, imu_ms)]
    tof = [[start + ms, synth_frame(scene, mount, heading_at(ms / 1000.0 - lag_s), noise, rng)]
           for ms in range(60, int(total * 1000) + 1, frame_ms)]
    return tof, imu


DEMO_SCENE = Scene(ahead=2.2, behind=1.6, left=1.9, right=1.3, doors=(("right", 0.3, 1.1), ("behind", -0.4, 0.5)),
                   boxes=(Box(0.9, 1.3, 0.5, 1.0, 0.0, 0.45), Box(-1.2, -0.8, -1.0, -0.6, 0.0, 0.9)))


def with_mount(mount: ToFMount, **changes) -> ToFMount:
    return replace(mount, **changes)
