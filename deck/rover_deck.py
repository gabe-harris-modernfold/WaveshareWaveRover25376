"""Rover Deck: full-screen Steam Deck controller for the WAVE ROVER.

Spec: docs/project/deck-app-spec.md. Squeeze LT or RT to go (harder is faster), point the way with the left stick (or steer
with the right), let go or press B to stop, View (Back) for settings, hold Start to quit. Y steps through the pages: dash, DATA, SCOPE, RECORDINGS.

  python deck/rover_deck.py                 # fullscreen, uses ~/.config/wave-rover/deck.json
  python deck/rover_deck.py --windowed      # window on a PC
  python deck/rover_deck.py --demo          # fake rover and fake pad, no hardware
  python deck/rover_deck.py --demo --shot out.png --scenario scope      # render one frame headless (settings, data, rec, ...)
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Callable, Optional

from _paths import ROOT  # core/ and local/ on the import path
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

from gamepad_map import (CURVE_K, FLOOR_CHOICES, LAYOUTS, OD_ACCEL, SPIN_DPS_PER_RADS, SPIN_FLOORS,  # noqa: E402
                         TRIGGER_ON, Overdrive, Smoother, floor_from_hold, layout_from_sdl, point_and_squeeze,
                         spin_target_dps, trigger01)
from engine_sound import GAIN as ENGINE_GAIN, VOLUMES, make_engine  # noqa: E402
from sensor_log import LONG_S, SLOW_FRESH_S, SensorLog  # noqa: E402
from session_log import SessionLog  # noqa: E402
import perception as pc  # noqa: E402
import person_track as pt  # noqa: E402
import recorder  # noqa: E402
import track_spin as ts  # noqa: E402
from wave_rover.kinematics import twist_to_wheels  # noqa: E402,F401  (the tests reach it as rover_deck.twist_to_wheels)
from wave_rover import SerialTransport  # noqa: E402
from wave_rover import commands as c  # noqa: E402
from demo import DemoPad, DemoTransport  # noqa: E402
from link import (DATA_IMU_POLL_S, DATA_POLL_S, IMU_POLL_S, POLL_S, SCOPE_IMU_POLL_S, SCOPE_POLL_S, VHIST_S,  # noqa: E402
                  Link, wifi_transport)
from page_dash import NO_BATT_V, VG_MIN_SPAN, VG_MIN_T, DashPage, vgraph_view  # noqa: E402,F401
from page_data import DataPage  # noqa: E402
from page_rec import REC_SKIP_S, RecPage  # noqa: E402
from page_scope import ScopePage  # noqa: E402
from page_settings import SettingsPage  # noqa: E402
from theme import (BAD, BG, BIG_RECT, BOOST_RECT, CANCEL_RECT, CHIP, CONTACT_RECT, CYCLE_FIELDS, DATA_RECT,  # noqa: E402,F401
                   FACE_FILES, FIELD_RECTS, H, ROW_DY, ROW_Y0, SAVE_RECT, TOF_RECT, W, WARN_OK_RECT, YEL)
from widgets import Widgets  # noqa: E402
from wifi_signal import DeckSignal, DemoSignal  # noqa: E402
try:
    import heat_flow  # noqa: E402  the thermal card's in-between frames; needs numpy
except ImportError:
    heat_flow = None

CONFIG_PATH = Path.home() / ".config" / "wave-rover" / "deck.json"
DEFAULTS = {"host": "192.168.4.1", "serial_port": "", "linear": 0.30, "angular": 9.0,
            "layout": "linux" if sys.platform.startswith("linux") else "windows", "ack_warning": False,
            "power": "cells", "floor": "auto", "engine": "loud", "engine_fx": True}
RADAR_RETRY_S = 6.0          # a radar mode change is asked for at most this often
RADAR_SETTLE_S = 2.0         # ... and the change back, after the page closes, waits this long after the last one
PAGES = ("main", "data", "scope", "rec")   # Y (or the header button) steps through these; driving carries on in all four
SENSE_PAGES = ("scope", "rec")      # the P1 sensors are read in the background while one of these is up (and while recording)
# The charger jack and the cells feed the same rail, so `v` cannot tell them apart (12.38 V steady from the
# 12.6 V charger with no cells, bench 2026-12-18). The user says which in Settings: "cells" or "adapter".
POWER_CHOICES = ("cells", "adapter")
# One way to drive (unified 2026-12-18; there used to be a two-stick RB mode and a one-hand mode): either trigger is the
# deadman and the throttle, the left stick points the way, and the right stick, pushed sideways, steers instead.
STEER_DZ = 0.3               # the right stick takes over the turn once pushed this far sideways
DPAD = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}
BUTTONS = ("a", "b", "x", "y", "lb", "rb", "back", "start") + tuple(DPAD)
N_FIELDS = 9                 # settings: 4 address octets, max speed, max turn rate, connection, power, floor
VALVE_VID = 0x28DE           # Valve: the Deck's built-in controller is a USB serial device too
BOOST_K = 1.7                   # BOOST: top speed x1.7 (0.30 -> 0.51 m/s at the default; x1.5 felt a little weak, 2026-12-18)
FACES = ("auto",) + c.EYES_EMOTES   # D-pad left and right step through these: "auto" lets the rover pick its own emote
TRACK_STATUS = {ts.WAIT: "TRACK ON", ts.TURN: "TRACK: TURN", ts.LOOK: "TRACK: LOOK", ts.CREEP: "TRACK: MOVE"}


# ---------------------------------------------------------------- config
def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_PATH.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2))
    except OSError:
        pass


def make_factory(cfg: dict) -> Callable[[], object]:
    """USB serial when a port is set, otherwise HTTP to the rover's address."""
    port, host = cfg.get("serial_port", ""), cfg["host"]
    if port:
        return lambda: SerialTransport(port)
    return lambda: wifi_transport(host)


def serial_ports() -> list:
    try:
        from serial.tools import list_ports
        # USB adapters only (the rover's CP2102N), skipping the Deck's built-in controller, which
        # shows up as /dev/ttyACM0, and the motherboard's /dev/ttyS* ports, which have no USB id.
        return sorted(p.device for p in list_ports.comports() if p.vid is not None and p.vid != VALVE_VID)
    except Exception:  # noqa: BLE001  pyserial missing: Wi-Fi only
        return []

# ---------------------------------------------------------------- pads
def sdl_layout(index: int) -> Optional[dict]:
    """The pad's layout from SDL's game-controller database, or None if SDL doesn't know the pad."""
    try:
        from pygame._sdl2 import controller
        controller.init()
        if controller.is_controller(index):
            return layout_from_sdl(controller.Controller(index).get_mapping())
    except Exception:  # noqa: BLE001  old pygame or no mapping: fall back to the fixed tables
        pass
    return None


class RealPad:
    def __init__(self, js, layout: str, index: int = 0):
        m = sdl_layout(index)
        self.js, self.name = js, js.get_name()
        self.m = m or LAYOUTS[layout]
        self.source = "SDL mapping" if m else f"{layout} table"

    def axis(self, k: str) -> float:
        try:
            raw = self.js.get_axis(self.m[k])
        except Exception:  # noqa: BLE001
            return 0.0
        return trigger01(raw) if k in ("lt", "rt") else raw

    def button(self, k: str) -> bool:
        try:
            return bool(self.js.get_button(self.m[k]))
        except Exception:  # noqa: BLE001
            return False

# ---------------------------------------------------------------- app
class App(Widgets, DashPage, DataPage, ScopePage, RecPage, SettingsPage):
    def __init__(self, pg, screen, cfg: dict, link: Link, pad, demo: bool):
        self.pg, self.screen, self.cfg, self.link, self.pad, self.demo = pg, screen, cfg, link, pad, demo
        self.mode = "main" if cfg.get("ack_warning") else "warning"
        self.estop = False
        self.focused = True
        self.lights = False
        self.emote = 0                # index into FACES: 0 is AUTO, what the rover does at power-on
        self.emote_sent = False       # the choice has reached the rover on this link
        self.running = True
        self.start_down: Optional[float] = None
        self.drive = (0.0, 0.0)       # what is sent: eased toward target by the smoother
        self.target = (0.0, 0.0)      # what the trigger and stick ask for this frame
        self.smooth = Smoother()
        self.od = Overdrive()         # the trigger's last 15 %, after 4 s straight (2026-12-18)
        self.boost = False            # BOOST button: top speed x BOOST_K. Off at every start, never saved
        self.sound = None             # the engine sound (engine_sound.EngineProcess), or None: silent
        self.bee_at = (366, 50)       # where the header bee was last drawn: a tap on it turns the muscle-car sound off and on
        self.gyro_spin = True         # spins on the spot are held on the gyro's gz (2026-12-18)
        self.auto_floor = "carpet"    # Auto floor: carpet until spins show otherwise
        self.holds_seen = 0
        self.curve_dps = 0.0
        link.spin.g = dict(SPIN_FLOORS[self.floor()])
        mc = cfg.get("mag_centre")
        if isinstance(mc, list) and len(mc) == 2 and all(isinstance(x, (int, float)) for x in mc):
            link.compass.centre = (float(mc[0]), float(mc[1]))   # the last calibration from a spin
        self.fits_saved = 0
        self.vg_view: Optional[tuple] = None   # the voltage graph's (seconds, low V, high V), eased frame to frame
        self.data_views: dict = {}    # DATA page: each 2 s graph's (low, high), eased frame to frame
        self.long_cache: dict = {}    # DATA page: each 10 min graph, drawn once a second
        self.radar_home: Optional[int] = None   # SCOPE page: the radar's mode when the page opened (0 presence, 1 range)
        self.radar_switched = False   # ... and whether the Deck changed it, so it is put back afterwards
        self.radar_asked = 0.0
        self.heat_view: Optional[tuple] = None  # thermal camera: its (cold, hot) scale, eased frame to frame
        self.heat_img: tuple = (None, None)     # ... the smooth picture of the newest frame (without numpy)
        self.heat_flow = heat_flow.HeatFlow() if heat_flow else None   # ... and the frames in between readings
        self.tracker = pt.Tracker()             # the person, followed over time from the radar, thermal and ToF
        self.tof_big = False          # SCOPE page: the ToF DEPTH card opened out over the page (a tap on it)
        self.tof_steady = pc.Steady()   # ... the ToF frames steadied and eased, so the views do not flash
        self.depth_px: Optional[tuple] = None   # ToF DEPTH card: (the 64 greys as drawn, when), eased frame to frame
        self.depth_img: tuple = (None, None)    # ... and the smooth picture of them
        self.glides: dict = {}        # ... and other drawn values on their way to what was read (glide())
        self.fades: dict = {}         # ... and ones that also fade in and out (appear())
        self.plan_goal = pc.PLAN_FAR_M   # the top-down plan: how far ahead it should show, metres ...
        self.plan_m: Optional[float] = None   # ... and how far it shows now, eased toward that
        self.scan: Optional[pc.Scan] = None   # SCOPE page: the last scan spin's all-round map, until the rover drives off
        self.scanning = False         # ... a scan spin is turning the rover now (A held)
        self.scan_from = 0.0          # ... the link's added-up turn when it began
        self.scan_stamp = None        # ... the last ToF frame it took in
        self.tof_two: tuple = (None, None, None)   # zones_of: when the newest ToF frame came, it, and the one before
        self.scan_moved = 0.0         # ... how far the rover has been driven since, metres (from what was asked of it)
        self.scan_at: Optional[float] = None
        self.tspin = ts.TrackSpin()   # SCOPE page: the tracking spin (a tap on the CONTACT card): it finds a person and
                                      # ... puts the rover where it measures them best, one burst every 30 s
        self.store = recorder.Store(None if demo else recorder.REC_DIR)   # RECORDINGS page: the Deck's own recordings
        self.rec = recorder.Recorder(self.store)   # ... the one being made (RB, or the page's RECORD key)
        self.rec_path: Optional[Path] = None    # ... the one picked in the list (None: LIVE VIEW)
        self.rec_top = 0              # ... the list's first row on the screen
        self.playing = False          # ... the picked recording is playing
        self.play_pos = 0.0           # ... and how far in it is, seconds
        self.play_at = time.monotonic()
        self.rec_del: tuple = (None, 0.0)       # ... DELETE tapped once: (which recording, when)
        self.rec_after_delete: Optional[int] = None   # ... the row to pick once the list is back without the deleted one
        self.rec_listed = 0           # ... the store's list count last seen
        self.rec_live: list = []      # ... LIVE VIEW: the last three ToF frames (stamp, frame), for the range readout
        self.rec_heat: Optional[tuple] = None   # ... LIVE VIEW: the thermal scale, eased
        self.rec_pics: dict = {}      # ... the two pictures as last made
        self.rec_tof: tuple = (None, [], None)  # ... and the ToF frame as last sorted (key, greys, nearest)
        self.spun = False             # the last frame was a gyro-held spin
        self.spin_dps = 0.0
        self.clock = time.monotonic   # tests swap in a fake clock
        self.status = "NO CONTROLLER"
        self.fonts: dict = {}
        self.glyphs: tuple = ({}, {})  # rendered text, two generations of it (Widgets.text)
        self.signal = None            # the Deck's own Wi-Fi signal reader (wifi_signal.DeckSignal), when main() made one
        self.canvas = screen          # the real screen: the pieces that never change are kept as copies of it ...
        self.stills: dict = {}        # ... here (Widgets.still)
        self.edit = self._edit_from_cfg()
        self.field = 0
        self.need_release = True     # the trigger must be seen released once before it can drive
        self.tape: dict = {}         # caution-tape surfaces by size
        self.face = next((f for f in FACE_FILES if os.path.exists(f)), None)
        self.face_k: Optional[float] = None

    # ---- helpers
    @property
    def btn_names(self) -> dict:
        m = getattr(self.pad, "m", None) or LAYOUTS[self.cfg["layout"]]
        return {i: n for n, i in m.items() if n in BUTTONS}

    def linear(self) -> float:
        """Top speed now, m/s: the setting, times BOOST_K while BOOST is on."""
        return self.cfg["linear"] * (BOOST_K if self.boost else 1.0)

    def floor(self) -> str:
        """The floor whose tuned gains are in use: the setting, or with Auto the floor the spins have shown."""
        f = self.cfg.get("floor", "auto")
        if f == "auto":
            return self.auto_floor
        return f if f in SPIN_FLOORS else "carpet"

    def watch_floor(self) -> None:
        """Auto floor: each finished spin leaves a hold-power estimate; 2 of the last 3 agreeing switch the gains."""
        holds = self.link.spin.holds
        if len(holds) == self.holds_seen:
            return
        self.holds_seen = len(holds)
        votes = [floor_from_hold(h) for h in holds[-3:]]
        for f in ("carpet", "laminate"):
            if votes.count(f) >= 2 and f != self.auto_floor:
                self.auto_floor = f
                if self.cfg.get("floor", "auto") == "auto":
                    self.link.spin.g = dict(SPIN_FLOORS[f])

    def watch_compass(self) -> None:
        """Keep the compass's latest calibration (taken during a spin) for the next start. Never from the demo."""
        fits = self.link.compass.fits
        if fits != self.fits_saved:
            self.fits_saved = fits
            if not self.demo:
                self.cfg["mag_centre"] = list(self.link.compass.centre)
                save_config(self.cfg)

    def signals(self, now: Optional[float] = None) -> tuple:
        """(the Deck's Wi-Fi signal, the rover's), dBm; each None when it has not been read lately. Both come out of
        the sensor log: the Deck's from wifi_signal.py, the rover's from the link's T:405 poll."""
        now = time.monotonic() if now is None else now
        out = []
        for ch in ("rssi_deck", "rssi_rover"):
            last = self.link.log.last(ch)
            out.append(last[1] if last and now - last[0] < SLOW_FRESH_S else None)
        return tuple(out)

    def weakest_signal(self) -> tuple:
        """("DECK" or "ROVER", dBm) for the weaker Wi-Fi hop, the one that decides how far the rover can go; (None,
        None) with no reading, and on a USB link, where Wi-Fi carries nothing."""
        if self.cfg.get("serial_port") and not self.demo:
            return None, None
        known = [(dbm, name) for dbm, name in zip(self.signals(), ("DECK", "ROVER")) if dbm is not None]
        if not known:
            return None, None
        dbm, name = min(known)
        return name, dbm

    def still(self) -> bool:
        return self.drive == (0.0, 0.0) and self.link.wheels == (0.0, 0.0) and not self.link.spin.active

    def watch_radar(self) -> None:
        """SCOPE page: the radar in speed-and-range mode while the page is up, and back as it was afterwards.
        A mode change makes the board stop the motors and go deaf for 1.5 s (c4001.h), so one is only ever asked
        for while the rover stands still; until then the page shows the radar in the mode it is in."""
        now = time.monotonic()
        if self.mode == "scope":
            rad = self.link.senses.get("rad", now)
            if rad is None or "mode" not in rad:
                return
            if self.radar_home is None:
                self.radar_home = rad["mode"]
            if (rad["mode"] != 1 or not rad.get("run", 1)) and self.still() and now - self.radar_asked >= RADAR_RETRY_S:
                self.radar_asked, self.radar_switched = now, True
                self.link.send_once(c.c4001_read(mode=1))
        elif self.radar_home is not None and self.mode in PAGES:
            if not (self.radar_switched and self.radar_home == 0):
                self.radar_home, self.radar_switched = None, False
            elif self.still() and now - self.radar_asked >= RADAR_SETTLE_S:     # put it back to presence mode
                self.link.send_once(c.c4001_read(mode=0))
                self.radar_home, self.radar_switched, self.radar_asked = None, False, now

    def final_commands(self) -> tuple:
        """Sent as the app quits: the radar back to presence mode if the Deck took it out of it."""
        return (c.c4001_read(mode=0),) if (self.radar_switched and self.radar_home == 0) else ()

    def _edit_from_cfg(self) -> dict:
        try:
            octets = [max(0, min(255, int(p))) for p in self.cfg["host"].split(".")]
            octets = (octets + [0, 0, 0, 0])[:4]
        except ValueError:
            octets = [192, 168, 4, 1]
        port = self.cfg.get("serial_port", "")
        ports = [""] + serial_ports()
        if port and port not in ports:
            ports.append(port)
        return {"ip": octets, "linear": self.cfg["linear"], "angular": self.cfg["angular"], "port": port, "ports": ports,
                "power": self.cfg.get("power", "cells"), "floor": self.cfg.get("floor", "auto")}

    def open_settings(self) -> None:
        self.edit, self.field, self.mode = self._edit_from_cfg(), 0, "settings"
        self.link.set_drive(0.0, 0.0)

    def apply_settings(self) -> None:
        self.cfg["host"] = ".".join(str(o) for o in self.edit["ip"])
        self.cfg["linear"], self.cfg["angular"] = round(self.edit["linear"], 2), round(self.edit["angular"], 1)
        self.cfg["serial_port"] = self.edit["port"]
        self.cfg["power"] = self.edit["power"]
        self.cfg["floor"] = self.edit["floor"]
        self.link.spin.g = dict(SPIN_FLOORS[self.floor()])
        self.need_release = True
        save_config(self.cfg)
        if not self.demo:
            self.link.reconfigure(make_factory(self.cfg))
        self.mode = "main"

    # ---- input
    def handle(self, e) -> None:
        pg = self.pg
        if e.type == pg.QUIT:
            self.running = False
        elif e.type == getattr(pg, "WINDOWFOCUSLOST", -1):
            self.focused = False
            self.link.set_drive(0.0, 0.0)
        elif e.type == getattr(pg, "WINDOWFOCUSGAINED", -1):
            self.focused = True
        elif e.type == pg.JOYBUTTONDOWN:
            name = self.btn_names.get(e.button, "")
            if name in DPAD:
                self.on_hat(*DPAD[name])     # the Deck's D-pad is four buttons, not a hat
            else:
                self.on_button(name)
        elif e.type == pg.JOYBUTTONUP:
            if self.btn_names.get(e.button) == "start":
                self.start_down = None
        elif e.type == pg.JOYHATMOTION:
            self.on_hat(*e.value)
        elif e.type == getattr(pg, "FINGERDOWN", -1):
            self.tap(e.x * W, e.y * H)        # SDL gives finger positions as 0..1 of the window
        elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1 and not getattr(e, "touch", False):
            self.tap(*e.pos)                   # a real mouse on a PC; the Deck's touch copies are skipped
        elif e.type == pg.KEYDOWN:   # development fallbacks for a PC without a pad
            keys = {pg.K_RETURN: "a", pg.K_ESCAPE: "b", pg.K_x: "x", pg.K_y: "y", pg.K_TAB: "back"}
            hats = {pg.K_LEFT: (-1, 0), pg.K_RIGHT: (1, 0), pg.K_UP: (0, 1), pg.K_DOWN: (0, -1)}
            if e.key in keys:
                self.on_button(keys[e.key])
            elif e.key in hats:
                self.on_hat(*hats[e.key])

    def on_button(self, name: str) -> None:
        if self.mode == "warning":
            if name == "a":
                self.cfg["ack_warning"] = True
                save_config(self.cfg)
                self.mode = "main"
        elif self.mode == "settings":
            if name == "a":
                self.apply_settings()
            elif name == "b":
                self.mode = "main"
            elif name in ("lb", "rb"):
                self.change(10 if name == "rb" else -10)
        elif name == "b":
            self.estop = True
            self.scanning = False     # B ends a scan spin for good: A has to be pressed again
            self.tspin.stop("STOPPED: B")   # ... and switches the tracking spin off: the card has to be tapped again
            self.smooth.reset()
            self.drive = (0.0, 0.0)
            self.link.set_drive(0.0, 0.0, hard=True)
        elif name == "x":
            self.lights = not self.lights
            v = 255 if self.lights else 0
            self.link.send_once(c.io_pwm(v, v))
        elif name == "a" and self.mode == "scope":
            self.start_scan()         # the scan spin: it turns only while A stays held (update)
        elif name == "a" and self.mode == "rec":
            self.rec_play()           # RECORDINGS page: play and pause the picked recording
        elif name == "rb":
            self.rec_toggle()         # a recording on and off, on every driving page (it only writes to the Deck)
        elif name == "y":             # dash -> DATA -> SCOPE -> RECORDINGS -> dash (driving carries on in all four)
            self.mode = PAGES[(PAGES.index(self.mode) + 1) % len(PAGES)]
            if self.mode == "rec":
                self.rec_open()
        elif name == "engine":        # a tap on the D-pad row: the next volume, round
            self.step_engine(1, wrap=True)
        elif name == "face":          # a tap on the face row: the next emote, round
            self.step_face(1)
        elif name == "back":
            self.open_settings()
        elif name == "start":
            self.start_down = time.monotonic()

    def on_hat(self, x: int, y: int) -> None:
        if self.mode == "rec":                 # RECORDINGS page: the D-pad works the list and the playback
            if y:
                self.rec_step(-y)
            if x:
                self.rec_seek(self.play_pos + x * REC_SKIP_S)
            return
        if self.mode in PAGES:
            if y:
                self.step_engine(y)            # D-pad up and down: engine sound volume
            if x:
                self.step_face(x)              # D-pad left and right: the rover's face (JD eyes emote)
            return
        if self.mode != "settings":
            return
        if x:
            self.field = (self.field + x) % N_FIELDS
        if y:
            self.change(y)

    def change(self, step: int) -> None:
        f = self.field
        if f < 4:
            self.edit["ip"][f] = (self.edit["ip"][f] + step) % 256
        elif f == 4:
            self.edit["linear"] = max(0.05, min(0.6, self.edit["linear"] + 0.05 * (1 if step > 0 else -1)))
        elif f == 5:
            # spins on the floor scrub all four tyres sideways and need far more power than driving straight: 2.5 rad/s
            # (18 % PWM) spun the wheels in the air but not the rover on the floor, and 6.0 (44 %) was weak on thin carpet
            # (2026-12-18); 12.0 (88 %) was too much, 9.0 (66 %) is the default. 13.5 rad/s is 0.84 m/s per wheel, full PWM.
            self.edit["angular"] = max(0.5, min(13.5, self.edit["angular"] + 0.5 * (1 if step > 0 else -1)))
        elif f == 8:   # floor: picks the spin gains tuned for it
            i = FLOOR_CHOICES.index(self.edit["floor"]) if self.edit["floor"] in FLOOR_CHOICES else 0
            self.edit["floor"] = FLOOR_CHOICES[(i + 1) % len(FLOOR_CHOICES)]
        elif f == 7:   # power: cells or charger only
            i = POWER_CHOICES.index(self.edit["power"]) if self.edit["power"] in POWER_CHOICES else 0
            self.edit["power"] = POWER_CHOICES[(i + 1) % len(POWER_CHOICES)]
        else:   # 6, connection: Wi-Fi, then each USB serial port found
            ports = self.edit["ports"]
            i = ports.index(self.edit["port"]) if self.edit["port"] in ports else 0
            self.edit["port"] = ports[(i + (1 if step > 0 else -1)) % len(ports)]

    # ---- touch
    def control_rows(self) -> list:
        """Rows of the controls panel: (key, what it does, enabled, button a tap presses or "")."""
        return [("LT/RT", "Go", True, ""), ("L stick", "Point", True, ""),
                ("R stick", "Steer", True, ""), ("Let go", "STOP", True, ""), ("B", "STOP", True, "b"),
                ("X", "Lights " + ("ON" if self.lights else "off"), True, "x"), ("Y", "Data", True, "y"),
                ("D-pad U/D", "Engine " + self.cfg.get("engine", "loud").upper(), True, "engine"),
                ("D-pad L/R", "Face AUTO" if self.emote == 0 else FACES[self.emote].upper(), True, "face"), ("View", "Settings", True, "back"),
                ("Start", "Quit (hold)", True, "")]

    def targets(self) -> list:
        """What a tap can reach on the current screen: ((x, y, w, h), action(dx, w))."""
        if self.mode == "warning":
            return [(WARN_OK_RECT, lambda dx, w: self.on_button("a"))]
        if self.mode == "settings":
            out = [(r, (lambda i: lambda dx, w: self.tap_field(i, dx, w))(i)) for i, r in enumerate(FIELD_RECTS)]
            return out + [(SAVE_RECT, lambda dx, w: self.on_button("a")), (CANCEL_RECT, lambda dx, w: self.on_button("b"))]
        bx, by = self.bee_at
        data = [(DATA_RECT, lambda dx, w: self.on_button("y")), (BOOST_RECT, lambda dx, w: self.toggle_boost()),
                ((bx - 50, 4, 120, 84), lambda dx, w: self.toggle_fx())]
        if self.mode == "scope":      # the ToF DEPTH card opens out over the page, and closes again
            if self.tof_big:
                return data + [(BIG_RECT, lambda dx, w: self.toggle_tof())]
            return data + [(TOF_RECT, lambda dx, w: self.toggle_tof()), (CONTACT_RECT, lambda dx, w: self.toggle_track())]
        if self.mode == "rec":
            return data + self.rec_targets()
        if self.mode != "main":
            return data
        return data + [((900, ROW_Y0 + i * ROW_DY, 320, 40), (lambda b: lambda dx, w: self.on_button(b))(b))
                       for i, (_, _, on, b) in enumerate(self.control_rows()) if on and b]

    def start_scan(self) -> None:
        """A pressed on the SCOPE page: begin a scan spin. The rover turns on the spot, slowly, one full turn, while the
        ToF maps what is round it (perception.Scan). It is the one move the app makes for the driver, so it is held on
        a button like every other: it turns only while A stays down, and letting go, B, a trigger, a lost link, a
        lost controller, another page or another window each end it, and none of them starts it again."""
        if self.pad and self.link.ok and self.focused and not self.estop and not self.held():
            self.scan, self.scanning = pc.Scan(), True
            self.scan_from, self.scan_stamp, self.scan_moved, self.scan_at = self.link.turned, None, 0.0, None

    def scan_step(self) -> None:
        """One frame of a scan spin: take in a new ToF frame at the bearing it was taken, and stop after a full turn."""
        link = self.link
        turned = link.turned - self.scan_from                 # + = counter-clockwise, as the gyro counts
        self.scan.turned = abs(turned)
        hit = link.senses.last.get("tof")
        if hit and hit[0] != self.scan_stamp and time.monotonic() - hit[0] < 0.5:
            self.scan_stamp = hit[0]
            self.scan.add(self.zones_of(hit[1], hit[0]), -(turned - (link.gz or 0.0) * pc.SCAN_LAG_S))
        if abs(turned) >= pc.SCAN_TURN:
            self.scanning = False                             # all the way round: done (A has to be pressed again)

    def zones_of(self, tof, at: Optional[float] = None) -> Optional[list]:
        """A ToF reading turned the way the sensor sits and sorted into floor, walls, drops and the rover itself.
        `at` is when it came: given that, a floor zone that reads nothing is a drop only if it read nothing in the
        frame before too (no older than TOF_TWICE_S), since one missed reading is noise. The first frame has none
        before it and is taken as it is."""
        d = pc.orient(tof.get("d"), str(self.cfg.get("tof_flip", pc.TOF_FLIP))) if tof else None
        before = None
        if d is not None and at is not None:
            was_at, was, _ = self.tof_two
            if at != was_at:
                near = was_at is not None and 0.0 <= at - was_at <= pc.TOF_TWICE_S
                self.tof_two = (at, d, was if near else None)
            before = self.tof_two[2]
        return pc.tof_zones(d, self.tof_height(), self.tof_own(), self.tof_pitch(), self.tof_sure(), before)

    def toggle_track(self) -> None:
        """A tap on the CONTACT card: the tracking spin on or off (track_spin.py). On, the rover moves by itself: every
        30 s it turns to put a person on its nose (or a step round to look for one), then creeps to the range it
        measures best at. It is the one thing a tap can set moving, so everything else switches it off for good: B,
        NO LINK, a lost controller, another page, settings, another window. A trigger (or a scan spin) takes the rover
        over at once and only pauses it: the 30 s start again when the driver lets go. The first burst comes ARM_S
        after the tap."""
        if self.tspin.on:
            self.tspin.stop()
        elif self.pad and self.link.ok and self.focused and not self.estop and self.mode == "scope":
            self.tspin.start(time.monotonic())

    def track_look(self) -> "ts.Look":
        """What the tracking spin is told this frame: the tracker's report, the turn the gyro has added up, and what
        a ToF frame no older than TOF_FRESH_S shows in the rover's path and in the middle of its view."""
        now = time.monotonic()
        link, sn = self.link, self.link.senses
        tof, amg, rad = (sn.get(k, now) for k in ("tof", "amg", "rad"))
        t = pc.orient(amg.get("t"), str(self.cfg.get("amg_flip", pc.AMG_FLIP))) if amg else None
        d = pc.orient(tof.get("d"), str(self.cfg.get("tof_flip", pc.TOF_FLIP))) if tof else None
        fix = self.track(d, t, rad, now)
        hit = sn.last.get("tof")
        zones = self.zones_of(hit[1], hit[0]) if (hit and now - hit[0] < ts.TOF_FRESH_S) else None
        mid = [r for r in (pc.tof_ranges(zones) or [])[2:6] if r is not None]   # the 4 middle columns: ±15 degrees
        gyro = link.gz is not None and now - link.gz_at < 1.0
        return ts.Look(now, link.turned, gyro, fix, zones is not None, pc.tof_ahead(zones), min(mid) if mid else None)

    def toggle_tof(self) -> None:
        """The ToF DEPTH card, big or small. It only changes what is drawn: driving carries on either way."""
        self.tof_big = not self.tof_big

    def step_engine(self, step: int, wrap: bool = False) -> None:
        """Engine sound volume: off, low, med, loud. Saved for the next start."""
        lvl = self.cfg.get("engine", "loud")
        i = VOLUMES.index(lvl) if lvl in VOLUMES else len(VOLUMES) - 1
        i = (i + step) % len(VOLUMES) if wrap else max(0, min(len(VOLUMES) - 1, i + step))
        if VOLUMES[i] != lvl:
            self.cfg["engine"] = VOLUMES[i]
            save_config(self.cfg)

    def step_face(self, step: int) -> None:
        """The rover's face, on the JD eyes: AUTO (the rover picks its own emote from what it is doing, as it does at
        power-on), then each of the 22 emotes held by hand, round and round. Not saved: the Deck starts on AUTO."""
        self.emote = (self.emote + step) % len(FACES)
        self.send_face()

    def send_face(self) -> None:
        cmd = c.eyes_engine(auto=True) if self.emote == 0 else c.eyes_engine(emote=self.emote, auto=False)
        self.link.send_once(cmd)
        self.emote_sent = bool(self.link.ok)

    def toggle_fx(self) -> None:
        """The bee: the whole muscle-car sound (the V8, its bangs, pops, limiter, blow-off, whine and the tyre sounds)
        off and on. Off it is silent at once; on again the engine cranks and catches. The D-pad volume is kept. Saved.
        (First version left the V8 itself running, which still sounded like the muscle car: user, 2026-12-18.)"""
        self.cfg["engine_fx"] = not self.cfg.get("engine_fx", True)
        save_config(self.cfg)

    def feed_engine(self) -> None:
        """The engine sound follows the trigger, the speed and turn sent, BOOST and OVERDRIVE. It runs while the link is up
        and the app is in front; it stalls when the link is lost."""
        if not self.sound:
            return
        lvl = self.cfg.get("engine", "loud")
        fx = bool(self.cfg.get("engine_fx", True))     # the bee: off silences the whole sound, whatever the volume
        vfull = max(0.01, self.cfg["linear"] * BOOST_K)
        try:
            self.sound.set(on=bool(self.link.ok) and self.focused and self.mode != "warning" and lvl != "off" and fx,
                           rev=self.throttle() if self.focused else 0.0, drive=abs(self.drive[0]) / vfull,
                           spin=abs(self.drive[1]) / max(0.1, self.cfg["angular"]), boost=self.boost, od=self.od.on,
                           gain=ENGINE_GAIN.get(lvl, 1.0) if fx else 0.0, fx=fx)
            self.sound.pump()
        except Exception:  # noqa: BLE001  (a sound fault must never stop the driving: go silent)
            self.sound = None

    def toggle_boost(self) -> None:
        """More top speed for the trigger. It changes no speed by itself: the rover moves only while a trigger is held,
        and the smoother eases to the new speed."""
        self.boost = not self.boost

    def tap(self, x: float, y: float) -> bool:
        for (rx, ry, rw, rh), act in self.targets():
            if rx <= x < rx + rw and ry <= y < ry + rh:
                act(x - rx, rw)
                return True
        return False

    def tap_field(self, i: int, dx: float, w: int) -> None:
        """Left third of a field: down. Right third: up. Middle: select it (and step a choice field)."""
        self.field = i
        if dx < w / 3:
            self.change(-1)
        elif dx > 2 * w / 3 or i in CYCLE_FIELDS:
            self.change(1)

    # ---- one frame of logic
    def throttle(self) -> float:
        """Either trigger, 0..1: whichever is squeezed harder."""
        if not self.pad:
            return 0.0
        return max(self.pad.axis("lt"), self.pad.axis("rt"))

    def held(self) -> bool:
        """The deadman: a trigger squeezed past TRIGGER_ON. Letting go stops."""
        return bool(self.pad) and self.throttle() >= TRIGGER_ON

    def pointing(self) -> tuple:
        """Where the driver points (x, y), stick conventions. The left stick, unless the right stick is pushed sideways:
        then the right stick's x is the turn and the left stick's y is forward and back (classic two-stick)."""
        if not self.pad:
            return 0.0, 0.0
        lx, ly, rx = self.pad.axis("lx"), self.pad.axis("ly"), self.pad.axis("rx")
        return (rx if abs(rx) >= STEER_DZ else lx), ly

    def update(self) -> None:
        if self.start_down and time.monotonic() - self.start_down >= 1.0:
            self.running = False
        if not self.link.ok:
            self.emote_sent = False   # the rover may have restarted (it starts on AUTO): tell it again when it is back
        elif not self.emote_sent:
            self.send_face()
        held = self.held()
        if self.estop and not held:
            self.estop = False        # S3: the stop clears only after the trigger is released
        if not held:
            self.need_release = False
        v = w = 0.0
        glide = False                 # True: ease to what is asked; False: a hard stop, sent at once
        scanning = False              # True: this frame is part of a scan spin
        auto_spin = 0.0               # the tracking spin's turn this frame, deg/s held on the gyro (0: none)
        now = self.clock()
        driving = False
        if not self.pad:
            self.status = "NO CONTROLLER"
        elif self.mode not in PAGES or not self.focused:
            self.status = "PAUSED"
        elif not self.link.ok:
            self.status = "NO LINK"
        elif self.estop:
            self.status = "STOPPED: LET GO"
        elif self.scanning and not held and self.mode == "scope" and self.pad.button("a"):
            self.status = "SCANNING"           # the scan spin: a slow turn on the spot for as long as A is held
            w = pc.SCAN_DPS / SPIN_DPS_PER_RADS
            glide = scanning = True
        elif self.tspin.on and not held and self.mode == "scope":
            cmd = self.tspin.step(self.track_look())   # the tracking spin: still, or a burst (a turn, then a creep)
            self.status = TRACK_STATUS.get(self.tspin.phase, "TRACK ON")
            glide = not cmd.hard               # its own stops are hard ones (a drop ahead, the ToF gone quiet)
            if glide:
                v, w, auto_spin = cmd.v, cmd.spin / SPIN_DPS_PER_RADS, cmd.spin
        elif not held:
            self.status = "SQUEEZE TO GO"
            glide = True                       # letting go glides to a stop over GLIDE_S (user choice, 2026-12-18)
        elif self.need_release:
            self.status = "LET GO FIRST"       # never start from a trigger that was already held
        else:
            v, w = point_and_squeeze(*self.pointing(), self.throttle(), self.linear(), self.cfg["angular"])
            v = self.od.step(v, w, self.throttle(), now, self.linear())
            driving = True
            self.status = ("OVERDRIVE" if self.od.on else "DRIVING") if (v or w) else "POINT A STICK"
            glide = True
        if not driving:
            self.od.reset()                    # stopped, paused, B, no link: overdrive is off and must re-arm
        if scanning:
            self.scan_step()
        self.scanning = self.scanning and scanning   # anything that interrupts a scan spin ends it for good
        if self.tspin.on:
            if not (self.pad and self.link.ok and self.focused and self.mode == "scope") or self.estop:
                self.tspin.stop("NO CONTROLLER" if not self.pad else "NO LINK" if not self.link.ok else
                                "STOPPED: B" if self.estop else "LEFT THE PAGE")   # off for good: tap the card again
            elif held or scanning:
                self.tspin.pause(time.monotonic())   # the driver has it: the 30 s start again on letting go
        if self.scan and not self.scanning:    # the map only holds where it was made: count how far the rover has gone
            self.scan_moved += abs(self.drive[0]) * (0.0 if self.scan_at is None else max(0.0, min(0.2, now - self.scan_at)))
            if self.scan_moved > pc.SCAN_KEEP_M:
                self.scan = None
        self.scan_at = now
        self.target = (round(v, 2), round(w, 2))
        spin = 0.0
        if glide and v == 0.0 and w != 0.0 and self.gyro_spin:
            spin = pc.SCAN_DPS if scanning else auto_spin or spin_target_dps(w, self.throttle(), self.cfg["angular"])   # held on the gyro
            self.smooth.reset()                # the link eases the spin; on release nothing is left to glide
            self.spun = True
        elif glide:
            if self.spun and (v or w):         # out of a spin into a curve: carry on from the spin's power
                u = self.link.spin.u / 0.5 * 0.85
                self.smooth.seed(-u, u)
            self.spun = False                  # (let go of a spin: the link eases it down, nothing to glide here)
            v, w = self.smooth.step(v, w, now, OD_ACCEL if self.od.on else None)
        else:
            self.smooth.reset()                # B, no link, paused, no controller: stop now, no glide
            self.spun = False
        self.drive = (round(v, 2) + 0.0, round(w, 2) + 0.0)
        self.spin_dps = round(spin, 1)
        self.feed_engine()
        k = CURVE_K.get(self.floor())
        curve = self.drive[1] * k if (k and self.gyro_spin and not spin and self.drive[0] and self.drive[1]
                                      and held) else 0.0
        self.curve_dps = round(curve, 1)
        self.link.set_drive(*self.drive, spin_dps=spin, hard=not glide, curve_dps=curve)
        self.watch_floor()
        self.watch_compass()
        # the DATA page reads the rover faster, for its 2 s graphs; the SCOPE page for its sensors and compass ring
        self.link.imu_poll_s, self.link.poll_s = {"data": (DATA_IMU_POLL_S, DATA_POLL_S),
                                                  "scope": (SCOPE_IMU_POLL_S, SCOPE_POLL_S),
                                                  "rec": (SCOPE_IMU_POLL_S, SCOPE_POLL_S)}.get(self.mode, (IMU_POLL_S, POLL_S))
        if self.rec.on and self.mode not in SENSE_PAGES:   # a recording takes the readings as fast as the SCOPE page
            self.link.imu_poll_s = min(self.link.imu_poll_s, SCOPE_IMU_POLL_S)
            self.link.poll_s = min(self.link.poll_s, SCOPE_POLL_S)
        # the P1 sensors are read in the background only while a page that shows them is up, or a recording runs
        self.link.sense_on = self.mode in SENSE_PAGES or self.rec.on
        self.rec_tick()
        self.watch_radar()
    # ---- drawing (the pieces are in widgets.py and the page_*.py files)
    def draw(self) -> None:
        pg, s = self.pg, self.screen
        s.fill(BG)
        self.draw_header()
        if self.mode == "data":
            self.draw_data()
        elif self.mode == "scope":
            self.draw_scope()
        elif self.mode == "rec":
            self.draw_rec()
        else:
            self.draw_battery()
            self.draw_drive()
            self.draw_controls()
        self.draw_rec_lamp()
        self.hazard(0, H - 12, W, 12, 12)
        link = self.link
        if not link.ok and link.err:
            self.text(f"Error: {link.err}", 30, (240, 110, 100), 640, 716, "center")
        if self.start_down:
            frac = min(1.0, (time.monotonic() - self.start_down) / 1.0)
            pg.draw.rect(s, CHIP, (440, 768, 400, 14))
            pg.draw.rect(s, YEL, (440, 768, int(400 * frac), 14))
            self.text("QUITTING", 30, YEL, 860, 762)
        if self.mode == "settings":
            self.draw_settings()
        elif self.mode == "warning":
            self.draw_warning()


# ---------------------------------------------------------------- main
def lock_path() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "rover-deck.lock"


def one_copy(path: Optional[Path] = None):
    """Claim the right to drive: an open lock file to hold for the whole run, or None if another Rover Deck already
    holds it. Two copies (a launcher clicked twice) would both talk to the rover, and the hidden one's stop, re-sent
    after any Wi-Fi blip, would cut into the other's driving (seen in a diagnostics report, 2026-12-20). The kernel
    lets go of the lock when the process ends, however it ends. No fcntl (Windows): no lock, always allowed."""
    try:
        import fcntl
    except ImportError:
        return True
    f = open(path or lock_path(), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write(f"{os.getpid()}\n")
    f.flush()
    return f


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--demo", action="store_true", help="fake rover and fake pad")
    ap.add_argument("--shot", metavar="PNG", help="render frames headless, save a PNG, exit")
    ap.add_argument("--scenario", default="main", choices=["main", "settings", "nolink", "warning", "stopped", "usbpower", "adapter", "data", "scope", "tof", "scan", "track", "rec", "recording"])
    args = ap.parse_args()
    if args.shot:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    if not (args.shot or args.demo):               # only one copy may drive the rover (pictures and demos may run)
        try:
            held = one_copy()
        except OSError:
            held = True                            # no lock file possible: run rather than refuse
        if held is None:
            print("Rover Deck is already running: this copy closes.", file=sys.stderr)
            return
    slog = None                                    # the session log (not for --shot pictures)
    if not args.shot:
        try:
            slog = SessionLog()
            slog.capture()
        except OSError:
            slog = None

    import pygame
    pygame.init()
    pygame.joystick.init()
    pygame.display.set_caption("Rover Deck")
    fullscreen = not (args.windowed or args.shot)
    screen = pygame.display.set_mode((W, H), (pygame.SCALED | pygame.FULLSCREEN) if fullscreen else 0)
    pygame.mouse.set_visible(not fullscreen)

    cfg = load_config()
    if args.shot:
        cfg["ack_warning"] = args.scenario != "warning"
    demo = args.demo or bool(args.shot)

    if demo:
        fail = args.scenario == "nolink"
        volts = {"usbpower": 0.6, "adapter": 12.4}.get(args.scenario, 11.6)
        if args.scenario == "adapter":
            cfg["power"] = "adapter"
        link = Link(lambda: DemoTransport(fail=fail, v=volts, lag=0.008))   # a made-up round trip of 4 to 30 ms
        if args.shot and volts > NO_BATT_V and not fail:   # a made-up 3 minutes for the picture: sags under load
            t0 = time.monotonic()
            for i in range(int(VHIST_S)):
                if args.scenario == "adapter":         # the cord holds 12.35-12.40 V (logged 2026-12-18)
                    link.v_hist.append((t0 - VHIST_S + i, volts - (0.04 if 40 <= i % 70 < 55 else 0.01 * (i % 3 == 0))))
                else:
                    load = 0.25 if 40 <= i % 70 < 55 else 0.0
                    link.v_hist.append((t0 - VHIST_S + i, volts + 0.15 - 0.0012 * i - load))
            if args.scenario == "data":                # and a made-up 10 minutes of everything for the DATA page
                log = SensorLog()                      # (filled aside, then swapped in: the link is already reading)
                for i in range(int(LONG_S) * 2):
                    t, k = t0 - LONG_S + i / 2, i / 2
                    turn = (k % 90) > 70
                    drive = 0.0 if (k % 90) > 80 else 0.45
                    log.add_frame(t, {"v": volts + 0.2 - 0.0006 * k - (0.3 if drive else 0) - 0.01 * (i % 3),
                                           "r": 1.2 + math.sin(k / 9), "p": -0.8 + 0.7 * math.sin(k / 13),
                                           "y": (k * 0.6) % 360 - 180, "temp": 30.0 + 2.0 * (1 - math.exp(-k / 200)),
                                           "ax": -14 + 40 * drive * math.sin(k * 3), "ay": 6 + 20 * math.sin(k * 2),
                                           "az": 1004 + 60 * drive * math.sin(k * 5), "gx": 2 * math.sin(k * 3),
                                           "gy": 2 * math.cos(k * 3), "gz": 300 if turn else 4 * math.sin(k),
                                           "mx": -4 - 20 * math.cos(k / 30), "my": -28 - 20 * math.sin(k / 30),
                                           "mz": -38 + 2 * math.sin(k / 50)})
                    log.add(t, "hdg", (k * 1.9) % 360)
                    log.add(t, "wl", -66 if turn else drive * 70)
                    log.add(t, "wr", 66 if turn else drive * 70)
                    far = 9.0 * (1 - math.cos(k / 95.0))       # the rover drives off and comes back: both ends fade
                    log.add(t, "rtt", 12 + 2.2 * far + (60 if i % 97 == 0 else 0) + 4 * math.sin(k * 1.9))
                    if i % 4 == 0:
                        log.add(t, "rssi_deck", -65 - far + 1.5 * math.sin(k / 3))
                        log.add(t, "rssi_rover", -57 - 0.8 * far + math.sin(k / 4))
                link.log = log
    else:
        link = Link(make_factory(cfg))

    def open_pad():
        if pygame.joystick.get_count():
            return RealPad(pygame.joystick.Joystick(0), cfg["layout"], 0)
        return None

    pad = open_pad() or (DemoPad(active=args.scenario in ("main", "stopped")) if demo else None)
    app = App(pygame, screen, cfg, link, pad, demo)
    app.signal = DemoSignal(link.log) if demo else DeckSignal(link.log)   # the Deck's own Wi-Fi signal, for the DATA page
    if demo:
        app.need_release = False     # the demo pad holds its trigger from the start
    if not args.shot:
        app.sound, why = make_engine(pygame)
        if why:
            print(f"engine sound off: {why}")
    clock = pygame.time.Clock()
    frames = 0
    if slog:
        try:
            slog.start(ROOT, cfg, pygame, [pygame.joystick.Joystick(i).get_name()
                                           for i in range(pygame.joystick.get_count())], serial_ports())
        except Exception as e:  # noqa: BLE001  logging must never stop the app
            slog.line(f"start info failed: {e!r}")
    try:
        while app.running:
            for e in pygame.event.get():
                if e.type == pygame.JOYDEVICEREMOVED:
                    app.pad = None if not demo else app.pad
                    link.set_drive(0.0, 0.0)
                elif e.type == pygame.JOYDEVICEADDED and not app.pad:
                    app.pad = open_pad()
                else:
                    app.handle(e)
            if args.shot and frames == 5:
                if args.scenario in ("data", "scope", "track"):
                    app.mode = "scope" if args.scenario == "track" else args.scenario
                elif args.scenario in ("tof", "scan"):     # the SCOPE page with its ToF card opened out
                    app.mode, app.tof_big = "scope", True
            if args.shot and args.scenario in ("rec", "recording") and frames == 5:   # the RECORDINGS page ...
                app.mode = "rec"
                recorder.demo_recordings(app.store)              # ... with three made-up recordings in its list
                app.rec_open()
                app.store.idle()
                if args.scenario == "rec":                       # ... one of them picked and part played
                    app.rec_pick(1)
                    app.store.idle()
                    app.play_pos = 14.0
            if args.shot and args.scenario == "recording" and frames == 30:   # ... or with a recording running
                app.rec_toggle()
            if args.shot and args.scenario == "track" and frames == 60:   # ... with the tracking spin switched on
                app.need_release = False
                app.toggle_track()
            if args.shot and args.scenario == "scan" and frames == 140:   # ... after a scan spin of the demo room
                app.scan, app.scan_from = pc.Scan(), link.turned
                for off in range(0, 366, 8):
                    app.scan.add(app.zones_of(pc.demo_scene(time.monotonic(), 1, 30.0 + off)["tof"]), off)
                if args.scenario == "settings":
                    app.open_settings()
                elif args.scenario == "stopped":
                    app.estop = True
            app.update()
            if slog:
                try:
                    slog.watch(app, link, clock.get_fps())
                except Exception:  # noqa: BLE001  logging must never stop the driving
                    slog = None
            app.draw()
            pygame.display.flip()
            frames += 1
            if args.shot and frames >= (150 if args.scenario in ("scope", "tof", "scan", "track", "rec", "recording") else 40):   # the scope waits for its readings
                pygame.image.save(screen, args.shot)
                print(f"saved {args.shot} status={app.status!r} link_ok={link.ok} err={link.err!r} drive={app.drive}")
                break
            clock.tick(60)
    finally:
        link.set_drive(0.0, 0.0)
        link.close(final=app.final_commands())
        app.rec.stop(time.monotonic())                 # a recording still running is finished off and kept
        app.store.close()
        app.signal.close()
        if app.sound:
            app.sound.close()
        pygame.quit()
        if slog:
            slog.close()


if __name__ == "__main__":
    main()
