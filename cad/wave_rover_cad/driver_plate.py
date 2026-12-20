"""Driver plate: printed PETG plate on the four brass standoffs in the deck's 86 × 58 expansion-plate holes, carrying
the General Driver for Robots and the I²C expansion board in front of it. Dimensions: params.DriverPlate.

World frame (base_footprint). The board is mounted as stock, only higher: components DOWN (toward the plate), the 2 × 20
headers' male pins UP (the vendor STEP has them on the non-component face), host header on the rover's right (-y).
That is the vendor STEP turned over the same way as electronics.driver_board_parts: STEP x -> -y, y -> -x, z -> -z, so
the two USB-C ports are on the board's FRONT edge, under it, and the I²C board sits far enough ahead to leave room
for a USB-C plug.
"""

from __future__ import annotations

import math

import cadquery as cq

from . import electronics, i2c_hub
from .geom import box, cyl, union_all
from .params import Params

PLATE_C = (0.20, 0.45, 0.85, 1.0)     # printed PETG, blue like the other printed parts
PI_C = (0.10, 0.35, 0.18, 1.0)
PETG_DENSITY = 1.27

_STEP_HOLES = [(3.5, 3.5), (52.5, 3.5), (3.5, 61.5), (52.5, 61.5)]   # vendor STEP, board frame 0..65
_STEP_T = 0.41                                                       # the STEP's PCB solid: z -0.41..0
_HOST_ROWS = (51.32, 53.86)     # vendor STEP x of the host (Raspberry Pi) header's two pin rows; pins at y 8.11 + 2.54 i
_HEADER2_ROWS = (60.02, 62.56)  # second 2 × 20 footprint ("Header 2", alt host), outboard of it
_USB_C = ((25.1, 34.6), (39.4, 49.0))   # vendor STEP x extent of the two USB-C sockets, on the y = 0 edge (fronts at y -0.9)


def active(p: Params) -> bool:
    return p.driver_plate.enabled


def standoff_xy(p: Params) -> list[tuple[float, float]]:
    """The four expansion-plate holes in the deck (Ø2.05): x 6.365 / -51.635, y ±43."""
    return [(x, y) for x, y, d in p.chassis.deck_holes if abs(d - 2.05) < 1e-6]


def z_levels(p: Params) -> dict[str, float]:
    d = p.driver_plate
    z0 = p.chassis.deck_height + d.standoff_h
    top = z0 + d.t
    comp = top + d.board_post_h          # component face, facing down, on the posts
    return {"deck_top": p.chassis.deck_height, "plate_bottom": z0, "plate_top": top, "board_component_face": comp,
            "board_top_face": comp + _STEP_T, "hub_pcb_bottom": top + d.hub_post_h,
            "hub_face": top + d.hub_post_h + p.i2c_hub.pcb_t}


def _to_world(p: Params, x: float, y: float) -> tuple[float, float]:
    """Vendor STEP board frame (x, y) -> world, components down."""
    d = p.driver_plate
    return d.board_x + 32.5 - y, d.board_y + 32.5 - x


def board_holes(p: Params) -> list[tuple[float, float]]:
    return [_to_world(p, x, y) for x, y in _STEP_HOLES]


def usb_c_front_x(p: Params) -> float:
    return _to_world(p, 0.0, -0.9)[0]


def usb_c_y(p: Params) -> list[tuple[float, float]]:
    return [tuple(sorted(_to_world(p, x, 0.0)[1] for x in xs)) for xs in _USB_C]


def hub_holes(p: Params) -> list[tuple[float, float]]:
    d = p.driver_plate
    c, s = math.cos(math.radians(d.hub_turn)), math.sin(math.radians(d.hub_turn))
    return [(d.hub_x + c * hx - s * hy, d.hub_y + s * hx + c * hy) for hx, hy in i2c_hub.hole_centres(p.i2c_hub)]


def body_x(p: Params) -> tuple[float, float]:
    """Plate body x extent: from body_rear to hub_front_margin past the I²C board's front edge."""
    d = p.driver_plate
    return d.body_rear, d.hub_x + p.i2c_hub.size[0] / 2 + d.hub_front_margin


def _rounded(poly, r: float):
    return poly.buffer(-r, join_style=1).buffer(r, join_style=1).buffer(r, join_style=1).buffer(-r, join_style=1)


def outline(p: Params):
    """Plate outline (shapely polygon, with the openings as holes)."""
    from shapely.geometry import Point, box as sbox
    from shapely.ops import unary_union

    d = p.driver_plate
    x0, x1 = body_x(p)
    body = sbox(x0, -d.body_half_w, x1, d.body_half_w)
    ears = []
    for sx, sy in standoff_xy(p):
        edge = math.copysign(d.body_half_w - 1.0, sy)
        neck = sbox(sx - d.ear_neck / 2, min(edge, sy), sx + d.ear_neck / 2, max(edge, sy))
        ears.append(unary_union([Point(sx, sy).buffer(d.ear_r, 64), neck]).convex_hull)
    hw, hh = p.i2c_hub.size[0] / 2 + d.hub_pad, p.i2c_hub.size[1] / 2 + d.hub_pad
    turned = abs(math.sin(math.radians(d.hub_turn))) > 0.5
    if turned:
        hw, hh = hh, hw
    hub_pad = sbox(d.hub_x - hw, d.hub_y - hh, d.hub_x + hw, d.hub_y + hh)
    shape = _rounded(unary_union([body, *ears, hub_pad]), d.corner_r)

    pads = unary_union([Point(x, y).buffer(d.post_pad, 64) for x, y in board_holes(p) + hub_holes(p)]
                       + [Point(x, y).buffer(d.ear_r + 1.0, 64) for x, y in standoff_xy(p)])
    wx0, wx1, wy0, wy1 = d.hub_window
    for ox0, ox1, oy0, oy1 in (d.board_opening, (d.hub_x + wx0, d.hub_x + wx1, d.hub_y + wy0, d.hub_y + wy1)):
        hole = _rounded(sbox(ox0, oy0, ox1, oy1).difference(pads), d.corner_r)
        shape = shape.difference(hole)
    assert shape.geom_type == "Polygon", "an opening splits the plate: check board_opening / hub_window against the pads"
    return shape


def _prism(poly, z0: float, h: float) -> cq.Shape:
    def wire(coords):
        pts = [cq.Vector(x, y, z0) for x, y in list(coords)[:-1]]
        return cq.Wire.makePolygon(pts, close=True)

    face = cq.Face.makeFromWires(wire(poly.exterior.coords), [wire(i.coords) for i in poly.interiors])
    return cq.Solid.extrudeLinear(face, cq.Vector(0, 0, h))


def plate(p: Params) -> cq.Shape:
    """The printed part, in place. Prints flat, posts up, no supports."""
    d = p.driver_plate
    z = z_levels(p)
    body = _prism(outline(p).simplify(0.01), z["plate_bottom"], d.t)
    posts = [cyl(d.post_d, d.board_post_h + 0.01, (x, y, z["plate_top"] - 0.01), (0, 0, 1)) for x, y in board_holes(p)]
    posts += [cyl(d.post_d, d.hub_post_h + 0.01, (x, y, z["plate_top"] - 0.01), (0, 0, 1)) for x, y in hub_holes(p)]
    part = union_all([body, *posts])
    cuts = []
    for (x, y), h in [(xy, d.board_post_h) for xy in board_holes(p)] + [(xy, d.hub_post_h) for xy in hub_holes(p)]:
        top = z["plate_top"] + h
        cuts.append(cyl(d.pilot_d, d.pilot_depth + 0.01, (x, y, top - d.pilot_depth), (0, 0, 1)))
    for x, y in standoff_xy(p):
        cuts.append(cyl(d.screw_clear, d.t + 2, (x, y, z["plate_bottom"] - 1), (0, 0, 1)))
    for c in cuts:
        part = part.cut(c)
    return part.clean()


def standoffs(p: Params) -> cq.Shape:
    d = p.driver_plate
    z0 = p.chassis.deck_height
    r = d.standoff_af / 2 / math.cos(math.radians(30))
    return union_all(cq.Workplane("XY", origin=(x, y, z0)).polygon(6, 2 * r).extrude(d.standoff_h).val()
                     .cut(cyl(2.5, d.standoff_h + 2, (x, y, z0 - 1), (0, 0, 1)))
                     for x, y in standoff_xy(p))


def screws(p: Params) -> cq.Shape:
    """M3 × 6 pan heads (ISO 7045) on the ears, the board's top face and the hub."""
    d = p.driver_plate
    z = z_levels(p)
    hd, hh = d.screw_head_d, d.screw_head_h
    heads = [cyl(hd, hh, (x, y, z["plate_top"]), (0, 0, 1)) for x, y in standoff_xy(p)]
    heads += [cyl(hd, hh, (x, y, z["board_top_face"]), (0, 0, 1)) for x, y in board_holes(p)]
    heads += [cyl(hd, hh, (x, y, z["hub_face"]), (0, 0, 1)) for x, y in hub_holes(p)]
    return union_all(heads)


def board_parts(p: Params) -> tuple[dict[str, tuple[cq.Shape, tuple]], bool]:
    """General Driver for Robots on the plate, components down. Returns ({name: (shape, colour)}, from vendor STEP)."""
    e, d = p.electronics, p.driver_plate
    z = z_levels(p)
    vendor = electronics._step_coloured(e.driver_board_step) if e.use_vendor_step else None
    if vendor:
        groups: dict[str, list[cq.Shape]] = {}
        for shape, c in vendor:
            groups.setdefault(electronics._board_bin(c), []).extend(shape.Solids())
        t = cq.Vector(d.board_x + 32.5, d.board_y + 32.5, z["board_component_face"])
        return {name: (cq.Compound.makeCompound(s).rotate((0, 0, 0), (1, -1, 0), 180).translate(t),
                       electronics.BOARD_COLORS[name]) for name, s in groups.items() if s}, True
    s = e.board_size
    pcb = box(d.board_x, d.board_y, z["board_component_face"] + e.board_t / 2, s, s, e.board_t)
    for x, y in board_holes(p):
        pcb = pcb.cut(cyl(3.0, e.board_t + 2, (x, y, z["board_component_face"] - 1), (0, 0, 1)))
    return {"driver_board": (pcb, electronics.BOARD_COLORS["driver_board"])}, False


def host_header_pins(p: Params) -> list[tuple[float, float]]:
    return [_to_world(p, xs, 8.11 + 2.54 * i) for xs in _HOST_ROWS for i in range(20)]


def female_header(p: Params) -> cq.Shape:
    """Female 2 × 20 on the host header's up-facing male pins, from their 1.1 mm plastic base to header_height above
    the top face (as electronics.gpio_header), with a hole per pin."""
    d = p.driver_plate
    z = z_levels(p)
    pins = host_header_pins(p)
    xs, ys = [q[0] for q in pins], [q[1] for q in pins]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    z0, z1 = z["board_top_face"] + 1.1, z["board_top_face"] + d.header_height
    body = box(cx, cy, (z0 + z1) / 2, 50.8, 5.08, z1 - z0)
    for x, y in pins:
        body = body.cut(box(x, y, (z0 + z1) / 2, 1.3, 1.3, z1 - z0 + 2))
    return body.clean()


def pi_zero(p: Params) -> cq.Shape:
    """Raspberry Pi Zero 2 W (65 × 30), upside down on the host header, reaching inboard (+y) as in the stock layout."""
    d = p.driver_plate
    z = z_levels(p)
    pins = host_header_pins(p)
    xs, ys = [q[0] for q in pins], [q[1] for q in pins]
    hx, hy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    z_pcb = z["board_top_face"] + d.header_height + p.payload.pi_zero_gap
    cy = hy - 3.5 + 15.0
    pcb = box(hx, cy, z_pcb + 0.5, 65, 30, 1.0)
    for sx in (1, -1):
        for sy in (1, -1):
            pcb = pcb.cut(cyl(2.75, 3, (hx + sx * 29, cy + sy * 11.5, z_pcb - 1), (0, 0, 1)))
    return union_all([pcb, box(hx, cy, z_pcb - 0.6, 15, 15, 1.2)])


def hub_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    """The I²C expansion board, header face up, turned hub_turn about z (0: the right-angle input points right, -y)."""
    d = p.driver_plate
    z = z_levels(p)
    t = cq.Vector(d.hub_x, d.hub_y, z["hub_face"])
    return {name: (s.rotate((0, 0, 0), (0, 0, 1), d.hub_turn).translate(t), c)
            for name, (s, c) in i2c_hub.board_parts(p).items()}


def esp32_plug_keepout(p: Params) -> cq.Shape:
    """Room for a straight USB-C plug in the ESP32 port (the socket beside the TF slot), from the socket front."""
    d = p.driver_plate
    length, w, h = d.esp32_plug
    y0, y1 = usb_c_y(p)[0]
    zc = z_levels(p)["board_component_face"] - 1.15     # socket centre: shell 116.7 … 120.9 with the face at 119.95
    return box(usb_c_front_x(p) + length / 2, (y0 + y1) / 2, zc, length, w, h)
