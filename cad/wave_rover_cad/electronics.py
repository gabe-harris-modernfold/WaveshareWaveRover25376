"""Driver board, UPS module, 40-pin header, rear panel (antenna, DC jack, switch, spare SMA caps), optional Pi Zero 2 W."""

from __future__ import annotations

import functools
import math

import cadquery as cq

from .chassis import rear_panel_point
from .geom import box, cyl, plane_hole, union_all
from .params import REPO_ROOT, Params


@functools.lru_cache(maxsize=4)
def _step(path: str) -> cq.Shape | None:
    f = REPO_ROOT / path
    if not f.exists() or f.stat().st_size < 1000:  # missing, or a Git LFS pointer file
        return None
    return cq.importers.importStep(str(f)).val()


@functools.lru_cache(maxsize=4)
def _step_coloured(path: str) -> tuple[tuple[cq.Shape, tuple[float, float, float] | None], ...] | None:
    """Every leaf shape of a STEP file with its colour (the part's own, or the nearest assembly colour above it)."""
    f = REPO_ROOT / path
    if not f.exists() or f.stat().st_size < 1000:
        return None
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Quantity import Quantity_Color
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDF import TDF_Label, TDF_LabelSequence
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_ColorTool, XCAFDoc_DocumentTool

    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    reader = STEPCAFControl_Reader()
    reader.SetColorMode(True)
    if reader.ReadFile(str(f)) != IFSelect_RetDone:
        return None
    reader.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())

    def colour(lab):
        c = Quantity_Color()
        for kind in (XCAFDoc_ColorSurf, XCAFDoc_ColorGen):
            if XCAFDoc_ColorTool.GetColor_s(lab, kind, c):
                return c.Red(), c.Green(), c.Blue()
        return None

    out = []

    def walk(lab, loc, inherited):
        c = colour(lab) or inherited
        if st.IsReference_s(lab):
            ref = TDF_Label()
            st.GetReferredShape_s(lab, ref)
            walk(ref, loc.Multiplied(st.GetLocation_s(lab)), c)
        elif st.IsAssembly_s(lab):
            seq = TDF_LabelSequence()
            st.GetComponents_s(lab, seq)
            for i in range(1, seq.Length() + 1):
                walk(seq.Value(i), loc, c)
        else:
            subs = TDF_LabelSequence()
            st.GetSubShapes_s(lab, subs)
            c = c or next((x for x in (colour(subs.Value(i)) for i in range(1, subs.Length() + 1)) if x), None)
            out.append((cq.Shape.cast(st.GetShape_s(lab).Moved(loc)), c))

    seq = TDF_LabelSequence()
    st.GetFreeShapes(seq)
    for i in range(1, seq.Length() + 1):
        walk(seq.Value(i), TopLoc_Location(), None)
    return tuple(out)


def board_pattern_centre(p: Params) -> tuple[float, float]:
    xs = [h[0] for h in p.chassis.deck_csk_holes[:4]]
    ys = [h[1] for h in p.chassis.deck_csk_holes[:4]]
    return (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2


# Colours as on the product photos (docs/images/general-driver-for-robots): black solder mask, white JST/XH housings,
# tinned ESP32 shield. The vendor STEP colours its parts, but its PCB is green and its connectors cream
BOARD_COLORS = {
    "driver_board": (0.07, 0.07, 0.08, 1.0),              # PCB, matte black
    "driver_board_connectors": (0.93, 0.92, 0.87, 1.0),   # JST PH / XH / ZH housings, white
    "driver_board_metal": (0.76, 0.77, 0.79, 1.0),        # ESP32 shield, USB-C shells, switch frame
    "driver_board_pins": (0.85, 0.68, 0.30, 1.0),         # header pins and pads, gold
    "driver_board_ics": (0.03, 0.03, 0.035, 1.0),         # ICs, inductor bodies, black parts
    "driver_board_smd": (0.60, 0.58, 0.54, 1.0),          # passives, LEDs, small parts
}


def _board_bin(c: tuple[float, float, float] | None) -> str:
    """Which BOARD_COLORS group a vendor STEP colour goes in."""
    if c is None:
        return "driver_board_smd"
    r, g, b = c
    if r < 0.05 and 0.15 < g < 0.3 and b < 0.05:                      # STEP PCB green
        return "driver_board"
    if (r > 0.95 and g > 0.95 and b > 0.7) or (abs(r - 0.75) < 0.02 and abs(g - 0.75) < 0.02 and abs(b - 0.75) < 0.02):
        return "driver_board_connectors"                               # cream / light-grey housings, white
    if r > 0.9 and g > 0.6 and b < 0.4 or (r > 0.9 and g > 0.7 and b < 0.35):
        return "driver_board_pins"                                     # gold and yellow (solder)
    if max(c) - min(c) < 0.04 and 0.45 < r < 0.85:
        return "driver_board_metal"                                    # neutral greys: tinned metal
    if (r + g + b) / 3 < 0.4:
        return "driver_board_ics"
    return "driver_board_smd"


def driver_board_parts(p: Params) -> tuple[dict[str, tuple[cq.Shape, tuple]], bool]:
    """General Driver for Robots, components facing down, non-component face at deck_underside - standoff.
    Returns {part name: (shape, colour)}; "driver_board" is the PCB."""
    e = p.electronics
    z_face = p.deck_underside - e.board_standoff
    cx, cy = board_pattern_centre(p)
    vendor = _step_coloured(e.driver_board_step) if e.use_vendor_step else None
    if vendor:
        # STEP frame: PCB 0..65 × 0..65, z -0.41..0, components +z, holes at (3.5|52.5, 3.5|61.5).
        # Turn it over (180° about the (1,-1,0) axis: x -> -y, y -> -x, z -> -z) and put the hole-pattern
        # centre (28, 32.5) on the deck pattern centre.
        t = cq.Vector(cx + 32.5, cy + 28.0, z_face - 0.41)
        groups: dict[str, list[cq.Shape]] = {}
        for shape, c in vendor:
            groups.setdefault(_board_bin(c), []).extend(shape.Solids())
        return {name: (cq.Compound.makeCompound(sols).rotate((0, 0, 0), (1, -1, 0), 180).translate(t), BOARD_COLORS[name])
                for name, sols in groups.items() if sols}, True
    s, m = e.board_size, e.board_hole_margin
    # header-side margin is the wide one: holes span 49 (y) × 58 (x)
    bx = cx  # 58 pitch along x, margins 3.5 both ends
    by = cy - (s / 2 - m - 24.5)  # 3.5 on one side, 12.5 on the header side (-y)
    pcb = box(bx, by, z_face - e.board_t / 2, s, s, e.board_t)
    # the header-side edge passes the side wall's inside face only through the wall window: outside it the vendor
    # PCB is cut back to |y| 35.8 (vendor STEP: full edge from window start + 2.57 to window end - 2.55)
    wx0, wx1 = p.chassis.wall_window[:2]
    y_cut = by - s / 2 + 1.2
    for xa, xb in ((bx - s / 2 - 1, wx0 + 2.57), (wx1 - 2.55, bx + s / 2 + 1)):
        pcb = pcb.cut(box((xa + xb) / 2, (by - s / 2 - 1 + y_cut) / 2, z_face - e.board_t / 2, xb - xa, y_cut - by + s / 2 + 1, e.board_t + 2))
    for x, y, _, _ in p.chassis.deck_csk_holes[:4]:
        pcb = pcb.cut(cyl(3.0, e.board_t + 2, (x, y, z_face - e.board_t - 1), (0, 0, 1)))
    esp32 = box(bx + 5, by + 8, z_face - e.board_t - 1.6, 25.5, 18, 3.2)
    return {"driver_board": (pcb, BOARD_COLORS["driver_board"]),
            "driver_board_metal": (esp32, BOARD_COLORS["driver_board_metal"])}, False


def gpio_header(p: Params) -> cq.Shape:
    """Female 2×20 header (14 mm, up through the deck slot) on the board's male header.

    With the vendor board STEP the male pins and their 1.1 mm plastic base are part of the board, so the female
    header starts on that base and has a through hole at each vendor pin."""
    e, c = p.electronics, p.chassis
    z_face = p.deck_underside - e.board_standoff
    hx, hy, hl, hw = c.header_slot
    groups, vendor = driver_board_parts(p)
    z0 = z_face
    pins = [(hx - 24.13 + i * 2.54, hy - 1.27 + j * 2.54) for i in range(20) for j in range(2)]
    if vendor:
        found = []
        for s in (so for shape, _ in groups.values() for so in shape.Solids()):
            bb = s.BoundingBox()
            if bb.xlen < 1.3 and bb.ylen < 1.3 and bb.zlen > 8 and abs(bb.center.x - hx) < 27 and abs(bb.center.y - hy) < 4:
                found.append((bb.center.x, bb.center.y))
        if found:
            pins = found
            z0 = z_face + 1.1
    body = box(hx, hy, (z0 + z_face + e.header_height) / 2, 50.8, 5.08, z_face + e.header_height - z0)
    for x, y in pins:
        body = body.cut(box(x, y, z_face + e.header_height / 2, 1.3, 1.3, e.header_height + 4))
    return body.clean()


# UPS Module 3S colours: black PCB and black cell holder, white XH2.54 sockets (product photos
# docs/images/ups-module-3s, owner's note 2026-12-16), cells as in the rover photo (LG INR18650MJ1, green)
UPS_COLORS = {
    "ups_module": (0.06, 0.06, 0.07, 1.0),             # PCB, black
    "ups_module_holder": (0.04, 0.04, 0.045, 1.0),     # cell holder moulding, black
    "ups_module_xh": (0.93, 0.92, 0.87, 1.0),          # 4 × XH2.54 sockets (5V, BAT, SWITCH, INPUT), white
    "ups_module_end": (0.10, 0.10, 0.11, 1.0),         # BOOT button, I²C header end
    "ups_module_contacts": (0.76, 0.77, 0.79, 1.0),    # cell spring contacts, nickel
    "ups_module_cells": (0.33, 0.62, 0.25, 1.0),       # 3 × 18650
}


def _ups_holder(e) -> dict[str, cq.Shape]:
    """3 × 18650 holder in the vendor STEP frame (PCB underside at z 0, holder down to -ups_cell_drop, cells along y).
    Full 77.8 × 60 rectangle; end walls and corners full height, long side walls cut down in the middle so the cells
    show (product photos, power/README "Holder and connector layout"). Wall thicknesses and the cut depth ⚠️ (photos)."""
    lx, ly = e.ups_holder
    d = e.ups_cell_drop
    base_t, end_t, side_t, cut_half, cut_depth = 1.5, 3.0, 1.2, 22.0, 9.0
    holder = box(0, 0, -d / 2, lx, ly, d)
    holder = holder.cut(box(0, 0, -(base_t + d + 1) / 2, lx - 2 * side_t, ly - 2 * end_t, d + 1 - base_t))
    holder = holder.cut(box(0, 0, -(cut_depth + d + 1) / 2, lx + 2, 2 * cut_half, d + 1 - cut_depth))
    pitch, cell_d, cell_l = 19.4, 18.4, 65.0
    zc = -base_t - cell_d / 2 - 0.3
    y_in = ly / 2 - end_t
    ribs = [box(sx * pitch / 2, sy * (y_in - 3), -d / 2, 1.0, 6, d) for sx in (-1, 1) for sy in (-1, 1)]
    holder = union_all([holder, *ribs])
    contacts = [box(x, sy * (y_in - 0.4), zc, 7.0, 0.6, 9.0) for x in (-pitch, 0, pitch) for sy in (-1, 1)]
    cells = [cyl(cell_d, cell_l, (x, -cell_l / 2, zc), (0, 1, 0)) for x in (-pitch, 0, pitch)]
    return {"ups_module_holder": holder, "ups_module_contacts": union_all(contacts),
            "ups_module_cells": cq.Compound.makeCompound(cells)}


def ups_parts(p: Params) -> tuple[dict[str, tuple[cq.Shape, tuple]], bool]:
    """UPS Module 3S with 3 × 18650, cells down, on an insulating sheet on the bottom plate (⚠️ position).
    Returns {part name: (shape, colour)}; "ups_module" is the PCB. The vendor STEP is one solid whose cell holder is a
    plain block, so only its PCB and the two end strips (XH sockets, BOOT / header) are used; the holder and cells are
    drawn here. The XH end faces the rear (toward the rear-panel switch and jack ⚠️, power/README)."""
    e = p.electronics
    d = e.ups_cell_drop
    local: dict[str, cq.Shape] = _ups_holder(e)
    vendor = _step(e.ups_step) if e.use_vendor_step else None
    lx, ly = e.ups_size[1], e.ups_size[0]          # STEP frame: 60 across x, 93 along y
    y_end = e.ups_holder[1] / 2
    if vendor is not None:
        local["ups_module"] = vendor.intersect(box(0, 0, 5, lx + 2, ly + 2, 10))
        local["ups_module_xh"] = vendor.intersect(box(0, -(y_end + ly / 2) / 2, -d / 2 - 0.01, lx + 2, ly / 2 - y_end, d))
        local["ups_module_end"] = vendor.intersect(box(0, (y_end + ly / 2) / 2, -d / 2 - 0.01, lx + 2, ly / 2 - y_end, d))
    else:
        pcb = box(0, 0, 0.8, lx, ly, 1.6)
        for sx in (-1, 1):
            for sy in (-1, 1):
                pcb = pcb.cut(cyl(3.0, 4, (sx * 23, sy * 43, -1), (0, 0, 1)))
        local["ups_module"] = pcb
        local["ups_module_xh"] = union_all([box(x, -43, -3.25, 7.4, 5.6, 6.5) for x in (-13.5, -4.5, 4.5, 13.5)])
    # STEP frame -> chassis: turn -90° about z (STEP -y, the XH end, goes to -x, the rear), cell side down, the holder
    # ups_floor_gap above the bottom plate (it hangs from the structure above, owner 2026-12-21)
    z0 = p.plate_top + max(e.ups_floor_gap, e.ups_insulator) + d
    return {name: (s.rotate((0, 0, 0), (0, 0, 1), -90).translate((e.ups_x, 0, z0)), UPS_COLORS[name])
            for name, s in local.items()}, vendor is not None


def insulator(p: Params) -> cq.Shape:
    """Insulating sheet on the bottom plate, cut to the clear length between the motor clamps."""
    e = p.electronics
    lx, ly = e.ups_size
    clear = p.wheels.wheelbase - p.drivetrain.clamp_len - 0.4
    return box(e.ups_x, 0, p.plate_top + e.ups_insulator / 2, min(lx - 10, clear), ly, e.ups_insulator)


def rear_items(p: Params) -> dict[str, cq.Shape]:
    """Panel parts: a body through the hole (0.1 mm clearance, D-shaped where the hole is), a 1 mm flange on the
    outside face and the part sticking out."""
    e, c = p.electronics, p.chassis
    holes = {round(y, 2): (d, flat) for y, d, flat in c.rear_holes}
    out = {}
    for y, h, name in e.rear_items:
        d, flat = holes[round(y, 2)]
        pt, n, u, v = rear_panel_point(p, y)
        shank = plane_hole(d - 0.2, pt - n * 3.0, u, v, max(flat - 0.1, 0.0), depth=2.99)
        flange = cyl(d + 2.0, 1.0, pt + n * 0.01, n)
        body = cyl(d * 0.8, h, pt + n * 1.0, n)
        out[name] = union_all([shank, flange, body])
    return out


def antenna(p: Params) -> cq.Shape:
    e = p.electronics
    pt, ns, u, v = rear_panel_point(p, e.antenna_y)
    a = math.radians(e.antenna_tilt)
    n = cq.Vector(-math.sin(a), 0, math.cos(a))
    hole = {round(y, 2): (d, flat) for y, d, flat in p.chassis.rear_holes}[round(e.antenna_y, 2)]
    # SMA bulkhead: D-shaped thread through the hole, nut on the outside (lifted 0.2 so the 1.8° tilt clears the face)
    shank = plane_hole(hole[0] - 0.2, pt - ns * 3.0, u, v, max(hole[1] - 0.1, 0.0), depth=2.99)
    pt = pt + n * 0.2
    base = union_all([shank, cyl(e.antenna_base_d, e.antenna_base_h, pt, n)])
    tip = pt + n * (e.antenna_base_h + e.antenna_len)
    rod = cyl(e.antenna_d, e.antenna_len, pt + n * e.antenna_base_h, n)
    cap = cq.Solid.makeSphere(e.antenna_d / 2, tip)
    return union_all([base, rod, cap])


def pi_zero(p: Params) -> cq.Shape:
    """Raspberry Pi Zero 2 W (65 × 30), upside down on the driver board's 40-pin header (⚠️ gap)."""
    e, c = p.electronics, p.chassis
    hx, hy, _, _ = c.header_slot
    z_header_top = p.deck_underside - e.board_standoff + e.header_height
    z_pcb = z_header_top + p.payload.pi_zero_gap
    # Pi header row centre is 3.5 mm from the long edge; the board extends toward +y (deck centre)
    cy = hy - 3.5 + 15.0
    pcb = box(hx, cy, z_pcb + 0.5, 65, 30, 1.0)
    for sx in (1, -1):
        for sy in (1, -1):
            pcb = pcb.cut(cyl(2.75, 3, (hx + sx * 29, cy + sy * 11.5, z_pcb - 1), (0, 0, 1)))
    soc = box(hx, cy, z_pcb - 0.6, 15, 15, 1.2)          # RP3A0 package, on the (now lower) top side
    return union_all([pcb, soc])
