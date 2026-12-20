"""Safety drills for Rover Deck with a fake pad and fake transport. Needs pygame. Run: python deck/test_deck.py (or pytest)."""
import math
import os
import sys
import tempfile
from pathlib import Path
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(__file__))

import pygame  # noqa: E402
import rover_deck as rd  # noqa: E402
import engine_sound as es  # noqa: E402
import perception as pc  # noqa: E402
import heat_flow as hf  # noqa: E402
import numpy as np  # noqa: E402

rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"   # no test ever writes the real config


class FakePad:
    name = "fake"

    def __init__(self):
        self.ax = {"ly": 0.0, "rx": 0.0, "rt": 0.0}
        self.btn = {"rb": False}

    def axis(self, k):
        return self.ax.get(k, 0.0)

    def button(self, k):
        return self.btn.get(k, False)


class Net(rd.DemoTransport):
    pass


def make(pad=True):
    pygame.init()
    pygame.display.set_mode((rd.W, rd.H))
    tr = Net()
    link = rd.Link(lambda: tr)
    p = FakePad() if pad else None
    cfg = dict(rd.DEFAULTS, ack_warning=True)
    app = rd.App(pygame, pygame.display.get_surface(), cfg, link, p, demo=True)
    app.clock = FakeClock()
    return app, link, p, tr


class FakeClock:
    """Each read moves time on by one 60 Hz frame, so the smoother's ramps are the same on any machine."""

    def __init__(self, dt=1 / 60):
        self.t, self.dt = 100.0, dt

    def __call__(self):
        self.t += self.dt
        return self.t


def wait(cond, secs=3.0):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        if cond():
            return True
        time.sleep(0.02)
    return False


def last_drive(tr):
    moves = [m for m in tr.log if m.get("T") == 1]
    return (moves[-1]["L"], moves[-1]["R"]) if moves else None


def step(app, frames=60):
    """One second of frames with the inputs held, so ramps and glides have finished. frames=1 for a single frame."""
    for _ in range(frames):
        app.update()


def squeeze(app, pad, ly=-1.0, trig="rt"):
    """Let go once (a trigger already held never starts the rover), then point up and squeeze fully."""
    pad.ax[trig] = 0.0
    step(app)
    pad.ax.update({"ly": ly, trig: 1.0})
    step(app)


def test_heartbeat_first_and_drive():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        assert tr.log[0] == {"T": 136, "cmd": 1000}
        squeeze(app, pad)
        assert app.status == "DRIVING"
        assert wait(lambda: last_drive(tr) not in (None, (0.0, 0.0)))
        pad.ax["rt"] = 0.0                                      # letting go stops
        step(app)
        assert wait(lambda: last_drive(tr) == (0.0, 0.0))
    finally:
        link.close()


def test_no_link_blocks_driving_and_stops():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        squeeze(app, pad)
        assert wait(lambda: last_drive(tr) not in (None, (0.0, 0.0)))
        tr.fail = True
        assert wait(lambda: not link.ok, 5.0)
        step(app)
        assert app.status == "NO LINK" and app.drive == (0.0, 0.0)
        tr.fail = False
        assert wait(lambda: link.ok, 5.0)
        assert wait(lambda: last_drive(tr) == (0.0, 0.0))     # the stop is delivered once the link returns
    finally:
        link.close()


def test_heartbeat_resent_after_link_returns():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        n = sum(1 for m in tr.log if m.get("T") == 136)
        tr.fail = True
        assert wait(lambda: not link.ok, 5.0)
        tr.fail = False
        assert wait(lambda: sum(1 for m in tr.log if m.get("T") == 136) == n + 1, 5.0)
    finally:
        link.close()


def test_stop_button_needs_trigger_release():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        squeeze(app, pad)
        assert app.status == "DRIVING"
        app.on_button("b")
        step(app)
        assert app.status.startswith("STOPPED") and app.drive == (0.0, 0.0)
        step(app)
        assert app.status.startswith("STOPPED")                 # trigger still held: stays stopped
        pad.ax["rt"] = 0.0
        step(app)
        assert app.status == "SQUEEZE TO GO"
        pad.ax["rt"] = 1.0
        step(app)
        assert app.status == "DRIVING"                          # squeezed again: drives
    finally:
        link.close()


def test_focus_loss_pad_loss_and_settings_stop():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        squeeze(app, pad)
        assert app.status == "DRIVING"
        app.handle(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        step(app)
        assert app.status == "PAUSED" and app.drive == (0.0, 0.0)
        app.handle(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
        step(app)
        assert app.status == "DRIVING"
        app.on_button("back")                                   # settings: driving disabled
        step(app)
        assert app.mode == "settings" and app.drive == (0.0, 0.0)
        app.on_button("b")
        app.pad = None
        step(app)
        assert app.status == "NO CONTROLLER" and app.drive == (0.0, 0.0)
    finally:
        link.close()


def test_hold_start_quits_and_tap_does_not():
    app, link, pad, tr = make()
    try:
        app.on_button("start")
        step(app)
        assert app.running
        app.handle(pygame.event.Event(pygame.JOYBUTTONUP, button=rd.LAYOUTS[app.cfg["layout"]]["start"]))
        assert app.start_down is None
        app.on_button("start")
        app.start_down = time.monotonic() - 1.1
        step(app)
        assert not app.running
    finally:
        link.close()


def test_settings_edit_ip_and_speed():
    app, link, pad, tr = make()
    try:
        app.open_settings()
        app.on_hat(0, 1)                    # first octet +1
        app.on_hat(1, 0)
        app.on_hat(0, -1)                   # second octet -1
        app.field = 4
        app.on_hat(0, 1)                    # speed +0.05
        app.on_button("rb")                 # LB/RB act on the selected field: speed again
        assert app.edit["ip"][:2] == [193, 167]
        assert app.edit["linear"] > rd.DEFAULTS["linear"]
        app.cfg["host"] = "192.168.4.1"
    finally:
        link.close()


def test_first_run_warning_blocks_until_a():
    pygame.init()
    pygame.display.set_mode((rd.W, rd.H))
    link = rd.Link(lambda: Net())
    try:
        app = rd.App(pygame, pygame.display.get_surface(), dict(rd.DEFAULTS, ack_warning=False), link, FakePad(), True)
        assert app.mode == "warning"
        app.pad.ax.update(rt=1.0, ly=-1.0)
        step(app)
        assert app.drive == (0.0, 0.0)
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"   # don't touch the real config
        app.on_button("a")
        assert app.mode == "main"
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


class FakeSerial(rd.SerialTransport):
    """A SerialTransport that opens no port: writes always succeed, replies only while answer is True."""

    def __init__(self):
        self.log, self.answer, self._h = [], True, None

    def send(self, cmd):
        self.log.append(cmd)
        if self.answer and cmd.get("T") == 130 and self._h:
            self._h({"T": 1001, "r": 0.0, "p": 0.0, "v": 11.1})

    def start_reader(self, h):
        self._h = h

    def close(self):
        pass


def test_serial_link_counts_replies_not_writes():
    tr = FakeSerial()
    tr.answer = False
    link = rd.Link(lambda: tr)
    try:
        time.sleep(0.5)
        assert not link.ok and not link.ever_ok                  # writes went out, but nobody answered
        assert wait(lambda: link.err == "no reply from rover", 5.0)
        tr.answer = True
        assert wait(lambda: link.ok and link.err == "", 3.0)
        n = sum(1 for m in tr.log if m.get("T") == 136)
        assert n >= 2                                            # heartbeat set again once replies returned
        tr.answer = False
        assert wait(lambda: not link.ok, 5.0)
    finally:
        link.close()


def test_deck_dpad_buttons_edit_settings():
    app, link, pad, tr = make()
    try:
        pad.m = rd.layout_from_sdl({"a": "b0", "b": "b1", "x": "b2", "y": "b3", "back": "b4", "start": "b6",
                                    "leftshoulder": "b9", "rightshoulder": "b10", "dpup": "b11", "dpdown": "b12",
                                    "dpleft": "b13", "dpright": "b14", "leftx": "a0", "lefty": "a1",
                                    "rightx": "a2", "righty": "a3", "lefttrigger": "a4", "righttrigger": "a5"})
        press = lambda b: app.handle(pygame.event.Event(pygame.JOYBUTTONDOWN, button=b))  # noqa: E731
        press(4)                                                 # View (Back) opens settings
        assert app.mode == "settings"
        first = app.edit["ip"][0]
        press(11)                                                # D-pad up: first octet +1
        press(14)                                                # D-pad right: next field
        assert app.edit["ip"][0] == (first + 1) % 256 and app.field == 1
        press(1)                                                 # B cancels
        assert app.mode == "main"
        press(5)                                                 # the Steam button does nothing here
        assert not app.estop and app.mode == "main"
    finally:
        link.close()


def test_settings_connection_cycles_to_usb():
    app, link, pad, tr = make()
    try:
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"
        app.open_settings()
        app.edit["ports"] = ["", "/dev/ttyUSB0"]
        app.field = 6
        app.on_hat(0, 1)
        assert app.edit["port"] == "/dev/ttyUSB0"
        app.on_button("a")
        assert app.cfg["serial_port"] == "/dev/ttyUSB0" and app.mode == "main"
        app.open_settings()
        app.edit["ports"], app.field = ["", "/dev/ttyUSB0"], 6
        app.on_hat(0, -1)
        assert app.edit["port"] == ""                            # back to Wi-Fi
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def test_battery_panel_says_no_battery_on_usb_power():
    app, link, pad, tr = make()
    try:
        shown = []
        app.text = lambda txt, *a, **k: shown.append(txt)
        for v, expect, absent in ((0.6, "NO BATTERY", "LOW BATTERY"), (9.8, "LOW BATTERY", "NO BATTERY"),
                                  (12.1, "12.1 V", "LOW BATTERY")):
            shown.clear()
            link.feedback = {"v": v}
            app.draw_battery()
            joined = " | ".join(shown)
            assert expect in joined and absent not in joined, (v, joined)
    finally:
        link.close()


def test_power_setting_says_no_cells_on_the_charger():
    app, link, pad, tr = make()
    try:
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"
        shown = []
        app.text = lambda txt, *a, **k: shown.append(txt)
        link.feedback = {"v": 12.38}
        app.draw_battery()
        assert "12.4 V" in " | ".join(shown) and "NO CELLS" not in " | ".join(shown)   # default: cells
        app.open_settings()
        app.field = 7
        app.on_hat(0, 1)
        assert app.edit["power"] == "adapter"
        app.on_button("a")
        assert app.cfg["power"] == "adapter" and app.mode == "main"
        shown.clear()
        app.draw_battery()
        joined = " | ".join(shown)
        assert "NO CELLS" in joined and "CORD 12.4 V" in joined, joined
        shown.clear()
        link.feedback = {"v": 0.6}                               # USB only still wins
        app.draw_battery()
        assert "NO BATTERY" in " | ".join(shown)
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def test_one_scheme_trigger_goes_stick_points():
    app, link, pad, tr = make()
    try:
        lin, ang = round(app.cfg["linear"], 2), round(app.cfg["angular"], 2)
        pad.ax.update(ly=-1.0, lt=1.0)
        step(app)
        assert app.drive == (0.0, 0.0) and app.status == "LET GO FIRST"         # already held at start: no start
        pad.ax["lt"] = 0.0
        step(app)
        assert app.drive == (0.0, 0.0) and app.status == "SQUEEZE TO GO"
        pad.ax["lt"] = 1.0                                                     # LT works ...
        step(app)
        assert app.status == "DRIVING" and app.drive == (lin, 0.0), app.drive
        pad.ax.update(lt=0.0, rt=1.0)                                          # ... and so does RT
        step(app)
        assert app.drive == (lin, 0.0)
        pad.ax.update(lx=-0.25, ly=-0.6)                                       # 23 deg crooked, short push: straight, full
        step(app)
        assert app.drive == (lin, 0.0), app.drive
        pad.ax["rt"] = 0.3                                                     # lighter squeeze: slower
        step(app)
        assert 0 < app.drive[0] < app.cfg["linear"]
        pad.ax.update(rt=1.0, lx=0.0, ly=0.0, rx=-1.0)                         # right stick alone: spin left
        step(app)
        assert app.drive == (0.0, ang), app.drive
        pad.ax.update(ly=-1.0, rx=-0.7)                                        # left up plus right stick: a curve left
        step(app)
        assert app.drive[0] > 0 and app.drive[1] > 0, app.drive
        pad.ax.update(rx=0.1)                                                  # right stick barely touched: left stick rules
        step(app)
        assert app.drive == (lin, 0.0), app.drive
        pad.ax.update(ly=0.0, rx=0.0)                                          # sticks centred: nothing moves
        step(app)
        assert app.drive == (0.0, 0.0) and app.status == "POINT A STICK"
        pad.ax["ly"] = -1.0
        app.on_button("b")                                                     # B stops
        step(app)
        assert app.drive == (0.0, 0.0) and app.status == "STOPPED: LET GO"
        pad.ax["rt"] = 0.0                                                     # letting go clears it
        step(app)
        assert app.drive == (0.0, 0.0) and app.status == "SQUEEZE TO GO" and not app.estop
        pad.btn["lb"] = pad.btn["rb"] = True                                   # bumpers are not the throttle
        step(app)
        assert app.drive == (0.0, 0.0)
    finally:
        link.close()


def test_changes_glide_but_hard_stops_are_instant():
    app, link, pad, tr = make()
    try:
        app.gyro_spin = False                                                  # the open-loop smoother on its own
        lin, ang = app.cfg["linear"], app.cfg["angular"]
        squeeze(app, pad, ly=0.0)                                              # trigger held, stick centred
        pad.ax["ly"] = -1.0
        step(app, 1)
        assert app.target == (lin, 0.0) and 0 < app.drive[0] < lin             # asks for full speed, eases into it
        frames = 1 + count_until(app, lambda: app.drive == (lin, 0.0))
        assert 9 <= frames <= 15, frames                                       # 0.30 m/s at 1.5 m/s^2: 0.2 s
        pad.ax.update(lx=-1.0, ly=0.0)                                         # straight into a spin: glides across
        step(app, 1)
        assert app.target == (0.0, ang) and app.drive[0] > 0 and 0 < app.drive[1] < ang, app.drive
        step(app)
        assert app.drive == (0.0, ang)
        pad.ax["rt"] = 0.0                                                     # let go: a glide, about 0.3 s
        step(app, 1)
        assert app.status == "SQUEEZE TO GO" and app.target == (0.0, 0.0) and 0 < app.drive[1] < ang
        frames = 1 + count_until(app, lambda: app.drive == (0.0, 0.0))
        assert 16 <= frames <= 20, frames
        pad.ax["lx"] = 0.0
        squeeze(app, pad)
        assert app.drive == (lin, 0.0)
        app.on_button("b")                                                     # B: no glide
        assert app.drive == (0.0, 0.0)
        step(app, 1)
        assert app.drive == (0.0, 0.0) and app.status == "STOPPED: LET GO"
        squeeze(app, pad)
        app.focused = False                                                    # focus lost: no glide either
        step(app, 1)
        assert app.drive == (0.0, 0.0) and app.status == "PAUSED"
    finally:
        link.close()


def test_spins_are_held_on_the_gyro():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        squeeze(app, pad, ly=0.0)
        pad.ax["lx"] = 1.0                                                     # spin right, full squeeze
        step(app, 1)
        want = -app.cfg["angular"] * rd.SPIN_DPS_PER_RADS
        assert app.spin_dps == round(want, 1)
        assert wait(lambda: link.gz is not None and abs(link.gz - want) < 8.0), link.gz    # the sim carpet tracks it
        spins = [m for m in tr.log if m.get("T") == 1 and m["L"]]
        assert spins and all(m["L"] == -m["R"] and m["R"] < 0 for m in spins[-5:])
        assert any(m.get("T") == 126 for m in tr.log)
        pad.ax["rt"] = 0.0                                                     # let go: eased down, then stopped
        step(app, 1)
        t = time.monotonic()
        assert wait(lambda: not link.spin.active and last_drive(tr) == (0.0, 0.0))
        assert time.monotonic() - t < 1.0
        squeeze(app, pad, ly=0.0)
        pad.ax["lx"] = -1.0
        step(app, 1)
        assert wait(lambda: link.spin.active and link.spin.u > 0.2)
        app.on_button("b")                                                     # B: the spin ends at once
        assert wait(lambda: not link.spin.active and last_drive(tr) == (0.0, 0.0), 0.3)
        step(app, 1)
        assert app.status == "STOPPED: LET GO"
    finally:
        link.close()


def test_floor_setting_picks_the_spin_gains():
    app, link, pad, tr = make()
    try:
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"
        assert app.cfg["floor"] == "auto" and app.floor() == "carpet" and link.spin.g == rd.SPIN_FLOORS["carpet"]
        link.spin.holds += [0.14, 0.27, 0.15]                                  # auto: 2 of the last 3 spins say laminate
        app.watch_floor()
        link.spin.holds += [0.14]
        app.watch_floor()
        assert app.floor() == "laminate" and link.spin.g == rd.SPIN_FLOORS["laminate"]
        link.spin.holds += [0.28]                                              # one carpet-like spin is not enough
        app.watch_floor()
        assert app.floor() == "laminate"
        app.open_settings()
        app.field = 8
        app.on_hat(0, 1)                                                       # up: next choice
        assert app.edit["floor"] == "carpet"
        app.on_button("a")
        assert app.cfg["floor"] == "carpet" and link.spin.g == rd.SPIN_FLOORS["carpet"]
        link.spin.holds += [0.14, 0.14]                                        # a fixed floor ignores the spins
        app.watch_floor()
        assert link.spin.g == rd.SPIN_FLOORS["carpet"]
        app.open_settings()
        x, y, w, h = rd.FIELD_RECTS[8]
        app.tap(x + w / 2, y + h / 2)                                          # a tap in the middle cycles on
        assert app.edit["floor"] == "laminate"
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def test_curves_trimmed_on_the_gyro_once_measured():
    app, link, pad, tr = make()
    old = dict(rd.CURVE_K)
    try:
        assert wait(lambda: link.ok)
        assert wait(lambda: link.gz is not None)                              # the dash's gyro reads run when idle
        squeeze(app, pad, ly=-1.0)
        pad.ax["lx"] = -0.7                                                    # up-left: a curve, still open loop
        step(app)
        assert app.curve_dps == 0.0
        rd.CURVE_K["carpet"] = 10.0                                            # now as if measured: trimmed on gz
        step(app)
        assert app.curve_dps > 0
        open_l, open_r = rd.twist_to_wheels(*app.drive)
        assert wait(lambda: last_drive(tr) is not None and last_drive(tr)[1] - last_drive(tr)[0] > open_r - open_l + 0.02)
        pad.ax["rt"] = 0.0                                                     # let go: no trim left behind
        step(app)
        assert wait(lambda: last_drive(tr) == (0.0, 0.0)) and link.curve.c == 0.0
    finally:
        rd.CURVE_K.clear()
        rd.CURVE_K.update(old)
        link.close()


def count_until(app, cond, limit=120):
    for n in range(limit):
        if cond():
            return n
        app.update()
    raise AssertionError("never happened")


def test_saving_settings_needs_a_fresh_squeeze():
    app, link, pad, tr = make()
    try:
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"
        squeeze(app, pad)
        assert app.status == "DRIVING"
        app.open_settings()
        app.on_button("a")                                                     # saved with the trigger still held
        step(app)
        assert app.drive == (0.0, 0.0) and app.status == "LET GO FIRST"
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def centre(rect, frac=0.5):
    x, y, w, h = rect
    return x + w * frac, y + h / 2


def test_taps_never_drive_and_reach_the_right_buttons():
    app, link, pad, tr = make()
    try:
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"
        assert wait(lambda: link.ok)
        # the first-run warning: a tap beside the button does nothing, a tap on it clears the warning
        app.mode = "warning"
        assert not app.tap(260, 230) and app.mode == "warning"
        assert app.tap(*centre(rd.WARN_OK_RECT)) and app.mode == "main"
        # tapping anywhere on the main screen never makes the rover move (RB not held)
        for x in range(0, rd.W, 20):
            for y in range(0, rd.H, 20):
                app.mode, app.estop = "main", False
                app.tap(x, y)
                step(app)
                assert app.drive == (0.0, 0.0), (x, y)
        app.mode, app.lights = "main", False
        assert wait(lambda: not link._oneshots)                              # let the grid's light/OLED sends go out
        tr.log.clear()
        rows = {r[3]: i for i, r in enumerate(app.control_rows())}
        row = lambda b: (1000, rd.ROW_Y0 + rows[b] * rd.ROW_DY + 20)
        assert app.tap(*row("x")) and app.lights
        assert wait(lambda: rd.c.io_pwm(255, 255) in tr.log)
        pad.ax.update(rt=1.0, ly=-1.0)                                       # driving, then tap STOP
        step(app)
        assert app.drive != (0.0, 0.0)
        assert app.tap(*row("b")) and app.estop
        step(app)
        assert app.drive == (0.0, 0.0)
        pad.ax["rt"] = 0.0
        step(app)
        # settings: tap ends of a field to step it, the middle of a choice to cycle, then Save
        assert app.tap(*row("back")) and app.mode == "settings"
        lin = app.edit["linear"]
        app.tap(*centre(rd.FIELD_RECTS[4], 0.9))
        assert app.field == 4 and abs(app.edit["linear"] - (lin + 0.05)) < 1e-9
        app.tap(*centre(rd.FIELD_RECTS[4], 0.1))
        assert abs(app.edit["linear"] - lin) < 1e-9
        app.tap(*centre(rd.FIELD_RECTS[1], 0.5))                             # middle of a number: select only
        assert app.field == 1 and app.edit["ip"] == app._edit_from_cfg()["ip"]
        app.tap(*centre(rd.FIELD_RECTS[7], 0.5))                             # middle of Power: next choice
        assert app.edit["power"] == "adapter"
        app.tap(*centre(rd.CANCEL_RECT))
        assert app.mode == "main" and app.cfg["power"] == "cells"            # cancel keeps the old value
        app.open_settings()
        app.tap(*centre(rd.FIELD_RECTS[7], 0.5))
        app.tap(*centre(rd.SAVE_RECT))
        assert app.mode == "main" and app.cfg["power"] == "adapter"
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def test_finger_events_tap_and_touch_mouse_copies_are_ignored():
    app, link, pad, tr = make()
    try:
        app.mode = "warning"
        x, y = centre(rd.WARN_OK_RECT)
        app.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(int(x), int(y)), touch=True))
        assert app.mode == "warning"                                         # SDL's copy of a touch
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"
        app.handle(pygame.event.Event(pygame.FINGERDOWN, x=x / rd.W, y=y / rd.H, touch_id=0, finger_id=0))
        assert app.mode == "main"
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def test_compass_heading_turns_the_right_way_and_calibrates():
    import math
    from compass import Compass, fit_circle, mag_heading
    c0 = (-4.0, -28.0)
    # nose north: the field runs forward, which is -x on the IMU, so mx sits below the centre
    assert round(mag_heading(c0[0] - 20, c0[1], c0)) == 0
    assert round(mag_heading(c0[0], c0[1] - 20, c0)) == 90         # field along -y (to the left): nose east
    cx, cy, r, res = fit_circle([(math.cos(a / 10) * 20 + 3, math.sin(a / 10) * 20 - 5) for a in range(63)])
    assert abs(cx - 3) < 1e-6 and abs(cy + 5) < 1e-6 and abs(r - 20) < 1e-6 and res < 1e-6
    # a counter-clockwise spin (gz +60 deg/s) with a hard-iron centre that is not the seed: the heading falls, and
    # once a full turn has been seen the compass recalibrates to the true centre
    true = (6.0, -20.0)
    c, yaw, t = Compass(c0), 90.0, 0.0
    first = None
    for i in range(400):
        t += 0.04
        yaw = (yaw - 60 * 0.04) % 360
        h = math.radians(yaw)
        c.update(true[0] - 20 * math.cos(h), true[1] - 20 * math.sin(h), 60.0, t)
        first = first if first is not None else c.heading
    assert c.fits >= 1 and abs(c.centre[0] - 6) < 0.5 and abs(c.centre[1] + 20) < 0.5, (c.fits, c.centre)
    assert abs(((c.heading - yaw + 180) % 360) - 180) < 3, (c.heading, yaw)


def test_overdrive_after_4_s_straight_and_a_fresh_push():
    app, link, pad, tr = make()
    try:
        lin = app.cfg["linear"]
        squeeze(app, pad)                                                      # straight forward, trigger full
        step(app, 60 * 3)
        assert app.drive == (lin, 0.0) and not app.od.armed and app.status == "DRIVING"
        step(app, 60 * 2)                                                      # past 4 s, still held in the zone
        assert app.od.armed and not app.od.on and app.drive == (lin, 0.0)      # armed, but no surprise kick
        pad.ax["rt"] = 0.7                                                     # ease out of the zone...
        step(app, 20)
        pad.ax["rt"] = 1.0                                                     # ...and push in again
        step(app, 1)
        assert app.status == "OVERDRIVE" and app.target == (2 * lin, 0.0) and app.drive[0] < 2 * lin   # eased in
        step(app)
        assert app.drive == (2 * lin, 0.0)                                     # 0.60 m/s at the end of the pull
        pad.ax["lx"] = -0.7                                                    # steer off straight: drops at once
        step(app, 1)
        assert app.status == "DRIVING" and not app.od.on and not app.od.armed
        pad.ax["lx"] = 0.0
        step(app, 60)
        assert app.drive == (lin, 0.0) and not app.od.armed                    # must re-arm: 4 s straight again
        app.on_button("b")
        step(app, 1)
        assert not app.od.armed and app.drive == (0.0, 0.0)
    finally:
        link.close()


def test_voltage_graph_zooms_to_its_readings():
    now = 1000.0
    flat = [(now - 30 + i, 12.38 + 0.01 * (i % 2)) for i in range(31)]     # on the cord: 30 s, 0.01 V wobble
    t_span, lo, hi = rd.vgraph_view(flat, now)
    assert t_span == 30 and abs((hi - lo) - rd.VG_MIN_SPAN) < 1e-9 and lo < 12.38 and hi > 12.39
    early = [(now - 2, 12.4), (now - 1, 12.4)]                            # just started: not one tall streak
    assert rd.vgraph_view(early, now)[0] == rd.VG_MIN_T
    old = [(now - 500 + i, 12.0) for i in range(500)]
    assert rd.vgraph_view(old, now)[0] == rd.VHIST_S                      # caps at the full window
    sag = flat + [(now + 1, 11.6)]                                         # a sag: widens at once, nothing cut off
    _, lo2, hi2 = rd.vgraph_view(sag, now + 1, (30, lo, hi))
    assert lo2 <= 11.6 and hi2 >= 12.39
    view = (30, lo2, hi2)                                                  # sag gone: eases back in, not a jump
    for _ in range(3):
        view = rd.vgraph_view(flat, now, view)
    assert lo2 < view[1] < lo and view[2] - view[1] > rd.VG_MIN_SPAN
    for _ in range(200):
        view = rd.vgraph_view(flat, now, view)
    assert abs(view[1] - lo) < 1e-3 and abs(view[2] - hi) < 1e-3


def test_dash_shows_heading_and_voltage_history():
    app, link, pad, tr = make()
    try:
        link.set_drive(0.0, 0.0)
        assert wait(lambda: link.compass.heading is not None)   # the idle T:126 poll feeds the compass
        assert wait(lambda: len(link.v_hist) >= 2, 3.5)         # T:130 once a second feeds the graph
        shown = []
        app.text = lambda txt, *a, **k: shown.append(txt)
        app.draw_battery()
        joined = " | ".join(shown)
        assert "HDG 030" in joined and "11.6" in joined, joined
        assert "NO DATA YET" not in joined, joined
    finally:
        link.close()


def test_sensor_log_keeps_2_s_raw_and_10_min_averages():
    from sensor_log import LONG_S, SensorLog, runs
    log, t = SensorLog(), 1000.0
    for i in range(7200):                                              # 12 minutes at 10 readings a second
        t = 1000.0 + i / 10
        log.add_frame(t, {"T": 1002, "gz": 50.0 if i % 10 < 5 else -50.0, "az": 1000 + i % 3, "y": 179.0})
    raw = log.recent("gz", t)
    assert 20 <= len(raw) <= 24 and all(t - s <= 2.3 for s, _ in raw)   # 2 s of samples, a little spare
    hist = log.history("gz", t)
    assert 595 <= len(hist) <= 602 and all(t - s <= LONG_S + 1 for s, _ in hist)   # 10 min of one-second bins
    assert all(abs(v) < 10 for _, v in hist[:-1])                      # +50 and -50 each half second: mean ~0
    assert log.last("y") == (t, 179.0)
    log.add(t - 5, "gz", 999.0)                                        # a late, out-of-order reading is dropped
    assert log.last("gz")[1] == -50.0
    w = SensorLog()                                                    # compass-like: 359 and 1 average to 0
    for i in range(10):
        w.add(i / 10, "hdg", 359.0 if i % 2 else 1.0)
    w.add(1.05, "hdg", 0.0)
    assert min(abs(w.history("hdg", 1.05)[0][1] - x) for x in (0.0, 360.0)) < 1e-6
    w.add(30.0, "hdg", 90.0)                                           # readings stopped for 29 s: the line breaks
    assert any(v is None for _, v in w.history("hdg", 30.0))
    assert len(runs([(0, 350.0), (1, 5.0), (2, 20.0)], wrap=True)) == 2   # no line drawn across 360 -> 0


def test_data_page_y_or_header_button_and_driving_carries_on():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        app.on_button("y")
        assert app.mode == "data"
        step(app, 1)
        assert link.imu_poll_s == rd.DATA_IMU_POLL_S                   # reads faster for the 2 s graphs
        assert app.tap(*centre(rd.DATA_RECT)) and app.mode == "scope"  # the header button steps on: SCOPE, then the dash
        assert app.tap(*centre(rd.DATA_RECT)) and app.mode == "main"
        step(app, 1)
        assert link.imu_poll_s == rd.IMU_POLL_S
        assert app.tap(*centre(rd.DATA_RECT)) and app.mode == "data"
        squeeze(app, pad)                                              # driving carries on with the page up
        assert app.status == "DRIVING" and app.drive == (app.cfg["linear"], 0.0)
        assert wait(lambda: (last_drive(tr) or (0,))[0] > 0)            # and it reaches the rover
        for x in range(0, rd.W, 40):                                   # taps on the page never reach the controls
            for y in range(110, rd.H, 40):
                app.tap(x, y)
        assert app.mode == "data" and not app.lights and not app.estop
        app.on_button("b")                                             # B still stops at once
        step(app, 1)
        assert app.drive == (0.0, 0.0)
        pad.ax["rt"] = 0.0
        step(app, 1)
        app.on_button("y")
        app.on_button("y")
        assert app.mode == "main"
    finally:
        link.close()


def sent(tr, t, **has):
    """The commands of type t sent so far that carry these fields."""
    return [m for m in tr.log if m.get("T") == t and all(m.get(k) == v for k, v in has.items())]


def test_scope_page_is_the_second_press_and_reads_the_sensors_only_while_up():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        step(app, 1)
        assert not link.sense_on and not sent(tr, 152)               # the P1 sensors are left alone on the dash
        app.on_button("y")
        step(app, 1)
        assert app.mode == "data" and not link.sense_on
        app.on_button("y")                                           # the second press: the perception screen
        step(app, 1)
        assert app.mode == "scope" and link.sense_on and link.poll_s == rd.SCOPE_POLL_S
        assert wait(lambda: sent(tr, 152, tof=pc.STREAM_MS["tof"], rad=pc.STREAM_MS["rad"]))
        now = time.monotonic
        assert wait(lambda: all(link.senses.get(k, now()) for k in pc.KEYS))   # every sensor's reading arrives
        assert link.senses.present == set(pc.KEYS)
        squeeze(app, pad)                                            # driving carries on with the page up
        assert app.status == "DRIVING" and app.drive == (app.cfg["linear"], 0.0)
        for x in range(0, rd.W, 40):                                 # taps on the page never reach the controls
            for y in range(110, rd.H, 40):
                app.tap(x, y)
        assert app.mode == "scope" and not app.lights and not app.estop
        app.on_button("b")                                           # B still stops at once
        step(app, 1)
        assert app.drive == (0.0, 0.0)
        app.on_button("y")                                           # the third press: back to the dash
        step(app, 1)
        assert app.mode == "main" and not link.sense_on and link.poll_s == rd.POLL_S
        assert wait(lambda: sent(tr, 152, tof=0, amg=0, rad=0) and sent(tr, 152)[-1]["as"] == 0)   # reads off again
    finally:
        link.close()


def test_scope_switches_the_radar_only_at_a_standstill_and_puts_it_back():
    app, link, pad, tr = make()
    settle, rd.RADAR_SETTLE_S = rd.RADAR_SETTLE_S, 0.0
    try:
        assert wait(lambda: link.ok)
        assert tr.radar_mode == 0                                    # the fake radar starts in presence mode
        squeeze(app, pad)
        app.mode = "scope"
        now = time.monotonic
        assert wait(lambda: step(app, 1) or link.senses.get("rad", now()))
        for _ in range(30):                                          # moving: a mode change would stop the motors,
            step(app, 1)                                             # so none is asked for
            time.sleep(0.01)
        assert app.drive[0] > 0 and not sent(tr, 150) and app.radar_home == 0
        assert link.senses.get("rad", now())["mode"] == 0
        pad.ax["rt"] = 0.0                                           # let go: once it stands still the radar goes to
        assert wait(lambda: step(app, 1) or sent(tr, 150, m=1))      # speed-and-range mode
        assert wait(lambda: (link.senses.get("rad", now()) or {}).get("mode") == 1)
        assert app.final_commands() == ({"T": 150, "m": 0},)         # quitting now would put it back
        step(app, 5)
        assert len(sent(tr, 150)) == 1                               # asked once, not every frame
        app.mode = "main"                                            # page closed: back to presence mode
        assert wait(lambda: step(app, 1) or sent(tr, 150, m=0))
        assert tr.radar_mode == 0 and app.radar_home is None and app.final_commands() == ()
        tr.radar_mode = 1                                            # a radar found in range mode is left in it
        link.senses.clear()
        app.mode = "scope"
        assert wait(lambda: step(app, 1) or app.radar_home == 1)
        app.mode = "main"
        step(app, 5)
        time.sleep(0.2)
        assert len(sent(tr, 150)) == 2 and tr.radar_mode == 1
    finally:
        rd.RADAR_SETTLE_S = settle
        link.close()


def test_perception_adds_up_the_sensors():
    scene = pc.demo_scene(0.0)                                       # a person 1.85 m ahead, dead centre
    d, t = pc.orient(scene["tof"]["d"], pc.TOF_FLIP), pc.orient(scene["amg"]["t"], pc.AMG_FLIP)
    cols, hot = pc.tof_columns(d), pc.hot_spot(t)
    assert abs(cols[3] - 1.85) < 0.05 and cols[0] > 3.0              # the person, and the wall beside them
    assert hot and hot["human"] and abs(pc.bearing_of(hot["col"], pc.AMG_FOV)) < 5
    assert pc.orient(list(range(64)), pc.AMG_FLIP)[56] == 0          # pixel 1 (the first read) drawn bottom left
    assert pc.orient(list(range(64)), pc.TOF_FLIP)[63] == 0          # the ToF upside down: its first zone bottom right
    late = pc.demo_scene(3.0)                                        # the demo walker off to one side: both arrays,
    tc = pc.tof_columns(pc.orient(late["tof"]["d"], pc.TOF_FLIP))
    hs = pc.hot_spot(pc.orient(late["amg"]["t"], pc.AMG_FLIP))
    near = min(range(8), key=lambda i: tc[i] if tc[i] is not None else 99)
    assert abs(near - hs["col"]) <= 1.0                              # each turned its own way, agree where they are
    fix = pc.assess(cols, hot, scene["rad"])
    assert fix["agree"] == 3 and fix["level"] == "HUMAN LOCK" and fix["what"] == "HUMAN"
    assert abs(fix["range"] - 1.85) < 0.01 and fix["motion"].startswith("LEAVING")
    empty = [21.0 + 0.2 * (i % 3) for i in range(64)]
    wall = [900] * 64
    none = pc.assess(pc.tof_columns(wall), pc.hot_spot(empty), {"mode": 1, "n": 0})
    assert none["agree"] == 0 and none["level"] == "NO CONTACT" and none["range"] is None   # a wall is not a person
    radar = pc.assess(pc.tof_columns([pc.TOF_NONE_MM] * 64), pc.hot_spot(empty), {"mode": 1, "n": 1, "range": 6.0, "speed": -0.4})
    assert radar["agree"] == 1 and radar["what"] == "MOVEMENT" and radar["motion"] == "APPROACHING 0.4 m/s"
    assert radar["bearing"] is None and radar["tof_m"] is None       # the radar has no bearing
    pres = pc.assess(None, pc.hot_spot(t), {"mode": 0, "pres": 1})
    assert pres["agree"] == 2 and pres["level"] == "TRACKING" and pres["range"] is None
    kettle = list(empty)
    kettle[10] = 70.0                                                # too hot to be a person
    hs = pc.hot_spot(kettle)
    assert hs and not hs["human"] and pc.assess(None, hs, None)["what"] == "HOT SPOT"
    assert pc.assess(None, None, None)["agree"] == 0
    g = list(range(64))
    assert pc.orient(g, "h")[:8] == [7, 6, 5, 4, 3, 2, 1, 0] and pc.orient(g, "v")[0] == 56
    assert pc.orient(g, "t")[1] == 8 and pc.orient(g[:10]) is None and pc.orient("x") is None
    assert pc.tof_columns([500] * 56 + [120] * 8, rows=(0, 7))[0] == 0.5   # the floor row left out
    fr = [pc.scope_frac(m) for m in (0.0, 0.3, 1.0, 3.5, 12.0, 50.0)]
    assert fr == sorted(fr) and fr[0] == 0.0 and fr[-2] == fr[-1] == 1.0
    assert round(pc.c_to_f(37.0), 1) == 98.6
    shares = pc.spectrum_shares(scene["as"])                         # the stacked histogram's segments
    assert abs(sum(shares) - 1.0) < 1e-9 and shares.index(max(shares)) == 5 and 0.03 < shares[0] < 0.05
    assert pc.spectrum_shares({"F1": 0}) is None                     # dark: nothing to stack
    s = pc.Senses()
    s.add_frame(10.0, {"T": 1001, "tof": {"err": -5}, "rad": {"mode": 0, "pres": 1}})
    assert s.get("rad", 10.5) and s.get("rad", 20.0) is None and s.why_not("tof", 10.5) == "ERROR -5"
    s.add_status({"T": 1012, "present": ["rad", "tof"]})
    assert s.why_not("amg", 10.5) == "NOT FOUND" and s.why_not("tof", 20.0) == "NO DATA"


def test_tof_depth_is_a_mesh_seen_from_behind_the_rover():
    flat = [1000] * 64                                               # a wall 1 m out, square on
    pts = pc.tof_points(flat, 0.1)
    assert all(p[0] > 0.75 for p in pts)                             # everything ahead (corners 26 degrees off)
    assert pts[0][1] < 0 < pts[7][1] and pts[0][2] > 0.1 > pts[56][2]   # column 0 left, row 0 up, row 7 down
    assert all(abs(math.hypot(p[0], p[1], p[2] - 0.1) - 1.0) < 1e-9 for p in pts)   # 1 m along each line of sight
    holes = list(flat)
    holes[9], holes[10] = pc.TOF_NONE_MM, 0
    assert pc.tof_points(holes)[9] is None and pc.tof_points(holes)[10] is None and pc.tof_points(None) is None
    quads, edges = pc.tof_mesh(flat)
    assert len(quads) == 49 and len(edges) == 112                    # one whole surface
    assert len(pc.tof_mesh(holes)[0]) == 49 - 6                      # each missing zone takes out the quads round it
    box = [3200] * 64                                                # a box 1 m out in front of a wall 3.2 m out
    for r in range(3, 8):
        for c in (3, 4):
            box[r * 8 + c] = 1000
    quads, edges = pc.tof_mesh(box)
    assert not any(box[q[0]] != box[q[2]] for q in quads)            # the mesh tears round the box...
    assert (3 * 8 + 3, 3 * 8 + 4) in edges and (3 * 8 + 2, 3 * 8 + 3) not in edges   # ...but holds it together
    assert pc.tof_same(300, 420) and pc.tof_same(2760 - 300, 2760) and not pc.tof_same(2760, 3200)
    near, far, high = pc.chase_view((1.0, 0, 0)), pc.chase_view((2.0, 0, 0)), pc.chase_view((1.0, 0, 0.5))
    assert far[1] > near[1] and high[1] > near[1] and far[2] > near[2] and pc.chase_view((1.0, 0.4, 0))[0] == 0.4
    assert pc.depth_zoom([1086] + [pc.TOF_NONE_MM] * 63) == 1.5 and pc.depth_zoom([300] * 64) == 1.0
    assert pc.depth_zoom([pc.TOF_NONE_MM] * 64) == 4.0 and pc.depth_zoom(None) == 4.0


def blob(col, row=3.0, peak=30.0, base=21.0, cols=8, rows=8):
    """A thermal frame: a warm round blob centred on (col, row) over an even room."""
    return [base + (peak - base) * 2.0 ** -(((c - col) ** 2 + (r - row) ** 2) / 1.2)
            for r in range(rows) for c in range(cols)]


def up(vals, cols=8):
    """A frame as the flow draws it once it has settled: upsampled, nothing blended."""
    f = hf.HeatFlow()
    f.push(0.0, vals, cols)
    return f.view(0.0).img


def test_thermal_flow_blends_old_to_new_over_the_interval():
    f = hf.HeatFlow()
    assert f.view(0.0) is None                                       # nothing yet: nothing made up
    cold, warm = [20.0] * 64, [22.0] * 64                            # an even room warming up: a plain cross-fade
    f.push(10.0, cold)
    v = f.view(10.0)
    assert v.k == 1.0 and np.allclose(v.img, 20.0)                   # the first frame is shown as it is
    f.push(10.2, warm)                                               # 200 ms later: the interval is measured
    assert abs(f.dur - 0.2) < 1e-9
    seen = [float(f.view(10.2 + i * 0.02).img.mean()) for i in range(11)]
    assert abs(seen[0] - 20.0) < 1e-6 and abs(seen[5] - 21.0) < 1e-6 and abs(seen[-1] - 22.0) < 1e-6
    assert all(b > a for a, b in zip(seen, seen[1:]))                # steadily from old to new
    for later in (10.45, 11.0, 11.65):                               # settles on the newest frame: no extrapolation
        v = f.view(later)
        assert v.k == 1.0 and np.allclose(v.img, 22.0)
    assert f.view(10.2 + pc.FRESH_S["amg"] + 0.01) is None           # and never shows it once it is stale
    f.push(10.2, warm)                                               # the same frame again (every draw) changes nothing
    assert f.stamp == 10.2 and len(f.gaps) == 1


def test_thermal_flow_slides_a_moving_blob():
    f = hf.HeatFlow()
    f.push(0.0, blob(2.0))
    f.push(0.2, blob(3.0))                                           # the person stepped one cell right
    mid = f.view(0.3)
    assert abs(mid.col - 2.5) < 0.02 and mid.hot and abs(mid.peak - 30.0) < 0.1   # the crosshair is half way
    ys, xs = np.unravel_index(np.argmax(mid.img), mid.img.shape)
    assert abs((xs + 0.5) / hf.SUB - 0.5 - 2.5) <= 0.3               # ... and so is the blob itself: it slides
    fade = 0.5 * (up(blob(2.0)) + up(blob(3.0)))                     # a plain cross-fade would sag in the middle
    assert mid.img.max() > fade.max() + 1.0
    assert np.allclose(f.view(0.4).img, up(blob(3.0)))              # and it ends exactly on the new frame
    f.push(0.4, blob(7.0, row=6.0))                                  # a jump across the frame is another spot: no slide
    assert f.shift == (0.0, 0.0)
    assert f.view(0.5).col == pc.hot_spot(blob(7.0, row=6.0))["col"]   # the crosshair jumps to it
    early = hf.HeatFlow()                                            # a frame that arrives mid-blend does not jump
    early.push(0.0, blob(2.0))
    early.push(0.2, blob(3.0))
    before = early.view(0.299).img
    early.push(0.3, blob(4.0))
    assert np.abs(early.view(0.3).img - before).max() < 0.1


def test_thermal_flow_never_blends_stale_or_changed_frames():
    f = hf.HeatFlow()
    f.push(0.0, blob(2.0))
    f.push(2.0, blob(5.0))                                           # 2 s gap: the old frame is past FRESH_S
    v = f.view(2.0)
    assert v.k == 1.0 and np.allclose(v.img, up(blob(5.0))) and not f.gaps
    f.push(2.2, blob(5.0), flip="t")                                 # the mounting changed: start afresh
    assert f.view(2.2).k == 1.0 and f.key == (8, 8, "t")
    f.push(2.2, blob(1.0), flip="")                                  # ... even with the same stamp
    assert f.view(2.2).k == 1.0 and f.view(2.2).col < 1.5
    small = blob(1.0, row=1.0, cols=4, rows=4)                       # another frame size: start afresh at that size
    f.push(2.4, small, cols=4)
    v = f.view(2.4)
    assert v.img.shape == (4 * hf.SUB, 4 * hf.SUB) and np.allclose(v.img, up(small, 4))
    f.push(2.5, [1.0] * 10, cols=4)                                  # not a whole frame: ignored
    assert f.stamp == 2.4
    g = hf.HeatFlow(fresh_s=0.6)                                     # nothing older than fresh_s, even mid-chain:
    t, gap, cut = 0.0, 0.2, False                                    # each frame earlier than the last, so no blend
    for i in range(10):                                              # finishes and the old frames linger in the mix
        g.push(t, blob(2.0 + 0.3 * (i % 2)))
        for j in range(8):
            now = t + gap * j / 8
            v = g.view(now)
            assert v.k == 1.0 or now - g.a.oldest <= 0.6             # older data is dropped, not shown
            cut = cut or (v.k == 1.0 and now - g.stamp < g.dur)      # ... by ending the blend early
        t, gap = t + gap, gap * 0.9
    assert cut
    g.reset()
    assert g.view(t) is None


def test_scope_thermal_card_glides_between_readings():
    app, link, pad, tr = make()
    try:
        assert app.heat_flow is not None                             # numpy is there, so the card flows
        app.mode = "scope"
        sn = link.senses
        now = time.monotonic()
        sn.add_frame(now - 0.6, {"amg": {"th": 24.0, "t": blob(2.0)}})
        app.draw()
        sn.add_frame(now - 0.05, {"amg": {"th": 24.0, "t": blob(3.0)}})   # blends over the 0.55 s gap
        app.draw()
        v = app.heat_flow.view(time.monotonic())
        assert v and 2.0 < v.col < 3.0 and 0.0 < v.k < 1.0           # mid-way between the two readings
        app.cfg["amg_flip"] = "h"                                    # turned round: drawn at once, the new way up
        app.draw()
        v = app.heat_flow.view(time.monotonic())
        assert app.heat_flow.key == (8, 8, "h") and v.k == 1.0 and abs(v.col - 4.0) < 1e-9   # 7 - 3, no blend
        sn.clear()
        app.draw()                                                   # the readings stopped: the flow forgets them
        assert app.heat_flow.b is None
    finally:
        link.close()


def test_scope_page_shows_every_sensor_and_says_what_is_missing():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        app.mode = "scope"
        shown = []
        text = app.text
        app.text = lambda txt, *a, **k: shown.append(txt) or text(txt, *a, **k)
        app.draw()                                                   # before any reading: nothing is made up
        joined = " | ".join(shown)
        assert "PERCEPTION" in joined and "NO SENSOR DATA" in joined and "NO CONTACT" in joined, joined
        assert joined.count("NO DATA") >= 5, joined
        now = time.monotonic
        assert wait(lambda: step(app, 1) or (all(link.senses.get(k, now()) for k in pc.KEYS)
                                             and link.senses.get("rad", now())["mode"] == 1
                                             and link.compass.heading is not None))
        del shown[:]
        app.draw()
        joined = " | ".join(shown)
        for title in ("THERMAL", "ToF DEPTH", "LIGHT", "CONTACT", "HUMAN LOCK", "3 OF 3 AGREE", "GAIN 128x", "HDG 0", "680", "19%",
                      "SHARE OF COLOUR"):
            assert title in joined, (title, joined)
        assert "°F" in joined and "°C" not in joined, joined         # this page is in Fahrenheit
        assert "NO DATA" not in joined and "NO COMPASS" not in joined, joined
        app.cfg.update(tof_flip="hv", amg_flip="t", tof_rows=[0, 6])  # the mounting options draw too
        app.draw()
        for ht in (0.3, -1, "x", True):                              # the ToF height, good and bad
            app.cfg["tof_height_m"] = ht
            app.draw()
        assert app.tof_height() == pc.TOF_HEIGHT_M and app.depth_m is not None and app.depth_fit is not None
        link.senses.clear()                                          # readings stop (sensor unplugged): they go stale
        link.senses.add_status({"present": ["tof"]})
        link.sense_on = False
        time.sleep(0.3)
        link.senses.clear()
        link.senses.add_status({"present": ["tof"]})
        del shown[:]
        app.draw()
        joined = " | ".join(shown)
        assert "NOT FOUND" in joined and "NO SENSOR DATA" in joined, joined
    finally:
        link.close()


def test_boost_button_raises_top_speed():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        lin = app.cfg["linear"]
        assert not app.boost                                           # off at every start
        for x in range(0, rd.W, 20):                                   # a tap on BOOST alone never moves the rover
            for y in range(0, 104, 20):
                app.tap(x, y)
                step(app, 1)
                assert app.drive == (0.0, 0.0), (x, y)
        app.boost, app.mode = False, "main"
        squeeze(app, pad)
        assert app.drive == (lin, 0.0)
        assert app.tap(*centre(rd.BOOST_RECT)) and app.boost
        step(app)
        assert app.drive == (round(lin * rd.BOOST_K, 2), 0.0)           # 0.30 -> 0.51 m/s, eased in
        pad.ax.update(ly=0.0, lx=1.0)                                  # spins keep their own turn rate
        step(app)
        assert app.spin_dps and app.drive[0] == 0.0
        pad.ax.update(lx=0.0, ly=-1.0)
        step(app)
        assert app.tap(*centre(rd.BOOST_RECT)) and not app.boost
        step(app)
        assert app.drive == (lin, 0.0)
        app.on_button("y")                                             # the button is on the DATA page too
        assert app.tap(*centre(rd.BOOST_RECT)) and app.boost and app.mode == "data"
    finally:
        link.close()


def test_data_page_shows_every_sensor():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.log.last("gz") and link.log.last("v") and link.log.last("hdg"), 3.5)
        assert wait(lambda: len(link.log.recent("gz", time.monotonic())) >= 3)
        app.mode = "data"
        shown = []
        app.text = lambda txt, *a, **k: shown.append(txt) or pygame.Rect(0, 0, 10, 10)
        app.draw_data()
        joined = " | ".join(shown)
        for title in ("VOLTS", "ROLL, PITCH", "HEADING", "ESP32 CHIP", "GYRO", "ACCEL", "MAGNETOMETER", "WHEEL POWER"):
            assert title in joined, title
        assert "11.60" in joined and "compass 030" not in joined and "compass 30" in joined, joined
        assert "NO DATA YET" not in joined, joined                # every group has readings, both graphs
    finally:
        link.close()


def run_engine(syn, secs, **kw):
    """Feed the engine the same controls for secs; return what it played (int16, stereo)."""
    out = []
    for _ in range(int(secs * es.SR / es.CHUNK)):
        syn.set(**kw)
        out.append(syn.render(es.CHUNK))
    return es.np.concatenate(out)


def share_above(x, hz):
    """Fraction of the sound's power above hz."""
    p = abs(es.np.fft.rfft(x[:, 0].astype(float))) ** 2
    f = es.np.fft.rfftfreq(len(x), 1 / es.SR)
    return p[f > hz].sum() / max(p.sum(), 1e-9)


def test_engine_sound_follows_the_trigger_and_boost_is_unmistakable():
    syn = es.EngineSynth()
    assert not run_engine(syn, 0.5, on=False).any()                      # off: silence
    run_engine(syn, 2.0, on=True)                                          # cranks, catches, settles to idle
    assert syn.state == "running" and syn.counts["bang"] == 1 and abs(syn.rpm - es.IDLE_RPM) < 150
    idle = run_engine(syn, 0.5, on=True)
    assert idle.shape[1] == 2 and idle.dtype == es.np.int16 and idle.any()
    run_engine(syn, 1.0, on=True, rev=1.0)                                 # floored standing, no BOOST: capped revs
    assert 4000 < syn.rpm < 5200 and not syn.limiting
    normal = run_engine(syn, 1.0, on=True, rev=1.0, drive=1 / rd.BOOST_K)  # flat out at normal top speed
    pops = syn.counts["pop"]
    run_engine(syn, 1.5, on=True)                                          # lift off from high revs: it pops
    assert syn.counts["pop"] > pops and abs(syn.rpm - es.IDLE_RPM) < 200
    run_engine(syn, 1.0, on=True, rev=1.0)
    run_engine(syn, 1.0, on=True)
    run_engine(syn, 0.1, on=True, boost=True)                              # BOOST: a bang on engage
    assert syn.counts["bang"] == 2
    run_engine(syn, 1.5, on=True, rev=1.0, boost=True)                     # floored standing: on the limiter
    assert syn.limiting and syn.rpm > 6800
    boosted = run_engine(syn, 1.0, on=True, rev=1.0, drive=1.0, boost=True)
    rms = lambda x: float(es.np.sqrt((x.astype(float) ** 2).mean()))
    assert rms(boosted) > 1.4 * rms(normal) > 1.4 * rms(idle)              # louder each step
    assert share_above(boosted, 1000) > 2 * share_above(normal, 1000)      # the supercharger whine
    run_engine(syn, 0.6, on=True, rev=1.0, drive=1.0, boost=True, od=True)
    assert syn.counts["chirp"] == 1                                        # overdrive: a shift with a chirp
    run_engine(syn, 1.0, on=True, rev=1.0, spin=1.0)                       # a hard spin squeals
    assert syn.squeal > 0.5 and syn.counts["blowoff"] == 1                 # (and BOOST off blew off)
    plain = es.EngineSynth()                                               # fx=False: no muscle-car effects
    run_engine(plain, 2.0, on=True, fx=False)
    run_engine(plain, 1.0, on=True, rev=1.0, drive=0.5, fx=False)
    run_engine(plain, 1.5, on=True, fx=False)                              # lift off: no pops
    run_engine(plain, 0.3, on=True, boost=True, fx=False)                  # BOOST: no bang
    run_engine(plain, 1.5, on=True, rev=1.0, boost=True, fx=False)         # floored standing: no limiter
    calm = run_engine(plain, 1.0, on=True, rev=1.0, drive=1.0, boost=True, fx=False)
    run_engine(plain, 1.0, on=True, rev=1.0, spin=1.0, fx=False)           # BOOST off: no blow-off; tyres still squeal
    assert not any(plain.counts[k] for k in ("bang", "pop", "blowoff")) and not plain.limiting
    assert plain.squeal > 0.5 and plain.state == "running" and plain.rpm > 1000
    assert share_above(calm, 1000) < 0.6 * share_above(boosted, 1000)     # no supercharger whine
    run_engine(syn, 3.0, on=False)                                         # link lost: winds down and stalls
    assert syn.state == "off" and not run_engine(syn, 0.3, on=False).any()


def test_engine_process_reads_the_controls_and_stalls_when_the_app_stops():
    arr = [0.0] * (len(es.FIELDS) + 2)
    ep = es.EngineProcess.__new__(es.EngineProcess)      # the app's side only: no sound process in the drills
    ep.arr = arr
    ep.set(on=True, rev=0.7, drive=0.4, spin=0.0, boost=True, od=False, gain=0.55)
    kw = es.inputs_from(arr, time.monotonic())
    assert kw == dict(on=True, rev=0.7, drive=0.4, spin=0.0, boost=True, od=False, gain=0.55, fx=True)
    ep.set(on=True, fx=False)
    assert not es.inputs_from(arr, time.monotonic())["fx"]
    ep.set(on=True, rev=0.7, drive=0.4, spin=0.0, boost=True, od=False, gain=0.55)
    kw = es.inputs_from(arr, time.monotonic())
    assert not es.inputs_from(arr, time.monotonic() + es.STALE_S + 0.1)["on"]   # the app froze or quit: it stalls
    syn = es.EngineSynth()                                # and the synth takes them as they are
    syn.set(**kw)
    assert syn.inp["boost"] and syn.inp["rev"] == 0.7


class FakeSound:
    def __init__(self, fail=False):
        self.calls, self.pumps, self.fail = [], 0, fail

    def set(self, **kw):
        self.calls.append(kw)

    def pump(self):
        if self.fail:
            raise RuntimeError("audio gone")
        self.pumps += 1

    def close(self):
        pass


def test_engine_follows_the_app_and_the_dpad_sets_its_volume():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-engine.json"   # a file that can be written
        app.sound = snd = FakeSound()
        step(app, 1)
        assert snd.pumps == 1 and snd.calls[-1]["on"] and snd.calls[-1]["gain"] == 1.0
        squeeze(app, pad)
        last = snd.calls[-1]
        assert last["rev"] == 1.0 and abs(last["drive"] - 1 / rd.BOOST_K) < 0.02 and not last["boost"]
        app.toggle_boost()
        step(app)
        assert snd.calls[-1]["boost"] and abs(snd.calls[-1]["drive"] - 1.0) < 0.02
        pad.ax["rt"] = 0.0
        step(app)
        app.on_hat(0, -1)                                              # D-pad down: quieter, and kept
        assert app.cfg["engine"] == "med" and rd.load_config()["engine"] == "med"
        app.on_hat(0, -1), app.on_hat(0, -1), app.on_hat(0, -1)
        assert app.cfg["engine"] == "off"                              # stops at off
        step(app, 1)
        assert not snd.calls[-1]["on"] and snd.calls[-1]["gain"] == 0.0
        app.on_hat(0, 1)
        assert app.cfg["engine"] == "low"
        rows = {r[3]: i for i, r in enumerate(app.control_rows())}
        assert app.control_rows()[rows["engine"]][1] == "Engine LOW"
        assert app.tap(1000, rd.ROW_Y0 + rows["engine"] * rd.ROW_DY + 20) and app.cfg["engine"] == "med"
        app.draw()                                                     # the bee: the whole sound off
        assert snd.calls[-1]["fx"]
        assert app.tap(*app.bee_at) and not app.cfg["engine_fx"] and not rd.load_config()["engine_fx"]
        step(app, 1)
        last = snd.calls[-1]
        assert not last["on"] and last["gain"] == 0.0 and not last["fx"] and app.cfg["engine"] == "med"
        assert app.drive == (0.0, 0.0)                                 # (a tap never drives)
        shown = []
        app.text = lambda txt, *a, **k: shown.append(txt) or pygame.Rect(0, 0, 10, 10)
        app.draw_header()
        del app.text
        assert "SOUND OFF" in shown
        app.on_button("y")                                             # on the DATA page too
        assert app.tap(*app.bee_at) and app.cfg["engine_fx"]
        step(app, 1)                                                   # on again: the engine runs at the kept volume
        assert snd.calls[-1]["on"] and snd.calls[-1]["gain"] == rd.ENGINE_GAIN["med"] and snd.calls[-1]["fx"]
        app.on_button("y")
        app.open_settings()                                            # in settings the D-pad edits settings
        app.on_hat(0, 1)
        assert app.cfg["engine"] == "med" and app.edit["ip"][0] == 193
        app.mode = "main"
        app.focused = False                                            # in the background: the engine stops
        step(app, 1)
        assert not snd.calls[-1]["on"]
        app.focused = True
        app.sound = FakeSound(fail=True)                               # a sound fault: silent, and driving carries on
        squeeze(app, pad)
        assert app.sound is None and app.drive[0] > 0
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


def test_only_one_copy_drives():
    try:
        import fcntl  # noqa: F401
    except ImportError:
        return                                                       # no flock here (Windows): nothing to check
    import subprocess
    with tempfile.TemporaryDirectory() as tmp:
        lock = Path(tmp) / "rover-deck.lock"
        first = rd.one_copy(lock)
        assert first and rd.one_copy(lock) is None                   # a second copy is refused
        env = dict(os.environ, XDG_RUNTIME_DIR=tmp, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", HOME=tmp)
        t0 = time.monotonic()
        run = subprocess.run([sys.executable, str(Path(rd.__file__))], env=env, capture_output=True, text=True,
                             timeout=60)                             # the real app, launched while one is running
        assert run.returncode == 0 and "already running" in run.stderr, run.stderr
        assert time.monotonic() - t0 < 30 and not (Path(tmp) / ".local/state/rover-deck/logs").exists()
        first.close()                                                # the first one quits: the next may start
        again = rd.one_copy(lock)
        assert again and lock.read_text().strip() == str(os.getpid())
        again.close()


def test_session_log():
    """The session log: prints and crashes go in, changes are logged once, old sessions are pruned, never the new one."""
    from pathlib import Path
    from types import SimpleNamespace
    import session_log as sl
    d = Path(tempfile.mkdtemp())
    for i in range(3):
        (d / f"rover-deck-2000010{i}-000000.log").write_text("old")
    log = sl.SessionLog(d, keep=2)
    assert log.path.exists() and len(list(d.glob("rover-deck-*.log"))) == 2
    out, err = sys.stdout, sys.stderr
    log.capture()
    try:
        print("hello from the app")
        app = SimpleNamespace(pad=None, mode="main", status="SQUEEZE TO GO", estop=False, drive=(0.0, 0.0), focused=True)
        link = SimpleNamespace(ok=True, err="", feedback={"v": 11.6}, wheels=(0.0, 0.0))
        log.watch(app, link, 60.0)
        log.watch(app, link, 60.0)                 # nothing changed: no second STATE line
        app.status, link.ok, link.err = "NO LINK", False, "timed out"
        log.watch(app, link, 60.0)
        sys.excepthook(ValueError, ValueError("boom"), None)
    finally:
        log.close()
    assert sys.stdout is out and sys.stderr is err
    text = log.path.read_text()
    assert "out hello from the app" in text and "CRASH" in text and "boom" in text and text.rstrip().endswith("END")
    states = [ln for ln in text.splitlines() if " STATE " in ln]
    assert len(states) == 2 and "status='NO LINK'" in states[1] and "page" not in states[1]
    assert text.count(" TICK ") == 1                # every 5 s, not every frame
    sys.excepthook = sys.__excepthook__


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
