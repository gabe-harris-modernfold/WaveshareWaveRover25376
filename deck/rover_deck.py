"""Rover Deck: full-screen Steam Deck controller for the WAVE ROVER.

Spec: docs/project/deck-app-spec.md. Squeeze LT or RT to go (harder is faster), point the way with the left stick (or steer
with the right), let go or press B to stop, View (Back) for settings, hold Start to quit.

  python deck/rover_deck.py                 # fullscreen, uses ~/.config/wave-rover/deck.json
  python deck/rover_deck.py --windowed      # window on a PC
  python deck/rover_deck.py --demo          # fake rover and fake pad, no hardware
  python deck/rover_deck.py --demo --shot out.png --scenario scope      # render one frame headless (settings, data, ...)
"""
import argparse
import json
import math
import os
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "local"))
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

from gamepad_map import (CURVE_K, FLOOR_CHOICES, LAYOUTS, OD_ACCEL, OD_FULL, SPIN_DPS_PER_RADS, SPIN_FLOORS,  # noqa: E402
                         TRIGGER_ON, CurveLoop, Overdrive, od_frac, Smoother, SpinLoop, floor_from_hold, layout_from_sdl, point_and_squeeze,
                         spin_target_dps, squeeze_frac, trigger01)
from compass import MAG_CENTRE, Compass  # noqa: E402
from gyro_filter import GyroDespike  # noqa: E402
from engine_sound import GAIN as ENGINE_GAIN, VOLUMES, make_engine  # noqa: E402
from sensor_log import GROUPS, LONG_S, SHORT_S, WRAPS, SensorLog, fit_range, runs  # noqa: E402
from session_log import SessionLog  # noqa: E402
import perception as pc  # noqa: E402
import person_track as pt  # noqa: E402
import track_spin as ts  # noqa: E402
from wave_rover.kinematics import twist_to_wheels  # noqa: E402
from wave_rover import HttpTransport, Rover, SerialTransport  # noqa: E402
from wave_rover import commands as c  # noqa: E402
try:
    import heat_flow  # noqa: E402  the thermal card's in-between frames; needs numpy
except ImportError:
    heat_flow = None

W, H = 1280, 800
CONFIG_PATH = Path.home() / ".config" / "wave-rover" / "deck.json"
DEFAULTS = {"host": "192.168.4.1", "serial_port": "", "linear": 0.30, "angular": 9.0,
            "layout": "linux" if sys.platform.startswith("linux") else "windows", "ack_warning": False,
            "power": "cells", "floor": "auto", "engine": "loud", "engine_fx": True}
LINK_TIMEOUT_S = 3.0
POLL_S = 1.0
VHIST_S = 180.0              # the dash's voltage graph shows up to this many seconds
VG_MIN_T = 10.0              # ... and at least this many, so the first readings are not one tall streak
VG_MIN_SPAN = 0.05           # V: the tightest it zooms (the rover reports v to about 0.01 V)
VG_EASE = 0.15               # each frame the view moves this fraction toward the fit (it widens at once)
IMU_POLL_S = 0.2             # the gyro is read this often when nothing is held on it, for the dash's turn rate
DATA_IMU_POLL_S = 0.08       # ... and this often while the DATA page is up, for its 2 s graphs (HTTP manages ~20/s)
DATA_POLL_S = 0.5            # T:130 (volts) this often on the DATA page, 1 s otherwise
SCOPE_POLL_S = 0.2           # ... and this often on the SCOPE page: the P1 sensor readings ride in its T:1001 reply
SCOPE_IMU_POLL_S = 0.15      # T:126 on the SCOPE page, for the compass ring
SENSE_REFRESH_S = 5.0        # T:152 is sent again this often while the SCOPE page is up (the board may have rebooted)
RADAR_RETRY_S = 6.0          # a radar mode change is asked for at most this often
RADAR_SETTLE_S = 2.0         # ... and the change back, after the page closes, waits this long after the last one
PAGES = ("main", "data", "scope")   # Y (or the header button) steps through these; driving carries on in all three
SPIN_PERIOD_S = 0.04         # a gyro-held spin reads gz and sets the power at most this often (HTTP manages about 20/s)
FAILSAFE_MS = 1000          # firmware heartbeat (T:136), allowed range 200..3000 (c.heartbeat checks)
LOW_V, WARN_V = 10.2, 10.8   # 3S pack, ~3.4 / 3.6 V per cell (rough)
NO_BATT_V = 6.0               # a 3S pack never reads this low; USB power alone reads ~0.6 V (bench 2026-12-18)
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

# Look: an "under construction" job site in yellow and black, after the bumblebee-striped muscle cars of the
# late 60s. Status colours stay green (go) and red (stop) so they never read as part of the paint.
YEL = (250, 200, 20)          # body yellow
YEL_DIM = (120, 98, 22)       # yellow in shadow: idle rings, unselected outlines
BLK = (14, 13, 11)            # stripe black
BG = (22, 21, 18)             # asphalt
PANEL = (32, 30, 25)          # panel body
CHIP = (52, 49, 41)           # unselected field / switched-off key
INK = (246, 240, 222)         # text on dark
MUTED = (172, 162, 136)       # labels on dark
FAINT = (112, 106, 90)        # small print on dark
GOOD = (70, 210, 110)
AMBER = (255, 140, 0)        # the link lamp while connecting (yellow would vanish on the header)
BAD = (235, 60, 50)
CHROME, CHROME_DK = (214, 212, 204), (128, 126, 118)   # dial bezels and bolt heads
EARTH = (58, 46, 16)
OD_COL = (255, 128, 20)       # overdrive: hot orange          # ground half of the attitude indicator
# Condensed bold, if the system has it: DejaVu Sans Condensed on SteamOS, Bahnschrift on Windows. Otherwise pygame's own.
FACE_FILES = ("/usr/share/fonts/TTF/DejaVuSansCondensed-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
              "C:/Windows/Fonts/bahnschrift.ttf")

# Touch: these screen rectangles answer a tap as well as being drawn. A tap can stop the rover, toggle the lights,
# send the OLED message, open or change settings and clear the warning. It can never make the rover move, with one
# exception (the owner's request, 2026-12-20): a tap on the SCOPE page's CONTACT card switches the tracking spin on,
# and that moves the rover by itself, in a burst every 30 s (track_spin.py), until it is switched off or stopped.
FIELD_RECTS = ([(240 + i * 150, 220, 120, 70) for i in range(4)] +          # address octets
               [(240 + j * 280, 350, 260, 70) for j in range(2)] +          # max speed, max turn rate
               [(240, 480, 440, 70), (700, 480, 340, 70)] +                 # connection, power
               [(800, 350, 240, 70)])                                       # floor (picks the tuned spin set)
CYCLE_FIELDS = (6, 7, 8)       # choice fields: a tap in the middle steps to the next choice
SAVE_RECT, CANCEL_RECT = (240, 618, 300, 60), (560, 618, 240, 60)
WARN_OK_RECT = (420, 512, 440, 60)
DATA_RECT = (880, 22, 130, 52)  # header, above the CONTROLS panel: DATA page on and off (or Y)
BOOST_RECT = (735, 22, 130, 52) # header, left of DATA: BOOST on and off (tap only)
BOOST_K = 1.7                   # BOOST: top speed x1.7 (0.30 -> 0.51 m/s at the default; x1.5 felt a little weak, 2026-12-18)
ROW_Y0, ROW_DY = 170, 52       # controls panel rows (11 of them)
FACES = ("auto",) + c.EYES_EMOTES   # D-pad left and right step through these: "auto" lets the rover pick its own emote
TOF_RECT = (60, 466, 276, 278)      # SCOPE page: the ToF DEPTH card. A tap opens it out ...
BIG_RECT = (8, 110, 1264, 672)      # ... over everything between the two caution tapes, and a tap there closes it
CONTACT_RECT = (944, 466, 276, 278)  # SCOPE page: the CONTACT card. A tap switches the tracking spin on and off
TRACK_STATUS = {ts.WAIT: "TRACK ON", ts.TURN: "TRACK: TURN", ts.LOOK: "TRACK: LOOK", ts.CREEP: "TRACK: MOVE"}
VIEW_DARK = (19, 18, 15)       # the drive view's floor where the ToF does not look
VIEW_FLOOR = (36, 34, 28)      # ... and inside its field of view
SEEN = (24, 62, 38)            # floor the ToF has seen (drive view), open space (plan): dark green
SEEN_EDGE = (40, 96, 58)
OPEN = (17, 42, 27)            # the plan: a column with no return at all, so probably open
HOLE = (86, 18, 14)            # a drop: the floor is missing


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
    return lambda: HttpTransport(host)


def serial_ports() -> list:
    try:
        from serial.tools import list_ports
        # USB adapters only (the rover's CP2102N), skipping the Deck's built-in controller, which
        # shows up as /dev/ttyACM0, and the motherboard's /dev/ttyS* ports, which have no USB id.
        return sorted(p.device for p in list_ports.comports() if p.vid is not None and p.vid != VALVE_VID)
    except Exception:  # noqa: BLE001  pyserial missing: Wi-Fi only
        return []


# ---------------------------------------------------------------- link
class Link:
    """Owns the Rover and every network call on one worker thread, so a dead link never freezes the UI."""

    def __init__(self, factory: Callable[[], object]):
        self._factory = factory
        self._reset = True
        self._reply_based = False   # serial: writes succeed even with the rover off, so only replies count
        self._opened_at = 0.0
        self._stale = False
        self.rx_at = 0.0
        self._lock = threading.Lock()
        self._drive = (0.0, 0.0)
        self._spin_dps = 0.0          # a gyro-held spin's asked-for rate, deg/s (0: drive open loop from _drive)
        self._curve_dps = 0.0         # a gyro-trimmed curve's turn rate, deg/s (0: the curve stays open loop)
        self.curve = CurveLoop()
        self._hard = False            # a hard stop: end a spin at once, no easing
        self.spin = SpinLoop()
        self.gz: Optional[float] = None
        self.gz_at = 0.0
        self.gyro_filter = GyroDespike()   # takes the lone +-16 dps torn reads out of gz (gyro_filter.py)
        self.turned = 0.0             # the gyro's turn rate added up, degrees, + = counter-clockwise (the scan spin)
        self.compass = Compass()      # heading from the magnetometer and gyro in every T:1002
        self.v_hist: deque = deque(maxlen=int(VHIST_S / POLL_S) + 20)   # (time, volts) for the dash graph
        self.log = SensorLog()        # every reading, for the DATA page
        self.senses = pc.Senses()     # the P1 sensors' newest readings, for the SCOPE page
        self.sense_on = False         # the app sets this while the SCOPE page is up: background reads on (T:152)
        self._sense_sent: Optional[bool] = False   # what the board was last told; None: unknown, tell it again
        self._sense_at = 0.0
        self.wheels = (0.0, 0.0)      # the last T:1 sent, L and R (0.5 = full power)
        self.imu_poll_s, self.poll_s = IMU_POLL_S, POLL_S   # the app speeds these up on the DATA page
        self._spin_at = 0.0
        self._imu_at = 0.0
        self._sent: Optional[tuple] = None
        self._oneshots: list = []
        self._rover: Optional[Rover] = None
        self._hb_done = False
        self._last_poll = 0.0
        self.ok_at = 0.0
        self.err = ""
        self.feedback: dict = {}
        self.sent_log: list = []
        self._alive = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    # ---- UI side (never blocks)
    @property
    def ok(self) -> bool:
        t = self.rx_at if self._reply_based else self.ok_at
        return time.monotonic() - t < LINK_TIMEOUT_S

    @property
    def ever_ok(self) -> bool:
        return (self.rx_at if self._reply_based else self.ok_at) > 0

    def set_drive(self, v: float, w: float, spin_dps: float = 0.0, hard: bool = False, curve_dps: float = 0.0) -> None:
        """Open-loop (v, w); with spin_dps a spin held on the gyro; with curve_dps a curve trimmed on the gyro.
        hard=True stops a spin at once."""
        with self._lock:
            self._drive, self._spin_dps, self._curve_dps = (v, w), spin_dps, curve_dps
            self._hard = self._hard or hard

    def send_once(self, cmd: dict) -> None:
        with self._lock:
            self._oneshots.append(cmd)

    def reconfigure(self, factory: Callable[[], object]) -> None:
        with self._lock:
            self._factory = factory
            self._reset = True
            self.ok_at = self.rx_at = 0.0
            self.feedback = {}
            self.v_hist.clear()

    def close(self, final: tuple = ()) -> None:
        """Stop the worker. final: commands sent last, each on a best effort (the radar's mode, put back at quit)."""
        self._alive = False
        self._thread.join(timeout=2.0)
        if self._rover is not None:
            if self._sense_sent is not False:
                final = (c.sensor_stream(**pc.STREAM_OFF),) + tuple(final)
            for cmd in final:
                try:
                    self._rover.send(cmd)
                except Exception:  # noqa: BLE001  a dead link must not block shutdown
                    pass
        self._close_rover()

    # ---- worker side
    def _on_feedback(self, msg: dict) -> None:
        if "T" in msg:
            self.rx_at = time.monotonic()
        now = time.monotonic()
        if msg.get("T") in (1001, 1002):
            self.log.add_frame(now, msg)
        if msg.get("T") == 1001:
            self.feedback = msg
            self.senses.add_frame(now, msg)
            # the SCOPE and DATA pages poll faster than the dash: keep the graph's 3 minutes at about one a second
            if isinstance(msg.get("v"), (int, float)) and (not self.v_hist or now - self.v_hist[-1][0] >= POLL_S * 0.9):
                self.v_hist.append((now, float(msg["v"])))
        elif msg.get("T") == 1010:
            self.senses.add_radar(now, msg)
        elif msg.get("T") == 1012:
            self.senses.add_status(msg)
        elif msg.get("T") == 1002 and isinstance(msg.get("gz"), (int, float)):
            gz = self.gyro_filter.update(float(msg["gz"]))
            if self.gz is not None and now - self.gz_at < 0.5:     # add the turn up (between two readings close together)
                self.turned += (self.gz + gz) / 2.0 * (now - self.gz_at)
            self.gz, self.gz_at = gz, now
            self.compass.update(msg.get("mx"), msg.get("my"), self.gz, self.gz_at)
            self.log.add(now, "hdg", self.compass.heading)
            self._log_wheels(now)

    def _log_wheels(self, now: float) -> None:
        l, r = self.wheels
        self.log.add(now, "wl", l / 0.5 * 100.0)
        self.log.add(now, "wr", r / 0.5 * 100.0)

    def _send_wheels(self, rover, l: float, r: float) -> None:
        rover.set_wheels(l, r)
        self.wheels = (l, r)
        self._log_wheels(time.monotonic())

    def _close_rover(self) -> None:
        r, self._rover = self._rover, None
        if r is not None:
            try:
                r.close()
            except Exception:  # noqa: BLE001  a dead link must not block shutdown
                pass

    def _run(self) -> None:
        while self._alive:
            try:
                with self._lock:
                    reset, factory = self._reset, self._factory
                    self._reset = False
                if reset:
                    self._close_rover()
                    self._hb_done, self._sent, self._last_poll, self._stale = False, None, 0.0, False
                    self._sense_sent = False if self._sense_sent is False else None
                    self.senses.clear()
                if self._rover is None:
                    t = factory()
                    self._reply_based = isinstance(t, SerialTransport)
                    self._opened_at = time.monotonic()
                    self._rover = Rover(t)
                    self._rover.add_listener(self._on_feedback)
                rover = self._rover
                if self._reply_based:
                    self._check_replies()
                if not self._hb_done:
                    rover.send(c.heartbeat(FAILSAFE_MS))
                    self._hb_done = True
                    self._mark_ok()
                with self._lock:
                    drive, once, self._oneshots = self._drive, self._oneshots, []
                    spin, hard, self._hard = self._spin_dps, self._hard, False
                    curve = self._curve_dps if drive != (0.0, 0.0) and not spin else 0.0
                for cmd in once:
                    if cmd.get("T") == 150 and "m" in cmd:
                        self._send_slow(rover, cmd)
                        continue
                    rover.send(cmd)
                    self._mark_ok()
                want = self.sense_on
                if want != self._sense_sent or (want and time.monotonic() - self._sense_at >= SENSE_REFRESH_S):
                    self._sense_at = time.monotonic()   # P1 background reads on for the SCOPE page, off after it
                    rover.send(c.sensor_stream(**(pc.STREAM_MS if want else pc.STREAM_OFF)))
                    self._sense_sent = want
                    self._mark_ok()
                if hard or (not spin and drive != (0.0, 0.0)):
                    self.spin.reset()              # a hard stop, or the driver left the spin for a curve
                if not curve:
                    self.curve.reset()
                if (spin or self.spin.active or curve) and time.monotonic() - self._spin_at < SPIN_PERIOD_S:
                    pass                           # gyro passes: at most 25 a second (serial is 115200)
                elif curve:                        # a curve trimmed on the gyro
                    self._spin_at = time.monotonic()
                    rover.send(c.imu_request())
                    now = time.monotonic()
                    k = self.curve.step(curve, self.gz, now - self.gz_at, now)
                    l, r = twist_to_wheels(*drive)
                    self._send_wheels(rover, l - k, r + k)
                    self._sent = None
                    self._mark_ok()
                elif spin or self.spin.active:     # gyro-held spin: read gz, set the power
                    self._spin_at = time.monotonic()
                    rover.send(c.imu_request())
                    now = time.monotonic()
                    u = self.spin.step(spin, self.gz, now - self.gz_at, now)
                    self._send_wheels(rover, -u, u)
                    self._sent = None              # whatever comes next is sent fresh
                    self._mark_ok()
                elif drive != self._sent:
                    self._send_wheels(rover, *twist_to_wheels(*drive, rover.kin))
                    self._sent = drive
                    self._mark_ok()
                ip = self.imu_poll_s
                if not (spin or self.spin.active or curve) and time.monotonic() - self.gz_at >= ip \
                        and time.monotonic() - self._imu_at >= ip:
                    self._imu_at = time.monotonic()
                    rover.send(c.imu_request())    # for the dash's measured turn rate
                if time.monotonic() - self._last_poll >= self.poll_s:
                    self._last_poll = time.monotonic()
                    rover.send(c.feedback_request())
                    self._mark_ok()
            except Exception as e:  # noqa: BLE001
                self.err = _short(e)
                self._hb_done = False     # set the heartbeat again when the link returns (the board may have rebooted)
                self._sent = None          # and resend the current drive command
                self.spin.reset()          # a spin never resumes on its own after a dropout
                self.curve.reset()
                if self._sense_sent:
                    self._sense_sent = None    # the board may have rebooted: turn the sensor reads on again
                time.sleep(0.3)
            time.sleep(0.005 if (self.spin.active or self._curve_dps) else 0.02)

    def _send_slow(self, rover, cmd: dict) -> None:
        """A radar mode change: the board stops the motors and is deaf for about 1.5 s (c4001.h), longer than the
        HTTP timeout. A reply that never comes is expected, so it is not an error; the worker just waits it out.
        The app only asks for one while the rover stands still."""
        t0 = time.monotonic()
        try:
            rover.send(cmd)
            self._mark_ok()
        except Exception:  # noqa: BLE001
            time.sleep(max(0.0, 1.9 - (time.monotonic() - t0)))
        self._sent = None                  # the board stopped the motors: send the drive command fresh

    def _mark_ok(self) -> None:
        self.ok_at = time.monotonic()
        if not self._reply_based:
            self.err = ""

    def _check_replies(self) -> None:
        """Serial only: the rover answers the 1 s T:130 poll. No answer for LINK_TIMEOUT_S means no link."""
        now = time.monotonic()
        stale = now - max(self.rx_at, self._opened_at) >= LINK_TIMEOUT_S
        if stale:
            self.err = "no reply from rover"
            self._stale = True
        elif self._stale and now - self.rx_at < LINK_TIMEOUT_S:
            self._stale = False
            self.err = ""
            self._hb_done = False     # replies are back: the board may have rebooted, so set the heartbeat again
            self._sent = None
            if self._sense_sent:
                self._sense_sent = None


def _short(e: Exception) -> str:
    s = str(getattr(e, "reason", e)) or e.__class__.__name__
    return s if len(s) < 60 else s[:57] + "..."


# ---------------------------------------------------------------- demo / pads
class DemoTransport:
    """Pretends to be a rover: answers T:130 with a feedback frame. fail=True simulates a dead link."""

    def __init__(self, fail: bool = False, v: float = 11.6):
        self.fail, self.v, self._h, self.log = fail, v, None, []
        self.right = 0.0              # last T:1 R, for a crude carpet spin in T:126 replies
        self.yaw, self._yaw_at = 30.0, None   # demo heading, deg clockwise from north, turned by the fake gz
        self.stream = dict(pc.STREAM_OFF)     # T:152 intervals, ms: the made-up P1 sensors (perception.demo_scene)
        self.radar_mode = 0                   # the fake radar starts in presence mode, so the Deck has to switch it
        self._due = {}

    def send(self, cmd) -> None:
        if self.fail:
            raise TimeoutError("timed out")
        self.log.append(cmd)
        if cmd.get("T") == 1:
            self.right = float(cmd.get("R", 0.0)) if cmd.get("L", 0.0) == -cmd.get("R", 0.0) else 0.0
        if cmd.get("T") == 152 and self._h:
            for k, key in (("tof", "tof"), ("amg", "amg"), ("as7341", "as"), ("rad", "rad")):
                if key in cmd:
                    self.stream[k] = cmd[key]
            self._h({"T": 1012, "tof": self.stream["tof"], "amg": self.stream["amg"], "as": self.stream["as7341"],
                     "rad": self.stream["rad"], "fb": 0, "fbms": 0, "present": list(pc.KEYS)})
        if cmd.get("T") == 150 and self._h:
            self.radar_mode = cmd.get("m", self.radar_mode)
            self._h(dict(pc.demo_scene(time.monotonic(), self.radar_mode, self.yaw)["rad"], T=1010, ok=1))
        if cmd.get("T") == 130 and self._h:
            msg = {"T": 1001, "L": 0, "R": 0, "r": 1.2, "p": -0.8, "y": 143.5, "temp": 31.2, "v": self.v}
            now = time.monotonic()
            scene = None
            for k, key in (("tof", "tof"), ("amg", "amg"), ("as7341", "as"), ("rad", "rad")):
                if self.stream[k] and now >= self._due.get(k, 0.0):      # each new reading rides once
                    scene = scene or pc.demo_scene(now, self.radar_mode, self.yaw)
                    msg[key] = scene[key]
                    self._due[k] = now + self.stream[k] / 1000.0
            self._h(msg)
        if cmd.get("T") == 126 and self._h:          # still below 0.21, then about 580 deg/s per unit (spin sweeps)
            a = abs(self.right)
            gz = math.copysign((a - 0.20) * 580.0, self.right) if a >= 0.21 else 0.0
            now = time.monotonic()
            if self._yaw_at is not None:
                self.yaw = (self.yaw - gz * min(0.5, now - self._yaw_at)) % 360.0
            self._yaw_at = now
            h = math.radians(self.yaw)                # field as the magnetometer would see it (x back, y right)
            k = now * 6.0                             # a little made-up rumble on everything else
            self._h({"T": 1002, "r": round(1.2 + 0.4 * math.sin(k / 2), 2), "p": round(-0.8 + 0.3 * math.sin(k / 3), 2),
                     "y": round((180.0 - self.yaw) % 360.0 - 180.0, 1),
                     "ax": round(-14 + 9 * math.sin(k * 1.7)), "ay": round(6 + 6 * math.sin(k * 1.3)),
                     "az": round(1004 + 14 * math.sin(k * 2.3)), "gx": round(0.6 * math.sin(k * 1.1), 2),
                     "gy": round(-0.4 * math.sin(k * 0.9), 2), "gz": gz,
                     "mx": round(MAG_CENTRE[0] - 20.0 * math.cos(h)), "my": round(MAG_CENTRE[1] - 20.0 * math.sin(h)),
                     "mz": round(-38 + math.sin(k / 9)), "temp": 31.2})

    def start_reader(self, h) -> None:
        self._h = h

    def close(self) -> None:
        pass


class DemoPad:
    name = "Demo pad (simulated)"

    def __init__(self, active: bool = True):
        self.t0, self.active = time.monotonic(), active

    def axis(self, k: str) -> float:
        t = time.monotonic() - self.t0
        return {"ly": -0.7, "lx": 0.6 * math.sin(t), "rt": 0.5}.get(k, 0.0) if self.active else 0.0

    def button(self, k: str) -> bool:
        return False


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


def mix(a: tuple, b: tuple, k: float) -> tuple:
    """Colour a on its way to colour b: k = 0 is a, 1 is b."""
    k = min(1.0, max(0.0, k))
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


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


# ---------------------------------------------------------------- app
class App:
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
        self.scan_moved = 0.0         # ... how far the rover has been driven since, metres (from what was asked of it)
        self.scan_at: Optional[float] = None
        self.tspin = ts.TrackSpin()   # SCOPE page: the tracking spin (a tap on the CONTACT card): it finds a person and
                                      # ... puts the rover where it measures them best, one burst every 30 s
        self.spun = False             # the last frame was a gyro-held spin
        self.spin_dps = 0.0
        self.clock = time.monotonic   # tests swap in a fake clock
        self.status = "NO CONTROLLER"
        self.fonts: dict = {}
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
        elif name == "y":             # dash -> DATA -> SCOPE -> dash (driving carries on in all three)
            self.mode = PAGES[(PAGES.index(self.mode) + 1) % len(PAGES)]
        elif name == "engine":        # a tap on the D-pad row: the next volume, round
            self.step_engine(1, wrap=True)
        elif name == "face":          # a tap on the face row: the next emote, round
            self.step_face(1)
        elif name == "back":
            self.open_settings()
        elif name == "start":
            self.start_down = time.monotonic()

    def on_hat(self, x: int, y: int) -> None:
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
            self.scan.add(self.zones_of(hit[1]), -(turned - (link.gz or 0.0) * pc.SCAN_LAG_S))
        if abs(turned) >= pc.SCAN_TURN:
            self.scanning = False                             # all the way round: done (A has to be pressed again)

    def zones_of(self, tof) -> Optional[list]:
        """A ToF reading turned the way the sensor sits and sorted into floor, walls, drops and the rover itself."""
        d = pc.orient(tof.get("d"), str(self.cfg.get("tof_flip", pc.TOF_FLIP))) if tof else None
        return pc.tof_zones(d, self.tof_height(), self.tof_own(), self.tof_pitch())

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
        zones = self.zones_of(hit[1]) if (hit and now - hit[0] < ts.TOF_FRESH_S) else None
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
                                                  "scope": (SCOPE_IMU_POLL_S, SCOPE_POLL_S)}.get(self.mode, (IMU_POLL_S, POLL_S))
        self.link.sense_on = self.mode == "scope"      # P1 sensors read in the background only while it is up
        self.watch_radar()

    # ---- drawing
    def font(self, size: int):
        """Condensed bold where the system has one, scaled so its capitals match pygame's own font at `size`."""
        if size not in self.fonts:
            Font = self.pg.font.Font
            if self.face and self.face_k is None:
                cap = lambda f: f.metrics("H")[0][3]
                self.face_k = cap(Font(None, 100)) / max(1, cap(Font(self.face, 100)))
            self.fonts[size] = Font(self.face, max(8, round(size * self.face_k))) if self.face else Font(None, size)
        return self.fonts[size]

    def text(self, s: str, size: int, color, x: int, y: int, anchor: str = "topleft"):
        img = self.font(size).render(s, True, color)
        r = img.get_rect(**{anchor: (x, y)})
        self.screen.blit(img, r)
        return r

    def hazard(self, x: int, y: int, w: int, h: int, stripe: int = 22) -> None:
        """Yellow and black caution tape, stripes at 45 degrees. Each size is drawn once and kept."""
        key = (w, h, stripe)
        tape = self.tape.get(key)
        if tape is None:
            pg = self.pg
            tape = pg.Surface((w, h))
            tape.fill(YEL)
            for i in range(-h, w + h, stripe * 2):
                pg.draw.polygon(tape, BLK, [(i, h), (i + stripe, h), (i + stripe + h, 0), (i + h, 0)])
            self.tape[key] = tape
        self.screen.blit(tape, (x, y))

    def bolt(self, bx: int, by: int) -> None:
        pg, s = self.pg, self.screen
        pg.draw.circle(s, (60, 57, 50), (bx + 1, by + 2), 8)          # shadow
        pg.draw.circle(s, CHROME_DK, (bx, by), 8)
        pg.draw.circle(s, CHROME, (bx - 1, by - 1), 6)
        pg.draw.line(s, (70, 68, 62), (bx - 4, by + 3), (bx + 3, by - 4), 2)

    def key(self, rect, fill) -> None:
        """A chunky key: a darker base under a face with a lit top edge."""
        pg, s = self.pg, self.screen
        x, y, w, h = rect
        pg.draw.rect(s, tuple(int(c * 0.5) for c in fill), (x, y + 5, w, h), border_radius=8)
        pg.draw.rect(s, fill, (x, y, w, h), border_radius=8)
        pg.draw.line(s, tuple(min(255, c + 45) for c in fill), (x + 8, y + 3), (x + w - 9, y + 3), 2)

    def panel(self, x, y, w, h, title: str = "") -> None:
        pg, s = self.pg, self.screen
        pg.draw.rect(s, (0, 0, 0), (x + 4, y + 6, w, h), border_radius=16)           # drop shadow
        pg.draw.rect(s, YEL, (x, y, w, h), border_radius=16)
        body = (x + 8, y + 48, w - 16, h - 56)
        pg.draw.rect(s, PANEL, body, border_radius=10)
        pg.draw.rect(s, YEL_DIM, body, 2, border_radius=10)
        r = self.text(title, 34, BLK, x + 36, y + 25, "midleft") if title else None
        cx0 = max(x + w - 130, r.right + 14 if r else 0)                             # caution cap, after the title
        if x + w - 34 - cx0 >= 24:
            cap = (cx0, y + 11, x + w - 34 - cx0, 26)
            self.hazard(cap[0], cap[1], cap[2], cap[3], 10)
            pg.draw.rect(s, BLK, cap, 2)
        for bx, by in ((x + 18, y + 24), (x + w - 18, y + 24), (x + 26, y + h - 24), (x + w - 26, y + h - 24)):
            self.bolt(bx, by)

    def bee(self, cx: int, cy: int) -> None:
        """A small cartoon bee for the header: our own drawing, not any maker's badge."""
        pg, s = self.pg, self.screen
        wings = pg.Surface((56, 40), pg.SRCALPHA)
        for r in ((2, 2, 26, 34), (24, 8, 26, 28)):
            pg.draw.ellipse(wings, (255, 255, 255, 190), r)
            pg.draw.ellipse(wings, BLK, r, 2)
        s.blit(wings, (cx - 28, cy - 42))
        body = pg.Rect(0, 0, 66, 40)
        body.center = (cx, cy)
        pg.draw.polygon(s, BLK, [(cx - 30, cy - 6), (cx - 46, cy), (cx - 30, cy + 6)])   # sting
        pg.draw.ellipse(s, YEL, body)
        s.set_clip(body)
        for dx in (-12, 6):
            pg.draw.rect(s, BLK, (cx + dx, cy - 20, 11, 40))
        s.set_clip(None)
        pg.draw.ellipse(s, BLK, body, 3)
        pg.draw.circle(s, BLK, (cx + 36, cy - 4), 14)                                     # head
        pg.draw.circle(s, INK, (cx + 41, cy - 8), 4)
        for tip in ((cx + 50, cy - 34), (cx + 60, cy - 28)):                              # feelers
            pg.draw.line(s, BLK, (cx + 38, cy - 16), tip, 3)
            pg.draw.circle(s, BLK, tip, 4)

    def draw_header(self) -> None:
        pg, s = self.pg, self.screen
        pg.draw.rect(s, YEL, (0, 0, W, 92))
        # the bumblebee band: one wide and one narrow black stripe, as round the tail of a 1969 muscle car
        pg.draw.rect(s, BLK, (600, 0, 66, 92))
        pg.draw.rect(s, BLK, (682, 0, 22, 92))
        self.hazard(0, 92, W, 12, 12)
        r = self.text("SUPER BEE", 72, BLK, 34, 48, "midleft")   # the rover's nickname; the app is still Rover Deck
        self.bee_at = ((r.right if r else 296) + 70, 50)
        self.bee(*self.bee_at)
        if not self.cfg.get("engine_fx", True):              # the sound tapped off: say so under the bee
            self.text("SOUND OFF", 26, BLK, self.bee_at[0] + 8, 70, "midtop")
        self.key(BOOST_RECT, OD_COL if self.boost else BLK)  # BOOST: lit orange while on
        bx, by, bw, bh = BOOST_RECT
        self.text("BOOST", 34, BLK if self.boost else YEL, bx + bw // 2, by + bh // 2, "center")
        self.key(DATA_RECT, BLK)                             # DATA page button (Y does the same)
        x, y, w, h = DATA_RECT
        label = {"main": "DATA", "data": "SCOPE"}.get(self.mode, "DASH")   # where a press goes next
        self.text(label, 34, YEL, x + w // 2, y + h // 2, "center")
        link = self.link
        if link.ok:
            label, col, lit = "LINK OK", GOOD, True
        elif not link.ever_ok and not link.err:
            label, col, lit = "CONNECTING", AMBER, int(time.monotonic() * 2) % 2 == 0     # blinks while it tries
        else:
            label, col, lit = "NO LINK", BAD, True
        # lamp on the right, lined up with the panels' right edge; label to its left; the address only when it fails
        self.lamp(W - 62, 46, col, lit)
        if link.ok:
            self.text(label, 34, BLK, W - 98, 46, "midright")
            return
        self.text(label, 34, BLK, W - 98, 33, "midright")
        host = "demo" if self.demo else (f"USB {self.cfg['serial_port']}" if self.cfg.get("serial_port") else self.cfg["host"])
        self.text(host, 26, BLK, W - 98, 66, "midright")

    def lamp(self, cx: int, cy: int, col, lit: bool = True, r: int = 15) -> None:
        """A dash indicator light in a chrome bezel; it glows when lit."""
        pg, s = self.pg, self.screen
        if lit:
            glow = pg.Surface((4 * r, 4 * r), pg.SRCALPHA)
            for i in range(6):
                pg.draw.circle(glow, col + (22,), (2 * r, 2 * r), 2 * r - i * r // 6)
            s.blit(glow, (cx - 2 * r, cy - 2 * r))
        pg.draw.circle(s, BLK, (cx + 1, cy + 3), r + 7)
        pg.draw.circle(s, CHROME_DK, (cx, cy), r + 6)
        pg.draw.circle(s, CHROME, (cx, cy), r + 4)
        pg.draw.circle(s, BLK, (cx, cy), r + 1)
        pg.draw.circle(s, col if lit else tuple(c // 4 for c in col), (cx, cy), r)
        if lit:
            pg.draw.circle(s, tuple(min(255, c + 90) for c in col), (cx, cy), r // 2)
        pg.draw.circle(s, (255, 255, 255), (cx - r // 3, cy - r // 3), max(2, r // 4))   # glass glint

    def draw(self) -> None:
        pg, s = self.pg, self.screen
        s.fill(BG)
        self.draw_header()
        if self.mode == "data":
            self.draw_data()
        elif self.mode == "scope":
            self.draw_scope()
        else:
            self.draw_battery()
            self.draw_drive()
            self.draw_controls()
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

    def segments(self, x: int, y: int, w: int, h: int, n: int, frac: float, col, vertical: bool = False) -> None:
        """A segmented meter: n cells, the first frac of them lit (from the bottom when vertical)."""
        gap = 4
        lit = round(max(0.0, min(1.0, frac)) * n)
        for i in range(n):
            if vertical:
                sh = (h - gap * (n - 1)) / n
                r = (x, round(y + h - (i + 1) * sh - i * gap), w, round(sh))
            else:
                sw = (w - gap * (n - 1)) / n
                r = (round(x + i * (sw + gap)), y, round(sw), h)
            self.pg.draw.rect(self.screen, col if i < lit else CHIP, r, border_radius=3)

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

    def draw_compass(self, x: int, y: int, w: int, h: int, heading) -> None:
        """Heading tape: the card slides under a fixed pointer, like an aircraft's heading indicator."""
        pg, s = self.pg, self.screen
        box = pg.Rect(x, y, w, h)
        pg.draw.rect(s, BLK, box, border_radius=8)
        cx = box.centerx
        if heading is None:
            self.text("NO DATA YET", 30, FAINT, cx, box.centery, "center")
            return
        k = 2.0                                        # px per degree: the tape shows about +-80 degrees
        s.set_clip(box.inflate(-6, -6))
        base = int(heading // 10) * 10
        for deg in range(base - 90, base + 100, 10):
            px = cx + (deg - heading) * k
            d = deg % 360
            major = d % 30 == 0
            pg.draw.line(s, INK if major else MUTED, (px, y + 6), (px, y + (20 if major else 13)), 2)
            if major:
                lab = {0: "N", 90: "E", 180: "S", 270: "W"}.get(d, str(d))
                self.text(lab, 30 if lab.isalpha() else 24, YEL if lab.isalpha() else INK, px, y + 24, "midtop")
        s.set_clip(None)
        pg.draw.polygon(s, YEL, [(cx, y + h - 22), (cx - 9, y + h - 6), (cx + 9, y + h - 6)])   # fixed pointer
        pg.draw.line(s, YEL, (cx, y + 4), (cx, y + 22), 3)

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

    def dial(self, cx: int, cy: int, r: int, dx: float, dy: float) -> None:
        """Stick gauge in a chrome bezel, like an old dash dial."""
        pg, s = self.pg, self.screen
        pg.draw.circle(s, (0, 0, 0), (cx + 3, cy + 5), r + 11)
        pg.draw.circle(s, CHROME_DK, (cx, cy), r + 11)
        pg.draw.circle(s, CHROME, (cx, cy), r + 8)
        pg.draw.arc(s, (250, 250, 245), (cx - r - 8, cy - r - 8, 2 * r + 16, 2 * r + 16), math.radians(95), math.radians(175), 4)
        pg.draw.circle(s, CHROME_DK, (cx, cy), r + 2)
        pg.draw.circle(s, BLK, (cx, cy), r)
        for i in range(24):
            t = math.radians(i * 15)
            r0 = r - (12 if i % 6 == 0 else 6)
            pg.draw.line(s, MUTED if i % 6 == 0 else FAINT, (cx + r0 * math.cos(t), cy + r0 * math.sin(t)),
                         (cx + (r - 2) * math.cos(t), cy + (r - 2) * math.sin(t)), 2)
        pg.draw.line(s, CHIP, (cx - r + 14, cy), (cx + r - 14, cy), 2)
        pg.draw.line(s, CHIP, (cx, cy - r + 14), (cx, cy + r - 14), 2)
        dot = (int(cx + dx * (r - 22)), int(cy + dy * (r - 22)))
        pg.draw.circle(s, YEL, dot, 18)
        pg.draw.circle(s, BLK, dot, 18, 3)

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
        for i, (k, d, on, b) in enumerate(self.control_rows()):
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

    # ---- DATA page (Y or the header's DATA button; driving carries on underneath)
    def status_chip(self) -> None:
        """The drive status and speed in the page's title bar (the DATA and SCOPE pages hide the DRIVE panel)."""
        col = {"DRIVING": GOOD, "OVERDRIVE": OD_COL, "NO LINK": BAD, "NO CONTROLLER": BAD}.get(
            self.status, GOOD if self.status.startswith("TRACK") else YEL)
        msg = f"{self.status}   {self.drive[0]:+.2f} m/s"
        tw = self.font(30).size(msg)[0]
        chip = self.pg.Rect(1096 - tw - 28, 115, tw + 28, 40)
        self.pg.draw.rect(self.screen, BLK, chip, border_radius=8)
        self.text(msg, 30, col, chip.centerx, chip.centery, "center")

    def draw_data(self) -> None:
        """A card per sensor group: the last 2 s above, the last 10 min below. Every field the rover reports."""
        self.panel(40, 110, 1200, 650, "DATA")
        self.status_chip()
        now = time.monotonic()
        for i, g in enumerate(GROUPS):
            self.draw_card(g, 56 + (i % 4) * 294, 166 + (i // 4) * 294, 284, 284, now)

    def draw_card(self, g, x: int, y: int, w: int, h: int, now: float) -> None:
        key, title, unit, nd, min_span, chans = g
        pg, s = self.pg, self.screen
        pg.draw.rect(s, BLK, (x, y, w, h), border_radius=8)
        self.text(title, 30, YEL, x + 10, y + 4)
        self.text(unit, 26, MUTED, x + w - 10, y + 6, "topright")
        lx, signed = x + 10, key not in ("v", "temp", "hdg")
        for ch, label, col in chans:                   # the latest reading of each channel, in its line's colour
            last = self.link.log.last(ch)
            val = (f"{last[1]:+.{nd}f}" if signed else f"{last[1]:.{nd}f}") if last and now - last[0] < 3.0 else "--"
            lx = self.text(f"{label} {val}".strip(), 26, col, lx, y + 36).right + 14
        self.draw_series(g, x + 6, y + 64, w - 12, 100, now, long=False)
        stamp, surf = self.long_cache.get(key, (None, None))
        if stamp != int(now) or surf is None:          # the 10 min graph moves 1 px per 2 s: redraw it once a second
            surf = pg.Surface((w - 12, 104))
            self.screen = surf
            try:
                self.draw_series(g, 0, 0, w - 12, 104, now, long=True)
            finally:
                self.screen = s
            self.long_cache[key] = (int(now), surf)
        s.blit(surf, (x + 6, y + 172))

    def draw_series(self, g, x: int, y: int, w: int, h: int, now: float, long: bool) -> None:
        """One graph: every channel of the group on a shared scale that fits the readings in view."""
        key, _, _, nd, min_span, chans = g
        pg, s = self.pg, self.screen
        span = LONG_S if long else SHORT_S
        pg.draw.rect(s, BLK, (x, y, w, h))
        pg.draw.rect(s, (28, 27, 23), (x, y, w, h), border_radius=6)
        log, series = self.link.log, {}
        for ch, _, _ in chans:
            pts = log.history(ch, now) if long else log.recent(ch, now)
            if not long and pts and now - pts[-1][0] < 1.5:
                pts.append((now, pts[-1][1]))          # hold the last reading up to now (volts come twice a second)
            series[ch] = pts
        vals = [v for pts in series.values() for t, v in pts if v is not None and now - t <= span]
        px0, px1, py0, py1 = x + 54, x + w - 4, y + 6, y + h - 6
        label = "10 min" if long else "2 s"
        if not vals:
            self.text("NO DATA YET", 26, FAINT, x + w // 2, y + h // 2, "center")
            return
        if long:
            lo, hi = fit_range(vals, min_span)
        else:
            lo, hi = self.data_views[key] = fit_range(vals, min_span, self.data_views.get(key))

        def at(t, v):
            return (px1 - (now - t) / span * (px1 - px0), py1 - (v - lo) / (hi - lo) * (py1 - py0))

        for frac in (0.0, 0.5, 1.0):
            gy = py1 - frac * (py1 - py0)
            pg.draw.line(s, CHIP, (px0, gy), (px1, gy), 1)
        s.set_clip(pg.Rect(px0, y + 2, px1 - px0, h - 4))
        for ch, _, col in chans:
            for run in runs(series[ch], wrap=ch in WRAPS, gap=0.0 if long else 1.5):
                pts = [at(t, v) for t, v in run]
                if len(pts) > 1:
                    pg.draw.lines(s, col, False, pts, 2)
                else:
                    pg.draw.circle(s, col, pts[0], 2)
        s.set_clip(None)
        self.text(f"{hi:.{nd}f}", 22, MUTED, x + 4, py0 - 2)
        self.text(f"{lo:.{nd}f}", 22, MUTED, x + 4, py1 - 20)
        self.text(label, 22, FAINT, x + 4, (py0 + py1) // 2, "midleft")   # in the gutter, clear of the lines

    # ---- SCOPE page: the rover's perception (Y twice, or the header button; driving carries on underneath)
    def card(self, x: int, y: int, w: int, h: int, title: str, right: str = "", col=MUTED) -> None:
        self.pg.draw.rect(self.screen, BLK, (x, y, w, h), border_radius=8)
        self.text(title, 30, YEL, x + 10, y + 4)
        if right:
            self.text(right, 26, col, x + w - 10, y + 6, "topright")

    def tof_rows(self) -> tuple:
        """The ToF rows the scope looks at: deck.json "tof_rows": [first, end], so rows that see the floor can go."""
        r = self.cfg.get("tof_rows")
        if isinstance(r, list) and len(r) == 2 and all(isinstance(v, int) for v in r) and 0 <= r[0] < r[1] <= 8:
            return (r[0], r[1])
        return (0, 8)

    def draw_scope(self) -> None:
        """What the rover perceives. In the middle, what is ahead from above and to scale (the plan), under a heading
        tape. Round it: the thermal camera, the ToF drive view, the light spectrum and the contact verdict. A tap on
        the ToF card opens it out over the whole page, with the plan beside it."""
        pg = self.pg
        now = time.monotonic()
        sn = self.link.senses
        tof, amg, spec, rad = (sn.get(k, now) for k in pc.KEYS)
        t = pc.orient(amg.get("t"), str(self.cfg.get("amg_flip", pc.AMG_FLIP))) if amg else None
        d = pc.orient(tof.get("d"), str(self.cfg.get("tof_flip", pc.TOF_FLIP))) if tof else None
        gz = self.link.gz if (self.link.gz is not None and now - self.link.gz_at < 1.0) else 0.0
        self.tof_steady.push(sn.last.get("tof", (None,))[0], d, now, self.tof_height(), self.tof_own(),
                             turning=abs(gz) > pc.TOF_TURN_DPS, pitch=self.tof_pitch())
        calm = self.tof_steady.view(now)                      # the frame steadied and eased: what the views draw
        zones = calm.zones if calm else None
        fix = self.track(d, t, rad, now)
        glide = self.heat_glide(t, now)
        heat, blob = None, fix["blob"]                        # the warm blob the tracker picked (not just the warmest)
        if blob:
            b = fix["bearing"] if (fix["thermal"] and fix["bearing"] is not None) else pc.bearing_of(blob["col"], pc.AMG_FOV)
            heat = {"col": blob["col"], "row": blob["row"], "c": blob["c"], "delta": blob["rise"], "bearing": b}
            if glide and glide.hot and abs(glide.col - blob["col"]) <= 1.5:   # the bearing line glides with the card
                heat.update(c=glide.peak, bearing=b + pc.bearing_of(glide.col, pc.AMG_FOV) - pc.bearing_of(blob["col"], pc.AMG_FOV))
        any_data = any((tof, amg, spec, rad))
        hdg, hdg_text = self.heading(now)
        if self.tof_big:
            self.draw_tof_big(calm, fix, heat, rad, any_data, now, hdg_text or "NO COMPASS")
            return
        self.panel(40, 110, 1200, 650, "PERCEPTION")
        self.status_chip()
        self.draw_thermal(60, 166, 276, 290, t, pc.hot_spot(t), glide, now)
        self.draw_depth(*TOF_RECT, calm, now)
        self.draw_light(944, 166, 276, 290, spec, now)
        self.draw_contact(*CONTACT_RECT, fix, rad, heat, zones, t, now)
        if hdg is None:
            pg.draw.rect(self.screen, BLK, (346, 166, 588, 76), border_radius=8)
            self.text("NO COMPASS", 30, FAINT, 640, 204, "center")
        else:
            self.draw_compass(346, 166, 588, 76, hdg)
        self.draw_plan(pg.Rect(346, 250, 588, 494), calm, fix, heat, rad, any_data, now, hdg_text)

    def glide(self, key: str, value, now: float, tau: float = 0.25):
        """A drawn number on its way to the one just read, so it slides instead of jumping (perception.ease). None
        forgets it: the next value starts where it is."""
        if value is None:
            self.glides.pop(key, None)
            return None
        shown, at = self.glides.get(key, (None, now))
        shown = pc.ease(shown, float(value), min(0.25, now - at), tau)
        self.glides[key] = (shown, now)
        return shown

    def appear(self, key: str, value, now: float, tau: float = 0.25) -> tuple:
        """glide() for a thing that comes and goes: (the number as drawn, 0..1 how much of it is there). It fades in
        when a value comes and out, where it last was, when the value goes; (None, 0.0) once it has gone."""
        shown, level, at = self.fades.get(key, (None, 0.0, now))
        dt = min(0.25, now - at)
        if value is None:
            level -= dt / pc.TOF_FADE_S
            if shown is None or level <= 0.0:
                self.fades.pop(key, None)
                return None, 0.0
        else:
            level, shown = min(1.0, level + dt / pc.TOF_FADE_S), pc.ease(shown, float(value), dt, tau)
        self.fades[key] = (shown, level, now)
        return shown, level

    def track(self, d, t, rad, now: float) -> dict:
        """The person tracker (person_track) fed with the newest readings, each used once (by its arrival time)."""
        sn = self.link.senses
        stamps = {}
        for k in ("tof", "amg", "rad"):
            hit = sn.last.get(k)
            if hit is not None:
                stamps[k] = hit[0]
        gz = self.link.gz if (self.link.gz is not None and now - self.link.gz_at < 1.0) else None
        if gz is not None:
            stamps["gz"] = self.link.gz_at                    # when that sample arrived: the tracker counts distinct ones
        return self.tracker.update(now, d=d, t=t, rad=rad, stamps=stamps, parked=self.still(), gz=gz,
                                   rows=self.tof_rows())

    def heading(self, now: float) -> tuple:
        """The compass heading if it is fresh, and the words for it: (degrees or None, "HDG 045° NE" or "")."""
        cp = self.link.compass
        if cp.heading is None or now - cp.at >= 2.0:
            return None, ""
        rose = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((cp.heading + 22.5) // 45) % 8]
        note = "" if cp.fits or self.cfg.get("mag_centre") else "  SPIN TO CAL"
        return cp.heading, f"HDG {cp.heading:03.0f}° {rose}{note}"

    def heat_glide(self, t, now: float):
        """The thermal picture for this 60 Hz frame (heat_flow.View): between readings, the last one blended and slid
        toward the newest. None without numpy or without a fresh frame."""
        if self.heat_flow is None:
            return None
        if t is None:
            self.heat_flow.reset()
            return None
        stamp = self.link.senses.last.get("amg", (None,))[0]
        self.heat_flow.push(stamp, t, 8, str(self.cfg.get("amg_flip", pc.AMG_FLIP)))
        return self.heat_flow.view(now)

    def draw_plan(self, area, calm, fix: dict, hot, rad, any_data: bool, now: float, foot: str = "") -> None:
        """What is ahead, from above and to scale, the rover at the bottom with its nose up. Green is open space out
        to each ToF column's nearest wall (a thick yellow bar); what lies behind a wall stays dark. The two white
        lines are the path the rover sweeps if it drives straight on, the red bar across them is where it ends, with
        the distance. Red patches are drops, dashes are things overhead. The radar's range is an arc across its beam
        (it has no bearing), the thermal hot spot a dashed bearing line. The view is 4 m, or 2 m once a wall is close.
        After a scan spin (hold A) the rover moves to the middle and the plan shows all round it, 4 m each way: what
        the spin saw in dimmer green and yellow, turning as the rover turns, with a bright green arc on the rim at each
        opening and how wide it is. The map goes once the rover has driven off the spot.
        calm is the ToF frame steadied and eased (perception.Steady): walls and the path's end slide to where they
        are read, and come and go by fading, so nothing flashes."""
        pg, s = self.pg, self.screen
        zones = calm.zones if calm else None
        walls = pc.tof_nearest(zones) or [None] * 8
        drawn = calm.walls if calm else [(None, 0.0)] * 8     # each column's wall as drawn: (metres, 0..1 there)
        self.plan_goal = pc.plan_range(min((z.x for z in walls if z), default=None), self.plan_goal)
        self.plan_m = self.glide("plan", self.plan_goal, now, 0.3)   # the zoom glides between the two
        pg.draw.rect(s, BLK, area, border_radius=8)
        inner = area.inflate(-8, -8)
        tail = 0.27                                           # metres kept behind the ToF, for the rover itself
        th = math.tan(math.radians(pc.TOF_FOV / 2))
        k = min(inner.h / (self.plan_m + tail), (inner.w / 2 - 4) / (self.plan_m * th))   # pixels per metre
        ox, oy = inner.centerx, inner.bottom - tail * k
        scan, reach = self.scan, pc.TOF_NONE_MM / 1000.0
        if scan:                                              # all round: the rover in the middle, 4 m each way
            k = (min(inner.w, inner.h) / 2 - 6) / reach
            ox, oy = inner.centerx, inner.centery
        top = (oy - inner.y) / k + 0.05                       # metres ahead at the top edge

        def at(x: float, y: float) -> tuple:
            return (ox + y * k, oy - x * k)

        def ray(b: float, r: float) -> tuple:
            """A point r metres out at bearing b (degrees right of the nose)."""
            return at(r * math.cos(math.radians(b)), r * math.sin(math.radians(b)))

        s.set_clip(inner)
        pg.draw.polygon(s, VIEW_FLOOR, [at(0, 0), at(top, -top * th), at(top, top * th)])   # the ToF's view: not known
        step = math.radians(pc.TOF_FOV / 8)
        ahead, what, said = (calm.ahead, calm.what, calm.said) if calm else (None, "", None)
        ways = []
        if scan:
            turn = self.scan_from - self.link.turned          # degrees the nose has turned clockwise since the scan began
            for i, r in enumerate(scan.bins):                 # what the spin saw: open space, and what ends it
                if r is not None:
                    b0, b1 = i * pc.SCAN_BIN - turn - 0.3, (i + 1) * pc.SCAN_BIN - turn + 0.3
                    pg.draw.polygon(s, OPEN, [at(0, 0), ray(b0, min(r, reach)), ray(b1, min(r, reach))])
                    if r < reach:
                        pg.draw.line(s, YEL_DIM, ray(b0, r), ray(b1, r), 4)
            ways = [] if self.scanning else scan.openings()
            for mid, span, across in ways:                    # the ways out: an arc on the rim, and how wide
                n = max(2, int(span / 5))
                pg.draw.lines(s, GOOD, False, [ray(mid - turn - span / 2 + span * j / n, reach * 0.985) for j in range(n + 1)], 7)
            for m in range(1, int(reach) + 1):
                pg.draw.circle(s, CHIP, (ox, oy), int(m * k), 1)
        if zones is not None:
            for c in range(8):                                # open space out to each column's nearest wall
                t0, t1 = math.tan(-4 * step + c * step), math.tan(-3 * step + c * step)
                xe = min(drawn[c][0], top)
                pg.draw.polygon(s, SEEN if any(zones[c::8]) else OPEN, [at(0, 0), at(xe, xe * t0), at(xe, xe * t1)])
        grid = 0.5 if (self.plan_goal <= pc.PLAN_NEAR_M and not scan) else 1.0
        for i in range(1, int(top / grid) + 1):               # a line across every half metre (every metre zoomed out)
            py = oy - i * grid * k
            if not scan:                                      # (all round: the rings are the scale)
                pg.draw.line(s, CHIP, (inner.x, py), (inner.right, py), 1)
            self.text(f"{i * grid:g} m", 22, FAINT, inner.x + 6, py - 2, "bottomleft")
        here = bool(rad and fix["radar"] and fix["mode"] == 0)   # presence mode: someone is in the beam, somewhere
        beam = tuple(int(c * (0.6 + 0.4 * math.sin(now * 4.0))) for c in OD_COL) if here else CHIP
        for side in (-1, 1):                                  # the radar's beam edges
            pg.draw.line(s, beam, at(0, 0), ray(side * pc.RAD_FOV / 2, top * 2), 3 if here else 1)
        for z, lv in (calm.drawn if calm else ()):
            if z.kind == "drop" and z.near < top:             # no floor where there should be some
                a, b, f = z.y0 / z.x, z.y1 / z.x, min(z.far, top)
                hole = [at(z.near, z.near * a), at(z.near, z.near * b), at(f, f * b), at(f, f * a)]
                pg.draw.polygon(s, mix(SEEN, HOLE, lv), hole)
                pg.draw.polygon(s, mix(SEEN, BAD, lv), hole, 2)
        over = pc.tof_nearest(zones, ("over",)) or [None] * 8
        thick = 8.0 / k
        for c in range(8):
            z, o = walls[c], over[c]
            if o and o.x < top and (z is None or o.x < z.x - 0.05):   # overhead, nearer than the wall: dashes
                for i in range(3):
                    y0, y1 = (o.y0 + (o.y1 - o.y0) * (i + f) / 3 for f in (0.15, 0.85))
                    pg.draw.line(s, MUTED, at(o.x, y0), at(o.x, y1), 3)
            wx, lv = drawn[c]
            if lv > 0.0 and wx < top:                         # the wall: a bar across its column, its face at wx
                y0, y1 = wx * math.tan(-4 * step + c * step), wx * math.tan(-3 * step + c * step)
                pg.draw.polygon(s, mix(SEEN, YEL, lv), [at(wx, y0), at(wx, y1), at(wx + thick, y1), at(wx + thick, y0)])
        hw = pc.PATH_HALF_M
        xe = top if ahead is None else min(ahead, top)
        for side in (-1, 1):                                  # the rover's own path
            pg.draw.line(s, INK, at(0, side * hw), at(xe, side * hw), 2)
        mark = None                                           # the contact, where both range and bearing are known
        both = fix["range"] is not None and fix["bearing"] is not None
        mr, mark_lv = self.appear("mark_m", fix["range"] if both else None, now)
        mb, _ = self.appear("mark_deg", fix["bearing"] if both else None, now)
        if mr is not None and mb is not None:                 # (it slides to a new place, and fades in and out)
            rim = (top - 0.05 - 30 / k) / max(0.3, math.cos(math.radians(mb)))
            mark = ray(mb, min(mr, rim))                      # past the top edge: held at the edge
        if ahead is not None and ahead < top:
            pg.draw.line(s, BAD, at(ahead, -hw), at(ahead, hw), 7)
            (lx, ly), side = at(ahead, hw), "midleft"
            lx += 12
            if mark and abs(mark[1] - ly) < 46:               # the contact is at the bar: keep clear of its label
                if mark[0] <= ox:
                    lx, side = min(at(ahead, -hw)[0] - 12, mark[0] - 34), "midright"
                else:
                    lx = max(lx, mark[0] + 34)
            words = "" if said is None else f"{said:.2f} m" + (" DROP" if what == "drop" else "")
            for dx, dy, col in ((1, 2, BLK), (0, 0, INK)):
                self.text(words, 34, col, lx + dx, ly + dy, side)

        rng = fix.get("radar_m", rad.get("range") if rad else None) if (fix["mode"] == 1 and fix["radar"]) else None
        rng, rng_lv = self.appear("radar", rng if isinstance(rng, (int, float)) else None, now)
        aim = hot.get("bearing", fix["bearing"]) if hot else None   # the hot spot's bearing
        if rng is not None and rng * math.cos(math.radians(pc.RAD_FOV / 2)) < top:   # range but no bearing: an arc
            pg.draw.lines(s, mix(VIEW_FLOOR, INK, rng_lv), False, [ray(b, rng) for b in range(-50, 51, 5)], 3)
        if hot:                                               # thermal: the hot spot's bearing, dashed
            heat, r0 = pc.heat_colour(0.78), 0.3
            rim = top / max(0.3, math.cos(math.radians(aim)))
            while r0 < rim:
                pg.draw.line(s, heat, ray(aim, r0), ray(aim, r0 + 9 / k), 3)
                r0 += 22 / k
        if mark is None and rng is not None and rng_lv >= 0.5:
            ly = max(inner.y + 30, oy - rng * k - 6)
            self.text(f"RADAR {rng:.1f} m", 26, INK, ox, ly, "midbottom")
        if mark:
            mx, my = int(mark[0]), int(mark[1])
            agree = fix.get("hold", fix["agree"])              # (a tracker holds the level, so the marks do not flicker)
            col = (FAINT, YEL, OD_COL, GOOD)[agree]
            for r in (16, 11):
                pg.draw.circle(s, BLK, (mx, my), max(1, round(r * mark_lv)))
            pg.draw.circle(s, INK, (mx, my), max(1, round(7 * mark_lv)))
            if agree >= 2 and both and mark_lv >= 0.5:        # two sensors agree: bracket it; three: locked on
                g = 20 + (0 if agree == 3 else int(3 * (1 + math.sin(now * 6.0))))
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    px, py = mx + sx * g, my + sy * g
                    pg.draw.lines(s, col, False, [(px - sx * 10, py), (px, py), (px, py - sy * 10)], 3)
            side = "midleft" if mx <= ox else "midright"
            lx = mx + (30 if mx <= ox else -30)
            for dx, dy, c2 in ((1, 2, BLK), (0, 0, INK)):
                if both and mark_lv >= 0.5:
                    self.text(f"{'~' if fix.get('range_src') == 'size' else ''}{fix['range']:.1f} m", 28, c2, lx + dx,
                              my - 10 + dy, side)
            if agree == 3 and both and mark_lv >= 0.5:
                self.text("LOCK", 24, GOOD, lx, my + 12, side)
        if hot:
            hx, hy = ray(aim, (top - 0.05 - 14 / k) / max(0.3, math.cos(math.radians(aim))))
            hx = min(max(hx, inner.x + 8), inner.right - 70)
            self.text(f"{pc.c_to_f(hot['c']):.0f}°F", 24, pc.heat_colour(0.85), hx + 8, hy, "midleft")

        for mid, span, across in ways:
            lx, ly = ray(mid - turn, reach * 0.84)
            lx, ly = min(max(lx, inner.x + 44), inner.right - 44), min(max(ly, inner.y + 44), inner.bottom - 60)
            for dx, dy, col in ((1, 2, BLK), (0, 0, GOOD)):
                self.text("OPEN" if across is None else f"{across:.1f} m", 26, col, lx + dx, ly + dy, "center")
        g = max(k, 110.0)                                     # the rover: to scale, but never too small to see
        for side in (-1, 1):                                  # four tyres, the body, its nose at the ToF
            for x0 in (-0.08, -0.18):
                pg.draw.rect(s, CHROME_DK, (ox + side * 0.074 * g - 0.011 * g, oy - x0 * g - 0.08 * g, 0.022 * g + 1,
                                            0.08 * g), border_radius=2)
        pg.draw.rect(s, YEL, (ox - 0.06 * g, oy, 0.12 * g + 1, 0.18 * g), border_radius=4)
        pg.draw.polygon(s, BLK, [(ox, oy + 0.02 * g), (ox - 0.035 * g, oy + 0.075 * g), (ox + 0.035 * g, oy + 0.075 * g)])
        s.set_clip(None)
        if foot:
            self.text(foot, 28, INK, inner.x + 8, inner.bottom - 4, "bottomleft")
        self.text("VIEW 4 m ALL ROUND" if scan else f"VIEW {self.plan_goal:g} m", 22, FAINT, inner.right - 8,
                  inner.bottom - 4, "bottomright")
        if self.scanning:
            self.text(f"SCANNING {min(360.0, scan.turned):.0f}°", 28, YEL, inner.right - 8, inner.bottom - 28, "bottomright")
        elif scan:
            words = "NO WAY OUT SEEN" if not ways else "OPEN ALL ROUND" if ways[0][2] is None else \
                f"{len(ways)} OPENING{'S' if len(ways) > 1 else ''}"
            self.text(f"SCAN: {words}", 24, GOOD if ways else MUTED, inner.right - 8, inner.bottom - 28, "bottomright")
        elif any_data:
            self.text("HOLD A: SCAN ALL ROUND", 22, FAINT, inner.right - 8, inner.bottom - 28, "bottomright")
        if not any_data:
            self.text("NO SENSOR DATA", 30, FAINT, ox, inner.centery, "center")
        elif rad and rad.get("mode") == 0:
            self.text("RADAR: PRESENCE MODE" + ("" if self.still() else ", STOP FOR RANGE"), 22, FAINT, inner.right - 8,
                      inner.bottom - 54, "bottomright")

    def draw_thermal(self, x: int, y: int, w: int, h: int, t, hot, glide, now: float) -> None:
        """The 8x8 thermal frame as a smooth picture, a crosshair on the warmest spot. Fahrenheit. glide: the frame
        in between readings (heat_glide), or None to draw the newest reading as it is."""
        pg, s = self.pg, self.screen
        n = 240
        ix, iy = x + (w - n) // 2, y + 40
        if t is None:
            self.card(x, y, w, h, "THERMAL")
            self.heat_view = None
            pg.draw.rect(s, (28, 27, 23), (ix, iy, n, n), border_radius=6)
            self.text(self.link.senses.why_not("amg", now), 26, FAINT, ix + n // 2, iy + n // 2, "center")
            return
        lo, hi = min(t), max(max(t), min(t) + 4.0)             # at least 4 C across, so an empty room stays dark
        if self.heat_view:
            plo, phi = self.heat_view
            lo, hi = min(plo + 0.15 * (lo - plo), lo), max(phi + 0.15 * (hi - phi), hi)
        self.heat_view = (lo, hi)
        self.card(x, y, w, h, "THERMAL", f"{pc.c_to_f(min(t)):.0f} to {pc.c_to_f(max(t)):.0f}°F")
        if glide is not None:                                  # in between readings: a new picture every frame
            px_rgb = heat_flow.rgb(glide.img, lo, hi)
            pic = pg.image.frombuffer(px_rgb.tobytes(), (px_rgb.shape[1], px_rgb.shape[0]), "RGB")
            s.blit(pg.transform.smoothscale(pic, (n, n)), (ix, iy))
            col, row, peak, warm = glide.col, glide.row, glide.peak, glide.hot
        else:
            stamp = self.link.senses.last.get("amg", (None,))[0]
            if self.heat_img[0] != stamp or self.heat_img[1] is None:
                small = pg.Surface((8, 8))
                for i, v in enumerate(t):
                    small.set_at((i % 8, i // 8), pc.heat_colour((v - lo) / (hi - lo)))
                self.heat_img = (stamp, pg.transform.smoothscale(small, (n, n)))
            s.blit(self.heat_img[1], (ix, iy))
            if hot:
                col, row, peak, warm = hot["col"], hot["row"], hot["c"], True
            else:
                i = t.index(max(t))
                col, row, peak, warm = i % 8, i // 8, t[i], False
        pg.draw.rect(s, YEL_DIM, (ix - 1, iy - 1, n + 2, n + 2), 2)
        self.cell_mark(ix, iy, n, col, row, f"{pc.c_to_f(peak):.0f}°F", INK if warm else MUTED)

    def cell_mark(self, ix: int, iy: int, n: int, col: float, row: float, label: str, mark, room: int = 70,
                  plate: bool = False) -> None:
        """A crosshair on one spot of an 8x8 picture (n pixels square at ix, iy; col and row 0..7, fractions allowed)
        and a label beside it, on the side with `room` pixels to spare. plate: the label stands on a black plate, for
        a picture that is white round the spot."""
        pg, s = self.pg, self.screen
        px, py = int(ix + (col + 0.5) / 8 * n), int(iy + (row + 0.5) / 8 * n)
        s.set_clip(pg.Rect(ix, iy, n, n))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pg.draw.line(s, BLK, (px + dx * 9, py + dy * 9), (px + dx * 24, py + dy * 24), 5)
            pg.draw.line(s, mark, (px + dx * 9, py + dy * 9), (px + dx * 24, py + dy * 24), 2)
        pg.draw.circle(s, mark, (px, py), 9, 2)
        s.set_clip(None)
        left = px > ix + n - room                              # the label goes where there is room
        lx, ly = (px - 14 if left else px + 14), (py + 30 if py < iy + 40 else py - 22)
        anchor = "midright" if left else "midleft"
        if plate:
            r = self.font(28).render(label, True, INK).get_rect(**{anchor: (lx, ly)})
            pg.draw.rect(s, BLK, r.inflate(12, 2), border_radius=4)
        for ox, oy, c2 in ((1, 2, BLK), (0, 0, INK)):
            self.text(label, 28, c2, lx + ox, ly + oy, anchor)

    def tof_height(self) -> float:
        """The ToF's height above the floor: deck.json "tof_height_m", else the default. It decides which returns are
        the floor."""
        v = self.cfg.get("tof_height_m")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 0.5 else pc.TOF_HEIGHT_M

    def tof_pitch(self) -> float:
        """How far above level the ToF looks: deck.json "tof_pitch_deg", else the default (0: level; 15 on the leaned
        hood). It decides which rows look at the floor."""
        v = self.cfg.get("tof_pitch_deg")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and -30.0 <= v <= 45.0 else pc.TOF_PITCH_DEG

    def tof_own(self) -> float:
        """ToF returns nearer than this are taken as the rover itself: deck.json "tof_self_m", else the default."""
        v = self.cfg.get("tof_self_m")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 0.5 else pc.TOF_SELF_M

    def draw_depth(self, x: int, y: int, w: int, h: int, calm, now: float) -> None:
        """The ToF card: the 8x8 frame as a smooth picture of distance, like the thermal card beside it but in greys:
        white is nearest, black is furthest, and black too where a zone read nothing or read the rover's own nose
        (perception.depth_shade; the scale is fixed, so a thing coming nearer gets brighter). It is drawn from the
        steadied frame, each zone's grey eased to it, so it does not flash. A crosshair marks the nearest thing in the way with its distance; the
        header says how far the rover's path is open. A tap opens the drive view out (draw_tof_big)."""
        pg, s = self.pg, self.screen
        n = 230
        ix, iy = x + (w - n) // 2, y + 40
        if calm is None:
            self.card(x, y, w, h, "ToF DEPTH")
            self.depth_px = None
            pg.draw.rect(s, (28, 27, 23), (ix, iy, n, n), border_radius=6)
            self.text(self.link.senses.why_not("tof", now), 26, FAINT, ix + n // 2, iy + n // 2, "center")
            return
        said, what = calm.said, calm.what
        if said is None:
            self.card(x, y, w, h, "ToF DEPTH", "OPEN", GOOD)
        else:
            self.card(x, y, w, h, "ToF DEPTH", f"{'DROP ' if what == 'drop' else ''}{said:.2f} m", BAD if what == "drop" else INK)
        goal = [pc.depth_shade(z.x * 1000.0) if z and z.kind != "self" else 0.0 for z in calm.zones]
        was, at = self.depth_px or (goal, now)
        px = [pc.ease(a, b, min(0.25, now - at), pc.TOF_FADE_S) for a, b in zip(was, goal)]
        self.depth_px = (px, now)
        key = tuple(int(v * 255) for v in px)
        if self.depth_img[0] != key:
            small = pg.Surface((8, 8))
            for i, v in enumerate(key):
                small.set_at((i % 8, i // 8), (v, v, v))
            self.depth_img = (key, pg.transform.smoothscale(small, (n, n)))
        s.blit(self.depth_img[1], (ix, iy))
        pg.draw.rect(s, YEL_DIM, (ix - 1, iy - 1, n + 2, n + 2), 2)
        walls = [i for i, z in enumerate(calm.zones) if z and z.kind == "wall"]
        if not walls:                                          # nothing in the way: nothing to mark
            self.glide("depth_col", None, now)
            self.glide("depth_row", None, now)
            return
        i = min(walls, key=lambda j: calm.zones[j].x)
        self.cell_mark(ix, iy, n, self.glide("depth_col", i % 8, now), self.glide("depth_row", i // 8, now),
                       f"{calm.zones[i].x:.2f} m", INK, room=100, plate=True)

    def draw_tof_big(self, calm, fix: dict, hot, rad, any_data: bool, now: float, foot: str) -> None:
        """The ToF card opened out between the two caution tapes: the drive view on the left, the plan on the right."""
        pg, s = self.pg, self.screen
        x, y, w, h = BIG_RECT
        pg.draw.rect(s, BLK, BIG_RECT, border_radius=12)
        r = self.text("ToF DEPTH", 34, YEL, x + 16, y + 6)
        self.text("TAP TO CLOSE", 24, FAINT, (r.right if r else x + 190) + 18, y + 16)
        self.status_chip()
        view = pg.Rect(x + 8, y + 52, 652, h - 60)
        if calm is None:
            self.text(self.link.senses.why_not("tof", now), 34, FAINT, view.centerx, view.centery, "center")
        else:
            self.drive_scene(view, calm, True)
        pg.draw.rect(s, CHIP, view, 1, border_radius=6)
        self.draw_plan(pg.Rect(view.right + 8, view.y, x + w - 16 - view.right, view.h), calm, fix, hot, rad, any_data,
                       now, foot)
        pg.draw.rect(s, YEL_DIM, BIG_RECT, 2, border_radius=12)

    def drive_scene(self, area, calm, big: bool) -> None:
        """The ToF's frame as the driver would see it from a seat raised just behind the rover, in perspective: the
        floor runs away to a horizon with a line across every half metre, and each zone's return stands on it where
        it is, as a block one zone wide. Near things are big and far things small; a little dimmer with distance, in
        one colour. Solid blocks are in the way. Hollow ones are overhead. Green floor has been seen, a red patch is a
        drop. The two white lines are the path the rover sweeps if it drives straight on; the red bar is where it
        ends, with the distance. Returns from the rover's own nose are left out.
        calm is the frame steadied and eased (perception.Steady): a block slides to where it is read, rises out of the
        floor when it comes and sinks back when it goes; floor and drops fade in and out."""
        pg, s = self.pg, self.screen
        ahead, what, said = calm.ahead, calm.what, calm.said
        f_px = area.h / 1.48                                  # focal length: the view runs 0.70 below centre, 0.78 above
        cx, cy = area.centerx, area.y + 0.78 * f_px
        th = math.tan(math.radians(pc.TOF_FOV / 2))
        far = pc.TOF_NONE_MM / 1000.0

        def at(x: float, y: float, z: float = 0.0) -> tuple:
            v = pc.drive_view((x, y, z))
            return (cx + v[0] * f_px, cy - v[1] * f_px) if v else (cx, area.bottom + 999.0)

        def face(col, pts: list, edge=None, width: int = 1) -> None:
            pg.draw.polygon(s, col, pts)
            if edge:
                pg.draw.polygon(s, edge, pts, width)

        s.set_clip(area)
        hy = cy - math.tan(math.radians(pc.VIEW_CAM[2])) * f_px   # the horizon
        pg.draw.rect(s, VIEW_DARK, (area.x, hy, area.w, area.bottom - hy))
        pg.draw.polygon(s, VIEW_FLOOR, [at(0, 0), at(far * 4, -far * 4 * th), at(far * 4, far * 4 * th)])
        pg.draw.line(s, CHIP, (area.x, hy), (area.right, hy), 1)
        last = None
        for i in range(1, 9):                                 # a line across the floor every half metre
            m, whole = i * 0.5, i % 2 == 0
            a, b = at(m, -m * th), at(m, m * th)
            pg.draw.line(s, YEL_DIM if whole else CHIP, a, b, 2 if (whole and big) else 1)
            if (whole or big) and (last is None or last - a[1] >= (24 if big else 15)):
                self.text(f"{m:g} m", 24 if big else 18, MUTED if whole else FAINT, a[0] - 6, a[1], "midright")
                last = a[1]
        drop_at = None
        for z, lv in calm.drawn:                              # the floor it has seen, and where there is none
            if z.kind not in ("floor", "drop"):
                continue
            a, b, n = z.y0 / z.x, z.y1 / z.x, z.near
            f = min(z.far, far) if (z.kind == "drop" or z.far < far) else min(far, max(z.x, n * 1.15))
            pts = [at(n, n * a), at(n, n * b), at(f, f * b), at(f, f * a)]
            if z.kind == "floor":
                face(mix(VIEW_FLOOR, SEEN, lv), pts, mix(VIEW_FLOOR, SEEN_EDGE, lv))
            else:
                face(mix(VIEW_FLOOR, HOLE, lv), pts, mix(VIEW_FLOOR, BAD, lv), 2)
                if lv >= 0.5 and (drop_at is None or n < drop_at[0]):
                    drop_at = (n, at((n + f) / 2, (n + f) / 2 * (a + b) / 2))
        hw = pc.PATH_HALF_M
        xe = far if ahead is None else ahead
        for side in (-1, 1):                                  # the rover's own path
            pg.draw.line(s, INK, at(0, side * hw), at(xe, side * hw), 3 if big else 2)
        blocks = [(z, lv) for z, lv in calm.drawn if z.kind in ("wall", "over")]
        for z, lv in sorted(blocks, key=lambda b: (-b[0].x, -b[0].z1)):
            lit = 0.32 + 0.68 * math.exp(-z.x / 1.3)          # furthest first; dimmer with distance
            if z.kind == "wall":                              # a wall stands on the floor (and rises out of it)
                top = z.z1 * lv
                pts = [at(z.x, z.y0), at(z.x, z.y1), at(z.x, z.y1, top), at(z.x, z.y0, top)]
                face(tuple(int(c * lit) for c in YEL), pts, BLK)
                pg.draw.line(s, INK, pts[0], pts[1], 3 if big else 2)   # where it meets the floor
            else:                                             # overhead hangs (and fades in)
                pts = [at(z.x, z.y0, z.z0), at(z.x, z.y1, z.z0), at(z.x, z.y1, z.z1), at(z.x, z.y0, z.z1)]
                face(tuple(int(c * lit * 0.22 * lv) for c in YEL), pts, tuple(int(c * lit * 0.75 * lv) for c in YEL))
        if ahead is not None:                                 # where the path ends
            a, b = at(ahead, -hw), at(ahead, hw)
            pg.draw.line(s, BAD, a, b, 8 if big else 5)
            for dx, dy, col in ((1, 2, BLK), (0, 0, INK)):
                self.text("" if said is None else f"{said:.2f} m", 44 if big else 26, col,
                          b[0] + (14 if big else 8) + dx, b[1] + dy, "midleft")
        if drop_at and big:
            self.text("DROP", 30, INK, drop_at[1][0], drop_at[1][1], "center")

        for x0, x1 in ((0.0, -0.08), (-0.10, -0.18)):         # the rover from behind: front tyres, rear tyres, body
            for side in (-1, 1):
                y0, y1 = side * 0.063, side * 0.085
                face((44, 43, 39), [at(x0, y0, 0.08), at(x0, y1, 0.08), at(x1, y1, 0.08), at(x1, y0, 0.08)], BLK)
                face((28, 27, 25), [at(x1, y0, 0.0), at(x1, y1, 0.0), at(x1, y1, 0.08), at(x1, y0, 0.08)], BLK)
        face(YEL_DIM, [at(-0.18, -0.06, 0.03), at(-0.18, 0.06, 0.03), at(-0.18, 0.06, 0.10), at(-0.18, -0.06, 0.10)], BLK)
        face(YEL, [at(-0.18, -0.06, 0.10), at(-0.18, 0.06, 0.10), at(0.0, 0.06, 0.10), at(0.0, -0.06, 0.10)], BLK)
        face(BLK, [at(-0.075, -0.06, 0.10), at(-0.075, 0.06, 0.10), at(-0.045, 0.06, 0.10), at(-0.045, -0.06, 0.10)])
        sx, sy = at(0.0, 0.0, self.tof_height())
        pg.draw.circle(s, INK, (int(sx), int(sy)), 5 if big else 3)
        s.set_clip(None)
        if not big:
            return
        if said is None:
            cap, val, col = "PATH", "OPEN", GOOD
        else:
            cap, val, col = ("DROP AHEAD", f"{said:.2f} m", BAD) if what == "drop" else ("AHEAD", f"{said:.2f} m", INK)
        self.text(cap, 28, MUTED, area.x + 16, area.bottom - 112)
        self.text(val, 84, col, area.x + 14, area.bottom - 92)
        key = ((YEL, BLK, "IN THE WAY"), (tuple(int(c * 0.22) for c in YEL), YEL_DIM, "OVERHEAD"),
               (SEEN, SEEN_EDGE, "FLOOR SEEN"), (HOLE, BAD, "DROP"))
        for i, (fill, edge, label) in enumerate(key):
            ky = area.bottom - 100 + i * 24
            pg.draw.rect(s, fill, (area.right - 150, ky, 22, 16))
            pg.draw.rect(s, edge, (area.right - 150, ky, 22, 16), 1)
            self.text(label, 20, MUTED, area.right - 122, ky + 8, "midleft")

    def draw_light(self, x: int, y: int, w: int, h: int, sp, now: float) -> None:
        """The AS7341 as a stacked histogram: the eight colour bands stacked in one column in their own colours, each
        as tall as its share of the light (415 nm at the bottom, 680 nm at the top), the shares listed beside it, and
        clear and near-infrared as two reference bars against full scale. A swatch shows the light's overall colour."""
        pg, s = self.pg, self.screen
        self.card(x, y, w, h, "LIGHT")
        if sp is None:
            self.text(self.link.senses.why_not("as", now), 26, FAINT, x + w // 2, y + h // 2 + 16, "center")
            return
        num = lambda k: sp.get(k) if isinstance(sp.get(k), (int, float)) else 0
        rgb = pc.spectrum_rgb(sp)
        if rgb:
            pg.draw.rect(s, rgb, (x + w - 78, y + 8, 66, 24), border_radius=6)
            pg.draw.rect(s, INK, (x + w - 78, y + 8, 66, 24), 2, border_radius=6)
        g = sp.get("g")
        gain = f"GAIN {0.5 * 2 ** g:g}x" if isinstance(g, int) else ""
        full = num("max") or 18000
        top = max(max(num(k) for k, _, _ in pc.CHANNELS), 1)
        if sp.get("sat"):
            self.text(f"{gain}   SATURATED", 24, BAD, x + 12, y + 42)
        else:
            self.text(f"{gain}   {100 * top / full:.0f}% OF FULL SCALE", 24, MUTED, x + 12, y + 42)
        tall, sy = 184, y + 72                                # the stack and its legend share these 184 px
        sx, sw = x + 14, 84
        pg.draw.rect(s, (28, 27, 23), (sx, sy, sw, tall), border_radius=4)
        shares = pc.spectrum_shares(sp)
        if shares is not None:                                # (a reading a second: the stack slides between them)
            shares = [self.glide(f"light{i}", v, now, 0.3) for i, v in enumerate(shares)]
        if shares is None:
            self.text("DARK", 26, FAINT, sx + sw // 2, sy + tall // 2, "center")
        else:
            edge = float(sy + tall)                           # stacked from the bottom: violet first, red on top
            for (key, label, col), share in zip(pc.CHANNELS[:8], shares):
                y1, edge = edge, edge - share * tall
                seg = pg.Rect(sx, round(edge), sw, max(1, round(y1) - round(edge)))
                pg.draw.rect(s, col, seg)
                pg.draw.line(s, tuple(min(255, c2 + 90) for c2 in col), (sx + 3, seg.y + 1), (sx + sw - 4, seg.y + 1), 1)
                pg.draw.line(s, BLK, (sx, seg.bottom - 1), (sx + sw - 1, seg.bottom - 1), 1)
            pg.draw.rect(s, YEL_DIM, (sx - 1, sy - 1, sw + 2, tall + 2), 2)
        lx, row = sx + sw + 12, tall / 8                      # legend, in the stack's order: 680 at the top
        for i, (key, label, col) in enumerate(reversed(pc.CHANNELS[:8])):
            yy = round(sy + (i + 0.5) * row)
            pg.draw.rect(s, col, (lx, yy - 7, 12, 14), border_radius=3)
            self.text(label, 22, MUTED, lx + 18, yy, "midleft")
            if shares is not None:
                self.text(f"{100 * shares[7 - i]:.0f}%", 22, INK, lx + 88, yy, "midright")
        for i, (key, label, col) in enumerate(pc.CHANNELS[8:]):   # clear and NIR: how bright, against full scale
            bx = x + w - 62 + i * 32
            pg.draw.rect(s, (28, 27, 23), (bx, sy, 18, tall), border_radius=3)
            bar = max(3, round(tall * self.glide(f"light-{key}", min(1.0, num(key) / full), now, 0.3)))
            pg.draw.rect(s, col, (bx, sy + tall - bar, 18, bar), border_radius=3)
            self.text(label, 20, FAINT, bx + 9, sy + tall + 6, "midtop")
        self.text("nm, SHARE OF COLOUR", 20, FAINT, sx, sy + tall + 6)

    def draw_contact(self, x: int, y: int, w: int, h: int, fix: dict, rad, hot, d, t, now: float) -> None:
        """What the sensors add up to: how many agree, the range, and each sensor's own word. The key in its top
        right corner is the tracking spin (a tap anywhere on the card: toggle_track): off, the seconds to its next
        burst, or what the burst is doing; the small line under the motion says what the last burst came to."""
        pg, s = self.pg, self.screen
        sn = self.link.senses
        n = fix.get("hold", fix["agree"])                     # the level is held HOLD_S, so it does not flicker
        col = (FAINT, YEL, OD_COL, GOOD)[n]
        self.card(x, y, w, h, "CONTACT")
        tsp = self.tspin
        due = tsp.due_in(now)
        word = "TRACK OFF" if not tsp.on else f"TRACK {math.ceil(due):.0f} s" if due is not None else \
            {ts.TURN: "TURNING", ts.LOOK: "LOOKING", ts.CREEP: "MOVING"}.get(tsp.phase, "TRACK ON")
        pg.draw.rect(s, GOOD if tsp.on else CHIP, (x + w - 136, y + 5, 128, 28), border_radius=6)
        self.text(word, 24, BLK if tsp.on else INK, x + w - 72, y + 19, "center")
        if tsp.on:
            pg.draw.rect(s, GOOD, (x, y, w, h), 2, border_radius=8)
        self.lamp(x + 32, y + 68, col if n else MUTED, n > 0, r=11)
        self.text(fix["level"], 40, col, x + 62, y + 69, "midleft")
        self.text(f"{fix['agree']} OF 3 AGREE", 22, col if n else MUTED, x + w - 12, y + 108, "midright")
        if fix["range"] is not None:
            approx = "~" if fix.get("range_src") == "size" else ""   # from the warm blob's width: rough
            self.text(f"{approx}{fix['range']:.1f} m", 64, INK, x + 14, y + 96)
            self.text(fix.get("range_src", "").upper(), 22, FAINT, x + w - 12, y + 130, "midright")
        elif fix.get("last_range") is not None and fix.get("seen_s") is not None:
            self.text(f"{fix['last_range']:.1f} m", 64, FAINT, x + 14, y + 96)
        else:
            self.text("-- m", 64, FAINT, x + 14, y + 96)
        people = fix.get("people", 0)
        self.text(fix["what"] + (f"  ({people} WARM)" if people > 1 else ""), 28, col, x + 14, y + 145)
        self.text(fix["motion"], 26, INK, x + 14, y + 170)
        said = tsp.note if tsp.on else tsp.why                # the tracking spin's word, else the tracker's own
        if said:
            self.text("TRACK: " + said, 20, GOOD if tsp.on else AMBER, x + 14, y + 191)
        elif fix.get("note"):
            self.text(fix["note"], 20, FAINT, x + 14, y + 191)
        if rad is None:
            radar = sn.why_not("rad", now)
        elif not fix.get("parked", True):
            radar = "PAUSED"
        elif rad.get("mode") == 1:
            radar = f"{fix['radar_m']:.2f} m" if (fix["radar"] and fix.get("radar_m") is not None) else "CLEAR"
        else:
            radar = "PRESENT" if fix["radar"] else "NOBODY"
        if t is None:
            thermal = sn.why_not("amg", now)
        else:
            thermal = f"{pc.c_to_f(hot['c']):.0f}°F  +{hot['delta'] * 1.8:.0f}" if hot else "NO HOT SPOT"
        if d is None:
            tof = sn.why_not("tof", now)
        else:
            tof = f"{fix['tof_m']:.2f} m" if fix["tof_m"] is not None else "CLEAR"
        for i, (label, val, on) in enumerate((("RADAR", radar, fix["radar"]), ("THERMAL", thermal, fix["thermal"]),
                                             ("ToF", tof, fix["tof"]))):
            yy = y + 216 + i * 24
            pg.draw.circle(s, BLK, (x + 22, yy), 9)
            pg.draw.circle(s, GOOD if on else CHIP, (x + 22, yy), 7)
            self.text(label, 24, MUTED, x + 40, yy, "midleft")
            self.text(val, 24, INK if on else MUTED, x + w - 12, yy, "midright")

    def dim(self) -> None:
        shade = self.pg.Surface((W, H), self.pg.SRCALPHA)
        shade.fill((0, 0, 0, 180))
        self.screen.blit(shade, (0, 0))

    def field_box(self, i: int) -> None:
        x, y, w, h = FIELD_RECTS[i]
        sel = self.field == i
        self.key((x, y, w, h), YEL if sel else CHIP)
        lo, hi = ("<", ">") if i in CYCLE_FIELDS else ("-", "+")   # tap the ends to step
        col = BLK if sel else FAINT
        self.text(lo, 28, col, x + 9, y + h // 2, "midleft")
        self.text(hi, 28, col, x + w - 9, y + h // 2, "midright")

    def button(self, rect, label: str, primary: bool) -> None:
        self.key(rect, YEL if primary else CHIP)
        x, y, w, h = rect
        self.text(label, 34, BLK if primary else INK, x + w // 2, y + h // 2, "center")

    def draw_settings(self) -> None:
        pg, s = self.pg, self.screen
        self.dim()
        self.hazard(200, 90, 880, 620, 26)
        pg.draw.rect(s, BG, (214, 104, 852, 592))
        self.text("SETTINGS", 48, YEL, 240, 120)
        usb = bool(self.edit["port"])
        self.text("Wi-Fi address", 34, MUTED, 240, 176)      # greyed while USB is chosen
        for i, o in enumerate(self.edit["ip"]):
            x = 240 + i * 150
            sel = self.field == i
            self.field_box(i)
            self.text(str(o), 48, (BLK if sel else FAINT) if usb else (BLK if sel else INK), x + 60, 255, "center")
        for j, (label, val) in enumerate((("Max speed", f"{self.edit['linear']:.2f} m/s"),
                                          ("Max turn", f"{self.edit['angular']:.1f} rad/s"))):
            sel = self.field == 4 + j
            x, _, w, _ = FIELD_RECTS[4 + j]
            self.text(label, 34, MUTED, x, 306)
            self.field_box(4 + j)
            self.text(val, 40, BLK if sel else INK, x + w // 2, 385, "center")
        self.text("Link", 34, MUTED, 240, 436)
        self.field_box(6)
        self.text(f"USB  {self.edit['port']}" if usb else "Wi-Fi", 40, BLK if self.field == 6 else INK, 460, 515, "center")
        self.text("Power", 34, MUTED, 700, 436)
        self.field_box(7)
        self.text("Charger" if self.edit["power"] == "adapter" else "Cells", 40, BLK if self.field == 7 else INK, 870, 515, "center")
        self.text("Floor", 34, MUTED, 800, 306)
        self.field_box(8)
        self.text(self.edit["floor"].capitalize(), 40, BLK if self.field == 8 else INK, 920, 385, "center")
        self.button(SAVE_RECT, "A   SAVE", True)
        self.button(CANCEL_RECT, "B   CANCEL", False)

    def draw_warning(self) -> None:
        pg, s = self.pg, self.screen
        self.dim()
        self.hazard(240, 200, 800, 400, 26)
        pg.draw.rect(s, YEL, (256, 216, 768, 368))
        pg.draw.rect(s, BLK, (256, 216, 768, 368), 4)
        self.text("BEFORE YOU DRIVE", 52, BLK, 640, 238, "midtop")
        for i, line in enumerate(("First test: wheels OFF the ground.", "LT/RT: go.   Let go or B: stop.",
                                  "Keep it in sight and in Wi-Fi range.")):
            self.text(line, 40, BLK, 640, 318 + i * 60, "midtop")
        pg.draw.rect(s, BLK, WARN_OK_RECT)
        self.text("A   OK", 40, YEL, 640, WARN_OK_RECT[1] + 30, "center")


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
    ap.add_argument("--scenario", default="main", choices=["main", "settings", "nolink", "warning", "stopped", "usbpower", "adapter", "data", "scope", "tof", "scan", "track"])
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
        link = Link(lambda: DemoTransport(fail=fail, v=volts))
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
                link.log = log
    else:
        link = Link(make_factory(cfg))

    def open_pad():
        if pygame.joystick.get_count():
            return RealPad(pygame.joystick.Joystick(0), cfg["layout"], 0)
        return None

    pad = open_pad() or (DemoPad(active=args.scenario in ("main", "stopped")) if demo else None)
    app = App(pygame, screen, cfg, link, pad, demo)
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
            if args.shot and frames >= (150 if args.scenario in ("scope", "tof", "scan", "track") else 40):   # the scope waits for its readings
                pygame.image.save(screen, args.shot)
                print(f"saved {args.shot} status={app.status!r} link_ok={link.ok} err={link.err!r} drive={app.drive}")
                break
            clock.tick(60)
    finally:
        link.set_drive(0.0, 0.0)
        link.close(final=app.final_commands())
        if app.sound:
            app.sound.close()
        pygame.quit()
        if slog:
            slog.close()


if __name__ == "__main__":
    main()
