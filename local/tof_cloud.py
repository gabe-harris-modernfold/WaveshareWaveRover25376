"""Point clouds from the rover's front ToF sensor (spec: docs/project/tof-point-cloud-spec.md).

  python local/tof_cloud.py frame              the newest frame as a cloud (up to 64 points)
  python local/tof_cloud.py stack              16 frames of the parked rover, the middle of each zone and its spread
  python local/tof_cloud.py grab               pull the board's 30 s rings and build the all-round cloud of the turn
                                               they hold (a scan spin made from the Deck just before: hold A on SCOPE)
  python local/tof_cloud.py watch              wait for the next full turn and grab it by itself when it has ended
  python local/tof_cloud.py replay FILE        the same from a saved grab, a tof_cal or ir_tof recording, or a Deck
                                               recording (rec-*.jsonl); several clouds of one file with --which
  python local/tof_cloud.py compare A B        two saved clouds from one spot: how far B is turned against A, and
                                               what came and went
  python local/tof_cloud.py demo               a made-up room, no rover
  python local/tof_cloud.py view FILE.ply      the picture of a saved cloud again

Every cloud goes to out/tof_cloud/ as <stamp>-<kind>.ply (MeshLab, CloudCompare), .pcd (PCL, ROS tools), .png (four
views: from above, at an angle, from the side, from the front) and .json (the rows it was made from, to replay).

This tool sends T:152 (the ToF's and the thermal array's read intervals, put back afterwards) and T:158 (a read).
It never sends a motion command: the turn for a spin cloud is made by the owner, from the Deck. The rover address
comes from the Rover Console's settings or ~/.wave_rover/ota.json unless --host is given. The sensor's mounting is
read from local/config/tof.yaml. Standard library only; the picture needs Pillow and is left out without it.
"""
import argparse
import collections
import datetime as dt
import json
import math
import statistics
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
from wave_rover import tof_cloud as tc  # noqa: E402

OUT_DIR = ROOT / "out" / "tof_cloud"
MOUNT_FILE = ROOT / "local" / "config" / "tof.yaml"
STREAM_MS = 200
PAGE = {"tof": 25, "amg": 25, "imu": 60}
AMG_FLIP = "v"             # deck/perception.py AMG_FLIP; the thermal array's left-right is not checked on the rover ⚠️


def c_to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


# ------------------------------------------------------------------------------------------------ the rover


def default_host() -> str:
    for path, key in ((Path.home() / ".config" / "wave-rover" / "console.json", "host"),
                      (Path.home() / ".wave_rover" / "ota.json", "host")):
        try:
            host = json.loads(path.read_text()).get(key)
            if host:
                return str(host)
        except (OSError, ValueError):
            pass
    return "192.168.4.1"


def ask(host: str, cmd: dict, timeout: float = 15.0) -> dict:
    url = f"http://{host}/js?json=" + urllib.parse.quote(json.dumps(cmd, separators=(",", ":")))
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def pull(host: str, key: str, since=None) -> list:
    """Ring `key`'s rows (newer than board time `since`), oldest first, a page at a time."""
    rows = []
    for _ in range(60):
        cmd = {"T": 158, "s": key, "n": PAGE[key]}
        if since is not None:
            cmd["since"] = since
        r = ask(host, cmd)
        if r.get("ok") == 0:
            raise RuntimeError(f"{key}: {r.get('err')}")
        got = r.get("rows") or []
        rows += got
        if got:
            since = got[-1][0]
        if not got or not r.get("more"):
            break
    return rows


def pull_rings(host: str) -> dict:
    """The tof, imu and amg rings whole. The window slides while it is read and the oldest rows go first, so each
    ring gives its oldest page before any gives its next (as local/ir_tof_video.py does)."""
    out = {k: [] for k in PAGE}
    since, todo = {k: None for k in PAGE}, set(PAGE)
    for _ in range(60):
        for k in ("tof", "imu", "amg"):
            if k not in todo:
                continue
            cmd = {"T": 158, "s": k, "n": PAGE[k]}
            if since[k] is not None:
                cmd["since"] = since[k]
            r = ask(host, cmd)
            if r.get("ok") == 0:
                raise RuntimeError(f"{k}: {r.get('err')}")
            got = r.get("rows") or []
            out[k] += got
            out["now"], out["utc"] = r.get("now"), r.get("utc")
            if got:
                since[k] = got[-1][0]
            if not got or not r.get("more"):
                todo.discard(k)
        if not todo:
            break
    return out


class Reading:
    """The ToF and the thermal array read in the background for as long as this is open; what was changed is put back."""

    def __init__(self, host: str):
        self.host, self.before = host, {}

    def __enter__(self):
        state = ask(self.host, {"T": 152})
        if "present" in state and "tof" not in state["present"]:
            raise SystemExit("The rover's bus scan did not find the ToF (0x30).")
        want = {k: STREAM_MS for k in ("tof", "amg") if not state.get(k)}
        if want:
            self.before = {k: state.get(k, 0) for k in want}
            ask(self.host, {"T": 152, **want})
        give_up = time.monotonic() + 20.0        # after a power cycle the module takes 9 s to enter 8x8 mode
        while True:
            ring = ask(self.host, {"T": 158})["s"]["tof"]
            if ring["n"] and 0 <= ring["age"] <= 3 * max(STREAM_MS, ring.get("iv") or 0):
                return self
            if time.monotonic() > give_up:
                self.__exit__()
                raise SystemExit(f"The ToF is not reading (T:152 errors: {ask(self.host, {'T': 152}).get('errs')}).")
            time.sleep(0.5)

    def __exit__(self, *_):
        if self.before:
            try:
                ask(self.host, {"T": 152, **self.before})
            except OSError:
                print("  could not put the read intervals back:", self.before)
            self.before = {}


def record(host: str, seconds: float) -> dict:
    """`seconds` of the tof, imu and amg rings from now on."""
    with Reading(host):
        t0 = ask(host, {"T": 158})["now"]
        time.sleep(seconds)
        rec = {k: pull(host, k, t0) for k in PAGE}
    rec.update(host=host, recorded=dt.datetime.now().isoformat(timespec="seconds"))
    return rec


# ------------------------------------------------------------------------------------------------ recordings


def load(path: Path) -> dict:
    """{"tof": rows, "imu": rows, "amg": rows} from a grab or recording of this tool, tof_cal.py or ir_tof_video.py
    (JSON), or from a Rover Deck recording (rec-*.jsonl: its motion lines carry the gyro ten times a second)."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        rec = {"tof": [], "imu": [], "amg": [], "deck": True}
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            k, t = row.get("k"), row.get("t")
            if "tof_flip" in row:
                rec["flip"] = row["tof_flip"]
            if not isinstance(t, (int, float)):
                continue
            if k == "tof" and isinstance(row.get("o"), dict):
                rec["tof"].append([t * 1000.0, row["o"].get("d")])
            elif k == "amg" and isinstance(row.get("o"), dict):
                rec["amg"].append([t * 1000.0, row["o"].get("th"), row["o"].get("t")])
            elif k == "m" and isinstance(row.get("gz"), (int, float)):
                rec["imu"].append([t * 1000.0, 0, 0, 0, 0, 0, 0, 0, 0, row["gz"]])
        return rec
    rec = json.loads(text)
    if not isinstance(rec, dict) or "tof" not in rec:
        raise SystemExit(f"{path}: no ToF rows in it")
    return rec


def still_share(rec: dict) -> float:
    """The share of the recording's gyro samples that stand still."""
    gz = [r[9] for r in rec.get("imu", []) if len(r) >= 10]
    bias = tc.gyro_bias(rec.get("imu", []))
    return sum(1 for g in gz if abs(g - bias) < tc.STILL_DPS) / len(gz) if gz else 1.0


def newest_temps(rec: dict, t=None):
    """The thermal frame nearest board time t (the newest without one), turned the way the array sits."""
    rows = [r for r in rec.get("amg", []) if len(r) >= 3 and tc.orient(r[2], AMG_FLIP)]
    if not rows:
        return None
    row = rows[-1] if t is None else min(rows, key=lambda r: abs(r[0] - t))
    return tc.orient(row[2], AMG_FLIP)


# ------------------------------------------------------------------------------------------------ the report


def describe(points: list, mount: tc.ToFMount, single: bool) -> list:
    """Lines of text about a cloud."""
    out = []
    kinds = collections.Counter(p.kind for p in points)
    out.append(f"{len(points)} points: " + ", ".join(f"{n} {k}" for k, n in kinds.most_common()))
    b = tc.bounds(points)
    if b:
        out.append("reach: {:+.2f} to {:+.2f} m ahead, {:+.2f} to {:+.2f} m left, {:.2f} to {:.2f} m up".format(*b[0], *b[1], *b[2]))
    floor = tc.fit_flat([p for p in points if p.kind == "floor"], up=True) if single else None
    if floor and floor["points"] >= 6:
        out.append(f"floor: {floor['points']} points flat to {floor['rms'] * 1000:.1f} mm, {floor['at'] * 1000:+.0f} mm at the "
                   f"rover, sloping {floor['pitch_deg']:+.1f} deg ahead and {floor['roll_deg']:+.1f} deg to the left "
                   "(0 on a flat floor with the right lean and height)")
    if single:
        for o in tc.obstacles(points)[:6]:
            out.append(f"  {'overhead' if o['kind'] == 'over' else 'thing'} {o['x'] - mount.x0_m:.2f} m ahead of the sensor, "
                       f"{o['y']:+.2f} m left, {o['width']:.2f} m wide, {o['z0']:.2f} to {o['z1']:.2f} m high ({o['zones']} zones)")
        sd = [p.sd / p.range * 100.0 for p in points if p.n > 1 and p.kind in tc.SOLID and p.range > 0]
        if sd:
            out.append(f"spread of the readings: middle {statistics.median(sd):.2f} % of the range, worst {max(sd):.1f} %")
    w = tc.warm(points)
    if w:
        out.append(f"warm: {w['points']} points {w['over'] * 1.8:.1f} F over the scene, up to {c_to_f(w['temp']):.1f} F, "
                   f"{w['range']:.2f} m off at {w['bearing']:+.0f} deg left, "
                   + (f"{w['width']:.2f} m wide, " if single else "")
                   + f"{w['bottom']:.2f} to {w['top']:.2f} m high (thermal left-right unchecked)")
    return out


def describe_spin(sc: tc.SpinCloud) -> list:
    s = sc.summary()
    out = [f"turn: {s['turn_deg']:+.1f} deg in {s['seconds']:.1f} s at {s['rate_dps']:.0f} deg/s "
           f"({s['frames']} frames, {s['still_frames']} taken standing still; gyro rest value {s['gyro_bias_dps']:+.2f} deg/s)"]
    if s["close_deg"] is None:
        out.append("loop: not closed" + (f" ({s['note']})" if s["note"] else ""))
    else:
        out.append(f"loop: the end lies on the start after {s['close_deg']:+.2f} deg, so the real turn was "
                   f"{s['turn_deg'] + s['close_deg']:+.1f} deg (headings scaled by {s['scale']:.4f}; mismatch left "
                   f"{s['close_cost'] * 100:.1f} % of the range)")
    if sc.still_only:
        out.append("step scan: only frames taken standing still are used, so their age does not matter")
    elif s["lag_fit_s"] is None:
        out.append(f"frame age: {s['lag_s'] * 1000:.0f} ms as given, not fitted")
    else:
        out.append(f"frame age: fitted {s['lag_fit_s'] * 1000:.0f} ms from the frames taken standing still")
    if s["turns_in_recording"] > 1:
        out.append(f"the recording holds {s['turns_in_recording']} turns ({', '.join(f'{d:+.0f}' for _, _, d in sc.turns)} deg); "
                   f"this is number {sc.which} (--which)")
    line = tc.outline(sc.points, sc.misses)
    seen = [v for v in line if v is not None and v != math.inf]
    if seen:
        out.append(f"outline: nearest {min(seen):.2f} m, furthest {max(seen):.2f} m, "
                   f"{sum(1 for v in line if v is None)} of {len(line)} bearings not looked at")
        for bearing, deg, across in tc.openings(line)[:5]:
            where = (bearing + 180.0) % 360.0 - 180.0
            out.append(f"  opening {where:+.0f} deg left of the start, {deg:.0f} deg across"
                       + ("" if across is None else f", {across:.2f} m wide") + " (or a wall too far or too dark to read)")
    return out


# ------------------------------------------------------------------------------------------------ the picture


def picture(path: Path, points: list, title: str, lines: list, mount: tc.ToFMount, looked=None) -> bool:
    """Four views of a cloud as a PNG. Returns False when Pillow is not installed."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False

    def font(size: int, bold: bool = False):
        for name in (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ()) + ("segoeui.ttf", "DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
        return ImageFont.load_default()

    W, H, HEAD = 1600, 1000, 150
    bg, ink, dim, grid, floor_ink = (11, 11, 11), (239, 239, 239), (156, 156, 156), (48, 48, 48), (70, 86, 110)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.text((16, 10), title, fill=ink, font=font(22, True))
    for i, line in enumerate(lines[:6]):
        d.text((16, 42 + i * 17), line[:230], fill=dim, font=font(13))
    b = tc.bounds(points) or ((0, 1), (-0.5, 0.5), (0, 1))
    top_z = max(1.0, min(2.4, b[2][1]))
    for i in range(160):                                   # the height key
        d.line([(W - 190 + i, 16), (W - 190 + i, 28)], fill=tc.height_rgb(i / 159.0 * top_z, 0.0, top_z))
    d.text((W - 190, 32), "0", fill=dim, font=font(12))
    d.text((W - 62, 32), f"{top_z:.1f} m up", fill=dim, font=font(12))
    az = math.radians(-35.0)

    def turned(p):                                         # the angled view: turned about z, then tipped
        x, y = p.x * math.cos(az) - p.y * math.sin(az), p.x * math.sin(az) + p.y * math.cos(az)
        return x, y

    views = (
        ("FROM ABOVE (ahead is up, left is left)", lambda p: (-p.y, p.x, p.z), True),
        ("AT AN ANGLE (from behind and above)", lambda p: (-turned(p)[1], turned(p)[0] * 0.5 + p.z * 0.87, turned(p)[0] * -1.0), False),
        ("FROM THE RIGHT SIDE (ahead is right)", lambda p: (p.x, p.z, p.y), False),
        ("FROM BEHIND (left is left)", lambda p: (-p.y, p.z, -p.x), False),
    )
    pw, ph = W // 2, (H - HEAD) // 2
    rover = [tc.Point(x, y, 0.0, 0, 0, 0, 0, "wall") for x, y in ((0.10, 0.085), (0.10, -0.085), (-0.10, -0.085), (-0.10, 0.085))]
    for k, (name, proj, plan) in enumerate(views):
        ox, oy = (k % 2) * pw, HEAD + (k // 2) * ph
        d.rectangle([ox + 6, oy + 4, ox + pw - 6, oy + ph - 4], outline=grid, fill=(25, 25, 25))
        d.text((ox + 14, oy + 8), name, fill=dim, font=font(12, True))
        pts = [proj(p) for p in points] + [proj(p) for p in rover]
        us, vs = [q[0] for q in pts], [q[1] for q in pts]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        span_u, span_v = max(u1 - u0, 0.5), max(v1 - v0, 0.5)
        scale = min((pw - 60) / span_u, (ph - 60) / span_v)
        cu, cv = (u0 + u1) / 2.0, (v0 + v1) / 2.0

        def at(u, v, ox=ox, oy=oy, scale=scale, cu=cu, cv=cv):
            return ox + pw / 2 + (u - cu) * scale, oy + ph / 2 + 12 - (v - cv) * scale

        if plan:
            step = 0.5 if span_u < 6 else 1.0
            g = math.floor((cu - span_u) / step) * step
            while g <= cu + span_u:
                x = at(g, 0)[0]
                if ox + 8 < x < ox + pw - 8:
                    d.line([(x, oy + 26), (x, oy + ph - 6)], fill=grid)
                g += step
            g = math.floor((cv - span_v) / step) * step
            while g <= cv + span_v:
                y = at(0, g)[1]
                if oy + 26 < y < oy + ph - 6:
                    d.line([(ox + 8, y), (ox + pw - 8, y)], fill=grid)
                g += step
            d.text((ox + pw - 110, oy + 8), f"grid {step} m", fill=dim, font=font(12))
            for bearing, _ in looked or []:                # looked, nothing came back: a tick on a 3.5 m circle
                r = math.radians(bearing)
                a, b2 = at(-math.sin(r) * 3.4, math.cos(r) * 3.4), at(-math.sin(r) * 3.5, math.cos(r) * 3.5)
                if ox + 8 < a[0] < ox + pw - 8 and oy + 26 < a[1] < oy + ph - 6:
                    d.line([a, b2], fill=(90, 60, 60))
        else:
            y = at(0, 0)[1]
            if k >= 2 and oy + 26 < y < oy + ph - 6:
                d.line([(ox + 8, y), (ox + pw - 8, y)], fill=grid)       # the floor
        order = sorted(range(len(points)), key=lambda i: pts[i][2])      # far things first, near ones over them
        for i in order:
            p, (u, v, _) = points[i], pts[i]
            x, y = at(u, v)
            r = max(1.5, min(14.0, p.w * scale / 2.0)) if plan or k else max(1.5, min(9.0, p.w * scale / 3.0))
            col = floor_ink if p.kind in ("floor", "drop") else tc.height_rgb(p.z, 0.0, top_z)
            if p.kind == "drop":
                d.rectangle([x - r, y - r, x + r, y + r], outline=(220, 60, 61))
            elif p.temp is not None and p.kind in tc.SOLID and _warm(p, points):
                d.rectangle([x - r, y - r, x + r, y + r], fill=col, outline=(255, 255, 255))
            else:
                d.rectangle([x - r, y - r, x + r, y + r], fill=col)
        shape = [at(*proj(p)[:2]) for p in rover]
        d.polygon(shape, outline=ink)
        nose = at(*proj(tc.Point(mount.x0_m, 0.0, mount.height_m if not plan else 0.0, 0, 0, 0, 0, "wall"))[:2])
        d.ellipse([nose[0] - 3, nose[1] - 3, nose[0] + 3, nose[1] + 3], fill=(255, 196, 64))
    img.save(path)
    return True


_WARM_MID = {}


def _warm(p, points) -> bool:
    """Is this point one of the cloud's warm ones (2.5 C over the middle temperature)?"""
    key = id(points)
    if key not in _WARM_MID:
        temps = [q.temp for q in points if q.temp is not None]
        _WARM_MID.clear()
        _WARM_MID[key] = statistics.median(temps) if len(temps) >= 8 else None
    mid = _WARM_MID[key]
    return mid is not None and mid + 2.5 <= p.temp <= 40.0


# ------------------------------------------------------------------------------------------------ saving


def save(kind: str, points: list, lines: list, mount: tc.ToFMount, rec=None, looked=None, stamp=None, note: str = "") -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = stamp or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    base = OUT_DIR / f"{stamp}-{kind}"
    tc.write_ply(base.with_suffix(".ply"), points, comments=tuple(lines[:8]))
    tc.write_pcd(base.with_suffix(".pcd"), points)
    if rec is not None:
        kept = dict(rec, kind="tof_cloud_" + kind, note=note,
                    mount={"pitch_deg": mount.pitch_deg, "height_m": mount.height_m, "flip": mount.flip})
        base.with_suffix(".json").write_text(json.dumps(kept, separators=(",", ":")))
    title = f"ToF {kind} cloud  {stamp}" + (f"  {note}" if note else "")
    drawn = picture(base.with_suffix(".png"), points, title, lines, mount, looked)
    for line in lines:
        print("  " + line)
    print(f"  saved {base}.ply, .pcd" + (", .json" if rec is not None else "") + (", .png" if drawn else " (no picture: Pillow is not installed)"))
    return base


def spin_cloud(rec: dict, mount: tc.ToFMount, a) -> tc.SpinCloud:
    if rec.get("flip") and rec["flip"] != mount.flip:
        mount = tc.with_mount(mount, flip=rec["flip"])
    return tc.SpinCloud(rec.get("tof", []), rec.get("imu", []), mount, which=a.which, lag_s=a.lag, fit=not a.no_fit,
                        still_only=a.still, amg_rows=rec.get("amg"), amg_flip=AMG_FLIP)


def run_spin(rec: dict, mount: tc.ToFMount, a, stamp=None, keep: bool = True) -> int:
    sc = spin_cloud(rec, mount, a)
    if not sc.points:
        tof = rec.get("tof", [])
        print(f"  no turn in these {len(tof)} frames" + (f" ({sc.note})" if sc.note else "")
              + ": make a scan spin from the Deck (SCOPE page, hold A), then grab within 20 s of its end.")
        return 1
    lines = describe_spin(sc) + describe(sc.points, mount, single=False)
    save("steps" if a.still else "spin", sc.points, lines, mount, rec if keep else None, sc.misses, stamp, a.note)
    return 0


def watch(host: str, mount: tc.ToFMount, a) -> int:
    """Wait for a turn of at least a.least degrees to begin and end (the gyro ring, read every 2 s), then grab the
    rings and build its cloud. Reads only; the turn is made from the Deck."""
    with Reading(host):
        print(f"  {host}: watching the gyro for up to {a.minutes:.0f} min. Make the scan spin from the Deck (SCOPE, hold A).",
              flush=True)
        rows, since, end, said = [], None, time.monotonic() + a.minutes * 60.0, False
        while time.monotonic() < end:
            try:
                new = pull(host, "imu", since)
            except (OSError, ValueError, RuntimeError) as e:
                print(f"  (no answer: {e})", flush=True)
                time.sleep(3.0)
                continue
            if new:
                since = new[-1][0]
                rows = [r for r in rows + new if r[0] > since - 40000]
            turns = tc.Track(rows).turns()
            if turns and not said and abs(turns[-1][2]) > 30.0:
                said = True
                print("  a turn has begun", flush=True)
            full = [t for t in turns if abs(t[2]) >= a.least]
            if full and since - full[-1][1] >= 1500:               # ended, and stood still for 1.5 s since
                print(f"  a turn of {full[-1][2]:+.0f} deg has ended: pulling the rings", flush=True)
                rec = pull_rings(host)
                rec.update(host=host, recorded=dt.datetime.now().isoformat(timespec="seconds"))
                return run_spin(rec, mount, a)
            if turns and said and since - turns[-1][1] > 5000 and abs(turns[-1][2]) < a.least:
                print(f"  that turn was {turns[-1][2]:+.0f} deg, under {a.least:.0f}: still watching", flush=True)
                said = False
                rows = [r for r in rows if r[0] > turns[-1][1]]
            time.sleep(2.0)
    print("  no full turn was seen")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", help="the rover's address (default: the Console's, else the one ota.py last used)")
    ap.add_argument("--note", default="", help="a few words kept with the cloud")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("frame", help="the newest frame as a cloud")
    p = sub.add_parser("stack", help="the middle of several frames of the parked rover")
    p.add_argument("--frames", type=int, default=16)
    for name, text in (("grab", "the all-round cloud of the turn the board's rings hold"),
                       ("watch", "wait for the next full turn, then grab it"),
                       ("replay", "the same from a saved file"), ("demo", "a made-up room")):
        p = sub.add_parser(name, help=text)
        if name == "replay":
            p.add_argument("file", type=Path)
        if name == "watch":
            p.add_argument("--minutes", type=float, default=10.0, help="how long to wait")
            p.add_argument("--least", type=float, default=300.0, help="degrees a turn must reach to count")
        p.add_argument("--which", type=int, help="which turn of the recording, from 0 (default: the longest)")
        p.add_argument("--lag", type=float, help="the frames' age in seconds (default: fitted, else the mount's)")
        p.add_argument("--no-fit", action="store_true", help="do not close the loop or fit the age")
        p.add_argument("--still", action="store_true", help="a step scan: only frames taken standing still")
    p = sub.add_parser("compare", help="two saved clouds from one spot")
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    p = sub.add_parser("view", help="the picture of a saved cloud again")
    p.add_argument("file", type=Path)
    a = ap.parse_args()
    mount = tc.ToFMount.load(MOUNT_FILE) if MOUNT_FILE.exists() else tc.ToFMount()
    host = a.host or default_host()

    if a.cmd in ("frame", "stack"):
        n = 1 if a.cmd == "frame" else max(2, a.frames)
        print(f"  {host}: reading {n} frame{'s' if n > 1 else ''}" + (", keep the rover and the scene still" if n > 1 else ""))
        rec = record(host, n * STREAM_MS / 1000.0 + 0.5)
        rows = [r for r in rec["tof"] if tc.orient(r[1], mount.flip)][-n:]
        if not rows:
            raise SystemExit("No ToF frame came in.")
        stack = tc.Stack(mount, size=len(rows))
        for t, frame in rows:
            stack.add(frame, t)
        temps = newest_temps(rec, rows[-1][0])
        points = stack.points(temps) if n > 1 else tc.frame_points(rows[-1][1], mount, rows[-1][0], temps=temps)
        lines = describe(points, mount, single=True)
        share = still_share(rec)
        if n > 1 and share < 0.9:
            lines.insert(0, f"THE ROVER MOVED: the gyro stood still in only {share * 100:.0f} % of the samples; the stack mixes views")
        if len(rows) < n:
            lines.insert(0, f"only {len(rows)} of {n} frames came in")
        save(a.cmd, points, lines, mount, rec, note=a.note)
        return 0
    if a.cmd == "grab":
        print(f"  {host}: pulling the rings")
        rec = pull_rings(host)
        rec.update(host=host, recorded=dt.datetime.now().isoformat(timespec="seconds"))
        print("  " + ", ".join(f"{k} {len(rec[k])} rows" + (f" over {(rec[k][-1][0] - rec[k][0][0]) / 1000:.1f} s" if rec[k] else "")
                              for k in PAGE))
        if not rec["tof"]:
            raise SystemExit("The ToF ring is empty: the poller is off. Open SCOPE on the Deck (or the Console), spin, grab again.")
        return run_spin(rec, mount, a)
    if a.cmd == "watch":
        return watch(host, mount, a)
    if a.cmd == "replay":
        return run_spin(load(a.file), mount, a, stamp=a.file.stem.replace("-spin", "").replace("-steps", "") + "-replay", keep=False)
    if a.cmd == "demo":
        tof, imu = tc.synth_spin(tc.DEMO_SCENE, mount, gyro_scale=1.015, lag_s=0.22, noise=0.008,
                                 steps=12 if a.still else 0, turn_deg=360.0 if a.still else 365.0)
        a.note = a.note or "made-up room, not the rover"
        return run_spin({"tof": tof, "imu": imu, "amg": []}, mount, a, stamp="demo", keep=False)
    if a.cmd == "compare":
        pa, pb = tc.read_ply(a.a), tc.read_ply(a.b)
        off = tc.yaw_offset(pa, pb, span=30.0)
        print(f"  {a.a.name}: {len(pa)} points; {a.b.name}: {len(pb)} points")
        if off is None or off.sharp < tc.SHARP_MIN:
            print("  the two clouds share too little to line up")
            return 1
        print(f"  turn the second {off.deg:+.2f} deg to the left and it lies on the first "
              f"(mismatch left {off.cost * 100:.1f} % of the range over {off.pairs} points)")
        h = math.radians(off.deg)
        pb = [p._replace(x=p.x * math.cos(h) - p.y * math.sin(h), y=p.x * math.sin(h) + p.y * math.cos(h)) for p in pb]
        came, went = tc.changed(pa, pb)
        print(f"  after lining up: {len(came)} points of the second have nothing of the first near them, {len(went)} the other way")
        return 0
    if a.cmd == "view":
        points = tc.read_ply(a.file)
        lines = describe(points, mount, single=len(points) <= 64)
        out = a.file.with_suffix(".png")
        ok = picture(out, points, a.file.stem, lines, mount)
        print("\n".join("  " + s for s in lines))
        print(f"  saved {out}" if ok else "  no picture: Pillow is not installed")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
