"""Sensor mounts in the sealed box hood (`Stack.style` "box"), and the sensor boards themselves. All in the front piece
but the OLED, which is in the rear piece.

All six boards sit on the ESP32's P1 I²C bus. Placed and fit-checked against this model on 2026-12-19, around the
expansion plate as it is mounted (owner: "work around the plate"):

    SEN0628 ToF   centre of the front face, UPSIDE DOWN (probe edge at the bottom): its PH2.0 plug and cable go straight
                  back through the plate flange's own camera opening. Four M3 bosses from the wall, probe window, USB-C
                  relief. Its zones arrive upside down: flip them in software.
    AMG8833       rover's left of the ToF, in card rails from the wall, round window over the Grid-EYE lens.
    AS7341        rover's right, mirror of the AMG: one M2.5 screw into a standoff, a shelf under its edge, slot window over
                  the chip and its two LEDs.
    C4001 radar   above the plate on the left, behind the slope, tilted up; an L channel on the side wall holds its bottom
                  and outer edges. No hole: it sees through the PETG.
    JD eyes       on a plinth standing proud of the nose slope (the 66 mm board is wider than the gap between the roof-screw
                  driver paths, and the holder's USB-A end is 1.6 under the slope skin). Separate printed cover with a hole
                  over each LED; four M3 screws through cover, board and into the plinth's bosses.
    OLED          the stock 0.91" status screen, centre of the REAR wall (the rear piece), display facing back, glass in a
                  window; two M2.5 screws from inside into standoffs. Read from behind the rover.

Each sensor has a frame: a across the board, b up its face from the bottom edge, Z out of the board's outer face
(the way it looks), origin on that face at (a, b) = (0, 0). Everything is in base_footprint, millimetres.
"""

from __future__ import annotations

import math

import cadquery as cq

from .geom import cyl, prism_xy, union_all
from .params import Params

PCB_C = (0.10, 0.12, 0.30, 1.0)
LED_C = (0.92, 0.92, 0.88, 1.0)
CONN_C = (0.92, 0.92, 0.86, 1.0)
SENSOR_C = (0.12, 0.12, 0.12, 1.0)
COVER_C = (0.16, 0.16, 0.18, 1.0)   # eye cover: dark PETG so the LED holes read as pupils
PETG_DENSITY = 1.27


# ------------------------------------------------------------------ frames
class Frame:
    def __init__(self, o, u, v):
        self.o = cq.Vector(*o)
        self.u = cq.Vector(*u).normalized()
        self.v = cq.Vector(*v).normalized()
        self.n = self.u.cross(self.v)

    def place(self, shape: cq.Shape) -> cq.Shape:
        """Local (a, b, Z) -> world: the plane's x = u, y = n × u = v, normal = n."""
        return shape.moved(cq.Location(cq.Plane(origin=self.o, xDir=self.u, normal=self.n)))

    def box(self, a0, a1, b0, b1, z0, z1) -> cq.Shape:
        return self.place(cq.Solid.makeBox(a1 - a0, b1 - b0, z1 - z0, cq.Vector(a0, b0, z0)))

    def cyl(self, d, a, b, z0, z1) -> cq.Shape:
        return self.place(cq.Solid.makeCylinder(d / 2, z1 - z0, cq.Vector(a, b, z0), cq.Vector(0, 0, 1)))

    def slot(self, w, h, a, b, z0, z1) -> cq.Shape:
        """Round-ended slot, w across, h up (h <= w), centred at (a, b)."""
        r = h / 2
        core = cq.Solid.makeBox(w - h, h, z1 - z0, cq.Vector(a - (w - h) / 2, b - r, z0))
        ends = [cq.Solid.makeCylinder(r, z1 - z0, cq.Vector(a + s * (w - h) / 2, b, z0), cq.Vector(0, 0, 1)) for s in (1, -1)]
        return self.place(union_all([core, *ends]))


def _stack():
    from . import stack
    return stack


def active(p: Params) -> bool:
    st = _stack()
    return p.sensors.enabled and st.sealed(p) and not st.pod(p)


def _wall_in(p: Params) -> float:
    return _stack().wrap_x1(p) - p.stack.wrap_t


def _slope(p: Params):
    """Nose slope: outer-face point s mm up the slope from the knee, outward normal, up-slope direction."""
    st = _stack()
    th = st.nose_angle(p)
    x1, (za, _) = st.wrap_x1(p), p.stack.nose
    n = cq.Vector(math.cos(th), 0, math.sin(th))
    v = cq.Vector(-math.sin(th), 0, math.cos(th))
    return (lambda s: cq.Vector(x1, 0, za) + v * s), n, v


def _front(p: Params, y: float, z: float, gap: float) -> Frame:
    """Board flat behind the front wall, facing forward, its outer face `gap` behind the wall's inner face."""
    return Frame((_wall_in(p) - gap, y, z), (0, 1, 0), (0, 0, 1))


def tof_frame(p: Params) -> Frame:
    s = p.sensors
    return _front(p, 0.0, s.tof_z, s.tof_gap)


def amg_frame(p: Params) -> Frame:
    s = p.sensors
    return _front(p, s.amg_pos[0], s.amg_pos[1], s.amg_gap)


def as_frame(p: Params) -> Frame:
    s = p.sensors
    return _front(p, s.as_pos[0], s.as_pos[1], s.as_gap)


def radar_frame(p: Params) -> Frame:
    s = p.sensors
    t = math.radians(s.radar_tilt)
    return Frame(s.radar_pos, (0, 1, 0), (-math.sin(t), 0, math.cos(t)))


def eye_frame(p: Params) -> Frame:
    """Origin at the board's back face, bottom-edge centre; Z out of the LED face."""
    s = p.sensors
    at, n, v = _slope(p)
    o = at(s.eye_s) + n * s.eye_proud
    return Frame((o.x, o.y, o.z), (0, 1, 0), (v.x, v.y, v.z))


def oled_frame(p: Params) -> Frame:
    """Board centre on the display face, flat behind the rear wall, facing back; a (the board's +x) to the rover's right."""
    s = p.sensors
    from shapely.geometry import Polygon
    x_in = Polygon(_stack().wrap_outline(p)).bounds[0] + p.stack.wrap_t
    return Frame((x_in + s.oled_gap, 0.0, s.oled_z), (0, -1, 0), (0, 0, 1))


def amg_lens_b(p: Params) -> float:
    """Grid-EYE lens centre above the AMG board's header edge."""
    from . import amg8833
    return p.amg8833.size[1] / 2 + amg8833.lens_centre(p.amg8833)[1]


def eye_led_ab(p: Params) -> list[tuple[float, float]]:
    s = p.sensors
    ec, pa, pb = s.eye_leds
    return [(se * ec + i * pa, s.eye_led_b + j * pb) for se in (1, -1) for i in (-1, 0, 1) for j in (-1, 0, 1)]


def eye_hole_ab(p: Params) -> list[tuple[float, float]]:
    s = p.sensors
    ha, hb, _ = s.eye_holes
    h = s.eye_board[1]
    return [(sa * ha, h / 2 + sb * hb) for sa in (1, -1) for sb in (1, -1)]


# ------------------------------------------------------------------ keep-outs
def _envelope(p: Params) -> cq.Shape:
    """The hood's outer envelope (outline prism, nose cut away): inside mounts are clipped to it."""
    st = _stack()
    x1, (za, _) = st.wrap_x1(p), p.stack.nose
    th = st.nose_angle(p)
    zt = st.deck_top(p)
    body = prism_xy(st.wrap_outline(p), st.wall_bottom(p) - 1, zt + 1)
    z_hi = zt + 80
    ahead = st._xz_prism([(x1, za), (x1 + 80, za), (x1 + 80, z_hi), (x1 - (z_hi - za) * math.tan(th), z_hi)], -200, 200)
    return body.cut(ahead)


def driver_paths(p: Params) -> cq.Shape:
    """Vertical screwdriver paths over the two front roof screws: nothing may stand in them, inside or out."""
    s = p.stack
    zr = _stack().roof_top(p) + s.seal_boss[1]
    return union_all([cyl(s.seal_access + 2 * p.sensors.clr, 220 - zr, (x, y, zr), (0, 0, 1))
                      for x, y in s.seal_screws if x > 0])


def _rails(p: Params, f: Frame, w: float, h: float, gap: float, outer_only: bool = False) -> cq.Shape:
    """Card rails holding a board's two side edges (closed at the bottom, open at the top): the board slides down
    into them with the hood upside down on the bench."""
    s = p.sensors
    rt, grip, slot = s.rail
    pcb = 1.6
    z_back = -pcb - (slot - pcb) / 2 - rt
    out = []
    for sa in (1, -1):
        e = sa * w / 2
        a0, a1 = sorted((e - sa * grip, e + sa * rt))
        block = f.box(a0, a1, -rt, h, z_back, gap + 0.6)
        g0, g1 = sorted((e - sa * grip, e + sa * s.clr))
        block = block.cut(f.box(g0, g1, 0, h + 5, -pcb - (slot - pcb) / 2, (slot - pcb) / 2))
        out.append(block)
    return union_all(out)


# ------------------------------------------------------------------ hood features
def hood_adds(p: Params) -> list[cq.Shape]:
    s = p.sensors
    env = _envelope(p)
    inside = []
    if s.tof:
        f = tof_frame(p)
        bd = s.tof_boss[0]
        inside += [f.cyl(bd, a, b, 0, s.tof_gap + 0.6) for a, b in s.tof_holes]
    if s.amg:
        w, h = p.amg8833.size
        inside.append(_rails(p, amg_frame(p), w, h, s.amg_gap))
    if s.as7341:
        f, b = as_frame(p), p.as7341
        inside.append(f.cyl(s.as_boss[0], b.hole_x, b.hole_from_header_edge, 0, s.as_gap + 0.6))   # standoff to the hole
        inside.append(f.box(-4.0, 4.0, -2.0, 0, -b.pcb_t - s.clr, s.as_gap + 0.6))   # shelf under the bottom edge
    if s.radar:
        f = radar_frame(p)
        w, h, t = s.radar_board
        rt, grip, slot = s.rail
        zb, zf = -t - (slot - t) / 2, (slot - t) / 2
        wall_a = p.stack.seal_box[2] - p.stack.wrap_t - s.radar_pos[1] + 0.6   # into the side wall
        side = f.box(w / 2 - grip, wall_a, -rt, h, zb - rt, zf + rt).cut(f.box(w / 2 - grip, w / 2 + s.clr, 0, h + 5, zb, zf))
        # bottom ledge stops 3 short of the board's inboard edge: the holder carrier (|y| ≤ 29.5) is right under it
        bottom = f.box(-w / 2 + 3, wall_a, -rt, grip, zb - rt, zf + rt).cut(f.box(-w / 2 - 5, w / 2 + s.clr, -s.clr, grip + 1, zb, zf))
        inside.append(union_all([side, bottom]))
    if s.oled:
        f = oled_frame(p)
        from . import oled
        inside += [f.cyl(s.oled_boss[0], a, b, 0, s.oled_gap + 0.6) for a, b in oled.hole_centres(p.oled)]
    adds = [k.intersect(env) for k in inside]
    if s.eyes:
        adds.append(eye_plinth(p))
    return adds


def hood_cuts(p: Params) -> list[cq.Shape]:
    s = p.sensors
    deep = 12.0
    cuts = []
    if s.tof:
        f = tof_frame(p)
        bd, pilot, depth = s.tof_boss
        cuts += [f.cyl(pilot, a, b, -0.1, depth) for a, b in s.tof_holes]
        ww, wh = s.tof_window
        cuts.append(f.box(-ww / 2, ww / 2, s.tof_probe_b - wh / 2, s.tof_probe_b + wh / 2, -0.5, s.tof_gap + deep))
        bw, bh, tw, th = s.tof_board
        if s.tof_usb == "open":
            cuts.append(f.slot(12.5, 7.0, 0, bh + th / 2, -0.5, s.tof_gap + deep))
        else:
            cuts.append(f.box(-5.0, 5.0, bh, bh + th + 0.5, -0.1, s.tof_gap + 0.6))
    if s.amg:
        cuts.append(amg_frame(p).cyl(s.amg_window, 0, amg_lens_b(p), 0, s.amg_gap + deep))
    if s.as7341:
        w, h = p.as7341.size
        ww, wh = s.as_window
        cuts.append(as_frame(p).slot(ww, wh, 0, h - p.as7341.chip_from_top, 0, s.as_gap + deep))
        b = p.as7341
        cuts.append(as_frame(p).cyl(s.as_boss[1], b.hole_x, b.hole_from_header_edge, -0.1, s.as_gap + 0.3))   # 0.9 of wall left
    if s.eyes:
        cuts += eye_plinth_cuts(p)
    if s.oled:
        from . import oled
        f, b = oled_frame(p), p.oled
        gw, gh = b.glass[0] + 2 * s.clr, b.glass[1] + 2 * s.clr
        cuts.append(f.box(b.glass_x - gw / 2, b.glass_x + gw / 2, -gh / 2, gh / 2, 0, s.oled_gap + deep))   # glass window
        cuts += [f.cyl(s.oled_boss[1], a, bb, -0.1, s.oled_gap + 0.3) for a, bb in oled.hole_centres(b)]   # 0.9 of wall left
    cuts.append(driver_paths(p))
    return cuts


def apply(p: Params, hood: cq.Shape) -> cq.Shape:
    """Add the sensor mounts to the (unsplit) sealed hood."""
    if not active(p):
        return hood
    hood = union_all([hood, *hood_adds(p)])
    for k in hood_cuts(p):
        hood = hood.cut(k)
    return hood


# ------------------------------------------------------------------ JD eyes plinth and cover
def _eye_outline(p: Params, grow: float) -> tuple[float, float, float, float]:
    s = p.sensors
    w, h = s.eye_board[:2]
    g = s.clr + grow
    return -w / 2 - g, w / 2 + g, -g, h + g


def _eye_keepout(p: Params) -> cq.Shape:
    """What the plinth and cover must stay out of: the LiDAR mount's hole, and anything behind x of its front."""
    st = _stack()
    k = [driver_paths(p)]
    if st.centre_mount(p):
        k.append(st.mount_clearance(p))
    return union_all(k)


def eye_plinth(p: Params) -> cq.Shape:
    """Hollow plinth on the slope: the board's seat (a 1.2 face), walls down into the slope, four M3 bosses."""
    s = p.sensors
    f = eye_frame(p)
    a0, a1, b0, b1 = _eye_outline(p, s.eye_wall)
    zb = -s.eye_proud - 1.5            # into the slope skin
    body = f.box(a0, a1, b0, b1, zb, 0)
    body = body.cut(f.box(a0 + s.eye_wall, a1 - s.eye_wall, b0 + s.eye_wall, b1 - s.eye_wall, zb - 5, -s.eye_wall))
    bd = s.eye_boss[0]
    bosses = [f.cyl(bd, a, b, zb, 0) for a, b in eye_hole_ab(p)]
    return union_all([body, *bosses]).cut(_eye_keepout(p))


def eye_plinth_cuts(p: Params) -> list[cq.Shape]:
    """Opening in the slope skin under the plinth, the connector slot, the bosses' screw pilots."""
    s = p.sensors
    f = eye_frame(p)
    a0, a1, b0, b1 = _eye_outline(p, 0.0)
    w = s.eye_wall
    cuts = [f.box(a0 + w, a1 - w, b0 + w, b1 - w, -s.eye_proud - 6, -s.eye_wall)]   # hollow, open into the hood
    cw, ch, cd, ca = s.eye_conn
    cuts.append(f.box(ca - cw / 2 - s.clr, ca + cw / 2 + s.clr, -s.clr, ch + s.clr, -s.eye_proud - 6, 0.1))
    bd, pilot, depth = s.eye_boss
    holes = eye_hole_ab(p)
    cuts += [f.cyl(pilot, a, b, -depth, 0.1) for a, b in holes]
    # the hollow must not eat the bosses: cut it with them taken out
    keep = union_all([f.cyl(bd, a, b, -s.eye_proud - 7, 0) for a, b in holes])
    cuts[0] = cuts[0].cut(keep)
    return cuts


def eye_cover(p: Params) -> cq.Shape:
    """Cap over the board: face with a hole over each LED, rim down to the plinth, standoffs onto the board's hole pads
    (the board is clamped between them and the plinth's bosses), M3 clearance holes."""
    s = p.sensors
    f = eye_frame(p)
    w, h, pcb, led = s.eye_board
    a0, a1, b0, b1 = _eye_outline(p, s.eye_wall)
    i0, i1, j0, j1 = _eye_outline(p, 0.0)
    z_in = pcb + led + s.clr                  # cover's inner face
    z_out = z_in + s.eye_cover_t
    cap = f.box(a0, a1, b0, b1, 0, z_out).cut(f.box(i0, i1, j0, j1, -1, z_in))
    bd = s.eye_boss[0]
    stand = [f.cyl(bd, a, b, pcb, z_in + 0.1) for a, b in eye_hole_ab(p)]
    cap = union_all([cap, *stand])
    for a, b in eye_hole_ab(p):
        cap = cap.cut(f.cyl(3.4, a, b, -1, z_out + 1))
    if s.eye_led_hole > 0:
        for a, b in eye_led_ab(p):
            cap = cap.cut(f.cyl(s.eye_led_hole, a, b, z_in - 1, z_out + 1))
    return cap.cut(_eye_keepout(p))


# ------------------------------------------------------------------ the boards (for the model and the fit checks)
def boards(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    s = p.sensors
    out = {}
    if s.tof:
        f = tof_frame(p)
        bw, bh, tw, th = s.tof_board
        pcb = union_all([f.box(-bw / 2, bw / 2, 0, bh, -1.6, 0), f.box(-tw / 2, tw / 2, bh, bh + th, -1.6, 0)])
        for a, b in s.tof_holes:
            pcb = pcb.cut(f.cyl(3.1, a, b, -2, 1))
        out["sensor_tof_pcb"] = (pcb, PCB_C)
        parts = [f.box(-3.2, 3.2, s.tof_probe_b - 1.5, s.tof_probe_b + 1.5, 0, 1.75),     # VL53L7CX module
                 f.box(-4.5, 4.5, bh + 0.3, bh + th, 0, 3.2),                              # USB-C on the tab
                 f.box(-6.2, 6.2, 14.3, 19.8, -1.6 - 6.4, -1.6)]                          # J1 (PH2.0, 6.4 tall)
        out["sensor_tof_parts"] = (union_all(parts), SENSOR_C)
    if s.amg:
        # the measured board (wave_rover_cad/amg8833.py), built from the midpoint of its two holes: same axes as this frame
        from . import amg8833
        f = amg_frame(p)
        b = p.amg8833
        shift = cq.Vector(0, b.size[1] - b.hole_from_top, 0)
        for name, (shape, rgba) in amg8833.board_parts(p).items():
            out[f"sensor_{name}"] = (f.place(shape.translate(shift)), rgba)
    if s.as7341:
        # the measured board (wave_rover_cad/as7341.py) is built in its hole frame: +y to the sensor edge, +z out of the
        # sensor face, the same axes as this frame, so shifting by the hole's position from the header edge places it
        from . import as7341
        f = as_frame(p)
        b = p.as7341
        shift = cq.Vector(b.hole_x, b.hole_from_header_edge, 0)
        for name, (shape, rgba) in as7341.board_parts(p).items():
            out[f"sensor_as7341_{name}"] = (f.place(shape.translate(shift)), rgba)
    if s.radar:
        f = radar_frame(p)
        w, h, t = s.radar_board
        out["sensor_c4001_pcb"] = (f.box(-w / 2, w / 2, 0, h, -t, 0), PCB_C)
        out["sensor_c4001_parts"] = (f.box(-5.0, 5.0, h / 2 - 4, h / 2 + 4, -t - s.radar_back, -t), CONN_C)
    if s.eyes:
        f = eye_frame(p)
        w, h, pcb, led = s.eye_board
        board = f.box(-w / 2, w / 2, 0, h, 0, pcb)
        for a, b in eye_hole_ab(p):
            board = board.cut(f.cyl(s.eye_holes[2], a, b, -1, pcb + 1))
        out["sensor_jd_eyes_pcb"] = (board, PCB_C)
        out["sensor_jd_eyes_leds"] = (union_all([f.box(a - 1.75, a + 1.75, b - 1.4, b + 1.4, pcb, pcb + led)
                                                  for a, b in eye_led_ab(p)]), LED_C)
        cw, ch, cd, ca = s.eye_conn
        out["sensor_jd_eyes_conn"] = (f.box(ca - cw / 2, ca + cw / 2, 0.3, ch, -cd, 0), CONN_C)
    if s.oled:
        # the measured board (wave_rover_cad/oled.py) is built from its centre with +z out of the display: this frame's axes
        from . import oled
        f = oled_frame(p)
        for name, (shape, rgba) in oled.board_parts(p).items():
            out[f"sensor_{name}"] = (f.place(shape), rgba)
    return out
