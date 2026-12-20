"""Waveshare 0.91" SSD1306 OLED module (the owned board), in its own board frame. Dimensions: params.OLEDBoard.

Frame: origin midway between the two mounting holes, on the display face of the PCB, +z out of the display, +x along
the long side (glass driver end and connector at +x ⚠️). The PCB fills z -pcb_t..0; the glass stands on it, the
PH2.0 socket, plug, wire stubs and back parts hang below it.
"""

from __future__ import annotations

import cadquery as cq

from .geom import box, cyl, union_all
from .params import OLEDBoard, Params

PCB = (0.07, 0.07, 0.10, 1.0)       # black solder mask (owner photos)
GLASS = (0.10, 0.11, 0.13, 1.0)     # panel, dark when off
ACTIVE = (0.16, 0.20, 0.30, 1.0)    # active area, drawn slightly blue so it reads in the renders
DRIVER = (0.03, 0.03, 0.04, 1.0)    # black band over the driver end
FPC = (0.72, 0.45, 0.15, 1.0)       # polyimide flex
TAPE = (0.90, 0.90, 0.88, 1.0)
CONN = (0.93, 0.92, 0.88, 1.0)      # white PH housing
WIRE = (0.95, 0.95, 0.95, 1.0)
PART = (0.30, 0.25, 0.20, 1.0)


def hole_centres(b: OLEDBoard) -> list[tuple[float, float]]:
    """Mounting hole centres from the origin (= the board centre: holes are symmetric), seen from the display."""
    x = b.size[0] / 2 - b.hole_from_end
    return [(-x, 0.0), (x, 0.0)]


def active_centre(b: OLEDBoard) -> tuple[float, float]:
    return b.glass_x + b.active_dx, 0.0


def pin_positions(b: OLEDBoard) -> dict[str, tuple[float, float]]:
    """Socket pin centres seen from the display, -x to +x. ⚠️ The back silkscreen reads "3V…" at one end and what looks
    like "…CL" at the other; the middle two assume the same order as the driver's P1 header (3V3 GND SDA SCL)."""
    names = ("3V3", "GND", "SDA", "SCL")
    return {n: (b.conn_x + (i - 1.5) * 2.0, b.conn_y) for i, n in enumerate(names)}


def _rounded(w: float, h: float, z0: float, t: float, r: float) -> cq.Shape:
    return cq.Workplane("XY").workplane(offset=z0).rect(w, h).extrude(t).edges("|Z").fillet(r).val()


def board_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    b = p.oled
    w, h = b.size
    pcb = _rounded(w, h, -b.pcb_t, b.pcb_t, b.corner_r)
    for hx, hy in hole_centres(b):
        pcb = pcb.cut(cyl(b.hole_d, b.pcb_t + 2, (hx, hy, -b.pcb_t - 1), (0, 0, 1)))

    gx, gy, gt = b.glass
    z_glass = b.tape_t
    ax, ay = active_centre(b)
    x_drv = b.glass_x + gx / 2 - b.driver_strip / 2
    fw, ft = b.fpc
    x_glass_end = b.glass_x + gx / 2
    parts: dict[str, tuple[cq.Shape, tuple]] = {
        "oled_pcb": (pcb, PCB),
        "oled_tape": (box(b.glass_x, 0.0, b.tape_t / 2, gx - 1.0, gy - 1.0, b.tape_t), TAPE),
        "oled_glass": (box(b.glass_x, 0.0, z_glass + gt / 2, gx, gy, gt), GLASS),
        "oled_active": (box(ax, ay, z_glass + gt + 0.01, *b.active, 0.02), ACTIVE),
        "oled_driver_band": (box(x_drv, 0.0, z_glass + gt + 0.01, b.driver_strip, gy, 0.02), DRIVER),
        # flex: off the glass end, down onto the PCB (the photos show it bending at the driver end)
        "oled_fpc": (box(x_glass_end + ft / 2, 0.0, (z_glass + gt) / 2, ft, fw, z_glass + gt), FPC),
    }

    cl, cw, ch = b.conn
    z_back = -b.pcb_t
    parts["oled_socket"] = (box(b.conn_x, b.conn_y, z_back - ch / 2, cl, cw, ch), CONN)
    if b.plug:
        z_plug = z_back - ch - b.plug_above / 2
        parts["oled_plug"] = (box(b.conn_x, b.conn_y, z_plug, cl - 1.6, cw - 1.0, b.plug_above), CONN)
        z_wire = z_back - ch - b.plug_above
        parts["oled_wires"] = (union_all(cyl(b.wire_d, b.wire_stub, (x, y, z_wire), (0, 0, -1))
                                         for x, y in pin_positions(b).values()), WIRE)

    parts["oled_back_parts"] = (union_all(box(x, y, z_back - ph / 2, lx, ly, ph)
                                          for _, x, y, lx, ly, ph in b.back_parts), PART)
    return parts


def envelope(p: Params) -> dict:
    """Bounding box of the module in its frame (with the plug and wire stubs when drawn), and what a mount needs."""
    bb = union_all(s for s, _ in board_parts(p).values()).BoundingBox()
    b = p.oled
    back = max([b.conn[2]] + [ph for *_, ph in b.back_parts])
    return {
        "xmin": round(bb.xmin, 2), "xmax": round(bb.xmax, 2),
        "ymin": round(bb.ymin, 2), "ymax": round(bb.ymax, 2),
        "zmin": round(bb.zmin, 2), "zmax": round(bb.zmax, 2),
        "glass_face_above_pcb": round(b.tape_t + b.glass[2], 2),
        "socket_below_pcb_back": back,
        "hole_spacing": round(b.size[0] - 2 * b.hole_from_end, 2),
        "glass_window": [b.glass[0], b.glass[1]],
        "active_from_origin": [round(c, 2) for c in active_centre(b)],
    }
