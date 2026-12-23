"""Perception for the Rover Deck's SCOPE page: the latest P1 sensor readings and what they add up to.

The project firmware reads the four P1 sensors in the background ({"T":152}) and each new reading rides once in the
next T:1001 (firmware/wave_rover/sensor_poll.h):
  tof  SEN0628 8x8 ToF       {"d":[64 mm, row-major, 4000 = no target]}
  amg  AMG8833 8x8 thermal   {"th":board C,"t":[64 C, row-major]}
  as   AS7341 spectral       {"g":gain step,"max":full scale,"F1".."F8","clr","nir","sat"}
  rad  C4001 24 GHz radar    presence mode {"mode":0,"pres":0|1}
                             speed mode    {"mode":1,"n":0|1,"range":m,"speed":m/s,"energy":raw}
No pygame here: the page draws from these functions and the tests call them directly.

Checked on the rover, 2026-12-23 (local/tof_cal.py, docs/subsystems/sensors/README.md): the ToF's turn (TOF_FLIP "hv"
draws a box on the rover's left at the left and the floor at the bottom), its lean and height with the leaned hood
(deck.json "tof_pitch_deg" 13.0 and "tof_height_m" 0.100 on the Deck), and what it takes for floor, a drop or the rover
itself, against recordings of an open floor, of a wall at three distances and of a real edge. Not checked on the rover ⚠️: left-right
of the thermal array (AMG_FLIP; deck.json "tof_flip" and "amg_flip" override both defaults) and the warm-body
thresholds, which are first guesses.
"""
import math
from typing import NamedTuple, Optional

KEYS = ("tof", "amg", "as", "rad")
STREAM_MS = {"tof": 200, "amg": 200, "as7341": 1000, "rad": 200}   # read intervals while the page is up
STREAM_OFF = {"tof": 0, "amg": 0, "as7341": 0, "rad": 0}
FRESH_S = {"tof": 1.5, "amg": 1.5, "as": 4.0, "rad": 1.5}          # a reading older than this is not shown
TOF_FOV = AMG_FOV = 60.0      # degrees across the 8 columns (both arrays: 60 x 60, docs/subsystems/sensors)
TOF_FLIP = "hv"               # the SEN0628's default turn (deck.json "tof_flip" overrides): it is mounted upside down
                              # on the hood (probe edge at the bottom, cad/wave_rover_cad/hood_sensors.py), a half
                              # turn, so its rows and its columns both come reversed (owner, 2026-12-20)
AMG_FLIP = "v"                # the AMG8833's default turn (deck.json "amg_flip" overrides): its pixel 1, the first
                              # value read, sits in the BOTTOM row of the Grid-EYE spec's pixel map (section 4-7), so
                              # row 0 is drawn at the bottom. Left-right is not checked on the rover ⚠️
RAD_FOV = 100.0               # SEN0610 horizontal beam
TOF_NONE_MM = 4000            # the module's "no target" value (seen on the unit)
TOF_MIN_MM = 20
TOF_HEIGHT_M = 0.096          # the VL53L7CX above the floor (deck.json "tof_height_m"): the hood model puts the board's
                              # probe edge 94.0 mm up and the chip 2.3 mm above it (cad/wave_rover_cad/params.py tof_z,
                              # tof_probe_b). Two frames off the rover agree: its bottom row read 0.196 and 0.200 m
                              # over a floor, which is 0.097 and 0.099 m of height (2026-12-20). With the leaned hood the
                              # floor row gives 0.096 m at a lean of 13.5 and 0.100 m at 13.0 (rover 2026-12-23)
TOF_PITCH_DEG = 0.0           # how far above level the ToF looks (deck.json "tof_pitch_deg"). 0 is a level hood. The hood
                              # on the rover since 2026-12-23 leans the board back (cad params sensors.tof_tilt 15;
                              # measured 11.0 to 13.5): the Deck's deck.json holds 13.0, with "tof_height_m" 0.100, and
                              # the floor rows and the drive view follow. Left at 0 with that hood, the open floor
                              # reads as a drop 0.17 m ahead. The demo's room is made for this default, not the setting
TOF_SAME_M = 0.25             # neighbouring zones this close are one surface; further apart than this
TOF_SAME_K = 0.15             # ... and this share of the nearer one, they are two things, one in front of the other
TOF_SELF_M = 0.10             # a return nearer than this is the rover itself ⚠️: the same zones read 0.02 to 0.09 m in
                              # two different rooms (2026-12-20), so it is the hood's window edge and the nose
TOF_SPILL_M = 0.20            # ... and so is a return nearer than this right beside one: a zone half blocked by the
                              # rover reads a mix of it and what is behind (0.10 to 0.17 m round the block, 2026-12-20;
                              # 0.10 to 0.25 m beside the nose zone in 5 to 38 % of frames, 2026-12-23). The zone to
                              # its left or right, looking at the floor, is the rover up to where its floor begins
TOF_OVER_M = 0.25             # a thing whose underside is higher than this is overhead ⚠️ a guess at what the rover
                              # passes under (hood knee 123 mm, cad params): drawn hollow, never counted as in the way
TOF_FLOOR_K = (0.8, 1.25)     # a zone that looks at the floor reads between its nearest and furthest floor; nearer
                              # than 0.8 of the nearest is a thing standing on it, past 1.25 of the furthest a drop ⚠️
TOF_FLOOR_SURE_M = 0.45       # a zone whose floor begins nearer than this always reads it, so one that reads nothing
                              # has no floor: a drop (deck.json "tof_floor_sure_m"; 0 switches the rule off). Rover
                              # 2026-12-23, leaned hood: the bottom row (floor from 0.33 m) read in 446 of 446 frames
                              # on an open floor and before three walls (middle of three), and in 0 to 13 % of frames
                              # past a real edge 0.2 m ahead. The row above (floor from 0.60 m) reads the floor in
                              # 1 % of frames, so the rule stops short of it. ⚠️ One floor only: a dark or shiny
                              # floor may read nothing too, and would then show as a drop. ⚠️ This hood and lean
                              # only: frames off the earlier hood (2026-12-20, test_person_track.py) have such zones
                              # reading nothing in an open room when sorted as a level sensor's, so human_trials.py,
                              # which sorts that way, leaves the rule off
TOF_TWICE_S = 0.5             # ... and where single frames are sorted (the tracking creep, the scan spin) the zone has
                              # to read nothing in two frames running, no further apart than this: on a floor one
                              # reading in 600 is missing (6 of 3648, bottom row), never two running; Steady takes
                              # the middle of three instead
TOF_MEDIAN = 3                # the views take the middle one of this many readings a zone (5 a second, so a
                              # change shows 0.2 to 0.4 s after it happens): one stray reading changes nothing
TOF_HOLD_S = 0.6              # ... and what a zone showed stays this long after the zone stops reading it, unless
                              # something nearer the driver's worry takes its place (a wall, then a drop, then the rest)
TOF_TURN_DPS = 20.0           # turning faster than this the picture changes anyway: readings are taken as they come
TOF_EASE_S = (0.12, 0.35)     # what is drawn closes on what is read with these time constants: coming nearer, going away
TOF_FADE_S = 0.25             # a thing rises into the picture, and sinks out of it, over this long
TOF_SAY_M = 0.02              # a printed distance changes only once it is this far out; a zone's own distance once
TOF_SAME_PART = 0.02          # ... it is this far out or this share of itself, whichever is more (the rest is jitter:
                              # a matt wall reads within 0.7 to 0.85 % of its range, 1 sigma, rover 2026-12-23)
TOF_FLOOR_PART = 0.10         # ... and a floor zone this share: the floor is seen at a shallow angle and reads within
                              # 3.6 % (11 to 19 mm at 0.39 m, 1 sigma, same day), so 2 % was under one sigma of it
PATH_HALF_M = 0.115           # half the path the rover sweeps: 0.170 m over the tyres (track 0.1267 + tyre 0.0433,
                              # robot-spec) and 30 mm to spare each side
VIEW_CAM = (0.35, 0.45, 35.0)  # the ToF DEPTH view's camera: metres behind the ToF, metres up, degrees looking down
PLAN_NEAR_M, PLAN_FAR_M = 2.0, 4.0   # the top-down plan shows this far ahead: the near view once a wall is close
SCAN_DPS = 40.0               # the scan spin's turn rate: the ToF reads 5 times a second, so 8 degrees between frames
SCAN_TURN = 365.0             # ... and how far it turns before it stops by itself, degrees
SCAN_BIN = 5.0                # the scan keeps the nearest thing in each 5 degrees of bearing
SCAN_OPEN_M = 3.9             # an opening: nothing in the way as far as the ToF sees (4 m at best; a dark or far wall
                              # that sends nothing back looks the same ⚠️)
SCAN_LAG_S = 0.15             # a ToF frame is about this old when it arrives ⚠️ a guess: its bearing is put back by it
SCAN_KEEP_M = 0.5             # the scan's map is dropped once the rover has driven about this far from where it spun
HOT_DELTA_C = 2.5             # a pixel this far above the scene's median is a hot spot ⚠️ first guess
HUMAN_MAX_C = 40.0            # ... and a person if it is no hotter than this (a mug or a lamp reads hotter) ⚠️
STILL_MS = 0.05               # radar speeds below this are "still", m/s
# AS7341 channels: (reply key, label, display colour). F1..F8 are 415..680 nm.
CHANNELS = (("F1", "415", (118, 0, 237)), ("F2", "445", (0, 40, 255)), ("F3", "480", (0, 213, 255)),
            ("F4", "515", (31, 255, 0)), ("F5", "555", (179, 255, 0)), ("F6", "590", (255, 223, 0)),
            ("F7", "630", (255, 79, 0)), ("F8", "680", (220, 0, 0)), ("clr", "CLR", (246, 240, 222)),
            ("nir", "NIR", (150, 60, 60)))
HEAT_STOPS = ((0.0, (8, 6, 30)), (0.25, (90, 20, 130)), (0.5, (215, 50, 60)), (0.75, (250, 150, 20)),
              (0.92, (252, 225, 90)), (1.0, (255, 255, 235)))   # iron palette, cold to hot
LEVELS = ("NO CONTACT", "CONTACT", "TRACKING", "HUMAN LOCK")   # by how many sensors agree, 0..3


def c_to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def grid64(vals) -> Optional[list]:
    """The 64 numbers of an 8x8 frame, or None if it is not one."""
    if not isinstance(vals, list) or len(vals) != 64:
        return None
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return None
    return vals


def orient(vals, flip: str = "") -> Optional[list]:
    """An 8x8 frame turned to how the sensor sits: "t" swaps rows and columns, then "h" mirrors left-right and
    "v" top-bottom. Row 0 is drawn at the top, column 0 at the left."""
    g = grid64(vals)
    if g is None:
        return None
    rows = [g[r * 8:r * 8 + 8] for r in range(8)]
    if "t" in flip:
        rows = [list(col) for col in zip(*rows)]
    if "h" in flip:
        rows = [row[::-1] for row in rows]
    if "v" in flip:
        rows = rows[::-1]
    return [v for row in rows for v in row]


def bearing_of(col: float, fov: float) -> float:
    """Degrees right of the nose (left is negative) for a column position 0..7 (fractions allowed)."""
    return ((col + 0.5) / 8.0 - 0.5) * fov


def tof_ok(mm) -> bool:
    return TOF_MIN_MM <= mm < TOF_NONE_MM


def tof_seen(mm) -> bool:
    """The zone read something, the rover's own body included. The zone on the nose reads 3 to 49 mm, half of the
    time under TOF_MIN_MM (rover 2026-12-23): not a range to trust, but not "nothing there" either."""
    return 0 < mm < TOF_NONE_MM


class Zone(NamedTuple):
    """One ToF zone's return, placed around the rover. Metres; x ahead of the ToF, y to the right, z up from the floor."""
    kind: str       # "wall" in the way, "over" overhead, "floor", "drop" (the floor is missing), "self" (the rover)
    x: float        # how far ahead it is
    y0: float       # its left and right edges there
    y1: float
    z0: float       # its bottom and top there
    z1: float
    near: float     # where the zone's view meets the floor, nearest and furthest (0, 0: it looks level or up;
    far: float      # math.inf: it reaches the horizon)


def row_ahead(i: int, pitch: float = None) -> float:
    """Straight-ahead metres per metre the sensor reads, for zone i's row. The module reports how far a return is along
    its own axis, so a board leaning up by `pitch` degrees reads a return at elevation e (off the axis) as
    cos(e) / cos(pitch + e) of how far ahead it is; level, that is 1. Checked on the rover 2026-12-23: a wall at 0.8 m
    fits flat to 10.7 mm rms read this way, 32.5 mm read along the line of sight (local/tof_cal.py)."""
    p = TOF_PITCH_DEG if pitch is None else pitch
    e = math.radians(((3.5 - i // 8) * TOF_FOV / 8.0))
    return math.cos(math.radians(p) + e) / math.cos(e)


def zone_at(i: int, kind: str, x: float, height: float = TOF_HEIGHT_M, pitch: float = None) -> Zone:
    """Zone i of the oriented frame (row 0 looks up, column 0 left) with a return x metres straight ahead, the sensor
    leaning up by `pitch` degrees (the default is TOF_PITCH_DEG)."""
    step = math.radians(TOF_FOV / 8.0)
    half = math.radians(TOF_FOV / 2.0)
    lean = math.radians(TOF_PITCH_DEG if pitch is None else pitch)
    a0 = -half + (i % 8) * step                       # the zone's left edge, radians right of the nose
    hi = half - (i // 8) * step + lean                # its top edge, radians above level
    lo = hi - step
    near = height / math.tan(-lo) if lo < -1e-9 and height > 0 else 0.0
    far = 0.0 if not near else height / math.tan(-hi) if hi < -1e-9 else math.inf
    return Zone(kind, x, x * math.tan(a0), x * math.tan(a0 + step), max(0.0, height + x * math.tan(lo)),
                height + x * math.tan(hi), near, far)


def tof_zones(d, height: float = TOF_HEIGHT_M, own: float = TOF_SELF_M, pitch: float = None,
              sure: float = None, before=None) -> Optional[list]:
    """The 8x8 ToF frame (after orient(): row 0 looks up, column 0 left) as 64 Zones, None where a zone saw nothing
    (and was not bound to see the floor).

    Each zone is 7.5 degrees square. The reading is the distance along the sensor's axis (the VL53L7CX
    reports it that way, not along the line of sight; checked on the rover 2026-12-23, see row_ahead), which row_ahead turns into how far ahead it is when the sensor leans up (`pitch`, default TOF_PITCH_DEG).
    What a return is follows from where the zone looks:
      nearer than `own`                the rover itself, readings under TOF_MIN_MM included (and right beside one, a
                                       return under TOF_SPILL_M, or nearer than the floor in the zone left or right)
      a zone looking level or up       a wall, or overhead if all of it is above TOF_OVER_M and nothing stands under it
      a zone looking down at the floor floor if the reading is where the floor should be, a wall if it is nearer
                                       (something stands on the floor), a drop if it is further (no floor there),
                                       unless a wall stands above it at that distance: then it reads the wall's foot
      ... and reads nothing            a drop too, if its floor begins within `sure` metres (default
                                       TOF_FLOOR_SURE_M): that near, the floor always gives a return. Its x is the
                                       sensor's reach: nothing was read, so the hole is at least that deep. With
                                       `before` (the frame before this one) it has to have read nothing there too
    The row at the horizon cannot tell a low thing from the floor behind it: that is the sensor, not this code."""
    if d is None:
        return None
    out = []
    for i, mm in enumerate(d):
        if not tof_seen(mm):
            out.append(None)
            continue
        z = zone_at(i, "", mm / 1000.0 * row_ahead(i, pitch), height, pitch)
        if z.x < own:
            kind = "self"
        elif not z.near:                              # looking level or up (z0 is its underside there)
            kind = "over" if z.z0 > TOF_OVER_M else "wall"
        elif z.x < TOF_FLOOR_K[0] * z.near:
            kind = "wall"
        elif z.x > TOF_FLOOR_K[1] * z.far:
            kind = "drop"
        else:
            kind = "floor"
        out.append(z._replace(kind=kind))
    for i in range(55, -1, -1):                       # bottom row upward: overhead with a wall right under it at the
        z, under = out[i], out[i + 8]                 # same distance is that wall carrying on up
        if z and under and z.kind == "over" and under.kind == "wall" and abs(z.x - under.x) <= max(0.15, 0.15 * z.x):
            out[i] = z._replace(kind="wall")
    for i in range(8, 64):                            # a floor zone that reads past its floor, with a wall above it at
        z = out[i]                                    # that distance, reads the wall's foot: there is no hole
        if z and z.kind == "drop" and any(
                out[j] and out[j].kind == "wall" and abs(out[j].x - z.x) <= max(0.15, 0.15 * z.x)
                for j in range(i % 8, i, 8)):
            out[i] = z._replace(kind="floor")         # not "wall": a mix of floor and wall, it reads up to 0.04 m
                                                      # short of the wall the zones above give (rover, 2026-12-23)
    sure = TOF_FLOOR_SURE_M if sure is None else sure
    for i in range(64 if sure > 0 else 0):            # nothing read where the floor is near enough to always read:
        if out[i] is None and not (before and tof_seen(before[i])):   # ... the floor is missing (a table's edge)
            z = zone_at(i, "drop", TOF_NONE_MM / 1000.0 * row_ahead(i, pitch), height, pitch)
            if 0.0 < z.near <= sure:
                out[i] = z
    own_at = [i for i, z in enumerate(out) if z and z.kind == "self"]
    for i in own_at:                                  # zones round a blocked one, reading close: the rover too
        for j in (i - 9, i - 8, i - 7, i - 1, i + 1, i + 7, i + 8, i + 9):
            z = out[j] if 0 <= j < 64 and abs(j % 8 - i % 8) <= 1 else None
            # The zone to its left or right, if it looks at the floor, reads a mix of the rover and the floor: anything
            # up to where its floor begins (seen: 0.10 to 0.25 m with the floor at 0.42 m). The zones above do not.
            reach = max(TOF_SPILL_M, TOF_FLOOR_K[0] * z.near) if z and j // 8 == i // 8 else TOF_SPILL_M
            if z and z.kind == "wall" and z.x < reach:
                out[j] = z._replace(kind="self")
    return out


def tof_nearest(zones, kinds: tuple = ("wall",)) -> Optional[list]:
    """The nearest Zone of these kinds in each of the 8 columns, None where the column has none."""
    if zones is None:
        return None
    return [min((z for z in zones[c::8] if z and z.kind in kinds), key=lambda z: z.x, default=None) for c in range(8)]


def tof_columns(d, rows=(0, 8)) -> Optional[list]:
    """Nearest solid thing in each of the 8 columns of an oriented frame, as the sensor read it (metres), None where
    the column sees none. The floor, drops and the rover itself are not things (tof_zones), so a person is not hidden
    behind the floor in front of them. rows = (first, end) narrows the rows looked at."""
    zones = tof_zones(d)
    if zones is None:
        return None
    out = []
    for col in range(8):
        near = [d[r * 8 + col] for r in range(rows[0], rows[1])
                if zones[r * 8 + col] is not None and zones[r * 8 + col].kind in ("wall", "over")]
        out.append(min(near) / 1000.0 if near else None)
    return out


def tof_ranges(zones) -> Optional[list]:
    """How far the nearest solid thing is in each of the 8 columns, metres from the ToF, None where the column sees
    none. The floor, drops and the rover itself are not things."""
    near = tof_nearest(zones, ("wall", "over"))
    return near and [None if z is None else math.hypot(z.x, (z.y0 + z.y1) / 2.0) for z in near]


def tof_ahead(zones, half: float = PATH_HALF_M) -> tuple:
    """What stops the rover if it drives straight on: (metres ahead of the ToF, "wall" or "drop"), or (None, "") when
    its path is open as far as the ToF sees. A drop counts from where its floor should have begun."""
    best = (None, "")
    for z in zones or ():
        if z is None or z.kind not in ("wall", "drop"):
            continue
        at = z.x if z.kind == "wall" else z.near
        if z.y0 * at / z.x <= half and z.y1 * at / z.x >= -half and (best[0] is None or at < best[0]):
            best = (at, z.kind)
    return best


def depth_shade(mm) -> float:
    """How bright the ToF DEPTH card draws a reading, 0 (black) to 1 (white): white at the lens, black at the sensor's
    reach (TOF_NONE_MM) and for a zone that read nothing. The square root gives the near distances, the ones that
    matter when driving, most of the greys: 0.25 m is 0.75, 1 m is 0.5, 2.25 m is 0.25."""
    return 1.0 - math.sqrt(mm / TOF_NONE_MM) if tof_ok(mm) else 0.0


def ease(shown: Optional[float], goal: float, dt: float, tau=TOF_EASE_S) -> float:
    """`shown` moved toward `goal` over dt seconds: an exponential glide, quicker when the goal is the nearer one.
    tau = (seconds when coming nearer, seconds when going away), or one number for both."""
    if shown is None:
        return goal
    fast, slow = tau if isinstance(tau, tuple) else (tau, tau)
    out = goal + (shown - goal) * math.exp(-max(0.0, dt) / (fast if goal < shown else slow))
    return goal if abs(out - goal) < 0.002 else out


TOF_RANK = {"wall": 3, "drop": 2, "floor": 1, "over": 1}     # what the driver has to know about first


class Calm(NamedTuple):
    """The ToF frame as the views draw it at one moment (Steady.view)."""
    zones: list             # the 64 steadied Zones (None where a zone sees nothing): what is there
    drawn: list             # (Zone, 0..1) for everything in the picture: a Zone on its way in, out or along
    walls: list             # per column, (metres to the nearest wall as drawn, 0..1 how much of a wall is there)
    ahead: Optional[float]  # where the rover's path ends as drawn, metres; None once it is open as far as the ToF sees
    what: str               # ... and what ends it: "wall", "drop", or "" when the path is open
    said: Optional[float]   # ... and the distance to print; None when the path is open


class Steady:
    """The ToF frames made calm enough to drive by. As they come, five a second, each zone's reading jitters, and a
    zone at the edge of something flips between floor, wall and nothing, so a picture drawn straight from them
    flashes. This keeps two things apart:
      what is there   each zone's middle reading of the last TOF_MEDIAN, sorted by tof_zones, and then held: a zone
                      takes up a wall at once, a drop unless it holds a wall, and gives either up only after
                      TOF_HOLD_S without it. While the rover turns the readings are taken as they come.
      what is drawn   every frame of the screen moves a little toward what is there (ease), and a thing rises into
                      the picture or sinks out of it over TOF_FADE_S. Nothing jumps.
    The price is time ⚠️: a wall shows 0.2 to 0.4 s after the sensor first sees it (0.2 s more than unsteadied), and one
    that has gone stays TOF_HOLD_S longer. Distances coming nearer are followed faster than ones going away."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.stamp = None
        self.past: list = []                 # the last TOF_MEDIAN frames, oldest first
        self.zones: Optional[list] = None
        self.since = [0.0] * 64              # when each zone last read what it is showing
        self.height = TOF_HEIGHT_M
        self.pitch = TOF_PITCH_DEG
        self.shown: dict = {}                # (zone, kind) -> [0..1 how far it is in the picture, metres as drawn]
        self.cols: list = [[None, 0.0] for _ in range(8)]   # per column: [metres as drawn, 0..1]
        self.end: Optional[float] = None     # the path's end as drawn
        self.said: Optional[float] = None
        self.at: Optional[float] = None      # when view() last ran
        self.fed = 0.0                       # ... and when push() last took a frame

    def push(self, stamp, d, now: float, height: float = TOF_HEIGHT_M, own: float = TOF_SELF_M,
             turning: bool = False, pitch: float = None, sure: float = None) -> None:
        """Take in the newest oriented frame (each stamp once). None empties it: the sensor has gone quiet."""
        if d is None:
            self.reset()
            return
        if stamp == self.stamp and self.zones is not None:
            return
        if now - self.fed > 1.0:             # the page was away: what it knew is old
            self.reset()
        self.stamp, self.height, self.fed = stamp, height, now
        self.pitch = TOF_PITCH_DEG if pitch is None else pitch
        self.past = ([] if turning else self.past[-(TOF_MEDIAN - 1):]) + [list(d)]
        mid = []
        for i in range(64):
            ok = sorted(f[i] for f in self.past if tof_seen(f[i]))
            mid.append(ok[(len(ok) - 1) // 2] if 2 * len(ok) > len(self.past) else TOF_NONE_MM)
        new = tof_zones(mid, height, own, self.pitch, sure)
        if self.zones is None or turning:
            self.zones, self.since = new, [now] * 64
            return
        for i, z in enumerate(new):
            was = self.zones[i]
            kind, held = z.kind if z else "", was.kind if was else ""
            if kind == held:                             # the same thing: follow it once it has really moved
                self.since[i] = now
                part = TOF_FLOOR_PART if kind == "floor" else TOF_SAME_PART
                if z and abs(z.x - was.x) > max(TOF_SAY_M, part * was.x):
                    self.zones[i] = z
            elif TOF_RANK.get(kind, 0) >= TOF_RANK.get(held, 0) or now - self.since[i] >= TOF_HOLD_S:
                self.zones[i], self.since[i] = z, now

    def view(self, now: float) -> Optional[Calm]:
        """What to draw at `now`: call it once a screen frame. None until a frame has come."""
        if self.zones is None:
            return None
        dt = 0.0 if self.at is None else min(0.25, max(0.0, now - self.at))
        self.at = now
        fade = dt / TOF_FADE_S
        want = {(i, z.kind): z.x for i, z in enumerate(self.zones) if z and z.kind != "self"}
        for key, x in want.items():
            cur = self.shown.get(key)
            if cur is None:                              # new: it starts flat, where it was read
                self.shown[key] = [0.0, x]
            else:
                cur[0], cur[1] = min(1.0, cur[0] + fade), ease(cur[1], x, dt)
        for key in [k for k in self.shown if k not in want]:
            self.shown[key][0] -= fade
            if self.shown[key][0] <= 0.0:
                del self.shown[key]
        drawn = [(zone_at(i, kind, x, self.height, self.pitch), lv) for (i, kind), (lv, x) in self.shown.items()]
        reach = TOF_NONE_MM / 1000.0
        for c, z in enumerate(tof_nearest(self.zones)):
            col = self.cols[c]
            col[0] = ease(col[0], z.x if z else reach, dt)
            col[1] = min(1.0, col[1] + fade) if z else max(0.0, col[1] - fade)
        ahead, what = tof_ahead(self.zones)
        self.end = ease(self.end, reach if ahead is None else ahead, dt)
        if ahead is None:
            self.said = None
        elif self.said is None or abs(ahead - self.said) > TOF_SAY_M:
            self.said = ahead
        return Calm(list(self.zones), drawn, [tuple(c) for c in self.cols],
                    self.end if self.end < reach - 0.05 else None, what, self.said)


class Scan:
    """What a scan spin has seen all round: the nearest thing in the way in each SCAN_BIN degrees of bearing, clockwise
    from where the nose pointed when the spin began. A rough map: it is drawn from the ToF's own position, which
    swings round a 0.1 m circle as the rover turns, and nothing in it is measured against a real room ⚠️."""

    def __init__(self):
        self.bins: list = [None] * int(360 / SCAN_BIN)   # metres; TOF_NONE_MM / 1000 = nothing seen that way; None = not looked
        self.turned = 0.0                                # how far the spin has gone, degrees

    def add(self, zones, heading: float) -> None:
        """One ToF frame, taken with the nose `heading` degrees clockwise of where the spin began."""
        if zones is None:
            return
        step = TOF_FOV / 8.0
        for c in range(8):
            reach = TOF_NONE_MM / 1000.0
            for z in zones[c::8]:                        # walls and drops stop the rover; overhead and floor do not
                if z and z.kind in ("wall", "drop"):
                    x = z.x if z.kind == "wall" else z.near
                    reach = min(reach, math.hypot(x, x * (z.y0 + z.y1) / (2.0 * z.x)))
            lo = heading + (c - 4) * step
            i = math.ceil((lo - SCAN_BIN / 2) / SCAN_BIN - 1e-9)
            while i * SCAN_BIN + SCAN_BIN / 2 < lo + step:        # every bin whose middle this column covers
                k = i % len(self.bins)
                self.bins[k] = reach if self.bins[k] is None else min(self.bins[k], reach)
                i += 1

    def openings(self, width: float = 2 * PATH_HALF_M) -> list:
        """The ways out: runs of bearings with nothing in the way within SCAN_OPEN_M, wide enough for the rover.
        Each is (bearing of its middle, clockwise from the start; degrees across; metres across between the things
        either side, or None when it is open all round). Widest first."""
        n = len(self.bins)
        free = [b is not None and b >= SCAN_OPEN_M for b in self.bins]
        if all(free):
            return [(0.0, 360.0, None)]
        first = free.index(False)
        out, run = [], 0
        for j in range(1, n + 1):
            i = (first + j) % n
            if free[i]:
                run += 1
                continue
            if run:                                      # the run ended just before i
                posts = [b for b in (self.bins[(i - run - 1) % n], self.bins[i]) if b is not None]
                across = 2.0 * min(posts, default=SCAN_OPEN_M) * math.sin(math.radians(run * SCAN_BIN / 2.0))
                if across >= width:
                    out.append((((i - run / 2.0) * SCAN_BIN) % 360.0, run * SCAN_BIN, across))
            run = 0
        return sorted(out, key=lambda o: -o[2])


def drive_view(p: tuple, cam: tuple = VIEW_CAM) -> Optional[tuple]:
    """A point around the rover (ahead, right, up) as the ToF DEPTH view's camera sees it: raised behind the rover,
    looking forward and a little down, in true perspective, so near things are big and the floor runs to a horizon.
    Returns (across, up, depth) with across and up in focal lengths from the picture's centre, or None behind it."""
    back, up, pitch = cam
    a = math.radians(pitch)
    rx, rz = p[0] + back, p[2] - up
    depth = rx * math.cos(a) - rz * math.sin(a)
    if depth < 0.05:
        return None
    return p[1] / depth, (rx * math.sin(a) + rz * math.cos(a)) / depth, depth


def plan_range(near: Optional[float], was: float = PLAN_FAR_M) -> float:
    """How far ahead the top-down plan should show: PLAN_NEAR_M once the nearest wall is inside 1.5 m, PLAN_FAR_M
    again once it is past 1.8 m (or there is none), and no change in between so it does not flip back and forth."""
    if near is None or near > 1.8:
        return PLAN_FAR_M
    return PLAN_NEAR_M if near < 1.5 else was


def hot_spot(t, cols: int = 8) -> Optional[dict]:
    """The warm blob in a thermal frame (row-major, `cols` wide), if one stands out from the scene: its centre (col,
    row, fractions allowed), peak deg C, how far that is above the scene's median, and whether it could be a person."""
    if t is None:
        return None
    med, peak = sorted(t)[len(t) // 2], max(t)
    if peak - med < HOT_DELTA_C:
        return None
    cut = med + 0.6 * (peak - med)            # the blob: pixels in the top 40 % of the rise
    sw = sx = sy = 0.0
    for i, v in enumerate(t):
        if v >= cut:
            w = v - cut + 0.01
            sw, sx, sy = sw + w, sx + w * (i % cols), sy + w * (i // cols)
    return {"col": sx / sw, "row": sy / sw, "c": peak, "delta": peak - med, "human": peak <= HUMAN_MAX_C}


def assess(cols, hot, rad) -> dict:
    """What the radar, the thermal array and the ToF add up to, from one reading of each. The Deck uses
    person_track.Tracker, which follows the person over time; this stays as the one-moment rule.

    cols: tof_ranges() (or tof_columns()) or None. hot: hot_spot() or None. rad: the radar reading or None.
    Votes: the radar sees a target, the thermal array sees a body-warm blob, and the ToF sees something solid where
    they say it is. The ToF never votes alone (a wall is not a person).
    """
    mode = rad.get("mode") if rad else None
    radar = bool(rad and ((mode == 1 and rad.get("n") == 1) or (mode == 0 and rad.get("pres"))))
    rng = rad.get("range") if (radar and mode == 1) else None
    speed = rad.get("speed") if (radar and mode == 1) else None
    warm = bool(hot and hot["human"])
    bearing = bearing_of(hot["col"], AMG_FOV) if hot else None
    tof_m = None
    if cols:
        mid = int(round(hot["col"])) if hot else None
        look = range(max(0, mid - 1), min(8, mid + 2)) if mid is not None else range(2, 6)
        near = [cols[i] for i in look if cols[i] is not None]
        tof_m = min(near) if near else None
    if rng is not None:
        tof = tof_m is not None and abs(tof_m - rng) <= max(0.4, 0.3 * rng)
    else:
        tof = tof_m is not None and warm
    agree = int(radar) + int(warm) + int(tof)
    if radar and warm:
        what = "HUMAN"
    elif warm:
        what = "WARM BODY"
    elif radar:
        what = "MOVEMENT" if mode == 1 else "PRESENCE"
    elif hot:
        what = "HOT SPOT"
    else:
        what = ""
    dist = rng if rng is not None else (tof_m if (warm and tof) else None)
    if speed is None:
        motion = ""
    elif abs(speed) < STILL_MS:
        motion = "STILL"
    else:                                      # negative = approaching (walk test 2026-12-19, sensors README)
        motion = f"{'APPROACHING' if speed < 0 else 'LEAVING'} {abs(speed):.1f} m/s"
    return {"agree": agree, "level": LEVELS[agree], "what": what, "radar": radar, "thermal": warm, "tof": tof,
            "range": dist, "speed": speed, "motion": motion, "bearing": bearing, "tof_m": tof_m, "mode": mode}


def heat_colour(x: float) -> tuple:
    x = max(0.0, min(1.0, x))
    for (x0, c0), (x1, c1) in zip(HEAT_STOPS, HEAT_STOPS[1:]):
        if x <= x1:
            k = (x - x0) / (x1 - x0)
            return tuple(int(a + (b - a) * k) for a, b in zip(c0, c1))
    return HEAT_STOPS[-1][1]


def spectrum_rgb(sp: dict) -> Optional[tuple]:
    """A rough screen colour for an AS7341 reading: each visible channel's own colour, weighted by its counts."""
    r = g = b = 0.0
    for key, _, col in CHANNELS[:8]:
        v = sp.get(key)
        if isinstance(v, (int, float)):
            r, g, b = r + v * col[0], g + v * col[1], b + v * col[2]
    top = max(r, g, b)
    if top <= 0:
        return None
    return tuple(int(255 * c / top) for c in (r, g, b))


def spectrum_shares(sp: dict) -> Optional[list]:
    """Each of the eight colour bands' share of their total (F1..F8, adding up to 1), or None in the dark."""
    vals = [sp.get(k) if isinstance(sp.get(k), (int, float)) else 0 for k, _, _ in CHANNELS[:8]]
    total = sum(max(0, v) for v in vals)
    if total <= 0:
        return None
    return [max(0, v) / total for v in vals]


class Senses:
    """The newest reading of each P1 sensor. The link's worker thread writes; the UI reads."""

    def __init__(self):
        self.last: dict = {}                 # key -> (t, reading)
        self.errs: dict = {}                 # key -> (t, firmware error code)
        self.present: Optional[set] = None   # keys the board's bus scan found (T:1012); None until it has answered

    def add_frame(self, now: float, msg: dict) -> None:
        """A T:1001: any of tof/amg/as/rad it carries."""
        for k in KEYS:
            o = msg.get(k)
            if not isinstance(o, dict):
                continue
            if "err" in o:
                self.errs[k] = (now, o["err"])
            else:
                self.last[k] = (now, o)

    def add_radar(self, now: float, msg: dict) -> None:
        """A T:1010, the radar's own reply (it follows a mode change)."""
        if msg.get("ok") == 1 and "mode" in msg:
            self.last["rad"] = (now, {k: v for k, v in msg.items() if k not in ("T", "ok")})

    def add_status(self, msg: dict) -> None:
        """A T:1012, the reply to T:152."""
        if isinstance(msg.get("present"), list):
            self.present = {str(k) for k in msg["present"]}

    def get(self, key: str, now: float, max_age: Optional[float] = None) -> Optional[dict]:
        hit = self.last.get(key)
        if hit is None or now - hit[0] > (FRESH_S[key] if max_age is None else max_age):
            return None
        return hit[1]

    def why_not(self, key: str, now: float) -> str:
        """What to show in place of a reading that is missing."""
        if self.present is not None and key not in self.present:
            return "NOT FOUND"
        err = self.errs.get(key)
        if err and now - err[0] < 3.0:
            return f"ERROR {err[1]}"
        return "NO DATA"

    def clear(self) -> None:
        self.last, self.errs, self.present = {}, {}, None


# ---------------------------------------------------------------- demo
def _wobble(*seed: float) -> float:
    """A repeatable -1..1 from a few numbers (no random: the demo pictures come out the same every time)."""
    return math.sin(sum(s * k for s, k in zip(seed, (12.9898, 78.233, 37.719))) * 43758.5453 % (2 * math.pi))


DEMO_ROOM = (3.2, 1.4, 1.8, 2.2)     # the demo room's walls: metres ahead of, behind, left and right of the rover
DEMO_DOORS = {"right": (0.2, 1.1), "back": (-0.5, 0.4)}   # a doorway in the right wall (metres ahead), a gap behind


def demo_wall(bearing: float) -> Optional[float]:
    """How far the demo room's wall is at a bearing (degrees clockwise from the way the demo rover first faces), or
    None where the bearing goes out through a doorway."""
    a = math.radians(bearing)
    u, r = math.cos(a), math.sin(a)
    ahead, behind, left, right = DEMO_ROOM
    hits = []                                           # (range, doorway?)
    if u > 1e-9:
        hits.append((ahead / u, False))
    if u < -1e-9:
        t = behind / -u
        hits.append((t, DEMO_DOORS["back"][0] <= r * t <= DEMO_DOORS["back"][1]))
    if r < -1e-9:
        hits.append((left / -r, False))
    if r > 1e-9:
        t = right / r
        hits.append((t, DEMO_DOORS["right"][0] <= u * t <= DEMO_DOORS["right"][1]))
    t, door = min(hits)
    return None if door else t


def demo_scene(t: float, mode: int = 1, yaw: float = 30.0) -> dict:
    """A made-up room for --demo and the tests: a floor, four walls (demo_wall: 3.2 m ahead at the start, a doorway
    on the right, a gap behind) and one person pacing between 0.9 and 2.8 m in front of where the rover first
    faces, walking from side to side (up to 17 deg/s, about half a thermal cell per 200 ms frame, so the thermal
    card's in-between frames have something to show). yaw is the rover's heading, degrees clockwise (30 at the start):
    the room stays where it is as the rover turns. Returns one reading per sensor key."""
    rng = 1.85 + 0.95 * math.sin(t * 0.5)
    speed = 0.95 * 0.5 * math.cos(t * 0.5)                  # d(range)/dt: negative while approaching
    turned = (yaw - 30.0 + 180.0) % 360.0 - 180.0           # how far the rover has turned from its first heading
    bearing = 20.0 * math.sin(t * 0.85) - turned
    seen = abs(bearing) <= RAD_FOV / 2                      # the person is in the radar's beam
    col_c = (bearing / TOF_FOV + 0.5) * 8.0 - 0.5
    half = max(0.6, math.degrees(math.atan(0.25 / rng)) / (TOF_FOV / 8.0))   # half a body, in columns
    top = 0 if rng < 1.4 else 1 if rng < 2.2 else 2         # the head drops down the frame with distance,
    top = min(6, top + round(TOF_PITCH_DEG / (TOF_FOV / 8.0)))   # and further down the more the sensor looks up
    d, temps = [], []
    for r in range(8):
        for col in range(8):
            off = bearing_of(col, TOF_FOV)
            far = demo_wall(turned + off)                   # along the line of sight; the ToF reads straight ahead
            k = 1.0 / row_ahead(r * 8)                          # reads along the axis: more than how far ahead
            wall = TOF_NONE_MM if far is None else (far * math.cos(math.radians(off)) * 1000 + 12 * _wobble(r, col, round(t * 5))) * k
            on = abs(col - col_c) <= half and r >= top
            mm = (rng * 1000 + 15 * _wobble(col, r, round(t * 5))) * k if on else wall
            look = TOF_PITCH_DEG + (3.5 - r) * TOF_FOV / 8       # this row's middle, degrees above level
            if look < 0:                                        # the rows that look down meet the floor first
                mm = min(mm, (1000 * TOF_HEIGHT_M / math.tan(math.radians(-look)) + 3 * _wobble(r, col)) * k)
            d.append(min(TOF_NONE_MM, int(mm)))
            blob = math.exp(-((col - col_c) / (half + 0.4)) ** 2 - ((r - (top + 2.5)) / 3.0) ** 2)
            temps.append(round(21.5 + 0.3 * _wobble(r, col, round(t * 5), 3) + (9.5 / (0.55 + 0.45 * rng)) * blob, 2))
    lamp = 1.0 + 0.06 * math.sin(t * 0.7)
    counts = [int(v * lamp) for v in (900, 1900, 2400, 3100, 3900, 4300, 4100, 2600)]
    spec = {"g": 8, "ms": 50, "max": 18000, "clr": int(9800 * lamp), "nir": int(1500 * lamp), "sat": 0}
    spec.update({f"F{i + 1}": v for i, v in enumerate(counts)})
    if mode == 1:
        rad = {"mode": 1, "run": 1, "init": 1, "n": int(seen), "range": round(rng, 2) if seen else 0.0,
               "speed": round(speed, 2) if seen else 0.0, "energy": int(4000 / rng) if seen else 0}
    else:
        rad = {"mode": 0, "run": 1, "init": 1, "pres": int(seen)}
    temps = [v for r in range(7, -1, -1) for v in temps[r * 8:r * 8 + 8]]   # in the sensor's order: bottom row first
    d = d[::-1]                                             # the ToF's order: upside down, a half turn (TOF_FLIP)
    return {"tof": {"d": d}, "amg": {"th": 24.3, "t": temps}, "as": spec, "rad": rad}
