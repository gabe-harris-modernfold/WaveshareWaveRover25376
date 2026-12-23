"""Rover Deck: the dash, the page the app opens on. The ROVER panel (volts and their graph, attitude, compass), the
DRIVE panel and the CONTROLS panel. A mix-in of rover_deck.App."""
import math
import time

import _paths  # noqa: F401  local/ on the import path
from gamepad_map import OD_FULL, TRIGGER_ON, od_frac, squeeze_frac
from link import VHIST_S
from theme import (BAD, BLK, CHIP, EARTH, FAINT, GOOD, INK, MUTED, OD_COL, ROW_DY, ROW_Y0, YEL, YEL_DIM)

VG_MIN_T = 10.0              # the voltage graph shows at least this many seconds, so the first readings are not one tall streak
VG_MIN_SPAN = 0.05           # V: the tightest it zooms (the rover reports v to about 0.01 V)
VG_EASE = 0.15               # each frame the view moves this fraction toward the fit (it widens at once)
LOW_V, WARN_V = 10.2, 10.8   # 3S pack, ~3.4 / 3.6 V per cell (rough)
NO_BATT_V = 6.0               # a 3S pack never reads this low; USB power alone reads ~0.6 V (bench 2026-12-18)



def vgraph_view(pts, now: float, prev=None, ease: float = VG_EASE) -> tuple:
    """(seconds, low V, high V) for the voltage graph. Time covers the readings (VG_MIN_T to VHIST_S); volts cover
    their lowest to highest with a fifth of the range spare at each side, at least VG_MIN_SPAN tall, so a flat
    reading on the charger still shows its small wobbles. prev, the last frame's view, eases toward that, except that
    it widens at once so the line is never cut off."""
    t_span = min(VHIST_S, max(VG_MIN_T, now - pts[0][0]))
    vs = [v for _, v in pts]
    vmin, vmax = min(vs), max(vs)
    span = max(VG_MIN_SPAN, (vmax - vmin) * 1.4)
    mid = (vmin + vmax) / 2.0
    lo, hi = mid - span / 2.0, mid + span / 2.0
    if prev is None:
        return t_span, lo, hi
    _, plo, phi = prev
    return t_span, min(plo + ease * (lo - plo), vmin), max(phi + ease * (hi - phi), vmax)


class DashPage:
    def draw_battery(self) -> None:
        """Left panel, top to bottom: volts, the voltage graph, the attitude indicator, roll/pitch/board, the compass."""
        self.panel(40, 110, 370, 650, "ROVER")
        fb = self.link.feedback
        v = fb.get("v")
        col = MUTED
        if isinstance(v, (int, float)) and v < NO_BATT_V:       # board on USB power: likely dev mode, motors off
            self.text("NO BATTERY", 52, YEL, 62, 166)
            self.text(f"USB {v:.1f} V", 34, INK, 62, 214)
        elif isinstance(v, (int, float)) and self.cfg.get("power") == "adapter":   # drives on the charger cord alone
            self.text("NO CELLS", 52, YEL, 62, 166)
            self.text(f"CORD {v:.1f} V", 34, INK, 62, 214)
            col = YEL
        elif isinstance(v, (int, float)):                       # 3S pack, rough scale
            col = BAD if v < LOW_V else YEL if v < WARN_V else GOOD
            self.text(f"{v:.1f} V", 60, col, 62, 164)
            if v < LOW_V:
                self.text("LOW BATTERY", 34, BAD, 388, 190, "midright")
            self.segments(62, 222, 326, 12, 13, (v - 9.0) / (12.6 - 9.0), col)
        else:
            self.text("-- V", 60, FAINT, 62, 164)
        self.draw_vgraph(62, 250, 326, 80, col, cells=self.cfg.get("power") != "adapter")
        r, p = fb.get("r"), fb.get("p")
        ok = isinstance(r, (int, float)) and isinstance(p, (int, float))
        self.draw_horizon(62, 340, 326, 176, r if ok else None, p if ok else None)
        for i, (k, label, fmt) in enumerate((("r", "ROLL", "{:.1f}°"), ("p", "PITCH", "{:.1f}°"), ("temp", "BOARD", "{:.0f}°C"))):
            val = fb.get(k)
            x = 62 + i * 112
            self.text(label, 26, MUTED, x, 524)
            self.text(fmt.format(val) if isinstance(val, (int, float)) else "--", 40, INK, x, 548)
        cp = self.link.compass
        fresh = cp.heading is not None and time.monotonic() - cp.at < 2.0
        self.draw_compass(62, 600, 326, 76, cp.heading if fresh else None)
        if fresh:                                               # magnetic; uncalibrated until it has seen one spin
            note = "" if cp.fits or self.cfg.get("mag_centre") else "  SPIN TO CAL"
            self.text(f"HDG {cp.heading:03.0f}°{note}", 34, INK, 225, 686, "midtop")

    def draw_vgraph(self, x: int, y: int, w: int, h: int, col, cells: bool = True) -> None:
        """Voltage over time, newest at the right. Zooms itself to the readings (vgraph_view)."""
        pg, s = self.pg, self.screen
        box = pg.Rect(x, y, w, h)
        pg.draw.rect(s, BLK, box, border_radius=8)
        now = time.monotonic()
        pts = [(t, v) for t, v in list(self.link.v_hist) if now - t <= VHIST_S]
        if len(pts) < 2:
            self.vg_view = None
            self.text("NO DATA YET", 30, FAINT, box.centerx, box.centery, "center")
            return
        self.vg_view = vgraph_view(pts, now, self.vg_view)
        t_span, lo, hi = self.vg_view
        px0, px1, py0, py1 = x + 66, x + w - 8, y + 8, y + h - 8

        def at(t, v):
            return (px1 - (now - t) / t_span * (px1 - px0), py1 - (v - lo) / (hi - lo) * (py1 - py0))

        for frac in (0.0, 0.5, 1.0):                   # faint grid
            gy = py1 - frac * (py1 - py0)
            pg.draw.line(s, CHIP, (px0, gy), (px1, gy), 1)
        if cells and lo < LOW_V < hi:                  # the low-battery line
            ly = at(now, LOW_V)[1]
            for gx in range(px0, px1, 12):
                pg.draw.line(s, BAD, (gx, ly), (min(px1, gx + 6), ly), 2)
        s.set_clip(pg.Rect(px0, y + 2, px1 - px0, h - 4))
        pg.draw.lines(s, col, False, [at(t, v) for t, v in pts], 3)
        s.set_clip(None)
        nd = 2 if hi - lo < 1.0 else 1
        self.text(f"{hi:.{nd}f}", 24, MUTED, x + 6, py0 - 2)
        self.text(f"{lo:.{nd}f}", 24, MUTED, x + 6, py1 - 22)
        span = f"{t_span:.0f} s" if t_span < 120 else f"{t_span / 60:.0f} min"
        self.text(span, 22, FAINT, px0 + 4, py1 - 20)

    def draw_horizon(self, x: int, y: int, w: int, h: int, roll, pitch) -> None:
        """Attitude indicator. Firmware r is positive with the left side down and p positive nose up (the opposite of
        REP-103, six-face check 2026-12-18), so the horizon turns clockwise for +r and drops for +p."""
        pg, s = self.pg, self.screen
        box = pg.Rect(x, y, w, h)
        pg.draw.rect(s, BLK, box, border_radius=8)
        cx, cy = box.center
        k = (h / 2 - 26) / 30.0                       # px per degree: +-30 deg reach the scale ends
        if roll is None:
            self.horizon_scales(x, y, w, cy, k)
            self.text("NO DATA YET", 30, FAINT, cx, cy, "center")
            return
        a = math.radians(max(-80.0, min(80.0, roll)))
        ca, sa = math.cos(a), math.sin(a)
        hx, hy = cx, cy + max(-35.0, min(35.0, pitch)) * k
        s.set_clip(box.inflate(-6, -6))
        far = 2 * w
        p1, p2 = (hx - far * ca, hy - far * sa), (hx + far * ca, hy + far * sa)
        pg.draw.polygon(s, EARTH, [p1, p2, (p2[0] - far * sa, p2[1] + far * ca), (p1[0] - far * sa, p1[1] + far * ca)])
        for deg in (-20, -10, 10, 20):                # pitch ladder: +deg lies above the horizon
            mx, my = hx + sa * deg * k, hy - ca * deg * k
            ln = 34 if deg % 20 == 0 else 20
            pg.draw.line(s, MUTED, (mx - ln * ca, my - ln * sa), (mx + ln * ca, my + ln * sa), 2)
        pg.draw.line(s, YEL, p1, p2, 3)
        s.set_clip(None)
        self.horizon_scales(x, y, w, cy, k)
        R = h / 2 - 8                                  # roll scale and pointer
        for deg in (-30, -20, -10, 0, 10, 20, 30):
            t = math.radians(-90 + deg)
            r0 = R - (10 if deg % 30 == 0 else 6)
            pg.draw.line(s, INK, (cx + r0 * math.cos(t), cy + r0 * math.sin(t)), (cx + R * math.cos(t), cy + R * math.sin(t)), 2)
        t = math.radians(-90 + max(-45.0, min(45.0, roll)))
        tip = (cx + (R - 12) * math.cos(t), cy + (R - 12) * math.sin(t))
        nx, ny = math.cos(t), math.sin(t)
        pg.draw.polygon(s, YEL, [tip, (tip[0] - 12 * nx - 7 * ny, tip[1] - 12 * ny + 7 * nx),
                                 (tip[0] - 12 * nx + 7 * ny, tip[1] - 12 * ny - 7 * nx)])
        for side in (-1, 1):                          # the fixed rover mark
            pg.draw.line(s, YEL, (cx + side * 60, cy), (cx + side * 22, cy), 5)
            pg.draw.line(s, YEL, (cx + side * 22, cy), (cx, cy + 12), 5)
        pg.draw.circle(s, YEL, (cx, cy), 4)

    def horizon_scales(self, x: int, y: int, w: int, cy: int, k: float) -> None:
        for deg in range(-30, 31, 10):                # pitch scales down both sides
            ty = cy - deg * k
            ln = 14 if deg % 30 == 0 else 8
            for sx, d in ((x + 6, 1), (x + w - 6, -1)):
                self.pg.draw.line(self.screen, INK, (sx, ty), (sx + d * ln, ty), 2)
            if deg % 30 == 0:
                lab = f"{deg:+d}" if deg else "0"
                self.text(lab, 24, INK, x + 24, ty, "midleft")
                self.text(lab, 24, INK, x + w - 24, ty, "midright")

    def draw_drive(self) -> None:
        self.panel(430, 110, 420, 650, "DRIVE")
        col = {"DRIVING": GOOD, "OVERDRIVE": OD_COL, "NO LINK": BAD, "NO CONTROLLER": BAD}.get(self.status, YEL)
        self.text(self.status, 46 if len(self.status) < 18 else 38, col, 640, 186, "center")
        px, py = self.pointing()
        rx = self.pad.axis("rx") if self.pad else 0.0
        rt = self.throttle()
        for cx, label, dx, dy in ((540, "POINT", px, py), (740, "STEER", rx, 0)):
            self.dial(cx, 304, 74, dx, dy)
            self.text(label, 30, MUTED, cx, 394, "midtop")
        v, w = self.drive
        self.segments(470, 440, 20, 130, 8, abs(v) / max(0.01, self.linear()), OD_COL if self.od.on else YEL, vertical=True)
        self.segments(790, 440, 20, 130, 8, abs(w) / max(0.01, self.cfg["angular"]), YEL, vertical=True)
        self.text(f"{v:+.2f}", 92, INK, 640, 476, "center")
        self.text("m/s", 34, MUTED, 640, 526, "center")             # approximate: open-loop
        gz = self.link.gz if time.monotonic() - self.link.gz_at < 1.0 else None
        turn = f"TURN {gz:+.0f}°/s" if gz is not None else f"TURN {w:+.2f} rad/s"
        self.text(turn, 34, INK, 640, 568, "center")
        if self.od.on:
            self.text(f"OVERDRIVE {int(od_frac(rt) * 100)}%", 34, OD_COL, 640, 616, "center")
        elif self.od.armed:
            self.text("OD: EASE OFF" if rt >= OD_FULL else "OD: FULL SQUEEZE", 34, OD_COL, 640, 616, "center")
        else:
            label = f"THROTTLE {int(squeeze_frac(rt) * 100)}%" if rt >= TRIGGER_ON else "THROTTLE OFF"
            self.text(label, 34, MUTED, 640, 616, "center")
        self.text(self.floor().upper(), 30, FAINT, 640, 664, "center")

    def draw_controls(self) -> None:
        self.panel(880, 110, 360, 650, "CONTROLS")
        for i, row in enumerate(self.control_rows()):    # a row is painted again only when its words change
            self.paint_once(("row", i) + tuple(row), (900, ROW_Y0 + i * ROW_DY, 320, 44),
                       lambda i=i, row=row: self.paint_control_row(i, *row))

    def paint_control_row(self, i: int, k: str, d: str, on: bool, b: str) -> None:
        y = ROW_Y0 + i * ROW_DY
        fill = (BAD if d == "STOP" else YEL) if on else CHIP
        if on:
            self.key((900, y, 130, 38), fill)
        else:
            self.pg.draw.rect(self.screen, fill, (900, y, 130, 38), border_radius=8)
        self.text(k, 28, BLK if on else FAINT, 965, y + 19, "center")
        self.text(d, 34, INK if on else FAINT, 1042, y + 19, "midleft")
        if on and b:                                             # tappable: a small hand-off mark
            self.pg.draw.polygon(self.screen, YEL_DIM, [(1206, y + 11), (1216, y + 19), (1206, y + 27)])
