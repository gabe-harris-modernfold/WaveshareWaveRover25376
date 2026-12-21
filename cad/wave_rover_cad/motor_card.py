"""Motor card box: printed PETG snap box for 4 × INA219 and the rear TB6612FNG module, in one flat layer on the bottom
plate under the UPS pack. Dimensions: params.MotorCard. Docs: docs/subsystems/drivetrain/motor-card.md.

World frame (base_footprint): x forward, y left, z up. Plan, inside the walls (front at the top):

        +y                                   -y
    front row:  INA FL      TB6612       INA FR
    rear row:   INA RL      (spare)      INA RR      <- fuse and the leads up to the driver board

Ears reach the inner hole column of all four motors (x ±39.2, |y| 20.1): M2 × 8 from below into bosses.
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, union_all
from .params import Params

BOX_C = (0.20, 0.45, 0.85, 1.0)      # printed PETG, blue like the other printed parts
LID_C = (0.30, 0.55, 0.90, 1.0)
INA_C = (0.10, 0.25, 0.60, 1.0)      # CJMCU blue
TB_C = (0.85, 0.30, 0.10, 1.0)       # red module
PART_C = (0.15, 0.15, 0.15, 1.0)
PETG_DENSITY = 1.27


def active(p: Params) -> bool:
    return p.motor_card.enabled


def post_xy(p: Params) -> list[tuple[float, float]]:
    """Inner hole column (toward the pack) at all four motors: x = ±(wheel x - 9.3), |y| = post_row_y."""
    wx = p.wheels.wheelbase / 2
    dxs = sorted({abs(dx) for dx, _, _ in p.chassis.plate_holes})
    y = p.motor_card.post_row_y
    assert any(abs(hy - y) < 1e-6 for _, hy, _ in p.chassis.plate_holes), "post_row_y must be a plate-hole row"
    x = wx - dxs[0]
    return [(sx * x, sy * y) for sx in (1, -1) for sy in (1, -1)]


def z_levels(p: Params) -> dict[str, float]:
    m = p.motor_card
    z = {"plate_top": p.plate_top}
    z["floor_bottom"] = p.plate_top + (p.electronics.ups_insulator if m.on_sheet else 0.0)
    z["floor_top"] = z["floor_bottom"] + m.floor_t
    z["pcb"] = z["floor_top"] + m.tail
    z["parts_top"] = z["pcb"] + m.pcb_t + max(m.ina_part_h, m.tb_part_h)
    z["wall_top"] = z["parts_top"] + m.clear      # lid underside
    z["lid_top"] = z["wall_top"] + m.lid_t
    z["pack_bottom"] = p.plate_top + p.electronics.ups_floor_gap
    return z


def inner(p: Params) -> tuple[float, float, float, float]:
    """Inside of the walls: (x0, x1, y0, y1), centred on the pack (electronics.ups_x)."""
    m = p.motor_card
    hx = m.ina[0] + m.row_gap / 2 + m.x_gap
    hy = (3 * m.ina[1] + 4 * m.board_gap) / 2
    cx = p.electronics.ups_x
    return cx - hx, cx + hx, -hy, hy


def outline(p: Params) -> tuple[float, float, float, float]:
    m = p.motor_card
    x0, x1, y0, y1 = inner(p)
    return x0 - m.wall, x1 + m.wall, y0 - m.wall, y1 + m.wall


def _rbox(x0, x1, y0, y1, z0, z1, r) -> cq.Shape:
    wp = cq.Workplane("XY").workplane(offset=z0).center((x0 + x1) / 2, (y0 + y1) / 2).rect(x1 - x0, y1 - y0).extrude(z1 - z0)
    if r > 0:
        wp = wp.edges("|Z").fillet(r)
    return wp.val()


def layout(p: Params) -> dict[str, tuple[str, float, float]]:
    """Board name -> (kind, centre x, centre y)."""
    m = p.motor_card
    cx = p.electronics.ups_x
    rx = m.row_gap / 2 + m.ina[0] / 2
    ry = m.ina[1] + m.board_gap
    return {"ina_fl": ("ina", cx + rx, ry), "ina_fr": ("ina", cx + rx, -ry), "tb6612": ("tb", cx + rx, 0.0),
            "ina_rl": ("ina", cx - rx, ry), "ina_rr": ("ina", cx - rx, -ry)}


def _ina_holes(cx, cy, p: Params):
    hx, hy = p.motor_card.ina_holes
    return [(cx + sx * hx / 2, cy + sy * hy / 2) for sx in (1, -1) for sy in (1, -1)]


def _exit_cut(p: Params, side: int, yc: float, w: float, depth_extra: float = 0.0) -> cq.Shape:
    m = p.motor_card
    z = z_levels(p)
    x0, x1, _, _ = outline(p)
    xw = x1 - m.wall / 2 if side > 0 else x0 + m.wall / 2
    z0 = z["floor_top"] + m.exit_floor
    h = z["wall_top"] - z0
    return box(xw, yc, z0 + h / 2 + 0.5, m.wall + 1 + depth_extra, w, h + 1)


def _snap_z(p: Params) -> float:
    return z_levels(p)["wall_top"] - p.motor_card.lip_h + 0.9


def tray(p: Params) -> cq.Shape:
    m = p.motor_card
    z = z_levels(p)
    x0, x1, y0, y1 = outline(p)
    ix0, ix1, iy0, iy1 = inner(p)
    shell = _rbox(x0, x1, y0, y1, z["floor_bottom"], z["wall_top"], m.corner_r)
    body = shell.cut(_rbox(ix0, ix1, iy0, iy1, z["floor_top"], z["wall_top"] + 1, max(m.corner_r - m.wall, 0)))
    extra = []
    # ears and bosses
    for x, y in post_xy(p):
        xe = x1 if x > 0 else x0
        extra.append(box((x + xe) / 2, y, z["floor_bottom"] + m.floor_t / 2, abs(x - xe) + 1.0, m.ear_w, m.floor_t))
        extra.append(cyl(m.boss_d, m.boss_h - (z["floor_bottom"] - z["plate_top"]), (x, y, z["floor_bottom"]), (0, 0, 1)))
    # board seats: pads + pegs under the INA219 corners; two ribs and four corner stops for the TB6612 (pin rows along x)
    for _, (kind, cx, cy) in layout(p).items():
        if kind == "ina":
            for x, y in _ina_holes(cx, cy, p):
                extra.append(cyl(m.pad_d, m.tail, (x, y, z["floor_top"]), (0, 0, 1)))
                extra.append(cyl(m.peg_d, m.tail + m.pcb_t + 0.5, (x, y, z["floor_top"]), (0, 0, 1)))
        else:
            for dy in (-4.0, 4.0):
                extra.append(box(cx, cy + dy, z["floor_top"] + m.tail / 2, m.tb[0] - 6.0, 1.2, m.tail))
            for sx in (1, -1):
                for sy in (1, -1):
                    extra.append(box(cx + sx * (m.tb[0] / 2 + 0.2 + 0.5), cy + sy * (m.tb[1] / 2 - 2.0),
                                     z["floor_top"] + (m.tail + m.pcb_t) / 2, 1.0, 2.5, m.tail + m.pcb_t))
    body = union_all([body, *extra])
    for x, y in post_xy(p):
        body = body.cut(cyl(m.pilot_d, m.pilot_depth, (x, y, z["plate_top"] - 0.01), (0, 0, 1)))
    for side, yc, w in m.exits:
        body = body.cut(_exit_cut(p, side, yc, w))
    for xw in (x0 + m.wall / 2, x1 - m.wall / 2):
        for ys in (m.snap_y, -m.snap_y):
            body = body.cut(box(xw, ys, _snap_z(p), m.wall + 1, m.snap[0] + 0.4, 1.2))
    return body


def lid(p: Params) -> cq.Shape:
    m = p.motor_card
    z = z_levels(p)
    x0, x1, y0, y1 = outline(p)
    ix0, ix1, iy0, iy1 = inner(p)
    parts = [_rbox(x0, x1, y0, y1, z["wall_top"], z["lid_top"], m.corner_r)]
    g = m.lip_clear
    for xi, sgn, side in ((ix0, 1, -1), (ix1, -1, 1)):
        xc = xi + sgn * (g + m.lip_t / 2)
        lip = box(xc, 0, z["wall_top"] - m.lip_h / 2, m.lip_t, (iy1 - iy0) - 2 * g, m.lip_h)
        for s2, yc, w in m.exits:                   # keep the exits open
            if s2 == side:
                lip = lip.cut(box(xc, yc, z["wall_top"] - m.lip_h / 2, m.lip_t + 1, w, m.lip_h + 1))
        parts.append(lip)
        for ys in (m.snap_y, -m.snap_y):
            parts.append(box(xi + sgn * g - sgn * m.snap[1] / 2, ys, _snap_z(p), m.snap[1] + 0.01, m.snap[0], 0.8))
    # hold-downs: rings over the INA219 pegs, ribs on the TB6612's two free edges, down to the PCB tops
    h = z["wall_top"] - (z["pcb"] + m.pcb_t)
    for _, (kind, cx, cy) in layout(p).items():
        if kind == "ina":
            for x, y in _ina_holes(cx, cy, p):
                ring = cyl(m.pad_d, h, (x, y, z["pcb"] + m.pcb_t), (0, 0, 1))
                ring = ring.cut(cyl(m.peg_d + 0.5, 1.0, (x, y, z["pcb"] + m.pcb_t - 0.01), (0, 0, 1)))
                parts.append(ring)
        else:
            for sx in (1, -1):
                parts.append(box(cx + sx * (m.tb[0] / 2 - 0.8), cy, z["pcb"] + m.pcb_t + h / 2, 1.2, 6.0, h))
    return union_all(parts)


def boards(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    """Simple stand-ins: PCB slab plus a block for the tallest parts (kept clear of the edges)."""
    m = p.motor_card
    zb = z_levels(p)["pcb"]
    out = {}
    for name, (kind, cx, cy) in layout(p).items():
        if kind == "ina":
            pcb = box(cx, cy, zb + m.pcb_t / 2, m.ina[0], m.ina[1], m.pcb_t)
            for x, y in _ina_holes(cx, cy, p):
                pcb = pcb.cut(cyl(m.ina_hole_d, m.pcb_t + 1, (x, y, zb - 0.5), (0, 0, 1)))
            out[f"motor_card_{name}"] = (pcb, INA_C)
            out[f"motor_card_{name}_parts"] = (box(cx, cy, zb + m.pcb_t + m.ina_part_h / 2, 9.0, 8.0, m.ina_part_h), PART_C)
        else:
            out[f"motor_card_{name}"] = (box(cx, cy, zb + m.pcb_t / 2, m.tb[0], m.tb[1], m.pcb_t), TB_C)
            out[f"motor_card_{name}_parts"] = (box(cx, cy, zb + m.pcb_t + m.tb_part_h / 2, m.tb[0] - 6.0, m.tb[1] - 6.0,
                                                   m.tb_part_h), PART_C)
    return out


def parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    out = {"motor_card_tray": (tray(p), BOX_C), "motor_card_lid": (lid(p), LID_C)}
    out.update(boards(p))
    return out
