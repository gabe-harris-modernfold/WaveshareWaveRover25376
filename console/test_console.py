"""Drills for Rover Console against a pretend rover: what it may send, what it must never keep, and that every
page draws. No rover and no screen needed. Needs the console's venv (PySide6, pyqtgraph, numpy).

    console/.venv/Scripts/python.exe console/test_console.py        (or pytest console/test_console.py)
"""
import csv
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _paths  # noqa: E402,F401
import checks  # noqa: E402
import pc_wifi  # noqa: E402
from eyes import NAMES  # noqa: E402
from fake_rover import FakeRover  # noqa: E402
from feed import Feed, classify, redact  # noqa: E402
from history import History, fit_range  # noqa: E402
from theme import STATE  # noqa: E402

READS = {126, 130, 139, 145, 152, 154, 155, 156, 157, 158, 159, 160, 161, 162, 163, 405}   # all the console asks unasked
SECRETS = ("not-a-real-password", "12345678")              # what the pretend rover's T:405 reply carries


def make(tr=None) -> tuple:
    """A feed that is stepped by hand (no worker thread), and its pretend rover."""
    tr = tr or FakeRover()
    return Feed(lambda: tr, "test", start=False), tr


def run(feed: Feed, passes: int = 80, all_due: bool = False) -> None:
    for _ in range(passes):
        if all_due:
            for p in feed.polls:                            # as if one more of its periods had gone by for every poll
                p.at -= p.period * 3.0
        try:
            feed.step()
        except Exception:  # noqa: BLE001  the worker's own loop does the same with a dead link
            pass


class Counted(FakeRover):
    """Counts every command handed to it, also the ones a dead link loses."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.tried = []

    def send(self, cmd) -> None:
        self.tried.append(dict(cmd))
        super().send(cmd)


class Stock(FakeRover):
    """A rover on the vendor's firmware: it knows T:130, T:126 and T:405 and stays silent on the project's commands."""

    def send(self, cmd) -> None:
        if cmd.get("T") in (130, 126, 405):
            super().send(cmd)
        else:
            self.log.append(cmd)


# ------------------------------------------------------------------ what may be sent
def test_classify_sorts_commands_into_ok_confirm_motion_never():
    for cmd, want in (({"T": 130}, "ok"), ({"T": 160}, "ok"), ({"T": 152, "tof": 200}, "ok"), ({"T": 154, "e": 3}, "ok"),
                      ({"T": 1, "L": 0.1, "R": 0.1}, "motion"), ({"T": 13, "X": 0.1, "Z": 0}, "motion"),
                      ({"T": 11, "L": 80, "R": 80}, "motion"), ({"T": 133, "X": 10, "Y": 0}, "motion"),
                      ({"T": 1, "L": 0, "R": 0}, "ok"), ({"T": 13, "X": 0, "Z": 0}, "ok"),      # a stop is never refused
                      ({"T": 600}, "confirm"), ({"T": 604}, "confirm"), ({"T": 402, "ssid": "x"}, "confirm"),
                      ({"T": 146}, "confirm"), ({"T": 162, "test": "panic"}, "confirm"), ({"T": 161, "clr": 1}, "confirm"),
                      ({"T": 163, "baud": 921600}, "confirm"), ({"T": 150, "m": 1}, "confirm"), ({"T": 150}, "ok"),
                      ({"T": 136, "cmd": 1000}, "confirm"),
                      ({"T": 136, "cmd": 0}, "never"), ({"T": 136, "cmd": -1}, "never"), ({"T": 136}, "never"),
                      ({"T": 136, "cmd": True}, "never"), ({"T": 136, "cmd": 100000}, "never"),
                      ({"L": 1}, "never"), ("T:1", "never"), ({"T": "1"}, "never"), ({"T": True}, "never")):
        assert classify(cmd)[0] == want, (cmd, classify(cmd))


def test_the_heartbeat_can_never_be_switched_off_from_here():
    feed, tr = make()
    for bad in ({"T": 136, "cmd": 0}, {"T": 136, "cmd": -5}, {"T": 136}):
        assert feed.submit(bad, confirmed=True)[0] == "never"
    run(feed, 20)
    assert not any(c.get("T") == 136 for c in tr.log)
    assert feed.submit({"T": 136, "cmd": 1000})[0] == "confirm"          # a sane value: asks first
    assert feed.submit({"T": 136, "cmd": 1000}, confirmed=True)[0] == "ok"
    run(feed, 5)
    assert {"T": 136, "cmd": 1000} in tr.log
    feed.close()


def test_the_console_only_reads_and_never_sends_a_motion_command():
    feed, tr = make()
    run(feed, 120, all_due=True)
    sent = {c.get("T") for c in tr.log}
    assert sent <= READS, sent - READS
    assert {130, 126, 160, 154, 161, 162, 152, 405} <= sent
    for c in tr.log:
        if c.get("T") == 152:                               # the one write: P1 read intervals, nothing else
            assert set(c) <= {"T", "tof", "amg", "as", "rad"}, c
    assert all(p.got for p in feed.polls), [p.name for p in feed.polls if not p.got]
    assert feed.ok and feed.failed == 0
    feed.close()
    assert not any(c.get("T") in (1, 11, 13) for c in tr.log)             # no stop either: it never moved anything


def test_a_motion_command_needs_allow_motion_and_is_followed_by_a_stop_on_close():
    feed, tr = make()
    go = {"T": 1, "L": 0.1, "R": 0.1}
    verdict, why = feed.submit(go)
    assert verdict == "motion" and "ALLOW MOTION" in why
    run(feed, 10)
    assert go not in tr.log
    assert feed.submit({"T": 1, "L": 0, "R": 0})[0] == "ok"               # a stop goes through all the same
    feed.allow_motion = True
    assert feed.submit(go)[0] == "ok"
    run(feed, 10)
    assert go in tr.log
    assert feed.hist.last("wl") == 20.0 and feed.hist.last("wr") == 20.0   # 0.1 of the firmware's 0.5 full scale
    feed.close()
    stops = [i for i, c in enumerate(tr.log) if c.get("T") == 1 and c.get("L") == 0 and c.get("R") == 0]
    assert stops and stops[-1] > tr.log.index(go)


def test_the_rings_are_read_whole_with_reads_only_and_the_summary_is_kept():
    feed, tr = make()
    run(feed, 60, all_due=True)
    before = len(tr.log)
    feed.pull_rings()
    run(feed, 3)
    assert feed.rings_n == 1 and feed.rings_err == ""
    rings = feed.rings
    assert len(rings["tof"]) >= 50 and len(rings["imu"]) >= 100 and len(rings["amg"]) == len(rings["tof"])
    assert all(len(r[1]) == 64 for r in rings["tof"]) and rings["tof"] == sorted(rings["tof"], key=lambda r: r[0])
    asked = [c for c in tr.log[before:] if c.get("T") == 158 and "s" in c]
    assert len(asked) >= 8 and all(set(c) <= {"T", "s", "n", "since"} for c in asked)   # paged, a ring at a time
    assert {c.get("T") for c in tr.log} <= READS
    assert isinstance(feed.frame(1017)["s"], dict)          # a page of rows never takes the summary's place

    class NoRings(FakeRover):
        def _t158(self, cmd):
            return {"T": 1017, "ok": 0, "err": "unknown sensor"} if "s" in cmd else super()._t158(cmd)

    feed, tr = make(NoRings())
    run(feed, 20, all_due=True)
    feed.pull_rings()
    run(feed, 3)
    assert feed.rings_n == 1 and feed.rings is None and "unknown sensor" in feed.rings_err


def test_p1_sensors_found_off_are_switched_on_and_put_back_on_close():
    feed, tr = make()
    run(feed, 60, all_due=True)
    assert tr.stream == {"tof": 200, "amg": 200, "as7341": 1000, "rad": 200}
    feed.close()
    assert tr.stream == {"tof": 0, "amg": 0, "as7341": 0, "rad": 0}


def test_a_sensor_somebody_else_switched_on_is_left_alone():
    tr = FakeRover()
    tr.stream.update(tof=100, rad=500)                      # Rover Deck's settings, say
    feed, _ = make(tr)
    run(feed, 60, all_due=True)
    assert tr.stream == {"tof": 100, "amg": 200, "as7341": 1000, "rad": 500}
    for c in tr.log:
        assert not (c.get("T") == 152 and ("tof" in c or "rad" in c)), c
    feed.close()
    assert tr.stream == {"tof": 100, "amg": 0, "as7341": 0, "rad": 500}


def test_p1_reads_off_touches_no_interval():
    feed, tr = make()
    feed.p1_reads = False
    run(feed, 60, all_due=True)
    feed.close()
    assert all(set(c) == {"T"} for c in tr.log if c.get("T") == 152)
    assert tr.stream == {"tof": 0, "amg": 0, "as7341": 0, "rad": 0}


def test_paused_sends_nothing_but_what_is_typed():
    feed, tr = make()
    feed.paused = True
    run(feed, 30, all_due=True)
    assert tr.log == []
    assert feed.submit({"T": 160})[0] == "ok"
    run(feed, 5, all_due=True)
    assert tr.log == [{"T": 160}]
    feed.close()


# ------------------------------------------------------------------ what must never be kept
def test_redact_hides_passwords_keys_and_nonces():
    got = redact({"T": 402, "ssid": "home", "password": "hunter2", "ap_password": "x", "key": 1,
                  "deep": [{"nonce": "abc", "n": 3}], "sta_password": ""})
    assert got == {"T": 402, "ssid": "home", "password": "***", "ap_password": "***", "key": 1,
                   "deep": [{"nonce": "***", "n": 3}], "sta_password": ""}


def test_wifi_passwords_never_reach_the_traffic_the_frames_or_a_snapshot():
    feed, tr = make()
    run(feed, 120, all_due=True)
    assert feed.frame(405)["sta_ssid"] == "home"            # the reply did arrive, and the harmless part is kept
    assert feed.submit({"T": 402, "ssid": "home", "password": SECRETS[0]}, confirmed=True)[0] == "ok"
    run(feed, 5)
    text = json.dumps(feed.snapshot()) + json.dumps([r["text"] for r in feed.traffic]) + json.dumps(
        {str(k): v[1] for k, v in feed.frames.items()})
    for secret in SECRETS:
        assert secret not in text
    typed = [r["text"] for r in feed.traffic if r["dir"] == "tx" and r["T"] == 402]
    assert typed == ['{"T":402,"ssid":"home","password":"***"}']      # the typed command is shown, its secret is not
    feed.close()


# ------------------------------------------------------------------ links that are not what was hoped for
def test_a_dead_link_gets_one_cheap_poll_only():
    tr = Counted(fail=True)
    feed, _ = make(tr)
    run(feed, 40, all_due=True)
    assert tr.tried and all(c == {"T": 130} for c in tr.tried), tr.tried[:5]
    assert not feed.ok
    rows = dict((r[0], r[1]) for r in checks.health_rows(feed, time.monotonic()))
    assert rows["LINK"] == "fail"
    feed.close()
    assert all(c == {"T": 130} for c in tr.tried)           # and nothing extra on the way out


def test_stock_firmware_is_asked_less_often_for_what_it_does_not_know():
    feed, tr = make(Stock())
    run(feed, 150, all_due=True)
    by = {p.name: p for p in feed.polls}
    assert by["fb"].got and by["imu"].got and by["wifi"].got
    assert not by["fb"].unsupported and not by["imu"].unsupported
    assert by["diag"].unsupported and by["eyes"].unsupported and by["log"].unsupported
    now = time.monotonic()
    health = {r[0]: r for r in checks.health_rows(feed, now)}
    assert health["LINK"][1] == "ok" and health["FIRMWARE"][1] in ("na", "warn")
    for row in checks.sensor_rows(feed, now):
        assert row[3] in STATE
    feed.close()


def test_a_slow_link_thins_every_poll_out_alike_and_starves_none():
    feed, tr = make()
    feed.p1_reads = False
    feed.step()
    for _ in range(400):                                    # every command takes half a second
        for p in feed.polls:
            p.at -= 0.5
        feed.step()
    by = {p.name: p.sent for p in feed.polls}
    assert all(n >= 1 for n in by.values()), by
    assert by["imu"] > by["fb"] > by["diag"] > by["scan"]   # still in the order of how often each is wanted
    assert by["diag"] >= 10, by                             # (the cap this replaced let the fastest poll take every turn)
    feed.close()


# ------------------------------------------------------------------ history
def test_history_breaks_the_line_at_a_pause_and_at_north():
    h = History()
    for i in range(20):
        h.add(100.0 + i * 0.1, "v", 11.0 + i * 0.01)
    for i in range(20):
        h.add(110.0 + i * 0.1, "v", 12.0)                   # eight seconds of nothing in between
    x, y = h.series("v", 112.0, 60.0)
    assert sum(1 for v in y if v != v) == 1                 # one NaN: the line breaks once
    assert h.last("v") == 12.0 and h.last("v", 200.0, 5.0) is None
    for i, deg in enumerate((350, 355, 359, 2, 6)):
        h.add(300.0 + i * 0.1, "hdg", deg)
    _, y = h.series("hdg", 300.5, 10.0)
    assert sum(1 for v in y if v != v) == 1                 # 359 to 2 is not drawn as a sweep through 180


def test_history_keeps_one_second_averages_for_the_long_graphs_and_the_csv():
    h = History()
    for i in range(3000):                                   # five minutes at 10 Hz
        h.add(1000.0 + i * 0.1, "ma", 200.0 + (i % 10))
    now = 1300.0
    x, y = h.series("ma", now, 600.0)
    assert 290 <= len(x) <= 301 and abs(float(y[5]) - 204.5) < 0.01
    x, _ = h.series("ma", now, 10.0)
    assert 95 <= len(x) <= 106                              # a short graph draws the samples themselves
    h.add(1299.9, "hdg", 359.0)
    h.add(1299.95, "hdg", 1.0)
    h.add(1301.0, "hdg", 1.0)
    assert min(abs(v - 0.0) for _, v in h._bins["hdg"]) < 0.01 or min(abs(v - 360.0) for _, v in h._bins["hdg"]) < 0.01
    path = Path(tempfile.gettempdir()) / "console-test-history.csv"
    n = h.export_csv(path, now, 1_800_000_000.0)
    rows = list(csv.reader(open(path)))
    assert rows[0][0] == "unix_s" and "ma" in rows[0] and len(rows) == n + 1 and n >= 299
    path.unlink()


def test_fit_range_never_collapses_and_keeps_zero_when_asked():
    lo, hi = fit_range([11.6, 11.6, 11.6], 0.05)
    assert hi - lo >= 0.05 and lo < 11.6 < hi
    lo, hi = fit_range([3.0, 180.0], 20.0, floor0=True)
    assert lo == 0.0 and hi > 180.0
    lo, hi = fit_range([-3.0, 4.0], 1.0)
    assert lo < -3.0 and hi > 4.0


# ------------------------------------------------------------------ emotes
def test_emote_history_records_each_change_its_reason_and_the_light_flashes():
    tr = FakeRover()
    script = [(1, "calm", "idle", 0)]
    tr.emote = lambda: script[0]
    feed, _ = make(tr)

    def poll_eyes(times: int = 3) -> None:
        for _ in range(times):
            feed._send({"T": 154}, "poll:eyes", 1013)

    feed.step()                                             # opens the link
    poll_eyes()
    script[0] = (2, "happy", "sees you", 0)
    poll_eyes()
    script[0] = (22, "sparkle", "sees you", 1)              # a light flash starts with it
    poll_eyes()
    script[0] = (2, "happy", "sees you", 1)
    poll_eyes()
    assert [(s["name"], s["why"]) for s in feed.emotes] == [("calm", "idle"), ("happy", "sees you"),
                                                             ("sparkle", "sees you"), ("happy", "sees you")]
    assert [n for _, n in feed.flashes] == [1]
    assert all(a["t"] <= b["t"] for a, b in zip(feed.emotes, feed.emotes[1:]))
    feed._eyes_at -= 30.0                                   # the link was away for half a minute
    poll_eyes(1)
    assert feed.emotes[-2]["e"] is None and feed.emotes[-2]["why"] == "no link"      # a stretch nobody saw
    assert feed.emotes[-1]["name"] == "happy"               # ... and what shows now starts a stretch of its own
    script[0] = (16, "asleep", "asleep", 1)
    poll_eyes(1)
    assert feed.emotes[-1]["name"] == "asleep"
    assert len(NAMES) == 23 and NAMES[22] == "sparkle"
    feed.close()


# ------------------------------------------------------------------ the checks, and this PC's Wi-Fi
def test_health_and_sensor_rows_use_known_states_and_carry_a_word():
    feed, tr = make()
    run(feed, 120, all_due=True)
    now = time.monotonic()
    health = checks.health_rows(feed, now)
    assert [r[0] for r in health][:3] == ["LINK", "FIRMWARE", "BATTERY"]
    assert all(r[1] in STATE and STATE[r[1]][1] for r in health)       # a colour never stands alone
    assert dict((r[0], r[1]) for r in health)["CRASH RECORDS"] == "warn"   # the pretend rover has one
    sensors = checks.sensor_rows(feed, now)
    assert len(sensors) == 10 and all(r[3] == "ok" for r in sensors), [(r[0], r[3], r[4]) for r in sensors if r[3] != "ok"]
    tr.v = 9.4                                              # a flat 3S pack
    run(feed, 20, all_due=True)
    assert dict((r[0], r[1]) for r in checks.health_rows(feed, time.monotonic()))["BATTERY"] in ("warn", "fail")
    feed.close()


def test_a_spin_each_way_gives_the_parked_compass_centre_and_one_way_alone_does_not_move_a_kept_one():
    """Measured on the rover 2026-12-28: the centre fitted while spinning counter-clockwise was (-7.1, -14.1), clockwise
    (-17.0, -14.9), parked (-11.7, -14.9): the motors' current shifts the reading, the other way for the other spin."""
    from feed import CentreKeeper
    ccw, cw, parked = (-7.1, -14.1), (-17.0, -14.9), (-11.7, -14.9)

    def spin(k, centre, rate, turns=1.3, r=20.2):
        for i in range(int(turns * 120)):
            a = math.radians(3.0 * i) * (1 if rate > 0 else -1)
            k.sample(centre[0] + r * math.cos(a) + 0.4 * math.sin(7 * a), centre[1] + r * math.sin(a), rate)

    k = CentreKeeper()
    spin(k, ccw, +30.0)
    assert math.dist(k.kept, ccw) < 0.5 and "spin the other way" in k.note     # nothing kept yet: better than nothing
    spin(k, cw, -30.0)
    assert math.dist(k.kept, parked) < 0.7 and "each way" in k.note and k.changes == 2
    k.mixed((-9.0, -15.0))                                    # the compass's own mixed fit no longer counts
    assert math.dist(k.kept, parked) < 0.7
    k = CentreKeeper(parked)                                  # a centre kept from before, then spins one way only
    spin(k, ccw, +30.0, turns=2.6)
    assert k.kept == parked and "not enough" in k.note and k.changes == 0
    k = CentreKeeper(parked)
    spin(k, (-4.0, -28.0), +30.0)                             # ... but one far away is a new centre: parts moved
    assert math.dist(k.kept, (-4.0, -28.0)) < 0.5 and k.changes == 1
    spin(k, cw, -30.0)                                        # and the other way's circle 18 uT from it is not its pair
    assert "each way" not in k.note and list(k.by_way) == ["cw"]
    k = CentreKeeper(parked)
    spin(k, ccw, +4.0)                                        # turned slowly by hand: belongs to no spin
    spin(k, ccw, +30.0, turns=0.6)                            # and part of a circle is not a fit
    assert k.kept == parked and k.by_way == {}
    k.sample(None, 3.0, 30.0)


def test_netsh_output_is_read_for_signal_and_band():
    text = ("    Name                   : Wi-Fi\n    State                  : connected\n    SSID                   : home\n"
            "    Band                   : 6 GHz\n    Signal                 : 86%\n    Rssi                   : -47\n")
    assert pc_wifi.parse_netsh(text) == (-47.0, "6 GHz")
    assert pc_wifi.parse_netsh("    Signal                 : 86%\n") == (-57.0, "")     # older Windows: per cent only
    assert pc_wifi.parse_netsh("There is no wireless interface on the system.") == (None, "")


# ------------------------------------------------------------------ the window itself
def test_every_page_draws_and_the_window_leaves_the_rover_as_it_found_it():
    from PySide6.QtWidgets import QApplication

    import rover_console as rc
    rc.OUT_DIR = Path(tempfile.mkdtemp(prefix="console-test-"))
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(rc.QSS)
    win = rc.Window("demo", dict(rc.DEFAULTS), None)        # (no config path: nothing is written to the real one)
    try:
        win.resize(1600, 900)
        win.setAttribute(rc.Qt.WidgetAttribute.WA_DontShowOnScreen)
        win.show()
        end = time.monotonic() + 8.0
        while time.monotonic() < end and not (win.feed.ok and win.feed.frame(1019) and win.feed.frame(1013)
                                              and win.feed.frame(1021) and win.feed.zones):
            app.processEvents()
            time.sleep(0.02)
        assert win.feed.ok
        tr = win.feed._t
        for i, page in enumerate(win.pages):
            win.tabs.setCurrentIndex(i)
            for _ in range(3):
                win.tick()
                app.processEvents()
            img = win.grab().toImage()
            seen = {img.pixel(x, y) for x in range(0, img.width(), 9) for y in range(0, img.height(), 9)}
            assert img.width() >= 1600 and len(seen) > 8, (page.name, len(seen))     # something was painted
        names = [p.name for p in win.pages]
        assert names == ["OVERVIEW", "GRAPHS", "PERCEPTION", "CLOUD", "FUSION", "DIAGNOSTICS", "EMOTES", "LOG", "CONSOLE"]
        cloud = win.pages[names.index("CLOUD")]
        win.tabs.setCurrentWidget(cloud)
        end = time.monotonic() + 4.0
        while time.monotonic() < end and not cloud.points:
            win.tick()
            app.processEvents()
            time.sleep(0.02)
        assert cloud.mode == "LIVE" and 20 <= len(cloud.points) <= 64          # the newest frame as points
        cloud.set_mode("STACK")
        end = time.monotonic() + 4.0
        while time.monotonic() < end and not (cloud.stack and len(cloud.stack) >= 3):
            win.tick()
            app.processEvents()
            time.sleep(0.02)
        assert len(cloud.stack) >= 3 and cloud.points and all(q.n >= 1 for q in cloud.points)
        cloud.grab_spin()                                   # the pretend rover's rings hold a scan spin of a made-up room
        end = time.monotonic() + 6.0
        while time.monotonic() < end and cloud._waiting:
            win.tick()
            app.processEvents()
            time.sleep(0.02)
        assert cloud.mode == "SPIN" and len(cloud.points) > 1500 and cloud.spin.close_deg is not None
        assert abs(cloud.spin.turn_deg + cloud.spin.close_deg - 365.0) < 2.5 and abs(cloud.spin.lag_fit - 0.22) < 0.05
        assert any(r[0] == "loop" and "closed" in r[1] for r in cloud.kv_spin.rows)
        assert any(r[0] is None and "OPENINGS" in r[1] for r in cloud.kv_seen.rows)
        import page_cloud
        page_cloud.OUT_DIR = rc.OUT_DIR
        cloud.save()
        ply = next(rc.OUT_DIR.glob("*-spin.ply"))
        assert len(page_cloud.tc.read_ply(ply)) == len(cloud.points) and next(rc.OUT_DIR.glob("*-spin.json")).stat().st_size > 0
        cloud.open(ply)
        assert cloud.mode == "SPIN" and cloud.spin is None and len(cloud.points) > 1500
        kept = next(rc.OUT_DIR.glob("*-spin.json"))         # a saved recording carries the mounting it was made with
        assert json.loads(kept.read_text())["mount"]["pitch_deg"] == win.feed.tof_pitch
        n = len(cloud.spin.points) if cloud.spin else 0
        cloud.open(kept)
        assert cloud.mount().pitch_deg == win.feed.tof_pitch and len(cloud.points) > 1500
        rec = json.loads(kept.read_text())
        del rec["mount"]                                    # one without (the rover's own tools before 2026-12-28) ...
        bare = rc.OUT_DIR / "bare.json"
        bare.write_text(json.dumps(rec))
        cloud.open(bare)                                    # ... is taken as the real rover's: local/config/tof.yaml,
        assert cloud.mount().pitch_deg == 13.0              # not the pretend rover's level hood
        cloud.open(rc.OUT_DIR / "nothing.json")             # a file that is not there leaves the page as it was
        assert cloud.mode == "SPIN" and cloud.mount().pitch_deg == 13.0
        cloud.set_mode("LIVE")
        assert cloud.mount().pitch_deg == win.feed.tof_pitch    # live frames: the Console's own mounting again
        for how in page_cloud.COLOURS:
            cloud.colours.setCurrentText(how)
            assert len(cloud.orbit.inks) == len(cloud.points)
        cloud.set_mode("LIVE")
        graphs = win.pages[1]
        assert len(graphs.strips) == 52                     # 34, and the 18 fusion charts
        assert sum(s.isVisibleTo(graphs) for s in graphs.strips) == 34      # (those are on request: they have a page)
        fusion = win.pages[names.index("FUSION")]
        assert len(fusion.strips) == 18 and len(fusion.checks.rows) >= 8
        assert any(r[0] == "heading" and "±" in r[1] for r in fusion.state.rows), fusion.state.rows
        fusion.feed.fusion.odometry.zero()
        assert win.feed.compass.centre == rc.MAG_CENTRE        # the demo rover never gets a kept calibration ...
        win.feed.centres.changes += 1
        win._keep_centre()
        assert win.cfg["mag_centre"] == []                     # ... and its own is never kept
        strip = next(s for s in graphs.strips if s.key == "gyro")
        strip._moved(strip.pw.getPlotItem().sceneBoundingRect().center())   # point at the middle of a chart
        assert strip._hover is not None and "ago" in strip.when.toPlainText()
        assert (strip.legend.text() + strip.legend2.text()).count("&#9632;") == 3
        strip._leave()
        con = win.pages[names.index("CONSOLE")]
        con.entry.setText('{"T":1,"L":0.2,"R":0.2}')
        con.send()
        assert "REFUSED" in con.said.text()
        con.entry.setText('{"T":136,"cmd":0}')
        con.send()
        assert "REFUSED" in con.said.text()
        con.entry.setText("{not json")
        con.send()
        assert "not JSON" in con.said.text()
        win.pages[names.index("EMOTES")].thumbs[3].clicked.emit()   # a click in the emote gallery: show "excited" for 6 s
        end = time.monotonic() + 4.0
        while time.monotonic() < end and not (win.feed.emotes and win.feed.emotes[-1]["why"] == "manual"):
            app.processEvents()
            time.sleep(0.02)
        assert win.feed.emotes[-1]["name"] == "excited" and win.feed.emotes[-1]["why"] == "manual"
        win.snapshot()
        win.export()
        snap = next(rc.OUT_DIR.glob("snapshot-*.json")).read_text()
        assert '"1019"' in snap and '"fusion"' in snap and not any(s in snap for s in SECRETS)
        assert next(rc.OUT_DIR.glob("history-*.csv")).stat().st_size > 0
    finally:
        win.close()
        app.processEvents()
    assert not any(c.get("T") in (1, 11, 13, 136) for c in tr.log)
    assert {c.get("T") for c in tr.log} <= READS
    assert tr.stream == {"tof": 0, "amg": 0, "as7341": 0, "rad": 0}     # the poller is as it was found


def test_the_config_file_cannot_bring_in_unknown_keys_and_a_bad_one_is_ignored():
    import rover_console as rc
    path = Path(tempfile.gettempdir()) / "console-test-config.json"
    path.write_text(json.dumps({"host": "10.0.0.9", "temp_unit": "C", "evil": 1}))
    cfg = rc.load_config(path)
    assert cfg["host"] == "10.0.0.9" and cfg["temp_unit"] == "C" and "evil" not in cfg
    path.write_text("{broken")
    assert rc.load_config(path) == rc.DEFAULTS
    path.unlink()
    assert rc.centre_from({"mag_centre": [-6.7, -12.4]}) == (-6.7, -12.4)
    for bad in ([], [1], [1, "2"], [1, 2, 3], "x", None, [True, 2], [1e9, 0]):
        assert rc.centre_from({"mag_centre": bad}) is None, bad
    assert rc.transport_for("demo")[1] == "demo rover"
    assert rc.transport_for("COM7")[1] == "serial COM7"     # (the port is opened by the feed, not here)
    assert rc.transport_for("192.168.4.1")[1] == "192.168.4.1"


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                import traceback
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.exit(1 if failed else 0)
