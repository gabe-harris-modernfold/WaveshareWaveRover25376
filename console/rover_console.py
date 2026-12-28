"""Rover Console: the desktop developer console for the WAVE ROVER. Telemetry, sensor check and diagnostics.

    python console/rover_console.py                    # the rover at the address ota.py last used, over Wi-Fi
    python console/rover_console.py --host 192.168.4.1
    python console/rover_console.py --serial COM3      # USB serial (the port is opened without resetting the board)
    python console/rover_console.py --demo             # a pretend rover: no hardware
    python console/rover_console.py --demo --shot out/console   # render every page to a PNG and quit
    python console/rover_console.py --find             # search this PC's network for the rover, print it and quit

It reads; it does not drive. The only thing it changes unasked is the P1 sensors' background read intervals
(P1 READS in the top bar), put back when it closes. A command typed on the CONSOLE page that would move the rover
is refused until ALLOW MOTION is ticked. See docs/guides/rover-console.md.

Needs PySide6, pyqtgraph and numpy (console/requirements.txt); pyserial for --serial.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QPushButton, QSizePolicy, QTabWidget, QVBoxLayout, QWidget)

import _paths  # noqa: F401
import perception as pc
from eyes import EyeSim
from compass import MAG_CENTRE
from feed import RATES, Feed
from find_dialog import FindDialog
from page_cloud import CloudPage
from page_cmd import CmdPage
from page_diag import DiagPage, hms
from page_emote import EmotePage
from page_fusion import FusionPage
from page_graphs import GraphsPage
from page_log import LogPage
from page_overview import OverviewPage
from page_sense import SensePage
from pc_wifi import PcSignal
from plots import SPANS
from theme import CRIT, FONT_MONO, GOOD, INK, INK2, INK3, QSS, WARN

CONFIG_PATH = Path.home() / ".config" / "wave-rover" / "console.json"
OTA_PATH = Path.home() / ".wave_rover" / "ota.json"       # where firmware/tools/ota.py keeps the rover's address
OUT_DIR = _paths.ROOT / "out" / "console"                 # snapshots and CSV exports (out/ is git-ignored)
DEFAULTS = {"host": "", "mac": "", "mag_centre": [], "temp_unit": "F", "graph_cols": 6, "span": 60.0, "rate": "NORMAL",
            "tof_pitch_deg": 13.0, "tof_height_m": 0.100}  # the leaned hood on the rover since 2026-12-23
HTTP_TIMEOUT_S = 1.5
NO_LINK_HINT_S = 6.0                                       # no answer for this long: say that FIND exists
PAGES = (OverviewPage, GraphsPage, SensePage, CloudPage, FusionPage, DiagPage, EmotePage, LogPage, CmdPage)


def load_config(path: Path) -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update({k: v for k, v in json.loads(path.read_text()).items() if k in DEFAULTS or k == "geometry"})
    except (OSError, ValueError):
        pass
    return cfg


def default_host(cfg: dict) -> str:
    if cfg.get("host"):
        return cfg["host"]
    try:
        return str(json.loads(OTA_PATH.read_text())["host"])
    except (OSError, ValueError, KeyError):
        return "192.168.4.1"                               # the rover's own access point


def centre_from(cfg: dict):
    """The compass's hard-iron centre kept from the last spin, (x, y) uT, or None."""
    mc = cfg.get("mag_centre")
    ok = isinstance(mc, (list, tuple)) and len(mc) == 2 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 200 for v in mc)
    return (float(mc[0]), float(mc[1])) if ok else None


def is_address(target: str) -> bool:
    """A network address (not the demo rover, not a serial port)."""
    t = target.strip()
    return bool(t) and t.lower() != "demo" and not t.upper().startswith("COM") and not t.startswith("/dev/")


def save_config(path: Path, cfg: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=1))


def transport_for(target: str) -> tuple:
    """(factory, what to call it) for "demo", a serial port (COM3, /dev/ttyUSB0) or an address."""
    target = target.strip()
    if target.lower() == "demo":
        from fake_rover import FakeRover
        return FakeRover, "demo rover"
    if target.upper().startswith("COM") or target.startswith("/dev/"):
        from wave_rover import SerialTransport
        return (lambda: SerialTransport(target, reset=False)), f"serial {target}"
    from wave_rover import HttpTransport
    return (lambda: HttpTransport(target, timeout=HTTP_TIMEOUT_S, connect_tries=2, connect_hedge=0.35)), target


class Window(QMainWindow):
    def __init__(self, target: str, cfg: dict, config_path=None):
        super().__init__()
        self.cfg, self.config_path, self.target = cfg, config_path, target
        self.unit = "C" if str(cfg.get("temp_unit", "F")).upper() == "C" else "F"
        self.span = float(cfg.get("span", 60.0))
        demo = target.lower() == "demo"
        factory, where = transport_for(target)
        height = pc.TOF_HEIGHT_M if demo else float(cfg["tof_height_m"])
        pitch = pc.TOF_PITCH_DEG if demo else float(cfg["tof_pitch_deg"])
        if not demo:
            pc.TOF_PITCH_DEG = pitch                      # the person tracker sorts its ToF frames by this
        self.feed = Feed(factory, where, tof_height=height, tof_pitch=pitch)
        self.feed.rate = cfg.get("rate", "NORMAL") if cfg.get("rate") in RATES else "NORMAL"
        self._fits_saved = 0
        self._use_centre()
        self._down_since, self._hinted = None, False       # for the "try FIND" note
        self.eyes = EyeSim()
        self.pc_signal = PcSignal(self.feed.hist)
        self.setWindowTitle("Rover Console")
        root = QWidget()
        root.setObjectName("plane")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addLayout(self._top_bar())
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.pages = [P(self) for P in PAGES]
        for page in self.pages:
            self.tabs.addTab(page, page.name)
        lay.addWidget(self.tabs, 1)
        self.setCentralWidget(root)
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().showMessage("Reads only. Nothing here moves the rover unless ALLOW MOTION is ticked on the CONSOLE page.")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)

    # ---- top bar
    def _top_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 4, 8, 2)
        bar.setSpacing(5)
        self.lamp = QLabel()
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.RichText)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)   # a narrow window cuts it short
        bar.addWidget(self.lamp)
        bar.addWidget(self.status, 1)
        bar.addWidget(QLabel("SHOW THE LAST"))
        group = QButtonGroup(self)
        self.span_buttons = {}
        for label, secs in SPANS:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(secs == self.span)
            b.clicked.connect(lambda _=False, s=secs: self._set("span", s))
            group.addButton(b)
            bar.addWidget(b)
            self.span_buttons[secs] = b
        bar.addSpacing(10)
        bar.addWidget(QLabel("POLL"))
        self.rate = QComboBox()
        self.rate.addItems(list(RATES))
        self.rate.setCurrentText(self.feed.rate)
        self.rate.setToolTip("How often the rover is asked. SLOW leaves the link to Rover Deck while it drives.")
        self.rate.currentTextChanged.connect(lambda r: (setattr(self.feed, "rate", r), self.cfg.__setitem__("rate", r)))
        bar.addWidget(self.rate)
        self.reads = self._toggle("P1 READS", True, "Keep the ToF, thermal, light and radar read in the background "
                                  "({\"T\":152}). Only sensors found off are switched on, and they are switched off again on exit.",
                                  lambda on: setattr(self.feed, "p1_reads", on))
        self.pause = self._toggle("PAUSE", False, "Stop asking the rover (typed commands still go out)",
                                  lambda on: setattr(self.feed, "paused", on))
        for w in (self.reads, self.pause):
            bar.addWidget(w)
        for label, tip, fn in (("SNAPSHOT", "Save every status frame as it is now to a JSON file", self.snapshot),
                               ("CSV", "Save the one-second averages of every channel (up to the last hour)", self.export),
                               ("FIND", "Search this PC's network for the rover when its address has changed "
                                        "(asks first)", self.find_rover),
                               ("CONNECT", "Another rover address, a serial port, or the demo rover", self.connect_to)):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            bar.addWidget(b)
        return bar

    def _use_centre(self) -> None:
        """The compass starts from the centre its last spin fitted (never the demo rover's, and never for it)."""
        kept = centre_from(self.cfg) if self.target.lower() != "demo" else None
        self.feed.compass.centre = kept or MAG_CENTRE
        self.feed.centres.reset(kept)
        self._fits_saved = self.feed.centres.changes

    def _keep_centre(self) -> None:
        """A spin of the real rover just fitted a new centre: keep it for the next start."""
        fits = self.feed.centres.changes
        if fits != self._fits_saved:
            self._fits_saved = fits
            if self.target.lower() != "demo":
                self.cfg["mag_centre"] = list(self.feed.compass.centre)
                self.statusBar().showMessage("Compass centre ({:.1f}, {:.1f}) µT, {}."
                                             .format(*self.feed.compass.centre, self.feed.centres.note), 20000)

    def _link_notes(self, now: float) -> None:
        """Remember the rover's MAC address while it answers (FIND looks for it in the PC's neighbour table), and
        say once that FIND exists when an address has not answered for a while."""
        f = self.feed
        if not is_address(self.target):
            return
        if f.ok:
            self._down_since = None
            mac = (f.frames.get(405) or (0, {}))[1].get("mac")
            if isinstance(mac, str) and mac and mac != self.cfg.get("mac"):
                self.cfg["mac"] = mac
        elif not f.paused:
            if self._down_since is None:
                self._down_since = now
            elif now - self._down_since > NO_LINK_HINT_S and not self._hinted:
                self._hinted = True
                self.statusBar().showMessage(f"{self.target} does not answer. If the rover is on, its address may "
                                             "have changed: FIND searches this PC's network for it.", 30000)

    def _toggle(self, label: str, on: bool, tip: str, fn) -> QPushButton:
        b = QPushButton(label)
        b.setCheckable(True)
        b.setChecked(on)
        b.setToolTip(tip)
        b.toggled.connect(fn)
        return b

    def _set(self, key: str, value) -> None:
        setattr(self, key, value)
        self.cfg[key] = value

    # ---- every tick
    def tick(self) -> None:
        now = time.monotonic()
        t0 = time.perf_counter()
        self._status(now)
        self.tabs.currentWidget().refresh(now)
        took = (time.perf_counter() - t0) * 1000.0
        want = 100 if took < 45 else 200 if took < 120 else 400     # a slow PC redraws less often, never falls behind
        if self.timer.interval() != want:
            self.timer.setInterval(want)

    def _status(self, now: float) -> None:
        f, h = self.feed, self.feed.hist
        if f.ok:
            self.lamp.setText(f'<span style="color:{GOOD};font-size:13pt">●</span> <b>LINK OK</b>')
        elif f.paused:
            self.lamp.setText(f'<span style="color:{WARN};font-size:13pt">●</span> <b>PAUSED</b>')
        else:
            self.lamp.setText(f'<span style="color:{CRIT};font-size:13pt">●</span> <b>NO LINK</b>')
        self._link_notes(now)
        self._keep_centre()

        def item(name: str, ch: str, fmt: str, unit: str, fresh: float = 6.0) -> str:
            v = h.last(ch, now, fresh)
            text = "--" if v is None else fmt.format(v)
            return (f'<span style="color:{INK3}">{name}</span>&nbsp;<span style="font-family:{FONT_MONO};color:{INK}">{text}</span>'
                    f'<span style="color:{INK2}">{unit}</span>')

        d = f.frame(1019, 6.0) or {}
        parts = [f'<span style="color:{INK2}">{f.where}</span>',
                 item("rtt", "rtt", "{:.0f}", " ms", 3.0), item("", "cmd_s", "{:.0f}", " cmd/s", 3.0),
                 item("battery", "v", "{:.2f}", " V"), item("", "ma", "{:.0f}", " mA"),
                 item("loop", "loop_hz", "{:.0f}", "/s"), item("heap", "heap", "{:.1f}", " kB"),
                 item("rover", "rssi_rover", "{:.0f}", " dBm"), item("pc", "rssi_pc", "{:.0f}", " dBm", 8.0)]
        if d:
            parts.append(f'<span style="color:{INK3}">up</span>&nbsp;<span style="font-family:{FONT_MONO}">{hms(d.get("up"))}</span>')
            parts.append(f'<span style="color:{INK3}">build</span>&nbsp;<span style="font-family:{FONT_MONO}">{d.get("build", "?")}</span>')
        if not f.ok and f.err:
            parts.append(f'<span style="color:{CRIT}">{f.err}</span>')
        self.status.setText("&nbsp;&nbsp;&nbsp;".join(parts))

    # ---- buttons
    def snapshot(self) -> None:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        path = OUT_DIR / f"snapshot-{time.strftime('%Y%m%d-%H%M%S')}.json"
        path.write_text(json.dumps(self.feed.snapshot(), indent=1))
        self.statusBar().showMessage(f"Snapshot saved: {path}", 15000)

    def export(self) -> None:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        path = OUT_DIR / f"history-{time.strftime('%Y%m%d-%H%M%S')}.csv"
        n = self.feed.hist.export_csv(path, time.monotonic(), time.time())
        self.statusBar().showMessage(f"{n} seconds of history saved: {path}", 15000)

    def connect_to(self) -> None:
        text, ok = QInputDialog.getText(self, "Connect", "Rover address (192.168.4.1), serial port (COM3), or demo:",
                                        text=self.target)
        if ok and text.strip():
            self.go_to(text.strip())

    def go_to(self, target: str) -> None:
        self.target = target
        factory, where = transport_for(target)
        self.feed.reconfigure(factory, where)
        self._use_centre()
        self._down_since, self._hinted = None, False
        if is_address(target):
            self.cfg["host"] = target

    def find_rover(self) -> None:
        """Search the PC's network for the rover (find_rover.py). The dialog sends nothing until SEARCH is pressed."""
        last = self.target if is_address(self.target) else default_host(self.cfg)
        dlg = FindDialog(self, last, self.cfg.get("mac", ""))
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.chosen:
            if dlg.chosen_mac:
                self.cfg["mac"] = dlg.chosen_mac
            self.go_to(dlg.chosen)
            self.statusBar().showMessage(f"Connected to the rover found at {dlg.chosen}. The address is kept for next time.", 15000)

    def closeEvent(self, ev):
        self.timer.stop()
        self.pc_signal.stop()
        self.feed.close()
        if self.config_path:
            try:
                g = self.geometry()
                self.cfg["geometry"] = [g.x(), g.y(), g.width(), g.height()]
                save_config(self.config_path, self.cfg)
            except OSError:
                pass
        super().closeEvent(ev)

    # ---- pictures of every page, for looking at a change without a rover
    def shots(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        app = QApplication.instance()
        span = self.span
        for i, page in enumerate(self.pages):
            self.tabs.setCurrentIndex(i)
            want = 60.0 if page.name == "FUSION" else span   # (the pretend rover's motion takes 48 s a lap)
            if want != self.span and want in self.span_buttons:
                self.span_buttons[want].click()
            if page.name == "EMOTES":
                page.span_buttons[0].click()              # the last two minutes: the warm-up is short
            if page.name == "CLOUD" and self.cloud_file:
                page.open(self.cloud_file)                # --cloud FILE: that cloud, not the rings'
            elif page.name == "CLOUD":
                page.grab_spin()                          # the pretend rover's rings hold a scan spin of a made-up room
                for _ in range(60):
                    if not page._waiting:
                        break
                    page.refresh(time.monotonic())
                    app.processEvents()
                    time.sleep(0.05)
            for _ in range(8 if page.name == "EMOTES" else 3):       # (the eyes' frames take a moment to work out)
                page.refresh(time.monotonic())
                app.processEvents()
                time.sleep(0.25 if page.name == "EMOTES" else 0.05)
            self._status(time.monotonic())
            app.processEvents()
            path = folder / f"{page.name.lower()}.png"
            self.grab().save(str(path))
            hint = page.minimumSizeHint()
            print(path, f"window {self.width()}x{self.height()}, page needs {hint.width()}x{hint.height()}")
        self.close()
        app.quit()


def find_main(named: str, cfg: dict) -> int:
    """--find: search, print, and keep the address when exactly one rover answered."""
    import find_rover
    found = find_rover.main(named, default_host(cfg), cfg.get("mac", ""))
    if found is None:
        return 2
    if len(found) == 1:
        cfg["host"] = found[0]["ip"]
        if found[0]["mac"]:
            cfg["mac"] = found[0]["mac"]
        try:
            save_config(CONFIG_PATH, cfg)
            print(f"kept as the console's address ({CONFIG_PATH})")
        except OSError as e:
            print(f"could not keep the address: {e}")
    return 0 if found else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Rover Console: telemetry, sensor check and diagnostics for the WAVE ROVER.")
    ap.add_argument("--host", help="the rover's address (default: the one ota.py last used, else 192.168.4.1)")
    ap.add_argument("--serial", metavar="PORT", help="USB serial port instead of Wi-Fi, e.g. COM3")
    ap.add_argument("--demo", action="store_true", help="a pretend rover, no hardware")
    ap.add_argument("--find", nargs="?", const="", metavar="NETWORK",
                    help="search this PC's network for the rover (one status read per address), print it and quit; "
                         "NETWORK (192.168.4.0) names the one to search when the PC is on several")
    ap.add_argument("--cloud", metavar="FILE", type=Path,
                    help="open on the CLOUD page with this cloud or recording (.ply, .json, .jsonl), "
                         "e.g. a spin saved by local/tof_spin.py in out/tof_cloud/")
    ap.add_argument("--shot", metavar="FOLDER", help="save a PNG of every page there and quit")
    ap.add_argument("--warm", type=float, default=12.0, help="with --shot: seconds of readings to gather first")
    ap.add_argument("--size", default="1600x900", help="with --shot: the window's size")
    args = ap.parse_args()
    cfg = dict(DEFAULTS, span=10.0) if args.shot else load_config(CONFIG_PATH)
    if args.find is not None:
        return find_main(args.find, cfg)
    target = "demo" if args.demo else args.serial or args.host or default_host(cfg)
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(QSS)
    win = Window(target, cfg, None if args.shot else CONFIG_PATH)
    win.cloud_file = args.cloud.resolve() if args.cloud else None
    if win.cloud_file and not args.shot:
        for i, page in enumerate(win.pages):
            if page.name == "CLOUD":
                win.tabs.setCurrentIndex(i)
                page.open(win.cloud_file)
    if args.shot:
        w, _, h = args.size.partition("x")
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        win.resize(int(w), int(h))
        win.show()
        QTimer.singleShot(int(args.warm * 1000), lambda: win.shots(Path(args.shot)))
    else:
        g = cfg.get("geometry")
        if isinstance(g, list) and len(g) == 4:
            win.setGeometry(*g)
        else:
            win.resize(1600, 900)
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
