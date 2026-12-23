"""ToF calibration: what the SEN0628 really reads, from the rover parked on a flat floor facing a wall.

  python local/tof_cal.py record --wall 1.0      record 20 s, save it, print the report
  python local/tof_cal.py report FILE.json ...   the report again; several recordings (other wall distances) add a
                                                 scale and offset line; --pitch and --height try other assumptions
  python local/tof_cal.py side left              hold a hand 0.3 m ahead on the rover's left: is the frame left-right?
  python local/tof_cal.py demo                   the report on made-up frames (no rover): what to expect

Set-up for `record`: a clear, flat floor, the rover square to a plain wall, nothing else in the 60 degree cone.
--wall is the distance from the ToF's face to the wall in metres, measured with a tape. At 1.0 m the cone covers a
wall 1.2 m wide and 0.7 m tall (1.1 m tall once the hood leans the sensor back 15 degrees); zones that look past a
smaller wall are dropped from the fit and named. Leave --wall out for a floor-only recording in the open: height,
pitch and noise still come out, the scale and the axis question do not.

What the report settles (docs/ai-context/open-questions.md, question 43):
  units and scale     the wall's fitted distance against the tape
  axis or sight line  whether a zone reads the distance along the sensor's axis (what deck/perception.py takes it
                      for) or along its own line of sight: the wall is fitted both ways and the flatter one wins
  mounting            the sensor's height, pitch and roll from the floor rows, its pitch again and the rover's yaw
                      from the wall
  noise               each zone's spread over the recording, against the Deck's jitter band
  the rover itself    which zones always read the rover's own body
and it prints the deck.json values that follow. Nothing is written to the Deck.

How: a flat surface seen from the sensor satisfies 1/a = c0 + c1 tan(az) + c2 tan(el), with a the distance along the
sensor's axis and az, el the zone's angles off it, so each surface is one least-squares fit of three numbers. The
surface's distance is 1 / |c| and its direction c / |c|. Zone angles are the Deck's: 7.5 degrees a zone, even steps
(not checked against ST's zone map).

This tool sends T:152 (the ToF's read interval, put back afterwards) and T:158 (a read). It never sends a motion
command. The rover address comes from ~/.wave_rover/ota.json unless --host is given. Recordings and reports go to
out/tof_cal/. Standard library only.
"""
import argparse
import datetime as dt
import json
import math
import random
import statistics
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deck"))
import perception as pc  # noqa: E402  (plain Python, no pygame)

OUT_DIR = ROOT / "out" / "tof_cal"
STREAM_MS = 200            # the ToF read interval while recording (what the Deck uses)
RECORD_S, RECORD_MAX_S = 20.0, 28.0     # the board keeps 30 s (firmware sensor_hist.h): leave time to read it back
STEP_DEG = pc.TOF_FOV / 8.0
MIN_SHARE = 0.9            # a zone is used if it read a target in this share of the frames
WALL_CLEAR = 1.25          # a zone counts as wall only if its view meets the floor this many wall distances out
FLOOR_CLEAR = 0.8          # ... and as floor only if all of it meets the floor before this share of the wall distance
FLOOR_OPEN_DEG = -5.0      # with no wall given: floor zones are those whose upper edge looks this far down
MODEL_CLEAR = 1.5          # one reading of the distances wins if the other's misfit is this many times larger
FLOOR_RMS_MAX = 0.05       # floor zones that miss their flat fit by more than this (metres rms) are not one floor
STILL_DPS = 2.0            # the gyro's turn rate strays further than this from its middle: the rover was moved
UNSTEADY = 0.08            # a zone whose readings spread more than this share of the reading sees two things by turns
SIDE_NEAR_M = 0.6          # `side`: the hand is whatever stands nearer than this


# ------------------------------------------------------------------------------------------------ geometry


def tans(i: int) -> tuple:
    """Zone i of the oriented frame (row 0 looks up, column 0 left): (tan of its angle right of the axis, tan of its
    angle above the axis), at the zone's middle."""
    return (math.tan(math.radians((i % 8 - 3.5) * STEP_DEG)), math.tan(math.radians((3.5 - i // 8) * STEP_DEG)))


def sight(i: int) -> float:
    """Line-of-sight distance per unit of distance along the axis, for zone i's middle."""
    ty, tz = tans(i)
    return math.sqrt(1.0 + ty * ty + tz * tz)


def edges(i: int, pitch: float) -> tuple:
    """Zone i's (lower, upper) edge in degrees above level, the sensor leaning up by `pitch` degrees."""
    hi = pc.TOF_FOV / 2.0 - (i // 8) * STEP_DEG + pitch
    return hi - STEP_DEG, hi


def floor_at(deg: float, height: float) -> float:
    """How far ahead a line looking `deg` above level meets the floor: metres, inf if it looks level or up."""
    return height / math.tan(math.radians(-deg)) if deg < -1e-6 else math.inf


# ------------------------------------------------------------------------------------------------ statistics


class ZoneStat(NamedTuple):
    share: float            # of the frames in which the zone read a target
    mm: Optional[float]     # its middle reading, None if it never read one
    sigma: float            # the spread of its readings, mm (strays left out)
    strays: int             # readings far from the rest


def zone_stats(frames: list) -> list:
    """64 ZoneStats from oriented frames. A reading under TOF_MIN_MM counts as a reading here: the zone that looks
    at the rover's own body reads 9 to 38 mm (rover, 2026-12-23), and it has to be known as that."""
    out = []
    for i in range(64):
        ok = [f[i] for f in frames if 0 < f[i] < pc.TOF_NONE_MM]
        if not ok:
            out.append(ZoneStat(0.0, None, 0.0, 0))
            continue
        med = statistics.median(ok)
        mad = statistics.median(abs(v - med) for v in ok)
        keep = [v for v in ok if abs(v - med) <= max(4.0 * 1.4826 * mad, 5.0)]
        out.append(ZoneStat(len(ok) / len(frames), med, statistics.pstdev(keep) if len(keep) > 1 else 0.0,
                            len(ok) - len(keep)))
    return out


def timing(rows: list) -> dict:
    """Frame spacing from the board's own clock, and how many frames repeat the one before exactly (the module
    handing out the same measurement twice: it ranges slower than it is read)."""
    gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
    same = sum(1 for a, b in zip(rows, rows[1:]) if a[1] == b[1])
    return {"frames": len(rows), "gap_ms": statistics.median(gaps) if gaps else None, "gap_max_ms": max(gaps, default=None),
            "repeats": same}


# ------------------------------------------------------------------------------------------------ plane fit


def solve3(m: list, b: list) -> Optional[list]:
    """m x = b for a 3 x 3 m, or None if it has no single answer."""
    a = [row[:] + [v] for row, v in zip(m, b)]
    for k in range(3):
        p = max(range(k, 3), key=lambda r: abs(a[r][k]))
        if abs(a[p][k]) < 1e-12:
            return None
        a[k], a[p] = a[p], a[k]
        for r in range(k + 1, 3):
            f = a[r][k] / a[k][k]
            a[r] = [x - f * y for x, y in zip(a[r], a[k])]
    x = [0.0, 0.0, 0.0]
    for k in (2, 1, 0):
        x[k] = (a[k][3] - sum(a[k][j] * x[j] for j in range(k + 1, 3))) / a[k][k]
    return x


class Fit(NamedTuple):
    dist: float         # the surface's distance from the sensor, metres, at right angles to the surface
    n: tuple            # the direction to it, in the sensor's frame (ahead, right, up)
    used: list          # the zones fitted
    dropped: list       # zones left out as not on the surface
    res: dict           # zone -> metres the zone reads beyond the fitted surface (along the axis)
    rms: float          # of res over the zones used


def plane(pts: dict) -> Optional[tuple]:
    """Least squares c for 1/a = c . (1, tan az, tan el) over pts: zone -> a (metres along the axis)."""
    m = [[0.0] * 3 for _ in range(3)]
    b = [0.0] * 3
    for i, a in pts.items():
        q = (1.0,) + tans(i)
        for r in range(3):
            b[r] += q[r] / a
            for k in range(3):
                m[r][k] += q[r] * q[k]
    c = solve3(m, b)
    return tuple(c) if c else None


def misfit(c: tuple, i: int, a: float) -> float:
    q = (1.0,) + tans(i)
    d = sum(x * y for x, y in zip(c, q))
    return a - 1.0 / d if d > 1e-9 else math.inf


def fit_plane(pts: dict, reject: bool = True, least: int = 6) -> Optional[Fit]:
    """The flat surface through pts (zone -> metres along the axis). With `reject`, zones that sit off the surface
    the others agree on are dropped and the rest fitted again."""
    used = dict(pts)
    for _ in range(5):
        if len(used) < least:
            return None
        c = plane(used)
        if c is None:
            return None
        res = {i: misfit(c, i, a) for i, a in used.items()}
        spread = 1.4826 * statistics.median(abs(r) for r in res.values())
        out = [i for i, r in res.items() if abs(r) > max(3.0 * spread, 0.010 + 0.03 * used[i])] if reject else []
        if not out or len(used) - len(out) < least:
            break
        for i in out:
            del used[i]
    norm = math.sqrt(sum(x * x for x in c))
    if norm < 1e-9 or not all(math.isfinite(r) for r in res.values()):
        return None
    rms = math.sqrt(sum(r * r for r in res.values()) / len(res))
    return Fit(1.0 / norm, tuple(x / norm for x in c), sorted(used), sorted(set(pts) - set(used)), res, rms)


# ------------------------------------------------------------------------------------------------ analysis


def oriented(rec: dict, flip: Optional[str] = None) -> list:
    flip = rec.get("flip", pc.TOF_FLIP) if flip is None else flip
    frames = [pc.orient(r[1], flip) for r in rec.get("tof", [])]
    return [f for f in frames if f is not None]


def own_zones(stats: list, own: float) -> tuple:
    """(zones that always read the rover itself, the zones right beside them: half blocked, they read a mix)."""
    own_at = [i for i, s in enumerate(stats) if s.mm is not None and s.share >= 0.5 and s.mm < own * 1000.0]
    beside = set()
    for i in own_at:
        for j in (i - 9, i - 8, i - 7, i - 1, i + 1, i + 7, i + 8, i + 9):
            if 0 <= j < 64 and abs(j % 8 - i % 8) <= 1 and j not in own_at:
                beside.add(j)
    return own_at, sorted(beside)


def up_down(stats: list) -> str:
    """Is the floor at the bottom of the oriented frame? "ok", "flipped" (the top rows read the floor) or "" when
    the frame does not say (nothing near in either)."""
    def row_mm(rows):
        v = [stats[r * 8 + c].mm for r in rows for c in range(8) if stats[r * 8 + c].mm is not None]
        return statistics.median(v) if len(v) >= 6 else None
    top, bottom = row_mm((0, 1)), row_mm((6, 7))
    if top is None and bottom is None:
        return ""
    if bottom is not None and (top is None or bottom < 0.7 * top):
        return "ok"
    if top is not None and (bottom is None or top < 0.7 * bottom):
        return "flipped"
    return ""


def axial(stats: list, model: str, skip: set) -> dict:
    """zone -> metres along the sensor's axis, for the zones that read steadily, the readings taken as `model`
    ("axial": they are that already; "radial": they run along each zone's line of sight)."""
    return {i: s.mm / 1000.0 / (sight(i) if model == "radial" else 1.0)
            for i, s in enumerate(stats) if s.mm is not None and s.share >= MIN_SHARE and i not in skip}


def unsteady(stats: list, skip: set) -> list:
    """Zones that read steadily often enough but not steadily the same: half on one surface, half on another (a
    floor zone that reaches the foot of the wall flips between the two). No fit uses them."""
    return [i for i, s in enumerate(stats)
            if s.mm is not None and s.share >= MIN_SHARE and i not in skip and s.sigma > UNSTEADY * s.mm]


def fits(a: dict, wall: Optional[float], height: float, pitch: float, reject: bool) -> dict:
    """The wall and the floor fitted to a (zone -> metres along the axis). Which zones look at which is worked out
    from where the sensor is thought to be (height, pitch), then again from what the first fits say.
    "floor_zones" are the zones taken as floor in the last pass, fitted or not."""
    wall_fit = floor_fit = None
    sel = {}
    for _ in range(3):
        wall_fit = None
        if wall:
            sel = {i: v for i, v in a.items() if floor_at(edges(i, pitch)[0], height) > WALL_CLEAR * wall}
            wall_fit = fit_plane(sel, reject, least=8)
            if wall_fit:
                pitch = math.degrees(math.atan2(-wall_fit.n[2], wall_fit.n[0]))
        if wall:
            sel = {i: v for i, v in a.items() if floor_at(edges(i, pitch)[1], height) < FLOOR_CLEAR * wall}
        else:
            sel = {i: v for i, v in a.items() if edges(i, pitch)[1] < FLOOR_OPEN_DEG}
        floor_fit = fit_plane(sel, reject) if len({i // 8 for i in sel}) >= 2 else None
        if floor_fit and not (0.02 <= floor_fit.dist <= 0.5 and floor_fit.rms <= FLOOR_RMS_MAX):
            floor_fit = None                              # not a floor: do not sort the rows by it
        if floor_fit:
            height = floor_fit.dist
            if not wall_fit:
                pitch = math.degrees(math.asin(max(-1.0, min(1.0, -floor_fit.n[0]))))
    return {"wall": wall_fit, "floor": floor_fit, "floor_zones": sorted(sel)}


def analyse(rec: dict, flip: Optional[str] = None, model: Optional[str] = None, wall: Optional[float] = None,
            height: Optional[float] = None, pitch: Optional[float] = None) -> dict:
    """Everything the report says, as numbers. rec: a recording (record() or synth()). flip, model, wall, and the
    sensor's assumed height and pitch override what the recording holds."""
    flip = rec.get("flip", pc.TOF_FLIP) if flip is None else flip
    wall = rec.get("wall_m") if wall is None else wall
    height = rec.get("height_m", pc.TOF_HEIGHT_M) if height is None else height
    pitch = rec.get("pitch_deg", pc.TOF_PITCH_DEG) if pitch is None else pitch
    frames = oriented(rec, flip)
    if len(frames) < 5:
        raise ValueError(f"{len(frames)} ToF frames: too few to say anything (was the poller on?)")
    stats = zone_stats(frames)
    own_at, beside = own_zones(stats, rec.get("self_m", pc.TOF_SELF_M))
    skip = set(own_at) | set(beside)
    mixed = unsteady(stats, skip)
    skip |= set(mixed)
    out = {"unsteady": mixed, "flip": flip, "wall_m": wall, "nominal": {"height_m": height, "pitch_deg": pitch}, "stats": stats,
           "timing": timing(rec.get("tof", [])), "own": own_at, "beside": beside, "up_down": up_down(stats),
           "still": stillness(rec.get("imu", []))}

    # Axis or line of sight: fit each way, then compare the two on the very same zones (those of the better fit),
    # so neither gets to look flat by sorting the awkward zones out.
    along = {m: axial(stats, m, skip) for m in ("axial", "radial")}
    score = {m: fits(along[m], wall, height, pitch, reject=False) for m in along}
    on = "wall" if any(f["wall"] for f in score.values()) else "floor"
    first = min((m for m in score if score[m][on]), key=lambda m: score[m][on].rms, default=None)
    rms = {m: None for m in along}
    if first:
        for m in along:
            f = fit_plane({i: along[m][i] for i in score[first][on].used}, reject=False)
            rms[m] = f.rms if f else None
    best = min((m for m in rms if rms[m] is not None), key=lambda m: rms[m], default=None)
    other = {"axial": "radial", "radial": "axial"}.get(best)
    clear = bool(best and on == "wall" and (rms[other] is None or (
        rms[other] >= MODEL_CLEAR * rms[best] and rms[other] - rms[best] > 0.003)))
    out["model"] = {"best": best, "clear": clear, "on": on, "rms_m": rms, "forced": model}
    use = model or (best if clear else "axial")          # undecided: what the Deck assumes
    out["used_model"] = use
    f = fits(along[use], wall, height, pitch, reject=True)
    w, fl = f["wall"], f["floor"]
    out["wall"], out["floor"] = w, fl

    if w:
        out["wall_num"] = {"dist_m": w.dist, "scale": w.dist / wall, "rms_mm": w.rms * 1000.0, "zones": len(w.used),
                           "pitch_deg": math.degrees(math.atan2(-w.n[2], w.n[0])),
                           "yaw_deg": math.degrees(math.asin(max(-1.0, min(1.0, -w.n[1]))))}
        # The outer zones are the least sure: what the inner ones say by themselves shows how much rests on them.
        inner = fit_plane({i: along[use][i] for i in w.used if 1 <= i % 8 <= 6 and 1 <= i // 8 <= 6}, reject=False, least=12)
        if inner:
            out["wall_num"]["inner"] = {"dist_m": inner.dist, "zones": len(inner.used), "rms_mm": inner.rms * 1000.0,
                                        "pitch_deg": math.degrees(math.atan2(-inner.n[2], inner.n[0]))}
    if fl:
        g = fl.n                                         # the way down, in the sensor's frame
        num = {"height_m": fl.dist, "rms_mm": fl.rms * 1000.0, "zones": len(fl.used),
               "pitch_deg": math.degrees(math.asin(max(-1.0, min(1.0, -g[0])))),
               "roll_deg": math.degrees(math.atan2(g[1], -g[2]))}
        if w:                                            # 90 if the wall stands square on the floor the rover is on
            num["wall_angle_deg"] = math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(g, w.n))))))
            hs = heights({i: along[use][i] for i in fl.used}, out["wall_num"]["pitch_deg"], num["roll_deg"])
            num["height_wall_pitch_m"] = statistics.median(hs.values())
        out["floor_num"] = num
    elif w and len(f["floor_zones"]) >= 4:
        # One row of floor (the sensor leans back) cannot give height and pitch both: take the wall's pitch.
        hs = heights({i: along[use][i] for i in f["floor_zones"]}, out["wall_num"]["pitch_deg"], 0.0)
        mid = statistics.median(hs.values())
        if 0.02 <= mid <= 0.5:
            out["floor_num"] = {"height_m": mid, "zones": len(hs), "one_row": True,
                                "spread_mm": 1000.0 * statistics.median(abs(h - mid) for h in hs.values())}

    elif not w and not fl and len(f["floor_zones"]) >= 4:
        # One row of floor and no wall: one number for two unknowns. Give each on the other's assumed value.
        zones = {i: along[use][i] for i in f["floor_zones"]}
        hs = heights(zones, pitch, 0.0)
        mid = statistics.median(hs.values())
        down = {i: math.atan(-tans(i)[1]) for i in zones}             # how far below the axis each zone looks
        leans = [math.degrees(down[i] - math.asin(height * math.cos(down[i]) / v)) for i, v in zones.items()
                 if height * math.cos(down[i]) < v]
        if 0.02 <= mid <= 0.5 and leans:
            out["floor_num"] = {"height_m": mid, "zones": len(hs), "one_row": True, "no_wall": True,
                                "spread_mm": 1000.0 * statistics.median(abs(h - mid) for h in hs.values()),
                                "pitch_at_nominal_height_deg": statistics.median(leans)}

    own_mm = rec.get("self_m", pc.TOF_SELF_M) * 1000.0
    spill = {i: sum(1 for fr in frames if 0 < fr[i] < own_mm) / len(frames) for i in beside}
    out["spill"] = {i: v for i, v in spill.items() if v >= 0.02}

    one_row = f["floor_zones"] if out.get("floor_num", {}).get("one_row") else []
    seen = [stats[i] for i in (w.used if w else fl.used if fl else one_row)]
    if seen:
        sig = [s.sigma for s in seen]
        out["noise"] = {"on": "wall" if w else "floor", "sigma_mm": statistics.median(sig), "sigma_max_mm": max(sig),
                        "at_mm": statistics.median(s.mm for s in seen),
                        "strays": sum(s.strays for s in stats), "readings": len(frames) * 64}
    return out


def heights(a: dict, pitch: float, roll: float) -> dict:
    """zone -> the sensor's height above the floor that zone's reading gives (a: zone -> metres along the axis), with
    the way down fixed by `pitch` and `roll` (degrees). The floor rows look along the floor, where a zone's reading
    leans to its near edge, so the wall gives the truer pitch."""
    p, r = math.radians(pitch), math.radians(roll)
    g = (-math.sin(p), math.sin(r) * math.cos(p), -math.cos(r) * math.cos(p))
    return {i: v * (g[0] + g[1] * tans(i)[0] + g[2] * tans(i)[1]) for i, v in a.items()}


def stillness(imu: list) -> Optional[dict]:
    """From the IMU rows of the recording ([t, r, p, y, ax, ay, az, gx, gy, gz, ...]): did the rover keep still, and
    how the firmware says it sat."""
    rows = [r for r in imu if len(r) >= 10 and all(isinstance(v, (int, float)) for v in r[:10])]
    if len(rows) < 10:
        return None
    gz = [r[9] for r in rows]
    mid = statistics.median(gz)
    off = sorted(abs(v - mid) for v in gz)
    return {"gz_swing_dps": off[int(0.95 * (len(off) - 1))],      # 19 samples in 20: one odd gyro read is not a move
            "roll_deg": statistics.median(r[1] for r in rows), "pitch_deg": statistics.median(r[2] for r in rows)}


def combine(results: list) -> Optional[dict]:
    """Several recordings at different wall distances: fitted = scale * tape + offset."""
    pts = [(r["wall_m"], r["wall_num"]["dist_m"]) for r in results if r.get("wall_num")]
    if len({round(x, 3) for x, _ in pts}) < 2:
        return None
    mx, my = statistics.fmean(x for x, _ in pts), statistics.fmean(y for _, y in pts)
    k = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    return {"scale": k, "offset_mm": (my - k * mx) * 1000.0, "points": pts}


def side_of(frame: list, height: float = pc.TOF_HEIGHT_M, own: float = pc.TOF_SELF_M, pitch: float = None) -> str:
    """Which side of an oriented frame the near thing is on: "left", "right", or "" if there is none or it sits in
    the middle. The floor and the rover itself do not count."""
    zones = pc.tof_zones(frame, height, own, pitch) or []
    cols = [i % 8 for i, z in enumerate(zones) if z and z.kind == "wall" and z.x < SIDE_NEAR_M]
    if len(cols) < 2:
        return ""
    mid = statistics.fmean(cols)
    return "left" if mid < 3.0 else "right" if mid > 4.0 else ""


# ------------------------------------------------------------------------------------------------ report


def grid(vals: list, fmt: str = "{:5.0f}") -> str:
    width = len(fmt.format(0))
    return "\n".join("    " + " ".join((fmt.format(v) if v is not None else ".").rjust(width) for v in vals[r * 8:r * 8 + 8])
                     for r in range(8))


def report(res: dict, name: str = "") -> str:
    """The analysis as text."""
    t, st = res["timing"], res["stats"]
    wall = res["wall_m"]
    L = [f"ToF calibration{': ' + name if name else ''}",
         f"  {t['frames']} frames" + (f", one every {t['gap_ms']:.0f} ms (longest gap {t['gap_max_ms']:.0f} ms)" if t["gap_ms"] else "")
         + f", {t['repeats']} of them the same as the frame before",
         f"  set-up: wall {'%.3f m by tape' % wall if wall else 'none (floor only)'}, frame turned \"{res['flip']}\", "
         f"sensor taken as {res['nominal']['height_m'] * 1000:.0f} mm up, {res['nominal']['pitch_deg']:+.1f} deg"]
    still = res["still"]
    if still:
        moved = still["gz_swing_dps"] > STILL_DPS
        L.append(f"  IMU: turn rate within {still['gz_swing_dps']:.1f} deg/s" + (" (THE ROVER MOVED: record again)" if moved else " (still)")
                 + f"; firmware roll {still['roll_deg']:+.1f}, pitch {still['pitch_deg']:+.1f} deg (signs not checked)")
    L += ["", "  Middle reading of each zone, mm (row 0 looks up, column 0 is the rover's left; . = no target):",
          grid([s.mm if s.share >= 0.5 else None for s in st])]

    L += ["", "Which way up"]
    if res["up_down"] == "ok":
        L.append("  The floor is in the bottom rows: up-down is right.")
    elif res["up_down"] == "flipped":
        other = res["flip"].replace("v", "") if "v" in res["flip"] else res["flip"] + "v"
        L.append(f"  THE FLOOR IS IN THE TOP ROWS: the frame is upside down. Run `report` again with --flip \"{other}\";")
        L.append("  nothing below can be trusted until then.")
    else:
        L.append("  Cannot tell: neither the top nor the bottom rows read anything near.")
    L.append("  Left-right needs the `side` check: a wall looks the same both ways round.")

    m = res["model"]
    L += ["", "What a reading is"]
    if m["best"] is None:
        L.append("  No surface could be fitted: check the set-up (see the zone readings above).")
    else:
        r = m["rms_m"]
        show = lambda k: "no fit" if r[k] is None else f"{r[k] * 1000:.1f} mm"  # noqa: E731
        L.append(f"  The {m['on']} fitted as a flat surface misses by {show('axial')} if a zone reads the distance along the")
        L.append(f"  sensor's axis, and by {show('radial')} if it reads along its own line of sight.")
        if m["clear"]:
            what = "along the sensor's AXIS, as deck/perception.py takes it" if m["best"] == "axial" else \
                "along the LINE OF SIGHT: deck/perception.py takes it the other way and puts the outer zones too far"
            L.append(f"  So a reading is the distance {what}.")
        elif m["on"] == "floor":
            L.append("  The floor alone cannot settle it (record with a wall). The rest takes the axis, as the Deck does.")
        else:
            L.append("  Too close to call. The rest takes the axis, as the Deck does.")
        if m["forced"]:
            L.append(f"  (--model {m['forced']} given: the rest uses that.)")

    w = res.get("wall_num")
    L += ["", "Wall"]
    if w:
        off = (w["scale"] - 1.0) * 100.0
        L.append(f"  Fitted {w['dist_m']:.3f} m from {w['zones']} zones (they miss the fit by {w['rms_mm']:.1f} mm rms); the tape says {wall:.3f} m.")
        L.append(f"  The sensor reads {abs(off):.1f} % {'long' if off >= 0 else 'short'}"
                 + (": the unit is the millimetre." if abs(off) < 15 else ": THAT IS NOT A MILLIMETRE SCALE, or the tape distance is wrong."))
        turned = "square to the wall" if abs(w["yaw_deg"]) < 0.05 else \
            f"turned {abs(w['yaw_deg']):.1f} deg {'right' if w['yaw_deg'] > 0 else 'left'} of square to the wall"
        L.append(f"  Sensor pitch {w['pitch_deg']:+.1f} deg (up is +), rover {turned}.")
        if "inner" in w:
            k = w["inner"]
            L.append(f"  The {k['zones']} inner zones alone: {k['dist_m']:.3f} m, pitch {k['pitch_deg']:+.1f} deg ({k['rms_mm']:.1f} mm rms). The gap to the")
            L.append("  line above is how far the answer rests on the outer zones: take it as the uncertainty.")
        if res["wall"].dropped:
            L.append(f"  Left out as not on the wall: zones {zone_names(res['wall'].dropped)}.")
    else:
        L.append("  Not fitted" + (": too few zones see only the wall." if wall else " (no --wall distance)."))

    f = res.get("floor_num")
    L += ["", "Floor"]
    if f and f.get("no_wall"):
        L.append(f"  One row of floor ({f['zones']} zones) and no wall: height and lean cannot be told apart.")
        L.append(f"  If the sensor leans {res['nominal']['pitch_deg']:.1f} deg it is {f['height_m'] * 1000:.0f} mm up; if it is "
                 f"{res['nominal']['height_m'] * 1000:.0f} mm up it leans {f['pitch_at_nominal_height_deg']:.1f} deg.")
        L.append(f"  (Zones agree within {f['spread_mm']:.1f} mm on the height.) Record with a wall to settle it.")
    elif f and f.get("one_row"):
        L.append(f"  Sensor {f['height_m'] * 1000:.0f} mm above the floor, from {f['zones']} zones in one row and the wall's pitch")
        L.append(f"  (the zones agree within {f['spread_mm']:.1f} mm). One row cannot give pitch or roll by itself.")
    elif f:
        L.append(f"  Sensor {f['height_m'] * 1000:.0f} mm above the floor, pitch {f['pitch_deg']:+.1f} deg, right side "
                 f"{abs(f['roll_deg']):.1f} deg {'low' if f['roll_deg'] >= 0 else 'high'}, from {f['zones']} zones "
                 f"({f['rms_mm']:.1f} mm rms).")
        if "height_wall_pitch_m" in f:
            L.append(f"  With the wall's pitch instead: {f['height_wall_pitch_m'] * 1000:.0f} mm. Wall to floor: "
                     f"{f['wall_angle_deg']:.1f} deg (90 if both are true).")
            if abs(f["pitch_deg"] - w["pitch_deg"]) > 2.0:
                L.append("  THE TWO PITCHES DISAGREE by more than 2 deg: the floor is not flat, the wall not upright, or the")
                L.append("  floor rows read short (they look along the floor). Trust the wall's.")
        if res["floor"].dropped:
            L.append(f"  Left out as not on the floor: zones {zone_names(res['floor'].dropped)}.")
    else:
        L.append("  Not fitted: too few zones see only the floor.")
    if f and w and abs(w["scale"] - 1.0) > 0.02:
        L.append(f"  The height is in the sensor's own scale ({w['scale']:.3f} x true), which is what the Deck needs while it")
        L.append("  takes the readings as they come.")

    L += ["", "The rover itself"]
    if res["own"]:
        L.append(f"  Zones {zone_names(res['own'])} always read under {pc.TOF_SELF_M * 1000:.0f} mm: the rover's own body.")
        L.append(f"  The zones beside them ({zone_names(res['beside'])}) were left out of the fits too.")
        if res["spill"]:
            L.append("  The rover shows in the zone beside too: "
                     + ", ".join(f"r{i // 8}c{i % 8} in {100 * v:.0f} % of frames" for i, v in sorted(res["spill"].items())) + ".")
    else:
        L.append(f"  No zone reads under {pc.TOF_SELF_M * 1000:.0f} mm.")

    n = res.get("noise")
    L += ["", "Noise"]
    if n:
        pct = 100.0 * n["sigma_mm"] / n["at_mm"]
        band = max(pc.TOF_SAY_M * 1000.0, pc.TOF_SAME_PART * n["at_mm"])
        L.append(f"  A {n['on']} zone at {n['at_mm']:.0f} mm spreads {n['sigma_mm']:.1f} mm (1 sigma, {pct:.2f} %); the worst {n['sigma_max_mm']:.1f} mm.")
        L.append(f"  The Deck's jitter band there is {band:.0f} mm (TOF_SAY_M, TOF_SAME_PART): "
                 + (f"{band / n['sigma_mm']:.1f} sigma." if n["sigma_mm"] > 0 else "no spread to compare."))
        L.append(f"  Stray readings (far from the zone's others): {n['strays']} of {n['readings']}.")
        L += ["  Spread of each zone, mm:", grid([s.sigma if s.mm is not None and s.share >= 0.5 else None for s in st], "{:5.1f}")]
    if res["unsteady"]:
        L.append(f"  Zones {zone_names(res['unsteady'])} spread more than {100 * UNSTEADY:.0f} % of their reading: they see two surfaces")
        L.append("  by turns (a floor zone reaching the foot of the wall does). Left out of the fits.")
    low = [i for i, s in enumerate(st) if 0.0 < s.share < MIN_SHARE]
    if low:
        far = sorted(st[i].mm for i in low)
        L.append(f"  {len(low)} zones read a target only some of the time (in {100 * min(st[i].share for i in low):.0f} to "
                 f"{100 * max(st[i].share for i in low):.0f} % of frames, at {far[0] / 1000:.1f} to {far[-1] / 1000:.1f} m):")
        L.append(f"  {zone_names(low)}.")

    L += ["", "For the Deck (~/.config/wave-rover/deck.json)"]
    if res["up_down"] == "flipped":
        L.append("  Nothing yet: fix the flip first.")
    else:
        if f and f.get("no_wall"):
            L.append("  Nothing yet: one floor row cannot give height and pitch both (record with a wall).")
        elif f:
            h = f.get("height_wall_pitch_m", f["height_m"])
            p = w["pitch_deg"] if w else f["pitch_deg"]
            L.append(f"  \"tof_height_m\": {h:.3f}, \"tof_pitch_deg\": {p:.1f}"
                     + f"      (now {res['nominal']['height_m']:.3f} and {res['nominal']['pitch_deg']:.1f})")
        elif w:
            L.append(f"  \"tof_pitch_deg\": {w['pitch_deg']:.1f}      (now {res['nominal']['pitch_deg']:.1f}; no height: the floor was not fitted)")
        else:
            L.append("  Nothing: no surface was fitted.")
        todo = []
        if w and abs(w["scale"] - 1.0) > 0.02:
            todo.append(f"the {abs(w['scale'] - 1) * 100:.1f} % scale error")
        if m["clear"] and m["best"] == "radial":
            todo.append("line-of-sight readings")
        if f and abs(f.get("roll_deg", 0.0)) > 2.0:
            todo.append(f"the {abs(f['roll_deg']):.1f} deg roll")
        if todo:
            L.append("  The Deck has no setting yet for: " + ", ".join(todo) + ".")
    return "\n".join(L)


def zone_names(zones: list) -> str:
    return ", ".join(f"r{i // 8}c{i % 8}" for i in zones) if zones else "none"


def to_json(res: dict) -> dict:
    """The analysis in a form json can write."""
    out = {k: v for k, v in res.items() if k not in ("stats", "wall", "floor")}
    out["zones"] = [{"share": round(s.share, 3), "mm": s.mm, "sigma_mm": round(s.sigma, 2), "strays": s.strays} for s in res["stats"]]
    for k in ("wall", "floor"):
        f = res.get(k)
        out[k + "_fit"] = f and {"used": f.used, "dropped": f.dropped, "normal": f.n,
                                 "res_mm": {str(i): round(r * 1000.0, 1) for i, r in f.res.items()}}
    return out


# ------------------------------------------------------------------------------------------------ made-up frames


def synth(wall: Optional[float] = 1.0, height: float = 0.096, pitch: float = 0.0, roll: float = 0.0, yaw: float = 0.0,
          scale: float = 1.0, model: str = "axial", noise_mm: float = 0.0, noise_part: float = 0.0, sub: int = 1,
          frames: int = 60, own: bool = False, flip: str = pc.TOF_FLIP, seed: int = 1) -> dict:
    """A recording of made-up frames: a flat floor and (unless `wall` is None) an upright wall `wall` metres from the
    sensor, which sits `height` up, pitched up, rolled right side down and turned right of square by the angles given
    (degrees). Each zone reads the average over sub x sub lines of sight, times `scale`, plus noise of
    noise_mm + noise_part * reading (1 sigma). `own` blocks the lower right corner the way the rover's nose does."""
    if "t" in flip:
        raise ValueError("synth: flips with \"t\" are not made")
    p, r, y = (math.radians(v) for v in (pitch, roll, yaw))
    sx = (math.cos(p), 0.0, math.sin(p))                              # the sensor's axes in the room (ahead, right, up)
    sz0 = (-math.sin(p), 0.0, math.cos(p))
    sy = tuple(math.cos(r) * a - math.sin(r) * b for a, b in zip((0.0, 1.0, 0.0), sz0))
    sz = tuple(math.cos(r) * b + math.sin(r) * a for a, b in zip((0.0, 1.0, 0.0), sz0))
    nw = (math.cos(y), -math.sin(y), 0.0)                             # towards the wall
    truth = []
    for i in range(64):
        hits = []
        for u in range(sub):
            for v in range(sub):
                az = math.radians((i % 8 - 4 + (u + 0.5) / sub) * STEP_DEG)
                el = math.radians((4 - i // 8 - (v + 0.5) / sub) * STEP_DEG)
                ty, tz = math.tan(az), math.tan(el)
                d = tuple(a + ty * b + tz * c for a, b, c in zip(sx, sy, sz))   # along the axis this is 1 a unit
                t = math.inf
                if d[2] < -1e-9:
                    t = min(t, height / -d[2])
                toward = sum(a * b for a, b in zip(nw, d))
                if wall and toward > 1e-9:
                    t = min(t, wall / toward)
                if math.isfinite(t):
                    hits.append(t * (math.sqrt(1 + ty * ty + tz * tz) if model == "radial" else 1.0))
        mm = scale * 1000.0 * statistics.fmean(hits) if len(hits) * 2 > sub * sub else pc.TOF_NONE_MM
        truth.append(mm if mm < pc.TOF_NONE_MM else pc.TOF_NONE_MM)
    if own:
        for i, mm in ((63, 45), (62, 60), (55, 140), (54, 150), (61, 130)):
            truth[i] = mm
    rng = random.Random(seed)
    rows = []
    for k in range(frames):
        f = [int(pc.TOF_NONE_MM) if mm >= pc.TOF_NONE_MM
             else max(1, int(round(mm + rng.gauss(0.0, noise_mm + noise_part * mm)))) for mm in truth]
        rows.append([1000 + k * STREAM_MS, pc.orient(f, flip)])       # back to the module's own order
    return {"kind": "tof_cal", "host": "synth", "recorded": "made up", "wall_m": wall, "flip": flip,
            "height_m": pc.TOF_HEIGHT_M, "pitch_deg": pc.TOF_PITCH_DEG, "tof": rows, "imu": []}


# ------------------------------------------------------------------------------------------------ the rover


def default_host() -> str:
    try:
        return json.loads((Path.home() / ".wave_rover" / "ota.json").read_text())["host"]
    except Exception:
        return "192.168.4.1"


def ask(host: str, cmd: dict, timeout: float = 15.0) -> dict:
    q = urllib.parse.quote(json.dumps(cmd, separators=(",", ":")))
    with urllib.request.urlopen(f"http://{host}/js?json={q}", timeout=timeout) as r:
        return json.loads(r.read().decode())


def pull(host: str, key: str, since: int, page: int) -> list:
    """Ring `key`'s rows newer than board time `since`, oldest first, a page at a time."""
    rows = []
    for _ in range(40):
        r = ask(host, {"T": 158, "s": key, "n": page, "since": since})
        if r.get("ok") == 0:
            raise RuntimeError(f"{key}: {r.get('err')}")
        got = r.get("rows") or []
        rows += got
        if got:
            since = got[-1][0]
        if not got or not r.get("more"):
            break
    return rows


def record(host: str, seconds: float, hint: str = "keep clear of the sensor's view") -> dict:
    """`seconds` of ToF frames (and the IMU beside them) from the rover as it stands. Switches the ToF's background
    read to STREAM_MS for the recording and puts back what it was."""
    state = ask(host, {"T": 152})
    if "present" in state and "tof" not in state["present"]:
        raise SystemExit("The rover's bus scan did not find the ToF (0x30).")
    before = state.get("tof", 0)
    if before != STREAM_MS:
        ask(host, {"T": 152, "tof": STREAM_MS})
    try:
        t_give_up = time.monotonic() + 20.0      # after a power cycle the module takes 9 s to enter 8x8 mode
        while True:
            s = ask(host, {"T": 158})
            ring = s["s"]["tof"]
            if ring["n"] and 0 <= ring["age"] <= 3 * STREAM_MS:
                break
            if time.monotonic() > t_give_up:
                raise SystemExit(f"The ToF is not reading (T:152 errors: {ask(host, {'T': 152}).get('errs')}).")
            time.sleep(0.5)
        t0 = s["now"]
        print(f"  recording {seconds:.0f} s: {hint}")
        time.sleep(seconds)
        tof, imu = pull(host, "tof", t0, 25), pull(host, "imu", t0, 60)
    finally:
        if before != STREAM_MS:
            ask(host, {"T": 152, "tof": before})
    return {"kind": "tof_cal", "host": host, "recorded": dt.datetime.now().isoformat(timespec="seconds"),
            "iv_ms": STREAM_MS, "tof": tof, "imu": imu}


def run_report(recs: list, names: list, a) -> list:
    results = []
    for rec, name in zip(recs, names):
        res = analyse(rec, flip=a.flip, model=a.model, wall=a.wall, height=a.height, pitch=a.pitch)
        results.append(res)
        print(report(res, name))
        print()
    both = combine(results)
    if both:
        print("All recordings together")
        print("  " + ", ".join(f"{x:.3f} m read as {y:.3f}" for x, y in both["points"]))
        miss = max(abs(y - (both["scale"] * x + both["offset_mm"] / 1000.0)) for x, y in both["points"]) * 1000.0
        print(f"  reading = {both['scale']:.4f} x distance {both['offset_mm']:+.1f} mm"
              + ("   (two points: a line through them, not a check)" if len(both["points"]) == 2
                 else f"   (the points lie within {miss:.1f} mm of it)"))
    return results


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("record", "report", "side", "demo"))
    p.add_argument("arg", nargs="*", help="report: recordings (.json); side: left or right")
    p.add_argument("--host", default=default_host(), help="rover address (default: ~/.wave_rover/ota.json)")
    p.add_argument("--wall", type=float, help="tape distance from the ToF's face to the wall, metres")
    p.add_argument("--seconds", type=float, help=f"record: how long (default {RECORD_S:.0f}, at most {RECORD_MAX_S:.0f}); side: 4")
    p.add_argument("--flip", help=f"how the frame is turned (default \"{pc.TOF_FLIP}\", or what the recording holds)")
    p.add_argument("--height", type=float, help=f"the sensor's height as now assumed, metres (default {pc.TOF_HEIGHT_M})")
    p.add_argument("--pitch", type=float, help=f"its pitch as now assumed, degrees up (default {pc.TOF_PITCH_DEG})")
    p.add_argument("--model", choices=("axial", "radial"), help="take the readings this way whatever the wall says")
    p.add_argument("--note", default="", help="record: kept in the file (where, which hood, lighting)")
    a = p.parse_args()

    if a.action == "demo":
        rec = synth(wall=1.0, height=0.098, pitch=2.0, roll=1.0, yaw=3.0, scale=1.03, noise_mm=3.0, noise_part=0.004,
                    sub=5, own=True)
        print("MADE-UP FRAMES, not the rover: sensor 98 mm up, pitched 2 deg up, right side 1 deg low, rover 3 deg right")
        print("of square, reading 3 % long along the axis, wall at 1.000 m.\n")
        run_report([rec], ["demo"], a)
    elif a.action == "report":
        if not a.arg:
            p.error("report needs a recording (.json)")
        run_report([json.loads(Path(f).read_text()) for f in a.arg], [Path(f).name for f in a.arg], a)
    elif a.action == "record":
        if a.wall is not None and not 0.3 <= a.wall <= 3.0:
            p.error("--wall: 0.3 to 3.0 m")
        rec = record(a.host, min(RECORD_MAX_S, a.seconds or RECORD_S))
        rec.update({"wall_m": a.wall, "flip": a.flip or pc.TOF_FLIP, "note": a.note,
                    "height_m": pc.TOF_HEIGHT_M if a.height is None else a.height,
                    "pitch_deg": pc.TOF_PITCH_DEG if a.pitch is None else a.pitch})
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        path = OUT_DIR / (dt.datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
        path.write_text(json.dumps(rec, separators=(",", ":")))
        print(f"  saved {path}\n")
        a.wall = a.height = a.pitch = None               # the recording holds them now
        res = run_report([rec], [path.name], a)
        path.with_name(path.stem + "_report.json").write_text(json.dumps(to_json(res[0]), indent=1))
    else:
        if a.arg not in (["left"], ["right"]):
            p.error("side needs left or right: the side of the rover the hand is on")
        rec = record(a.host, a.seconds or 4.0, f"hold the hand 0.3 m ahead, on the rover's {a.arg[0]}")
        frames = oriented({**rec, "flip": a.flip or pc.TOF_FLIP})
        if len(frames) < 3:
            raise SystemExit("Too few frames.")
        mid = [statistics.median(f[i] for f in frames) for i in range(64)]
        print(grid([v if pc.tof_ok(v) else None for v in mid]))
        seen = side_of(mid, pc.TOF_HEIGHT_M if a.height is None else a.height, pc.TOF_SELF_M, a.pitch)
        flip = a.flip or pc.TOF_FLIP
        if not seen:
            print(f"  Nothing nearer than {SIDE_NEAR_M} m clearly on one side: hold the hand 0.3 m ahead, well to the {a.arg[0]}.")
        elif seen == a.arg[0]:
            print(f"  The hand shows on the {seen}: left-right is right (\"tof_flip\": \"{flip}\").")
        else:
            other = flip.replace("h", "") if "h" in flip else flip + "h"
            print(f"  The hand shows on the {seen}, but it is on the {a.arg[0]}: the frame is mirrored. Set \"tof_flip\": \"{other}\".")


if __name__ == "__main__":
    main()
