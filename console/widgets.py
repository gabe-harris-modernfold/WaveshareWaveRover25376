"""Rover Console: the hand-painted widgets shared by the pages. Each takes plain values and paints them; none of
them talks to the rover."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QToolTip, QVBoxLayout, QWidget

import _paths  # noqa: F401
import perception as pc
from eyes import level_rgb
from theme import (AXIS, CRIT, EMOTE_INK, FONT_MONO, FONT_UI, GOOD, GRID, INK, INK2, INK3, MOTION_INK, PLANE, RAISED,
                   SERIES, STATE, SURFACE)


def font(size: float, mono: bool = False, bold: bool = False) -> QFont:
    f = QFont(FONT_MONO if mono else FONT_UI)
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def clock(wall: float, secs: bool = True) -> str:
    return time.strftime("%H:%M:%S" if secs else "%H:%M", time.localtime(wall))


class Panel(QFrame):
    """A titled box round one widget or layout."""

    def __init__(self, title: str, body=None, parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.title = QLabel(title)
        self.title.setObjectName("ptitle")
        lay.addWidget(self.title)
        if body is not None:
            (lay.addWidget if isinstance(body, QWidget) else lay.addLayout)(body, 1)

    def set_title(self, text: str) -> None:
        if self.title.text() != text:
            self.title.setText(text)


class Painted(QWidget):
    """A widget that repaints only when what it shows has changed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._shown = None

    def show_if_new(self, key) -> None:
        if key != self._shown:
            self._shown = key
            self.update()


class KV(Painted):
    """Rows of name and value in one or more columns. A row (None, "TITLE") is a heading; a third item is a state
    ("ok", "warn", "fail", "off", "na"), drawn as a dot before the value. Each column's names get the width of its
    longest one (key_w at least)."""
    ROW = 14

    def __init__(self, cols: int = 1, key_w: int = 96, parent=None):
        super().__init__(parent)
        self.cols, self.key_w, self.rows, self._split = cols, key_w, [], [[]]
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def set(self, rows: list) -> None:
        if rows != self.rows:
            self.rows = rows
            self._split = self._deal(rows)
            self.updateGeometry()
            self.update()

    def _deal(self, rows: list) -> list:
        """The rows in columns of about the same length; a heading is never the last row of a column."""
        per, rows, out = max(1, math.ceil(len(rows) / self.cols)), list(rows), []
        while len(out) < self.cols - 1 and len(rows) > per:
            n = per
            while n > 1 and rows[n - 1][0] is None:
                n -= 1
            out.append(rows[:n])
            rows = rows[n:]
        return out + [rows]

    def minimumSizeHint(self):
        return QSize(self.cols * (self.key_w + 60), max(len(c) for c in self._split) * self.ROW + 6)

    sizeHint = minimumSizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        cw = self.width() / self.cols
        names = QFontMetrics(font(8.5))
        for ci, col in enumerate(self._split):
            x = int(ci * cw) + 6
            key_w = min(int(cw * 0.6), max([self.key_w] + [names.horizontalAdvance(r[0]) + 10 for r in col if r[0]]))
            for i, row in enumerate(col):
                y = 3 + i * self.ROW
                key, val = row[0], str(row[1])
                if key is None:
                    p.setFont(font(7.5, bold=True))
                    p.setPen(QColor(INK3))
                    p.drawText(QRectF(x, y, cw - 10, self.ROW), Qt.AlignmentFlag.AlignVCenter, val)
                    continue
                p.setFont(font(8.5))
                p.setPen(QColor(INK2))
                p.drawText(QRectF(x, y, key_w, self.ROW), Qt.AlignmentFlag.AlignVCenter, key)
                vx = x + key_w
                if len(row) > 2 and row[2]:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(STATE[row[2]][0]))
                    p.drawEllipse(QRectF(vx, y + 4.5, 6, 6))
                    vx += 10
                p.setFont(font(8.5, mono=True))
                p.setPen(QColor(INK))
                text = p.fontMetrics().elidedText(val, Qt.TextElideMode.ElideRight, int(cw - (vx - x) - 10))
                p.drawText(QRectF(vx, y, cw - (vx - x) - 8, self.ROW), Qt.AlignmentFlag.AlignVCenter, text)


class Checks(Painted):
    """A check list: state (a dot and its word), what was checked, and what was found."""
    ROW = 17

    def __init__(self, label_w: int = 112, parent=None):
        super().__init__(parent)
        self.label_w, self.rows = label_w, []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def set(self, rows: list) -> None:
        """rows: (label, state, detail) or (label, part, address, state, detail)."""
        if rows != self.rows:
            self.rows = rows
            self.updateGeometry()
            self.update()

    def minimumSizeHint(self):
        return QSize(300, len(self.rows) * self.ROW + 6)

    sizeHint = minimumSizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fm = QFontMetrics(font(8.5, bold=True))
        label_w = max([self.label_w] + [fm.horizontalAdvance(r[0]) + 10 for r in self.rows])
        for i, row in enumerate(self.rows):
            y = 3 + i * self.ROW
            label, state, detail = (row[0], row[3], row[4]) if len(row) == 5 else row
            extra = f"{row[2]} {row[1]}" if len(row) == 5 else ""
            col, word = STATE[state]
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(QRectF(7, y + 5, 7, 7))
            p.setFont(font(7.5, bold=True))
            p.setPen(QColor(col))
            p.drawText(QRectF(19, y, 34, self.ROW), Qt.AlignmentFlag.AlignVCenter, word)
            p.setFont(font(8.5, bold=True))
            p.setPen(QColor(INK))
            p.drawText(QRectF(54, y, label_w, self.ROW), Qt.AlignmentFlag.AlignVCenter, label)
            x = 54 + label_w
            if extra:
                p.setFont(font(8, mono=True))
                p.setPen(QColor(INK3))
                p.drawText(QRectF(x, y, 104, self.ROW), Qt.AlignmentFlag.AlignVCenter, extra)
                x += 108
            p.setFont(font(8.5, mono=True))
            p.setPen(QColor(INK2 if state in ("ok", "na", "off") else INK))
            text = p.fontMetrics().elidedText(detail, Qt.TextElideMode.ElideRight, self.width() - x - 6)
            p.drawText(QRectF(x, y, self.width() - x - 4, self.ROW), Qt.AlignmentFlag.AlignVCenter, text)


class Tile(Painted):
    """One headline number with its last minute as a small line under it."""

    def __init__(self, label: str, unit: str, nd: int = 1, parent=None):
        super().__init__(parent)
        self.label, self.unit, self.nd = label, unit, nd
        self.value, self.xs, self.ys, self.state = None, (), (), None
        self.setMinimumSize(92, 62)

    def set(self, value, xs=(), ys=(), state=None) -> None:
        self.value, self.xs, self.ys, self.state = value, xs, ys, state
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(SURFACE))
        p.setPen(QColor(GRID))
        p.drawRect(0, 0, w - 1, h - 1)
        p.setFont(font(7.5, bold=True))
        p.setPen(QColor(INK2))
        p.drawText(QRectF(6, 2, w - 12, 14), Qt.AlignmentFlag.AlignVCenter, self.label)
        if self.state:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(STATE[self.state][0]))
            p.drawEllipse(QRectF(w - 13, 5, 7, 7))
        text = "--" if self.value is None else f"{self.value:.{self.nd}f}"
        p.setFont(font(15, mono=True, bold=True))
        p.setPen(QColor(INK if self.value is not None else INK3))
        fm = p.fontMetrics()
        p.drawText(6, 16 + fm.ascent(), text)
        tw = fm.horizontalAdvance(text)
        p.setFont(font(8))
        p.setPen(QColor(INK2))
        p.drawText(10 + tw, 16 + fm.ascent(), self.unit)
        ok = [(x, y) for x, y in zip(self.xs, self.ys) if y == y]
        if len(ok) > 1:
            lo, hi = min(y for _, y in ok), max(y for _, y in ok)
            span = (hi - lo) or 1.0
            x0, x1 = min(x for x, _ in ok), max(x for x, _ in ok)
            top, bot = 42, h - 5
            pts = [QPointF(6 + (x - x0) / ((x1 - x0) or 1.0) * (w - 12), bot - (y - lo) / span * (bot - top)) for x, y in ok]
            p.setPen(QPen(QColor(SERIES[0]), 1.3))
            p.drawPolyline(QPolygonF(pts))


class Attitude(Painted):
    """Roll and pitch as an aircraft's horizon. The firmware's r is positive with the left side down and p positive
    nose up (six-face check 2026-12-18), so the horizon's right end goes down when the left side drops. Not yet
    checked by tipping the rover by hand ⚠️ (as on Rover Deck)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.r = self.p = None
        self.setMinimumSize(120, 110)

    def set(self, r, p) -> None:
        self.r, self.p = r, p
        self.show_if_new((None if r is None else round(r, 1), None if p is None else round(p, 1)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height() - 16
        side = min(w, h) - 6
        cx, cy = w / 2, h / 2 + 2
        box = QRectF(cx - side / 2, cy - side / 2, side, side)
        clip = QPainterPath()
        clip.addEllipse(box)
        if self.r is None or self.p is None:
            p.setPen(QColor(AXIS))
            p.drawEllipse(box)
            p.setPen(QColor(INK3))
            p.setFont(font(8))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, "NO DATA")
            return
        p.save()
        p.setClipPath(clip)
        k = side / 60.0                                   # the face is 60 degrees of pitch tall
        p.translate(cx, cy)
        p.rotate(self.r)
        p.translate(0, max(-30.0, min(30.0, self.p)) * k)
        p.fillRect(QRectF(-side, -2 * side, 2 * side, 2 * side), QColor("#1d4a7a"))
        p.fillRect(QRectF(-side, 0, 2 * side, 2 * side), QColor("#4f3a25"))
        p.setPen(QPen(QColor(INK), 1.4))
        p.drawLine(QPointF(-side, 0), QPointF(side, 0))
        p.setFont(font(6.5))
        for deg in (-20, -10, 10, 20):
            y = -deg * k
            p.setPen(QPen(QColor(255, 255, 255, 150), 1))
            p.drawLine(QPointF(-side * 0.13, y), QPointF(side * 0.13, y))
            p.drawText(QPointF(side * 0.15, y + 3), str(abs(deg)))
        p.restore()
        p.setPen(QPen(QColor("#f2c94c"), 2.2))            # the rover's own mark: fixed
        p.drawLine(QPointF(cx - side * 0.3, cy), QPointF(cx - side * 0.1, cy))
        p.drawLine(QPointF(cx + side * 0.1, cy), QPointF(cx + side * 0.3, cy))
        p.drawPoint(QPointF(cx, cy))
        p.setPen(QPen(QColor(AXIS), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(box)
        p.setFont(font(8.5, mono=True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(0, self.height() - 16, w, 16), Qt.AlignmentFlag.AlignCenter,
                   f"roll {self.r:+.1f}°   pitch {self.p:+.1f}°")


class CompassDial(Painted):
    """The heading worked out on this PC from the raw magnetometer and gyro (local/compass.py): magnetic north,
    indoors only a guide."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hdg, self.note = None, ""
        self.setMinimumSize(120, 110)

    def set(self, hdg, note: str = "") -> None:
        self.hdg, self.note = hdg, note
        self.show_if_new((None if hdg is None else round(hdg), note))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height() - 16
        side = min(w, h) - 8
        cx, cy, r = w / 2, h / 2 + 3, side / 2
        p.setPen(QPen(QColor(AXIS), 1))
        p.setBrush(QColor(PLANE))
        p.drawEllipse(QPointF(cx, cy), r, r)
        if self.hdg is None:
            p.setPen(QColor(INK3))
            p.setFont(font(8))
            p.drawText(QRectF(cx - r, cy - r, side, side), Qt.AlignmentFlag.AlignCenter, "NO DATA")
            return
        p.save()
        p.translate(cx, cy)
        p.rotate(-self.hdg)                               # the card turns under a fixed pointer
        for deg in range(0, 360, 15):
            big = deg % 90 == 0
            p.setPen(QPen(QColor(INK if big else INK3), 1.4 if big else 1))
            a = math.radians(deg)
            s, c = math.sin(a), -math.cos(a)
            p.drawLine(QPointF(s * r * (0.80 if big else 0.88), c * r * (0.80 if big else 0.88)), QPointF(s * r * 0.97, c * r * 0.97))
        p.setFont(font(8.5, bold=True))
        for deg, name in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
            p.save()
            p.rotate(deg)
            p.setPen(QColor(CRIT if name == "N" else INK))
            p.drawText(QRectF(-10, -r * 0.78, 20, 14), Qt.AlignmentFlag.AlignCenter, name)
            p.restore()
        p.restore()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#f2c94c"))
        p.drawPolygon(QPolygonF([QPointF(cx, cy - r + 1), QPointF(cx - 5, cy - r - 8), QPointF(cx + 5, cy - r - 8)]))
        p.setFont(font(12, mono=True, bold=True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(cx - r, cy - 10, side, 20), Qt.AlignmentFlag.AlignCenter, f"{self.hdg:03.0f}°")
        p.setFont(font(8))
        p.setPen(QColor(INK2))
        p.drawText(QRectF(0, self.height() - 16, w, 16), Qt.AlignmentFlag.AlignCenter, self.note or "magnetic")


class Heat(Painted):
    """An 8x8 frame as a smooth picture, with each cell's number over it when the cells are big enough."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rgb, self.labels, self.mark, self.note = None, None, None, "NO DATA"
        self.setMinimumSize(120, 120)

    def set(self, rgb, labels=None, mark=None, note: str = "NO DATA") -> None:
        """rgb: 64 (r, g, b) row-major, or None; labels: 64 short strings; mark: (col, row) to put a cross on."""
        self.rgb, self.labels, self.mark, self.note = rgb, labels, mark, note
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        side = min(self.width(), self.height())
        box = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        if self.rgb is None:
            p.fillRect(box, QColor(PLANE))
            p.setPen(QColor(INK3))
            p.setFont(font(8.5))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.note)
            return
        raw = bytes(v for c in self.rgb for v in c)
        img = QImage(raw, 8, 8, 24, QImage.Format.Format_RGB888)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # Half a cell is cut off each side so that every cell's own colour sits at its middle
        p.drawImage(box, img.scaled(8 * 16, 8 * 16, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))
        cell = side / 8.0
        if self.labels and cell >= 24:
            p.setFont(font(min(8.0, cell / 4.2), mono=True))
            for i, text in enumerate(self.labels):
                r, g, b = self.rgb[i]
                p.setPen(QColor("#0b0b0b" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "#f4f4f4"))
                p.drawText(QRectF(box.x() + (i % 8) * cell, box.y() + (i // 8) * cell, cell, cell),
                           Qt.AlignmentFlag.AlignCenter, text)
        if self.mark:
            x, y = box.x() + (self.mark[0] + 0.5) * cell, box.y() + (self.mark[1] + 0.5) * cell
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for pen in (QPen(QColor(0, 0, 0), 3.5), QPen(QColor(255, 255, 255), 1.5)):
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(x, y), cell * 0.42, cell * 0.42)


class Spectrum(Painted):
    """The AS7341's ten channels as bars: the eight colour bands in their own colours, clear and near-infrared in
    grey, all against the reading's full scale."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sp = None
        self.setMinimumSize(200, 120)

    def set(self, sp) -> None:
        self.sp = sp
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if not self.sp:
            p.setPen(QColor(INK3))
            p.setFont(font(8.5))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "NO DATA")
            return
        vals = [self.sp.get(k, 0) or 0 for k, _, _ in pc.CHANNELS]
        full = max(self.sp.get("max") or 0, max(vals), 1)
        top, bot, left = 30, h - 18, 8
        bw = (w - 2 * left) / len(vals)
        p.setPen(QPen(QColor(GRID), 1))
        for frac in (0.5, 1.0):
            y = bot - frac * (bot - top)
            p.drawLine(QPointF(left, y), QPointF(w - left, y))
        p.setPen(QPen(QColor(AXIS), 1))
        p.drawLine(QPointF(left, bot), QPointF(w - left, bot))
        for i, ((key, label, col), v) in enumerate(zip(pc.CHANNELS, vals)):
            x = left + i * bw + 2 + (6 if i >= 8 else 0)
            bh = max(1.0, v / full * (bot - top))
            path = QPainterPath()
            path.addRoundedRect(QRectF(x, bot - bh, bw - 4, bh + 3), 3, 3)
            p.save()
            p.setClipRect(QRectF(x, top - 4, bw - 4, bot - top + 4))
            p.fillPath(path, QColor(*(col if i < 8 else (150, 150, 150) if key == "clr" else (110, 110, 110))))
            p.restore()
            p.setPen(QColor(INK2))
            p.setFont(font(7.5))
            p.drawText(QRectF(x - 4, bot + 2, bw + 4, 14), Qt.AlignmentFlag.AlignCenter, label)
            p.setPen(QColor(INK))
            p.setFont(font(7, mono=True))
            p.drawText(QRectF(x - 6, bot - bh - 13, bw + 8, 12), Qt.AlignmentFlag.AlignCenter, f"{v}")
        swatch = pc.spectrum_rgb(self.sp)
        p.setFont(font(8, mono=True))
        p.setPen(QColor(INK2))
        gain = self.sp.get("g")
        note = f"full scale {full}   gain step {gain}" + ("   SATURATED" if self.sp.get("sat") else "")
        p.drawText(QRectF(left + (22 if swatch else 0), 2, w - 40, 16), Qt.AlignmentFlag.AlignVCenter, note)
        if swatch:
            p.setPen(QPen(QColor(AXIS), 1))
            p.setBrush(QColor(*swatch))
            p.drawRoundedRect(QRectF(left, 4, 16, 12), 2, 2)


class Plan(Painted):
    """What is ahead, from above and to scale: the rover at the bottom with its nose up, the ToF's eight columns as
    open floor (green) out to the nearest thing in the way (a white bar), drops in red, the path the rover sweeps
    and where it ends, the radar's range as an arc (it gives no bearing) and the warmest thermal blob's bearing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.zones = self.rad = self.hot = self.contact = None
        self.reach = pc.PLAN_FAR_M
        self.setMinimumSize(180, 160)

    def set(self, zones, rad=None, hot=None, contact=None) -> None:
        self.zones, self.rad, self.hot, self.contact = zones, rad, hot, contact
        near = pc.tof_nearest(zones) if zones else None
        dist = min((z.x for z in near if z), default=None) if near else None
        self.reach = pc.plan_range(dist, self.reach)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(PLANE))
        ox, oy = w / 2, h - 26
        k = (oy - 10) / self.reach                        # pixels a metre

        def at(ahead: float, right: float) -> QPointF:
            return QPointF(ox + right * k, oy - ahead * k)

        p.setFont(font(7.5, mono=True))
        m = 0.5
        while m <= self.reach + 1e-6:                    # a line every half metre
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(QPointF(0, oy - m * k), QPointF(w, oy - m * k))
            if m == int(m):
                p.setPen(QColor(INK3))
                p.drawText(QPointF(4, oy - m * k - 2), f"{m:.0f} m")
            m += 0.5
        half = math.tan(math.radians(pc.TOF_FOV / 2.0))
        if self.zones:
            step = math.radians(pc.TOF_FOV / 8.0)
            near = pc.tof_nearest(self.zones)
            for c in range(8):                            # open floor out to the wall, or as far as the ToF sees
                a0 = -math.radians(pc.TOF_FOV / 2.0) + c * step
                z = near[c]
                far = min(self.reach, z.x if z else pc.TOF_NONE_MM / 1000.0)
                seen = z is not None or any(q and q.kind == "floor" for q in self.zones[c::8])
                if seen:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(10, 172, 35, 70))
                    p.drawPolygon(QPolygonF([at(0, 0), at(far, far * math.tan(a0)), at(far, far * math.tan(a0 + step))]))
                if z and z.x <= self.reach:
                    p.setPen(QPen(QColor(INK), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                    p.drawLine(at(z.x, z.x * math.tan(a0)), at(z.x, z.x * math.tan(a0 + step)))
            for z in self.zones:                          # the floor is missing there
                if z and z.kind == "drop" and z.near <= self.reach:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(220, 60, 61, 170))
                    y0, y1 = z.y0 * z.near / z.x, z.y1 * z.near / z.x
                    p.drawRect(QRectF(at(z.near + 0.12, y0), at(z.near, y1)))
        p.setPen(QPen(QColor(AXIS), 1, Qt.PenStyle.DashLine))    # the ToF's field of view
        p.drawLine(at(0, 0), at(self.reach, -self.reach * half))
        p.drawLine(at(0, 0), at(self.reach, self.reach * half))
        ahead, what = pc.tof_ahead(self.zones) if self.zones else (None, "")
        end = min(self.reach, ahead) if ahead is not None else self.reach
        p.setPen(QPen(QColor(INK2), 1))
        for side in (-pc.PATH_HALF_M, pc.PATH_HALF_M):    # the path the rover sweeps
            p.drawLine(at(0, side), at(end, side))
        if ahead is not None and ahead <= self.reach:
            p.setPen(QPen(QColor(CRIT), 2.5))
            p.drawLine(at(ahead, -pc.PATH_HALF_M), at(ahead, pc.PATH_HALF_M))
            p.setFont(font(8.5, mono=True, bold=True))
            p.setPen(QColor(INK))
            text = f"{what.upper()} {ahead:.2f} m"
            tw = p.fontMetrics().horizontalAdvance(text)
            spot = QRectF(at(ahead, pc.PATH_HALF_M) + QPointF(8, -17), QSizeF(tw + 8, 15))
            p.fillRect(spot, QColor(11, 11, 11, 215))
            p.drawText(spot, Qt.AlignmentFlag.AlignCenter, text)
        rad = self.rad
        if rad and rad.get("mode") == 1 and rad.get("n") == 1 and rad.get("range"):
            r = min(self.reach, rad["range"]) * k         # the radar: a range across its whole beam
            p.setPen(QPen(QColor(SERIES[0]), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(ox - r, oy - r, 2 * r, 2 * r), int((90 - pc.RAD_FOV / 2) * 16), int(pc.RAD_FOV * 16))
        if self.hot:
            b = math.radians(pc.bearing_of(self.hot["col"], pc.AMG_FOV))
            p.setPen(QPen(QColor(SERIES[1]), 1.5, Qt.PenStyle.DashLine))
            p.drawLine(at(0, 0), at(self.reach * math.cos(b), self.reach * math.sin(b)))
        c = self.contact
        if c and c.get("range") is not None and c.get("bearing") is not None:
            b = math.radians(c["bearing"])
            pt = at(min(self.reach, c["range"]) * math.cos(b), min(self.reach, c["range"]) * math.sin(b))
            p.setPen(QPen(QColor(PLANE), 2))
            p.setBrush(QColor(INK))
            p.drawEllipse(pt, 5, 5)
        p.setPen(QPen(QColor(INK2), 1))                   # the rover, to the same scale (0.17 m over the tyres)
        p.setBrush(QColor(RAISED))
        p.drawRoundedRect(QRectF(ox - 0.085 * k, oy, 0.17 * k, min(22.0, 0.20 * k)), 2, 2)
        p.setFont(font(7.5))
        x = 6
        for col, name in ((INK, "in the way"), (GOOD, "open"), (CRIT, "drop / path end"), (SERIES[0], "radar range"),
                          (SERIES[1], "warm bearing")):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            p.drawRect(QRectF(x, h - 10, 7, 7))
            p.setPen(QColor(INK2))
            p.drawText(QPointF(x + 10, h - 3), name)
            x += 16 + p.fontMetrics().horizontalAdvance(name)


class Eyes(Painted):
    """The two JD eyes, 3 x 3 LEDs each (index 0 to 8 the left of the picture, 9 to 17 the right, as the firmware's
    simulator draws them; which is which on the unit is not yet checked ⚠️), and between them a white dot while a
    light flash is on."""
    clicked = Signal()

    def __init__(self, parent=None, pad: int = 6):
        super().__init__(parent)
        self.px, self.ma, self.bright, self.note, self.pad = None, 0, 1.0, "", pad
        self.setMinimumSize(100, 50)

    def set(self, px, ma: int = 0, bright: float = 1.0, note: str = "") -> None:
        self.px, self.ma, self.bright, self.note = px, ma, bright, note
        self.show_if_new((px and tuple(px), ma, round(bright, 2), note))

    def mousePressEvent(self, _):
        self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width() - 2 * self.pad, self.height() - 2 * self.pad
        pitch = min(w / 6.9, h / 3.0)
        led, gap = pitch * 0.8, pitch * 0.9
        x0 = self.pad + (w - (6 * pitch + gap - (pitch - led))) / 2
        y0 = self.pad + (h - (3 * pitch - (pitch - led))) / 2
        for i in range(18):
            eye, row, col = i // 9, (i % 9) // 3, i % 3
            box = QRectF(x0 + col * pitch + eye * (3 * pitch + gap), y0 + row * pitch, led, led)
            c = self.px[i] if self.px else (0, 0, 0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*level_rgb(c, self.bright)) if any(c) else QColor(20, 20, 22))
            p.drawRoundedRect(box, led * 0.18, led * 0.18)
        if self.ma:
            v = int(round(255 * (self.ma / 20.0) ** 0.55))
            p.setBrush(QColor(v, v, v))
            p.drawEllipse(QPointF(self.width() / 2, y0 + 1.5 * pitch - (pitch - led) / 2), gap * 0.22, gap * 0.22)
        if self.note:
            p.setPen(QColor(INK3))
            p.setFont(font(8))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.note)


class Timeline(Painted):
    """Which emote was showing when, and why: two lanes over a span of time, newest at the right, with a mark at
    each light flash. Point at a stretch for its times."""
    LANE = 22

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segs, self.flashes, self.now, self.span = [], [], 0.0, 600.0
        self.setMouseTracking(True)
        self.setMinimumHeight(2 * self.LANE + 38)

    def set(self, segs: list, flashes: list, now: float, span: float) -> None:
        self.segs, self.flashes, self.now, self.span = segs, flashes, now, span
        self.update()

    def _x(self, t: float) -> float:
        return 6 + (1.0 - (self.now - t) / self.span) * (self.width() - 12)

    def _runs(self) -> list:
        """(x0, x1, segment) for every stretch in view."""
        out = []
        for i, s in enumerate(self.segs):
            end = self.segs[i + 1]["t"] if i + 1 < len(self.segs) else self.now
            if end < self.now - self.span:
                continue
            out.append((max(6.0, self._x(s["t"])), self._x(end), s, end))
        return out

    def mouseMoveEvent(self, ev):
        x = ev.position().x()
        for x0, x1, s, end in self._runs():
            if x0 <= x <= x1 and s["e"] is not None:
                QToolTip.showText(ev.globalPosition().toPoint(),
                                  f"{s['name']}  ({s['why']})\n{clock(s['wall'])} for {end - s['t']:.0f} s"
                                  + ("" if s.get("on") else "\nengine off"), self)
                return
        QToolTip.hideText()

    def paintEvent(self, _):
        p = QPainter(self)
        w = self.width()
        p.fillRect(self.rect(), QColor(SURFACE))
        y1, y2 = 14, 14 + self.LANE + 4
        p.setFont(font(7, bold=True))
        p.setPen(QColor(INK3))
        p.drawText(QPointF(6, 10), "EMOTE")
        runs = self._runs()
        last_why = None
        for x0, x1, s, _ in runs:
            wide = x1 - x0
            if s["e"] is None:                            # the link was away
                p.setPen(QPen(QColor(AXIS), 1, Qt.PenStyle.DotLine))
                p.drawLine(QPointF(x0, y1 + self.LANE / 2), QPointF(x1, y1 + self.LANE / 2))
                last_why = None
                continue
            col = QColor(EMOTE_INK.get(s["name"], INK3))
            if not s.get("on"):
                col = QColor("#2c2c2c")
            p.fillRect(QRectF(x0, y1, max(1.0, wide - 1), self.LANE), col)
            p.setFont(font(8, bold=True))
            name = s["name"] if s.get("on") else "off"
            if wide > p.fontMetrics().horizontalAdvance(name) + 8:
                lum = 0.299 * col.red() + 0.587 * col.green() + 0.114 * col.blue()
                p.setPen(QColor("#0b0b0b" if lum > 135 else "#ffffff"))
                p.drawText(QRectF(x0 + 4, y1, wide - 6, self.LANE), Qt.AlignmentFlag.AlignVCenter, name)
            if s["why"] != last_why:                      # the reason lane: a tick where the reason changes
                p.setPen(QPen(QColor(AXIS), 1))
                p.drawLine(QPointF(x0, y2), QPointF(x0, y2 + self.LANE - 4))
            p.setFont(font(8))
            p.setPen(QColor(INK2))
            text = p.fontMetrics().elidedText(s["why"], Qt.TextElideMode.ElideRight, int(wide - 6))
            if wide > 26 and s["why"] != last_why:
                p.drawText(QRectF(x0 + 4, y2, wide - 6, self.LANE - 4), Qt.AlignmentFlag.AlignVCenter, text)
            last_why = s["why"]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(INK))
        for t, _ in self.flashes:                         # a light flash on the AS7341 board's LEDs
            if self.now - t <= self.span:
                x = self._x(t)
                p.drawPolygon(QPolygonF([QPointF(x, y1 - 1), QPointF(x - 4, y1 - 8), QPointF(x + 4, y1 - 8)]))
        base = y2 + self.LANE
        p.setPen(QPen(QColor(AXIS), 1))
        p.drawLine(QPointF(6, base), QPointF(w - 6, base))
        p.setFont(font(7.5, mono=True))
        wall = time.time()
        step = next(s for s in (5, 10, 30, 60, 120, 300, 600, 1800) if self.span / s <= 10)
        t = math.ceil((wall - self.span) / step) * step
        while t <= wall:
            x = self._x(self.now - (wall - t))
            p.setPen(QPen(QColor(AXIS), 1))
            p.drawLine(QPointF(x, base), QPointF(x, base + 3))
            p.setPen(QColor(INK2))
            p.drawText(QRectF(x - 30, base + 3, 60, 12), Qt.AlignmentFlag.AlignCenter, clock(t, secs=step < 60))
            t += step


class Bars(Painted):
    """Named horizontal bars: (name, value, text) or (name, value, text, colour, mark) rows against one scale; mark
    draws a tick at a second value (a longest time next to an average)."""
    ROW = 14

    def __init__(self, name_w: int = 70, text_w: int = 150, parent=None):
        super().__init__(parent)
        self.name_w, self.text_w, self.rows, self.full = name_w, text_w, [], 1.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def set(self, rows: list, full: float = None) -> None:
        self.rows = rows
        self.full = full or max((max(r[1], r[4] if len(r) > 4 and r[4] else 0) for r in rows), default=1.0) or 1.0
        self.updateGeometry()
        self.update()

    def minimumSizeHint(self):
        return QSize(self.name_w + self.text_w + 60, len(self.rows) * self.ROW + 6)

    sizeHint = minimumSizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x0, x1 = self.name_w + 8, self.width() - self.text_w - 6
        for i, row in enumerate(self.rows):
            y = 3 + i * self.ROW
            name, value, text = row[:3]
            col = row[3] if len(row) > 3 and row[3] else SERIES[0]
            p.setFont(font(8.5))
            p.setPen(QColor(INK2))
            p.drawText(QRectF(6, y, self.name_w, self.ROW), Qt.AlignmentFlag.AlignVCenter, name)
            p.fillRect(QRectF(x0, y + 3, x1 - x0, self.ROW - 7), QColor("#202020"))
            bw = max(0.0, min(1.0, value / self.full)) * (x1 - x0)
            if bw >= 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(col))
                p.drawRoundedRect(QRectF(x0, y + 3, bw, self.ROW - 7), 2, 2)
            if len(row) > 4 and row[4]:
                mx = x0 + max(0.0, min(1.0, row[4] / self.full)) * (x1 - x0)
                p.setPen(QPen(QColor(INK2), 1.5))
                p.drawLine(QPointF(mx, y + 1), QPointF(mx, y + self.ROW - 3))
            p.setFont(font(8.5, mono=True))
            p.setPen(QColor(INK))
            p.drawText(QRectF(x1 + 6, y, self.text_w, self.ROW), Qt.AlignmentFlag.AlignVCenter, text)


class Fan(Painted):
    """The ToF and the thermal array as one picture, from above, the rover at the bottom with its nose up. Each of
    the eight bearings both arrays share is a wedge: as long as the ToF's nearest solid thing there (to the edge and
    faded where it sees none), coloured by the warmest thermal pixel there. Over it: where the fused person estimate
    is, as an ellipse one sigma across in range and bearing, and the radar's range as a dashed arc (it has no
    bearing)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cols, self.scale, self.contact, self.radar, self.reach, self.labels = None, (0.0, 1.0), None, None, 4.0, []
        self.note = "NO DATA"
        self.setMinimumSize(170, 150)

    def set(self, cols, scale=(0.0, 1.0), labels=(), contact=None, radar=None, note: str = "NO DATA") -> None:
        """cols: 8 (metres or None, deg C or None), or None; scale: the temperatures at the palette's ends; labels:
        8 short strings (the temperatures, in the unit shown); contact: (bearing deg, its sd, range m, its sd, text)
        or None; radar: metres or None."""
        self.cols, self.scale, self.labels, self.contact, self.radar, self.note = cols, scale, labels, contact, radar, note
        if cols:
            near = min((c[0] for c in cols if c[0] is not None), default=None)
            self.reach = pc.plan_range(near, self.reach)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(PLANE))
        if not self.cols or all(c[0] is None and c[1] is None for c in self.cols):
            p.setPen(QColor(INK3))
            p.setFont(font(8.5))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.note)
            return
        half = pc.TOF_FOV / 2.0
        ox, oy = w / 2.0, h - 10.0
        k = min((oy - 22.0) / self.reach, (w / 2.0 - 8.0) / (self.reach * math.sin(math.radians(half))))

        def at(r: float, deg: float) -> QPointF:
            a = math.radians(deg)
            return QPointF(ox + r * math.sin(a) * k, oy - r * math.cos(a) * k)

        lo, hi = self.scale
        for c, (rng, temp) in enumerate(self.cols):
            a0 = -half + c * pc.TOF_FOV / 8.0
            a1 = a0 + pc.TOF_FOV / 8.0
            r = min(self.reach, rng) if rng is not None else self.reach
            path = QPainterPath(QPointF(ox, oy))
            for i in range(5):
                path.lineTo(at(r, a0 + (a1 - a0) * i / 4.0))
            path.closeSubpath()
            col = QColor(*pc.heat_colour((temp - lo) / max(1e-6, hi - lo))) if temp is not None else QColor(GRID)
            if rng is None:
                col.setAlpha(70)                              # nothing solid in this bearing as far as the ToF sees
            p.setPen(QPen(QColor(PLANE), 1))
            p.setBrush(col)
            p.drawPath(path)
            if rng is not None and rng <= self.reach:         # the thing itself: a bar across the wedge's end
                p.setPen(QPen(QColor(INK), 2))
                p.drawLine(at(r, a0 + 0.6), at(r, a1 - 0.6))
            if c < len(self.labels) and self.labels[c]:
                p.setFont(font(7, mono=True))
                p.setPen(QColor(INK2))
                spot = at(self.reach, (a0 + a1) / 2.0)
                p.drawText(QRectF(spot.x() - 14, spot.y() - 13, 28, 11), Qt.AlignmentFlag.AlignCenter, self.labels[c])
        p.setBrush(Qt.BrushStyle.NoBrush)
        step = 0.5 if self.reach <= 2.0 else 1.0
        r = step
        while r < self.reach + 1e-6:                          # range rings
            p.setPen(QPen(QColor(0, 0, 0, 110), 1))
            ring = QPainterPath(at(r, -half))
            for i in range(1, 13):
                ring.lineTo(at(r, -half + pc.TOF_FOV * i / 12.0))
            p.drawPath(ring)
            p.setPen(QColor(INK2))
            p.setFont(font(7))
            spot = at(r, -half)
            p.drawText(QRectF(max(1.0, spot.x() - 34), spot.y() - 12, 30, 12),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{r:g} m")
            r += step
        if self.radar and self.radar <= self.reach:
            p.setPen(QPen(QColor(INK), 1.2, Qt.PenStyle.DashLine))
            arc = QPainterPath(at(self.radar, -half))
            for i in range(1, 13):
                arc.lineTo(at(self.radar, -half + pc.TOF_FOV * i / 12.0))
            p.drawPath(arc)
        if self.contact:
            bearing, b_sd, rng, r_sd, text = self.contact
            spot = at(min(rng, self.reach), bearing)
            p.save()
            p.translate(spot)
            p.rotate(bearing)
            across, along = max(4.0, rng * math.tan(math.radians(b_sd)) * k), max(4.0, r_sd * k)
            for pen in (QPen(QColor(0, 0, 0), 3.5), QPen(QColor(255, 255, 255), 1.5)):
                p.setPen(pen)
                p.drawEllipse(QPointF(0, 0), across, along)
            p.restore()
            p.setFont(font(7.5, bold=True))
            tw = p.fontMetrics().horizontalAdvance(text) + 6
            box = QRectF(min(w - tw - 2, max(2.0, spot.x() - tw / 2)), spot.y() + along + 3, tw, 12)
            p.fillRect(box, QColor(0, 0, 0, 170))
            p.setPen(QColor(INK))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.setPen(Qt.PenStyle.NoPen)                           # the rover
        p.setBrush(QColor(INK))
        p.drawPolygon(QPolygonF([QPointF(ox, oy - 7), QPointF(ox - 5, oy + 3), QPointF(ox + 5, oy + 3)]))


class Track(Painted):
    """The dead-reckoned track, north up and to scale: where the rover has been since the track was zeroed (a cross),
    where it is now (an arrow along its heading) and a dashed circle as wide as the speed's own uncertainty has
    added up to."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pts, self.here, self.hdg, self.drift = [], (0.0, 0.0), None, 0.0
        self.setMinimumSize(150, 130)

    def set(self, pts, here, hdg, drift: float) -> None:
        self.pts, self.here, self.hdg, self.drift = list(pts), here, hdg, drift
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(PLANE))
        pts = self.pts + [self.here, (0.0, 0.0)]
        n0, n1 = min(q[0] for q in pts), max(q[0] for q in pts)
        e0, e1 = min(q[1] for q in pts), max(q[1] for q in pts)
        half = max(0.5, 0.62 * max(n1 - n0, e1 - e0))
        half = next((s for s in (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0) if s >= half), half)
        cn, ce = (n0 + n1) / 2.0, (e0 + e1) / 2.0
        k = (min(w, h) / 2.0 - 12.0) / half

        def at(n: float, e: float) -> QPointF:
            return QPointF(w / 2.0 + (e - ce) * k, h / 2.0 - (n - cn) * k)

        o = at(0.0, 0.0)
        p.setPen(QPen(QColor(INK2), 1))
        p.drawLine(QPointF(o.x() - 5, o.y()), QPointF(o.x() + 5, o.y()))
        p.drawLine(QPointF(o.x(), o.y() - 5), QPointF(o.x(), o.y() + 5))
        if len(self.pts) > 1:
            p.setPen(QPen(QColor(SERIES[0]), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF([at(*q) for q in self.pts] + [at(*self.here)]))
        spot = at(*self.here)
        if self.drift * k >= 3.0:
            p.setPen(QPen(QColor(INK2), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(spot, self.drift * k, self.drift * k)
        p.save()
        p.translate(spot)
        p.rotate(self.hdg or 0.0)
        p.setPen(QPen(QColor(PLANE), 1))
        p.setBrush(QColor(INK if self.hdg is not None else INK3))
        p.drawPolygon(QPolygonF([QPointF(0, -8), QPointF(-5, 5), QPointF(0, 2), QPointF(5, 5)]))
        p.restore()
        bar = half / 2.0                                      # a scale bar, and which way is north
        p.setPen(QPen(QColor(INK2), 1))
        p.drawLine(QPointF(8, h - 8), QPointF(8 + bar * k, h - 8))
        p.setFont(font(7.5))
        p.drawText(QPointF(8, h - 12), f"{bar:g} m")
        p.drawText(QRectF(w - 22, 4, 18, 12), Qt.AlignmentFlag.AlignCenter, "N")
        p.drawLine(QPointF(w - 13, 30), QPointF(w - 13, 18))
        p.drawLine(QPointF(w - 13, 18), QPointF(w - 16, 23))
        p.drawLine(QPointF(w - 13, 18), QPointF(w - 10, 23))


class Diverge(Painted):
    """Named bars either side of zero: (name, value, text) rows on one scale. Right of the line counts for, left
    against."""
    ROW = 15

    def __init__(self, name_w: int = 54, text_w: int = 62, ends=("against", "for"), parent=None):
        super().__init__(parent)
        self.name_w, self.text_w, self.ends, self.rows, self.full = name_w, text_w, ends, [], 1.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def set(self, rows: list, full: float) -> None:
        self.rows, self.full = rows, full
        self.updateGeometry()
        self.update()

    def minimumSizeHint(self):
        return QSize(self.name_w + self.text_w + 80, len(self.rows) * self.ROW + 18)

    sizeHint = minimumSizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x0, x1 = self.name_w + 8, self.width() - self.text_w - 6
        mid = (x0 + x1) / 2.0
        p.setFont(font(7))
        p.setPen(QColor(INK3))
        p.drawText(QRectF(x0, 1, mid - x0 - 4, 11), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "← " + self.ends[0])
        p.drawText(QRectF(mid + 4, 1, x1 - mid - 4, 11), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.ends[1] + " →")
        for i, (name, value, text) in enumerate(self.rows):
            y = 14 + i * self.ROW
            p.setFont(font(8.5))
            p.setPen(QColor(INK2))
            p.drawText(QRectF(6, y, self.name_w, self.ROW), Qt.AlignmentFlag.AlignVCenter, name)
            p.fillRect(QRectF(x0, y + 3, x1 - x0, self.ROW - 7), QColor("#202020"))
            bw = max(-1.0, min(1.0, value / self.full)) * (x1 - x0) / 2.0
            if abs(bw) >= 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(SERIES[0] if bw > 0 else SERIES[1]))
                p.drawRoundedRect(QRectF(min(mid, mid + bw), y + 3, abs(bw), self.ROW - 7), 2, 2)
            p.setFont(font(8.5, mono=True))
            p.setPen(QColor(INK))
            p.drawText(QRectF(x1 + 6, y, self.text_w, self.ROW), Qt.AlignmentFlag.AlignVCenter, text)
        p.setPen(QPen(QColor(INK2), 1))
        p.drawLine(QPointF(mid, 13), QPointF(mid, 14 + len(self.rows) * self.ROW))


class Band(Painted):
    """One lane of states over a span of time, newest at the right, each stretch in its state's colour with its name
    where it fits. Point at a stretch for how long it lasted."""
    LANE = 18

    def __init__(self, ink: dict = MOTION_INK, parent=None):
        super().__init__(parent)
        self.ink, self.segs, self.now, self.span = ink, [], 0.0, 60.0
        self.setMouseTracking(True)
        self.setFixedHeight(self.LANE + 22)

    def set(self, segs: list, now: float, span: float) -> None:
        self.segs, self.now, self.span = segs, now, span
        self.update()

    def _x(self, t: float) -> float:
        return 6 + (1.0 - (self.now - t) / self.span) * (self.width() - 12)

    def _runs(self) -> list:
        out = []
        for i, s in enumerate(self.segs):
            end = self.segs[i + 1]["t"] if i + 1 < len(self.segs) else self.now
            if end >= self.now - self.span:
                out.append((max(6.0, self._x(s["t"])), self._x(end), s, end))
        return out

    def mouseMoveEvent(self, ev):
        x = ev.position().x()
        for x0, x1, s, end in self._runs():
            if x0 <= x <= x1:
                QToolTip.showText(ev.globalPosition().toPoint(),
                                  f"{s['state'].lower()}\n{clock(s['wall'])} for {end - s['t']:.1f} s", self)
                return
        QToolTip.hideText()

    def paintEvent(self, _):
        p = QPainter(self)
        w = self.width()
        p.fillRect(self.rect(), QColor(SURFACE))
        y = 3
        for x0, x1, s, _ in self._runs():
            col = QColor(self.ink.get(s["state"], INK3))
            p.fillRect(QRectF(x0, y, max(1.0, x1 - x0 - 1), self.LANE), col)   # (a 1 px gap between stretches)
            p.setFont(font(7.5, bold=True))
            name = s["state"].lower()
            if x1 - x0 > p.fontMetrics().horizontalAdvance(name) + 8:
                lum = 0.299 * col.red() + 0.587 * col.green() + 0.114 * col.blue()
                p.setPen(QColor("#0b0b0b" if lum > 135 else "#ffffff"))
                p.drawText(QRectF(x0 + 4, y, x1 - x0 - 6, self.LANE), Qt.AlignmentFlag.AlignVCenter, name)
        base = y + self.LANE + 2
        p.setPen(QPen(QColor(AXIS), 1))
        p.drawLine(QPointF(6, base), QPointF(w - 6, base))
        p.setFont(font(7, mono=True))
        step = next(s for s in (0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800) if self.span / s <= 12)
        t = 0.0
        while t <= self.span + 1e-6:
            x = self._x(self.now - t)
            p.setPen(QPen(QColor(AXIS), 1))
            p.drawLine(QPointF(x, base), QPointF(x, base + 3))
            p.setPen(QColor(INK2))
            label = "now" if t == 0 else f"-{t:g} s" if step < 60 else f"-{t / 60:g} min"
            if t == 0:
                p.drawText(QRectF(x - 60, base + 3, 60, 11), Qt.AlignmentFlag.AlignRight, label)
            else:
                p.drawText(QRectF(x - 30, base + 3, 60, 11), Qt.AlignmentFlag.AlignCenter, label)
            t += step
