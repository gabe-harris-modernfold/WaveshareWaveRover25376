"""DFRobot DFR0969 "2-Way 18650 Battery Holder" (a.k.a. "18650 Lithium Battery Shield"), for the roof of the rover.

Source: the dimension drawing and the two board-overview renders on https://www.dfrobot.com/product-2578.html, saved in
geometry/dfr0969/. DFRobot publishes no STEP, schematic or datasheet, so every number is read from those drawings.
Dimensions printed on the drawing are marked DWG; everything else is read off the pictures or assumed (⚠️).

Module frame: u along the 103.5 mm length (0 = the cell-contact end, 103.5 = the USB-A end), v across the 48 mm width
(0 = the LED/3V3 edge, 48 = the micro-USB / USB-C / 5V edge), w up from the top face of the PCB (the cell side).
The drawing is the top (cell-side) view, u to the right and v up. The module is built with the acrylic base underside
at w = -(post + acrylic + pcb), then moved to the roof by `place()`.
"""

from __future__ import annotations

import math

import cadquery as cq

from . import expansion_plate
from .geom import box, cyl, union_all
from .params import Params

ACRYLIC_C = (0.85, 0.85, 0.90, 0.45)
PCB_C = (0.06, 0.06, 0.07, 1.0)
TRAY_C = (0.10, 0.10, 0.11, 1.0)
CLIP_C = (0.78, 0.62, 0.25, 1.0)
STEEL_C = (0.75, 0.75, 0.78, 1.0)
CELL_C = (0.15, 0.30, 0.55, 1.0)
POST_C = (0.78, 0.62, 0.25, 1.0)
CHIP_C = (0.05, 0.05, 0.05, 1.0)
LED_C = (0.95, 0.95, 0.70, 1.0)

# density g/cm³ for the rough mass estimate
DENSITY = {"acrylic": 1.19, "pcb": 1.9, "tray": 1.05, "cell": 2.55, "metal": 7.8, "chip": 2.0}


def _rounded_plate(cx: float, cy: float, z0: float, lx: float, ly: float, t: float, r: float) -> cq.Shape:
    return (cq.Workplane("XY", origin=(cx, cy, z0)).rect(lx, ly).extrude(t).edges("|Z").fillet(r).val())


def mount_holes(p: Params) -> list[tuple[float, float]]:
    """The four mounting hole centres in the module frame centred on the board (x along u, y along v)."""
    h = p.holder
    return [(sx * h.hole_dx / 2, sy * h.hole_dy / 2) for sx in (1, -1) for sy in (1, -1)]


def _c(p: Params, u: float, v: float) -> tuple[float, float]:
    """Module (u, v) from the board corner -> frame centred on the board."""
    return u - p.holder.length / 2, v - p.holder.width / 2


def module_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple[float, float, float, float], float]]:
    """All bodies of the module in its own frame: origin at the board centre, z = 0 at the PCB top face.

    Returns {name: (shape, rgba, density)}.
    """
    h = p.holder
    L, W = h.length, h.width
    post_h, acr_t = stack(p)
    z_pcb_bot = -h.pcb_t
    z_post_bot = z_pcb_bot - post_h
    z_acr_bot = z_post_bot - acr_t
    out: dict[str, tuple[cq.Shape, tuple, float]] = {}

    # --- PCB -------------------------------------------------------------------------------------------------
    pcb = _rounded_plate(0, 0, z_pcb_bot, L, W, h.pcb_t, h.corner_r)
    cuts = []
    for x, y in mount_holes(p):
        cuts.append(cyl(h.hole_d, h.pcb_t + 2, (x, y, z_pcb_bot - 1), (0, 0, 1)))
    for k in range(h.n_headers):                     # 5 V row (v = 48 - row) and 3V3 row (v = row): "-" round, "+" square
        for v in (h.header_row, W - h.header_row):
            u0 = h.header_u0 + k * h.header_pitch
            for du in (0.0, h.header_pin_pitch):
                x, y = _c(p, u0 + du, v)
                cuts.append(cyl(h.header_hole_d, h.pcb_t + 2, (x, y, z_pcb_bot - 1), (0, 0, 1)))
    for u in h.tray_pin_u:
        x, y = _c(p, u, W / 2)
        cuts.append(cyl(h.tray_pin_d, h.pcb_t + 2, (x, y, z_pcb_bot - 1), (0, 0, 1)))
    for k in cuts:
        pcb = pcb.cut(k)
    out["dfr0969_pcb"] = (pcb, PCB_C, DENSITY["pcb"])

    # --- acrylic base (left off on the expansion plate unless dfr0969_plate_acrylic) and the four nut posts ----------
    if acr_t:
        acr = _rounded_plate(0, 0, z_acr_bot, L, W, acr_t, h.corner_r)
        for x, y in mount_holes(p):
            acr = acr.cut(cyl(h.hole_d, acr_t + 2, (x, y, z_acr_bot - 1), (0, 0, 1)))
        out["dfr0969_acrylic_base"] = (acr, ACRYLIC_C, DENSITY["acrylic"])
    posts = []
    for x, y in mount_holes(p):
        post = (cq.Workplane("XY", origin=(x, y, z_post_bot + 0.0)).polygon(6, h.post_af / math.cos(math.radians(30)))
                .extrude(post_h).val())
        posts.append(post.cut(cyl(h.post_bore, post_h + 2, (x, y, z_post_bot - 1), (0, 0, 1))))
    out["dfr0969_posts"] = (union_all(posts), POST_C, DENSITY["metal"])

    # --- cell-side parts ----------------------------------------------------------------------------------------------
    cy = [W / 2 + s * h.cell_pitch / 2 for s in (1, -1)]
    u_a, u_b = h.cell_u0, h.cell_u0 + h.cell_len
    zc = h.tray_floor + h.cell_d / 2 + h.cell_gap
    tx0, tx1 = h.tray_u
    tray = box(*_c(p, (tx0 + tx1) / 2, W / 2), (zc) / 2, tx1 - tx0, h.tray_w, zc)
    for v in cy:
        x0, y0 = _c(p, u_a - 0.8, v)
        tray = tray.cut(cyl(h.channel_d, h.cell_len + 1.6, (x0, y0, zc), (1, 0, 0)))
    out["dfr0969_cell_tray"] = (tray, TRAY_C, DENSITY["tray"])

    clips = []
    for v in cy:
        for u_lo, u_hi in ((h.clip_pos_u[0], h.clip_pos_u[1]), (h.clip_neg_u[0], h.clip_neg_u[1])):
            x, y = _c(p, (u_lo + u_hi) / 2, v)
            clips.append(box(x, y, h.clip_h / 2, u_hi - u_lo, h.clip_w, h.clip_h))
    out["dfr0969_cell_clips"] = (union_all(clips), CLIP_C, DENSITY["metal"])

    # USB-A output on the +u edge, flush with the board edge
    x, y = _c(p, L - h.usba_len / 2, W / 2)
    out["dfr0969_usb_a"] = (box(x, y, h.usba_h / 2, h.usba_len, h.usba_w, h.usba_h), STEEL_C, DENSITY["metal"])
    # HOLD/NORMAL and ON/OFF slide switches (body + lever)
    sw = []
    for u, v in h.switches:
        x, y = _c(p, u, v)
        sw.append(box(x, y, h.switch_h / 2, h.switch_l, h.switch_w, h.switch_h))
        sw.append(box(x, y, h.switch_h + 0.7, 2.4, 1.4, 1.4))
    out["dfr0969_switches"] = (union_all(sw), CHIP_C, DENSITY["chip"])

    # --- back (component) side: charge inputs, LEDs and the power chips ----------------------------------------------
    xu, yu = _c(p, h.usbc_u, W - h.usbc_l / 2 + h.port_overhang)
    xm, ym = _c(p, h.micro_u, W - h.micro_l / 2 + h.port_overhang)
    out["dfr0969_usb_c"] = (box(xu, yu, z_pcb_bot - h.usbc_h / 2, h.usbc_w, h.usbc_l, h.usbc_h), STEEL_C, DENSITY["metal"])
    out["dfr0969_micro_usb"] = (box(xm, ym, z_pcb_bot - h.micro_h / 2, h.micro_w, h.micro_l, h.micro_h), STEEL_C, DENSITY["metal"])
    chips = []
    for u, v, lx, ly, lz in h.back_chips:
        x, y = _c(p, u, v)
        chips.append(box(x, y, z_pcb_bot - lz / 2, lx, ly, lz))
    out["dfr0969_back_chips"] = (union_all(chips), CHIP_C, DENSITY["chip"])
    leds = []
    for i in range(4):
        x, y = _c(p, h.led_u0 + i * h.led_pitch, h.led_v)
        leds.append(box(x, y, z_pcb_bot - 0.3, 1.6, 0.8, 0.6))
    out["dfr0969_leds"] = (union_all(leds), LED_C, DENSITY["chip"])

    # --- the two 18650 cells (not supplied) ---------------------------------------------------------------------------
    if p.payload.dfr0969_cells:
        for i, v in enumerate(cy):
            x0, y0 = _c(p, u_a, v)
            out[f"dfr0969_cell_{i + 1}"] = (cyl(h.cell_d, h.cell_len, (x0, y0, zc), (1, 0, 0)), CELL_C, DENSITY["cell"])
    return out


def on_plate(p: Params) -> bool:
    """True when the holder sits on the expansion plate (both fitted and `dfr0969_on_plate`)."""
    return p.payload.expansion_plate and p.payload.dfr0969_on_plate


def on_carrier(p: Params) -> bool:
    """True when the holder stands on the printed carrier on the expansion plate (params.Stack.carrier)."""
    return on_plate(p) and p.stack.carrier


def stack(p: Params) -> tuple[float, float]:
    """(post height, acrylic thickness) under the PCB. On the expansion plate the acrylic base is left off by default
    and the posts stand straight on the plate (`dfr0969_plate_post_h`); on the roof it is the stock 8 mm posts + base."""
    h, pl = p.holder, p.payload
    if on_carrier(p):   # printed carrier (stack.carrier): its own posts, no acrylic base
        return p.stack.carrier_post_h, 0.0
    if on_plate(p):
        return pl.dfr0969_plate_post_h, h.acrylic_t if pl.dfr0969_plate_acrylic else 0.0
    return h.post_h, h.acrylic_t


def pose(p: Params) -> tuple[float, float, float, float]:
    """(x, y, z of the bottom of the stack, yaw) of the board centre in base_footprint.

    The stack bottom is the acrylic underside, or the post feet when the acrylic is left off. On the roof:
    `dfr0969_x/_y/_yaw`, `dfr0969_standoff` above the deck top. On the expansion plate: centred on the plate's flat
    body, long side along x (yaw 0, the only way the 48 mm width fits inside the plate's 60.4 mm), on the plate top.
    """
    pl = p.payload
    if on_plate(p):
        z = expansion_plate.plate_top(p) + (p.stack.carrier_t if on_carrier(p) else 0.0)
        return expansion_plate.plate_centre_x(p), 0.0, z, 0.0
    return pl.dfr0969_x, pl.dfr0969_y, p.chassis.deck_height + pl.dfr0969_standoff, pl.dfr0969_yaw


def place(p: Params, shape: cq.Shape) -> cq.Shape:
    """Module frame -> base_footprint (see `pose`), yaw about the board centre."""
    h = p.holder
    x, y, z_base, yaw = pose(p)
    z_acr_bot = -(h.pcb_t + sum(stack(p)))
    return shape.rotate((0, 0, 0), (0, 0, 1), yaw).translate((x, y, z_base - z_acr_bot))


def holder_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple, float]]:
    return {n: (place(p, s), c, d) for n, (s, c, d) in module_parts(p).items()}


def world_mount_holes(p: Params) -> list[tuple[float, float]]:
    """Mounting hole centres on the roof (base_footprint x, y)."""
    x0, y0, _, yaw = pose(p)
    th = math.radians(yaw)
    c, s = math.cos(th), math.sin(th)
    return [(x0 + x * c - y * s, y0 + x * s + y * c) for x, y in mount_holes(p)]


def roof_check(p: Params, screw_head_d: float = 6.0, edge_margin: float = 2.0) -> dict:
    """Are the four mounting holes over aluminium? The top window is acrylic: nothing can be screwed into it.

    Deck metal = the flat deck (|x| <= deck_length/2, |y| <= 66) minus the top-window opening (outlines.DECK_WINDOW).
    A hole passes when a disc of `screw_head_d` around it stays on metal, `edge_margin` clear of every edge.
    """
    from shapely.geometry import Point, Polygon

    from . import outlines

    c = p.chassis
    deck = Polygon([(-c.deck_length / 2, -c.deck_relief[2]), (c.deck_length / 2, -c.deck_relief[2]),
                    (c.deck_length / 2, c.deck_relief[2]), (-c.deck_length / 2, c.deck_relief[2])])
    metal = deck.difference(Polygon(outlines.DECK_WINDOW))
    res = []
    for x, y in world_mount_holes(p):
        disc = Point(x, y).buffer(screw_head_d / 2 + edge_margin)
        res.append({"x": round(x, 2), "y": round(y, 2), "on_metal": bool(metal.contains(disc)),
                    "clearance_to_edge": round(metal.exterior.distance(Point(x, y)) if metal.geom_type == "Polygon"
                                               else metal.boundary.distance(Point(x, y)), 2)})
    return {"holes": res, "all_on_metal": all(r["on_metal"] for r in res)}


def envelope(p: Params) -> dict[str, float]:
    """Height of the module above the deck top and above the ground (with cells if enabled), wherever it is mounted."""
    parts = holder_parts(p)
    zmax = max(s.BoundingBox().zmax for s, _, _ in parts.values())
    return {"top_above_deck": round(zmax - p.chassis.deck_height, 1), "top_above_ground": round(zmax, 1)}
