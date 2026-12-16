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
        self.ax = {"ly": 0.0, "rx": 0.0, "rt": 1.0}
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


def test_heartbeat_first_and_drive():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        assert tr.log[0] == {"T": 136, "cmd": 1000}
        pad.btn["rb"], pad.ax["ly"] = True, -1.0
        step(app)
        assert app.status == "DRIVING"
        assert wait(lambda: last_drive(tr) not in (None, (0.0, 0.0)))
        pad.btn["rb"] = False
        step(app)
        assert wait(lambda: last_drive(tr) == (0.0, 0.0))
    finally:
        link.close()


def test_no_link_blocks_driving_and_stops():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        pad.btn["rb"], pad.ax["ly"] = True, -1.0
        step(app)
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


def test_stop_button_needs_rb_release():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        pad.btn["rb"], pad.ax["ly"] = True, -1.0
        step(app)
        assert app.status == "DRIVING"
        app.on_button("b")
        step(app)
        assert app.status.startswith("STOPPED") and app.drive == (0.0, 0.0)
        step(app)
        assert app.status.startswith("STOPPED")                 # RB still held: stays stopped
        pad.btn["rb"] = False
        step(app)
        assert app.status == "HOLD RB TO DRIVE"
        pad.btn["rb"] = True
        step(app)
        assert app.status == "DRIVING"                          # pressed again: drives
    finally:
        link.close()


def test_focus_loss_pad_loss_and_settings_stop():
    app, link, pad, tr = make()
    try:
        assert wait(lambda: link.ok)
        pad.btn["rb"], pad.ax["ly"] = True, -1.0
        step(app)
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
        assert app.edit["linear"] > 0.3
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
        app.pad.btn["rb"] = True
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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
