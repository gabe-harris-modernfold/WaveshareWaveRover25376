"""Safety drills for Rover Deck with a fake pad and fake transport. Needs pygame. Run: python deck/test_deck.py (or pytest)."""
import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(__file__))

import pygame  # noqa: E402
import rover_deck as rd  # noqa: E402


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
    return app, link, p, tr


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


def step(app):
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
        rd.CONFIG_PATH = rd.Path(os.devnull).parent / "deck-test-never-written.json"   # don't touch the real config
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
        rd.CONFIG_PATH = rd.Path(os.devnull).parent / "deck-test-never-written.json"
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
        rd.CONFIG_PATH = rd.Path(os.devnull).parent / "deck-test-never-written.json"
        shown = []
        app.text = lambda txt, *a, **k: shown.append(txt)
        link.feedback = {"v": 12.38}
        app.draw_battery()
        assert "3S pack" in " | ".join(shown)                   # default: cells
        app.open_settings()
        app.field = 7
        app.on_hat(0, 1)
        assert app.edit["power"] == "adapter"
        app.on_button("a")
        assert app.cfg["power"] == "adapter" and app.mode == "main"
        shown.clear()
        app.draw_battery()
        joined = " | ".join(shown)
        assert "NO CELLS" in joined and "12.4 V" in joined and "3S pack" not in joined, joined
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


def test_saving_settings_needs_a_fresh_squeeze():
    app, link, pad, tr = make()
    try:
        rd.CONFIG_PATH = rd.Path(os.devnull).parent / "deck-test-never-written.json"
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
        rd.CONFIG_PATH = rd.Path(os.devnull).parent / "deck-test-never-written.json"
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
        rd.CONFIG_PATH = rd.Path(os.devnull).parent / "deck-test-never-written.json"
        app.handle(pygame.event.Event(pygame.FINGERDOWN, x=x / rd.W, y=y / rd.H, touch_id=0, finger_id=0))
        assert app.mode == "main"
    finally:
        link.close()
        try:
            os.remove(rd.CONFIG_PATH)
        except OSError:
            pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
