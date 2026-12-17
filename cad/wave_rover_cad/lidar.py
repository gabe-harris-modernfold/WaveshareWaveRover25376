"""LDROBOT D500 LiDAR kit (STL-19P dTOF core in the LD19 housing) on a printed PETG adapter.

Dimensions: `params.Lidar`, from the LD19 datasheet drawing (hardware/datasheets/LD19_LDROBOT.pdf, p. 6–7).
Docs: docs/subsystems/sensors/d500-lidar.md.

Module frame (the sensor on its own): origin on the rotation axis at the underside of the ears (the mounting face),
+u toward the connector face, +v left of +u, w up. The single ear is at -u, the two side ears at ±v.

Two mounts, chosen by `payload.d500_mount`:
  roof   the adapter sits on the deck's flat front (solid aluminium, ahead of the top window) and is bolted through the
         two front Ø3.2 deck holes (x 61.725, y ±28) with M3 screws and nuts under the deck.
  plate  the adapter sits on the expansion plate's front and is bolted through the plate's Ø3.2 pair at u -72.45,
         v ±18.06 (world x ≈ 49.8, y ±18.06). The plate's Ø11 cross cut-out under the sensor passes the cable.
The LiDAR screws to the adapter with 3 × M2 (its ear holes are Ø2.5 with Ø4.46 counterbores) into heat-set inserts.
"""

from __future__ import annotations

import math

import cadquery as cq

from . import expansion_plate
from .geom import box, cyl, prism_xy, union_all
from .params import Params

BODY_C = (0.07, 0.07, 0.08, 1.0)
HEAD_C = (0.10, 0.10, 0.11, 1.0)
WINDOW_C = (0.20, 0.05, 0.08, 0.85)      # IR window band (dark red-black)
ADAPTER_C = (0.95, 0.55, 0.15, 1.0)      # PETG orange, like the motor shroud
PETG_DENSITY = 1.27

# plate-local (u, v) of the Ø3.2 pair the plate adapter bolts through (expansion_plate._HOLES)
_PLATE_BOLTS_UV = ((-72.45, 18.06), (-72.45, -18.06))


# ------------------------------------------------------------------ module geometry (sensor frame)
def ear_holes(p: Params) -> list[tuple[float, float]]:
    """(u, v) of the three ear holes: two side ears, then the single ear."""
    L = p.lidar
    u_single = L.body / 2 - (L.overall_v - L.ear_r)
    u_side = u_single + L.ear_to_single
    return [(u_side, L.ear_span / 2), (u_side, -L.ear_span / 2), (u_single, 0.0)]


def scan_above_base(p: Params) -> float:
    """Scan plane above the mounting face (ear underside)."""
    return p.lidar.height - p.lidar.window_below_top


def _tapered(sketch: cq.Sketch, z0: float, h: float, taper: float) -> cq.Shape:
    return cq.Workplane("XY", origin=(0, 0, z0)).placeSketch(sketch).extrude(h, taper=taper).val()


def module_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple, float]]:
    """The sensor in its own frame. {name: (shape, rgba, density g/cm³)}."""
    L = p.lidar
    body_h = L.height - L.head_h
    half = L.body / 2

    # fixed body: rounded square with a 2° draft
    body = _tapered(cq.Sketch().rect(L.body, L.body).vertices().fillet(L.body_r), 0, body_h, L.draft)
    # ears: a lobe round each hole, joined to the body by a neck the width of the lobe
    ears = []
    for u, v in ear_holes(p):
        ears.append(cyl(2 * L.ear_r, L.ear_t, (u, v, 0), (0, 0, 1)))
        if v == 0:
            ears.append(box((u - half + 1) / 2, 0, L.ear_t / 2, abs(u + half - 1), 2 * L.ear_r, L.ear_t))
        else:
            s = 1 if v > 0 else -1
            ears.append(box(u, s * (half - 1 + abs(v)) / 2, L.ear_t / 2, 2 * L.ear_r, abs(v) - half + 1, L.ear_t))
    body = union_all([body, *ears])
    for u, v in ear_holes(p):
        body = body.cut(cyl(L.hole_d, L.ear_t + 2, (u, v, -1), (0, 0, 1)))
        body = body.cut(cyl(L.cbore_d, L.cbore_depth + 1, (u, v, L.ear_t - L.cbore_depth), (0, 0, 1)))
    # ZH1.5 4P socket opening on the +u face
    face_u = half - L.connector_z * math.tan(math.radians(L.draft))
    body = body.cut(box(face_u, 0, L.connector_z, 8.0, L.connector_w, L.connector_h))

    # rotating head: Ø head_d at the top, widening downward at head_draft, rounded top, ring gap at the bottom,
    # IR window band all round
    z_head = body_h + L.head_gap
    h_head = L.height - z_head
    r_top = L.head_d / 2
    r_at = lambda z: r_top + (L.height - z) * math.tan(math.radians(L.head_draft))  # noqa: E731
    head = (cq.Workplane("XY", origin=(0, 0, z_head)).circle(r_at(z_head)).extrude(h_head, taper=L.head_draft)
            .faces(">Z").edges().fillet(L.head_fillet).val())
    neck = cyl(2 * r_at(z_head) - 3.0, L.head_gap + 0.2, (0, 0, body_h - 0.1), (0, 0, 1))
    z_win_c = L.height - L.window_below_top
    z_w0, z_w1 = z_win_c - L.window_below, min(z_win_c + L.window_above, L.height - L.head_fillet)
    band = cq.Solid.makeCone(r_at(z_w0) + 0.05, r_at(z_w1) + 0.05, z_w1 - z_w0, cq.Vector(0, 0, z_w0), cq.Vector(0, 0, 1))
    band = band.cut(cyl(2 * r_at(z_w1) - 1.2, z_w1 - z_w0 + 2, (0, 0, z_w0 - 1), (0, 0, 1)))
    head = union_all([head, neck]).cut(band)
    # density 0: the centre-of-mass estimate uses the datasheet mass (45 g) split in Stack.masses, not the solid volume
    return {
        "d500_body": (body, BODY_C, 0.0),
        "d500_head": (head, HEAD_C, 0.0),
        "d500_window": (band, WINDOW_C, 0.0),
    }


# ------------------------------------------------------------------ placement
def mount(p: Params) -> str:
    from .battery_holder import on_plate

    pl = p.payload
    m = pl.d500_mount
    if m == "auto":
        if pl.expansion_plate and pl.dfr0969 and on_plate(p):
            return "stack"
        return "plate" if pl.expansion_plate else "roof"
    if m not in ("roof", "plate", "stack"):
        raise ValueError(f"payload.d500_mount must be roof, plate, stack or auto, not {m!r}")
    if m in ("plate", "stack") and not pl.expansion_plate:
        raise ValueError(f"payload.d500_mount={m} needs payload.expansion_plate=true")
    return m


def surface_z(p: Params) -> float:
    """Top of whatever the adapter stands on (deck or plate). On the stack the printed deck is the adapter."""
    m = mount(p)
    if m == "stack":
        from . import stack

        return stack.deck_z(p)
    return expansion_plate.plate_top(p) if m == "plate" else p.chassis.deck_height


def pose(p: Params) -> tuple[float, float, float, float]:
    """(x, y, z of the sensor's mounting face, yaw of +u) in base_footprint."""
    pl, L = p.payload, p.lidar
    m = mount(p)
    if m == "stack":
        s = p.stack
        return s.lidar_x, s.lidar_y, surface_z(p) + s.deck_t + L.riser_h, s.lidar_yaw
    if m == "plate":
        x, y, yaw = pl.d500_plate_x, 0.0, pl.d500_plate_yaw
    else:
        x, y, yaw = pl.d500_x, pl.d500_y, pl.d500_yaw
    return x, y, surface_z(p) + L.adapter_t + L.riser_h, yaw


def to_world(p: Params, u: float, v: float) -> tuple[float, float]:
    x, y, _, yaw = pose(p)
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return x + u * c - v * s, y + u * s + v * c


def bolt_holes(p: Params) -> list[tuple[float, float]]:
    """World (x, y) of the two M3 bolts that hold the adapter down."""
    if mount(p) == "stack":
        from . import stack

        return stack.standoff_xy(p)
    if mount(p) == "plate":
        cx = expansion_plate.pattern_centre_x(p)
        return [(cx - u, -v) for u, v in _PLATE_BOLTS_UV]   # plate is turned 180°: x = cx - u, y = -v
    return sorted([(x, y) for x, y, d in p.chassis.deck_holes if abs(d - 3.2) < 1e-6 and x > 0], key=lambda q: q[1])


def scan_z(p: Params) -> float:
    """Scan plane height in base_footprint."""
    return pose(p)[2] + scan_above_base(p)


def laser_frame(p: Params) -> dict[str, float]:
    """URDF `laser` joint origin in base_link (metres, radians). The laser x axis is the sensor's 0° direction ⚠️."""
    x, y, _, yaw = pose(p)
    zero = math.radians(yaw + p.lidar.zero_deg)
    return {"x": round(x / 1000, 4), "y": round(y / 1000, 4), "z": round((scan_z(p) - p.wheels.axle_height) / 1000, 4),
            "yaw": round(math.atan2(math.sin(zero), math.cos(zero)), 4)}


def place(p: Params, shape: cq.Shape) -> cq.Shape:
    x, y, z, yaw = pose(p)
    return shape.rotate((0, 0, 0), (0, 0, 1), yaw).translate((x, y, z))


# ------------------------------------------------------------------ printed adapter (world frame)
def _hull(circles: list[tuple[float, float, float]], n: int = 48) -> list[tuple[float, float]]:
    from shapely.geometry import MultiPoint

    pts = [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for x, y, r in circles for k in range(n)]
    return list(MultiPoint(pts).convex_hull.exterior.coords)[:-1]


def adapter(p: Params) -> cq.Shape:
    """PETG adapter: a plate over the sensor footprint and the two bolt bosses, with an optional riser pad.

    Top face: 3 × M2 heat-set insert holes under the ears. Bolts: Ø3.4 through, counterbored for the M3 heads.
    """
    L = p.lidar
    z0 = surface_z(p)
    m = L.adapter_margin
    ears = [(*to_world(p, u, v), L.ear_r + m) for u, v in ear_holes(p)]
    corners = [(*to_world(p, su * (L.body / 2 - L.body_r), sv * (L.body / 2 - L.body_r)), L.body_r + 0.5)
               for su in (1, -1) for sv in (1, -1)]
    bosses = [(x, y, L.bolt_head_d / 2 + m) for x, y in bolt_holes(p)]
    base = prism_xy(_hull(ears + corners + bosses), z0, z0 + L.adapter_t)
    parts = [base]
    if L.riser_h > 0:
        parts.append(prism_xy(_hull(ears + corners), z0 + L.adapter_t - 0.1, z0 + L.adapter_t + L.riser_h))
    out = union_all(parts)
    z_top = z0 + L.adapter_t + L.riser_h
    for u, v in ear_holes(p):
        x, y = to_world(p, u, v)
        out = out.cut(cyl(L.insert_d, L.insert_depth + 1, (x, y, z_top - L.insert_depth), (0, 0, 1)))
    for x, y in bolt_holes(p):
        out = out.cut(cyl(L.bolt_d, L.adapter_t + 2, (x, y, z0 - 1), (0, 0, 1)))
        out = out.cut(cyl(L.bolt_head_d + 0.5, L.bolt_head_depth + 1, (x, y, z0 + L.adapter_t - L.bolt_head_depth), (0, 0, 1)))
    return out


def lidar_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple, float]]:
    out = {n: (place(p, s), c, d) for n, (s, c, d) in module_parts(p).items()}
    if mount(p) == "stack":
        from . import stack

        out.update(stack.stack_parts(p))
    else:
        out["d500_adapter"] = (adapter(p), ADAPTER_C, PETG_DENSITY)
    return out


# ------------------------------------------------------------------ checks
def fit_report(p: Params) -> dict:
    """Bolt clearance to the sensor body and, on the roof, whether the bolts and adapter are over deck metal."""
    L = p.lidar
    x0, y0, _, _ = pose(p)
    res: dict = {"mount": mount(p), "scan_z": round(scan_z(p), 2), "scan_above_surface": round(scan_z(p) - surface_z(p), 2),
                 "top_z": round(pose(p)[2] + L.height, 2), "laser_frame_base_link": laser_frame(p), "bolts": []}
    for x, y in bolt_holes(p):
        # distance from the M3 head edge to the body square (in the module frame)
        yaw = math.radians(pose(p)[3])
        du, dv = (x - x0) * math.cos(yaw) + (y - y0) * math.sin(yaw), -(x - x0) * math.sin(yaw) + (y - y0) * math.cos(yaw)
        gap_u, gap_v = abs(du) - L.body / 2, abs(dv) - L.body / 2
        gap = max(gap_u, gap_v) if min(gap_u, gap_v) < 0 else math.hypot(gap_u, gap_v)
        ear_gap = min(math.hypot(x - ex, y - ey) for ex, ey in (to_world(p, u, v) for u, v in ear_holes(p))) - L.ear_r
        res["bolts"].append({"x": round(x, 2), "y": round(y, 2), "head_to_body": round(gap - L.bolt_head_d / 2, 2),
                             "head_to_ear": round(ear_gap - L.bolt_head_d / 2, 2)})
    return res


def occlusion(p: Params, others: dict[str, "object"], band: float | None = None, max_range: float = 400.0) -> dict:
    """Which parts cut the scan plane, and over which bearings (degrees in base_footprint: 0 = +x, CCW positive).

    `others` maps part name -> trimesh mesh (world frame). Sections are taken at the scan plane and at ± `band`
    (default 2 mm: the beam's 0.5–2° pitch spread over the first ~60 mm). Only geometry within `max_range` of the
    axis is reported.
    """
    import numpy as np

    x0, y0, _, _ = pose(p)
    zc = scan_z(p)
    band = 2.0 if band is None else band
    blocked = []
    for name, mesh in others.items():
        if name.startswith("d500_"):
            continue
        lo, hi = mesh.bounds[:, 2]
        if hi < zc - band or lo > zc + band:
            continue
        pts = []
        for z in (zc - band, zc, zc + band):
            sec = mesh.section(plane_origin=(0, 0, z), plane_normal=(0, 0, 1))
            if sec is not None:
                pts.append(sec.vertices[:, :2])
        if not pts:
            continue
        q = np.vstack(pts) - (x0, y0)
        r = np.hypot(q[:, 0], q[:, 1])
        q, r = q[r < max_range], r[r < max_range]
        if not len(q):
            continue
        ang = np.degrees(np.arctan2(q[:, 1], q[:, 0]))
        mid = math.degrees(math.atan2(q[:, 1].mean(), q[:, 0].mean()))
        rel = (ang - mid + 180) % 360 - 180
        blocked.append({"part": name, "from_deg": round((mid + rel.min() + 180) % 360 - 180, 1),
                        "to_deg": round((mid + rel.max() + 180) % 360 - 180, 1), "width_deg": round(float(rel.max() - rel.min()), 1),
                        "nearest_mm": round(float(r.min()), 1),
                        "z_range": [round(float(lo), 1), round(float(hi), 1)]})
    blocked.sort(key=lambda b: b["from_deg"])
    return {"scan_z": round(zc, 2), "band_mm": band, "blocked": blocked,
            "clear_360": not blocked, "total_blocked_deg": round(sum(b["width_deg"] for b in blocked), 1)}
