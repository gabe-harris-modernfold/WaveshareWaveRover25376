"""Rover Console: the strip chart, and the list of every chart the console draws.

A Strip is one small graph of one group of channels over the last N seconds, newest at the right: a title and unit,
a legend with each channel's newest value, and one y scale shared by its channels that fits what is in view (never
two scales on one chart). Point at it for the values at that moment. Line colours are theme.SERIES in order, so the
same channel has the same colour everywhere (x, y, z are always blue, orange, aqua).
"""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

import _paths  # noqa: F401
import perception as pc
from history import fit_range
from theme import AXIS, FONT_MONO, INK, INK2, INK3, SERIES, SURFACE
from widgets import font

pg.setConfigOptions(antialias=True, background=SURFACE, foreground=INK2)

SPANS = (("2 s", 2.0), ("10 s", 10.0), ("60 s", 60.0), ("10 min", 600.0), ("1 h", 3600.0))
F0, TEMP, WIDE = "floor0", "temp", "wide"   # options: never below zero; a temperature (deg C in the history, shown in
#                                            the unit set); three columns wide on the GRAPHS page
_BAND = tuple("#%02x%02x%02x" % c for _, _, c in pc.CHANNELS[:8])   # the AS7341's bands in their own colours

# (key, category, title, unit, decimals, least height of the scale, ((channel, legend label), ...), options)
CHARTS = (
    ("v", "POWER", "BATTERY", "V", 2, 0.05, (("v", ""),), ()),
    ("ma", "POWER", "CURRENT", "mA", 0, 20.0, (("ma", ""),), (F0,)),
    ("w", "POWER", "POWER", "W", 2, 0.2, (("w", ""),), (F0,)),
    ("att", "IMU", "ROLL, PITCH", "deg", 1, 2.0, (("r", "roll"), ("p", "pitch")), ()),
    ("hdg", "IMU", "HEADING", "deg", 0, 10.0, (("hdg", "compass"), ("y", "fw yaw")), ()),
    ("gyro", "IMU", "GYRO", "deg/s", 2, 5.0, (("gx", "x"), ("gy", "y"), ("gz", "z")), ()),
    ("acc", "IMU", "ACCEL", "mg", 0, 20.0, (("ax", "x"), ("ay", "y"), ("az", "z")), ()),
    ("amag", "IMU", "ACCEL TOTAL", "mg", 0, 10.0, (("a_mag", ""),), ()),
    ("mag", "IMU", "MAGNETOMETER", "uT", 0, 5.0, (("mx", "x"), ("my", "y"), ("mz", "z")), ()),
    ("mmag", "IMU", "FIELD TOTAL", "uT", 1, 3.0, (("m_mag", ""),), ()),
    ("temp", "IMU", "TEMPERATURES", "°", 1, 1.0, (("temp", "esp32"), ("imu_temp", "imu"), ("amg_th", "thermal")), (TEMP,)),
    ("rtt", "LINK", "ROUND TRIP", "ms", 0, 40.0, (("rtt", ""),), (F0,)),
    ("sig", "LINK", "WI-FI SIGNAL", "dBm", 0, 10.0, (("rssi_pc", "pc"), ("rssi_rover", "rover")), ()),
    ("cmds", "LINK", "COMMANDS SENT", "/s", 1, 5.0, (("cmd_s", "sent"), ("fail_s", "failed")), (F0,)),
    ("rx", "LINK", "RECEIVED", "kB/s", 2, 1.0, (("rx_kb", ""),), (F0,)),
    ("clk", "LINK", "ROVER CLOCK - PC", "ms", 0, 20.0, (("clk_ms", ""),), ()),
    ("wheel", "LINK", "WHEEL POWER SENT HERE", "%", 0, 5.0, (("wl", "L"), ("wr", "R")), ()),
    ("loop", "BOARD", "LOOP RATE", "/s", 0, 200.0, (("loop_hz", ""),), (F0,)),
    ("lmax", "BOARD", "LONGEST PASS", "ms", 1, 5.0, (("loop_max", ""),), (F0,)),
    ("heap", "BOARD", "HEAP", "kB", 1, 2.0, (("heap", "free"), ("heap_min", "worst"), ("heap_blk", "block")), ()),
    ("imuhz", "BOARD", "IMU SAMPLES", "/s", 1, 2.0, (("imu_hz", "read"), ("imu_skip_s", "skipped")), (F0,)),
    ("fwcmd", "BOARD", "COMMANDS HANDLED", "/s", 1, 5.0, (("cmd_http", "http"), ("cmd_serial", "serial"), ("cmd_espnow", "espnow")), (F0,)),
    ("task1", "BOARD", "TASK TIME (avg)", "us", 0, 100.0, (("task_imu", "imu"), ("task_http", "http"), ("task_sensors", "sensors"), ("task_eyes", "eyes")), (F0,)),
    ("task2", "BOARD", "TASK TIME (avg)", "us", 0, 100.0, (("task_power", "power"), ("task_oled", "oled"), ("task_diag", "diag"), ("task_serial", "serial")), (F0,)),
    ("tof", "SENSORS", "ToF RANGE", "m", 2, 0.2, (("tof_near", "nearest"), ("tof_ahead", "path end")), (F0,)),
    ("tofn", "SENSORS", "ToF ZONES READING", "of 64", 0, 4.0, (("tof_n", ""),), (F0,)),
    ("therm", "SENSORS", "THERMAL FRAME", "°", 1, 2.0, (("amg_min", "min"), ("amg_mean", "mean"), ("amg_max", "max")), (TEMP,)),
    ("radr", "SENSORS", "RADAR RANGE", "m", 2, 0.5, (("rad_range", ""),), (F0,)),
    ("rads", "SENSORS", "RADAR SPEED", "m/s", 2, 0.2, (("rad_speed", ""),), ()),
    ("rade", "SENSORS", "RADAR ENERGY", "raw", 0, 100.0, (("rad_energy", ""),), (F0,)),
    ("light", "SENSORS", "LIGHT", "counts", 0, 100.0, (("as_clr", "clear"), ("as_nir", "nir")), (F0,)),
    ("spec", "SENSORS", "SPECTRUM 415-680 nm", "counts", 0, 100.0,
     tuple((f"as_F{i + 1}", pc.CHANNELS[i][1]) for i in range(8)), (F0, "bands", WIDE)),
    ("reads", "SENSORS", "SENSOR READS", "/s", 1, 2.0, (("reads_tof", "tof"), ("reads_amg", "thermal"), ("reads_as", "light"), ("reads_rad", "radar")), (F0,)),
    ("errs", "SENSORS", "READ ERRORS (total)", "n", 0, 2.0, (("errs_tof", "tof"), ("errs_amg", "thermal"), ("errs_as", "light"), ("errs_rad", "radar")), (F0,)),
    # worked out here from several sensors at once (fusion.py): each "by source" chart sets the fused value beside
    # what each sensor says alone
    ("f_hdg", "FUSION", "HEADING BY SOURCE", "deg", 0, 10.0, (("f_hdg", "fused"), ("m_hdg", "compass"), ("g_hdg", "gyro only")), ()),
    ("f_roll", "FUSION", "ROLL BY SOURCE", "deg", 1, 2.0, (("f_roll", "fused"), ("a_roll", "accel"), ("r", "board")), ()),
    ("f_pitch", "FUSION", "PITCH BY SOURCE", "deg", 1, 2.0, (("f_pitch", "fused"), ("a_pitch", "accel"), ("p", "board")), ()),
    ("f_sd", "FUSION", "ATTITUDE ±1σ", "deg", 2, 0.5, (("sd_roll", "roll"), ("sd_pitch", "pitch"), ("sd_hdg", "heading")), (F0,)),
    ("f_bias", "FUSION", "GYRO BIAS FOUND", "deg/s", 2, 0.2, (("bias_x", "x"), ("bias_y", "y"), ("bias_z", "z")), ()),
    ("f_innov", "FUSION", "MEASURED − PREDICTED", "deg", 1, 2.0, (("in_roll", "roll"), ("in_pitch", "pitch"), ("in_hdg", "heading")), ()),
    ("f_nis", "FUSION", "FILTER CONSISTENCY (1 = as modelled)", "NIS", 1, 2.0, (("nis_tilt", "tilt"), ("nis_hdg", "heading")), (F0,)),
    ("f_gain", "FUSION", "WEIGHT OF EACH READING", "%", 0, 5.0, (("k_tilt", "accel"), ("k_hdg", "compass")), (F0,)),
    ("f_mag", "FUSION", "COMPASS DISTURBANCE (2 = not used)", "x", 1, 2.5, (("mag_dev", ""),), (F0,)),
    ("f_motion", "FUSION", "MOTION STATE", "%", 0, 20.0, (("p_still", "still"), ("p_drive", "driving"), ("p_turn", "turning"), ("p_hand", "handled")), (F0,)),
    ("f_vib", "FUSION", "SHAKE", "mg", 1, 5.0, (("vib", ""),), (F0,)),
    ("f_v", "FUSION", "SPEED BY SOURCE", "m/s", 2, 0.2, (("f_v", "fused"), ("tof_v", "tof closing"), ("cmd_v", "command")), ()),
    ("f_vsd", "FUSION", "SPEED ±1σ", "m/s", 2, 0.1, (("f_v_sd", ""),), (F0,)),
    ("f_person", "FUSION", "PERSON PROBABILITY", "%", 0, 20.0, (("p_person", ""),), (F0,)),
    ("f_ev", "FUSION", "EVIDENCE PER SENSOR", "dB", 1, 6.0, (("ev_rad", "radar"), ("ev_amg", "thermal"), ("ev_tof", "tof")), ()),
    ("f_range", "FUSION", "PERSON RANGE BY SOURCE", "m", 2, 0.5, (("per_range", "fused"), ("per_tof", "tof"), ("per_rad", "radar"), ("per_size", "size")), (F0,)),
    ("f_ocv", "FUSION", "BATTERY: REST AND TERMINAL", "V", 2, 0.05, (("ocv", "rest"), ("v", "terminal")), ()),
    ("f_rint", "FUSION", "PACK RESISTANCE", "mΩ", 0, 50.0, (("r_int", ""),), (F0,)),
)
CHART = {c[0]: c for c in CHARTS}
CATEGORIES = ("POWER", "IMU", "LINK", "BOARD", "SENSORS", "FUSION")
FUSION_CHARTS = tuple(c[0] for c in CHARTS if c[1] == "FUSION")


class TimeAxis(pg.AxisItem):
    """Seconds before now; minutes once the span is long."""

    def tickStrings(self, values, scale, spacing):
        if spacing >= 60:
            return [f"{v / 60:.0f}m" for v in values]
        return [f"{v:.0f}" if spacing >= 1 else f"{v:.1f}" for v in values]


class Strip(QFrame):
    def __init__(self, spec: tuple, hist, unit: str = "F", parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.key, self.cat, self.title, self.unit, self.nd, self.min_span, self.chans, self.opts = spec
        self.hist, self.temp_unit = hist, unit
        self._data: dict = {}
        self._hover = None
        self._span = 10.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(6, 1, 6, 0)
        unit_text = (f"°{unit}" if TEMP in self.opts else self.unit)
        self.head = QLabel(f'<span style="color:{INK2};font-weight:600;font-size:8pt">{self.title}</span>'
                           f'&nbsp;<span style="color:{INK3};font-size:8pt">{unit_text}</span>')
        self.legend, self.legend2 = QLabel(), QLabel()    # beside the title, or on a line of its own when it is too long
        for lab in (self.legend, self.legend2):
            lab.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)   # (never widens the chart)
            lab.setFixedHeight(15)
        self.legend2.setContentsMargins(6, 0, 6, 0)
        self.legend2.setVisible(False)
        self.setMinimumWidth(150)
        self._below = False
        self._fm = (QFontMetrics(font(9)), QFontMetrics(font(9, mono=True)))
        head.addWidget(self.head)
        head.addWidget(self.legend, 1)
        lay.addLayout(head)
        lay.addWidget(self.legend2)
        self.pw = pg.PlotWidget(axisItems={"bottom": TimeAxis(orientation="bottom")})
        self.pw.setMinimumHeight(64)
        lay.addWidget(self.pw, 1)
        pi = self.pw.getPlotItem()
        pi.hideButtons()
        pi.setMenuEnabled(False)
        pi.setMouseEnabled(False, False)
        pi.disableAutoRange()
        pi.showGrid(x=False, y=True, alpha=0.35)
        pi.setContentsMargins(0, 2, 6, 0)
        for name, size in (("left", 40), ("bottom", 15)):
            ax = pi.getAxis(name)
            ax.setPen(pg.mkPen(AXIS))
            ax.setTextPen(pg.mkPen(INK2))
            ax.setStyle(tickFont=font(7), tickLength=3, tickTextOffset=2)
            (ax.setWidth if name == "left" else ax.setHeight)(size)
        colours = _BAND if "bands" in self.opts else SERIES
        self.colours = [colours[i % len(colours)] for i in range(len(self.chans))]
        self.curves = [pi.plot(pen=pg.mkPen(col, width=1.6), connect="finite") for col in self.colours]
        self.cursor = pg.InfiniteLine(angle=90, pen=pg.mkPen(INK2, width=1))
        self.cursor.setVisible(False)
        pi.addItem(self.cursor, ignoreBounds=True)
        self.when = pg.TextItem("", color=INK2, anchor=(0, 0))   # how long ago the pointer's moment was
        self.when.setFont(font(7.5))
        self.when.setVisible(False)
        pi.addItem(self.when, ignoreBounds=True)
        self.empty = pg.TextItem("NO DATA", color=INK3, anchor=(0.5, 0.5))
        self.empty.setFont(font(8))
        pi.addItem(self.empty, ignoreBounds=True)
        self.pw.scene().sigMouseMoved.connect(self._moved)
        self.pw.leaveEvent = lambda ev: self._leave()

    def _moved(self, pos) -> None:
        pi = self.pw.getPlotItem()
        if pi.sceneBoundingRect().contains(pos):
            self._hover = x = pi.vb.mapSceneToView(pos).x()
            self.cursor.setPos(x)
            self.cursor.setVisible(True)
            self.when.setText(f"{-x:.1f} s ago" if -x < 120 else f"{-x / 60:.1f} min ago")
            self.when.setAnchor((0, 0) if x < -self._span / 2 else (1, 0))
            self.when.setPos(x, pi.vb.viewRange()[1][1])
            self.when.setVisible(True)
            self._legend()

    def _leave(self) -> None:
        self._hover = None
        self.cursor.setVisible(False)
        self.when.setVisible(False)
        self._legend()

    def _show(self, v: float) -> float:
        return pc.c_to_f(v) if (TEMP in self.opts and self.temp_unit == "F") else v

    def _legend(self) -> None:
        """Each channel's value: the newest, or the one under the pointer. Beside the title when there is room,
        else on a line of its own, in smaller type if it is still too long."""
        parts, need = [], 0
        for (ch, label), col in zip(self.chans, self.colours):
            x, y = self._data.get(ch, ((), ()))
            v = None
            if len(x):
                if self._hover is None:
                    ok = np.nonzero(np.isfinite(y))[0]
                    v = y[ok[-1]] if len(ok) and x[ok[-1]] > -max(5.0, self._span * 0.2) else None
                else:
                    i = int(np.clip(np.searchsorted(x, self._hover), 0, len(x) - 1))
                    if i > 0 and abs(x[i - 1] - self._hover) < abs(x[i] - self._hover):
                        i -= 1
                    v = y[i] if np.isfinite(y[i]) else None
            text = "--" if v is None else f"{v:.{self.nd}f}"
            need += 22 + (self._fm[0].horizontalAdvance(label) + 4 if label else 0) + self._fm[1].horizontalAdvance(text)
            parts.append(f'<span style="color:{col}">&#9632;</span>'
                         f'<span style="color:{INK2}">{"&nbsp;" + label if label else ""}</span>'
                         f'&nbsp;<span style="color:{INK};font-family:{FONT_MONO}">{text}</span>')
        html = "&nbsp;&nbsp;".join(parts)
        room = self.width() - self.head.sizeHint().width() - 16
        below = need > room - (0 if self._below else 12)   # (a value that grows a digit does not flip it back and forth)
        if below and need > self.width() - 12:
            html = f'<span style="font-size:7.5pt">{html}</span>'
        self.legend.setText("" if below else html)
        self.legend2.setText(html if below else "")
        if below != self._below:
            self._below = below
            self.legend2.setVisible(below)

    def refresh(self, now: float, span: float) -> None:
        self._span = span
        seen = []
        for (ch, _), curve in zip(self.chans, self.curves):
            x, y = self.hist.series(ch, now, span)
            if TEMP in self.opts and self.temp_unit == "F" and len(y):
                y = y * 9.0 / 5.0 + 32.0
            self._data[ch] = (x, y)
            curve.setData(x, y, connect="finite")
            if len(y):
                ok = y[np.isfinite(y) & (x >= -span)]
                if len(ok):
                    seen.append(ok)
        pi = self.pw.getPlotItem()
        pi.setXRange(-span, 0.0, padding=0)
        if seen:
            lo, hi = fit_range(np.concatenate(seen), self.min_span, F0 in self.opts)
            pi.setYRange(lo, hi, padding=0)
            self.empty.setVisible(False)
        else:
            pi.setYRange(0.0, 1.0, padding=0)
            self.empty.setPos(-span / 2.0, 0.5)
            self.empty.setVisible(True)
        self._legend()


def strip(key: str, hist, unit: str = "F") -> Strip:
    return Strip(CHART[key], hist, unit)
