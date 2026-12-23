"""IR-over-ToF video from the rover's 30 s ring buffers (T:158, firmware/wave_rover/sensor_hist.h).

  python local/ir_tof_video.py status              what the rings hold now
  python local/ir_tof_video.py arm                 switch the ToF and thermal background reads on (200 ms each)
  python local/ir_tof_video.py grab                pull the last 30 s, save it, render out/ir_tof/<stamp>.webm
  python local/ir_tof_video.py render FILE.json    render a saved grab again; several files join into one video

The video: thermal (AMG8833, 8x8) on top, ToF depth (SEN0628, 8x8) below, both turned the way the sensors sit
(deck/perception.py AMG_FLIP / TOF_FLIP) and smoothed up from 8x8 (--raw draws the 64 blocks), with the time, the
hottest / coolest pixel in deg F, the nearest range, and a strip of the gyro's turn rate and the shake of the drive.

The rings only fill while the background poller runs (T:152): the Deck turns it on for the SCOPE page and off when
the page is left, so drive on SCOPE or run `arm` first. This tool sends T:158 (a read) and, for `arm`, T:152.
It never sends a motion command. The rover address comes from ~/.wave_rover/ota.json unless --host is given.

Not checked on the rover: left-right of the thermal array, and which way the gyro's z axis counts (the dial takes
a positive gz as a left turn).
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deck"))
import perception as pc  # noqa: E402  (plain Python, no pygame)

OUT_DIR = ROOT / "out" / "ir_tof"
STREAM_MS = 200            # tof and amg read interval asked for by `arm`: 160 readings = the whole 30 s window
FPS = 20
# VP9 in WebM: the one format OpenCV's bundled encoder writes here that browsers (and the Claude app's
# file pane) play. H.264 needs an OpenH264 DLL that is not installed; "mp4v" plays only in desktop players.
VIDEO_EXT, VIDEO_CODEC = ".webm", "VP90"
IMG = 560                  # each sensor picture, px square
PANEL, PAD, HEAD, STRIP = 168, 8, 44, 132
W, H = PAD + IMG + PANEL, HEAD + IMG + PAD + IMG + STRIP
IR_MIN_SPAN_C = 6.0        # the thermal colour scale never spans less than this, so sensor noise stays dull
IR_BLEND_S = 0.6           # thermal frames closer than this are blended in time; further apart the older one is held
TOF_HOLD_S = 1.0           # a ToF or thermal frame older than this is shown as "no data"
TOF_STEADY_S = 0.5         # the range readout takes a zone's middle reading of the frames this close around it
BG, FG, DIM, ACCENT = (14, 15, 18), (232, 232, 232), (130, 134, 142), (255, 196, 64)


def f_of(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def default_host() -> str:
    try:
        return json.loads((Path.home() / ".wave_rover" / "ota.json").read_text())["host"]
    except Exception:
        return "192.168.4.1"


def ask(host: str, cmd: dict, timeout: float = 15.0) -> dict:
    r = requests.get(f"http://{host}/js", params={"json": json.dumps(cmd, separators=(",", ":"))}, timeout=timeout)
    r.raise_for_status()
    return r.json()


PAGE_ROWS = {"tof": 25, "amg": 25, "imu": 60}    # rows a request: each reply stays small (about 7 kB) and quick


def pull_all(host: str) -> dict:
    """The tof, amg and imu rings, oldest first, read a page each in turn. The 30 s window slides while it is read,
    and the oldest rows are the ones about to go, so every ring gives up its oldest page before any gives its next.
    Reading on to the newest row of each also picks up what came in meanwhile."""
    out = {k: [] for k in PAGE_ROWS}
    since, open_ = {k: None for k in PAGE_ROWS}, set(PAGE_ROWS)
    for _ in range(60):
        for k in ("tof", "amg", "imu"):
            if k not in open_:
                continue
            cmd = {"T": 158, "s": k, "n": PAGE_ROWS[k]}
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
                open_.discard(k)
        if not open_:
            break
    return out


def cmd_status(host: str) -> dict:
    s = ask(host, {"T": 158})
    for k, v in s["s"].items():
        state = f"every {v['iv']} ms" if v["iv"] else "OFF"
        print(f"  {k:4} {v['n']:3}/{v['cap']} readings  span {v['span'] / 1000:5.1f} s  newest {v['age']} ms ago  ({state})")
    return s


def cmd_arm(host: str) -> None:
    r = ask(host, {"T": 152, "tof": STREAM_MS, "amg": STREAM_MS})
    print(f"  poller: tof {r.get('tof')} ms, amg {r.get('amg')} ms (the Deck switches them off again when SCOPE is left)")


def cmd_grab(host: str) -> Path:
    grab = {"host": host, "grabbed": dt.datetime.now().isoformat(timespec="seconds")}
    grab.update(pull_all(host))
    for k in PAGE_ROWS:
        rows = grab[k]
        print(f"  {k}: {len(rows)} readings" + (f" over {(rows[-1][0] - rows[0][0]) / 1000:.1f} s" if rows else ""))
    if not grab["amg"] and not grab["tof"]:
        raise SystemExit("Both rings are empty: the poller is off. Run `arm` (or open SCOPE on the Deck), drive, grab again.")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / (dt.datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    path.write_text(json.dumps(grab, separators=(",", ":")))
    print(f"  saved {path}")
    return path


# ---------------------------------------------------------------------------------------------- rendering


def font(size: int, bold: bool = False):
    for name in (("consolab.ttf", "DejaVuSansMono-Bold.ttf") if bold else ()) + ("consola.ttf", "DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def lut(cmap: int) -> np.ndarray:
    """256 x 3 RGB table of an OpenCV colour map."""
    return cv2.applyColorMap(np.arange(256, dtype=np.uint8).reshape(-1, 1), cmap)[:, 0, ::-1].copy()


IR_LUT, TOF_LUT = lut(cv2.COLORMAP_INFERNO), lut(cv2.COLORMAP_VIRIDIS)


def upscale(grid: np.ndarray, raw: bool) -> np.ndarray:
    return cv2.resize(grid.astype(np.float32), (IMG, IMG), interpolation=cv2.INTER_NEAREST if raw else cv2.INTER_CUBIC)


def colour(norm: np.ndarray, table: np.ndarray) -> np.ndarray:
    return table[np.clip(norm * 255.0, 0, 255).astype(np.uint8)]


def grid(vals, flip: str):
    g = pc.orient(vals, flip)
    return None if g is None else np.array(g, dtype=np.float32).reshape(8, 8)


class Clip:
    """A grab, turned to the sensors' mounting and put on one clock (seconds from the first picture)."""

    def __init__(self, grab: dict):
        amg = [(r[0], r[1], grid(r[2], pc.AMG_FLIP)) for r in grab.get("amg", [])]
        tof = [(r[0], grid(r[1], pc.TOF_FLIP)) for r in grab.get("tof", [])]
        amg = [a for a in amg if a[2] is not None]
        tof = [t for t in tof if t[1] is not None]
        if not amg and not tof:
            raise SystemExit("No thermal or ToF frames in this grab.")
        self.t0 = max(x[0][0] for x in (amg, tof) if x)          # the stretch both pictures cover
        t1 = min(x[-1][0] for x in (amg, tof) if x)
        self.dur = max(0.2, (t1 - self.t0) / 1000.0)
        sec = lambda ms: (ms - self.t0) / 1000.0  # noqa: E731
        self.amg_t = np.array([sec(a[0]) for a in amg])
        self.amg_th = [a[1] for a in amg]
        self.amg = [a[2] for a in amg]
        self.tof_t = np.array([sec(t[0]) for t in tof])
        self.tof = [t[1] for t in tof]
        self.things = [self._things(self._steady(i)) for i in range(len(tof))]
        self.wall0 = None
        if grab.get("utc") and grab.get("now") is not None:
            self.wall0 = grab["utc"] - (grab["now"] - self.t0) / 1000.0

        if self.amg:                                    # one colour scale for the whole clip
            allc = np.concatenate([a.ravel() for a in self.amg])
            lo, hi = np.percentile(allc, 1), np.percentile(allc, 99.7)
            if hi - lo < IR_MIN_SPAN_C:
                mid = (hi + lo) / 2
                lo, hi = mid - IR_MIN_SPAN_C / 2, mid + IR_MIN_SPAN_C / 2
            self.ir_lo, self.ir_hi = float(np.floor(lo)), float(np.ceil(hi))
        else:
            self.ir_lo, self.ir_hi = 15.0, 35.0
        valid = [t[(t >= pc.TOF_MIN_MM) & (t < pc.TOF_NONE_MM)] for t in self.tof]
        valid = np.concatenate(valid) if valid else np.array([])
        far = np.percentile(valid, 98) if valid.size else 2000.0
        self.tof_far = float(min(4000.0, max(1500.0, np.ceil(far / 500.0) * 500.0)))   # mm at the dark end

        imu = [r for r in grab.get("imu", []) if len(r) >= 10]
        self.imu_t = np.array([sec(r[0]) for r in imu])
        gz = np.array([r[9] for r in imu], dtype=np.float64)
        acc = np.array([[r[4], r[5], r[6]] for r in imu], dtype=np.float64)
        still = gz[np.abs(gz) < 3.0]
        self.gz = gz - (np.median(still) if still.size >= 10 else 0.0)   # the gyro's rest offset, if it rested
        self.turn = np.zeros_like(self.gz)                               # degrees turned since the first sample
        if len(imu) > 1:
            self.turn[1:] = np.cumsum((self.gz[1:] + self.gz[:-1]) / 2 * np.diff(self.imu_t))
            keep = self.imu_t >= 0
            if keep.any():
                self.turn -= self.turn[keep][0]
        mag = np.linalg.norm(acc, axis=1) if len(imu) else np.array([])
        self.shake = np.array([mag[max(0, i - 4):i + 1].std() for i in range(len(mag))])   # mg over 0.5 s

    def _steady(self, i: int) -> np.ndarray:
        """Frame i for the range readout: zone by zone the middle reading of it and the frame either side, by the
        Deck's rule (perception.TofView, TOF_MEDIAN) but centred, as the whole clip is known. A zone that reads
        something in one frame only (a stray return, or the rover's own body spilling into the zone beside it)
        is "nothing there". The picture itself still shows every reading as it came.

        A return under TOF_MIN_MM counts as TOF_MIN_MM: the zone that sees the rover's own body reads 12 to 28 mm
        (seen 2026-12-22), and only while it counts as a reading does tof_zones take it, and the spill into the
        zones beside it, for the rover itself."""
        near = [self.tof[j] for j in (i - 1, i, i + 1)
                if 0 <= j < len(self.tof) and abs(self.tof_t[j] - self.tof_t[i]) <= TOF_STEADY_S]
        stack = np.stack(near).reshape(len(near), 64)
        stack = np.where((stack > 0) & (stack < pc.TOF_MIN_MM), pc.TOF_MIN_MM, stack)
        out = np.full(64, float(pc.TOF_NONE_MM), dtype=np.float32)
        for z, col in enumerate(stack.T):
            ok = sorted(float(v) for v in col if pc.tof_ok(v))
            if 2 * len(ok) > len(near):
                out[z] = ok[(len(ok) - 1) // 2]
        return out.reshape(8, 8)

    @staticmethod
    def _things(frame: np.ndarray) -> tuple:
        """(nearest thing in the way: metres ahead and its (row, col), or None; the nearest in the middle four
        columns, metres, or None). Floor, overhead and the rover's own body are left out (perception.tof_zones)."""
        zones = pc.tof_zones([float(v) for v in frame.ravel()]) or []
        walls = [(z.x, divmod(i, 8)) for i, z in enumerate(zones) if z and z.kind == "wall"]
        mid = [x for x, (_, col) in walls if 2 <= col <= 5]
        return (min(walls) if walls else None), (min(mid) if mid else None)

    # -- the two pictures at time t -----------------------------------------------------------------

    def ir_at(self, t: float):
        """(8x8 deg C, board thermistor deg C) at t, blended between neighbouring frames, or None."""
        if not self.amg:
            return None
        i = int(np.searchsorted(self.amg_t, t, side="right")) - 1
        if i < 0:
            return None
        a, ta = self.amg[i], self.amg_t[i]
        if i + 1 < len(self.amg) and self.amg_t[i + 1] - ta <= IR_BLEND_S:
            k = (t - ta) / (self.amg_t[i + 1] - ta)
            return a * (1 - k) + self.amg[i + 1] * k, self.amg_th[i]
        return (a, self.amg_th[i]) if t - ta <= TOF_HOLD_S else None

    def tof_at(self, t: float):
        if not self.tof:
            return None
        i = int(np.searchsorted(self.tof_t, t, side="right")) - 1
        return (self.tof[i], self.things[i]) if i >= 0 and t - self.tof_t[i] <= TOF_HOLD_S else None


def scale_bar(pil: Image.Image, y0: int, table: np.ndarray, ticks: list, title: str) -> None:
    """A vertical colour scale right of a picture. ticks: (0..1 from the bottom, label)."""
    d = ImageDraw.Draw(pil)
    x, top, hgt = PAD + IMG + 14, y0 + 170, IMG - 190
    ramp = table[np.linspace(255, 0, hgt).astype(np.uint8)]
    pil.paste(Image.fromarray(np.repeat(ramp[:, None, :], 16, axis=1)), (x, top))
    for k, label in ticks:
        y = top + int((1 - k) * (hgt - 1))
        d.line([x + 16, y, x + 22, y], fill=DIM)
        d.text((x + 27, y - 8), label, fill=DIM, font=F_S)
    d.text((x, top - 22), title, fill=DIM, font=F_S)


def render(grab: dict, out: Path, raw: bool = False) -> Path:
    clip = Clip(grab)
    y_ir, y_tof, y_strip = HEAD, HEAD + IMG + PAD, HEAD + IMG + PAD + IMG
    sx0, sx1 = PAD + 46, PAD + IMG                      # the strip's plot, left to right = the whole clip
    sy0, sy1 = y_strip + 26, H - 10
    mid = (sy0 + sy1) // 2

    # what does not change: frame, scales, the whole-clip traces
    pil = Image.new("RGB", (W, H), BG)
    span = clip.ir_hi - clip.ir_lo
    scale_bar(pil, y_ir, IR_LUT, [(k, f"{f_of(clip.ir_lo + k * span):.0f}°F") for k in (0, 0.25, 0.5, 0.75, 1)], "temp")
    scale_bar(pil, y_tof, TOF_LUT, [(k, f"{(1 - k) * clip.tof_far / 1000:.1f} m") for k in (0, 0.25, 0.5, 0.75, 1)],
              "range")
    d = ImageDraw.Draw(pil)

    d.text((PAD + IMG + 14, y_ir + 6), "IR", fill=FG, font=F_L)
    d.text((PAD + IMG + 50, y_ir + 12), "AMG8833", fill=DIM, font=F_S)
    d.text((PAD + IMG + 14, y_tof + 6), "ToF", fill=FG, font=F_L)
    d.text((PAD + IMG + 62, y_tof + 12), "SEN0628", fill=DIM, font=F_S)
    d.text((PAD, y_strip + 6), "turn rate °/s", fill=(110, 190, 255), font=F_S)
    d.text((PAD + 150, y_strip + 6), "shake", fill=(120, 120, 128), font=F_S)
    tx = lambda t: sx0 + (sx1 - sx0) * min(1.0, max(0.0, t / clip.dur))  # noqa: E731
    d.line([sx0, mid, sx1, mid], fill=(48, 50, 56))
    keep = (clip.imu_t >= 0) & (clip.imu_t <= clip.dur)
    g_max = 30.0
    if keep.any():
        g_max = max(30.0, float(np.abs(clip.gz[keep]).max()))
        s_max = max(20.0, float(clip.shake[keep].max()))
        for t, s in zip(clip.imu_t[keep], clip.shake[keep]):
            x = tx(t)
            d.line([x, sy1, x, sy1 - (sy1 - sy0) * 0.45 * s / s_max], fill=(58, 58, 66))
        pts = [(tx(t), mid - (mid - sy0) * g / g_max) for t, g in zip(clip.imu_t[keep], clip.gz[keep])]
        if len(pts) > 1:
            d.line(pts, fill=(110, 190, 255), width=2)
    d.text((PAD, sy0 - 6), f"+{g_max:.0f}", fill=DIM, font=F_S)
    d.text((PAD, sy1 - 12), f"-{g_max:.0f}", fill=DIM, font=F_S)
    base = np.asarray(pil).copy()

    out.parent.mkdir(parents=True, exist_ok=True)
    vw = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*VIDEO_CODEC), FPS, (W, H))
    if not vw.isOpened():
        raise SystemExit(f"could not open {out} for writing")
    n = int(round(clip.dur * FPS)) + 1
    stills = {}
    px = PAD + IMG + 14
    cx, cy, cr = PAD + IMG + PANEL // 2, y_strip + STRIP // 2 + 12, 40      # the turn dial
    for f in range(n):
        t = f / FPS
        frame = base.copy()
        ir, tof_now = clip.ir_at(t), clip.tof_at(t)
        tof, (near, ahead) = tof_now if tof_now else (None, (None, None))
        hot = None
        if ir is not None:
            up = upscale(ir[0], raw)
            frame[y_ir:y_ir + IMG, PAD:PAD + IMG] = colour((up - clip.ir_lo) / (clip.ir_hi - clip.ir_lo), IR_LUT)
            hot = np.unravel_index(int(np.argmax(ir[0])), ir[0].shape)      # the hottest of the 64 pixels
        if tof is not None:
            ok = (tof >= pc.TOF_MIN_MM) & (tof < pc.TOF_NONE_MM)
            depth = np.where(ok, np.minimum(tof, clip.tof_far), clip.tof_far)
            pic = colour(1.0 - upscale(depth, raw) / clip.tof_far, TOF_LUT).astype(np.float32)
            seen = np.clip(cv2.resize(ok.astype(np.float32), (IMG, IMG),
                                      interpolation=cv2.INTER_NEAREST if raw else cv2.INTER_LINEAR), 0, 1)
            frame[y_tof:y_tof + IMG, PAD:PAD + IMG] = (pic * (0.3 + 0.7 * seen[..., None])).astype(np.uint8)
        pil = Image.fromarray(frame)
        d = ImageDraw.Draw(pil)

        head = f"t {t:5.1f} s / {clip.dur:.1f}"
        d.text((PAD, 10), head, fill=FG, font=F_L)
        if clip.wall0:
            wall = dt.datetime.fromtimestamp(clip.wall0 + t)
            d.text((W - PAD - 250, 14), wall.strftime("%Y-%m-%d  %H:%M:%S.") + f"{wall.microsecond // 100000}", fill=DIM, font=F_M)

        if ir is None:
            d.text((PAD + IMG // 2 - 60, y_ir + IMG // 2), "no IR frame", fill=DIM, font=F_M)
        else:
            a = ir[0]
            d.text((px, y_ir + 44), "hottest", fill=DIM, font=F_S)
            d.text((px, y_ir + 60), f"{f_of(float(a.max())):.1f}°F", fill=ACCENT, font=F_L)
            d.text((px, y_ir + 92), f"coolest {f_of(float(a.min())):.1f}°F", fill=FG, font=F_S)
            d.text((px, y_ir + 110), f"board   {f_of(float(ir[1])):.1f}°F", fill=DIM, font=F_S)
            y, x = y_ir + (hot[0] + 0.5) * IMG / 8, PAD + (hot[1] + 0.5) * IMG / 8
            d.line([x - 9, y, x + 9, y], fill=(255, 255, 255))
            d.line([x, y - 9, x, y + 9], fill=(255, 255, 255))
        if tof is None:
            d.text((PAD + IMG // 2 - 60, y_tof + IMG // 2), "no ToF frame", fill=DIM, font=F_M)
        else:
            d.text((px, y_tof + 44), "nearest thing", fill=DIM, font=F_S)
            d.text((px, y_tof + 60), f"{near[0]:.2f} m" if near else "clear", fill=ACCENT, font=F_L)
            d.text((px, y_tof + 92), "ahead   " + (f"{ahead:.2f} m" if ahead else "clear"), fill=FG, font=F_S)
            d.text((px, y_tof + 110), "floor not counted", fill=DIM, font=F_S)
            if near:
                cell = IMG / 8
                y, x = y_tof + (near[1][0] + 0.5) * cell, PAD + (near[1][1] + 0.5) * cell
                d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=(255, 255, 255))

        x = tx(t)
        d.line([x, sy0 - 4, x, sy1], fill=ACCENT, width=2)
        d.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], outline=(70, 72, 80), width=2)
        d.line([cx, cy - cr, cx, cy - cr + 7], fill=DIM, width=2)
        if len(clip.imu_t):
            i = int(np.clip(np.searchsorted(clip.imu_t, t), 0, len(clip.imu_t) - 1))
            turn, rate = float(clip.turn[i]), float(clip.gz[i])
            ang = np.radians(turn)                          # positive = turned left (counter-clockwise from above)
            d.line([cx, cy, cx - np.sin(ang) * (cr - 6), cy - np.cos(ang) * (cr - 6)], fill=ACCENT, width=3)
            d.text((cx - cr, y_strip + 2), f"turned {turn:+.0f}°", fill=FG, font=F_S)
            d.text((cx - cr, H - 18), f"{rate:+.0f}°/s", fill=(110, 190, 255), font=F_S)

        rgb = np.asarray(pil)
        vw.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        if f in (n // 6, n // 2, (5 * n) // 6):
            stills[f] = rgb
    vw.release()
    if stills:                                               # three frames side by side, to check a render at a glance
        sheet = out.with_suffix(".png")
        Image.fromarray(np.hstack([stills[k] for k in sorted(stills)])).save(sheet)
        print(f"  stills {sheet}")
    print(f"  video  {out}  ({n} frames, {clip.dur:.1f} s, {len(clip.amg)} IR + {len(clip.tof)} ToF frames, "
          f"IR scale {f_of(clip.ir_lo):.0f}-{f_of(clip.ir_hi):.0f}°F, ToF scale 0-{clip.tof_far / 1000:.1f} m)")
    return out


F_S, F_M, F_L = font(14), font(17), font(24, bold=True)


def join(grabs: list) -> dict:
    """Several grabs of one drive as one: rows merged on the board's own clock, each kept once. Grabs taken less
    than 30 s apart overlap, so the joined video has no gap; a wider spacing leaves a hole the video holds through."""
    grabs = sorted(grabs, key=lambda g: g["now"])
    last = grabs[-1]
    for g in grabs[:-1]:        # one boot only: the board's clock must map to the same wall time in every grab
        if abs((g["utc"] - g["now"] / 1000.0) - (last["utc"] - last["now"] / 1000.0)) > 2.0:
            raise SystemExit("these grabs are not from one run of the board (it restarted between them)")
    out = dict(last)
    for k in ("tof", "amg", "imu"):
        rows = {r[0]: r for g in grabs for r in g[k]}
        out[k] = [rows[t] for t in sorted(rows)]
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("status", "arm", "grab", "render"))
    p.add_argument("file", nargs="*", help="render: a saved grab (.json); several grabs are joined into one video")
    p.add_argument("--host", default=default_host(), help="rover address (default: ~/.wave_rover/ota.json)")
    p.add_argument("--raw", action="store_true", help="draw the 8x8 blocks, no smoothing")
    p.add_argument("--no-video", action="store_true", help="grab: save the readings only")
    a = p.parse_args()
    if a.action == "status":
        cmd_status(a.host)
    elif a.action == "arm":
        cmd_arm(a.host)
        cmd_status(a.host)
    elif a.action == "grab":
        path = cmd_grab(a.host)
        if not a.no_video:
            render(json.loads(path.read_text()), path.with_suffix(VIDEO_EXT), a.raw)
    else:
        if not a.file:
            p.error("render needs the grab's .json file")
        paths = [Path(f) for f in a.file]
        grab = join([json.loads(f.read_text()) for f in paths])
        stem = paths[0].stem if len(paths) == 1 else f"{paths[0].stem}_to_{paths[-1].stem.split('-')[-1]}"
        render(grab, paths[0].with_name(stem + VIDEO_EXT), a.raw)


if __name__ == "__main__":
    main()
