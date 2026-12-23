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
import track_spin as ts  # noqa: E402
import preview  # noqa: E402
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
        assert wait(lambda: link.ok)                                            # (without a link the status is NO LINK)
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
        assert app.tap(*centre(rd.DATA_RECT)) and app.mode == "scope"  # the header button steps on: SCOPE,
        assert app.tap(*centre(rd.DATA_RECT)) and app.mode == "rec"    # RECORDINGS, then the dash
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
        app.on_button("y")                                           # the third press: RECORDINGS, which shows them too
        step(app, 1)
        assert app.mode == "rec" and link.sense_on and link.poll_s == rd.SCOPE_POLL_S
        app.on_button("y")                                           # the fourth press: back to the dash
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
    cols, hot = pc.tof_ranges(pc.tof_zones(d)), pc.hot_spot(t)
    assert abs(cols[3] - 1.85) < 0.05 and cols[0] > 3.0              # the person, and the wall beside them
    assert hot and hot["human"] and abs(pc.bearing_of(hot["col"], pc.AMG_FOV)) < 5
    assert pc.orient(list(range(64)), pc.AMG_FLIP)[56] == 0          # pixel 1 (the first read) drawn bottom left
    assert pc.orient(list(range(64)), pc.TOF_FLIP)[63] == 0          # the ToF upside down: its first zone bottom right
    late = pc.demo_scene(3.0)                                        # the demo walker off to one side: both arrays,
    tc = pc.tof_ranges(pc.tof_zones(pc.orient(late["tof"]["d"], pc.TOF_FLIP)))
    hs = pc.hot_spot(pc.orient(late["amg"]["t"], pc.AMG_FLIP))
    near = min(range(8), key=lambda i: tc[i] if tc[i] is not None else 99)
    assert abs(near - hs["col"]) <= 1.0                              # each turned its own way, agree where they are
    fix = pc.assess(cols, hot, scene["rad"])
    assert fix["agree"] == 3 and fix["level"] == "HUMAN LOCK" and fix["what"] == "HUMAN"
    assert abs(fix["range"] - 1.85) < 0.01 and fix["motion"].startswith("LEAVING")
    empty = [21.0 + 0.2 * (i % 3) for i in range(64)]
    wall = [900] * 64
    none = pc.assess(pc.tof_ranges(pc.tof_zones(wall)), pc.hot_spot(empty), {"mode": 1, "n": 0})
    assert none["agree"] == 0 and none["level"] == "NO CONTACT" and none["range"] is None   # a wall is not a person
    radar = pc.assess(pc.tof_ranges(pc.tof_zones([pc.TOF_NONE_MM] * 64)), pc.hot_spot(empty), {"mode": 1, "n": 1, "range": 6.0, "speed": -0.4})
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
    assert pc.tof_columns([500] * 56 + [195] * 8) == [0.5] * 8     # as read; the floor in the bottom row is not a thing
    assert pc.tof_columns([4000] * 32 + [1464] * 8 + [483] * 8 + [283] * 8 + [195] * 8) == [None] * 8   # an empty floor
    assert pc.tof_columns([500] * 8 + [4000] * 56, rows=(1, 8)) == [None] * 8 and pc.tof_columns(None) is None
    assert round(pc.c_to_f(37.0), 1) == 98.6
    shares = pc.spectrum_shares(scene["as"])                         # the stacked histogram's segments
    assert abs(sum(shares) - 1.0) < 1e-9 and shares.index(max(shares)) == 5 and 0.03 < shares[0] < 0.05
    assert pc.spectrum_shares({"F1": 0}) is None                     # dark: nothing to stack
    s = pc.Senses()
    s.add_frame(10.0, {"T": 1001, "tof": {"err": -5}, "rad": {"mode": 0, "pres": 1}})
    assert s.get("rad", 10.5) and s.get("rad", 20.0) is None and s.why_not("tof", 10.5) == "ERROR -5"
    s.add_status({"T": 1012, "present": ["rad", "tof"]})
    assert s.why_not("amg", 10.5) == "NOT FOUND" and s.why_not("tof", 20.0) == "NO DATA"


def test_tof_zones_tell_floor_walls_drops_and_the_rover_apart():
    h = pc.TOF_HEIGHT_M
    floor = [int(1000 * h / math.tan(math.radians((r - 3.5) * 7.5))) for r in range(4, 8)]   # where each row meets it
    room = [pc.TOF_NONE_MM] * 32 + [floor[r] for r in range(4) for _ in range(8)]   # an empty floor, nothing ahead
    z = pc.tof_zones(room)
    assert all(v is None for v in z[:32]) and all(v.kind == "floor" for v in z[32:])
    assert pc.tof_ahead(z) == (None, "") and pc.tof_ranges(z) == [None] * 8      # the floor is not in the way
    assert z[56].y0 < z[56].y1 < 0 < z[63].y0 and z[56].near < z[56].x < z[56].far   # column 0 is on the left
    assert z[32].far == math.inf and z[40].far < z[32].near + 0.01                 # the horizon row; rows join up
    wall = [min(v, 1000) for v in room]                              # a wall 1 m out, square on
    z = pc.tof_zones(wall)
    assert [z[r * 8].kind for r in range(8)] == ["wall"] * 4 + ["floor"] * 4       # it stands on the floor, to the top
    assert pc.tof_ahead(z) == (1.0, "wall") and abs(pc.tof_ranges(z)[3] - 1.0) < 0.01
    assert z[0].z0 > pc.TOF_OVER_M and z[24].z0 < h < z[24].z1       # its top is high up; row 3 looks level
    table = [1000] * 16 + room[16:]                                  # only overhead: the two rows that look up most
    z = pc.tof_zones(table)
    assert {v.kind for v in z[:16]} == {"over"} and pc.tof_ahead(z) == (None, "")  # the rover drives under it
    assert abs(pc.tof_ranges(z)[3] - 1.0) < 0.01                     # but it is still a solid thing (the ToF's vote)
    box = list(room)
    box[60] = 100                                                    # a low thing 0.10 m ahead, nearer than the floor
    assert pc.tof_zones(box)[60].kind == "wall" and pc.tof_ahead(pc.tof_zones(box)) == (0.1, "wall")
    assert pc.tof_ahead(pc.tof_zones(box, own=0.2)) == (None, "")    # "tof_self_m" 0.2: that near is the rover itself
    box[60], box[3] = 90, 0                                          # the default: nearer than 0.10 m is the rover
    z = pc.tof_zones(box)
    assert z[60].kind == "self" and z[3] is None and pc.tof_ahead(z) == (None, "")
    edge = list(room)
    edge[51], edge[52] = 800, 800                                    # no floor where row 6 should meet it: a drop
    z = pc.tof_zones(edge)
    at, what = pc.tof_ahead(z)
    assert z[51].kind == "drop" and what == "drop" and abs(at - h / math.tan(math.radians(22.5))) < 1e-6
    side = list(room)
    side[24] = 500                                                   # a post 0.5 m out, far to the left: not in the path
    z = pc.tof_zones(side)
    assert z[24].kind == "wall" and pc.tof_ahead(z) == (None, "") and pc.tof_nearest(z)[0].x == 0.5
    assert pc.tof_zones(None) is None and pc.tof_ranges(None) is None and pc.tof_nearest(None) is None
    assert pc.tof_ahead(None) == (None, "") and len(pc.tof_zones(room, 0.0)) == 64
    real = [pc.tof_zones(pc.orient(preview.FRAMES[k], pc.TOF_FLIP)) for k in ("real1", "real2")]   # off the rover
    kinds = [[v.kind for v in zs if v] for zs in real]
    assert kinds[0].count("floor") >= 8 and kinds[0].count("self") >= 4 and kinds[1].count("drop") >= 1
    assert 0.3 < pc.tof_nearest(real[0])[0].x < 0.4                  # the thing on the left of the morning's frame
    assert pc.tof_ahead(real[0])[0] > 0.3 and pc.tof_ahead(real[1])[0] > 0.2   # the rover's own nose is not in the way
    own = [4000] * 64
    own[52], own[53], own[60], own[50] = 50, 150, 120, 150           # a zone the rover blocks, two beside it, one apart
    z = pc.tof_zones(own)
    assert [z[i].kind for i in (52, 53, 60, 50)] == ["self", "self", "self", "wall"]   # half blocked: the rover too
    own[44] = 260
    assert pc.tof_zones(own)[44].kind == "wall"                      # but not a thing further off than TOF_SPILL_M
    near, far = pc.drive_view((1.0, 0.2, 0.0)), pc.drive_view((2.0, 0.2, 0.0))     # the drive view: in perspective
    assert far[1] > near[1] and far[2] > near[2] and 0 < far[0] < near[0]          # further: higher up, and smaller
    assert pc.drive_view((1.0, 0.0, 0.5))[1] > near[1] and pc.drive_view((-1.0, 0.0, 0.0)) is None
    assert pc.drive_view((400.0, 0.0, 0.0))[1] < math.tan(math.radians(pc.VIEW_CAM[2]))   # the floor ends at a horizon
    assert pc.plan_range(None) == 4.0 and pc.plan_range(1.0) == 2.0 and pc.plan_range(2.5, 2.0) == 4.0
    assert pc.plan_range(1.6, 2.0) == 2.0 and pc.plan_range(1.6, 4.0) == 4.0       # in between: it stays as it was


def test_tof_leaned_up_sees_less_floor_and_still_sorts_it():
    h, lean = pc.TOF_HEIGHT_M, 15.0
    assert all(pc.row_ahead(i, 0.0) == 1.0 for i in range(0, 64, 8))   # level: the reading is how far ahead it is
    looks = [lean + (3.5 - r) * 7.5 for r in range(8)]               # each row's middle, degrees above level
    floor_rows = [r for r in range(8) if looks[r] < 0]
    assert floor_rows == [6, 7]                                      # leaned 15 up: two rows on the floor, not four
    # an empty floor as the leaned sensor reads it: along its own axis, so more than how far ahead the floor is
    room = [pc.TOF_NONE_MM] * 64
    for r in floor_rows:
        ahead = h / math.tan(math.radians(-looks[r]))
        room[r * 8:r * 8 + 8] = [int(1000 * ahead / pc.row_ahead(r * 8, lean))] * 8
    z = pc.tof_zones(room, pitch=lean)
    assert all(v is None for v in z[:48]) and all(v.kind == "floor" for v in z[48:])
    assert abs(z[48].x - h / math.tan(math.radians(3.75))) < 0.01 and z[48].far == math.inf   # row 6 reaches the horizon
    assert z[56].near > 0.35                                          # the floor starts past 0.36 m, not at 0.2 m
    # read as level, the same frame would be wrong: row 6 would look further down, so its floor reads as a drop
    assert pc.tof_zones(room, pitch=0.0)[48].kind == "drop"
    wall = [min(v, 1000) for v in room]                               # a wall 1 m out: the rows that look up see it
    wall[:48] = [int(1000 / pc.row_ahead(i, lean)) for i in range(48)]
    z = pc.tof_zones(wall, pitch=lean)
    assert all(abs(v.x - 1.0) < 0.01 and v.kind == "wall" for v in z[:48])   # one wall, from the floor up
    assert z[0].z1 > 1.0 and abs(z[40].z0 - h) < 1e-6                  # the top row reaches 1.1 m up it; row 5 starts level
    old = pc.TOF_PITCH_DEG
    try:                                                              # the demo scene follows the setting too
        pc.TOF_PITCH_DEG = lean
        zs = pc.tof_zones(pc.orient(pc.demo_scene(3.0)["tof"]["d"], pc.TOF_FLIP))
        assert {v.kind for v in zs[48:] if v} <= {"floor", "wall"} and any(v and v.kind == "floor" for v in zs[56:])
    finally:
        pc.TOF_PITCH_DEG = old


def test_tof_frames_off_the_leaned_hood_show_no_wall_or_drop_that_is_not_there():
    """Readings from the rover, 2026-12-23 (local/tof_cal.py recordings; the sensor leans back 13 degrees, 0.100 m up).
    As first sorted, the open floor showed a wall 0.18 to 0.25 m ahead in a quarter of the frames (the nose, read
    through the zones beside it) and a wall 0.8 m off flipped the path's end between that wall and a drop."""
    lean = dict(height=0.100, pitch=13.0)
    none = [pc.TOF_NONE_MM] * 8
    floor = [352, 369, 390, 394, 393, 369, 24, 335]                  # the bottom row over an open floor: the nose is
    z = pc.tof_zones(none * 7 + floor, **lean)                       # zone 62
    assert [v.kind for v in z[56:]] == ["floor"] * 6 + ["self", "floor"] and pc.tof_ahead(z) == (None, "")
    for nose, left, right in ((12, 150, 230), (6, 369, 140), (49, 100, 4)):   # the nose under TOF_MIN_MM, and read
        z = pc.tof_zones(none * 7 + floor[:5] + [left, nose, right], **lean)  # by the zones beside it
        assert z[62].kind == "self" and pc.tof_ahead(z) == (None, ""), (nose, left, right)
        assert all(v is None or v.kind in ("floor", "self") for v in z[56:])
    z = pc.tof_zones(none * 6 + [4000, 4000, 4000, 4000, 4000, 4000, 230, 4000] + floor, **lean)
    assert z[54].kind == "wall" and pc.tof_ahead(z)[1] == "wall"     # a thing above the nose zone is still a thing
    z = pc.tof_zones(none * 7 + [352, 369, 390, 230, 393, 369, 24, 335], **lean)
    assert z[59].kind == "wall"                                      # and so is one two zones from it

    wall = [1050, 1021, 980, 957, 940, 936, 936, 929, 996, 948, 926, 910, 901, 888, 877, 879,   # a wall 0.800 m off by
            935, 908, 895, 886, 878, 865, 850, 845, 896, 879, 871, 866, 858, 842, 827, 814,     # tape, the rover 5
            869, 854, 851, 846, 839, 823, 806, 791, 839, 828, 824, 819, 810, 796, 783, 770,     # degrees off square
            799, 788, 783, 779, 771, 758, 745, 733]
    for foot in ([360, 381, 408, 427, 413, 418, 19, 334], [360, 381, 408, 696, 669, 702, 19, 334],
                 [360, 381, 408, 759, 752, 746, 3, 731]):            # the middle floor zones: the floor, a mix, the
        z = pc.tof_zones(wall + foot, **lean)                        # wall's foot
        at, what = pc.tof_ahead(z)
        assert what == "wall" and 0.76 < at < 0.84, (foot, at, what)
        assert not any(v and v.kind == "drop" for v in z), foot
    hole = pc.tof_zones(none * 7 + [900] * 6 + [24, 900], **lean)    # no wall there: reading past the floor is a drop
    assert hole[59].kind == "drop" and pc.tof_ahead(hole)[1] == "drop"
    far = pc.tof_zones([2500] * 48 + none + [900] * 6 + [24, 900], **lean)   # nor does a wall much further off make
    assert far[59].kind == "drop" and pc.tof_ahead(far)[1] == "drop"         # it the wall's foot

    st = pc.Steady()                                                 # the floor row jitters 11 to 19 mm (1 sigma): its
    jitter = (0, 14, -12, 19, -17, 8, -19, 16, -6, 11)               # zones stay put, and nothing is in the way
    seen = []
    for k in range(40):
        row = [v + jitter[(k + c) % len(jitter)] for c, v in enumerate(floor[:6])] + [24 + k % 9, 335]
        st.push(k, none * 7 + row, k * 0.2, turning=False, **lean)
        calm = st.view(k * 0.2 + 0.1)
        seen.append([calm.zones[i].x for i in range(56, 62)])
        assert calm.what == "" and calm.said is None
    assert seen[0] == seen[-1]                                       # (as first written the 20 mm band moved them)


def test_a_floor_that_reads_nothing_is_a_drop():
    """Readings from the rover, 2026-12-23 (local/tof_cal.py recording 20261223-084038): parked 0.2 m back from a real
    edge, the bottom row past the edge read "no target" (4000), not a long distance. As first sorted that was nothing
    at all, and the path showed open in 110 of 142 frames."""
    lean = dict(height=0.100, pitch=13.0)
    none = [pc.TOF_NONE_MM] * 8
    edges = ([313, 4000, 2748, 4000, 4000, 4000, 14, 15], [313, 4000, 4000, 4000, 4000, 4000, 16, 4000],
             [307, 4000, 4000, 4000, 4000, 4000, 26, 17])            # the bottom row; the left zone still saw floor
    for row in edges:
        z = pc.tof_zones(none * 7 + row, **lean)
        at, what = pc.tof_ahead(z)
        assert what == "drop" and at == z[59].near and 0.30 < at < 0.36, (row, at, what)
        assert z[56].kind == "floor" and z[59].kind == "drop" and z[62].kind == "self"
        assert all(v is None for v in z[:56])                        # the rows above: too far out to be sure of a floor
    z = pc.tof_zones(none * 7 + edges[1], sure=0.0, **lean)          # "tof_floor_sure_m": 0 switches the rule off
    assert z[59] is None and pc.tof_ahead(z) == (None, "")
    assert pc.tof_zones(none * 8, height=0.0, pitch=13.0)[59] is None   # no height: nothing looks at the floor

    floor = [352, 369, 390, 394, 393, 369, 24, 335]                  # an open floor ...
    gap = floor[:3] + [4000] + floor[4:]                             # ... with one reading missed (1 in 600 there)
    assert pc.tof_ahead(pc.tof_zones(none * 7 + gap, **lean))[1] == "drop"                  # sorted alone, it counts
    assert pc.tof_ahead(pc.tof_zones(none * 7 + gap, before=none * 7 + floor, **lean)) == (None, "")   # read before
    assert pc.tof_ahead(pc.tof_zones(none * 7 + gap, before=none * 7 + gap, **lean))[1] == "drop"      # twice running

    st = pc.Steady()                                                 # Steady takes the middle of three: one miss is
    for k in range(10):                                              # not a drop
        st.push(k, none * 7 + (gap if k == 5 else floor), k * 0.2, turning=False, **lean)
        assert st.view(k * 0.2 + 0.1).what == "", k
    whats = []
    for k in range(10, 14):                                          # the floor goes: a drop from the second frame on
        st.push(k, none * 7 + edges[1], k * 0.2, turning=False, **lean)
        whats.append(st.view(k * 0.2 + 0.1).what)
    assert whats == ["", "drop", "drop", "drop"], whats

    app, link, pad, tr = make()                                      # the app's own sorting of single frames (the
    app.cfg.update(tof_height_m=0.100, tof_pitch_deg=13.0, tof_flip="")   # tracking creep, the scan spin)
    frame = lambda row: {"d": none * 7 + row}
    assert pc.tof_ahead(app.zones_of(frame(floor), 10.0)) == (None, "")
    assert pc.tof_ahead(app.zones_of(frame(gap), 10.2)) == (None, "")        # one miss: the frame before read it
    assert pc.tof_ahead(app.zones_of(frame(gap), 10.2)) == (None, "")        # (the same frame asked for again)
    assert pc.tof_ahead(app.zones_of(frame(gap), 10.4))[1] == "drop"         # twice running: the floor is gone
    assert pc.tof_ahead(app.zones_of(frame(floor), 10.6)) == (None, "")
    assert pc.tof_ahead(app.zones_of(frame(gap), 12.0))[1] == "drop"         # nothing recent before it: taken as it is
    app.cfg["tof_floor_sure_m"] = 0
    assert pc.tof_ahead(app.zones_of(frame(edges[1]), 12.2)) == (None, "")   # switched off in deck.json


def test_tof_views_are_steadied_and_eased_so_they_do_not_flash():
    h = pc.TOF_HEIGHT_M
    floor = [int(1000 * h / math.tan(math.radians((r - 3.5) * 7.5))) for r in range(4, 8)]
    room = [pc.TOF_NONE_MM] * 32 + [floor[r] for r in range(4) for _ in range(8)]   # an empty floor, nothing ahead
    wall = [min(v, 1000) for v in room]                              # a wall 1 m out, square on
    st, clock = pc.Steady(), [0.0, 0]

    def run(frames, turning: bool = False) -> list:
        """The rover sends these frames 0.2 s apart; the screen draws 60 times a second. Every view drawn."""
        out = []
        for d in frames:
            clock[1] += 1
            st.push(clock[1], d, clock[0], turning=turning)
            for _ in range(12):
                out.append(st.view(clock[0]))
                clock[0] += 1 / 60
        return out

    assert st.view(0.0) is None                                      # nothing has come yet
    views = run([room] * 3)
    v = views[0]
    assert v.said is None and v.ahead is None and v.what == "" and all(lv == 0.0 for _, lv in v.drawn)
    assert {z.kind for z, _ in views[5].drawn} == {"floor"} and all(0.0 < lv < 1.0 for _, lv in views[5].drawn)
    assert all(lv == 1.0 for _, lv in views[-1].drawn)               # the floor fades in, it does not pop
    blip = list(room)                                                # one stray reading changes nothing
    blip[27] = 600
    assert all(v.zones[27] is None and v.said is None for v in run([blip, room, room]))
    # A wall that stays is taken up on its second frame, and the picture moves to it without a jump.
    assert all(v.said is None for v in run([wall]))                  # the first frame: it could be a stray one
    views = run([wall] * 5)
    v = views[0]
    assert v.zones[27].kind == "wall" and v.said == 1.0 and v.what == "wall"
    assert all(lv == 0.0 for z, lv in v.drawn if z.kind == "wall")   # the blocks start flat on the floor ...
    levels = [min(lv for z, lv in v.drawn if z.kind == "wall") for v in views]
    assert levels == sorted(levels) and 0.0 < levels[4] < 1.0 and levels[-1] == 1.0   # ... and rise out of it
    ends = [v.ahead for v in views]
    assert ends == sorted(ends, reverse=True) and ends[0] > 2.0 and abs(ends[-1] - 1.0) < 0.01   # the bar slides in
    assert max(a - b for a, b in zip(ends, ends[1:])) < 0.5          # ... a little each screen frame
    assert abs(views[-1].walls[3][0] - 1.0) < 0.01 and views[-1].walls[3][1] == 1.0   # the plan's bar does the same
    # The printed distance keeps still under jitter, and follows a real change at once.
    jitter = [[min(v0, 1000 + (7, -6, 3, -8, 5)[n % 5]) for v0 in room] for n in range(20)]
    assert {v.said for v in run(jitter)} == {1.0}
    views = run([[min(v0, 700) for v0 in room]] * 5)
    first = next(v for v in views if v.said == 0.7)
    assert 0.7 < first.ahead <= 1.01 and abs(views[-1].ahead - 0.7) < 0.01   # said at once; drawn on its way there
    # A wall that flickers in and out stays shown; one that has really gone goes after the hold, by sinking.
    assert all(v.zones[27].kind == "wall" for v in run([wall if n % 2 else room for n in range(10)]))
    views = run([room] * 12)
    left = next(i for i, v in enumerate(views) if v.zones[27] is None)
    assert pc.TOF_HOLD_S - 0.01 <= (left + 12) / 60 <= pc.TOF_HOLD_S + 0.41, left   # (the last wall frame came 12 before)
    assert any(z.kind == "wall" and 0.0 < lv < 1.0 for z, lv in views[left].drawn)   # sinking as the zone lets go
    assert views[left].said is None and views[left].ahead is not None   # the words say OPEN, the bar slides away
    assert not any(z.kind == "wall" for z, _ in views[-1].drawn) and views[-1].ahead is None
    # A floor zone that reads far every other frame (no floor there) shows a drop steadily, not a flash of red.
    edge = list(room)
    edge[51] = 800
    seen = [v.zones[51].kind for v in run([edge if n % 2 else room for n in range(12)])][::12]
    assert seen[:3] == ["floor"] * 3 and set(seen[3:]) == {"drop"}, seen
    # Turning, the picture changes anyway: readings are taken as they come, with no hold.
    assert run([wall], turning=True)[0].zones[27].kind == "wall"
    assert run([room], turning=True)[0].zones[27] is None
    # The page was away: what it knew is old, so it starts again. The sensor gone quiet empties it.
    assert run([wall, wall])[-1].zones[27].kind == "wall"
    clock[0] += 60.0
    assert run([room])[0].zones[27] is None
    st.push(-1, None, clock[0])
    assert st.view(clock[0]) is None
    assert pc.ease(None, 2.0, 0.1) == 2.0 and pc.ease(2.0, 1.0, 0.0) == 2.0
    assert 2.0 - pc.ease(2.0, 1.0, 0.1) > pc.ease(1.0, 2.0, 0.1) - 1.0   # coming nearer is followed faster


def test_scan_spin_turns_only_while_a_is_held_and_maps_the_ways_out():
    sc = pc.Scan()                                                   # the map by itself: a turn round the demo room
    for off in range(0, 366, 8):
        sc.add(pc.tof_zones(pc.orient(pc.demo_scene(100.0, 1, 30.0 + off)["tof"]["d"], pc.TOF_FLIP)), off)
    assert all(b is not None for b in sc.bins)
    ways = sc.openings()
    mids = sorted(round(w[0]) for w in ways)
    assert len(ways) == 2 and abs(mids[0] - 73) <= 8 and abs(mids[1] - 180) <= 8, ways   # the doorway, the gap behind
    assert all(0.4 < w[2] < 1.0 for w in ways) and ways[0][2] >= ways[1][2]              # each under its true 0.9 m
    assert abs(sc.bins[0] - 1.6) < 0.2 and abs(sc.bins[54] - 1.8) < 0.1                   # the person ahead, the left wall
    assert pc.demo_wall(0.0) == 3.2 and pc.demo_wall(75.0) is None and abs(pc.demo_wall(270.0) - 1.8) < 1e-9
    empty, clear = pc.Scan(), pc.Scan()
    clear.add([None] * 64, 0.0)                                      # one frame that saw nothing: open, but only there
    assert empty.openings() == [] and clear.openings()[0][1] == 60.0 and clear.bins.count(None) == 60
    clear.bins = [4.0] * 72
    assert clear.openings() == [(0.0, 360.0, None)]
    app, link, pad, tr = make()
    dps, lag = pc.SCAN_DPS, pc.SCAN_LAG_S
    try:
        pc.SCAN_DPS, pc.SCAN_LAG_S = 150.0, 0.0                      # a quick turn for the test; the sim has no lag
        assert wait(lambda: link.ok)
        moving = lambda: any(m.get("T") == 1 and m["L"] for m in tr.log[-6:])
        app.on_button("a")                                           # not on the SCOPE page: nothing
        step(app, 1)
        assert not app.scanning and app.scan is None
        app.mode = "scope"
        app.on_button("a")                                           # a press that is not held: no spin
        step(app, 1)
        assert not app.scanning and app.status == "SQUEEZE TO GO" and app.drive == (0.0, 0.0)
        pad.btn["a"] = True
        app.on_button("a")
        step(app, 1)
        assert app.scanning and app.status == "SCANNING" and app.spin_dps == 150.0
        assert wait(lambda: step(app, 1) or (link.gz or 0.0) > 100.0) and moving()       # it turns, held on the gyro
        app.on_button("b")                                           # B: stopped at once, and A still down does nothing
        assert wait(lambda: not link.spin.active and last_drive(tr) == (0.0, 0.0), 0.5)
        step(app, 30)
        assert not app.scanning and app.status == "SQUEEZE TO GO" and app.drive == (0.0, 0.0)
        app.on_button("a")
        step(app, 1)
        assert app.scanning
        pad.btn["a"] = False                                         # let go: it ends, and stays ended
        step(app, 1)
        assert not app.scanning and wait(lambda: step(app, 1) or (not link.spin.active and last_drive(tr) == (0.0, 0.0)))
        pad.btn["a"] = True
        step(app, 5)
        assert not app.scanning and app.drive == (0.0, 0.0)          # holding A again without a new press: nothing
        for stop in ("trigger", "page", "focus", "link"):            # each of these ends a scan too
            pad.btn["a"] = True
            app.mode, app.focused, tr.fail = "scope", True, False
            pad.ax["rt"] = 0.0
            assert wait(lambda: step(app, 1) or link.ok)
            app.on_button("a")
            step(app, 1)
            assert app.scanning, stop
            if stop == "trigger":
                pad.ax["rt"] = 1.0
            elif stop == "page":
                app.mode = "main"
            elif stop == "focus":
                app.focused = False
            else:
                tr.fail = True
                assert wait(lambda: step(app, 1) or not link.ok, 6.0)
            step(app, 1)
            assert not app.scanning, stop
        pad.ax["rt"], tr.fail, app.mode, app.focused = 0.0, False, "scope", True
        assert wait(lambda: step(app, 1) or link.ok)
        step(app, 30)
        app.on_button("a")                                           # held all the way round: it stops by itself
        assert wait(lambda: step(app, 1) or not app.scanning, 12.0) and app.scan.turned >= 360.0
        assert wait(lambda: step(app, 1) or (not link.spin.active and last_drive(tr) == (0.0, 0.0)))
        assert sum(b is not None for b in app.scan.bins) >= 68 and app.scan.openings(), app.scan.bins
        shown = []
        text = app.text
        app.text = lambda txt, *a, **k: shown.append(txt) or text(txt, *a, **k)
        for big in (False, True):                                    # the map draws, small and opened out
            app.tof_big = big
            app.draw()
        assert any(w.startswith("SCAN: ") for w in shown) and "VIEW 4 m ALL ROUND" in shown, shown
        pad.btn["a"] = False
        squeeze(app, pad)                                            # driving off the spot drops the map
        assert wait(lambda: step(app, 1) or app.scan is None, 6.0)
    finally:
        pc.SCAN_DPS, pc.SCAN_LAG_S = dps, lag
        link.close()


def test_tracking_spin_is_tapped_on_works_in_bursts_and_every_stop_switches_it_off():
    """The one thing a tap can set moving. Sim only: the demo rover turns but does not travel, so the creep is seen
    as wheel commands, never as a range that closes."""
    app, link, pad, tr = make()
    demo = pc.demo_scene
    keep = (ts.ARM_S, ts.PERIOD_S, ts.SETTLE_S, ts.CREEP_MAX_M)
    pc.demo_scene = lambda t, mode=1, yaw=30.0: demo(1.47, mode, yaw)   # the demo person stood still: 19 degrees to
    spot = centre(rd.CONTACT_RECT)                                      # the right of the first heading, 2.5 m off
    wheels = lambda: [(m["L"], m["R"]) for m in tr.log if m.get("T") == 1]
    stopped = lambda: not link.spin.active and last_drive(tr) == (0.0, 0.0)

    def arm():
        """Back to the start, trigger let go, and the card tapped: on, and nothing moves yet."""
        pad.ax.update(rt=0.0, ly=0.0)
        app.mode, app.focused, app.tof_big, tr.fail, tr.yaw = "scope", True, False, False, 30.0
        app.tspin.stop()
        assert wait(lambda: step(app, 1) or (link.ok and stopped() and app.track_look().fix["thermal"]), 6.0)
        assert app.tap(*spot) and app.tspin.on and app.tspin.phase == ts.WAIT
        step(app, 1)
        assert app.status == "TRACK ON" and app.drive == (0.0, 0.0)

    try:
        ts.ARM_S, ts.PERIOD_S, ts.SETTLE_S, ts.CREEP_MAX_M = 0.4, 30.0, 1.0, 0.12
        assert wait(lambda: link.ok)
        app.tap(*spot)                                               # the dash: the card is not there
        assert not app.tspin.on
        app.mode = "scope"
        for x in range(10, rd.W, 30):                                # on the SCOPE page only the CONTACT card does it,
            for y in range(10, rd.H, 30):                            # ... and not while the ToF card covers the page
                for big in (False, True):
                    app.mode, app.tof_big = "scope", big
                    app.tspin.stop()
                    app.tap(x, y)
                    rx, ry, rw, rh = rd.CONTACT_RECT
                    assert app.tspin.on == (not big and rx <= x < rx + rw and ry <= y < ry + rh), (x, y, big)
        app.tspin.stop()
        app.mode, app.tof_big = "scope", False
        step(app, 1)
        tr.fail = True                                               # no link: the tap does nothing
        assert wait(lambda: step(app, 1) or not link.ok, 6.0)
        app.tap(*spot)
        assert not app.tspin.on
        arm()
        shown = []
        text = app.text
        app.text = lambda txt, *a, **k: shown.append(txt) or text(txt, *a, **k)
        app.draw()
        app.text = text
        assert any(t.startswith("TRACK ") and t.endswith(" s") for t in shown) and "TRACK: ARMED" in shown, shown
        # a burst with nothing held: it turns clockwise to the person, stands still, then creeps straight at them
        assert wait(lambda: step(app, 1) or app.status == "TRACK: TURN", 3.0) and app.spin_dps < 0.0
        assert not pad.ax["rt"] and not any(pad.btn.values())
        assert wait(lambda: step(app, 1) or app.status == "TRACK: MOVE", 12.0), (app.status, app.tspin.note)
        assert abs(tr.yaw - 49.0) <= ts.AIM_DEG, tr.yaw              # the person is on the nose
        assert wait(lambda: step(app, 1) or any(l == r and l > 0.0 for l, r in wheels()[-3:]))
        assert wait(lambda: step(app, 1) or app.tspin.phase == ts.WAIT, 4.0) and app.tspin.note == "MOVED CLOSER"
        assert wait(lambda: step(app, 1) or stopped()) and app.tspin.on
        n = len(tr.log)
        step(app, 90)                                                # between bursts it stands still
        assert app.status == "TRACK ON" and not any(m.get("T") == 1 and (m["L"] or m["R"]) for m in tr.log[n:])
        assert 20.0 < app.tspin.due_in(time.monotonic()) < 30.0
        assert app.tap(*spot) and not app.tspin.on                   # a second tap: off
        step(app, 1)
        assert app.status == "SQUEEZE TO GO"
        # B, mid-turn: stopped at once and off for good
        arm()
        assert wait(lambda: step(app, 1) or (app.status == "TRACK: TURN" and (link.gz or 0.0) < -5.0), 3.0)
        app.on_button("b")
        assert not app.tspin.on and app.tspin.why == "STOPPED: B"
        assert wait(lambda: step(app, 1) or stopped(), 0.5)
        step(app, 60)
        assert not app.tspin.on and app.drive == (0.0, 0.0) and app.status == "SQUEEZE TO GO"
        # each of these switches it off too, and it does not come back by itself
        for stop in ("page", "settings", "focus", "pad", "link"):
            arm()
            assert wait(lambda: step(app, 1) or app.status == "TRACK: TURN", 3.0), stop
            if stop == "page":
                app.on_button("y")
            elif stop == "settings":
                app.on_button("back")
            elif stop == "focus":
                app.focused = False
            elif stop == "pad":
                app.pad = None
            else:
                tr.fail = True
                assert wait(lambda: step(app, 1) or not link.ok, 6.0)
            step(app, 1)
            assert not app.tspin.on and app.drive == (0.0, 0.0), stop
            app.pad, app.focused, tr.fail = pad, True, False
            app.mode = "scope" if stop != "settings" else app.mode
            if stop == "settings":
                app.on_button("b")
                app.mode = "scope"
            assert wait(lambda: step(app, 1) or link.ok)
            step(app, 30)
            assert not app.tspin.on and app.drive == (0.0, 0.0), stop
        # a trigger takes the rover over at once and only pauses it: a fresh countdown from letting go
        ts.PERIOD_S = 1.5
        arm()
        assert wait(lambda: step(app, 1) or app.status == "TRACK: TURN", 3.0)
        pad.ax.update(rt=1.0, ly=-1.0)
        step(app)
        assert app.tspin.on and app.tspin.phase == ts.WAIT and "PAUSED" in app.tspin.note
        assert app.status == "DRIVING" and app.drive[0] > 0.0 and app.drive[1] == 0.0
        pad.ax.update(rt=0.0, ly=0.0)
        step(app)
        assert app.status == "TRACK ON" and app.drive == (0.0, 0.0) and 0.3 < app.tspin.due_in(time.monotonic()) <= 1.5
        tr.yaw = 30.0
        assert wait(lambda: step(app, 1) or app.status == "TRACK: TURN", 3.0)     # ... and then it carries on
    finally:
        pc.demo_scene = demo
        ts.ARM_S, ts.PERIOD_S, ts.SETTLE_S, ts.CREEP_MAX_M = keep
        link.close()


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


def test_scope_tof_depth_card_is_a_grey_picture_white_near_black_far():
    assert pc.depth_shade(0) == pc.depth_shade(pc.TOF_NONE_MM) == pc.depth_shade(pc.TOF_MIN_MM - 1) == 0.0   # no reading
    assert abs(pc.depth_shade(1000) - 0.5) < 1e-9 and pc.depth_shade(pc.TOF_MIN_MM) > 0.9
    shades = [pc.depth_shade(mm) for mm in range(pc.TOF_MIN_MM, pc.TOF_NONE_MM, 20)]
    assert all(a > b for a, b in zip(shades, shades[1:]))            # nearer is always brighter
    app, link, pad, tr = make()
    try:
        app.mode, app.cfg["tof_flip"] = "scope", ""
        shown = []
        text = app.text
        app.text = lambda txt, *a, **k: shown.append(txt) or text(txt, *a, **k)
        near = ([400] * 4 + [3600] * 4) * 8                          # a thing 0.4 m off on the left, 3.6 m on the right
        near[7], near[15] = pc.TOF_NONE_MM, 0                        # ... and two zones that read nothing
        near[60] = 50                                                # ... and one that reads the rover's own nose
        link.senses.add_frame(time.monotonic(), {"tof": {"d": list(near)}})
        app.draw()
        key = app.depth_img[0]
        assert key[0] == key[56] == 174 and key[4] == key[63] == 13 and key[7] == key[15] == 0, key
        assert key[60] == 0, key                                     # the nose is left out, not drawn white
        x, y, w, h = rd.TOF_RECT
        left, right = app.screen.get_at((x + 37, y + 255)), app.screen.get_at((x + 238, y + 255))
        assert left[0] == left[1] == left[2] > 150 and right[0] == right[1] == right[2] < 40, (left, right)   # greys
        assert "0.40 m" in shown and "ToF DEPTH" in shown, shown     # the crosshair on the nearest thing, with its distance
        seen = []                                                    # the thing goes: its grey fades down, no jump

        def faded() -> bool:
            link.senses.add_frame(time.monotonic(), {"tof": {"d": [3600] * 64}})
            app.draw()
            seen.append(app.depth_img[0][0])
            return seen[-1] == 13

        assert wait(faded), seen
        assert all(a >= b for a, b in zip(seen, seen[1:])) and any(13 < v < 174 for v in seen), seen
        link.senses.clear()                                          # the readings stop: no picture is made up
        del shown[:]
        app.draw()
        assert app.depth_px is None and "NO DATA" in shown, shown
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
        # the tracker believes the radar once the rover has stood still for person_track.RAD_SETTLE_S
        assert wait(lambda: app.draw() or app.tracker.out["agree"] == 3, secs=3.0 + rd.pt.RAD_SETTLE_S)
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
        for v in (0.3, -1, "x", True):                               # the ToF's height and its own-body limit, good and bad
            app.cfg.update(tof_height_m=v, tof_self_m=v)
            app.draw()
        assert app.tof_height() == pc.TOF_HEIGHT_M and app.tof_own() == pc.TOF_SELF_M and app.plan_m is not None
        for flip in ("", "hv"):                                      # the frames off the rover draw too, either way up
            for frame in preview.FRAMES.values():
                link.senses.add_frame(now(), {"tof": {"d": list(frame)}})
                app.cfg["tof_flip"] = flip
                app.draw()
                app.tof_big = not app.tof_big
                app.draw()
        del app.cfg["tof_flip"]
        # a tap on the ToF DEPTH card opens it out between the tapes; a tap on it there closes it; neither drives
        assert not app.tof_big and app.tap(*centre(rd.TOF_RECT)) and app.tof_big
        del shown[:]
        app.draw()
        joined = " | ".join(shown)
        for word in ("ToF DEPTH", "TAP TO CLOSE", "IN THE WAY", "FLOOR SEEN", "VIEW", "HDG 0"):
            assert word in joined, (word, joined)
        assert "THERMAL" not in joined and "PERCEPTION" not in joined, joined    # it covers the page
        assert any(w in joined for w in ("AHEAD", "PATH")), joined   # how far the rover's path is open
        for x in range(0, rd.W, 80):
            for y in range(0, rd.H, 80):
                app.mode, app.estop, app.boost = "scope", False, False
                app.tap(x, y)
                step(app, 2)
                assert app.drive == (0.0, 0.0), (x, y)
        app.mode, app.tof_big = "scope", True
        assert app.tap(*centre(rd.BIG_RECT)) and not app.tof_big
        assert not app.tap(640, 400) and not app.tof_big             # the plan is not a button
        app.tof_big = True
        assert app.tap(*centre(rd.DATA_RECT)) and app.mode == "rec" and app.tof_big    # the header still works
        app.mode = "scope"
        link.senses.clear()                                          # readings stop (sensor unplugged): they go stale
        link.senses.add_status({"present": ["tof"]})
        link.sense_on = False
        time.sleep(0.3)
        link.senses.clear()
        link.senses.add_status({"present": ["tof"]})
        del shown[:]
        app.draw()
        joined = " | ".join(shown)
        assert "NO DATA" in joined and "NO SENSOR DATA" in joined and "TAP TO CLOSE" in joined, joined
        app.tof_big = False
        del shown[:]
        app.draw()
        assert "NOT FOUND" in " | ".join(shown) and "NO SENSOR DATA" in " | ".join(shown), shown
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


def test_dpad_left_right_picks_the_face_and_auto_is_the_default():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        faces = lambda: [cmd for cmd in tr.log if cmd.get("T") == 154]
        step(app, 2)
        assert app.emote == 0 and wait(lambda: faces() == [{"T": 154, "auto": 1}])    # on link-up: AUTO, once
        step(app, 30)
        assert len(faces()) == 1
        rows = {r[3]: i for i, r in enumerate(app.control_rows())}
        assert app.control_rows()[rows["face"]][1] == "Face AUTO"
        app.on_hat(1, 0)                                               # D-pad right: the first emote, held by hand
        assert wait(lambda: faces()[-1] == {"T": 154, "e": 1, "auto": 0})
        assert app.control_rows()[rows["face"]][1] == "CALM"
        app.on_hat(-1, 0), app.on_hat(-1, 0)                           # left twice: AUTO, then round to the last one
        assert wait(lambda: faces()[-2:] == [{"T": 154, "auto": 1}, {"T": 154, "e": 22, "auto": 0}])
        assert app.control_rows()[rows["face"]][1] == "SPARKLE"
        assert app.tap(1000, rd.ROW_Y0 + rows["face"] * rd.ROW_DY + 20)    # a tap on the row: the next one, AUTO again
        assert app.emote == 0 and wait(lambda: faces()[-1] == {"T": 154, "auto": 1})
        assert len(rd.FACES) == 23 and rd.ROW_Y0 + len(app.control_rows()) * rd.ROW_DY <= 760   # the rows fit the panel
        assert app.drive == (0.0, 0.0) and last_drive(tr) in (None, (0.0, 0.0))    # the face never drives
        app.mode = "settings"
        n = len(faces())
        app.on_hat(1, 0)                                               # in settings the D-pad edits fields, not the face
        step(app, 5)
        assert len(faces()) == n and app.emote == 0
    finally:
        link.close()


def test_link_takes_torn_gyro_reads_out_of_the_turn_count():
    """Lone +-16 dps gz spikes (seen parked, 2026-12-20) must not reach the turn count, the compass or the tracker."""
    link = rd.Link(lambda: None)
    for g in (-0.6, -0.3, -0.9, 15.1, -0.9, -1.0, -0.6, 14.9, -0.5, -16.5, -0.6, -0.5):
        link._on_feedback({"T": 1002, "gz": g, "mx": 1, "my": 1})
        time.sleep(0.01)
    assert link.gyro_filter.torn == 3 and abs(link.gz) < 1.0
    assert abs(link.turned) < 0.2, link.turned                 # raw, the three spikes alone would add about 0.5 degree here


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
