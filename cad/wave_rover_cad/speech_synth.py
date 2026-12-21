"""DFRobot Gravity speech synthesis module (DFR0760), the owned board, in its own board frame.
Dimensions: params.SpeechSynthBoard (from DFRobot's dimension drawing).

Frame: origin at the board centre on the top (silkscreen) face, +z out of it, +y away from the Gravity socket (socket
at the -y edge). Looking at the top face with the socket at the bottom: D/T, C/R, GND, VCC from -x to +x. The PCB
fills z -pcb_t..0; the speaker, socket and slide switch stand on the top face, the back keep-out hangs below it.
"""

from __future__ import annotations

import math

import cadquery as cq

from .geom import box, cyl, union_all
from .params import Params, SpeechSynthBoard

PCB = (0.06, 0.06, 0.07, 1.0)       # black solder mask (drawing title block)
RING = (0.80, 0.80, 0.82, 1.0)      # tinned pads
SPEAKER = (0.16, 0.16, 0.17, 1.0)
SPK_CONE = (0.45, 0.45, 0.47, 1.0)
CONN = (0.93, 0.93, 0.90, 1.0)      # natural PH-style housing
PLUG = (0.95, 0.95, 0.92, 1.0)
WIRES = (0.75, 0.15, 0.10, 1.0)
SWITCH = (0.10, 0.10, 0.10, 1.0)
KNOB = (0.85, 0.85, 0.85, 1.0)
KEEPOUT = (0.30, 0.55, 0.85, 0.45)  # translucent: a ⚠️ guess, not a part


def hole_centres(b: SpeechSynthBoard) -> list[tuple[float, float]]:
    """Mounting hole centres from the origin (board centre): one per corner."""
    x, y = b.hole_spacing[0] / 2, b.hole_spacing[1] / 2
    return [(-x, -y), (x, -y), (-x, y), (x, y)]


def pin_positions(b: SpeechSynthBoard) -> dict[str, tuple[float, float]]:
    """Gravity socket contacts (x, y at the socket's mid-depth), D/T at -x."""
    n = len(b.conn_pins)
    y = sum(b.conn_y) / 2
    return {name: ((i - (n - 1) / 2) * b.conn_pitch, y) for i, name in enumerate(b.conn_pins)}


def vent_centres(b: SpeechSynthBoard) -> list[tuple[float, float]]:
    pts = [(0.0, b.speaker_y)]
    for k in range(6):
        a = math.radians(60 * k)
        pts.append((b.vent_pitch * math.cos(a), b.speaker_y + b.vent_pitch * math.sin(a)))
    return pts


def _rounded(w: float, h: float, z0: float, t: float, r: float) -> cq.Shape:
    return cq.Workplane("XY").workplane(offset=z0).rect(w, h).extrude(t).edges("|Z").fillet(r).val()


def _pad(d: float, hole: float, x: float, y: float, b: SpeechSynthBoard) -> list[cq.Shape]:
    """Plated ring on both faces round a through hole."""
    out = []
    for z0 in (0.0, -b.pcb_t - 0.03):
        out.append(cyl(d, 0.03, (x, y, z0), (0, 0, 1)).cut(cyl(hole, 1, (x, y, z0 - 0.5), (0, 0, 1))))
    return out


def board_parts(p: Params) -> dict[str, tuple[cq.Shape, tuple]]:
    b = p.speech
    w, h = b.size
    pcb = _rounded(w, h, -b.pcb_t, b.pcb_t, b.corner_r)
    rings: list[cq.Shape] = []

    def drill(d: float, x: float, y: float) -> None:
        nonlocal pcb
        pcb = pcb.cut(cyl(d, b.pcb_t + 2, (x, y, -b.pcb_t - 1), (0, 0, 1)))

    for hx, hy in hole_centres(b):
        drill(b.hole_d, hx, hy)
        rings += _pad(b.ring_d, b.hole_d, hx, hy, b)
    for vx, vy in vent_centres(b):
        drill(b.vent_d, vx, vy)
    for sx in (-b.spk_pad_x, b.spk_pad_x):
        drill(1.0, sx, b.speaker_y)                       # ⚠️ wire hole Ø (pad Ø from the drawing)
        rings += _pad(b.spk_pad_d, 1.0, sx, b.speaker_y, b)
    for ay in b.aout_y:
        drill(0.8, b.aout_x, ay)                          # ⚠️ hole Ø
        rings += _pad(b.aout_d, 0.8, b.aout_x, ay, b)

    parts: dict[str, tuple[cq.Shape, tuple]] = {"speech_pcb": (pcb, PCB), "speech_pads": (union_all(rings), RING)}

    # speaker: a can with a shallow cone face, on the chosen face
    up = 1 if b.speaker_face == "top" else -1
    z0 = 0.0 if up > 0 else -b.pcb_t
    can = cyl(b.speaker_d, b.speaker_h, (0.0, b.speaker_y, z0), (0, 0, up))
    face_z = z0 + up * b.speaker_h
    cone = cyl(b.speaker_d * 0.72, 0.3, (0.0, b.speaker_y, face_z - up * 0.3), (0, 0, up))
    parts["speech_speaker"] = (can.cut(cone), SPEAKER)
    parts["speech_speaker_cone"] = (cone, SPK_CONE)

    # Gravity socket: side entry, opening at the -y edge, with the contact cavity cut in from the open face
    (x0, x1), (y0, y1) = b.conn_x, b.conn_y
    body = box((x0 + x1) / 2, (y0 + y1) / 2, b.conn_h / 2, x1 - x0, y1 - y0, b.conn_h)
    n = len(b.conn_pins)
    cav_w, cav_d, cav_h = (n - 1) * b.conn_pitch + 1.9, (y1 - y0) - 1.5, b.conn_h - 1.6   # ⚠️ PH-style cavity
    body = body.cut(box((x0 + x1) / 2, y0 + cav_d / 2 - 0.01, 0.8 + cav_h / 2, cav_w, cav_d, cav_h))
    parts["speech_socket"] = (body, CONN)

    if b.plug:
        plug_in = cav_d - 0.5
        y_out = y0 - b.plug_out
        plug = box((x0 + x1) / 2, (y0 + plug_in + y_out) / 2, 0.8 + cav_h / 2,
                   cav_w - 0.2, plug_in - y_out + y0, cav_h - 0.2)
        parts["speech_plug"] = (plug, PLUG)
        wires = [cyl(b.wire_d, b.wire_stub, (x, y_out, 0.8 + cav_h / 2), (0, -1, 0))
                 for x, _ in pin_positions(b).values()]
        parts["speech_wires"] = (union_all(wires), WIRES)

    # I2C/UART slide switch
    (sx0, sx1), (sy0, sy1) = b.switch_x, b.switch_y
    parts["speech_switch"] = (box((sx0 + sx1) / 2, (sy0 + sy1) / 2, b.switch_h / 2, sx1 - sx0, sy1 - sy0, b.switch_h),
                              SWITCH)
    kx = b.knob_x[0] if b.mode.upper() == "I2C" else b.knob_x[1]
    kl, kw, kh = b.knob
    parts["speech_knob"] = (box(kx, (sy0 + sy1) / 2, b.switch_h + kh / 2, kl, kw, kh), KNOB)

    kx_, ky_, kz_ = b.back_keepout
    parts["speech_back_keepout"] = (box(0.0, 0.0, -b.pcb_t - kz_ / 2, kx_, ky_, kz_), KEEPOUT)
    return parts


def envelope(p: Params) -> dict:
    """Bounding box of the module in its frame (with the plug and wires when drawn), and what a mount needs."""
    bb = union_all(s for s, _ in board_parts(p).values()).BoundingBox()
    b = p.speech
    return {
        "xmin": round(bb.xmin, 2), "xmax": round(bb.xmax, 2),
        "ymin": round(bb.ymin, 2), "ymax": round(bb.ymax, 2),
        "zmin": round(bb.zmin, 2), "zmax": round(bb.zmax, 2),
        "hole_spacing_xy": list(b.hole_spacing),
        "plug_past_edge": round(-b.size[1] / 2 - bb.ymin, 2),
        "top_height": round(bb.zmax, 2),
        "back_clearance": round(-bb.zmin - b.pcb_t, 2),
    }
