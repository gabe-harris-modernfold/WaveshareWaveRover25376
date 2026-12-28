"""Rover Console: the CLOUD page. The ToF's readings as points in space (core/wave_rover/tof_cloud.py; the spec is
docs/project/tof-point-cloud-spec.md).

  LIVE    the newest frame, up to 64 points, as it comes
  STACK   the middle of the last 16 frames while the rover stands still, with each zone's spread
  SPIN    the all-round cloud of the turn the board's 30 s rings hold: GRAB SPIN reads them (T:158, reads only) after
          a scan spin made from the Deck. The page sends no motion command.
  FILE    a saved cloud (.ply) or recording (.json, a Deck rec-*.jsonl)

The big view turns with the mouse (drag) and zooms with the wheel; the three small ones are from above, from the
right side and from behind. Every point is drawn as wide as the patch its zone covers there (13 cm at 1 m): the
cloud is that coarse, and drawing it finer would promise more than the sensor gives.
"""
import json
import math
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

import _paths
from theme import AXIS, CRIT, GRID, INK, INK2, INK3, SERIES, SURFACE, WARN
from wave_rover import tof_cloud as tc
from widgets import KV, Panel, font

OUT_DIR = _paths.ROOT / "out" / "tof_cloud"
MOUNT_FILE = _paths.ROOT / "local" / "config" / "tof.yaml"
STACK_FRAMES = 16
MOVING_DPS = 5.0             # the gyro past this: the stack starts again
KIND_INK = {"wall": SERIES[0], "floor": "#46566e", "over": SERIES[3], "drop": CRIT}
FLOOR_INK = QColor("#46566e")
COLOURS = ("HEIGHT", "RANGE", "KIND", "WARMTH", "SPREAD")
ROVER = ((0.10, 0.085), (0.10, -0.085), (-0.10, -0.085), (-0.10, 0.085))     # the footprint, metres (x ahead, y left)


def ramp(k: float) -> QColor:
    return QColor(*tc.height_rgb(k, 0.0, 1.0))


class CloudView(QWidget):
    """Points seen from a direction: `az` degrees the camera is swung to the right round the scene (0: from behind
    the rover), `el` degrees it looks down (90: from above). Everything is at one scale, nothing shrinks with
    distance. With `turn` the mouse swings it and the wheel zooms."""

    def __init__(self, az: float = 0.0, el: float = 90.0, turn: bool = False, parent=None):
        super().__init__(parent)
        self.az, self.el, self.turn, self.zoom = az, el, turn, 1.0
        self.points, self.inks, self.looked, self.note = [], [], [], "NO CLOUD"
        self.mount = tc.ToFMount()
        self._fit = (0.0, 0.0, 0.0, 1.0)          # the middle of what is shown and its radius, metres
        self._box = (0.0, 0.0, 1.0, 1.0)          # a fixed view: the middle and half sizes of what it shows, as seen
        self._drag = None
        self._hover = ""
        self.setMinimumSize(160, 120)
        if turn:
            self.setMouseTracking(True)
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set(self, points: list, inks: list, mount: tc.ToFMount, looked=None, note: str = "NO CLOUD", refit: bool = True) -> None:
        self.points, self.inks, self.mount, self.looked, self.note = points, inks, mount, looked or [], note
        if refit or self._fit[3] == 1.0:
            xs = [p.x for p in points] + [-0.15, 0.15]
            ys = [p.y for p in points] + [-0.15, 0.15]
            zs = [p.z for p in points] + [0.0, 0.3]
            mid = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
            r = max(0.4, max(math.dist(mid, (x, y, z)) for x, y, z in zip(xs, ys, zs)))
            self._fit = (*mid, r)
            if not self.turn:                      # a fixed view fills its panel with what it shows
                seen = [self._seen(x, y, z) for x, y, z in zip(xs, ys, zs)]
                us, vs = [q[0] for q in seen], [q[1] for q in seen]
                self._box = ((min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2,
                             max(0.3, (max(us) - min(us)) / 2), max(0.3, (max(vs) - min(vs)) / 2))
        self.update()

    # ---- where a point lands
    def _seen(self, x: float, y: float, z: float) -> tuple:
        """(metres to the camera's right, metres up its picture, metres away from it), from the middle of the cloud."""
        a, e = math.radians(self.az), math.radians(self.el)
        x, y, z = x - self._fit[0], y - self._fit[1], z - self._fit[2]
        ahead, side = x * math.cos(a) + y * math.sin(a), x * math.sin(a) - y * math.cos(a)
        return side, z * math.cos(e) + ahead * math.sin(e), ahead * math.cos(e) - z * math.sin(e)

    def _basis(self):
        a, e = math.radians(self.az), math.radians(self.el)
        ca, sa, ce, se = math.cos(a), math.sin(a), math.cos(e), math.sin(e)
        cx, cy, cz, r = self._fit
        w, h = self.width(), self.height() - 14
        if self.turn:
            scale, mu, mv = min(w, h) / (2.0 * r) * 0.94 * self.zoom, 0.0, 0.0
        else:
            mu, mv, hu, hv = self._box
            scale = min(w / (2.0 * hu), h / (2.0 * hv)) * 0.9
        ox, oy = w / 2.0, h / 2.0 + 10

        def at(x: float, y: float, z: float) -> tuple:
            x, y, z = x - cx, y - cy, z - cz
            ahead, side = x * ca + y * sa, x * sa - y * ca            # away from the camera, to its right
            return ox + (side - mu) * scale, oy - (z * ce + ahead * se - mv) * scale, ahead * ce - z * se

        return at, scale

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(SURFACE))
        at, scale = self._basis()
        cx, cy, _, r = self._fit
        if self.el > 5.0:                          # the floor's grid
            step = 0.5 if r < 3.0 else 1.0
            p.setPen(QPen(QColor(GRID), 1))
            lo_x, hi_x = math.floor((cx - r) / step) * step, math.ceil((cx + r) / step) * step
            lo_y, hi_y = math.floor((cy - r) / step) * step, math.ceil((cy + r) / step) * step
            g = lo_x
            while g <= hi_x + 1e-9:
                a, b = at(g, lo_y, 0.0), at(g, hi_y, 0.0)
                p.drawLine(QPointF(a[0], a[1]), QPointF(b[0], b[1]))
                g += step
            g = lo_y
            while g <= hi_y + 1e-9:
                a, b = at(lo_x, g, 0.0), at(hi_x, g, 0.0)
                p.drawLine(QPointF(a[0], a[1]), QPointF(b[0], b[1]))
                g += step
            p.setPen(QColor(INK3))
            p.setFont(font(7.5))
            p.drawText(QRectF(self.width() - 90, 2, 86, 12), Qt.AlignmentFlag.AlignRight, f"grid {step:g} m")
        else:                                      # level with the floor: one line
            a = at(cx, cy, 0.0)
            p.setPen(QPen(QColor(AXIS), 1))
            p.drawLine(QPointF(0, a[1]), QPointF(self.width(), a[1]))
        if self.el > 60.0 and self.looked:         # looked, nothing came back: ticks on a 3.5 m circle
            p.setPen(QPen(QColor("#6a3d3d"), 1))
            for bearing, _row in self.looked:
                h = math.radians(bearing)
                a, b = at(3.4 * math.cos(h), 3.4 * math.sin(h), 0.0), at(3.5 * math.cos(h), 3.5 * math.sin(h), 0.0)
                p.drawLine(QPointF(a[0], a[1]), QPointF(b[0], b[1]))
        spots = [at(q.x, q.y, q.z) for q in self.points]
        order = sorted(range(len(spots)), key=lambda i: -spots[i][2])          # the far ones first
        for i in order:
            q, (x, y, _) = self.points[i], spots[i]
            half = max(1.5, min(40.0, q.w * scale / 2.0))
            if q.kind == "drop":
                p.setPen(QPen(QColor(CRIT), 1))
                p.drawRect(QRectF(x - half, y - half, 2 * half, 2 * half))
            else:
                p.fillRect(QRectF(x - half, y - half, 2 * half, 2 * half), self.inks[i])
        shape = QPolygonF([QPointF(*at(x, y, 0.0)[:2]) for x, y in ROVER])     # the rover, and where its sensor is
        p.setPen(QPen(QColor(INK), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPolygon(shape)
        nose = at(self.mount.x0_m, self.mount.y0_m, self.mount.height_m)
        p.setBrush(QColor(WARN))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(nose[0], nose[1]), 3.0, 3.0)
        p.setFont(font(8))
        if not self.points:
            p.setPen(QColor(INK3))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.note)
        elif self._hover:
            p.setPen(QColor(INK))
            p.drawText(QRectF(6, self.height() - 16, self.width() - 12, 14), Qt.AlignmentFlag.AlignLeft, self._hover)

    # ---- the mouse
    def mousePressEvent(self, ev):
        if self.turn and ev.button() == Qt.MouseButton.LeftButton:
            self._drag = (ev.position().x(), ev.position().y(), self.az, self.el)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, _):
        if self.turn:
            self._drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseMoveEvent(self, ev):
        if not self.turn:
            return
        x, y = ev.position().x(), ev.position().y()
        if self._drag:
            x0, y0, az, el = self._drag
            self.az, self.el = (az - (x - x0) * 0.4) % 360.0, max(0.0, min(90.0, el + (y - y0) * 0.3))
            self.update()
            return
        at, _ = self._basis()
        best, text = 12.0 ** 2, ""
        for q in self.points:
            sx, sy, _ = at(q.x, q.y, q.z)
            d = (sx - x) ** 2 + (sy - y) ** 2
            if d < best:
                best = d
                text = (f"{q.kind}  {math.hypot(q.x, q.y):.2f} m off, {q.z:.2f} m up, patch {q.w * 100:.0f} cm, zone r{q.row}c{q.col}"
                        + (f", {q.n} readings ±{q.sd:.0f} mm" if q.n > 1 else "")
                        + (f", {q.temp * 9 / 5 + 32:.0f} °F" if q.temp is not None else ""))
        if text != self._hover:
            self._hover = text
            self.update()

    def wheelEvent(self, ev):
        if self.turn:
            self.zoom = max(0.4, min(8.0, self.zoom * (1.15 if ev.angleDelta().y() > 0 else 1 / 1.15)))
            self.update()

    def mouseDoubleClickEvent(self, _):
        if self.turn:
            self.az, self.el, self.zoom = 25.0, 35.0, 1.0
            self.update()


class CloudPage(QWidget):
    name = "CLOUD"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        self.mode, self.colour = "LIVE", "HEIGHT"
        self.points, self.looked, self.spin, self.rec = [], [], None, None
        self._file_mount = None       # the mounting of a cloud opened from a file (None: the rings', so the Console's)
        self.stack = None
        self._stamp, self._rings_seen, self._waiting, self._shown = None, self.feed.rings_n, False, None
        self._note = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        bar = QHBoxLayout()
        bar.setSpacing(5)
        bar.addWidget(QLabel("SHOW"))
        group = QButtonGroup(self)
        self.mode_buttons = {}
        for label, tip in (("LIVE", "The newest frame, as it comes"),
                           ("STACK", f"The middle of the last {STACK_FRAMES} frames a zone while the rover stands still"),
                           ("SPIN", "The all-round cloud last built from the board's rings or a file")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(label == self.mode)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=label: self.set_mode(m))
            group.addButton(b)
            bar.addWidget(b)
            self.mode_buttons[label] = b
        bar.addSpacing(10)
        self.grab = QPushButton("GRAB SPIN")
        self.grab.setToolTip("Read the board's 30 s ToF and gyro rings ({\"T\":158}) and build the all-round cloud of the turn "
                             "they hold. Make the turn from the Deck first (SCOPE page, hold A). Nothing here moves the rover.")
        self.grab.clicked.connect(self.grab_spin)
        self.still = QCheckBox("STEP SCAN")
        self.still.setToolTip("Build it only from frames taken standing still, the middle of each stop's frames")
        self.still.toggled.connect(lambda _on: self._rebuild())
        load = QPushButton("LOAD")
        load.setToolTip("A saved cloud (.ply) or a recording (.json from this page, tof_cloud.py or tof_cal.py; a Deck rec-*.jsonl)")
        load.clicked.connect(self.load_file)
        save = QPushButton("SAVE")
        save.setToolTip("Write what is shown to out/tof_cloud/ as .ply and .pcd (a spin also keeps its rows as .json)")
        save.clicked.connect(self.save)
        for w in (self.grab, self.still, load, save):
            bar.addWidget(w)
        bar.addSpacing(10)
        bar.addWidget(QLabel("COLOUR BY"))
        self.colours = QComboBox()
        self.colours.addItems(COLOURS)
        self.colours.setToolTip("HEIGHT above the floor, RANGE from the sensor, KIND (wall, floor, overhead, drop), WARMTH "
                                "(the thermal pixel looking the same way) or SPREAD of a stacked zone's readings")
        self.colours.currentTextChanged.connect(self._set_colour)
        bar.addWidget(self.colours)
        self.key = QLabel()
        self.key.setTextFormat(Qt.TextFormat.RichText)
        bar.addWidget(self.key)
        bar.addStretch(1)
        lay.addLayout(bar)

        body = QHBoxLayout()
        body.setSpacing(4)
        self.orbit = CloudView(25.0, 35.0, turn=True)
        self.above, self.side, self.behind = CloudView(0.0, 90.0), CloudView(90.0, 0.0), CloudView(0.0, 0.0)
        self.p_orbit = Panel("CLOUD", self.orbit)
        body.addWidget(self.p_orbit, 6)
        flat = QVBoxLayout()
        flat.setSpacing(4)
        for title, view in (("FROM ABOVE (ahead is up)", self.above), ("FROM THE RIGHT SIDE (ahead is right)", self.side),
                            ("FROM BEHIND (left is left)", self.behind)):
            flat.addWidget(Panel(title, view), 1)
        body.addLayout(flat, 3)
        text = QVBoxLayout()
        text.setSpacing(4)
        self.kv_cloud, self.kv_spin, self.kv_seen = KV(1, 70), KV(1, 70), KV(1, 70)
        text.addWidget(Panel("CLOUD", self.kv_cloud))
        text.addWidget(Panel("SPIN", self.kv_spin))
        text.addWidget(Panel("WORKED OUT FROM IT", self.kv_seen))
        text.addStretch(1)
        body.addLayout(text, 3)
        lay.addLayout(body, 1)
        self._set_colour("HEIGHT")

    # ---- the mounting: the file's, with the lean, height and turn the rest of the Console uses
    @staticmethod
    def _base_mount() -> tc.ToFMount:
        try:
            return tc.ToFMount.load(MOUNT_FILE)
        except (OSError, ValueError):
            return tc.ToFMount()

    def mount(self) -> tc.ToFMount:
        """A file's cloud keeps the mounting it was recorded with (its "mount", else local/config/tof.yaml): with
        --demo the Console's own is the pretend rover's level hood, which would lay a real recording's floor wrong."""
        if self.mode == "SPIN" and self._file_mount is not None:
            return self._file_mount
        f = self.feed
        return tc.with_mount(self._base_mount(), pitch_deg=f.tof_pitch, height_m=f.tof_height, flip=f.tof_flip)

    def _mount_of(self, rec) -> tc.ToFMount:
        kept = rec.get("mount") if isinstance(rec, dict) else None
        keys = ("pitch_deg", "height_m", "flip")
        if isinstance(kept, dict) and all(k in kept for k in keys):
            return tc.with_mount(self._base_mount(), pitch_deg=float(kept["pitch_deg"]), height_m=float(kept["height_m"]),
                                 flip=str(kept["flip"]))
        return self._base_mount()

    # ---- controls
    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.mode_buttons[mode].setChecked(True)
        self._stamp, self._shown = None, None
        if mode == "STACK":
            self.stack = tc.Stack(self.mount(), STACK_FRAMES)
        if mode == "SPIN" and self.spin is None and self.rec is None:
            self._note = "no spin yet: GRAB SPIN after a scan spin from the Deck, or LOAD a recording"
            self._show([], [])

    def _set_colour(self, colour: str) -> None:
        self.colour, self._shown = colour, None
        bar = "".join(f'<span style="color:{ramp(i / 11.0).name()}">█</span>' for i in range(12))
        self.key.setText({
            "HEIGHT": f'<span style="color:{INK2}">floor</span> {bar} <span style="color:{INK2}">top of the cloud</span>',
            "RANGE": f'<span style="color:{INK2}">near</span> {bar} <span style="color:{INK2}">3.5 m</span>',
            "KIND": "  ".join(f'<span style="color:{KIND_INK[k]}">█</span> <span style="color:{INK2}">{n}</span>'
                              for k, n in (("wall", "wall"), ("over", "overhead"), ("floor", "floor"), ("drop", "drop (outline)"))),
            "WARMTH": f'<span style="color:{INK2}">coolest</span> {bar} <span style="color:{INK2}">warmest</span>',
            "SPREAD": f'<span style="color:{INK2}">steady</span> {bar} <span style="color:{INK2}">5 % of the range</span>',
        }[colour])
        self._paint_points(refit=False)

    def grab_spin(self) -> None:
        self._waiting, self._rings_seen = True, self.feed.rings_n
        self.grab.setEnabled(False)
        self.grab.setText("READING...")
        self.feed.pull_rings()

    def load_file(self) -> None:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        name, _ = QFileDialog.getOpenFileName(self, "A cloud or a recording", str(OUT_DIR),
                                              "Clouds and recordings (*.ply *.json *.jsonl)")
        if name:
            self.open(Path(name))

    def open(self, path: Path) -> None:
        was = self.mode
        try:
            self.mode = "SPIN"                     # (mount() gives a file's mounting only in this mode)
            if path.suffix == ".ply":
                points = tc.read_ply(path)
                self.rec, self.spin = None, None
                self.points, self.looked = points, []
                self._file_mount = self._base_mount()
                self._note = f"file {path.name}"
            else:
                rec = self._read_rows(path)
                self._file_mount = self._mount_of(rec)
                self.rec = rec
                self._note = f"file {path.name}"
                self._build_spin()
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            self.mode = was
            self.win.statusBar().showMessage(f"{path.name}: could not be read ({e})", 15000)
            return
        self.set_mode("SPIN")
        self._paint_points()

    @staticmethod
    def _read_rows(path: Path) -> dict:
        if path.suffix != ".jsonl":
            rec = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(rec, dict) or "tof" not in rec:
                raise ValueError("no ToF rows in it")
            return rec
        rec = {"tof": [], "imu": [], "amg": []}             # a Rover Deck recording (deck/recorder.py)
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            k, t = row.get("k"), row.get("t")
            if not isinstance(t, (int, float)):
                continue
            if k == "tof" and isinstance(row.get("o"), dict):
                rec["tof"].append([t * 1000.0, row["o"].get("d")])
            elif k == "amg" and isinstance(row.get("o"), dict):
                rec["amg"].append([t * 1000.0, row["o"].get("th"), row["o"].get("t")])
            elif k == "m" and isinstance(row.get("gz"), (int, float)):
                rec["imu"].append([t * 1000.0, 0, 0, 0, 0, 0, 0, 0, 0, row["gz"]])
        return rec

    def save(self) -> None:
        if not self.points:
            self.win.statusBar().showMessage("No cloud to save.", 8000)
            return
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        kind = {"LIVE": "frame", "STACK": "stack"}.get(self.mode, "steps" if self.still.isChecked() else "spin")
        base = OUT_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{kind}"
        note = [f"{k}: {v}" for k, v in self._cloud_rows() if k]
        tc.write_ply(base.with_suffix(".ply"), self.points, comments=tuple(note[:8]))
        tc.write_pcd(base.with_suffix(".pcd"), self.points)
        if self.mode == "SPIN" and self.rec is not None:
            m = self.mount()
            kept = dict(self.rec, kind="tof_cloud_" + kind, mount={"pitch_deg": m.pitch_deg, "height_m": m.height_m, "flip": m.flip})
            base.with_suffix(".json").write_text(json.dumps(kept, separators=(",", ":")))
        self.win.statusBar().showMessage(f"Cloud saved: {base}.ply and .pcd"
                                         + (" and .json" if self.mode == "SPIN" and self.rec is not None else ""), 15000)

    # ---- building
    def _build_spin(self) -> None:
        rec = self.rec or {}
        self.spin = tc.SpinCloud(rec.get("tof", []), rec.get("imu", []), self.mount(), still_only=self.still.isChecked(),
                                 amg_rows=rec.get("amg"), amg_flip=self.feed.amg_flip)
        self.points, self.looked = self.spin.points, self.spin.misses

    def _rebuild(self) -> None:
        if self.rec is not None:
            self._build_spin()
            if self.mode == "SPIN":
                self._paint_points()

    def _inks(self) -> list:
        pts, how = self.points, self.colour
        if how == "KIND":
            return [QColor(KIND_INK.get(q.kind, INK)) for q in pts]
        if how == "RANGE":
            return [ramp(min(1.0, math.hypot(q.x, q.y) / 3.5)) for q in pts]
        if how == "SPREAD":
            return [ramp(min(1.0, q.sd / q.range / 0.05)) if q.n > 1 and q.range > 0 else QColor(INK3) for q in pts]
        if how == "WARMTH":
            temps = [q.temp for q in pts if q.temp is not None]
            lo, hi = (min(temps), max(max(temps), min(temps) + 3.0)) if temps else (0.0, 1.0)
            return [ramp((q.temp - lo) / (hi - lo)) if q.temp is not None else QColor(INK3) for q in pts]
        top = max([1.0] + [q.z for q in pts])
        return [FLOOR_INK if q.kind in ("floor", "drop") else ramp(q.z / top) for q in pts]

    def _paint_points(self, refit: bool = True) -> None:
        self._show(self.points, self._inks(), refit)

    def _show(self, points: list, inks: list, refit: bool = True) -> None:
        mount = self.mount()
        looked = self.looked if self.mode == "SPIN" else []
        for view in (self.orbit, self.above, self.side, self.behind):
            view.set(points, inks, mount, looked, self._note or "NO CLOUD", refit)

    # ---- every tick
    def refresh(self, now: float) -> None:
        f = self.feed
        if self._waiting and f.rings_n != self._rings_seen:
            self._waiting = False
            self.grab.setEnabled(True)
            self.grab.setText("GRAB SPIN")
            if f.rings_err or not f.rings:
                self.win.statusBar().showMessage(f"The rings could not be read: {f.rings_err or 'no answer'}", 15000)
            else:
                made = tc.SpinCloud(f.rings.get("tof", []), f.rings.get("imu", []), self.mount(),
                                    still_only=self.still.isChecked(), amg_rows=f.rings.get("amg"), amg_flip=f.amg_flip)
                if not made.points:                        # nothing to show: stay with what is on the page
                    self.win.statusBar().showMessage(
                        f"The rings hold no turn ({len(f.rings.get('tof', []))} frames read): make a scan spin from the "
                        "Deck (SCOPE page, hold A), then GRAB SPIN within 20 s of its end.", 20000)
                else:
                    self.rec, self.spin, self._file_mount = f.rings, made, None
                    self.points, self.looked = made.points, made.misses
                    self.set_mode("SPIN")
                    self._note = ""
                    self._paint_points()
        if self.mode in ("LIVE", "STACK"):
            hit = f.senses.last.get("tof") if f.senses.get("tof", now) else None
            if hit is None:
                if self._shown != "none" and not self._waiting:        # (reading the rings holds the frames up)
                    self._shown, self._stamp, self.points, self.looked = "none", None, [], []
                    self._note = f.senses.why_not("tof", now)
                    self._show([], [], refit=False)
            elif hit[0] != self._stamp and f.tof is not None:
                first = self._stamp is None
                self._stamp, self._shown, self._note = hit[0], "frame", ""
                temps = f.amg if f.senses.get("amg", now) else None
                mount = self.mount()
                if self.mode == "LIVE":
                    self.points = tc.frame_points(f.tof, mount, oriented=True, temps=temps)
                else:
                    if self.stack is None or (f.gz is not None and now - f.gz_at < 1.0 and abs(f.gz) > MOVING_DPS):
                        self.stack = tc.Stack(mount, STACK_FRAMES)             # it moved: start again
                    self.stack.add(f.tof, oriented=True)
                    self.points = self.stack.points(temps)
                self.looked = []
                self._paint_points(refit=first)
        self.kv_cloud.set(self._cloud_rows())
        self.kv_spin.set(self._spin_rows())
        self.kv_seen.set(self._seen_rows())
        self.p_orbit.set_title(f"CLOUD  {self.mode}  {len(self.points)} points   drag to turn, wheel to zoom, double-click to reset")

    def _cloud_rows(self) -> list:
        m, pts = self.mount(), self.points
        kinds = {k: sum(1 for q in pts if q.kind == k) for k in ("wall", "over", "floor", "drop")}
        rows = [("showing", {"LIVE": "the newest frame", "STACK": f"the middle of {len(self.stack) if self.stack else 0} frames",
                             "SPIN": "a turn on the spot"}[self.mode]),
                ("points", f"{len(pts)}"),
                ("of which", f"{kinds['wall']} wall, {kinds['over']} overhead, {kinds['floor']} floor, {kinds['drop']} drop")]
        b = tc.bounds(pts)
        if b:
            rows += [("ahead", f"{b[0][0]:+.2f} to {b[0][1]:+.2f} m"), ("left", f"{b[1][0]:+.2f} to {b[1][1]:+.2f} m"),
                     ("up", f"{b[2][0]:.2f} to {b[2][1]:.2f} m")]
        rows += [(None, "MOUNTING"), ("lean", f"{m.pitch_deg:.1f}° up"), ("height", f"{m.height_m * 1000:.0f} mm"),
                 ("ahead of centre", f"{m.x0_m * 1000:.1f} mm (CAD)"), ("correction", f"−{m.offset_mm:.1f} mm, ÷{m.scale:.4f}"),
                 ("a zone", "7.5°: 13 cm wide at 1 m")]
        return rows

    def _spin_rows(self) -> list:
        sc = self.spin
        if self.mode != "SPIN" or sc is None:
            return [("", "GRAB SPIN after a scan spin"), ("", "made from the Deck (SCOPE, hold A)")]
        s = sc.summary()
        if not sc.turns:
            return [("turn", "none in the recording", "warn")]
        rows = [("turn", f"{s['turn_deg']:+.1f}° in {s['seconds']:.1f} s"), ("rate", f"{s['rate_dps']:.0f} °/s"),
                ("frames", f"{s['frames']} ({s['still_frames']} standing still)"),
                ("gyro rest", f"{s['gyro_bias_dps']:+.2f} °/s")]
        if s["close_deg"] is None:
            rows.append(("loop", "not closed", "warn"))
        else:
            rows += [("loop", f"closed by {s['close_deg']:+.2f}°", "ok" if abs(s["close_deg"]) <= 3.0 else "warn"),
                     ("real turn", f"{s['turn_deg'] + s['close_deg']:+.1f}°"), ("mismatch left", f"{s['close_cost'] * 100:.1f} % of range")]
        rows.append(("frame age", f"{s['lag_s'] * 1000:.0f} ms " + ("(fitted)" if s["lag_fit_s"] is not None else "(a guess)"),
                     "ok" if s["lag_fit_s"] is not None else "na"))
        if s["turns_in_recording"] > 1:
            rows.append(("turns held", f"{s['turns_in_recording']}: the longest is shown"))
        if s["note"]:
            rows.append(("note", s["note"]))
        return rows

    def _seen_rows(self) -> list:
        pts = self.points
        if not pts:
            return [("", "--")]
        rows = []
        if self.mode == "SPIN":
            line = tc.outline(pts, self.looked)
            seen = [v for v in line if v is not None and v != math.inf]
            if seen:
                rows += [("nearest", f"{min(seen):.2f} m"), ("furthest", f"{max(seen):.2f} m"),
                         ("not looked at", f"{sum(1 for v in line if v is None) * 5}° of 360°")]
            ways = tc.openings(line)[:4]
            rows.append((None, "OPENINGS (or walls too far or dark)"))
            for bearing, deg, across in ways:
                where = (bearing + 180.0) % 360.0 - 180.0
                rows.append((f"{abs(where):.0f}° {'left' if where >= 0 else 'right'}",
                             f"{deg:.0f}° across" + ("" if across is None else f", {across:.2f} m")))
            if not ways:
                rows.append(("", "none"))
        else:
            things = tc.obstacles(pts)[:5]
            rows.append((None, "THINGS (nearest first)"))
            m = self.mount()
            for o in things:
                rows.append((f"{o['x'] - m.x0_m:.2f} m", f"{o['y']:+.2f} m left, {o['width']:.2f} wide, to {o['z1']:.2f} m"
                             + (" (overhead)" if o["kind"] == "over" else "")))
            if not things:
                rows.append(("", "nothing standing in view"))
            floor = tc.fit_flat([q for q in pts if q.kind == "floor"], up=True)
            if floor and floor["points"] >= 6:
                rows += [(None, "FLOOR"), ("flat to", f"{floor['rms'] * 1000:.0f} mm ({floor['points']} points)"),
                         ("at the rover", f"{floor['at'] * 1000:+.0f} mm")]
            if self.mode == "STACK":
                sd = sorted(q.sd / q.range * 100.0 for q in pts if q.n > 1 and q.range > 0 and q.kind in tc.SOLID)
                if sd:
                    rows += [(None, "SPREAD OF THE READINGS"), ("middle zone", f"{sd[len(sd) // 2]:.2f} % of range"),
                             ("worst zone", f"{sd[-1]:.1f} %")]
        w = tc.warm(pts)
        if w:
            unit = self.win.unit
            over = w["over"] * (1.8 if unit == "F" else 1.0)
            rows += [(None, "WARM (thermal left-right unchecked)"), ("where", f"{w['range']:.2f} m, {w['bearing']:+.0f}° left"),
                     ("reaches", f"{w['top']:.2f} m up"), ("over the scene", f"{over:.1f} °{unit}")]
        return rows
