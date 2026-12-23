"""Sensor mounts in the sealed box hood (`Stack.style` "box"), and the sensor boards themselves. All in the front piece
but the OLED, which is in the rear piece.

All seven boards sit on the ESP32's P1 I²C bus. Placed and fit-checked against this model on 2026-12-19, around the
expansion plate as it is mounted (owner: "work around the plate"):

    SEN0628 ToF   centre of the front face, UPSIDE DOWN (probe edge at the bottom): its PH2.0 plug and cable go straight
                  back through the plate flange's own camera opening. Four M3 bosses from the wall, flared probe window.
                  Its zones arrive upside down: flip them in software.
    AMG8833       rover's left of the ToF, flared round window over the Grid-EYE lens; two M2.5 screws through its holes
                  into posts from the wall hold it (its card rails were removed, owner 2026-12-21: sensors.amg_rails).
    AS7341        rover's right, mirror of the AMG: one M2.5 screw into a standoff, a shelf under its edge, 5.0 behind the
                  wall, flared stadium window over the chip and its two LEDs, its lower side cut to clear the standoff.
    C4001 radar   on the left, over the driver plate, behind the slope, tilted up; a channel on the side wall holds its
                  outer edge (its closed bottom end carries the board's outer corner; the bottom ledge that made it an L
                  was removed, owner 2026-12-21: sensors.radar_ledge), and one M3 just above its top edge clamps that
                  edge between its head and a boss (the SEN0610's own holes are not known). No hole: it sees through the PETG.
    JD eyes       under the shell, in a bump that is part of the hood, on the nose slope. A flush slope has no room: the
                  board needs about 5.5 under the skin and the holder's USB-A is 2.8 under it (owner chose the bump over
                  moving the holder, 2026-12-19). The board goes in from inside the hood, LEDs first, and four M3 screws
                  hold it to bosses hanging from the bump's skin. The LEDs glow through 0.6 of PETG: no holes, one smooth
                  sheet per eye, with a sun hood round it (owner 2026-12-23, eye_shades). The bump's
                  sides taper at 45° down into the slope and lid (owner: no square edges), hollow with a 1.2 wall.
    DFR0760       speech synthesis module on the RIGHT side wall, just above the I²C hub's input plug (owner 2026-12-21),
                  speaker facing out through a hex grille in the wall, Gravity socket and cable pointing back (away from
                  the front). Four M3 × 6 from inside through its holes into 6.24 mm bosses on the wall.
    OLED          the stock 0.91" status screen, centre of the REAR wall (the rear piece), display facing back, pixels in a
                  flared window; two M2.5 screws from inside into standoffs. Read from behind the rover.

Every board is held only by screws and slots (owner, 2026-12-19); screws() models each screw for the fit check. The
screws self-tap into printed pilots, as long as each mount allows (HoodSensors.screw_len): M3 × 8 and M2.5 × 8 get 6.4 of
thread, over 2 × the diameter; the boards stand back from the wall far enough to give them it.
Every window follows its sensor's field of view (Frame.flare): tight round the part that looks out, its sides leaning out
at the view's half-angle, so it is a bevelled frame and no bigger.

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
PETG_DENSITY = 1.27
TOF_MODULE = (6.4, 3.0, 1.75)    # VL53L7CX module x, y, h on the SEN0628's probe edge
WIN_R = 1.0                      # sensor windows' corner radius at their narrow end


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

    def below(self, b0, z0, deg) -> cq.Shape:
        """Everything under the plane through b = b0 at z = z0 that leans down (to -b) at `deg` as Z grows."""
        big = 100.0
        box = cq.Solid.makeBox(2 * big, big, 2 * big, cq.Vector(-big, b0 - big, z0 - big))
        return self.place(box.rotate(cq.Vector(0, b0, z0), cq.Vector(1, b0, z0), deg))

    def flare(self, w, h, r, a, b, z0, z1, half_deg) -> cq.Shape:
        """Window that follows a field of view: a w x h opening (corner r) at z0, centred at (a, b), its sides leaning
        out at half_deg all the way to z1, so it is a bevelled frame round the sensor's view and no bigger. w == h ==
        2r gives a cone."""
        wp = cq.Workplane("XY").workplane(offset=z0).center(a, b)
        if abs(w - h) < 1e-6 and r >= w / 2 - 1e-6:
            wp = wp.circle(w / 2)
        else:
            wp = wp.sketch().rect(w, h).vertices().fillet(min(r, w / 2 - 0.01, h / 2 - 0.01)).finalize()
        return self.place(wp.extrude(z1 - z0, taper=-half_deg).val())


def _stack():
    from . import stack
    return stack


def screw_len(p: Params, mount: str) -> float:
    """A mount's screw length under the head (HoodSensors.screw_len)."""
    return dict(p.sensors.screw_len)[mount]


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


def _front(p: Params, y: float, z: float, gap: float, tilt: float = 0.0, pivot: float = 0.0) -> Frame:
    """Board behind the front wall, facing forward, its outer face `gap` behind the wall's inner face. With `tilt` it
    looks that many degrees above horizontal (the top leans back), turning about the face point `pivot` up from the
    bottom edge: that point stays `gap` behind the wall and at z + pivot."""
    t = math.radians(tilt)
    v = cq.Vector(-math.sin(t), 0, math.cos(t))
    o = cq.Vector(_wall_in(p) - gap, y, z + pivot) - v * pivot
    return Frame((o.x, o.y, o.z), (0, 1, 0), (v.x, v.y, v.z))


def reach(p: Params, f: Frame, b: float, a: float = 0.0) -> float:
    """How far along the board's normal the wall's inner face is from the board's outer face at (a, b). `gap` where the
    board is level; a tilted board is further from the wall at its top and nearer at its bottom."""
    return (_wall_in(p) - (f.o + f.u * a + f.v * b).x) / f.n.x


def boss_len(p: Params, f: Frame, b: float, r: float, into: float = 0.6) -> float:
    """A post from the board's face at height b up its face to the wall: `into` the wall, and r * tan(tilt) more so that
    the whole of its slanted end disc meets the wall. What stands past the wall's outer face is clipped by the hood's
    envelope (hood_adds)."""
    return reach(p, f, b) + into + r * abs(f.n.z / f.n.x)


def tof_frame(p: Params) -> Frame:
    s = p.sensors
    return _front(p, 0.0, s.tof_z, s.tof_gap, s.tof_tilt, s.tof_holes[0][1])


def amg_frame(p: Params) -> Frame:
    s = p.sensors
    return _front(p, s.amg_pos[0], s.amg_pos[1], s.amg_gap, s.amg_tilt, 0.0)


def as_frame(p: Params) -> Frame:
    s = p.sensors
    return _front(p, s.as_pos[0], s.as_pos[1], s.as_gap)


def radar_frame(p: Params) -> Frame:
    s = p.sensors
    t = math.radians(s.radar_tilt)
    return Frame(s.radar_pos, (0, 1, 0), (-math.sin(t), 0, math.cos(t)))


def speech_frame(p: Params) -> Frame:
    """DFR0760 on the right side wall, in its own board frame (wave_rover_cad/speech_synth.py): origin at the board
    centre on the speaker face, +x down, +y forward (socket at the rear edge), Z out through the wall (-y)."""
    s, b = p.sensors, p.speech
    x_r, z_b = s.speech_pos
    w, h = b.size
    y_in = -(p.stack.seal_box[2] - p.stack.wrap_t)   # the right wall's inner face
    return Frame((x_r + h / 2, y_in + s.speech_gap, z_b + w / 2), (0, 0, -1), (1, 0, 0))


def root_relief(p: Params) -> cq.Shape | None:
    """Cut from the front piece after the seam roots go on (stack.split_hood): the DFR0760's Gravity socket stands in
    the right wall's root strip (x 0..6, 2.2 thick), its rear 3 mm. The relief is the socket plus clr all round, so the
    root keeps its full depth from the seam to x 2.8, where the lap flange grows out of it. The two rear screws' pilots
    run into the strip too (x 5.2..6), so they are cut again here."""
    if not (active(p) and p.sensors.speech):
        return None
    from . import speech_synth
    b, s = p.speech, p.sensors
    c, f = s.clr, speech_frame(p)
    (x0, x1), (y0, y1) = b.conn_x, b.conn_y
    pilots = [f.cyl(s.speech_boss[1], a, bb, -0.1, screw_len(p, "speech") - b.pcb_t + 0.3)
              for a, bb in speech_synth.hole_centres(b)]
    return union_all([f.box(x0 - c, x1 + c, y0 - c, y1 + c, 0.0, b.conn_h + c), *pilots])


def speech_grille_ab(p: Params) -> list[tuple[float, float]]:
    """Grille hole centres (board frame): a hex field round the speaker's axis."""
    d, pitch, field = p.sensors.speech_grille
    cy, r = p.speech.speaker_y, (field - d) / 2
    dy = pitch * math.sqrt(3) / 2
    n = int(r // dy) + 1
    pts = []
    for j in range(-n, n + 1):
        off = pitch / 2 if j % 2 else 0.0
        for i in range(-n - 1, n + 2):
            a, b = i * pitch + off, j * dy
            if math.hypot(a, b) <= r + 1e-6:
                pts.append((a, cy + b))
    return pts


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
    z = s.oled_z_posts if _stack().rear_wall_back(p) else s.oled_z
    return Frame((x_in + s.oled_gap, 0.0, z), (0, -1, 0), (0, 0, 1))


def amg_hole_ab(p: Params) -> list[tuple[float, float]]:
    """The AMG8833's two holes (owner calipers) in its mount frame: a across, b up from the header edge."""
    b = p.amg8833
    return [(sa * (b.size[0] / 2 - b.hole_from_side), b.size[1] - b.hole_from_top) for sa in (-1, 1)]


def radar_screw_ab(p: Params) -> tuple[float, float]:
    """The radar's retaining screw: inboard of the outer edge and just above the top edge (the SEN0610's own holes are
    not known, so the screw clamps the edge instead of passing through the board)."""
    s = p.sensors
    w, h, _ = s.radar_board
    return w / 2 - s.radar_screw[0], h + s.radar_screw[1]


def amg_lens_b(p: Params) -> float:
    """Grid-EYE lens centre above the AMG board's header edge."""
    from . import amg8833
    return p.amg8833.size[1] / 2 + amg8833.lens_centre(p.amg8833)[1]


def as_window_down(p: Params) -> float:
    """How far down (deg) the AS7341 window's lower side may lean before it reaches the standoff (0.4 of it kept)."""
    s, b = p.sensors, p.as7341
    wh = max(b.chip[1], b.led[1])
    lo_edge = b.size[1] - b.chip_from_top - wh / 2 - s.win_margin
    top_of_boss = b.hole_from_header_edge + s.as_boss[0] / 2 + 0.4
    return min(s.as_fov, math.degrees(math.atan2(lo_edge - top_of_boss, s.as_gap - b.chip[2])))


def eye_led_ab(p: Params) -> list[tuple[float, float]]:
    s = p.sensors
    ec, pa, pb = s.eye_leds
    return [(se * ec + i * pa, s.eye_led_b + j * pb) for se in (1, -1) for i in (-1, 0, 1) for j in (-1, 0, 1)]


def eye_screw_len(p: Params, b: float) -> float:
    """The eye board's screws: longer in the two upper holes than the two lower, which sit by the driver paths."""
    return screw_len(p, "eyes_top" if b > p.sensors.eye_board[1] / 2 else "eyes_low")


def eye_hole_ab(p: Params) -> list[tuple[float, float]]:
    s = p.sensors
    ha, hb, _ = s.eye_holes
    h = s.eye_board[1]
    return [(sa * ha, h / 2 + sb * hb) for sa in (1, -1) for sb in (1, -1)]


# ------------------------------------------------------------------ keep-outs
def _envelope(p: Params, lift: float = 1.0) -> cq.Shape:
    """The hood's outer envelope (outline prism, nose cut away): inside mounts are clipped to it."""
    st = _stack()
    x1, (za, _) = st.wrap_x1(p), p.stack.nose
    th = st.nose_angle(p)
    zt = st.deck_top(p)
    body = prism_xy(st.wrap_outline(p), st.wall_bottom(p) - 1, zt + lift)
    z_hi = zt + 80
    ahead = st._xz_prism([(x1, za), (x1 + 80, za), (x1 + 80, z_hi), (x1 - (z_hi - za) * math.tan(th), z_hi)], -200, 200)
    return body.cut(ahead)


def driver_paths(p: Params, grow: float = 0.0) -> cq.Shape | None:
    """Vertical screwdriver paths over the two front roof screws: nothing may stand in them, inside or out. None when
    the screws go in from below (stack.screws_from)."""
    s = p.stack
    zr = _stack().roof_top(p) + s.seal_boss[1]
    xy = [(x, y) for x, y in _stack().access_xy(p) if x > 0]
    if not xy:
        return None
    return union_all([cyl(s.seal_access + 2 * (p.sensors.clr + grow), 220 - zr, (x, y, zr), (0, 0, 1)) for x, y in xy])


def _radar_boss(p: Params) -> cq.Shape:
    """The radar's retaining-screw boss and the bar that carries it from the side wall. Its front end reaches into the
    eye bump's hollow, which keeps it (eye_plinth_cuts)."""
    s = p.sensors
    f = radar_frame(p)
    sa, sb = radar_screw_ab(p)
    bd, _, bl = s.radar_boss
    wall_a = p.stack.seal_box[2] - p.stack.wrap_t - s.radar_pos[1] + 0.6   # into the side wall
    return union_all([f.cyl(bd, sa, sb, 0, bl), f.box(sa, wall_a, sb - bd / 2, sb + bd / 2, 0, bl)])


def _to_bed(p: Params, f: Frame, a0: float, a1: float, b0: float, z0: float, z1: float, low: float = 0.0) -> list[cq.Shape]:
    """A block under a mount's bottom face (b = b0 in its frame) down to the gasket face, the bed the hood prints on, if
    that face stops within sensors.bed_fill of it: a mount that ends just above the bed would print on supports (owner,
    2026-12-21). Its sides follow the board's tilt. `low`: how far the mount reaches below b0 (a post's radius, when
    the block stops at its axis)."""
    zb = _stack().wall_bottom(p)
    if f.box(a0, a1, b0 - low - 0.01, b0 - low, z0, z1).BoundingBox().zmin - zb > p.sensors.bed_fill:
        return []
    return [f.box(a0, a1, b0 - 40, b0 + 0.01, z0, z1).intersect(cq.Solid.makeBox(400, 400, 300, cq.Vector(-200, -200, zb)))]


def _rails(p: Params, f: Frame, w: float, h: float, outer_only: bool = False) -> cq.Shape:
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
        block = union_all([f.box(a0, a1, -rt, h, z_back, boss_len(p, f, h, 0.0)),
                           *_to_bed(p, f, a0, a1, -rt, z_back, boss_len(p, f, h, 0.0))])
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
        inside += [f.cyl(bd, a, b, 0, boss_len(p, f, b, bd / 2)) for a, b in s.tof_holes]
        for a, b in s.tof_holes:   # the lower posts stand on a column, between the board and the wall, down to the bed
            inside += _to_bed(p, f, a - bd / 2, a + bd / 2, b, 0, boss_len(p, f, b, bd / 2), low=bd / 2)
    if s.amg:
        w, h = p.amg8833.size
        if s.amg_rails:
            inside.append(_rails(p, amg_frame(p), w, h))
        bd = p.amg8833
        can_a = bd.can[0] / 2 + s.clr   # each post is cut flat this far off the Grid-EYE can's centre line
        fa = amg_frame(p)
        flat = fa.box(bd.can_x - can_a, bd.can_x + can_a, -50, 50, -1, boss_len(p, fa, 50, 0.0) + 1)
        inside += [fa.cyl(s.amg_boss[0], a, b, 0, boss_len(p, fa, b, s.amg_boss[0] / 2)).cut(flat)
                   for a, b in amg_hole_ab(p)]   # M2.5
    if s.as7341:
        f, b = as_frame(p), p.as7341
        inside.append(f.cyl(s.as_boss[0], b.hole_x, b.hole_from_header_edge, 0, s.as_gap + 0.6))   # standoff to the hole
        inside.append(f.box(-4.0, 4.0, -2.0, 0, -b.pcb_t - s.clr, s.as_gap + 0.6))   # shelf under the bottom edge
        inside += _to_bed(p, f, -4.0, 4.0, -2.0, -b.pcb_t - s.clr, s.as_gap + 0.6)
    if s.radar:
        f = radar_frame(p)
        w, h, t = s.radar_board
        rt, grip, slot = s.rail
        zb, zf = -t - (slot - t) / 2, (slot - t) / 2
        wall_a = p.stack.seal_box[2] - p.stack.wrap_t - s.radar_pos[1] + 0.6   # into the side wall
        side = f.box(w / 2 - grip, wall_a, -rt, h, zb - rt, zf + rt).cut(f.box(w / 2 - grip, w / 2 + s.clr, 0, h + 5, zb, zf))
        # bottom ledge stops 3 short of the board's inboard edge: the holder carrier (|y| ≤ 29.5) is right under it
        bottom = f.box(-w / 2 + 3, wall_a, -rt, grip, zb - rt, zf + rt).cut(f.box(-w / 2 - 5, w / 2 + s.clr, -s.clr, grip + 1, zb, zf))
        # one M3 just above the top edge, near the outer corner: its shank stops the board sliding up out of the slots,
        # its head and this boss clamp the top edge. The boss hangs off a bar from the side wall, in front of the board
        # plane, so the board still slides in from the top before the screw goes in from behind
        inside.append(union_all([side, *([bottom] if s.radar_ledge else []), _radar_boss(p)]))
    if s.oled:
        f = oled_frame(p)
        from . import oled
        inside += [f.cyl(s.oled_boss[0], a, b, 0, s.oled_gap + 0.6) for a, b in oled.hole_centres(p.oled)]
    if s.speech:
        from . import speech_synth
        f = speech_frame(p)
        inside += [f.cyl(s.speech_boss[0], a, b, 0, s.speech_gap + 0.6) for a, b in speech_synth.hole_centres(p.speech)]
    adds = [k.intersect(env) for k in inside]
    if s.eyes:
        adds.append(eye_plinth(p))
        adds += eye_shades(p)
    return adds


def windows(p: Params) -> dict[str, cq.Shape]:
    """The sensor windows through the walls, each flared to its sensor's field of view (hood_cuts cuts them)."""
    s = p.sensors
    m, out = s.win_margin, p.stack.wrap_t + 1.0   # windows run 1.0 past the wall's outer face
    w = {}
    if s.tof:
        f = tof_frame(p)
        mw, mh, mt = TOF_MODULE   # the window starts at the module's top and leans out at the field of view
        # the window leans out at the field of view to past the wall's outer face, the top edge's end further for a tilt
        w["tof"] = f.flare(mw + 2 * m, mh + 2 * m, WIN_R, 0, s.tof_probe_b, mt,
                           reach(p, f, s.tof_probe_b + mh / 2 + m + 6) + out, s.tof_fov)
    if s.amg:
        d = math.hypot(*p.amg8833.lens) + 2 * m   # round the lens window, from the can's top
        fa = amg_frame(p)
        w["amg"] = fa.flare(d, d, d / 2, p.amg8833.can_x, amg_lens_b(p), p.amg8833.can[2],
                            reach(p, fa, amg_lens_b(p) + d / 2 + 6) + out, s.amg_fov)
    if s.as7341:
        h = p.as7341.size[1]
        b = p.as7341   # round the chip and both LEDs, from the chip's top
        ww, wh = 2 * b.led_dx + b.led[0], max(b.chip[1], b.led[1])
        win = as_frame(p).flare(ww + 2 * m, wh + 2 * m, wh / 2 + m, 0, h - b.chip_from_top, b.chip[2], s.as_gap + out,
                                s.as_fov)
        lo = as_window_down(p)
        if lo < s.as_fov:   # the hole is under the chip: the lower side leans out only as far as clears the standoff
            win = win.cut(as_frame(p).below(h - b.chip_from_top - wh / 2 - m, b.chip[2], lo))
        w["as7341"] = win
    if s.oled:
        from . import oled
        f, b = oled_frame(p), p.oled
        (ax, ay), (aw, ah) = oled.active_centre(b), b.active   # round the pixels, from the glass's top
        w["oled"] = f.flare(aw + 2 * m, ah + 2 * m, WIN_R, ax, ay, b.tape_t + b.glass[2], s.oled_gap + out, s.oled_view)
    return w


def _bezel(p: Params, outline: cq.Wire, n: cq.Vector, keep_clear: cq.Shape) -> cq.Shape:
    """A raised frame round an opening. `outline` is the opening's edge on the wall's outer face, n that face's outward
    normal. The frame stands win_bezel[1] proud and win_bezel[0] wide, its outer edge chamfered 45°; it follows the wall
    round a corner (it lies within its height of the outline everywhere) and stays out of `keep_clear`."""
    from shapely.geometry import Polygon
    st = _stack()
    bw, bh = p.sensors.win_bezel
    ring = outline.offset2D(bw, "arc")[0]
    base = cq.Solid.extrudeLinear(ring, [], n * 4.0).translate(n * -4.0)   # into the wall: meets a wall that curves away
    # the chamfer, from the face out: a ruled loft to the outline offset bw - bh (a tapered extrude of an offset wire
    # comes out invalid, and booleans on it hang)
    top = outline.offset2D(bw - bh, "arc")[0].translate(n * bh)
    cap = cq.Solid.makeLoft([ring, top], True)
    out = Polygon(st.wrap_outline(p))
    zb, zt = st.wall_bottom(p), st.deck_top(p)
    band = prism_xy(list(out.buffer(bh, join_style=1).exterior.coords)[:-1], zb, zt).cut(
        prism_xy(list(out.buffer(-p.stack.wrap_t, join_style=2).exterior.coords)[:-1], zb - 1, zt + 1))
    return union_all([base, cap]).intersect(band).cut(keep_clear)


def bezels(p: Params) -> list[cq.Shape]:
    """win_bezel frames round every window (where it crosses the wall's outer face) and round the speaker grille."""
    s = p.sensors
    if not active(p) or min(s.win_bezel) <= 0:
        return []
    from shapely.geometry import Polygon
    st = _stack()
    x0, _, x1, _ = Polygon(st.wrap_outline(p)).bounds
    out = []
    for name, win in windows(p).items():
        rear = name == "oled"
        x, n = (x0, cq.Vector(-1, 0, 0)) if rear else (x1, cq.Vector(1, 0, 0))
        # the window's edge on the face: a 0.01 slab out of the face (OCCT hangs on a solid cut by a bare plane face)
        sec = win.intersect(cq.Solid.makeBox(0.01, 400, 400, cq.Vector(x if rear else x - 0.01, -200, -80)))
        face = max((fc for fc in sec.Faces() if abs(fc.Center().x - x) < 1e-3), key=lambda fc: fc.Area())
        out.append(_bezel(p, face.outerWire(), n, win))
    if s.speech:   # one ring round the whole grille, a 1 mm land outside its holes
        f = speech_frame(p)
        r = s.speech_grille[2] / 2 + 1.0
        z = s.speech_gap + p.stack.wrap_t
        c = f.o + f.u * 0.0 + f.v * p.speech.speaker_y + f.n * z
        out.append(_bezel(p, cq.Wire.makeCircle(r, c, f.n), f.n, f.cyl(2 * r, 0.0, p.speech.speaker_y, z - 5, z + 5)))
    return out


def hood_cuts(p: Params) -> list[cq.Shape]:
    s = p.sensors
    deep = 12.0
    out = p.stack.wrap_t + 1.0                      # the grille runs 1.0 past the wall's outer face, as the windows do
    pilot_end = p.stack.wrap_t - s.screw_skin       # pilots into wall bosses end this far past the wall's inner face
    win = windows(p)
    cuts = []
    if s.tof:
        f = tof_frame(p)
        bd, pilot, depth = s.tof_boss
        cuts += [f.cyl(pilot, a, b, -0.1, depth) for a, b in s.tof_holes]
        cuts.append(win["tof"])
        bw, bh, tw, th = s.tof_board
        if s.tof_usb == "open":
            cuts.append(f.slot(12.5, 7.0, 0, bh + th / 2, -0.5, s.tof_gap + deep))
        elif s.tof_gap < 3.2 + s.clr:   # the USB-C stands 3.2: a relief in the wall only if it would reach it
            cuts.append(f.box(-5.0, 5.0, bh, bh + th + 0.5, -0.1, s.tof_gap + 0.6))
    if s.amg:
        fa = amg_frame(p)
        cuts.append(win["amg"])
        # each pilot runs 0.3 past the screw's tip (the post is longer than that at the top of a tilted board)
        cuts += [fa.cyl(s.amg_boss[1], a, b, -0.1, screw_len(p, "amg8833") - 1.3) for a, b in amg_hole_ab(p)]
        if s.amg_rails:   # the holes are 1 from the side edges: the heads need a counterbore in the rails' back lips
            pcb = p.amg8833.pcb_t
            cuts += [amg_frame(p).cyl(PAN["M2.5"][0] + 2 * s.clr, a, b, -pcb - 6, -pcb) for a, b in amg_hole_ab(p)]
    if s.radar:
        sa, sb = radar_screw_ab(p)
        cuts.append(radar_frame(p).cyl(s.radar_boss[1], sa, sb, -0.1, s.radar_boss[2] - s.screw_skin))
    if s.as7341:
        b = p.as7341
        cuts.append(win["as7341"])
        cuts.append(as_frame(p).cyl(s.as_boss[1], b.hole_x, b.hole_from_header_edge, -0.1, s.as_gap + pilot_end))
    if s.eyes:
        cuts += eye_plinth_cuts(p)
    if s.oled:
        from . import oled
        f, b = oled_frame(p), p.oled
        cuts.append(win["oled"])
        cuts += [f.cyl(s.oled_boss[1], a, bb, -0.1, s.oled_gap + pilot_end) for a, bb in oled.hole_centres(b)]
    if s.speech:
        from . import speech_synth
        f, b = speech_frame(p), p.speech
        cuts += [f.cyl(s.speech_boss[1], a, bb, -0.1, screw_len(p, "speech") - b.pcb_t + 0.3)
                 for a, bb in speech_synth.hole_centres(b)]
        d = s.speech_grille[0]   # one cut for the whole grille: the hood is cut once per entry
        cuts.append(union_all([f.cyl(d, a, bb, s.speech_gap - 0.5, s.speech_gap + out) for a, bb in speech_grille_ab(p)]))
    if driver_paths(p) is not None:
        cuts.append(driver_paths(p))
    return cuts


def apply(p: Params, hood: cq.Shape) -> cq.Shape:
    """Add the sensor mounts to the (unsplit) sealed hood."""
    if not active(p):
        return hood
    hood = union_all([hood, *hood_adds(p)])
    for k in hood_cuts(p):
        hood = hood.cut(k)
    return union_all([hood, *bezels(p)])


# ------------------------------------------------------------------ JD eyes: a bump that is part of the shell
def _eye_outline(p: Params, grow: float) -> tuple[float, float, float, float]:
    s = p.sensors
    w, h = s.eye_board[:2]
    g = s.clr + grow
    return -w / 2 - g, w / 2 + g, -g, h + g


def _eye_keepout(p: Params) -> cq.Shape:
    """What the bump must stay out of: the roof-screw driver paths and the LiDAR mount's clearance."""
    st = _stack()
    k = [d for d in (driver_paths(p),) if d is not None]
    if st.lidar_hole(p):   # closed lid: the bump stays whole, or its back face would open over the lid
        k.append(st.mount_clearance(p))
    return union_all(k) if k else None


SLEEVE = 1.0     # wall of the sleeves round the driver paths through the eye bump
EYE_RING = 2.4   # solid round each eye's light chamber: closes it off, and backs the sun hood's root (0.5 + 1.6 out)


def _eye_z(p: Params) -> tuple[float, float]:
    """Inner and outer face of the bump's front skin, above the board's back face."""
    s = p.sensors
    _, _, pcb, led = s.eye_board
    z_out = max(pcb + led + s.clr + s.eye_cover_t, screw_len(p, "eyes_top") + 0.3 + s.screw_skin)   # pilots end skin in
    return z_out - s.eye_cover_t, z_out


def _eye_bosses(p: Params, z0: float, z1: float) -> list[cq.Shape]:
    f = eye_frame(p)
    return [f.cyl(p.sensors.eye_boss[0], a, b, z0, z1) for a, b in eye_hole_ab(p)]


def _frustum(p: Params, rect: tuple[float, float, float, float], z_top: float, z_bot: float) -> cq.Shape:
    """Eye-frame frustum: `rect` (a0, a1, b0, b1) at z_top, every side sloping out at eye_taper down to z_bot."""
    a0, a1, b0, b1 = rect
    g = (z_top - z_bot) / math.tan(math.radians(p.sensors.eye_taper))

    def wire(r, z):
        x0, x1, y0, y1 = r
        return cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)],
                                   close=True)

    solid = cq.Solid.makeLoft([wire(rect, z_top), wire((a0 - g, a1 + g, b0 - g, b1 + g), z_bot)], True)
    return eye_frame(p).place(solid)


def _eye_top_cut(p: Params, inset: float) -> cq.Shape:
    """Above the face's top edge the slope's 45 deg would run almost flat over the lid (into the LiDAR): there the bump
    comes down to the lid at eye_taper from the horizontal instead. Everything above that plane (moved down by `inset`,
    normal to it) goes."""
    s = p.sensors
    f = eye_frame(p)
    _, _, _, b1 = _eye_outline(p, s.eye_wall)
    _, z_out = _eye_z(p)
    e = f.o + f.v * b1 + f.n * z_out
    t = math.tan(math.radians(s.eye_taper))
    c = math.cos(math.radians(s.eye_taper))
    # the board's pocket (eye_plinth_cuts) ends square to the slope at its top edge, from the skin down into the hood;
    # the slope is steeper than eye_taper, so that end face closes on this plane towards the lid (0.1 at the lid, which a
    # slicer drops, owner's print 2026-12-21): lift the plane until the wall over the whole end face is eye_wall
    j1 = _eye_outline(p, 0.0)[3]
    z_in, _ = _eye_z(p)
    ez = e.z
    for z in (z_in, -s.eye_proud - 3.0):
        q = f.o + f.v * j1 + f.n * z
        ez = max(ez, q.z - t * (q.x - e.x) + s.eye_wall / c)
    ex, ez = e.x, ez - inset / c
    pts = [(ex - 300, ez - 300 * t), (ex + 300, ez + 300 * t), (ex + 300, ez + 600), (ex - 300, ez + 600)]
    return _stack()._xz_prism(pts, -200, 200)


def _eye_outer(p: Params) -> cq.Shape:
    """The bump's outer frustum, deep enough to meet the slope and, past the lid's front edge, the lid."""
    s = p.sensors
    _, z_out = _eye_z(p)
    return _frustum(p, _eye_outline(p, s.eye_wall), z_out, -s.eye_proud - 14.0).cut(_eye_top_cut(p, 0.0))


def _eye_inner(p: Params) -> cq.Shape:
    """The outer frustum offset inward by the wall (eye_wall normal to every face)."""
    s = p.sensors
    _, z_out = _eye_z(p)
    k = s.eye_wall / math.sin(math.radians(s.eye_taper))
    a0, a1, b0, b1 = _eye_outline(p, s.eye_wall)
    return _frustum(p, (a0 + k, a1 - k, b0 + k, b1 - k), z_out, -s.eye_proud - 14.0).cut(_eye_top_cut(p, s.eye_wall))


def eye_plinth(p: Params) -> cq.Shape:
    """The bump, solid here (eye_plinth_cuts hollows it): a frustum whose sides taper at eye_taper from the front skin
    down into the slope (and the lid past its front edge), outside the hood only, plus sleeves round the driver paths."""
    s = p.sensors
    f = eye_frame(p)
    st = _stack()
    outer = _eye_outer(p)
    shell = outer.intersect(prism_xy(st.wrap_outline(p), st.wall_bottom(p), st.deck_top(p) + 40)).cut(_envelope(p, 0.0))
    # the driver paths cross the bump's lower corners: a sleeve round each keeps the bump closed (the board's edge is
    # 1.46 from a path, the sleeve takes 1.0 of that); it runs down through the slope skin
    zb = -s.eye_proud - 1.5
    big = 200.0
    paths, keep = driver_paths(p, SLEEVE), _eye_keepout(p)
    if paths is not None:
        shell = union_all([shell, paths.intersect(outer).intersect(f.box(-big, big, -big, big, zb, big))])
    return shell.cut(keep) if keep is not None else shell


def _eye_square(p: Params, se: int, grow: float, z0: float, z1: float, r: float = 0.0) -> cq.Shape:
    """A square block over one eye (se = ±1), `grow` outside its light chamber on every side, corners rounded r."""
    s = p.sensors
    w = s.eye_pocket[0] + 2 * grow
    q = cq.Workplane("XY", origin=(se * s.eye_leds[0], s.eye_led_b, z0)).rect(w, w).extrude(z1 - z0)
    return eye_frame(p).place((q.edges("|Z").fillet(r) if r > 0 else q).val())


def eye_shades(p: Params) -> list[cq.Shape]:
    """A sun hood round each eye, like a monitor's: a flat top and two cheeks standing square to the bump's face, open
    below. The cheeks' front edge runs down from the top, then cuts back to a shorter lower end."""
    s = p.sensors
    depth, foot, straight, t, r = s.eye_shade
    if depth <= 0:
        return []
    f = eye_frame(p)
    _, z_out = _eye_z(p)
    hi = s.eye_pocket[0] / 2 + s.eye_shade_clr   # half the opening
    ho = hi + t
    z0 = z_out - s.eye_skin / 2                  # rooted in the bump's skin, short of the chamber behind it
    b = s.eye_led_b
    side = [(b - hi, z0), (b - hi, z_out + foot), (b + hi - straight, z_out + depth), (b + ho, z_out + depth), (b + ho, z0)]
    keep = cq.Workplane("YZ", origin=(-100, 0, 0)).polyline(side).close().extrude(200)
    out = []
    for se in (1, -1):
        a = se * s.eye_leds[0]

        def arch(h: float, rad: float, z: float) -> cq.Workplane:   # half-width h, the two top corners rounded
            q = cq.Workplane("XY", origin=(a, b, z)).center(0, (h - hi - 5) / 2).rect(2 * h, h + hi + 5)
            q = q.extrude(z_out + depth + 1 - z)
            return q.edges("|Z and >Y").fillet(rad) if rad > 0 else q

        out.append(f.place(arch(ho, r, z0).cut(arch(hi, max(r - t, 0.0), z0 - 1)).intersect(keep).val()))
    return out


def eye_plinth_cuts(p: Params) -> list[cq.Shape]:
    """Hollow the bump (a wall of eye_wall all round) and open it into the hood, so the board goes in from inside, LEDs
    first; keep the bosses and the sleeves, M3 pilots in the bosses, and over each eye one open light chamber that leaves
    a smooth sheet of `eye_skin`."""
    s = p.sensors
    f = eye_frame(p)
    i0, i1, j0, j1 = _eye_outline(p, 0.0)
    _, _, pcb, _ = s.eye_board
    z_in, z_out = _eye_z(p)
    zb = -s.eye_proud - 1.5
    big = 200.0
    hollow = _eye_inner(p).intersect(f.box(-big, big, -big, big, zb - 1.5, z_in))
    hollow = union_all([hollow, f.box(i0, i1, j0, j1, zb - 1.5, z_in)])   # the board's own space, whatever the taper
    hollow = hollow.cut(union_all(_eye_bosses(p, pcb, z_in + 1)))       # the bosses stand from the board up to the skin
    if driver_paths(p) is not None:
        hollow = hollow.cut(driver_paths(p, SLEEVE))                     # and the sleeves round the driver paths
    if s.radar:
        hollow = hollow.cut(_radar_boss(p))                              # and the radar's screw boss
    z_led = pcb + s.eye_board[3] + s.clr
    hollow = hollow.cut(union_all([_eye_square(p, se, EYE_RING, z_led, z_in + 0.1) for se in (1, -1)]))   # solid round each
    bd, pilot, _ = s.eye_boss
    cuts = [hollow]
    cuts += [f.cyl(pilot, a, b, pcb - 0.1, eye_screw_len(p, b) + 0.3) for a, b in eye_hole_ab(p)]
    r = s.eye_pocket[1]
    cuts += [_eye_square(p, se, 0.0, z_led - 0.1, z_out - s.eye_skin, r) for se in (1, -1)]
    return cuts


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
        mw, mh, mt = TOF_MODULE
        parts = [f.box(-mw / 2, mw / 2, s.tof_probe_b - mh / 2, s.tof_probe_b + mh / 2, 0, mt),   # VL53L7CX module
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
    if s.speech:
        # the measured board (wave_rover_cad/speech_synth.py) is built in this frame: origin at its centre on the top face
        from . import speech_synth
        f = speech_frame(p)
        for name, (shape, rgba) in speech_synth.board_parts(p).items():
            out[f"sensor_{name}"] = (f.place(shape), rgba)
    for name, shape in screws(p).items():
        out[f"sensor_screw_{name}"] = (shape, SCREW_C)
    return out


SCREW_C = (0.75, 0.75, 0.78, 1.0)
PAN = {"M2.5": (5.0, 1.5), "M3": (5.6, 1.8)}   # ISO 7045 pan head dk, k


def _screw(f: Frame, size: str, a: float, b: float, z_seat: float, z_tip: float, shank_d: float) -> cq.Shape:
    """Pan-head screw in a sensor frame: head behind z_seat (the board's back face), shank (drawn at the pilot's
    diameter, so it does not read as an overlap with the boss) forward to z_tip."""
    dk, k = PAN[size]
    return union_all([f.cyl(dk, a, b, z_seat - k, z_seat), f.cyl(shank_d, a, b, z_seat, z_tip)])


def screws(p: Params) -> dict[str, cq.Shape]:
    """Every screw that holds a board (the only fixings besides the slots), for the model and the fit check. Each is
    screw_len from under its head: a tip past its pilot shows as an overlap with the hood."""
    s = p.sensors
    L = dict(s.screw_len)
    out = {}
    if s.tof:
        _, pilot, depth = s.tof_boss
        out["tof"] = union_all([_screw(tof_frame(p), "M3", a, b, -1.6, L["tof"] - 1.6, pilot) for a, b in s.tof_holes])
    if s.amg:
        out["amg8833"] = union_all([_screw(amg_frame(p), "M2.5", a, b, -p.amg8833.pcb_t, L["amg8833"] - p.amg8833.pcb_t,
                                           s.amg_boss[1])
                                    for a, b in amg_hole_ab(p)])
    if s.as7341:
        b = p.as7341
        out["as7341"] = _screw(as_frame(p), "M2.5", b.hole_x, b.hole_from_header_edge, -b.pcb_t, L["as7341"] - b.pcb_t,
                               s.as_boss[1])
    if s.radar:
        sa, sb = radar_screw_ab(p)
        out["c4001"] = _screw(radar_frame(p), "M3", sa, sb, -s.radar_board[2], L["c4001"] - s.radar_board[2],
                              s.radar_boss[1])
    if s.eyes:
        bd, pilot, _ = s.eye_boss
        out["jd_eyes"] = union_all([_screw(eye_frame(p), "M3", a, b, 0.0, eye_screw_len(p, b), pilot)
                                    for a, b in eye_hole_ab(p)])
    if s.oled:
        from . import oled
        out["oled"] = union_all([_screw(oled_frame(p), "M2.5", a, b, -p.oled.pcb_t, L["oled"] - p.oled.pcb_t,
                                              s.oled_boss[1])
                                 for a, b in oled.hole_centres(p.oled)])
    if s.speech:
        from . import speech_synth
        t = p.speech.pcb_t
        out["speech"] = union_all([_screw(speech_frame(p), "M3", a, b, -t, L["speech"] - t, s.speech_boss[1])
                                   for a, b in speech_synth.hole_centres(p.speech)])
    return out
