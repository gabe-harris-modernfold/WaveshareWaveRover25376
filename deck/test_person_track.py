"""Checks for person_track (human sensing over time). Plain Python: python deck/test_person_track.py (or pytest).

Everything here runs on made-up frames (perception.demo_scene and small rooms below), never measured ones.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import perception as pc  # noqa: E402
import person_track as pt  # noqa: E402

ROOM_C = 21.0
WALL_MM = 3200


def room(person=None, extra=None, wall_mm=WALL_MM):
    """An oriented (thermal C, ToF mm) pair: a plain room, a person at (bearing deg, range m) and any extra heat
    sources as (col, row, C). The person's blob narrows with range like a 0.45 m wide body."""
    t = [ROOM_C + 0.1 * ((i * 7) % 3 - 1) for i in range(64)]
    d = [wall_mm] * 64
    if person:
        bearing, rng = person
        c = (bearing / pc.AMG_FOV + 0.5) * 8.0 - 0.5
        half = max(0.5, math.degrees(math.atan(0.225 / rng)) / 7.5)
        warm = 9.0 / (0.6 + 0.4 * rng)
        for r in range(1, 8):
            for col in range(8):
                fill = max(0.0, min(1.0, half + 0.5 - abs(col - c)))
                t[r * 8 + col] += warm * fill
                if fill > 0.3:
                    d[r * 8 + col] = int(rng * 1000)
    for col, row, temp in extra or ():
        t[row * 8 + col] = temp
    return t, d


def run(tr, secs, frame, t0=0.0, hz=5.0, parked=True, gz=None, rad=None):
    """Feed `frame(t) -> (t, d, rad)` for `secs` at `hz`; return the last report and all of them."""
    out, reps = None, []
    n = int(secs * hz)
    for k in range(n):
        now = t0 + k / hz
        th, d, r = frame(now)
        out = tr.update(now, d=d, t=th, rad=r if rad is None else rad, parked=parked, gz=gz)
        reps.append((now, out))
    return out, reps


def test_demo_walker_is_locked_ranged_and_followed():
    tr = pt.Tracker()

    def frame(now):
        sc = pc.demo_scene(now)
        return (pc.orient(sc["amg"]["t"], pc.AMG_FLIP), pc.orient(sc["tof"]["d"], pc.TOF_FLIP), sc["rad"])

    _, reps = run(tr, 30.0, frame)
    late = [(now, o) for now, o in reps if now >= 5.0]
    locked = sum(o["level"] == "HUMAN LOCK" for _, o in late) / len(late)
    assert locked > 0.8, locked
    errs, berr, signs = [], [], []
    for now, o in late:
        true_r = 1.85 + 0.95 * math.sin(now * 0.5)
        true_b = 20.0 * math.sin(now * 0.85)
        if o["range"] is not None and o["range_src"] == "ToF":
            errs.append(abs(o["range"] - true_r))
        if o["bearing"] is not None:
            berr.append(abs(o["bearing"] - true_b))
        rr = 0.95 * 0.5 * math.cos(now * 0.5)
        if abs(rr) > 0.3 and o["motion"]:
            signs.append(o["motion"].startswith("APPROACHING") == (rr < 0))
    assert errs and sorted(errs)[len(errs) // 2] < 0.15, sorted(errs)[len(errs) // 2]
    assert berr and sorted(berr)[len(berr) // 2] < 8.0, sorted(berr)[len(berr) // 2]
    assert signs and sum(signs) / len(signs) > 0.8, signs


def test_a_radiator_fades_into_the_room_but_a_seated_person_stays():
    hot = [(6, 3, 36.0), (6, 4, 35.5), (7, 3, 35.0)]            # body-warm, still, and no radar
    tr = pt.Tracker()
    first, _ = run(tr, 6.0, lambda now: (*room(extra=hot), {"mode": 1, "n": 0}))
    assert first["thermal"] and first["what"] == "WARM BODY"
    later, _ = run(tr, 150.0, lambda now: (*room(extra=hot), {"mode": 1, "n": 0}), t0=6.0)
    assert not later["thermal"] and later["level"] == "NO CONTACT", later

    tr = pt.Tracker()                                            # the same heat, but the radar feels someone there
    still, _ = run(tr, 156.0, lambda now: (*room(person=(15.0, 1.5)), {"mode": 1, "n": 1, "range": 1.5,
                                                                       "speed": 0.0}))
    assert still["thermal"] and still["radar"] and still["level"] == "HUMAN LOCK", still
    assert abs(still["range"] - 1.5) < 0.1 and still["range_src"] == "ToF"
    assert abs(still["bearing"] - 15.0) < 6.0 and still["motion"] == "STILL"


def test_the_radar_is_not_believed_while_driving_or_just_after():
    tr = pt.Tracker()
    hit = {"mode": 1, "n": 1, "range": 3.0, "speed": -0.5}
    o, _ = run(tr, 3.0, lambda now: (*room(), hit), parked=False)
    assert not o["radar"] and o["note"] == "RADAR PAUSED: DRIVING" and o["level"] == "NO CONTACT"
    o, _ = run(tr, 1.0, lambda now: (*room(), hit), t0=3.0)
    assert not o["radar"] and o["note"] == "RADAR SETTLING"
    o, _ = run(tr, 2.0, lambda now: (*room(), hit), t0=4.0)
    assert o["radar"] and o["what"] == "MOVEMENT"
    o, _ = run(tr, 1.0, lambda now: (*room(), hit), t0=6.0, gz=30.0)   # turning on the spot is driving too
    assert not o["radar"]


def test_levels_hold_instead_of_flickering():
    tr = pt.Tracker()
    run(tr, 3.0, lambda now: (*room(), {"mode": 1, "n": 0}))
    seq = []
    for k in range(40):                                          # the radar hits in bursts: 1 s on, 1 s off
        now = 3.0 + k * 0.2
        r = {"mode": 1, "n": 1 if (k // 5) % 2 == 0 else 0, "range": 2.0, "speed": 0.0}
        seq.append(tr.update(now, *reversed(room()), rad=r)["hold"])
    assert min(seq[5:]) >= 1, seq                                # never drops to nothing between bursts


def test_the_bearing_turns_with_the_rover():
    tr = pt.Tracker()
    o, _ = run(tr, 6.0, lambda now: (*room(person=(10.0, 1.5)), {"mode": 1, "n": 1, "range": 1.5, "speed": 0.0}))
    assert abs(o["bearing"] - 10.0) < 5.0
    b0 = tr.bearing
    for k in range(5):                                           # 0.5 s turning left at 20 deg/s, no new frames
        tr.update(5.8 + (k + 1) * 0.1, parked=False, gz=20.0)   # the last frame was at 5.8 s
    assert abs(tr.bearing - (b0 + 10.0)) < 1.0, (b0, tr.bearing)


def test_two_people_are_counted_and_the_track_stays_on_one():
    tr = pt.Tracker()
    two = lambda now: (*room(person=(-20.0, 1.5), extra=[(6, 3, 30.0), (6, 4, 30.0), (6, 5, 30.0)]),
                       {"mode": 1, "n": 1, "range": 1.5, "speed": 0.0})
    o, _ = run(tr, 6.0, two)
    assert o["people"] == 2 and abs(o["bearing"] + 20.0) < 6.0, o


def test_range_from_a_warm_blob_width():
    assert abs(pt.size_range(2.0) - 1.71) < 0.05                 # 15 deg across 0.45 m
    assert pt.size_range(8.0) == pt.SIZE_RANGE_M[0] and pt.size_range(0.5) == pt.SIZE_RANGE_M[1]
    tr = pt.Tracker()
    o, _ = run(tr, 6.0, lambda now: (room(person=(0.0, 1.2))[0], None, None))   # thermal only
    assert o["thermal"] and o["range_src"] == "size" and 0.6 < o["range"] < 2.0, o


def test_tof_tells_a_wall_from_a_person():
    wall = pc.tof_columns([1500] * 64)
    w = pt.tof_object(wall)
    assert w and not w["person"] and w["width"] > 1.5
    t, d = room(person=(0.0, 1.5))
    p = pt.tof_object(pc.tof_columns(d), 3.5)
    assert p and p["person"] and abs(p["m"] - 1.5) < 0.01 and 0.15 <= p["width"] <= 0.9


def test_something_that_moved_in_gives_the_radar_a_bearing():
    tr = pt.Tracker()
    cold = lambda now: (room()[0], room()[1], {"mode": 1, "n": 0})
    run(tr, 6.0, cold)                                           # learn the empty room's depth
    _, d = room(person=(-15.0, 2.0))
    coat = lambda now: (room()[0], d, {"mode": 1, "n": 1, "range": 2.1, "speed": 0.0})   # warm room, cold coat
    o, _ = run(tr, 2.0, coat, t0=6.0)
    assert o["radar"] and o["tof"] and not o["thermal"] and o["range_src"] == "ToF"
    assert abs(o["bearing"] + 15.0) < 8.0 and o["level"] == "TRACKING", o


def test_a_lost_person_is_remembered_then_forgotten():
    tr = pt.Tracker()
    run(tr, 6.0, lambda now: (*room(person=(5.0, 2.0)), {"mode": 1, "n": 1, "range": 2.0, "speed": 0.0}))
    empty = lambda now: (*room(), {"mode": 1, "n": 0})
    o, _ = run(tr, 5.0, empty, t0=6.0)
    assert o["level"] == "NO CONTACT" and o["what"].startswith("LAST SEEN") and o["bearing"] is None
    assert o["last_bearing"] is not None and abs(o["last_bearing"] - 5.0) < 6.0
    o, _ = run(tr, 20.0, empty, t0=11.0)
    assert o["last_bearing"] is None and o["what"] == ""


def test_stale_sensors_drop_their_votes():
    tr = pt.Tracker()
    o, _ = run(tr, 6.0, lambda now: (*room(person=(0.0, 1.5)), {"mode": 1, "n": 1, "range": 1.5, "speed": 0.0}))
    assert o["agree"] == 3
    o = tr.update(6.5)                                           # every sensor went quiet
    assert o["agree"] == 0 and not (o["radar"] or o["thermal"] or o["tof"])


def _fake_recording(path, trial, truth, frame, secs=12.0):
    """A recording in human_trials' format, made up: 5 Hz T:1001 with the P1 readings, 5 Hz T:1002."""
    import json
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"trial": trial, "truth": truth}) + "\n")
        f.write(json.dumps({"t": 0.0, "mark": "start"}) + "\n")
        for k in range(int(secs * 5)):
            now = k / 5.0
            sc = frame(now)
            f.write(json.dumps({"t": now, "msg": dict({"T": 1001}, **sc)}) + "\n")
            f.write(json.dumps({"t": now + 0.01, "msg": {"T": 1002, "gz": 0.1}}) + "\n")


def test_trials_replay_score_and_tune_a_recording():
    import tempfile
    import human_trials as ht
    with tempfile.TemporaryDirectory() as tmp:
        walker = os.path.join(tmp, "walker.jsonl")
        _fake_recording(walker, "seated-2m", {"people": 1, "range": 1.85, "bearing": 0}, pc.demo_scene)
        empty_t = [ROOM_C] * 64
        empty = os.path.join(tmp, "empty.jsonl")
        _fake_recording(empty, "empty", {"people": 0},
                        lambda now: {"tof": {"d": [WALL_MM] * 64}, "amg": {"th": 24.0, "t": empty_t},
                                     "rad": {"mode": 1, "n": 0}})
        sw, se = ht.score_file(walker), ht.score_file(empty)
        assert sw["right"] > 0.8 and sw["lock"] > 0.5 and sw["range_err"] is not None, sw
        assert se["right"] == 1.0 and se["amg_noise_c"] == 0.0 and se["radar_hits"] == 0.0, se
        assert "seated-2m" in ht.summary_line(sw)
        saved, ht.TUNABLE = ht.TUNABLE, {"RAD_HIT": (0.4, 0.5)}   # a tiny search, so the test is quick
        try:
            best = ht.tune([tmp], passes=1)
        finally:
            ht.TUNABLE, pt.RAD_HIT = saved, 0.5
        assert best["RAD_HIT"] in (0.4, 0.5)


def test_trials_record_talks_only_to_the_sensors():
    import argparse
    import tempfile
    import time
    import human_trials as ht
    import wave_rover

    sent = []

    class FakeRover:                                             # answers like the project firmware over HTTP
        def __init__(self, *a, **k):
            self.h = None

        def start_reader(self, h):
            self.h = h

        def send(self, cmd):
            sent.append(cmd)
            if cmd.get("T") == 130:
                self.h(dict({"T": 1001}, **pc.demo_scene(time.monotonic())))
            elif cmd.get("T") == 126:
                self.h({"T": 1002, "gz": 0.0})

        def close(self):
            pass

    real = wave_rover.HttpTransport
    wave_rover.HttpTransport = FakeRover
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "seated-2m.jsonl")
            a = argparse.Namespace(trial="seated-2m", host="x", port=None, secs=1.0, truth="range=1.9", ave="on",
                                   amg_ms=100, note="", out=out, no_wait=True)
            ht.record(a)
            head, msgs = ht.load(out)
            assert head["truth"]["range"] == 1.9 and head["stream"]["amg"] == 100 and len(msgs) >= 8
    finally:
        wave_rover.HttpTransport = real
    kinds = {c["T"] for c in sent}
    assert kinds <= {130, 126, 150, 151, 152}, kinds               # never a motion command
    assert sent[-1] == {"T": 152, "tof": 0, "amg": 0, "as": 0, "rad": 0}   # the stream is switched off at the end


# ---- the drive trial (human_trials.py drive-2s). A simulated rover: nothing here moves the real one.
# This frame is the ToF as read on the rover 2026-12-20 (raw order): near cells 3-35 mm are the hood and nose.
MEASURED_TOF = [131, 113, 103, 106, 153, 166, 191, 190, 122, 63, 67, 53, 166, 251, 264, 271,
                246, 35, 35, 4000, 4000, 332, 354, 398, 4000, 4000, 4000, 4000, 1267, 1204, 1142, 966,
                4000, 4000, 4000, 4000, 1248, 1194, 1141, 967, 4000, 4000, 4000, 1246, 1231, 1203, 1118, 968,
                4000, 4000, 29, 4000, 1238, 1170, 1118, 942, 4000, 19, 9, 4000, 1234, 1188, 1097, 958]


def test_drive_preflight_looks_at_the_middle_columns_only():
    import human_trials as ht
    assert ht.front_blocked(MEASURED_TOF) is None                  # the rover's own near cells are not obstacles
    assert ht.front_blocked([4000] * 64) is None                   # open as far as it sees
    assert "wall" in ht.front_blocked([400] * 64)                  # a wall 0.4 m ahead
    # 2026-12-20, the rover in an open room: the floor-looking zones read 0.25-0.34 m where 0.36 m is the nearest floor
    open_room_2 = [133, 93, 92, 102, 147, 183, 188, 195, 75, 43, 46, 48, 112, 257, 279, 278,
                   366, 15, 32, 47, 4000, 250, 387, 410, 1459, 4000, 4000, 4000, 4000, 342, 4000, 4000] + [4000] * 32
    open_room_1 = [130, 108, 86, 98, 144, 179, 193, 194, 84, 41, 40, 54, 124, 249, 287, 269,
                   179, 26, 41, 50, 280, 4000, 387, 353] + [4000] * 40
    assert "0.34" in ht.front_blocked(open_room_2)                 # one stray zone in one frame...
    assert ht.front_blocked(open_room_1, open_room_2, open_room_1) is None     # ... is not a wall in three
    assert "wall" in ht.front_blocked([400] * 64, [400] * 64, open_room_1)     # a real one reads every time
    wall52 = [4000] * 32 + [520] * 32                                          # a wall 0.52 m ahead, the floor rows open
    assert ht.front_blocked(wall52, clear=0.45) is None and "wall" in ht.front_blocked(wall52, clear=0.6)
    near = [4000] * 64                                                          # 0.25 m of wall over the whole middle: caught
    for r in range(8):
        for c in range(2, 6):
            near[r * 8 + c] = 250 if r >= 4 else 4000
    assert "wall" in ht.front_blocked(near, near, near, clear=0.45)
    side = [4000] * 64
    for r in range(8):
        side[r * 8 + 0] = 300                                      # one edge column: not in the path
    assert ht.front_blocked(side) is None


class _DriveRover:
    """Answers like the project firmware over HTTP and models a wall straight ahead that the rover drives at."""

    def __init__(self, sent, wall_mm=1500, v=12.3, fail_at=None):
        self.sent, self.wall, self.v, self.fail_at, self.h = sent, wall_mm, v, fail_at, None

    def start_reader(self, h):
        self.h = h

    def frame(self):                                               # raw order: the rows that look up/level are the last four
        return [4000] * 32 + [int(self.wall)] * 32

    def send(self, cmd):
        self.sent.append(cmd)
        if self.fail_at and len(self.sent) == self.fail_at:
            raise KeyboardInterrupt
        T = cmd.get("T")
        if T == 1:
            self.wall -= 1000 * cmd["L"] * 0.2                     # 0.2 s of travel per command at L m/s-ish
        elif T == 146:
            self.h({"T": 1007, "ok": 1, "d": self.frame()})
        elif T == 130:
            self.h({"T": 1001, "v": self.v, "tof": {"d": self.frame()}, "rad": {"n": 0, "mode": 1}})
        elif T == 126:
            self.h({"T": 1002, "gz": 3.0 if self.sent[-2:-1] and self.sent[-2].get("T") == 1 else 0.0, "az": 980.0})

    def close(self):
        pass


def _drive(tmp, **fake):
    import argparse
    import human_trials as ht
    import wave_rover
    sent = []
    real = (wave_rover.HttpTransport, ht.DRIVE_PLAN, ht.POLL_S)
    wave_rover.HttpTransport = lambda *a, **k: _DriveRover(sent, **fake)
    ht.DRIVE_PLAN = (("still-1", 0.3, 0), ("fwd", 0.3, 1), ("still-2", 0.3, 0), ("back", 0.3, -1), ("still-3", 0.3, 0))
    ht.POLL_S = 0.02
    ht.DRIVE_LOOP_S = 0.02
    out = os.path.join(tmp, "drive-2s.jsonl")
    a = argparse.Namespace(trial="drive-2s", host="x", port=None, secs=None, truth="", ave=None, amg_ms=None,
                           note="", out=out, no_wait=True, drive=True, drive_power=0.9)
    try:
        ht.record(a)
    finally:
        wave_rover.HttpTransport, ht.DRIVE_PLAN, ht.POLL_S = real
    return sent, out


def test_drive_trial_needs_the_flag_and_a_clear_view_and_stops_however_it_ends():
    import argparse
    import tempfile
    import human_trials as ht
    a = argparse.Namespace(trial="drive-2s", host="x", port=None, secs=None, truth="", ave=None, amg_ms=None,
                           note="", out=None, no_wait=True)
    try:
        ht.record(a)
        raise AssertionError("recorded a drive without --drive")
    except SystemExit as e:
        assert "--drive" in str(e)
    with tempfile.TemporaryDirectory() as tmp:
        sent, out = _drive(tmp)                                    # power asked for 0.9: capped
        moves = [c for c in sent if c.get("T") == 1]
        assert any(c["L"] > 0 for c in moves) and any(c["L"] < 0 for c in moves)
        assert max(abs(c["L"]) for c in moves) == ht.DRIVE_MAX_POWER, "the power ceiling holds"
        assert all(c["L"] == c["R"] for c in moves) and moves[-1] == {"T": 1, "L": 0.0, "R": 0.0}
        assert all(c.get("T") in (1, 126, 130, 146, 150, 152) for c in sent)
        s = ht.score_file(out)
        assert s["drive"] and s["phases"] == 5 and s["cmds"] >= 5 and s["power"] == ht.DRIVE_MAX_POWER
    with tempfile.TemporaryDirectory() as tmp:                     # a wall 0.4 m ahead: no motion command at all
        try:
            _drive(tmp, wall_mm=400)
            raise AssertionError("drove at a wall")
        except SystemExit as e:
            assert "Not driving" in str(e)
    with tempfile.TemporaryDirectory() as tmp:                     # a flat battery
        try:
            _drive(tmp, v=9.8)
            raise AssertionError("drove on a flat battery")
        except SystemExit as e:
            assert "battery" in str(e)
    with tempfile.TemporaryDirectory() as tmp:                     # Ctrl-C mid-leg: three stops go out
        sent = []
        try:
            import wave_rover
            real = wave_rover.HttpTransport
            wave_rover.HttpTransport = lambda *a, **k: _DriveRover(sent, fail_at=40)
            ht.DRIVE_PLAN, plan = (("still-1", 0.1, 0), ("fwd", 5.0, 1)), ht.DRIVE_PLAN
            args = argparse.Namespace(trial="drive-2s", host="x", port=None, secs=None, truth="", ave=None,
                                      amg_ms=None, note="", out=os.path.join(tmp, "x.jsonl"), no_wait=True,
                                      drive=True, drive_power=0.15)
            try:
                ht.record(args)
            except KeyboardInterrupt:
                pass
        finally:
            wave_rover.HttpTransport, ht.DRIVE_PLAN = real, plan
        stops = [c for c in sent[sent.index(next(c for c in sent if c.get("T") == 1 and c["L"] > 0)):]
                 if c.get("T") == 1 and c["L"] == 0]
        assert len(stops) >= 3, "stops after an interrupted leg"


def test_drive_score_reads_the_legs_from_a_recording():
    import json
    import tempfile
    import human_trials as ht
    plan = (("still-1", 3.0, 0), ("fwd", 2.0, 1), ("still-2", 2.0, 0), ("back", 2.0, -1), ("still-3", 3.0, 0))
    lines = [{"trial": "drive-2s", "truth": {"drive": 1}}, {"t": 100.0, "mark": "start"}]
    t, yaw = 0.0, 175.0                                            # the fused yaw starts near the 180 wrap
    for name, secs, direction in plan:
        lines.append({"t": 100.0 + t, "mark": "phase", "name": name})
        for k in range(int(secs * 10)):
            tt = t + k / 10.0
            fwd = 0.0 if name in ("still-1",) else 100.0 if name != "fwd" else 100.0 * (k / 10.0) / 2.0
            gz = 5.0 * direction if direction > 0 else -2.0 * (-direction)
            yaw += gz * 0.1
            lines.append({"t": 100.0 + tt, "msg": {"T": 1002, "gz": gz, "y": (yaw + 180.0) % 360.0 - 180.0,
                                                    "az": 980.0 + (30.0 * (-1) ** k if direction else 0.0)}, "rtt": 40})
            # the room: 2000 mm, then 1900 after the forward leg, then 2200 after the back leg
            d = 2000 if name == "still-1" else (2000 - 100 * (k / 10 / 2) if name == "fwd" else
                1900 if name == "still-2" else (1900 + 300 * (k / 10 / 2) if name == "back" else 2200))
            lines.append({"t": 100.0 + tt, "msg": {"T": 1001, "tof": {"d": [int(d)] * 64},
                                                    "rad": {"n": 1, "mode": 1, "range": 2.0 + (0.5 * (k % 3) if direction else 0.0)}},
                          "rtt": 800 if (name == "fwd" and k == 5) else 40})
        t += secs
    lines.append({"t": 100.0 + t, "msg": {"T": 1001}})
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, "drive-2s.jsonl")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("\n".join(json.dumps(o) for o in lines) + "\n")
        s = ht.score_file(f)
        print(ht.summary_line(s))
    assert abs(s["tof_fwd_m"] - (-0.1)) < 0.02 and abs(s["tof_back_m"] - 0.3) < 0.02, s
    assert 8.0 < s["turn_fwd_deg"] < 11.0 and -4.5 < s["turn_back_deg"] < -3.0, s
    assert abs(s["turn_net_deg"] - (s["turn_fwd_deg"] + s["turn_back_deg"])) < 1e-9
    assert 9.0 < s["yaw_fwd_deg"] < 11.5 and -4.5 < s["yaw_back_deg"] < -3.0, s          # across the +-180 wrap
    assert s["turn_fwd_gap_s"] <= 0.11 and "?" not in ht.summary_line(s)                  # sampled every 0.1 s
    assert s["vib_move_mg"] > 25 and s["vib_still_mg"] < 1, s
    assert s["radar_move_span_m"] > s["radar_still_span_m"] == 0.0, s
    assert s["rtt_max_ms"] == 800 and s["rtt_med_ms"] == 40, s
    assert "ToF fwd -0.10" in ht.summary_line(s)


def test_torn_gyro_reads_are_taken_out_but_real_turns_are_not():
    import human_trials as ht
    # measured parked 2026-12-20 (t, gz): lone +15.1, +14.9, -16.5 among values near -0.6
    parked = [(i * 0.1, g) for i, g in enumerate([-0.6, -0.3, 15.1, -0.9, -1.0, 14.9, -0.5, -0.8, -16.5, -0.6, -0.5])]
    fixed, torn = ht.despike_gz(parked)
    assert torn == 3, torn
    assert all(abs(g) < 2.0 for _, g in fixed), fixed
    spin = [(i * 0.1, 40.0 + 8.0 * (i % 3)) for i in range(12)]    # a real spin, rate wobbling by up to 16
    assert ht.despike_gz(spin)[1] == 0
    step = [(i * 0.1, 0.0 if i < 6 else 50.0) for i in range(12)]  # a real step is not a lone spike
    assert ht.despike_gz(step)[1] == 0


def test_drive_wall_note_and_score_ignores_the_floor_and_flags_a_gyro_that_missed_samples():
    import human_trials as ht
    assert ht.front_wall_m([4000] * 64) is None and abs(ht.front_wall_m([4000] * 32 + [1500] * 32) - 1.5) < 1e-9
    # raw order, the rover's own turn (hv): raw rows 0-3 look down. Floor zones read the same however far it drives;
    # raw rows 4-7 look level or up and see a wall that comes 0.2 m nearer.
    def frame(wall):
        return [300] * 32 + [wall] * 32
    before = [(t / 10.0, frame(2000)) for t in range(10)]
    after = [(2.0 + t / 10.0, frame(1800)) for t in range(10)]
    got = ht._tof_move_m(before + after, (0.0, 0.9), (2.0, 2.9))
    assert got is not None and abs(got - (-0.2)) < 0.005, got      # the 300 mm floor cells (change 0) do not dilute it
    close = [(t / 10.0, frame(600)) for t in range(10)] + [(2.0 + t / 10.0, frame(240)) for t in range(10)]
    got = ht._tof_move_m(close, (0.0, 0.9), (2.0, 2.9))             # a leg that ends 0.24 m from the wall still scores
    assert got is not None and abs(got - (-0.36)) < 0.005, got
    # the gyro with a 1.5 s hole: the turn is returned with that gap, and the score line marks it
    imu = [(0.0, 10.0), (0.1, 10.0), (0.2, 10.0), (1.7, 10.0), (1.8, 10.0)]
    deg, gap = ht._turn_deg(imu, 0.0, 1.8)
    assert abs(gap - 1.5) < 1e-9 and gap > ht.TURN_GAP_S
    assert ht._turn_deg(imu[:2], 0.0, 1.0) == (None, None)
    assert abs(ht._yaw_deg([(0.0, 170.0), (1.0, -175.0)], 0.0, 1.0) - 15.0) < 1e-9
    line = ht.drive_line({"trial": "drive-2s", "turn_fwd_deg": deg, "turn_fwd_gap_s": gap, "yaw_fwd_deg": 9.0})
    assert "?/+9" in line, line


def test_gyro_despike_takes_out_torn_reads_and_keeps_real_motion():
    import gyro_filter as gf
    # measured parked 2026-12-20 (first drive run): lone +15.1, +14.9 and -16.5 among values near -0.6
    f = gf.GyroDespike()
    meas = [-0.6, -0.3, -0.9, 15.1, -0.9, -1.0, -0.6, 14.9, -0.5, -0.8, -16.5, -0.6, -0.5]
    out = [f.update(g) for g in meas]
    assert f.torn == 3 and all(abs(g) < 1.5 for g in out), (f.torn, out)
    f = gf.GyroDespike()                                           # a real step to 15 dps from rest: let through one sample late
    out = [f.update(g) for g in [0, 0, 0, 0, 15.2, 15.0, 15.3, 15.1, 15.2, 16.0]]
    assert out[5:] == [15.0, 15.3, 15.1, 15.2, 16.0] and abs(out[4]) < 1.0 and f.torn == 0, out
    f = gf.GyroDespike()                                           # a spin: nothing is changed (the controllers see the raw gyro)
    spin = [40.0 + 8.0 * (i % 3) - 4.0 for i in range(20)] + [55.0, 39.0, 55.0, 39.0]
    assert [f.update(g) for g in spin] == spin and f.torn == 0
    f = gf.GyroDespike()                                           # a start from rest, ramping quickly
    ramp = [0, 0, 0, 0, 7.5, 65.0, 50.0, 25.0, 16.3, 16.4, 26.5]
    out = [f.update(g) for g in ramp]
    assert out[5:] == ramp[5:], out                                # past the first step it is raw again


def test_tracker_needs_two_gyro_samples_before_it_stops_learning_the_room():
    tr = pt.Tracker()
    t, d = room()
    now, stamp = 0.0, 0.0

    def step(gz):
        nonlocal now, stamp
        now += 0.2
        stamp += 0.2                                               # a new gyro sample every call
        return tr.update(now, d=d, t=t, rad=None, stamps={"tof": now, "amg": now, "gz": stamp}, parked=True, gz=gz)
    for _ in range(30):
        step(-0.5)
    since = tr.parked_since
    assert since is not None
    step(15.0)                                                     # one torn read
    assert tr.parked_since == since, "a lone spike restarted the learning"
    step(-0.5)
    step(15.0)
    step(-0.5)
    assert tr.parked_since == since                                # spikes apart from each other: still nothing
    step(15.0)
    step(15.2)                                                     # two samples in a row: the rover is turning
    assert tr.parked_since is None
    # the same sample seen on many frames counts once (the Deck draws 30+ frames a second)
    tr2 = pt.Tracker()
    for _ in range(30):
        tr2.update(now, d=d, t=t, rad=None, stamps={"tof": 0.0, "amg": 0.0, "gz": 1.0}, parked=True, gz=-0.5)
        now += 0.2
    since2 = tr2.parked_since
    for k in range(10):
        tr2.update(now + k * 0.03, d=d, t=t, rad=None, stamps={"tof": 0.0, "amg": 0.0, "gz": 2.0}, parked=True, gz=15.0)
    assert tr2.parked_since == since2
    # a caller that gives no sample times keeps the old rule: believed at once
    tr3 = pt.Tracker()
    tr3.update(0.0, d=d, t=t, rad=None, parked=True, gz=-0.5)
    tr3.update(0.2, d=d, t=t, rad=None, parked=True, gz=15.0)
    assert tr3.parked_since is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
