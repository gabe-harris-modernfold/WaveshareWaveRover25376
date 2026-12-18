"""Rover Deck: full-screen Steam Deck controller for the WAVE ROVER.

Spec: docs/project/deck-app-spec.md. Hold RB to drive, B to stop, View (Back) for settings, hold Start to quit.

  python deck/rover_deck.py                 # fullscreen, uses ~/.config/wave-rover/deck.json
  python deck/rover_deck.py --windowed      # window on a PC
  python deck/rover_deck.py --demo          # fake rover and fake pad, no hardware
  python deck/rover_deck.py --demo --shot out.png --scenario settings   # render one frame headless
"""
import argparse
import json
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "local"))
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

from gamepad_map import (LAYOUTS, TRIGGER_ON, layout_from_sdl, point_and_squeeze, speed_scale,  # noqa: E402
                         squeeze_frac, sticks_to_twist, trigger01)
from wave_rover import HttpTransport, Rover, SerialTransport  # noqa: E402
from wave_rover import commands as c  # noqa: E402

W, H = 1280, 800
CONFIG_PATH = Path.home() / ".config" / "wave-rover" / "deck.json"
DEFAULTS = {"host": "192.168.4.1", "serial_port": "", "linear": 0.15, "angular": 2.5,
            "layout": "linux" if sys.platform.startswith("linux") else "windows", "ack_warning": False,
            "power": "cells", "sticks": "two"}
LINK_TIMEOUT_S = 3.0
POLL_S = 1.0
FAILSAFE_MS = 1000          # firmware heartbeat (T:136), allowed range 200..3000 (c.heartbeat checks)
LOW_V, WARN_V = 10.2, 10.8   # 3S pack, ~3.4 / 3.6 V per cell (rough)
NO_BATT_V = 6.0               # a 3S pack never reads this low; USB power alone reads ~0.6 V (bench 2026-12-18)
# The charger jack and the cells feed the same rail, so `v` cannot tell them apart (12.38 V steady from the
# 12.6 V charger with no cells, bench 2026-12-18). The user says which in Settings: "cells" or "adapter".
POWER_CHOICES = ("cells", "adapter")
STICK_CHOICES = ("two", "one")   # "one": squeeze LT (or RT) to go, harder is faster; the left stick points the way
DPAD = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}
BUTTONS = ("a", "b", "x", "y", "lb", "rb", "back", "start") + tuple(DPAD)
N_FIELDS = 9                 # settings: 4 address octets, max speed, max turn rate, sticks, connection, power
VALVE_VID = 0x28DE           # Valve: the Deck's built-in controller is a USB serial device too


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

    def set_drive(self, v: float, w: float) -> None:
        with self._lock:
            self._drive = (v, w)

    def send_once(self, cmd: dict) -> None:
        with self._lock:
            self._oneshots.append(cmd)

    def reconfigure(self, factory: Callable[[], object]) -> None:
        with self._lock:
            self._factory = factory
            self._reset = True
            self.ok_at = self.rx_at = 0.0
            self.feedback = {}

    def close(self) -> None:
        self._alive = False
        self._thread.join(timeout=2.0)
        self._close_rover()

    # ---- worker side
    def _on_feedback(self, msg: dict) -> None:
        if "T" in msg:
            self.rx_at = time.monotonic()
        if msg.get("T") == 1001:
            self.feedback = msg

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
                for cmd in once:
                    rover.send(cmd)
                    self._mark_ok()
                if drive != self._sent:
                    rover.drive(*drive)
                    self._sent = drive
                    self._mark_ok()
                if time.monotonic() - self._last_poll >= POLL_S:
                    self._last_poll = time.monotonic()
                    rover.send(c.feedback_request())
                    self._mark_ok()
            except Exception as e:  # noqa: BLE001
                self.err = _short(e)
                self._hb_done = False     # set the heartbeat again when the link returns (the board may have rebooted)
                self._sent = None          # and resend the current drive command
                time.sleep(0.3)
            time.sleep(0.02)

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


def _short(e: Exception) -> str:
    s = str(getattr(e, "reason", e)) or e.__class__.__name__
    return s if len(s) < 60 else s[:57] + "..."


# ---------------------------------------------------------------- demo / pads
class DemoTransport:
    """Pretends to be a rover: answers T:130 with a feedback frame. fail=True simulates a dead link."""

    def __init__(self, fail: bool = False, v: float = 11.6):
        self.fail, self.v, self._h, self.log = fail, v, None, []

    def send(self, cmd) -> None:
        if self.fail:
            raise TimeoutError("timed out")
        self.log.append(cmd)
        if cmd.get("T") == 130 and self._h:
            self._h({"T": 1001, "L": 0, "R": 0, "r": 1.2, "p": -0.8, "y": 143.5, "temp": 31.2, "v": self.v})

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
        return {"ly": -0.7, "rx": 0.5 * math.sin(t), "lx": 0.5 * math.sin(t), "rt": 0.5}.get(k, 0.0) if self.active else 0.0

    def button(self, k: str) -> bool:
        return k == "rb" and self.active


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
class App:
    def __init__(self, pg, screen, cfg: dict, link: Link, pad, demo: bool):
        self.pg, self.screen, self.cfg, self.link, self.pad, self.demo = pg, screen, cfg, link, pad, demo
        self.mode = "main" if cfg.get("ack_warning") else "warning"
        self.estop = False
        self.focused = True
        self.lights = False
        self.running = True
        self.start_down: Optional[float] = None
        self.drive = (0.0, 0.0)
        self.status = "NO CONTROLLER"
        self.fonts: dict = {}
        self.edit = self._edit_from_cfg()
        self.field = 0
        self.need_release = True     # one hand: the trigger must be seen released once before it can drive

    # ---- helpers
    @property
    def btn_names(self) -> dict:
        m = getattr(self.pad, "m", None) or LAYOUTS[self.cfg["layout"]]
        return {i: n for n, i in m.items() if n in BUTTONS}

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
                "power": self.cfg.get("power", "cells"), "sticks": self.cfg.get("sticks", "two")}

    def open_settings(self) -> None:
        self.edit, self.field, self.mode = self._edit_from_cfg(), 0, "settings"
        self.link.set_drive(0.0, 0.0)

    def apply_settings(self) -> None:
        self.cfg["host"] = ".".join(str(o) for o in self.edit["ip"])
        self.cfg["linear"], self.cfg["angular"] = round(self.edit["linear"], 2), round(self.edit["angular"], 1)
        self.cfg["serial_port"] = self.edit["port"]
        self.cfg["power"] = self.edit["power"]
        self.cfg["sticks"] = self.edit["sticks"]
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
            self.link.set_drive(0.0, 0.0)
        elif name == "x":
            self.lights = not self.lights
            v = 255 if self.lights else 0
            self.link.send_once(c.io_pwm(v, v))
        elif name == "y":
            self.link.send_once(c.oled_text(0, "Deck connected"))
        elif name == "back":
            self.open_settings()
        elif name == "start":
            self.start_down = time.monotonic()

    def on_hat(self, x: int, y: int) -> None:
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
            self.edit["angular"] = max(0.3, min(3.0, self.edit["angular"] + 0.1 * (1 if step > 0 else -1)))
        elif f == 6:   # sticks: two sticks or one hand
            i = STICK_CHOICES.index(self.edit["sticks"]) if self.edit["sticks"] in STICK_CHOICES else 0
            self.edit["sticks"] = STICK_CHOICES[(i + 1) % len(STICK_CHOICES)]
        elif f == 8:   # power: cells or charger only
            i = POWER_CHOICES.index(self.edit["power"]) if self.edit["power"] in POWER_CHOICES else 0
            self.edit["power"] = POWER_CHOICES[(i + 1) % len(POWER_CHOICES)]
        else:   # 7, connection: Wi-Fi, then each USB serial port found
            ports = self.edit["ports"]
            i = ports.index(self.edit["port"]) if self.edit["port"] in ports else 0
            self.edit["port"] = ports[(i + (1 if step > 0 else -1)) % len(ports)]

    # ---- one frame of logic
    @property
    def one_hand(self) -> bool:
        return self.cfg.get("sticks") == "one"

    @property
    def hold_name(self) -> str:
        return "LT" if self.one_hand else "RB"

    def held(self) -> bool:
        """The deadman: RB held, or in one-hand mode the trigger squeezed past TRIGGER_ON."""
        if not self.pad:
            return False
        if self.one_hand:
            return self.speed_trigger() >= TRIGGER_ON
        return self.pad.button("rb")

    def update(self) -> None:
        if self.start_down and time.monotonic() - self.start_down >= 1.0:
            self.running = False
        rb = self.held()
        if self.estop and not rb:
            self.estop = False        # S3: the stop clears only after the hold button is released
        if not rb:
            self.need_release = False
        v = w = 0.0
        if not self.pad:
            self.status = "NO CONTROLLER"
        elif self.mode != "main" or not self.focused:
            self.status = "PAUSED"
        elif not self.link.ok:
            self.status = "NO LINK"
        elif self.estop:
            self.status = f"STOPPED: RELEASE {self.hold_name}"
        elif not rb:
            self.status = "SQUEEZE LT TO GO" if self.one_hand else "HOLD RB TO DRIVE"
        elif self.one_hand and self.need_release:
            self.status = "LET GO OF LT FIRST"     # never start from a trigger that was already held
        elif self.one_hand:
            self.status = "DRIVING"
            v, w = point_and_squeeze(self.pad.axis("lx"), self.pad.axis("ly"), self.speed_trigger(),
                                     self.cfg["linear"], self.cfg["angular"])
        else:
            self.status = "DRIVING"
            v, w = sticks_to_twist(self.pad.axis("ly"), self.pad.axis("rx"), self.pad.axis("rt"),
                                   self.cfg["linear"], self.cfg["angular"])
        self.drive = (round(v, 2), round(w, 2))
        self.link.set_drive(*self.drive)

    def speed_trigger(self) -> float:
        if not self.pad:
            return 0.0
        rt = self.pad.axis("rt")
        return max(rt, self.pad.axis("lt")) if self.one_hand else rt

    # ---- drawing
    def font(self, size: int):
        if size not in self.fonts:
            self.fonts[size] = self.pg.font.Font(None, size)
        return self.fonts[size]

    def text(self, s: str, size: int, color, x: int, y: int, anchor: str = "topleft"):
        img = self.font(size).render(s, True, color)
        r = img.get_rect(**{anchor: (x, y)})
        self.screen.blit(img, r)
        return r

    def panel(self, x, y, w, h, title: str = "") -> None:
        self.pg.draw.rect(self.screen, (28, 33, 43), (x, y, w, h), border_radius=18)
        if title:
            self.text(title, 30, (140, 150, 170), x + 22, y + 16)

    def draw(self) -> None:
        pg, s = self.pg, self.screen
        s.fill((15, 18, 24))
        self.text("ROVER DECK", 54, (235, 240, 250), 40, 22)
        link = self.link
        if link.ok:
            label, col = "LINK OK", (60, 200, 110)
        elif not link.ever_ok and not link.err:
            label, col = "CONNECTING", (230, 180, 50)
        else:
            label, col = "NO LINK", (230, 70, 70)
        pg.draw.rect(s, col, (W - 330, 22, 290, 48), border_radius=24)
        self.text(label, 34, (10, 12, 16), W - 185, 46, "center")
        host = "demo" if self.demo else (f"USB {self.cfg['serial_port']}" if self.cfg.get("serial_port") else self.cfg["host"])
        self.text(f"{host}", 26, (140, 150, 170), W - 40, 82, "topright")

        self.draw_battery()
        self.draw_drive()
        self.draw_controls()
        if not link.ok and link.err:
            self.text(f"Error: {link.err}", 26, (230, 120, 120), 440, 735)
        if self.start_down:
            frac = min(1.0, (time.monotonic() - self.start_down) / 1.0)
            pg.draw.rect(s, (60, 66, 80), (440, 770, 400, 14), border_radius=7)
            pg.draw.rect(s, (230, 180, 50), (440, 770, int(400 * frac), 14), border_radius=7)
            self.text("Quitting...", 24, (230, 180, 50), 860, 766)
        if self.mode == "settings":
            self.draw_settings()
        elif self.mode == "warning":
            self.draw_warning()

    def draw_battery(self) -> None:
        pg, s = self.pg, self.screen
        self.panel(40, 110, 370, 650, "BATTERY AND ATTITUDE")
        fb = self.link.feedback
        v = fb.get("v")
        if isinstance(v, (int, float)) and v < NO_BATT_V:
            self.text("NO BATTERY", 64, (110, 170, 240), 62, 190)
            self.text(f"{v:.1f} V. Board on USB power", 26, (200, 208, 222), 62, 284)
            self.text("Likely dev mode: motors off", 26, (140, 150, 170), 62, 318)
        elif isinstance(v, (int, float)) and self.cfg.get("power") == "adapter":
            self.text("NO CELLS", 64, (110, 170, 240), 62, 190)
            self.text(f"{v:.1f} V from the charger jack", 26, (200, 208, 222), 62, 284)
            self.text("Motors powered: wheels up", 26, (230, 180, 50), 62, 318)
        elif isinstance(v, (int, float)):
            col = (230, 70, 70) if v < LOW_V else (230, 180, 50) if v < WARN_V else (60, 200, 110)
            self.text(f"{v:.1f} V", 100, col, 62, 178)
            frac = max(0.0, min(1.0, (v - 9.0) / (12.6 - 9.0)))
            pg.draw.rect(s, (50, 56, 70), (62, 290, 326, 34), border_radius=10)
            pg.draw.rect(s, col, (62, 290, int(326 * frac), 34), border_radius=10)
            self.text("3S pack, rough scale" + ("  LOW BATTERY" if v < LOW_V else ""), 24, col if v < LOW_V else (140, 150, 170), 62, 332)
        else:
            self.text("-- V", 100, (110, 118, 135), 62, 178)
            self.text("no battery data yet", 26, (140, 150, 170), 62, 296)
        for i, (k, label, unit) in enumerate((("r", "Roll", "deg"), ("p", "Pitch", "deg"), ("temp", "Board temp", "C"))):
            val = fb.get(k)
            self.text(label, 28, (140, 150, 170), 62, 380 + i * 90)
            self.text(f"{val:.1f} {unit}" if isinstance(val, (int, float)) else "--", 46, (235, 240, 250), 62, 408 + i * 90)

    def draw_drive(self) -> None:
        pg, s = self.pg, self.screen
        self.panel(430, 110, 420, 650, "DRIVE")
        col = {"DRIVING": (60, 200, 110), "NO LINK": (230, 70, 70), "NO CONTROLLER": (230, 70, 70)}.get(self.status, (230, 180, 50))
        self.text(self.status, 44 if len(self.status) < 18 else 34, col, 640, 190, "center")
        ly = self.pad.axis("ly") if self.pad else 0.0
        rx = self.pad.axis("lx" if self.one_hand else "rx") if self.pad else 0.0
        rt = self.speed_trigger()
        for cx, label, dx, dy in ((540, "Drive", 0, ly), (750, "Turn", rx, 0)):
            pg.draw.circle(s, (45, 52, 66), (cx, 340), 80)
            pg.draw.circle(s, (80, 90, 110), (cx, 340), 80, 3)
            pg.draw.circle(s, (120, 190, 255), (int(cx + dx * 60), int(340 + dy * 60)), 20)
            self.text(label, 28, (140, 150, 170), cx, 440, "midtop")
        v, w = self.drive
        self.text(f"{v:+.2f} m/s  (approx.)", 36, (235, 240, 250), 640, 520, "center")
        self.text(f"{w:+.2f} rad/s", 36, (235, 240, 250), 640, 565, "center")
        if self.one_hand:
            label = f"Throttle {int(squeeze_frac(rt) * 100)} %  (LT)" if rt >= TRIGGER_ON else "Throttle off  (LT)"
        else:
            label = f"Speed {int(speed_scale(rt) * 100)} %  (RT)"
        self.text(label, 30, (140, 150, 170), 640, 625, "center")
        self.text(f"Max {self.cfg['linear']:.2f} m/s, {self.cfg['angular']:.1f} rad/s", 26, (110, 118, 135), 640, 670, "center")
        if self.pad:
            src = getattr(self.pad, "source", "")
            self.text(self.pad.name[:34] + (f"  ({src})" if src else ""), 22, (110, 118, 135), 640, 715, "center")

    def draw_controls(self) -> None:
        self.panel(880, 110, 360, 650, "CONTROLS")
        if self.one_hand:
            top = [("LT (squeeze)", "Go: harder = faster", True), ("Left stick", "Point the way", True),
                   ("Let go of LT", "STOP", True), ("B", "STOP", True)]
        else:
            top = [("RB (hold)", "Drive", True), ("Left stick", "Forward / back", True), ("Right stick", "Turn", True),
                   ("RT", "Speed", True), ("B", "STOP", True)]
        rows = top + [("X", "Lights " + ("ON" if self.lights else "off"), True), ("Y", "OLED message", True),
                      ("D-pad", "Emotes (later)", False), ("View", "Settings", True), ("Start (hold)", "Quit", True)]
        for i, (k, d, on) in enumerate(rows):
            y = 165 + i * 58
            self.pg.draw.rect(self.screen, (50, 56, 70) if on else (36, 40, 50), (900, y, 130, 40), border_radius=10)
            self.text(k, 24, (235, 240, 250) if on else (100, 108, 122), 965, y + 20, "center")
            self.text(d, 28, (200, 208, 222) if on else (100, 108, 122), 1045, y + 20, "midleft")

    def dim(self) -> None:
        shade = self.pg.Surface((W, H), self.pg.SRCALPHA)
        shade.fill((0, 0, 0, 180))
        self.screen.blit(shade, (0, 0))

    def draw_settings(self) -> None:
        pg, s = self.pg, self.screen
        self.dim()
        pg.draw.rect(s, (34, 40, 52), (200, 90, 880, 620), border_radius=22)
        self.text("SETTINGS", 48, (235, 240, 250), 240, 112)
        usb = bool(self.edit["port"])
        self.text("Rover address (Wi-Fi)" + ("  - not used while USB is chosen" if usb else ""), 30, (140, 150, 170), 240, 180)
        for i, o in enumerate(self.edit["ip"]):
            x = 240 + i * 150
            sel = self.field == i
            pg.draw.rect(s, (70, 110, 190) if sel else (50, 56, 70), (x, 220, 120, 70), border_radius=12)
            self.text(str(o), 48, (150, 156, 170) if usb else (255, 255, 255), x + 60, 255, "center")
        for j, (label, val) in enumerate((("Max speed", f"{self.edit['linear']:.2f} m/s"),
                                          ("Max turn rate", f"{self.edit['angular']:.1f} rad/s"),
                                          ("Sticks", "One hand" if self.edit["sticks"] == "one" else "Two sticks"))):
            sel = self.field == 4 + j
            x = 240 + j * 270
            self.text(label, 30, (140, 150, 170), x, 310)
            pg.draw.rect(s, (70, 110, 190) if sel else (50, 56, 70), (x, 350, 260, 70), border_radius=12)
            self.text(val, 40, (255, 255, 255), x + 130, 385, "center")
        self.text("Connection", 30, (140, 150, 170), 240, 440)
        pg.draw.rect(s, (70, 110, 190) if self.field == 7 else (50, 56, 70), (240, 480, 440, 70), border_radius=12)
        self.text(f"USB  {self.edit['port']}" if usb else "Wi-Fi (address above)", 34, (255, 255, 255), 460, 515, "center")
        self.text("Power", 30, (140, 150, 170), 700, 440)
        pg.draw.rect(s, (70, 110, 190) if self.field == 8 else (50, 56, 70), (700, 480, 340, 70), border_radius=12)
        self.text("Charger, no cells" if self.edit["power"] == "adapter" else "Cells", 34, (255, 255, 255), 870, 515, "center")
        self.text("D-pad left/right: move   up/down: change   LB/RB: +-10 (address)", 26, (170, 178, 195), 240, 590)
        self.text("A: save and reconnect      B: cancel", 28, (235, 240, 250), 240, 635)

    def draw_warning(self) -> None:
        pg, s = self.pg, self.screen
        self.dim()
        pg.draw.rect(s, (60, 46, 20), (240, 200, 800, 400), border_radius=22)
        pg.draw.rect(s, (230, 180, 50), (240, 200, 800, 400), 4, border_radius=22)
        self.text("BEFORE YOU DRIVE", 50, (255, 220, 120), 640, 240, "midtop")
        for i, line in enumerate(("For the first test, put the rover on a stand", "with the wheels OFF the ground.",
                                  "Hold RB to move. Press B to stop.", "Keep the rover in sight and within Wi-Fi range.")):
            self.text(line, 36, (240, 235, 220), 640, 330 + i * 52, "midtop")
        self.text("Press A to continue", 36, (255, 255, 255), 640, 540, "midtop")


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--demo", action="store_true", help="fake rover and fake pad")
    ap.add_argument("--shot", metavar="PNG", help="render frames headless, save a PNG, exit")
    ap.add_argument("--scenario", default="main", choices=["main", "settings", "nolink", "warning", "stopped", "usbpower", "adapter", "onehand"])
    args = ap.parse_args()
    if args.shot:
        os.environ["SDL_VIDEODRIVER"] = "dummy"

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
        if args.scenario == "onehand":
            cfg["sticks"] = "one"
        link = Link(lambda: DemoTransport(fail=fail, v=volts))
    else:
        link = Link(make_factory(cfg))

    def open_pad():
        if pygame.joystick.get_count():
            return RealPad(pygame.joystick.Joystick(0), cfg["layout"], 0)
        return None

    pad = open_pad() or (DemoPad(active=args.scenario in ("main", "stopped", "onehand")) if demo else None)
    app = App(pygame, screen, cfg, link, pad, demo)
    if demo:
        app.need_release = False     # the demo pad holds its trigger from the start
    clock = pygame.time.Clock()
    frames = 0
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
                if args.scenario == "settings":
                    app.open_settings()
                elif args.scenario == "stopped":
                    app.estop = True
            app.update()
            app.draw()
            pygame.display.flip()
            frames += 1
            if args.shot and frames >= 40:
                pygame.image.save(screen, args.shot)
                print(f"saved {args.shot} status={app.status!r} link_ok={link.ok} err={link.err!r} drive={app.drive}")
                break
            clock.tick(60)
    finally:
        link.set_drive(0.0, 0.0)
        link.close()
        pygame.quit()


if __name__ == "__main__":
    main()
