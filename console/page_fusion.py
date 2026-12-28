"""Rover Console: the FUSION page. What the sensors add up to when they are read together (fusion.py), and whether
they agree with each other.

Top row: the fused state as numbers, each with how sure it is; the cross-checks between pairs of sensors; the ToF
and the thermal array laid over each other with the fused person estimate on top; the dead-reckoned track; the
evidence each sensor gives for a person and the motion filter's four states. Under it the motion state over time,
then eighteen graphs: every "by source" graph sets the fused value beside what each sensor says alone, and the rest
show the filters at work (their uncertainty, what they made of each reading, how much each reading counted).

Everything here is worked out on this PC from frames the board sent anyway; the page sends nothing.
"""
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

import _paths  # noqa: F401
import checks
import fusion as fz
from plots import FUSION_CHARTS, strip
from theme import MOTION_INK
from widgets import KV, Band, Bars, Checks, Diverge, Fan, Panel, Track

FRESH_S = 3.0
EVID_FULL_DB = 15.0
COLS = 6


def _pm(v, sd, nd: int = 1, unit: str = "") -> str:
    return "--" if v is None else f"{v:+.{nd}f}{unit}" + ("" if sd is None else f" ±{sd:.{nd}f}")


class FusionPage(QWidget):
    name = "FUSION"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        grid = QGridLayout(self)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.state = KV(2, 66)
        self.checks = Checks(124)
        self.fan, self.track = Fan(), Track()
        self.evidence, self.states = Diverge(), Bars(54, 44)
        self.p_state = Panel("FUSED STATE  (± is one sigma)", self.state)
        self.p_checks = Panel("CROSS-CHECKS: DO THE SENSORS AGREE?", self.checks)
        self.p_fan = Panel("HEAT × RANGE", self.fan)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 3)
        box.setSpacing(2)
        box.addWidget(self.track, 1)
        row = QHBoxLayout()
        row.setContentsMargins(6, 0, 6, 0)
        zero = QPushButton("ZERO THE TRACK")
        zero.setToolTip("Start the dead-reckoned track again from here")
        zero.clicked.connect(lambda: self.feed.fusion.odometry.zero())
        row.addWidget(zero)
        row.addStretch(1)
        box.addLayout(row)
        self.p_track = Panel("TRACK", box)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.p_ev = Panel("EVIDENCE FOR A PERSON", self.evidence)
        self.p_states = Panel("MOTION STATE", self.states)
        side = QVBoxLayout()
        side.setSpacing(4)
        side.addWidget(self.p_ev)
        side.addWidget(self.p_states)
        side.addStretch(1)
        for w, stretch in ((self.p_state, 34), (self.p_checks, 34), (self.p_fan, 16), (self.p_track, 14)):
            top.addWidget(w, stretch)
        top.addLayout(side, 18)
        grid.addLayout(top, 0, 0)
        self.band = Band()
        self.p_band = Panel("MOTION STATE OVER TIME  (point at a stretch for how long it lasted)", self.band)
        grid.addWidget(self.p_band, 1, 0)
        charts = QGridLayout()
        charts.setSpacing(4)
        self.strips = [strip(k, self.feed.hist, win.unit) for k in FUSION_CHARTS]
        for i, s in enumerate(self.strips):
            charts.addWidget(s, i // COLS, i % COLS)
        for c in range(COLS):
            charts.setColumnStretch(c, 1)
        grid.addLayout(charts, 2, 0)
        grid.setRowStretch(0, 0)
        grid.setRowStretch(2, 1)

    # ------------------------------------------------------------------ what is shown
    def _state_rows(self, now: float) -> list:
        fu = self.feed.fusion
        att, mot, odo, per, bat = fu.att, fu.mot, fu.odo, fu.per, fu.bat
        live = lambda d, s=FRESH_S: bool(d) and now - d.get("at", -1e9) < s      # noqa: E731
        blank = lambda *keys: [(k, "--") for k in keys]                           # noqa: E731
        rows = [(None, "ATTITUDE: gyro + accel + compass")]
        if live(att):
            comp = "--" if att["m_hdg"] is None else f"{att['m_hdg']:.0f}°"
            gyro = "--" if att["g_hdg"] is None else f"{att['g_hdg']:.0f}°"
            rows += [("roll", _pm(att["roll"], att["sd_roll"], 1, "°")), ("pitch", _pm(att["pitch"], att["sd_pitch"], 1, "°")),
                     ("heading", "--" if att["hdg"] is None else f"{att['hdg']:.0f}° ±{att['sd_hdg']:.1f}"),
                     ("alone", f"compass {comp}, gyro {gyro}"),
                     ("gyro bias", "{:+.2f} {:+.2f} {:+.2f} °/s".format(*att["bias"])),
                     ("compass", "no reading" if att["mag_used"] is None else
                      f"weighs {att['k_hdg']:.0f} % a reading" if att["mag_used"] else f"NOT USED: {att['mag_why']}",
                      None if att["mag_used"] is None else "ok" if att["mag_used"] else "warn")]
        else:
            rows += blank("roll", "pitch", "heading", "alone", "gyro bias", "compass")
        rows.append((None, "MOTION: shake + turn + rock + tilt"))
        if live(mot) and mot.get("state"):
            i = fz.STATES.index(mot["state"])
            rows += [("state", f"{mot['state']} {100 * mot['p'][i]:.0f} % for {mot['for_s']:.0f} s"),
                     ("shake", f"{mot['vib']:.1f} mg, tilt {mot['tilt']:.1f}°"),
                     ("turn, rock", f"{mot['turn']:.1f}, {mot['rock']:.1f} °/s")]
        else:
            rows += blank("state", "shake", "turn, rock")
        rows.append((None, "EGO-MOTION: accel + ToF + rest"))
        if live(odo):
            rows += [("speed", f"{odo['v']:+.2f} ±{odo['sd']:.2f} m/s"), ("fixed by", odo["src"]),
                     ("travelled", f"{odo['dist']:.2f} m ±{odo['drift']:.2f}"
                      + (f", {odo['blind_s']:.0f} s blind" if odo["blind_s"] >= 1 else "")),
                     ("position", f"N {odo['n']:+.2f}  E {odo['e']:+.2f} m")]
        else:
            rows += blank("speed", "fixed by", "travelled", "position")
        rows.append((None, "PERSON: radar + thermal + ToF"))
        if live(per):
            rg, bg = per["range"], per["bearing"]
            rows += [("chance", f"{100 * per['p']:.0f} %  ({per['level'].lower()})"),
                     ("range", "--" if not rg else f"{rg[0]:.2f} m ±{rg[1]:.2f}"),
                     ("from", "--" if not rg else " + ".join(rg[2]) + (f", not {', '.join(rg[3])}" if rg[3] else "")),
                     ("bearing", "--" if not bg else f"{bg[0]:+.0f}° ±{bg[1]:.0f}  ({' + '.join(bg[2])})")]
        else:
            rows += blank("chance", "range", "from", "bearing")
        rows.append((None, "BATTERY: volts + amps"))
        if live(bat, 8.0):
            rows += [("at rest", f"{bat['ocv']:.2f} V"), ("sag", f"{bat['sag']:.2f} V at {bat['ma']:.0f} mA"),
                     ("resistance", f"{1000 * bat['r']:.0f} mΩ ±{1000 * bat['r_sd']:.0f}" if bat["r_known"]
                      else "needs a load change"),
                     ("charge", f"about {bat['soc']:.0f} % (rest volts)"), ("drawn", f"{bat['mah']:.1f} mAh since connect")]
        else:
            rows += blank("at rest", "sag", "resistance", "charge", "drawn")
        return rows

    def _fan(self, now: float) -> None:
        f, sn, unit = self.feed, self.feed.senses, self.win.unit
        zones = f.zones if sn.get("tof", now) else None
        t = f.amg if sn.get("amg", now) else None
        per = f.fusion.per
        if zones is None and t is None:
            self.fan.set(None, note=sn.why_not("tof", now))
            self.p_fan.set_title("HEAT × RANGE")
            return
        lo, hi = (min(t), max(t)) if t else (0.0, 1.0)
        if hi - lo < 4.0:
            lo, hi = (lo + hi) / 2.0 - 2.0, (lo + hi) / 2.0 + 2.0
        cols = fz.fan(zones, t)
        contact, radar = None, None
        if per and now - per.get("at", -1e9) < FRESH_S:
            if per["range"] and per["bearing"] and per["p"] >= 0.5:
                contact = (per["bearing"][0], per["bearing"][1], per["range"][0], per["range"][1], f"person {100 * per['p']:.0f} %")
            radar = per["ranges"].get("radar")
        self.fan.set(cols, (lo, hi), ["" if c[1] is None else f"{checks.f_of(c[1], unit):.0f}" for c in cols], contact, radar)
        self.p_fan.set_title(f"HEAT × RANGE  {self.fan.reach:g} m, °{unit} by bearing" + ("" if t else "  (no thermal)")
                             + ("" if zones else "  (no ToF)"))

    def refresh(self, now: float) -> None:
        fu = self.feed.fusion
        self.state.set(self._state_rows(now))
        rows = fz.cross_checks(fu, self.feed.hist, now, self.win.unit)
        self.checks.set(rows)
        state, text = fz.verdict(rows)
        self.p_checks.set_title("CROSS-CHECKS: DO THE SENSORS AGREE?   " + text.split(";")[0].upper())   # (which
        # ones do not is in the rows; a long title would widen the page)
        self._fan(now)
        odo, per, mot = fu.odo, fu.per, fu.mot
        if odo:
            self.track.set(fu.odometry.track, (odo["n"], odo["e"]), odo.get("hdg"), odo["drift"])
            self.p_track.set_title(f"TRACK  {odo['dist']:.2f} m, north up")
        if per:
            ev = per["ev"]
            self.evidence.set([(name, ev[key], f"{ev[key]:+.1f} dB") for name, key in
                               (("radar", "radar"), ("thermal", "thermal"), ("tof", "tof"))]
                              + [("sum", per["ev_sum"], f"{per['ev_sum']:+.1f} dB")], EVID_FULL_DB)
            self.p_ev.set_title(f"EVIDENCE FOR A PERSON   {100 * per['p']:.0f} %")
        if mot.get("state"):
            self.states.set([(s.lower(), p, f"{100 * p:.0f} %", MOTION_INK[s]) for s, p in zip(fz.STATES, mot["p"])], 1.0)
        self.band.set(list(fu.motion.segs), now, self.win.span)
        for s in self.strips:
            s.refresh(now, self.win.span)
