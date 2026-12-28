"""Rover Console: the PERCEPTION page. What the four P1 sensors see: the thermal frame and the ToF frame with every
cell's number, the plan worked out from the ToF, the light spectrum, what the person tracker makes of it all, and
each sensor's readings over time. The pictures use Rover Deck's own perception code (deck/perception.py,
deck/person_track.py), so both apps sort a frame the same way."""
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QWidget

import _paths  # noqa: F401
import checks
import perception as pc
from page_overview import depth_rgb, heat_rgb
from person_track import Tracker
from plots import strip
from widgets import KV, Heat, Panel, Plan, Spectrum

STRIPS = ("tof", "tofn", "therm", "radr", "rads", "rade", "light", "spec", "reads", "errs")


class SensePage(QWidget):
    name = "PERCEPTION"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        self.tracker = Tracker()
        grid = QGridLayout(self)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.thermal, self.depth, self.plan, self.light, self.contact = Heat(), Heat(), Plan(), Spectrum(), KV(1, 78)
        self.p_thermal, self.p_depth = Panel("THERMAL", self._pad(self.thermal)), Panel("ToF DEPTH", self._pad(self.depth))
        self.p_plan, self.p_light = Panel("PLAN", self.plan), Panel("LIGHT", self.light)
        self.stats = KV(1, 78)
        side = QGridLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(4)
        side.addWidget(Panel("CONTACT (person tracker)", self.contact), 0, 0)
        side.addWidget(Panel("POLLER", self.stats), 1, 0)
        side.setRowStretch(2, 1)
        for w, stretch in ((self.p_thermal, 4), (self.p_depth, 4), (self.p_plan, 4), (self.p_light, 3)):
            top.addWidget(w, stretch)
        top.addLayout(side, 3)
        grid.addLayout(top, 0, 0)
        charts = QGridLayout()
        charts.setSpacing(4)
        self.strips = [strip(k, self.feed.hist, win.unit) for k in STRIPS]
        for i, s in enumerate(self.strips):
            charts.addWidget(s, i // 5, i % 5)
        grid.addLayout(charts, 1, 0)
        grid.setRowStretch(0, 5)
        grid.setRowStretch(1, 4)

    @staticmethod
    def _pad(w: QWidget):
        box = QHBoxLayout()
        box.setContentsMargins(4, 4, 4, 4)
        box.addWidget(w)
        return box

    def refresh(self, now: float) -> None:
        f, sn, unit = self.feed, self.feed.senses, self.win.unit
        t = f.amg if sn.get("amg", now) else None
        hot = pc.hot_spot(t) if t else None
        if t:
            rgb, lo, hi = heat_rgb(t)
            self.thermal.set(rgb, [f"{checks.f_of(v, unit):.0f}" for v in t], (round(hot["col"]), round(hot["row"])) if hot else None)
            self.p_thermal.set_title(f"THERMAL  {checks.f_of(min(t), unit):.1f} to {checks.f_of(max(t), unit):.1f} °{unit}"
                                     + (f"   warm spot {checks.f_of(hot['c'], unit):.1f} °{unit}" if hot else ""))
        else:
            self.thermal.set(None, note=sn.why_not("amg", now))
            self.p_thermal.set_title("THERMAL")
        d = f.tof if sn.get("tof", now) else None
        zones = f.zones if d else None
        if d:
            walls = [(z.x, i) for i, z in enumerate(zones) if z and z.kind == "wall"]
            near = min(walls)[1] if walls else None
            self.depth.set(depth_rgb(d, zones), ["--" if not pc.tof_seen(mm) else f"{mm / 1000:.2f}" for mm in d],
                           (near % 8, near // 8) if near is not None else None)
            ahead, what = pc.tof_ahead(zones)
            self.p_depth.set_title("ToF DEPTH (m, white nearest)   path " + ("OPEN" if ahead is None else f"{what.upper()} {ahead:.2f} m"))
        else:
            self.depth.set(None, note=sn.why_not("tof", now))
            self.p_depth.set_title("ToF DEPTH")
        rad, sp = sn.get("rad", now), sn.get("as", now)
        stamps = {k: sn.last[k][0] for k in ("tof", "amg", "rad") if k in sn.last}
        stamps["gz"] = f.gz_at
        c = self.tracker.update(now, d=d, t=t, rad=rad, stamps=stamps, parked=True, gz=f.gz if now - f.gz_at < 1.0 else None)
        self.plan.set(zones, rad, hot, c)
        self.p_plan.set_title(f"PLAN  ({self.plan.reach:.0f} m ahead)")
        self.light.set(sp)
        say = lambda on: "yes" if on else "no"            # noqa: E731
        self.contact.set([
            ("level", c["level"]), ("what", c["what"] or "--"),
            ("range", "--" if c["range"] is None else f"{c['range']:.2f} m  ({c['range_src'] or '?'})"),
            ("bearing", "--" if c["bearing"] is None else f"{c['bearing']:+.0f}° right of the nose"),
            ("motion", c["motion"] or "--"), ("note", c["note"] or "--"),
            (None, "VOTES"), ("radar", say(c["radar"])), ("thermal", say(c["thermal"])), ("tof", say(c["tof"])),
            ("people", str(c["people"])),
            ("radar mode", {0: "presence", 1: "speed and range"}.get(c["mode"], "--")),
        ])
        st, hist = f.frame(1012, 8.0) or {}, (f.frame(1017, 20.0) or {}).get("s", {})
        rows = []
        for key, name in (("tof", "tof"), ("amg", "thermal"), ("as", "light"), ("rad", "radar")):
            iv = st.get(key)
            hz = f.hist.last("reads_" + key, now, 6.0)
            ring = hist.get(key, {})
            hit = sn.last.get(key)
            rows.append((name, ("off" if not iv else f"{iv} ms") + (f" {hz:.1f}/s" if hz else "")
                         + (f" age {now - hit[0]:.1f} s" if hit else "")
                         + (f" kept {ring.get('n', 0)}/{ring.get('cap', 0)}" if ring else "")))
        errs = st.get("errs") if isinstance(st.get("errs"), dict) else {}
        rows.append(("errors", "  ".join(f"{k} {v}" for k, v in errs.items()) or "--"))
        rows.append(("found", " ".join(st.get("present", [])) or "--"))
        if st.get("off"):
            rows.append(("switched off", " ".join(st["off"])))
        self.stats.set(rows)
        for s in self.strips:
            s.refresh(now, self.win.span)
