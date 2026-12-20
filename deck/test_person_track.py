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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
