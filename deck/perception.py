"""Perception for the Rover Deck's SCOPE page: the latest P1 sensor readings and what they add up to.

The project firmware reads the four P1 sensors in the background ({"T":152}) and each new reading rides once in the
next T:1001 (firmware/wave_rover/sensor_poll.h):
  tof  SEN0628 8x8 ToF       {"d":[64 mm, row-major, 4000 = no target]}
  amg  AMG8833 8x8 thermal   {"th":board C,"t":[64 C, row-major]}
  as   AS7341 spectral       {"g":gain step,"max":full scale,"F1".."F8","clr","nir","sat"}
  rad  C4001 24 GHz radar    presence mode {"mode":0,"pres":0|1}
                             speed mode    {"mode":1,"n":0|1,"range":m,"speed":m/s,"energy":raw}
No pygame here: the page draws from these functions and the tests call them directly.

Not checked on the rover ⚠️: left-right of the two 8x8 arrays once mounted (TOF_FLIP and AMG_FLIP below are the
defaults; deck.json "tof_flip" and "amg_flip" override them), which ToF rows see the floor ("tof_rows"), and the
warm-body thresholds below, which are first guesses.
"""
import math
from typing import Optional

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
TOF_HEIGHT_M = 0.12           # ToF window above the floor, for drawing only ⚠️ not measured (deck.json "tof_height_m")
TOF_SAME_M = 0.25             # neighbouring zones this close are one surface; further apart than this
TOF_SAME_K = 0.15            # ... and this share of the nearer one, they are two things, one in front of the other
DEPTH_PITCH = 30.0            # the ToF DEPTH view looks down at this many degrees from behind the rover
SCOPE_MAX_M = 12.0            # the scope's outer ring: the SEN0610's range
SCOPE_K = 0.35                # the scope's scale bends at about this many metres (smaller: more room close in)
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


def tof_columns(d, rows=(0, 8)) -> Optional[list]:
    """Nearest target in each of the 8 columns, metres, None where the column sees nothing. rows = (first, end) picks
    the rows looked at, so rows that see the floor can be left out."""
    if d is None:
        return None
    out = []
    for col in range(8):
        near = [d[r * 8 + col] for r in range(rows[0], rows[1]) if TOF_MIN_MM <= d[r * 8 + col] < TOF_NONE_MM]
        out.append(min(near) / 1000.0 if near else None)
    return out


def bearing_of(col: float, fov: float) -> float:
    """Degrees right of the nose (left is negative) for a column position 0..7 (fractions allowed)."""
    return ((col + 0.5) / 8.0 - 0.5) * fov


def tof_ok(mm) -> bool:
    return TOF_MIN_MM <= mm < TOF_NONE_MM


def tof_points(d, height: float = TOF_HEIGHT_M) -> Optional[list]:
    """Each zone's return as a point around the rover, metres: (ahead, right, up from the floor), or None where the zone
    saw nothing. Zone centres are 7.5 degrees apart; row 0 looks up, column 0 left (after orient()). The reading is
    taken as the distance along the zone's own line of sight ⚠️ (not checked against the module)."""
    if d is None:
        return None
    out = []
    for i, mm in enumerate(d):
        if not tof_ok(mm):
            out.append(None)
            continue
        az, el = math.radians(bearing_of(i % 8, TOF_FOV)), -math.radians(bearing_of(i // 8, TOF_FOV))
        m = mm / 1000.0
        out.append((m * math.cos(el) * math.cos(az), m * math.cos(el) * math.sin(az), height + m * math.sin(el)))
    return out


def tof_same(a, b) -> bool:
    """Two neighbouring zones' readings (mm) land on one surface: both returned and they are close together."""
    if not (tof_ok(a) and tof_ok(b)):
        return False
    gap = abs(a - b) / 1000.0
    return gap <= TOF_SAME_M or gap <= TOF_SAME_K * min(a, b) / 1000.0


def tof_mesh(d) -> tuple:
    """The ToF frame as a surface: (quads, edges). A quad is four zone indices (clockwise from top left) whose corners
    all sit on one surface; an edge joins two neighbouring zones on one surface. Where something stands in front of
    something else the mesh tears, so the two do not join up."""
    quads, edges = [], []
    if d is None:
        return quads, edges
    for r in range(8):
        for c in range(8):
            i = r * 8 + c
            if c < 7 and tof_same(d[i], d[i + 1]):
                edges.append((i, i + 1))
            if r < 7 and tof_same(d[i], d[i + 8]):
                edges.append((i, i + 8))
            if r < 7 and c < 7:
                q = (i, i + 1, i + 9, i + 8)
                if all(tof_same(d[a], d[b]) for a, b in zip(q, q[1:] + q[:1])) and tof_same(d[i], d[i + 9]) \
                        and tof_same(d[i + 1], d[i + 8]):
                    quads.append(q)
    return quads, edges


def chase_view(p: tuple, pitch: float = DEPTH_PITCH) -> tuple:
    """A point around the rover (ahead, right, up) as seen by the ToF DEPTH view: a camera raised behind the rover,
    looking forward and down at `pitch` degrees, drawn without perspective (isometric, so sizes do not shrink with
    distance and depth reads as height up the card). Returns (across, up the card, depth into the picture)."""
    a = math.radians(pitch)
    x, y, z = p
    return y, x * math.sin(a) + z * math.cos(a), x * math.cos(a) - z * math.sin(a)


def depth_zoom(d) -> float:
    """How far ahead the ToF DEPTH view should show, metres: the furthest return plus a little, in half metres, at
    least 1 m. Nothing seen at all: the module's full 4 m."""
    far = max((mm for mm in (d or ()) if tof_ok(mm)), default=None)
    return TOF_NONE_MM / 1000.0 if far is None else max(1.0, math.ceil(far * 1.05 / 500.0) * 0.5)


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
    """What the radar, the thermal array and the ToF add up to.

    cols: tof_columns() or None. hot: hot_spot() or None. rad: the radar reading or None.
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


def scope_frac(m: float) -> float:
    """Where a distance sits between the scope's centre (0) and its outer ring (1). Logarithmic, so the ToF's first
    metre and the radar's 12 m both have room: 1 m is at 0.38, 2 m at 0.53, 4 m at 0.71, 8 m at 0.89."""
    return max(0.0, min(1.0, math.log(1.0 + max(0.0, m) / SCOPE_K) / math.log(1.0 + SCOPE_MAX_M / SCOPE_K)))


def heat_colour(x: float) -> tuple:
    x = max(0.0, min(1.0, x))
    for (x0, c0), (x1, c1) in zip(HEAT_STOPS, HEAT_STOPS[1:]):
        if x <= x1:
            k = (x - x0) / (x1 - x0)
            return tuple(int(a + (b - a) * k) for a, b in zip(c0, c1))
    return HEAT_STOPS[-1][1]


NEAR_STOPS = ((0.25, (235, 60, 50)), (0.7, (255, 140, 0)), (1.5, (225, 215, 50)), (3.0, (70, 210, 110)))


def near_colour(m: float) -> tuple:
    """Red when it is about to be hit, through amber and yellow, to green from 3 m out."""
    if m <= NEAR_STOPS[0][0]:
        return NEAR_STOPS[0][1]
    for (m0, c0), (m1, c1) in zip(NEAR_STOPS, NEAR_STOPS[1:]):
        if m <= m1:
            k = (m - m0) / (m1 - m0)
            return tuple(int(a + (b - a) * k) for a, b in zip(c0, c1))
    return NEAR_STOPS[-1][1]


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


def demo_scene(t: float, mode: int = 1) -> dict:
    """A made-up room for --demo and the tests: a wall about 3.2 m ahead and one person pacing between 0.9 and 2.8 m,
    walking from side to side (up to 17 deg/s, about half a thermal cell per 200 ms frame, so the thermal card's
    in-between frames have something to show). Returns one reading per sensor key."""
    rng = 1.85 + 0.95 * math.sin(t * 0.5)
    speed = 0.95 * 0.5 * math.cos(t * 0.5)                  # d(range)/dt: negative while approaching
    bearing = 20.0 * math.sin(t * 0.85)
    col_c = (bearing / TOF_FOV + 0.5) * 8.0 - 0.5
    half = max(0.6, math.degrees(math.atan(0.25 / rng)) / (TOF_FOV / 8.0))   # half a body, in columns
    top = 0 if rng < 1.4 else 1 if rng < 2.2 else 2         # the head drops down the frame with distance
    d, temps = [], []
    for r in range(8):
        for col in range(8):
            wall = 3200 + 20 * (col - 3.5) ** 2 + 12 * _wobble(r, col, round(t * 5))
            on = abs(col - col_c) <= half and r >= top
            d.append(int(rng * 1000 + 15 * _wobble(col, r, round(t * 5))) if on else int(wall))
            blob = math.exp(-((col - col_c) / (half + 0.4)) ** 2 - ((r - (top + 2.5)) / 3.0) ** 2)
            temps.append(round(21.5 + 0.3 * _wobble(r, col, round(t * 5), 3) + (9.5 / (0.55 + 0.45 * rng)) * blob, 2))
    lamp = 1.0 + 0.06 * math.sin(t * 0.7)
    counts = [int(v * lamp) for v in (900, 1900, 2400, 3100, 3900, 4300, 4100, 2600)]
    spec = {"g": 8, "ms": 50, "max": 18000, "clr": int(9800 * lamp), "nir": int(1500 * lamp), "sat": 0}
    spec.update({f"F{i + 1}": v for i, v in enumerate(counts)})
    if mode == 1:
        rad = {"mode": 1, "run": 1, "init": 1, "n": 1, "range": round(rng, 2), "speed": round(speed, 2),
               "energy": int(4000 / rng)}
    else:
        rad = {"mode": 0, "run": 1, "init": 1, "pres": 1}
    temps = [v for r in range(7, -1, -1) for v in temps[r * 8:r * 8 + 8]]   # in the sensor's order: bottom row first
    d = d[::-1]                                             # the ToF's order: upside down, a half turn (TOF_FLIP)
    return {"tof": {"d": d}, "amg": {"th": 24.3, "t": temps}, "as": spec, "rad": rad}
