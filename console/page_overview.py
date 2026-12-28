"""Rover Console: the OVERVIEW page. The two check lists, the headline numbers with their last minute, the six
graphs looked at most, and the rover's attitude, heading, eyes and both 8x8 pictures at a glance."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

import _paths  # noqa: F401
import checks
import perception as pc
from plots import strip
from theme import FONT_MONO, INK2, INK3, LOG_INK
from widgets import Attitude, Checks, CompassDial, Eyes, Heat, Panel, Plan, Tile, clock

# (label, unit, decimals, channel, is a temperature)
TILES = (("BATTERY", "V", 2, "v", False), ("CURRENT", "mA", 0, "ma", False), ("POWER", "W", 2, "w", False),
         ("LOOP", "/s", 0, "loop_hz", False), ("HEAP FREE", "kB", 1, "heap", False), ("ROUND TRIP", "ms", 0, "rtt", False),
         ("ROVER WI-FI", "dBm", 0, "rssi_rover", False), ("PC WI-FI", "dBm", 0, "rssi_pc", False),
         ("ESP32 CHIP", "°", 0, "temp", True), ("IMU CHIP", "°", 1, "imu_temp", True),
         ("COMMANDS", "/s", 0, "cmd_s", False), ("ToF NEAREST", "m", 2, "tof_near", False))
STRIPS = ("v", "ma", "att", "gyro", "rtt", "sig")


def heat_rgb(t: list) -> tuple:
    """A thermal frame in the iron palette, at least 4 C across so an empty room stays dark. Returns (64 colours,
    low, high)."""
    lo, hi = min(t), max(t)
    if hi - lo < 4.0:
        mid = (lo + hi) / 2.0
        lo, hi = mid - 2.0, mid + 2.0
    return [pc.heat_colour((v - lo) / (hi - lo)) for v in t], lo, hi


def depth_rgb(d: list, zones) -> list:
    """A ToF frame in greys, white nearest; the rover's own body and zones that read nothing are black."""
    out = []
    for i, mm in enumerate(d):
        own = zones is not None and zones[i] is not None and zones[i].kind == "self"
        g = 0 if own else int(255 * pc.depth_shade(mm))
        out.append((g, g, g))
    return out


class OverviewPage(QWidget):
    name = "OVERVIEW"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        grid = QGridLayout(self)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setSpacing(4)
        left = QVBoxLayout()
        left.setSpacing(4)
        self.health, self.sensors = Checks(104), Checks(96)
        left.addWidget(Panel("HEALTH", self.health))
        left.addWidget(Panel("SENSOR CHECK", self.sensors))
        self.warn = QLabel()
        self.warn.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.warn.setTextFormat(Qt.TextFormat.RichText)
        self.warn.setContentsMargins(6, 3, 6, 3)
        left.addWidget(Panel("EVENT LOG: NEWEST", self.warn), 1)
        mid = QVBoxLayout()
        mid.setSpacing(4)
        tiles = QGridLayout()
        tiles.setSpacing(4)
        self.tiles = []
        for i, (label, unit, nd, ch, temp) in enumerate(TILES):
            t = Tile(label, f"°{win.unit}" if temp else unit, nd)
            self.tiles.append((t, ch, temp))
            tiles.addWidget(t, i // 6, i % 6)
        mid.addLayout(tiles)
        charts = QGridLayout()
        charts.setSpacing(4)
        self.strips = [strip(k, self.feed.hist, win.unit) for k in STRIPS]
        for i, s in enumerate(self.strips):
            charts.addWidget(s, i // 2, i % 2)
        mid.addLayout(charts, 1)
        right = QVBoxLayout()
        right.setSpacing(4)
        self.att, self.dial = Attitude(), CompassDial()
        row = QHBoxLayout()
        row.setContentsMargins(2, 2, 2, 2)
        for w in (self.att, self.dial):
            w.setFixedHeight(146)
            row.addWidget(w)
        right.addWidget(Panel("ATTITUDE, HEADING  (fused)", row))
        self.eyes = Eyes()
        self.eyes.setFixedHeight(84)
        self.eyes_text = QLabel()
        self.eyes_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box = QVBoxLayout()
        box.setContentsMargins(2, 2, 2, 4)
        box.addWidget(self.eyes)
        box.addWidget(self.eyes_text)
        self.eyes_panel = Panel("EYES", box)
        right.addWidget(self.eyes_panel)
        self.thermal, self.depth = Heat(), Heat()
        row = QHBoxLayout()
        row.setContentsMargins(4, 4, 4, 4)
        for w in (self.thermal, self.depth):
            w.setFixedHeight(150)
            row.addWidget(w)
        self.pics = Panel("THERMAL, ToF DEPTH", row)
        right.addWidget(self.pics)
        self.plan = Plan()
        self.p_plan = Panel("PLAN", self.plan)
        right.addWidget(self.p_plan, 1)
        grid.addLayout(left, 0, 0)
        grid.addLayout(mid, 0, 1)
        grid.addLayout(right, 0, 2)
        grid.setColumnMinimumWidth(0, 440)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(2, 330)

    def refresh(self, now: float) -> None:
        f, h, unit = self.feed, self.feed.hist, self.win.unit
        self.health.set(checks.health_rows(f, now))
        self.sensors.set(checks.sensor_rows(f, now, unit))
        for tile, ch, temp in self.tiles:
            v = h.last(ch, now, 8.0)
            xs, ys = h.series(ch, now, 60.0)
            if temp and unit == "F":
                v, ys = (None if v is None else pc.c_to_f(v)), ys * 9.0 / 5.0 + 32.0
            tile.set(v, xs, ys)
        for s in self.strips:
            s.refresh(now, self.win.span)
        fused = f.fusion.att if f.fusion.att and now - f.fusion.att.get("at", -1e9) < 3.0 else None
        if fused:                                          # the console's own estimate (fusion.py), with its error
            self.att.set(fused["roll"], fused["pitch"])
            self.dial.set(fused["hdg"], "--" if fused["hdg"] is None else
                          f"fused ±{fused['sd_hdg']:.1f}°" + ("" if fused["mag_used"] is not False else ", compass not used"))
        else:                                              # no raw IMU frames (yet): what the board says
            self.att.set(h.last("r", now, 3.0), h.last("p", now, 3.0))
            fresh = f.compass.heading is not None and now - f.compass.at < 3.0
            self.dial.set(f.compass.heading if fresh else None,
                          "magnetic" if f.compass.fits else "uncalibrated: spin once")
        self._eyes(now)
        t = f.amg if f.senses.get("amg", now) else None
        if t:
            rgb, lo, hi = heat_rgb(t)
            self.thermal.set(rgb)
            self.pics.set_title(f"THERMAL {checks.f_of(lo, unit):.0f} to {checks.f_of(hi, unit):.0f} °{unit}, ToF DEPTH")
        else:
            self.thermal.set(None, note=f.senses.why_not("amg", now))
        d = f.tof if f.senses.get("tof", now) else None
        self.depth.set(depth_rgb(d, f.zones) if d else None, note=f.senses.why_not("tof", now))
        self.plan.set(f.zones if d else None, f.senses.get("rad", now), pc.hot_spot(t) if t else None)
        self.p_plan.set_title(f"PLAN  ({self.plan.reach:.0f} m ahead)")
        self._log()

    def _eyes(self, now: float) -> None:
        e = self.feed.frame(1013, 5.0)
        if not e:
            self.eyes.set(None, note="NO DATA")
            self.eyes_text.setText("")
            return
        seg = self.feed.emotes[-1] if self.feed.emotes else None
        held = now - seg["t"] if seg else 0.0
        sim = self.win.eyes
        fr = sim.frame(e.get("e"), held) if e.get("on") else None
        note = "" if fr or not e.get("on") else ("no simulator" if sim.available is False else "")
        self.eyes.set(fr[0] if fr else None, fr[1] if fr else 0, (e.get("br", 100) or 0) / 100.0, note)
        self.eyes_text.setText(f'<b>{e.get("name", "?")}</b> <span style="color:{INK2}">because</span> {e.get("why", "?")}'
                               f' <span style="color:{INK3}">for {held:.0f} s</span>' if e.get("on") else
                               f'<span style="color:{INK2}">engine off</span>')

    def _log(self) -> None:
        with self.feed.lock:
            rows = self.feed.log_lines[-40:][::-1]       # newest at the top: the panel shows as many as fit
        if not rows:
            self.warn.setText(f'<span style="color:{INK3}">no lines yet</span>')
            return
        out = []
        for _, ms, letter, text, wall in rows:
            when = clock(wall) if wall else f"{ms / 1000:9.1f}"
            out.append(f'<span style="font-family:{FONT_MONO};color:{INK3}">{when}</span>&nbsp;'
                       f'<span style="font-family:{FONT_MONO};color:{LOG_INK.get(letter, INK2)}">{letter}</span>&nbsp;'
                       f'<span style="font-family:{FONT_MONO}">{text}</span>')
        self.warn.setText("<br>".join(out))
