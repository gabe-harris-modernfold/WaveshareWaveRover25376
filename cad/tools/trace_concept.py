"""Trace the owner's concept render (cad/concept/pod_concept.webp) into millimetres for the pod hood.

    python cad/tools/trace_concept.py

The render is a 2 × 2 sheet: front (top left), left side with the front to the left (top right), right side (bottom
left) and rear (bottom right). This script:

1. segments the tan body by colour in each view (filled, so the lens, light and vents count as body);
2. reads the silhouettes row by row and column by column, and the dark/bright blobs (lens, vents, lamp);
3. adds the soft-edged features traced by hand on 4× gridded crops (face recess, side panel recess, the rear "smile"
   line, the lamp bezel), given below in image pixels;
4. converts everything with ONE scale for every view and both axes, so nothing is stretched:
     scale  = 162.44 mm / (ground row - body-top row) in the side views (the model's hood top, deck_top, over the ground)
     ground = the tyre bottoms (side views); the front and rear views are set by the lens, z 107.9 (Stack.lens)
     x      = 0 midway between the side view's two wheel hubs; y = 0 on the front view's centre line
5. writes cad/concept/pod_trace.json, which wave_rover_cad/pod_trace.py builds the hood from.

The concept's wheelbase is 1.41 × its tyre diameter; the real rover's is 97 / 81.4 = 1.19. So at one scale its hubs sit
at x ±56.7 against the real ±48.5: the arches are traced relative to their own hub and re-centred on the real wheels.
The four views are an AI render, not a true orthographic set: where they disagree (front-bottom chin: 9 mm; rear vs
front shoulder: 3 mm) the docs say which view was followed.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parents[1]
SRC = HERE / "concept" / "pod_concept.webp"
OUT = HERE / "concept" / "pod_trace.json"

QUAD = {"front": (0, 0), "sideA": (0, 512), "sideB": (512, 0), "rear": (512, 512)}   # (row, col) of each view
Q = 505
DECK_TOP = 162.44      # model: hood top (Stack deck_top with the expansion-plate stack)
LENS_Z = 107.9         # model: Stack.lens z

# ---- hand traces, image pixels (whole-sheet col, row), read off 4× contrast-boosted gridded crops -------------------
# front face recess round the lens: outer edge of its rim line, left half (mirrored about the centre line)
FACE_LEFT = [(255.5, 215.5), (215.0, 215.5), (208.0, 216.5), (205.0, 219.5), (204.3, 224.0), (204.5, 228.0),
             (206.5, 238.0), (209.0, 246.0), (211.5, 252.0), (215.0, 261.0), (218.8, 270.0), (223.0, 277.0),
             (228.0, 283.0), (234.0, 288.0), (240.5, 291.5), (247.5, 294.5), (255.5, 296.0)]
LAMP_RING_D = 43.0     # px, bezel ring outer diameter (lamp itself: the bright blob)
# left side view (sideA, front to the left): side panel recess, its front edge and the groove along its bottom
PANEL = [(750.0, 167.5), (945.0, 167.5), (945.0, 244.0), (942.5, 244.0), (910.0, 242.5), (870.0, 245.0),
         (840.0, 251.0), (810.0, 262.5), (785.0, 268.5), (760.0, 272.5), (722.0, 272.0), (710.0, 270.0),
         (705.0, 262.0), (705.0, 245.0), (707.0, 232.0), (710.0, 220.0), (714.0, 210.0), (720.0, 200.0),
         (727.0, 190.0), (732.5, 182.5), (740.0, 176.5)]
# rear view: the same groove carried across the back ("smile"), left half
SMILE_LEFT = [(659.0, 245.0), (677.0, 252.0), (700.0, 261.0), (722.0, 267.0), (743.0, 270.0), (767.5, 270.5)]


def masks(im: np.ndarray):
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    mx, mn = im.max(-1), im.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    tan = (r > g) & (g > b) & (sat > 0.18) & (r > 120) & (r - b > 45) & ~((r > 150) & (g < 80))
    return tan, mx < 90, (mn > 215) & (sat < 0.12), sat, mx


def body(tan: np.ndarray, view: str) -> np.ndarray:
    r0, c0 = QUAD[view]
    t = tan[r0:r0 + Q, c0:c0 + Q]
    lab, k = ndi.label(t)
    t = lab == 1 + int(np.argmax(ndi.sum(t, lab, range(1, k + 1))))
    return ndi.binary_fill_holes(t)


def blobs(view: str, mask: np.ndarray, m: np.ndarray, minsz: int) -> list[dict]:
    r0, c0 = QUAD[view]
    inner = ndi.binary_erosion(m, iterations=2) & mask[r0:r0 + Q, c0:c0 + Q]
    lab, k = ndi.label(inner)
    out = []
    for i in range(1, k + 1):
        ys, xs = np.nonzero(lab == i)
        if len(ys) >= minsz:
            out.append({"col": xs.mean(), "row": ys.mean(), "n": len(ys), "d": 2 * np.sqrt(len(ys) / np.pi), "mask": lab == i})
    return out


def outline(mask: np.ndarray) -> list[tuple[float, float]]:
    """Boundary of a blob as a polygon (col, row), via shapely on its pixel squares."""
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union

    ys, xs = np.nonzero(mask)
    poly = unary_union([sbox(x - 0.5, y - 0.5, x + 0.5, y + 0.5) for x, y in zip(xs, ys)]).simplify(0.6)
    return list(poly.exterior.coords)[:-1]


def smooth(a: np.ndarray, k: int = 5) -> np.ndarray:
    if len(a) < k:
        return a
    pad = np.pad(a, k // 2, mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")


def main() -> int:
    im = np.asarray(Image.open(SRC).convert("RGB")).astype(float)
    tan, dark, bright, sat, mx = masks(im)
    M = {v: body(tan, v) for v in QUAD}

    # ---- side views: ground, hubs, body top, scale
    grey = (sat < 0.10) & (mx > 90) & (mx < 185)
    side = {}
    for v in ("sideA", "sideB"):
        r0, c0 = QUAD[v]
        g = grey[r0 + 330:r0 + 450, c0:c0 + Q]
        hubs = []
        for a, b in ((40, 250), (250, 480)):
            gy, gx = np.nonzero(g[:, a:b])
            hubs.append(gx.mean() + a)
        d = dark[r0:r0 + Q, c0:c0 + Q]
        ground = np.nonzero(d.any(1))[0].max() + 0.5
        m = M[v]
        tops = np.array([np.nonzero(m[:, c])[0][0] if m[:, c].any() else 999 for c in range(Q)])
        c = (hubs[0] + hubs[1]) / 2   # the flat top behind the turret: 30..80 % of the way from the centre to the rear hub
        h = (hubs[1] - hubs[0]) / 2
        a, b = (c + 0.3 * h, c + 0.8 * h) if v == "sideA" else (c - 0.8 * h, c - 0.3 * h)
        top = float(np.median(tops[int(a):int(b)]))
        side[v] = {"hubs": hubs, "ground": ground, "top": top, "front_left": v == "sideA"}
    S = DECK_TOP / np.mean([side[v]["ground"] - side[v]["top"] for v in side])

    def side_x(v: str, col: float) -> float:
        h = side[v]["hubs"]
        c = (h[0] + h[1]) / 2
        return (c - col) * S if side[v]["front_left"] else (col - c) * S

    def side_z(v: str, row: float) -> float:
        return (side[v]["ground"] - row) * S

    # silhouettes: front / rear extent per z, top per x, bottom per x (body only: nothing above the body top)
    zs = np.arange(56.0, DECK_TOP + 0.01, 0.5)
    xs = np.arange(-100.0, 100.01, 0.5)
    xf, xr, top, bot = [], [], [], []
    for v in side:
        m = M[v].copy()
        m[:int(round(side[v]["top"])) - 1, :] = False
        rows = np.arange(Q)
        f_, r_ = np.full(len(zs), np.nan), np.full(len(zs), np.nan)
        rz = side_z(v, rows)
        for i, z in enumerate(zs):
            row = int(round(np.interp(z, rz[::-1], rows[::-1])))
            c = np.nonzero(m[row])[0]
            if len(c):
                xa, xb = side_x(v, c[0]), side_x(v, c[-1])
                f_[i], r_[i] = max(xa, xb), min(xa, xb)
        xf.append(f_)
        xr.append(r_)
        t_, b_ = np.full(len(xs), np.nan), np.full(len(xs), np.nan)
        for i, x in enumerate(xs):
            h = side[v]["hubs"]
            c = (h[0] + h[1]) / 2
            col = int(round(c - x / S if side[v]["front_left"] else c + x / S))
            if 0 <= col < Q and m[:, col].any():
                rr = np.nonzero(m[:, col])[0]
                t_[i], b_[i] = side_z(v, rr[0]), side_z(v, rr[-1])
        top.append(t_)
        bot.append(b_)
    xf, xr, top, bot = (np.nanmean(np.array(a), axis=0) for a in (xf, xr, top, bot))
    hub_x = float(np.mean([abs(side_x(v, h)) for v in side for h in side[v]["hubs"]]))

    # ---- front and rear views: centre line, ground (set by the lens), half width per z, bottom per |y|
    lens = min(blobs("front", dark, M["front"], 200), key=lambda b: abs(b["col"] - Q / 2))
    fr_ground = lens["row"] + LENS_Z / S
    cols = {}
    for v in ("front", "rear"):
        m = M[v]
        mids = [(np.nonzero(m[r])[0][0] + np.nonzero(m[r])[0][-1]) / 2 for r in range(175, 255)]
        cols[v] = float(np.mean(mids))
    width, wf, wr, turret = [], [], [], []
    for v, acc in (("front", wf), ("rear", wr)):
        m = M[v]
        for z in zs:
            row = int(round(fr_ground - z / S))
            c = np.nonzero(m[row])[0]
            acc.append((c[-1] - c[0] + 1) / 2 * S if len(c) else np.nan)
    wf, wr = np.array(wf), np.array(wr)
    width = (wf + wr) / 2
    fb = []   # front view bottom edge: lowest body pixel per |y|
    m = M["front"]
    for y in np.arange(0.0, 76.0, 0.5):
        zz = []
        for sg in (1, -1):
            col = int(round(cols["front"] + sg * y / S))
            rr = np.nonzero(m[:, col])[0]
            if len(rr):
                zz.append((fr_ground - rr[-1]) * S)
        if zz:
            fb.append((float(y), float(np.mean(zz))))
    # turret: every view, rows between the red cap and the body top (it is round, so average them)
    tz = np.arange(DECK_TOP, 186.01, 0.5)
    for z in tz:
        rs = []
        for v in QUAD:
            m = M[v]
            if v.startswith("side"):
                row = int(round(side[v]["ground"] - z / S))
            else:
                row = int(round(fr_ground - z / S))
            c = np.nonzero(m[row])[0]
            if len(c):
                rs.append((c[-1] - c[0] + 1) / 2 * S)
        turret.append((float(z), float(np.median(rs)) if rs else None))

    # ---- features
    def fy(col: float) -> float:
        return (col - cols["front"]) * S

    def fz(row: float) -> float:
        return (fr_ground - row) * S

    lamp = min(blobs("front", bright, M["front"], 30), key=lambda b: abs(b["col"] - Q / 2))
    vents_f = sorted(blobs("front", dark, M["front"], 200), key=lambda b: b["col"])
    vents_f = [b for b in vents_f if abs(b["col"] - cols["front"]) > 60]
    left = [(fy(c), fz(r)) for c, r in outline(vents_f[0]["mask"])]
    right = [(-fy(c), fz(r)) for c, r in outline(vents_f[-1]["mask"])]
    vents_s = [b for b in blobs("sideA", dark, M["sideA"], 150) if b["row"] < 300]
    vside = [(side_x("sideA", c), side_z("sideA", r)) for c, r in outline(vents_s[0]["mask"])]
    lc = lens["col"] + QUAD["front"][1]   # the face recess is centred on the lens
    face = [((c - lc) * S, fz(r)) for c, r in FACE_LEFT]
    face[0] = (0.0, face[0][1])
    face[-1] = (0.0, face[-1][1])
    face = face + [(-y, z) for y, z in reversed(face[1:-1])]
    panel = [(side_x("sideA", c - 512), side_z("sideA", r)) for c, r in PANEL]
    rc = cols["rear"] + 512
    # rear view's lower panel (below the body outline: a separate tan area between the wheels): half width per z,
    # from the tan run through the centre column, upward from its lowest row
    r0, c0 = QUAD["rear"]
    rt = tan[r0:r0 + Q, c0:c0 + Q]
    cc = int(round(cols["rear"]))
    rear_low = []
    for z in np.arange(20.0, 62.01, 1.0):
        row = int(round(fr_ground - z / S))
        if not rt[row, cc]:
            continue
        lo = hi = cc
        while lo > 0 and rt[row, lo - 1]:
            lo -= 1
        while hi < Q - 1 and rt[row, hi + 1]:
            hi += 1
        rear_low.append((float(z), (hi - lo + 1) / 2 * S))
    smile = [((rc - c) * S, (fr_ground - r) * S) for c, r in SMILE_LEFT]

    rnd = lambda a, n=2: None if a is None or (isinstance(a, float) and np.isnan(a)) else round(float(a), n)
    data = {
        "source": "cad/concept/pod_concept.webp (owner's concept render, 2026-12-16), traced by cad/tools/trace_concept.py",
        "scale_mm_per_px": rnd(S, 5),
        "anchors": {"side_ground_rows": [rnd(side[v]["ground"], 1) for v in side], "side_top_rows": [rnd(side[v]["top"], 1) for v in side],
                    "front_ground_row_from_lens": rnd(fr_ground, 1), "front_centre_col": rnd(cols["front"], 1),
                    "rear_centre_col": rnd(cols["rear"], 1), "concept_hub_x": rnd(hub_x),
                    "side_centre_cols": [rnd((side[v]["hubs"][0] + side[v]["hubs"][1]) / 2, 2) for v in side]},
        "z": [rnd(z) for z in zs],
        "front_x": [rnd(a) for a in smooth(xf)],
        "rear_x": [rnd(a) for a in smooth(xr)],
        "half_width": [rnd(a) for a in smooth(width)],
        "half_width_front_view": [rnd(a) for a in wf],
        "half_width_rear_view": [rnd(a) for a in wr],
        "x": [rnd(x) for x in xs],
        "top_z": [rnd(a) for a in top],
        "bottom_z": [rnd(a) for a in smooth(bot, 3)],
        "front_bottom": [(rnd(y), rnd(z)) for y, z in fb],
        "turret_r": [(rnd(z), rnd(r)) for z, r in turret],
        "lens": {"y": rnd(fy(lens["col"])), "z": rnd(fz(lens["row"])), "d": rnd(lens["d"] * S)},
        "lamp": {"y": rnd(fy(lamp["col"])), "z": rnd(fz(lamp["row"])), "d": rnd(lamp["d"] * S), "ring_d": rnd(LAMP_RING_D * S)},
        "face": [(rnd(y), rnd(z)) for y, z in face],
        "vent_front": [(rnd(y), rnd(z)) for y, z in (left if len(left) >= len(right) else right)],
        "vent_front_other": [(rnd(y), rnd(z)) for y, z in (right if len(left) >= len(right) else left)],
        "vent_side": [(rnd(x), rnd(z)) for x, z in vside],
        "panel": [(rnd(x), rnd(z)) for x, z in panel],
        "smile": [(rnd(y), rnd(z)) for y, z in smile],
        "rear_low": [(rnd(z), rnd(w)) for z, w in rear_low],
    }
    OUT.write_text(json.dumps(data, indent=1))
    print(f"scale {S:.5f} mm/px; hubs at ±{hub_x:.1f} (real 48.5); lens z {data['lens']['z']} d {data['lens']['d']}; "
          f"lamp z {data['lamp']['z']} d {data['lamp']['d']} ring {data['lamp']['ring_d']}; wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
