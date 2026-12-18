"""Printed motor shroud (PETG) that is also the motor bracket. Replaces the stock U-strap clamp.

Two parts per motor, both built for the left (+y) motor at x = 0 (the wheel's x), base_footprint z, like
``drivetrain.motor_parts``. Both are symmetric in x, so the same print fits all four corners (mirror_y for the
right side is the same part turned 180°).

HOOD: an inverted U channel over the motor, standing on the bottom plate.
  * flange (24.6 along x, same footprint as the stock clamp) with blind M2 pilots over the plate holes,
    screwed from below, so nothing passes through the roof
  * over the can: a channel rounded like the can (Ø12 with 10 mm flats). The gearbox plates are square
    12 × 10, so their corners stop against it: the motor cannot slide inboard
  * two crush ribs on the ceiling pinch the can when the screws are tightened (the stock clamp works by friction too)
  * behind the end cap: room for the solder joints (or the encoder PCB), closed end wall with a wire notch
  * outboard: a thin SLEEVE (0.6 side walls, 0.8 roof) that passes through the side-wall motor window
    (≈14.0 × 11.5, measured) and
    covers the open gear train up to ``sleeve_setback`` short of the gearbox face (the wheel rim is 0.05 mm
    beyond that face, so there is no room for an end plate)

BELLY CLIP: C channel that slides onto the sleeve from the outboard end (wheel off), lips over the sleeve roof,
legs down its sides and a floor under the gearbox where the bottom-plate ear (|y| 40.8) stops. The wheel keeps
it from sliding off.

Layout along |y| (default parameters, stock motor):
    9.1 end wall | 12.7 terminals | 15.7 end cap | 18.5 can | 33.5 rear plate | 35.8 hood end / sleeve |
    36-38 side wall | 40.8 plate ear end | 41.0 clip floor | 42.6 front plate | 43.6 sleeve end | 44.6 gearbox face
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, prism_xz, union_all
from .outlines import BOTTOM_PLATE
from .params import Params


def datums(p: Params) -> dict[str, float]:
    m, c, s = p.drivetrain, p.chassis, p.shroud
    zc = p.wheels.axle_height
    d: dict[str, float] = {"z0": p.plate_top, "zc": zc, "zb": zc - m.body_h / 2}
    d["y_front"] = m.gearbox_outer_y
    d["y_rp0"] = d["y_front"] - m.gearbox_len          # can front / gearbox rear
    d["y_can0"] = d["y_rp0"] - m.can_len
    d["y_cap0"] = d["y_can0"] - m.endcap_len
    if m.encoder:
        y_pcb = d["y_cap0"] - 0.8 - m.encoder_gap - 1.2 - 0.6
        d["y_back"] = y_pcb - 1.0 - 5.0                 # rear of the ZH1.5 connector
        oz = (m.encoder_width - m.body_h) / 2 * m.encoder_side
        d["z_enc_top"] = zc + oz + m.encoder_width / 2 + s.top_clr + 0.2
    else:
        d["y_back"] = d["y_cap0"] - m.terminal_len
    d["y_cav0"] = d["y_back"] - s.rear_gap              # inside face of the end wall
    d["y_end"] = d["y_cav0"] - s.wall                   # outside face of the end wall
    d["y_wall_in"] = c.tub_width / 2 - c.t
    d["y_wall_out"] = c.tub_width / 2
    d["y_hood1"] = d["y_wall_in"] - s.wall_gap
    d["y_sleeve1"] = d["y_front"] - s.sleeve_setback
    d["half_ch"] = m.body_w / 2 + s.clr                 # channel half-width
    d["z_ceil"] = zc + m.body_h / 2 + s.top_clr
    d["z_roof"] = d["z_ceil"] + s.wall
    d["z_sleeve_top"] = d["z_ceil"] + s.sleeve_roof
    d["half_sleeve"] = d["half_ch"] + s.sleeve_wall
    d["y_ear"] = max(y for _, y in BOTTOM_PLATE)       # end of the bottom-plate ear under the gearbox (40.8)
    return d


def _profile(half: float, z0: float, z1: float, ch: float) -> list[tuple[float, float]]:
    """x-z rectangle, bottom outer corners chamfered by ch (elephant-foot relief)."""
    return [(-half + ch, z0), (half - ch, z0), (half, z0 + ch), (half, z1), (-half, z1), (-half, z0 + ch)]


def hood(p: Params) -> cq.Shape:
    m, s = p.drivetrain, p.shroud
    d = datums(p)
    z0, zc, hc = d["z0"], d["zc"], d["half_ch"]
    ch = s.chamfer

    # ---- outer body
    hood_half = hc + s.wall
    body = [
        prism_xz(_profile(s.flange_len / 2, z0, z0 + s.flange_h, ch), s.flange_y0, d["y_hood1"]),
        prism_xz(_profile(hood_half, z0, d["z_roof"], ch), d["y_end"], d["y_hood1"]),
        prism_xz(_profile(d["half_sleeve"], z0, d["z_sleeve_top"], ch), d["y_hood1"] - 1.0, d["y_sleeve1"]),
    ]
    if m.encoder:  # taller box over the encoder PCB and connector
        body.append(prism_xz(_profile(hood_half, z0, d["z_enc_top"] + s.wall, ch), d["y_end"], d["y_cap0"] + 1.0))
    out = union_all(body)

    # ---- cavity (open at the bottom)
    zlo = z0 - 1.0
    y_round0, y_round1 = d["y_cap0"], d["y_rp0"] - 0.3   # rounded over end cap + can, square over the gearbox
    rect_gear = box(0, (y_round1 + d["y_sleeve1"] + 1) / 2, (zlo + d["z_ceil"]) / 2,
                    2 * hc, d["y_sleeve1"] + 1 - y_round1, d["z_ceil"] - zlo)
    rnd = cyl(2 * hc, y_round1 - y_round0, (0, y_round0, zc), (0, 1, 0)).intersect(
        box(0, (y_round0 + y_round1) / 2, (zlo + d["z_ceil"]) / 2, 2 * hc + 2, y_round1 - y_round0, d["z_ceil"] - zlo))
    z_back_top = d["z_enc_top"] if m.encoder else d["z_ceil"]
    back = box(0, (d["y_cav0"] + y_round0 + 0.01) / 2, (zlo + z_back_top) / 2,
               2 * hc, y_round0 + 0.01 - d["y_cav0"], z_back_top - zlo)
    out = out.cut(union_all([rect_gear, rnd, back]))

    # ---- crush ribs on the ceiling over the can (they bite into the can, by design)
    if s.crush_rib > 0:
        ribs = [box(sx * 2.2, (d["y_can0"] + 1.5 + d["y_rp0"] - 1.0) / 2, d["z_ceil"] - s.crush_rib / 2 + 0.05,
                    s.crush_rib_w, d["y_rp0"] - 1.0 - d["y_can0"] - 1.5, s.crush_rib + 0.1) for sx in (1, -1)]
        out = out.fuse(union_all(ribs))

    # ---- wire exit
    if m.encoder:
        w, h = s.enc_wire_slot
        top = d["z_enc_top"] + s.wall
        # through the end wall only (not into the roof behind it), open at the top so the cable drops in;
        # seal it after fitting the cable
        y0, y1 = d["y_end"] - 1.0, d["y_cav0"]
        out = out.cut(box(0, (y0 + y1) / 2, top - (s.wall + h) / 2 + 0.5, w, y1 - y0, s.wall + h + 1))
    else:
        w, h = s.wire_slot
        out = out.cut(box(0, (d["y_end"] + d["y_cav0"]) / 2, z0 - 1 + (h + 1) / 2,
                          w, d["y_cav0"] - d["y_end"] + 2, h + 1))

    # ---- air vents in the rear chamber (inside the tub)
    if s.vents:
        out = out.cut(_vents(p, d, z_back_top))

    # ---- blind M2 pilots over the bottom-plate holes, screwed from below
    for dx in sorted({dx for dx, _, _ in p.chassis.plate_holes}):
        for y in s.screw_rows:
            out = out.cut(cyl(s.pilot_d, s.pilot_depth + 1, (dx, y, z0 - 1), (0, 0, 1)))
    return out.clean()


def _vents(p: Params, d: dict[str, float], z_top: float) -> cq.Shape:
    """Louvre slots through the side walls and the end wall of the rear chamber (behind the motor: brushes,
    terminals, encoder). Each slot is slanted ``vent_angle`` so its outside opening is lower than its inside
    one. Every cutter is clipped to its own wall, so nothing else is touched."""
    s = p.shroud
    z0, hc, w = d["z0"], d["half_ch"], s.wall
    levels = []
    z = z0 + s.vent_z0
    while z <= z_top - s.vent_top_margin + 1e-6:
        levels.append(z)
        z += s.vent_pitch
    cutters = []
    # side walls: over the rectangular chamber only (not over the end cap, where the channel hugs the motor),
    # and clear of the flange
    y0, y1 = d["y_cav0"] + 0.5, min(d["y_cap0"] - 0.3, s.flange_y0 - 0.5)
    if y1 - y0 > 1.0:
        for sx in (1, -1):
            xw = sx * (hc + w / 2)
            wall_slab = box(xw, (y0 + y1) / 2, (z0 + z_top) / 2, w + 0.02, y1 - y0, z_top - z0)
            for zv in levels:
                slot = box(xw, (y0 + y1) / 2, zv, 8.0, y1 - y0, s.vent_h)
                slot = slot.rotate((xw, 0, zv), (xw, 1, zv), sx * s.vent_angle)   # outboard end down
                cutters.append(slot.intersect(wall_slab))
    # end wall: either side of the wire notch
    ye = (d["y_end"] + d["y_cav0"]) / 2
    x0, x1 = s.vent_end_x
    z_notch = d["z_enc_top"] - s.enc_wire_slot[1] if p.drivetrain.encoder else None
    for sx in (1, -1):
        xc = sx * (x0 + x1) / 2
        end_slab = box(xc, ye, (z0 + z_top) / 2, x1 - x0, d["y_cav0"] - d["y_end"] + 0.02, z_top - z0)
        for zv in levels:
            if z_notch is not None and zv + 1.5 > z_notch:
                continue
            slot = box(xc, ye, zv, x1 - x0, 8.0, s.vent_h)
            slot = slot.rotate((0, ye, zv), (1, ye, zv), s.vent_angle)          # inboard (outside) end down
            cutters.append(slot.intersect(end_slab))
    return union_all(cutters)


def belly_clip(p: Params) -> cq.Shape:
    s = p.shroud
    d = datums(p)
    hs = d["half_sleeve"]
    z0 = d["z0"]
    y0 = d["y_wall_out"] + s.clip_y0_gap
    y1 = d["y_sleeve1"]
    y_floor0 = d["y_ear"] + s.clip_plate_gap
    xi = hs + s.clip_clr                 # leg inner face
    xo = xi + s.clip_t                   # leg outer face
    z_floor_top = d["zb"] - s.clip_clr
    z_floor_bot = z_floor_top - s.clip_t
    z_lip0 = d["z_sleeve_top"] + s.clip_clr
    z_lip1 = z_lip0 + s.clip_t
    x_lip = hs - s.clip_hook

    # outboard of the plate ear: full C (floor under the gearbox, legs, lips over the sleeve roof)
    c_full = [(-xo, z_floor_bot), (xo, z_floor_bot), (xo, z_lip1), (x_lip, z_lip1), (x_lip, z_lip0), (xi, z_lip0),
              (xi, z_floor_top), (-xi, z_floor_top), (-xi, z_lip0), (-x_lip, z_lip0), (-x_lip, z_lip1), (-xo, z_lip1)]
    parts = [prism_xz(c_full, y_floor0, y1)]
    # over the plate ear: legs and lips only, kept above the plate
    zl = z0 + s.clip_plate_gap
    for sx in (1, -1):
        leg = [(xi, zl), (xo, zl), (xo, z_lip1), (x_lip, z_lip1), (x_lip, z_lip0), (xi, z_lip0)]
        parts.append(prism_xz([(sx * x, z) for x, z in leg], y0, y_floor0 + 0.5))
    return union_all(parts).clean()


def slot_plug(p: Params) -> cq.Shape:
    """Plug for the open middle of the bottom-plate tab slot under the gearbox (chassis.plate_slot). The wall tabs
    fill only the slot's ends, so floor dust otherwise reaches the gear train through it, shroud or not.

    Pushed in from below: a stem between the wall tabs (top just under the plate top, where the motor rests), crush
    ribs on its long faces, and a thin lip under the plate that covers the whole slot, the ends beside the tabs
    included (the tabs stop short of the plate's underside). Symmetric, so one print fits all four corners."""
    s, c = p.shroud, p.chassis
    sl, sw, sy = c.plate_slot
    pt, t = p.plate_top, c.t
    z_bot, z_top = pt - t, pt - s.plug_top_gap
    stem_l = 2 * (c.wall_tab[0] - s.plug_end_clr)
    stem_w = sw - 2 * s.plug_side_clr
    h = z_top - z_bot
    stem = cq.Workplane("XY").box(stem_l, stem_w, h).edges(">Z").chamfer(s.plug_lead).val()
    stem = stem.translate((0, sy, z_bot + h / 2))
    ribs = []
    rib_h = h - s.plug_lead - 0.2
    for x in s.plug_ribs_x:
        for side in (1, -1):
            yc = sy + side * (stem_w / 2 + s.plug_rib / 2 - 0.05)
            ribs.append(box(x, yc, z_bot + rib_h / 2, s.plug_rib_w, s.plug_rib + 0.1, rib_h))
    lip_l, lip_w = sl + 2 * s.plug_lip_margin, sw + 2 * s.plug_lip_margin
    lip = (cq.Workplane("XY").box(lip_l, lip_w, s.plug_lip_t).edges("|Z").fillet(s.plug_lip_r)
           .faces("<Z").edges().chamfer(min(0.3, s.plug_lip_t / 2)).val())
    lip = lip.translate((0, sy, z_bot - s.plug_lip_t / 2))
    return union_all([lip, stem, *ribs]).clean()


SHROUD_COLOR = (0.95, 0.55, 0.15, 1.0)   # PETG orange, so it stands out in renders
CLIP_COLOR = (0.20, 0.55, 0.90, 1.0)
PETG_DENSITY = 1.27
