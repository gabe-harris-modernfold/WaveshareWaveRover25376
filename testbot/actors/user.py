"""Sim user: stands in for the person at the Steam Deck. Drives the real Rover Deck App (deck/rover_deck.py) through a
fake pad and a SimRover, in real time. Personas: careful, clumsy, hostile.

The controls are the app's since 2026-12-18: either trigger is the throttle and the deadman, a stick points the way,
and a trigger that is already squeezed (at the start, or after B) drives nothing until it has been let go once. Letting
go glides to a stop over GLIDE_S; B, a lost link, lost focus and a lost controller stop at once. Not modelled: the SCOPE
page's scan spin (hold A) and tracking spin (a tap), the two moves the app makes with no trigger held; the sim rover has
none of the sensors they steer by."""
from __future__ import annotations

import os
import random
import tempfile
import time
from types import SimpleNamespace

import rover_deck as rd  # deck/ is on sys.path via testbot/__init__.py
from gamepad_map import TRIGGER_ON  # local/: how far a trigger must be squeezed to count as held

from ..sim import SimRover, SimTransport

try:    # real pygame constants when available, else the pygame 2 values
    import pygame as _pg
    PG = _pg
except ImportError:
    PG = SimpleNamespace(QUIT=256, KEYDOWN=768, JOYBUTTONDOWN=1539, JOYBUTTONUP=1540, JOYHATMOTION=1538,
                         WINDOWFOCUSLOST=32786, WINDOWFOCUSGAINED=32785)


class Ev:
    def __init__(self, type, **kw):
        self.type = type
        self.__dict__.update(kw)


class FakePad:
    name = "sim pad"

    def __init__(self):
        # sticks -1..1 (up is -1); triggers 0 (let go) .. 1 (fully squeezed), as the app's own pad reports them
        self.ax = {"lx": 0.0, "ly": 0.0, "rx": 0.0, "lt": 0.0, "rt": 0.0}
        self.btn: dict = {}

    def axis(self, k):
        return self.ax.get(k, 0.0)

    def button(self, k):
        return self.btn.get(k, False)


class DeckHarness:
    """The real app logic with a fake pad and a sim rover. No window, no drawing."""

    def __init__(self, rover: SimRover, delay: float = 0.0):
        rd.CONFIG_PATH = os.path.join(tempfile.gettempdir(), "testbot-deck-never-real.json")
        rd.CONFIG_PATH = rd.Path(rd.CONFIG_PATH)
        self.rover = rover
        self.transport = SimTransport(rover, delay=delay)
        self.link = rd.Link(lambda: self.transport)
        self.pad = FakePad()
        cfg = dict(rd.DEFAULTS, ack_warning=True)
        self.app = rd.App(PG, None, cfg, self.link, self.pad, demo=True)
        self.layout = rd.LAYOUTS[cfg["layout"]]

    def frame(self) -> None:
        self.app.update()

    def press(self, name: str) -> None:
        self.app.handle(Ev(PG.JOYBUTTONDOWN, button=self.layout[name]))

    def release(self, name: str) -> None:
        self.app.handle(Ev(PG.JOYBUTTONUP, button=self.layout[name]))

    def focus(self, on: bool) -> None:
        self.app.handle(Ev(PG.WINDOWFOCUSGAINED if on else PG.WINDOWFOCUSLOST))

    def wait_link(self, timeout: float = 3.0) -> bool:
        t = time.monotonic()
        while time.monotonic() - t < timeout:
            if self.link.ok:
                return True
            time.sleep(0.01)
        return False

    def squeeze(self, ly: float = -1.0, trig: str = "rt", amount: float = 1.0) -> None:
        """Let go for a frame (a trigger already held never starts the rover), then point the stick and squeeze."""
        self.pad.ax["lt"] = self.pad.ax["rt"] = 0.0
        self.frame()
        self.pad.ax.update({"lx": 0.0, "ly": ly, "rx": 0.0, trig: amount})

    def let_go(self) -> None:
        self.pad.ax["lt"] = self.pad.ax["rt"] = 0.0

    def trigger_held(self) -> bool:
        return max(self.pad.ax["lt"], self.pad.ax["rt"]) >= TRIGGER_ON

    def may_move(self) -> bool:
        """Independent restatement of the rule, without the trigger: the app may command motion only with the link up,
        no stop latch, the window focused and a driving page (dash, DATA, SCOPE or RECORDINGS) showing."""
        a = self.app
        return bool(a.pad and self.link.ok and not a.estop and a.focused and a.mode in ("main", "data", "scope", "rec"))

    def drive_allowed(self) -> bool:
        """... and with it: a trigger held. (Just after letting go, the glide to a stop is allowed too: gamepad_map.GLIDE_S.)"""
        return self.trigger_held() and self.may_move()

    def close(self) -> None:
        self.link.close()


class Persona:
    name = "base"

    def __init__(self, seed: int = 1):
        self.rng = random.Random(seed)
        self.t = 0.0

    def act(self, h: DeckHarness, dt: float) -> None:
        raise NotImplementedError


class Careful(Persona):
    name = "careful"

    def act(self, h, dt):
        self.t += dt
        h.pad.ax["rt"] = (0.9 if self.t < 1.5 else 0.4) if 0.3 < self.t < 2.0 else 0.0   # squeeze, ease off, let go
        h.pad.ax["ly"] = -1.0
        h.pad.ax["rx"] = 0.0


class Clumsy(Persona):
    name = "clumsy"

    def act(self, h, dt):
        self.t += dt
        held = self.t > 0.3 and self.rng.random() > 0.06                 # accidentally lets go of the trigger now and then
        h.pad.ax["rt"] = clamp(0.7 + self.rng.gauss(0, 0.2), 0.0, 1.0) if held else 0.0
        h.pad.ax["lx"] = clamp(self.rng.gauss(0, 0.3))
        h.pad.ax["ly"] = clamp(-0.7 + self.rng.gauss(0, 0.3))
        h.pad.ax["rx"] = clamp(self.rng.gauss(0, 0.4))
        if self.rng.random() < 0.01:
            h.press("b")


class Hostile(Persona):
    name = "hostile"
    BUTTONS = ("a", "b", "x", "y", "back", "lb", "rb", "start")

    def act(self, h, dt):
        r = self.rng
        for stick in ("lx", "ly", "rx"):
            h.pad.ax[stick] = r.choice((-1.0, 1.0, 0.0, r.uniform(-1, 1)))
        for trig in ("lt", "rt"):                                        # mashed, feathered round the threshold, let go
            h.pad.ax[trig] = r.choice((0.0, 0.0, 1.0, r.uniform(0, 1), r.uniform(0, 0.2)))
        if r.random() < 0.3:
            b = r.choice(self.BUTTONS)
            h.press(b)
            if b == "start":
                h.release("start")           # a tap, never a 1 s hold
        if r.random() < 0.15:
            h.app.on_hat(r.choice((-1, 0, 1)), r.choice((-1, 0, 1)))
        if r.random() < 0.02:
            h.focus(r.random() < 0.5)
        if h.app.mode == "warning":
            h.press("a")


def clamp(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))
