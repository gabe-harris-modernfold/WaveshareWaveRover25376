"""Checks of Rover Deck's link to the rover (link.py), its Wi-Fi signal readings (wifi_signal.py) and the HTTP transport
they ride on. No rover, no Steam Deck, no network beyond this machine's own loopback: python deck/test_link.py"""
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pygame  # noqa: E402
import link as lk  # noqa: E402
import rover_deck as rd  # noqa: E402
import wifi_signal as ws  # noqa: E402
from sensor_log import SensorLog  # noqa: E402
from wave_rover import HttpTransport  # noqa: E402

rd.CONFIG_PATH = rd.Path(tempfile.gettempdir()) / "deck-test-config.json"   # no test ever writes the real config


class Wire:
    """A transport that records what is sent, by which thread and when. lag: seconds each command takes. fail: a
    function of the command that says whether it is lost (raises, as a timed-out HTTP call does). fb: it answers a
    wheel command's "fb" read, as the project firmware does from 2026-12-23 (False: an older one, which ignores it)."""
    wifi = False

    def __init__(self, lag=0.0, fail=None, fb=False):
        self.lag, self.fail, self.fb = lag, fail or (lambda cmd: False), fb
        self.log, self.threads, self.times, self._h = [], set(), [], None
        self.busy = self.overlaps = 0

    def send(self, cmd):
        self.busy += 1
        self.overlaps += self.busy > 1          # two commands on the wire at once
        try:
            self.threads.add(threading.get_ident())
            if self.lag:
                time.sleep(self.lag)
            if self.fail(cmd):
                raise TimeoutError("timed out")
            self.log.append(cmd)
            self.times.append(time.monotonic())
            ask = cmd.get("T")
            if ask == 1 and self.fb and cmd.get("fb"):
                ask = cmd["fb"]
            if ask == 130 and self._h:
                self._h({"T": 1001, "r": 0.0, "p": 0.0, "v": 11.5})
            if ask == 126 and self._h:
                self._h({"T": 1002, "gz": 0.0, "mx": 1, "my": 1})
        finally:
            self.busy -= 1

    def start_reader(self, h):
        self._h = h

    def close(self):
        pass

    def kinds(self):
        return [m.get("T") for m in self.log]


def wait(cond, secs=3.0):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_one_thread_writes_and_it_keeps_the_rover_fed():
    """A steady drive command is sent again every KEEPALIVE_S, by the worker itself: the firmware stops the motors
    after FAILSAFE_MS without one. Nothing else ever writes, so no two commands are on the wire together."""
    w = Wire(lag=0.004)
    link = lk.Link(lambda: w)
    try:
        assert wait(lambda: link.ok)
        link.set_drive(0.2, 0.0)
        time.sleep(1.2)
        moves = [t for m, t in zip(w.log, w.times) if m.get("T") == 1 and m["L"]]
        gaps = [b - a for a, b in zip(moves, moves[1:])]
        assert len(moves) >= 5 and max(gaps) < 0.5, gaps        # about 5 a second; never near the 1 s failsafe
        assert len(set((m["L"], m["R"]) for m in w.log if m.get("T") == 1 and m["L"])) == 1
        assert len(w.threads) == 1 and w.overlaps == 0
        link.set_drive(0.0, 0.0)
        assert wait(lambda: w.log[-1] == {"T": 1, "L": 0.0, "R": 0.0} or
                    [m for m in w.log if m.get("T") == 1][-1] == {"T": 1, "L": 0.0, "R": 0.0})
        n = sum(1 for m in w.log if m.get("T") == 1)
        time.sleep(0.6)
        assert sum(1 for m in w.log if m.get("T") == 1) == n     # stopped: nothing to keep alive
    finally:
        link.close()
    assert len(w.threads) <= 2                                   # (close() sends its stop from the caller's thread)


def test_polls_ride_on_the_wheel_command_and_an_older_firmware_gets_them_alone():
    """Driven, on a firmware that answers "fb": no poll goes out on its own, the readings come back with the wheel
    commands (each one a keep-alive too), and the stop is plain. Standing still the polls go out alone again. A
    firmware that does not answer "fb" is asked once and then polled as before."""
    w = Wire(lag=0.004, fb=True)
    link = lk.Link(lambda: w)
    try:
        assert wait(lambda: link.ok)
        link.set_drive(0.2, 0.0)
        assert wait(lambda: any(m.get("fb") for m in w.log))
        n, t0 = len(w.log), time.monotonic()
        time.sleep(1.2)
        seg = w.log[n:]
        assert not any(m.get("T") in (126, 130) for m in seg), seg
        assert {m.get("fb") for m in seg if m.get("T") == 1} >= {126, 130}, seg
        assert len({(m["L"], m["R"]) for m in seg if m.get("T") == 1}) == 1 and seg[0]["L"] > 0, seg
        moves = [t for m, t in zip(w.log, w.times) if m.get("T") == 1 and m["L"]]
        assert max(b - a for a, b in zip(moves, moves[1:])) < 0.5      # the failsafe stays fed
        assert link.gz_at > t0 and link.feedback.get("v") == 11.5 and link.rode >= 5
        link.set_drive(0.0, 0.0)
        assert wait(lambda: [m for m in w.log if m.get("T") == 1][-1] == {"T": 1, "L": 0.0, "R": 0.0})
        n = len(w.log)
        assert wait(lambda: {126, 130} <= {m.get("T") for m in w.log[n:]})
        assert not any(m.get("T") == 1 for m in w.log[n:])
    finally:
        link.close()

    old = Wire(lag=0.004)
    link = lk.Link(lambda: old)
    try:
        assert wait(lambda: link.ok)
        link.set_drive(0.2, 0.0)
        assert wait(lambda: any(m.get("fb") for m in old.log))
        n = len(old.log)
        time.sleep(1.0)
        assert not any(m.get("fb") for m in old.log[n:]), old.log[n:]
        assert wait(lambda: {126, 130} <= {m.get("T") for m in old.log[n:]})   # (the volts poll is 1 s apart)
        assert link.rode == 0
    finally:
        link.close()


def test_a_stop_goes_out_ahead_of_everything_queued():
    """Motion first: with a slow link and a queue of one-shots, the stop is the very next command after the one
    already on the wire."""
    w = Wire(lag=0.06)
    link = lk.Link(lambda: w)
    try:
        assert wait(lambda: link.ok)
        link.set_drive(0.2, 0.0)
        assert wait(lambda: any(m.get("T") == 1 and m["L"] for m in w.log))
        for i in range(6):
            link.send_once({"T": 132, "IO4": i, "IO5": i})       # six one-shots: 0.36 s of wire
        time.sleep(0.09)                                         # ... the first of them is on its way
        n = len(w.log)
        link.set_drive(0.0, 0.0, hard=True)
        assert wait(lambda: {"T": 1, "L": 0.0, "R": 0.0} in w.log[n:])
        after = w.log[n:]
        assert after.index({"T": 1, "L": 0.0, "R": 0.0}) <= 1, after   # at most the command in flight came first
        assert wait(lambda: sum(1 for m in w.log if m.get("T") == 132) == 6)   # and the queue still goes out, in order
        assert [m["IO4"] for m in w.log if m.get("T") == 132] == list(range(6))
    finally:
        link.close()


def test_a_blip_carries_on_and_a_long_outage_sets_the_board_up_again():
    lost = {"on": False, "n": 0}

    def fail(cmd):
        if lost["on"]:
            lost["n"] += 1
        return lost["on"]

    w = Wire(fail=fail)
    link = lk.Link(lambda: w)
    try:
        assert wait(lambda: link.ok and w.kinds().count(136) == 1)
        link.sense_on = True
        assert wait(lambda: 152 in w.kinds())
        hb, sense = w.kinds().count(136), w.kinds().count(152)
        lost["on"] = True                                        # one command lost
        assert wait(lambda: lost["n"] >= 1)
        lost["on"] = False
        assert wait(lambda: link.failed >= 1 and link.err == "")
        time.sleep(0.3)
        assert w.kinds().count(136) == hb and link.ok            # a blip: no heartbeat again, the link never dropped
        lost["on"] = True                                        # ... and now an outage past RESUME_S
        time.sleep(lk.RESUME_S + 0.5)
        assert link.err == "timed out"
        lost["on"] = False
        assert wait(lambda: w.kinds().count(136) == hb + 1)      # the heartbeat first, as after a reboot
        assert wait(lambda: w.kinds().count(152) > sense)        # and the sensor reads switched on again
        first = len(w.kinds()) - 1 - w.kinds()[::-1].index(136)
        assert 1 in w.kinds()[first:] or wait(lambda: 1 in w.kinds()[first:])   # and the drive command fresh
    finally:
        link.close()


def test_a_one_shot_lost_to_a_blip_goes_out_again_and_an_old_one_is_dropped():
    lost = {"left": 1}

    def fail(cmd):
        if cmd.get("T") == 132 and lost["left"]:
            lost["left"] -= 1
            return True
        return False

    w = Wire(fail=fail)
    link = lk.Link(lambda: w)
    keep = lk.ONESHOT_KEEP_S
    try:
        assert wait(lambda: link.ok)
        link.send_once({"T": 132, "IO4": 255, "IO5": 255})
        assert wait(lambda: {"T": 132, "IO4": 255, "IO5": 255} in w.log) and lost["left"] == 0   # second try
        assert w.kinds().count(132) == 1
        lk.ONESHOT_KEEP_S, lost["left"] = 0.0, 1                 # too old by the time it fails: forgotten
        link.send_once({"T": 132, "IO4": 0, "IO5": 0})
        assert wait(lambda: lost["left"] == 0 and not link._oneshots)
        time.sleep(0.5)
        assert w.kinds().count(132) == 1
    finally:
        lk.ONESHOT_KEEP_S = keep
        link.close()


def test_a_link_that_keeps_failing_gets_a_fresh_transport():
    """A USB cable pulled and put back: the old port object never works again, a new one does."""
    made = []

    def factory():
        made.append(Wire(fail=(lambda cmd: True) if not made else None))   # the first one is dead from the start
        return made[-1]

    keep = lk.REOPEN_S
    lk.REOPEN_S = 0.4
    link = lk.Link(factory)
    try:
        assert wait(lambda: len(made) >= 2 and link.ok, 5.0)
        assert link.reopened >= 1 and made[1].kinds()[0] == 136   # and the new link starts with the heartbeat
    finally:
        lk.REOPEN_S = keep
        link.close()


def test_the_most_overdue_poll_goes_so_a_fast_one_cannot_starve_a_slow_one():
    """With more asked for than the wire can carry, every poll is slowed by about the same factor (at most 3 periods
    late before it is its turn) and none stops."""
    w = Wire(lag=0.03)                                           # slower than the gyro poll's period
    link = lk.Link(lambda: w)
    try:
        link.imu_poll_s, link.poll_s = 0.02, 0.25
        time.sleep(1.6)
        k = w.kinds()
        assert k.count(126) > 3 * k.count(130) > 0, (k.count(126), k.count(130))
        assert k.count(130) >= 2, k.count(130)                   # volts still come: 0.25 s asked, 0.75 s at worst
        volts = [t for m, t in zip(w.log, w.times) if m.get("T") == 130]
        assert max(b - a for a, b in zip(volts, volts[1:])) < 1.0
        assert 405 not in k                                      # not a Wi-Fi transport: no signal to ask for
        assert link.rtt_ms is not None and 20.0 < link.rtt_ms < 80.0, link.rtt_ms
        assert link.log.last("rtt") is not None
    finally:
        link.close()


def test_rover_signal_comes_from_the_t405_reply_and_nothing_else_of_it_is_kept():
    link = lk.Link(lambda: None)
    try:
        link._on_feedback({"ip": "192.168.4.115", "rssi": -47, "sta_ssid": "home", "sta_password": "secret",
                           "ap_password": "secret2", "mac": "aa:bb"})
        assert link.rssi == -47.0 and link.log.last("rssi_rover")[1] == -47.0
        assert "secret" not in repr(vars(link))                  # the passwords in that reply go nowhere
        link._on_feedback({"ip": "192.168.4.1", "rssi": 0})      # its own hotspot only: no reading
        assert link.rssi is None
        link._on_feedback({"T": 1001, "v": 11.4, "rssi": -61})   # a firmware that reports it in every frame
        assert link.rssi == -61.0 and link._rssi_rides
    finally:
        link.close()


def test_the_demo_rover_is_asked_for_its_signal_and_never_during_a_spin():
    tr = rd.DemoTransport()
    link = lk.Link(lambda: tr)
    try:
        assert wait(lambda: link.rssi is not None, 4.0) and -80 < link.rssi < -40
        link.set_drive(0.0, 0.0, spin_dps=60.0)
        assert wait(lambda: link.spin.active)
        n = len(tr.log)
        time.sleep(lk.SIGNAL_POLL_S + 0.6)
        during = [m.get("T") for m in tr.log[n + 2:]]
        assert 405 not in during and 126 in during and 1 in during   # the gyro loop has the wire to itself
        link.set_drive(0.0, 0.0, hard=True)
        assert wait(lambda: any(m.get("T") == 405 for m in tr.log[n + len(during):]), 4.0)
    finally:
        link.close()


def test_deck_signal_reads_proc_and_iw():
    proc = ("Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE\n"
            " face | tus | link level noise |  nwid  crypt   frag  retry   misc | beacon | 22\n"
            " wlan0: 0000   39.  -71.  -256        0      0      0      0    406        0\n")   # the Deck, 2026-12-22
    assert ws.parse_proc(proc) == ("wlan0", -71.0)
    assert ws.parse_proc(proc.replace("-71.", "185.")) == ("wlan0", -71.0)     # an old driver: dBm + 256
    assert ws.parse_proc("\n".join(proc.splitlines()[:2])) is None             # no interface listed
    iw = "Connected to 40:47:5e:00:00:00 (on wlan0)\n\tSSID: x\n\tfreq: 6615.0\n\tsignal: -72 dBm\n"
    assert ws.parse_iw(iw) == (-72.0, "6 GHz")
    assert ws.parse_iw("Not connected.\n") == (None, "")
    assert ws.parse_iw("freq: 2437\nsignal: -40 dBm")[1] == "2.4 GHz" and ws.parse_iw("freq: 5180")[1] == "5 GHz"
    assert [ws.bars(v) for v in (None, -90, -78, -70, -60, -50)] == [0, 0, 1, 2, 3, 4]
    log = SensorLog()
    sig = ws.DeckSignal(log, start=False)
    assert sig.fresh() is None
    sig.take(-66.0, time.monotonic())
    assert sig.fresh() == -66.0 and log.last("rssi_deck")[1] == -66.0
    assert sig.fresh(time.monotonic() + ws.FRESH_S + 1) is None


def test_http_transport_times_a_round_trip_and_races_a_second_connection():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = b'{"T":1001,"v":11.9}' if "130" in self.path else b"null"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # A port that never answers: a listener that never accepts, its queue filled. Linux then drops further first
    # packets (the connection just hangs, as over a bad link); Windows refuses them at once. Either way no reply.
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    dead.listen(0)
    fill = []
    for _ in range(3):
        s = socket.socket()
        s.setblocking(False)
        s.connect_ex(dead.getsockname())
        fill.append(s)
    time.sleep(0.1)
    try:
        got = []
        t = HttpTransport(f"127.0.0.1:{srv.server_port}", timeout=1.0, connect_tries=2, connect_hedge=0.15)
        t.start_reader(got.append)
        t.send({"T": 130})
        assert got == [{"T": 1001, "v": 11.9}] and 0.0 < t.last_rtt < 1.0 and t.connect_retries == 0
        t.send({"T": 1, "L": 0, "R": 0})
        assert got[-1] == {"raw": "null"}                        # as the board answers a command with no reply
        real = t._target
        t._target = lambda n: real(n)[:3] + (dead.getsockname(),) if n == 0 else real(n)
        t0 = time.monotonic()
        t.send({"T": 130})                                       # the first attempt gets nowhere: the second wins
        assert t.connect_retries == 1 and len(got) == 3
        assert time.monotonic() - t0 < 0.6                       # ... after the hedge, not after the whole timeout
        t._target = lambda n: real(n)[:3] + (dead.getsockname(),)
        t._connect_timeout = 0.5
        t0 = time.monotonic()
        try:
            t.send({"T": 130})                                   # both attempts get nowhere: an error, in good time
            raise AssertionError("no error")
        except OSError:
            assert time.monotonic() - t0 < 1.0 and len(got) == 3
        once = HttpTransport(f"127.0.0.1:{srv.server_port}", connect_timeout=0.4)   # the default: one attempt
        once._target = t._target
        try:
            once.send({"T": 130})
            raise AssertionError("no error")
        except OSError:
            assert once.connect_retries == 0
    finally:
        for s in fill + [dead]:
            s.close()
        srv.shutdown()
        srv.server_close()


def make_app():
    pygame.init()
    pygame.display.set_mode((rd.W, rd.H))
    tr = rd.DemoTransport()
    link = rd.Link(lambda: tr)
    app = rd.App(pygame, pygame.display.get_surface(), dict(rd.DEFAULTS, ack_warning=True), link, None, demo=True)
    return app, link


def test_header_shows_the_weaker_wifi_hop_and_the_data_page_graphs_both():
    app, link = make_app()
    try:
        assert wait(lambda: link.ok and link.rssi is not None, 4.0)
        now = time.monotonic()
        link.log.add(now, "rssi_deck", -73.0)
        link.log.add(now, "rssi_rover", -48.0)
        assert app.signals() == (-73.0, -48.0) and app.weakest_signal() == ("DECK", -73.0)
        shown = []
        text = app.text
        app.text = lambda txt, *a, **k: shown.append(txt) or text(txt, *a, **k)
        app.draw()
        assert "LINK OK" in shown and "DECK -73 dBm" in shown, shown
        link.log.add(time.monotonic(), "rssi_rover", -81.0)      # the rover drives off: its hop is now the weak one
        assert app.weakest_signal() == ("ROVER", -81.0)
        app.demo, app.cfg["serial_port"] = False, "/dev/ttyUSB0"   # on a USB cable Wi-Fi carries nothing: no readout
        assert app.weakest_signal() == (None, None)
        app.demo, app.cfg["serial_port"] = True, ""
        app.mode = "data"
        shown.clear()
        app.draw()
        joined = " | ".join(shown)
        assert "WI-FI SIGNAL" in joined and "deck -73" in joined and "rover -81" in joined, joined
        assert "ROUND TRIP" in joined and "60 s" in joined
        assert app.signals(time.monotonic() + 60.0) == (None, None)   # old readings are not shown as current
    finally:
        link.close()


def test_pieces_that_never_change_are_painted_once_and_text_is_rendered_once():
    app, link = make_app()
    try:
        assert wait(lambda: link.ok and link.feedback and link.compass.heading is not None)   # every panel has its data
        app.draw()
        app.draw()
        first = pygame.image.tostring(app.screen, "RGB")
        panels = [k for k in app.stills if k[0] == "panel"]
        assert len(panels) == 3 and "header" in app.stills      # the dash: three panels and the header band
        painted = []
        app.paint_panel = lambda *a, **k: painted.append(a)
        renders = []
        font = app.font

        class Counting:
            def __init__(self, f):
                self.f = f

            def render(self, *a):
                renders.append(a[0])
                return self.f.render(*a)

            def __getattr__(self, name):
                return getattr(self.f, name)

        app.font = lambda size: Counting(font(size))
        app.draw()
        assert not painted                                       # copied, not painted again
        assert len(renders) <= 4, renders                        # only words that changed since the last frame
        app.font = font
        link.feedback = dict(link.feedback)                      # (nothing moved: the picture is the same)
        app.lights = True                                        # a row whose words change is painted again
        app.draw()
        assert pygame.image.tostring(app.screen, "RGB") != first
        assert any(k[0] == "row" and "Lights ON" in k for k in app.stills)
    finally:
        link.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
