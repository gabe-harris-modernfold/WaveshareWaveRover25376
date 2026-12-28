"""Drills for the console's sensor fusion (fusion.py) on made-up readings whose truth is known: each estimator has to
find what was put in, say honestly how sure it is, and not be fooled by the things it is there to see through. No
rover, no screen and no Qt needed.

    console/.venv/Scripts/python.exe console/test_fusion.py        (or pytest console/test_fusion.py)
"""
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _paths  # noqa: E402,F401
import checks  # noqa: E402
import fusion as fz  # noqa: E402
import perception as pc  # noqa: E402
from fake_rover import FakeRover  # noqa: E402
from feed import Feed  # noqa: E402
from history import History  # noqa: E402
from theme import STATE  # noqa: E402

CENTRE = (-4.0, -28.0)
BIAS = (0.35, -0.22, 0.28)
Z_OFF = 0.0                  # added to the magnetometer's z: a z hard-iron centre that has moved
READS = {126, 130, 139, 145, 152, 154, 155, 156, 157, 158, 159, 160, 161, 162, 163, 405}


def field_seen(hdg: float, roll: float, pitch: float, steel: float = 0.0) -> tuple:
    """The earth's field (21.2 uT north, 50.4 uT down) along the IMU's axes (x backwards, y right, z up) for a rover
    heading hdg, rolled and pitched: what a magnetometer with no offset would read, in uT."""
    h, r, p = math.radians(hdg), math.radians(roll), math.radians(pitch)
    fwd, right, zen = (math.cos(h), math.sin(h), 0.0), (-math.sin(h), math.cos(h), 0.0), (0.0, 0.0, 1.0)
    f1 = [f * math.cos(p) + u * math.sin(p) for f, u in zip(fwd, zen)]
    u1 = [-f * math.sin(p) + u * math.cos(p) for f, u in zip(fwd, zen)]
    y = [a * math.cos(r) + u * math.sin(r) for a, u in zip(right, u1)]
    z = [-a * math.sin(r) + u * math.cos(r) for a, u in zip(right, u1)]
    field = (21.2, 0.0, -50.4)                              # north, east, up
    m = [sum(a * b for a, b in zip(axis, field)) for axis in ([-v for v in f1], y, z)]
    return m[0] + steel, m[1], m[2]


class Rig:
    """A pretend IMU on a pretend rover: it is told what the rover does and gives the frames a real one would, ten
    a second, with a gyro bias, sensor noise and a magnetometer that reads whole microtesla."""

    def __init__(self, seed: int = 3):
        self.rnd = random.Random(seed)
        self.hist = History()
        self.fu = fz.Fusion(self.hist)
        self.t, self.hdg, self.roll, self.pitch = 100.0, 30.0, 0.0, 0.0

    def frame(self, turn: float, roll_dps: float, pitch_dps: float, shake: float, acc: float, steel: float) -> dict:
        n = self.rnd.gauss
        up = fz.up_vector(self.roll, self.pitch)
        mag = field_seen(self.hdg, self.roll, self.pitch, steel)
        rattle = 2.0 if shake > 10 else 0.3                # (0.2 to 0.3 deg/s measured on the parked rover)
        return {"ax": 990 * up[0] - acc / fz.G * 1000 + n(0, shake), "ay": 990 * up[1] + n(0, shake),
                "az": 990 * up[2] + n(0, shake),
                "gx": roll_dps + BIAS[0] + n(0, rattle), "gy": pitch_dps + BIAS[1] + n(0, rattle),
                "gz": -turn + BIAS[2] + n(0, rattle),
                "mx": round(CENTRE[0] + mag[0]), "my": round(CENTRE[1] + mag[1]),
                "mz": round(fz.MAG_CENTRE_Z + mag[2] + Z_OFF)}

    def run(self, secs: float, turn: float = 0.0, shake: float = 2.4, acc: float = 0.0, steel: float = 0.0,
            roll: float = None, pitch: float = None, each=None) -> None:
        """turn: deg/s clockwise; shake: mg of noise an axis; acc: m/s^2 forward; steel: uT added to mx; roll,
        pitch: tilt to these angles over the time."""
        steps = int(round(secs * 10))
        r0, p0 = self.roll, self.pitch
        for i in range(steps):
            self.t += 0.1
            self.hdg = (self.hdg + turn * 0.1) % 360.0
            r1 = r0 if roll is None else r0 + (roll - r0) * (i + 1) / steps
            p1 = p0 if pitch is None else p0 + (pitch - p0) * (i + 1) / steps
            f = self.frame(turn, (r1 - self.roll) / 0.1, (p1 - self.pitch) / 0.1, shake, acc, steel)
            self.roll, self.pitch = r1, p1
            self.fu.on_imu(self.t, f, CENTRE)
            if each:
                each(self)


def off(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


# ------------------------------------------------------------------ the filter itself
def test_the_two_state_filter_finds_a_bias_and_its_own_error_is_honest():
    rnd, wrong = random.Random(1), 0
    for trial in range(40):
        kf = fz.IntKF(0.02, 1e-4, 25.0, 1.0)
        truth = 0.0
        for _ in range(600):                                  # a minute of an angle that drifts about, gyro 0.4 off
            rate = 3.0 * math.sin(_ / 40.0)
            truth += rate * 0.1
            kf.predict(rate + 0.4 + rnd.gauss(0, 0.3), 0.1)
            kf.update(truth + rnd.gauss(0, 0.5), 0.25)
        assert abs(kf.b - 0.4) < 0.15, kf.b
        wrong += abs(kf.x - truth) > 3.0 * kf.sd
    assert wrong <= 2, wrong                                  # the estimate is inside its own 3 sigma nearly always


def test_a_measurement_far_outside_what_is_expected_is_refused_until_it_has_been_for_seconds():
    kf = fz.IntKF(0.02, 1e-4, 400.0, 1.0, wrap=True)
    for _ in range(50):
        kf.predict(0.0, 0.1)
        kf.update(359.0, 16.0, fz.NIS_GATE)
    assert off(kf.x, 359.0) < 1.0                             # (and it settles across north without going round)
    kf.predict(0.0, 0.1)
    assert kf.update(60.0, 16.0, fz.NIS_GATE) is False and off(kf.x, 359.0) < 1.0 and kf.rejected == 1
    for _ in range(int(fz.RELOCK_S * 10) + 5):                # the same wrong answer for 8 s: it is the estimate
        kf.predict(0.0, 0.1)
        kf.update(60.0, 16.0, fz.NIS_GATE)
    assert off(kf.x, 60.0) < 3.0


# ------------------------------------------------------------------ attitude
def test_the_fused_heading_finds_the_gyro_bias_follows_a_turn_and_outlasts_the_gyro_alone():
    rig = Rig()
    rig.run(8.0)
    att = rig.fu.att
    assert all(abs(b - t) < 0.08 for b, t in zip(att["bias"], BIAS)), att["bias"]      # found while standing still
    assert off(att["hdg"], 30.0) < 3.0 and att["sd_hdg"] < 2.0
    rig.run(4.0, turn=15.0, shake=20.0)                       # 60 degrees to the right
    att = rig.fu.att
    assert off(att["hdg"], 90.0) < 4.0, att["hdg"]
    assert all(abs(b - t) < 0.15 for b, t in zip(att["bias"], BIAS)), att["bias"]      # a turn is not a bias
    rig.run(60.0)
    att = rig.fu.att
    assert off(att["hdg"], 90.0) < 3.0
    assert off(att["g_hdg"], 90.0) > 10.0                     # the gyro alone has drifted off by its bias: 17 deg


def test_a_disturbed_compass_is_not_used_and_the_heading_holds():
    rig = Rig()
    rig.run(10.0)
    used = []
    rig.run(3.0, steel=14.0, each=lambda r: used.append((r.fu.att["mag_used"], r.fu.att["hdg"], r.fu.att["m_hdg"])))
    assert not any(u for u, _, _ in used[3:]), used           # steel beside it: the field's strength and dip are off
    assert all(off(h, 30.0) < 3.0 for _, h, _ in used)        # the heading stays on the gyro
    assert max(off(m, 30.0) for _, _, m in used) > 20.0       # (the compass alone was 30 degrees out)
    assert rig.fu.att["mag_why"] == "field disturbed"
    rig.run(3.0)
    assert rig.fu.att["mag_used"] is True and off(rig.fu.att["hdg"], 30.0) < 3.0
    rows = dict((r[0], r) for r in fz.cross_checks(rig.fu, rig.hist, rig.t))
    assert rows["MAGNETIC FIELD"][1] == "ok" and rows["COMPASS ↔ GYRO"][1] == "ok"


def test_the_fused_tilt_follows_a_real_tilt_and_not_a_shove():
    rig = Rig()
    rig.run(5.0)
    seen = []
    rig.run(0.6, acc=3.0, shake=20.0, each=lambda r: seen.append((r.fu.att["pitch"], r.fu.att["a_pitch"])))
    assert max(abs(a) for _, a in seen) > 12.0                # the accelerometer alone says the nose came up 17 deg
    assert max(abs(p) for p, _ in seen) < 4.0                 # the gyro saw no rotation: the fused pitch stays
    rig.run(3.0)
    rig.run(1.0, roll=-10.0, pitch=18.0, shake=20.0)          # now it really is tilted
    rig.run(2.0, shake=8.0)
    att = rig.fu.att
    assert abs(att["roll"] + 10.0) < 2.0 and abs(att["pitch"] - 18.0) < 2.0, (att["roll"], att["pitch"])
    assert abs(att["tilt"] - 20.5) < 2.5


def test_the_compass_is_levelled_with_the_fused_tilt():
    up = fz.up_vector(-10.0, 18.0)
    level = fz.mag_fix((-21.2 * math.cos(math.radians(70)), -21.2 * math.sin(math.radians(70)), -50.4), (0.0, 0.0, 1.0))
    assert abs(level[0] - 70.0) < 0.01 and abs(level[1] - 54.68) < 0.05 and abs(level[2] - 67.2) < 0.1
    m = field_seen(70.0, -10.0, 18.0)                         # the same field seen by the tilted rover
    assert abs(field_seen(0.0, -10.0, 18.0)[2] / -50.4 - up[2]) < 0.2
    flat = math.degrees(math.atan2(-m[1], -m[0])) % 360.0     # read as if the rover were level
    tilted = fz.mag_fix(m, up)
    assert off(flat, 70.0) > 15.0 and off(tilted[0], 70.0) < 0.01 and abs(tilted[2] - 67.2) < 0.1


# ------------------------------------------------------------------ motion
def test_the_motion_filter_tells_still_driving_turning_and_handled_apart():
    rig = Rig()
    rig.run(4.0)
    assert rig.fu.mot["state"] == "STILL" and rig.fu.mot["still"] and rig.fu.mot["p"][0] > 0.95
    rig.run(3.0, shake=20.0)
    assert rig.fu.mot["state"] == "DRIVING" and not rig.fu.mot["still"]
    rig.run(3.0, turn=25.0, shake=20.0)
    assert rig.fu.mot["state"] == "TURNING"
    rig.run(3.0)
    assert rig.fu.mot["state"] == "STILL"
    rig.run(1.0, roll=-12.0, pitch=20.0, shake=30.0)
    rig.run(2.0, shake=10.0)                                  # held in the hand at a tilt
    assert rig.fu.mot["state"] == "HANDLED"
    rig.run(1.0, roll=0.0, pitch=0.0, shake=30.0)
    rig.run(3.0)
    assert rig.fu.mot["state"] == "STILL"
    states = [s["state"] for s in rig.fu.motion.segs]
    assert states[0] == "STILL" and [s for s in ("DRIVING", "TURNING", "HANDLED") if s in states] == ["DRIVING", "TURNING", "HANDLED"]
    assert all(abs(sum(p) - 1.0) < 1e-9 for p in [rig.fu.mot["p"]])


def test_still_is_dropped_on_the_first_sample_of_a_turn_so_the_turn_is_not_learned_as_bias():
    rig = Rig()
    rig.run(6.0)
    before = rig.fu.att["bias"]
    flags = []
    rig.run(0.5, turn=30.0, each=lambda r: flags.append(r.fu.mot["still"]))      # no shake to give it away
    assert not any(flags), flags
    assert all(abs(a - b) < 0.05 for a, b in zip(rig.fu.att["bias"], before))


def test_a_wheel_command_from_here_makes_still_unlikely():
    quiet = fz.Motion()
    driven = fz.Motion()
    for i in range(30):
        a, g = (0.0, 0.0, 990.0 + (i % 3)), (0.1, 0.1, 0.1)
        quiet.step(i * 0.1, a, g)
        driven.step(i * 0.1, a, g, driven=True)
    assert quiet.out["p"][0] > 0.95 and driven.out["p"][0] < quiet.out["p"][0]


# ------------------------------------------------------------------ odometry
def wall(x: float, walker: float = None) -> list:
    """A ToF frame's zones: a wall x metres ahead in every column, and (walker) somebody nearer in three of them."""
    zones = [None] * 64
    for c in range(8):
        d = walker if (walker is not None and c in (3, 4, 5)) else x
        zones[3 * 8 + c] = pc.Zone("wall", d, 0.0, 0.0, 0.0, 0.3, 0.0, 0.0)
    return zones


def test_speed_is_zero_at_rest_and_comes_from_the_tof_closing_on_a_wall_when_driving():
    rig = Rig()
    rig.run(5.0)
    assert abs(rig.fu.odo["v"]) < 0.01 and rig.fu.odo["sd"] < 0.02 and rig.fu.odo["src"] == "standing still"
    dist = [3.0]

    def tof(r, v=0.25):
        if round(r.t * 10) % 2 == 0:                          # the ToF reads five times a second
            dist[0] -= v * 0.2
            r.fu.on_tof(r.t, wall(dist[0], walker=1.2 + 0.4 * math.sin(r.t * 2.0)))   # and somebody walks about

    rig.run(4.0, shake=20.0, each=tof)
    odo = rig.fu.odo
    assert abs(odo["v"] - 0.25) < 0.08 and odo["sd"] < fz.TRACK_SD_MAX, (odo["v"], odo["sd"])
    assert odo["src"] == "ToF closing speed" and abs(odo["tof_v"] - 0.25) < 0.05
    north, east = odo["n"], odo["e"]
    assert abs(math.degrees(math.atan2(east, north)) - 30.0) < 6.0             # along the heading it faces
    rig.run(4.0, each=lambda r: tof(r, 0.0))
    # 1.0 m was driven. The closing speed is a slope over the last second, so it is late at both ends: the track
    # starts late and stops late, and comes out about right
    assert abs(rig.fu.odo["v"]) < 0.01 and 0.75 < rig.fu.odo["dist"] < 1.25, (rig.fu.odo["v"], rig.fu.odo["dist"])
    assert rig.fu.odo["drift"] < 0.5


def test_a_person_walking_up_to_a_parked_rover_does_not_move_its_track():
    rig = Rig()
    rig.run(4.0)
    dist = [3.0]

    def tof(r):
        if round(r.t * 10) % 2 == 0:
            dist[0] -= 0.5 * 0.2                              # everything ahead comes nearer at 0.5 m/s
            r.fu.on_tof(r.t, wall(dist[0]))

    rig.run(4.0, each=tof)
    assert abs(rig.fu.odo["v"]) < 0.01 and rig.fu.odo["dist"] < 0.02          # the IMU says still: it is the world
    assert abs(rig.fu.odo["tof_v"] - 0.5) < 0.05
    row = dict((r[0], r) for r in fz.cross_checks(rig.fu, rig.hist, rig.t))["ToF ↔ IMU MOTION"]
    assert row[1] == "warn" and "something moves" in row[2]


def test_with_nothing_to_fix_the_speed_the_track_waits_and_says_so():
    rig = Rig()
    rig.run(4.0)
    rig.run(6.0, shake=20.0)                                  # driving with no ToF frames at all
    odo = rig.fu.odo
    assert odo["src"] == "accelerometer alone" and odo["sd"] > fz.TRACK_SD_MAX
    assert odo["blind_s"] > 4.0 and odo["dist"] < 0.3, (odo["blind_s"], odo["dist"])
    assert abs(odo["v"]) <= fz.V_MAX
    rig.fu.odometry.zero()
    assert rig.fu.odometry.dist == 0.0 and len(rig.fu.odometry.track) == 1


def test_a_wheel_command_sent_from_here_is_a_weak_speed_fix():
    rig = Rig()
    rig.run(4.0)
    rig.fu.on_wheels(rig.t, 50.0, 50.0)                       # half power on both sides
    rig.run(2.0, shake=20.0, each=lambda r: r.fu.on_wheels(r.t, 50.0, 50.0))
    odo = rig.fu.odo
    assert odo["cmd_v"] == 0.5 * fz.TOP_SPEED and abs(odo["v"] - odo["cmd_v"]) < 0.25 and odo["sd"] > 0.1


# ------------------------------------------------------------------ presence
def report(radar=False, thermal=False, tof=False, parked=True, notes=()) -> dict:
    return {"radar": radar, "thermal": thermal, "tof": tof, "parked": parked, "notes": list(notes), "level": "x",
            "what": "", "note": "", "obj": {"m": 2.0, "col": 4.0} if tof else None,
            "blob": {"col": 3.6, "width": 1.8} if thermal else None, "radar_m": 2.6 if radar else None}


def test_each_vote_counts_for_what_that_sensor_is_worth_and_a_sensor_that_cannot_say_counts_nothing():
    have = {"rad": True, "amg": True, "tof": True}
    ev = fz.Presence.evidence(report(True, True, True), have)
    assert ev["thermal"] > ev["radar"] > ev["tof"] > 0        # a warm body is the rarest false alarm
    ev = fz.Presence.evidence(report(), have)
    assert all(v < 0 for v in ev.values())
    assert fz.Presence.evidence(report(), {"rad": False, "amg": False, "tof": False}) == {"radar": 0.0, "thermal": 0.0, "tof": 0.0}
    assert fz.Presence.evidence(report(radar=True, parked=False), have)["radar"] == 0.0          # driving
    assert fz.Presence.evidence(report(notes=["RADAR SETTLING"]), have)["radar"] == 0.0
    assert fz.Presence.evidence(report(notes=["ROOM TOO WARM FOR THERMAL"]), have)["thermal"] == 0.0
    assert fz.Presence.evidence(report(thermal=True, notes=["ROOM TOO WARM FOR THERMAL"]), have)["thermal"] > 0


def test_the_chance_of_a_person_rises_with_agreeing_votes_and_falls_without_them():
    per = fz.Presence()
    say = [report(True, True, True)]
    per.tracker.update = lambda now, **kw: say[0]
    t = 50.0
    for _ in range(8):                                        # 2 s
        t += 0.25
        out = per.step(t, d=[1], t=[1], rad={})
    assert out["p"] > 0.95, out["p"]
    assert out["range"][2] == ["ToF", "radar", "size"] and out["range"][1] < 0.15       # the ToF carries the range
    assert abs(out["range"][0] - 2.0) < 0.15
    assert out["bearing"][2] == ["ToF", "thermal"] and out["bearing"][1] < fz.BEARING_SD["thermal"]
    say[0] = report()
    for _ in range(40):                                       # 10 s of nobody
        t += 0.25
        out = per.step(t, d=[1], t=[1], rad={})
    assert out["p"] < 0.05 and out["range"] is None
    low = out["p"]
    say[0] = report(thermal=True)                             # the thermal array alone, the other two against: it
    for _ in range(12):                                       # rises, but 3 s of that is not yet a person
        t += 0.25
        out = per.step(t, d=[1], t=[1], rad={})
    assert low < out["p"] < 0.9, (low, out["p"])
    for _ in range(40):                                       # no sensor says anything: it goes back to what was
        t += 0.5                                              # known before, slowly
        out = per.step(t, d=None, t=None, rad=None)
    assert out["ev_sum"] == 0.0


def test_values_are_fused_by_their_errors_and_one_far_out_is_left_out():
    v, sd, used, left = fz.fuse_values([(2.0, 0.1, "ToF"), (2.6, 0.6, "radar")])
    assert used == ["ToF", "radar"] and not left and 2.0 < v < 2.05 and sd < 0.1
    v, sd, used, left = fz.fuse_values([(2.0, 0.1, "ToF"), (6.0, 0.6, "radar")])
    assert used == ["ToF"] and left == ["radar"] and v == 2.0
    assert fz.fuse_values([]) is None


# ------------------------------------------------------------------ battery
def test_the_pack_resistance_shows_only_once_the_current_changes():
    rnd, bat = random.Random(5), fz.Battery()
    for i in range(40):                                       # a steady 190 mA: volts against amps says nothing
        out = bat.step(i, 11.60 - 0.18 * 0.19 + rnd.gauss(0, 0.004), 190 + rnd.gauss(0, 3))
    assert not out["r_known"]
    for i in range(40, 60):                                   # the motors take 0.9 A more
        out = bat.step(i, 11.60 - 0.18 * 1.09 + rnd.gauss(0, 0.004), 1090 + rnd.gauss(0, 3))
    assert out["r_known"] and abs(out["r"] - 0.18) < 0.02 and abs(out["ocv"] - 11.60) < 0.02, (out["r"], out["ocv"])
    assert abs(out["sag"] - 0.18 * 1.09) < 0.03
    assert abs(out["mah"] - (40 * 190 + 19 * 1090) / 3600.0) < 0.5
    for i in range(60, 2000):                                 # steady again for half an hour: nothing blows up
        out = bat.step(i, 11.60 - 0.18 * 0.19 + rnd.gauss(0, 0.004), 190 + rnd.gauss(0, 3))
    assert 0.0 <= out["r"] <= fz.R_OHM_MAX and abs(out["ocv"] - 11.60) < 0.1 and math.isfinite(out["r_sd"])
    assert fz.soc_of(12.6) == 100.0 and fz.soc_of(9.0) == 0.0 and fz.soc_of(11.1) < fz.soc_of(11.6) < fz.soc_of(12.0)


# ------------------------------------------------------------------ cross-checks, and the whole thing on the feed
def test_cross_checks_name_what_disagrees():
    rig = Rig()
    assert fz.cross_checks(rig.fu, rig.hist, rig.t)[0][1] == "na"            # no IMU yet: nothing to judge
    rig.run(8.0)
    rows = fz.cross_checks(rig.fu, rig.hist, rig.t)
    assert all(r[1] in STATE for r in rows)
    assert fz.verdict(rows)[0] == "ok", rows
    global BIAS
    keep, BIAS = BIAS, (0.35, -0.22, 2.4)                     # a gyro that reads 2.4 deg/s standing still
    try:
        bad = Rig()
        bad.run(30.0)
    finally:
        BIAS = keep
    rows = dict((r[0], r) for r in fz.cross_checks(bad.fu, bad.hist, bad.t))
    assert rows["GYRO AT REST"][1] == "warn"
    state, text = fz.verdict(list(rows.values()))
    assert state == "warn" and "GYRO AT REST" in text


def test_a_gyro_whose_zero_was_taken_while_the_rover_was_moved_is_still_seen_to_stand_still():
    """Seen on the rover 2026-12-28: switched on while being carried, its x gyro read -33.8 deg/s at rest all boot
    (the board takes the zero in the first second). Still is judged by how steady the readings are, not how small."""
    global BIAS
    keep, BIAS = BIAS, (-33.8, 1.25, 2.34)
    try:
        rig = Rig()
        rig.roll, rig.pitch = 6.0, 2.8
        rig.run(4.0)
        att, mot = rig.fu.att, rig.fu.mot
        assert mot["state"] == "STILL" and mot["still"], (mot["state"], mot["p"])
        assert all(abs(b - t) < 0.3 for b, t in zip(att["bias"][:2], BIAS[:2])), att["bias"]
        assert abs(att["roll"] - 6.0) < 1.0 and abs(att["pitch"] - 2.8) < 1.0, (att["roll"], att["pitch"])
        assert abs(rig.fu.odo["v"]) < 0.01 and rig.fu.odo["src"] == "standing still"
        row = dict((r[0], r) for r in fz.cross_checks(rig.fu, rig.hist, rig.t))["GYRO AT REST"]
        assert row[1] == "warn" and "restart the rover standing still" in row[2], row
        rig.run(4.0, turn=15.0, shake=20.0)                   # and a real turn is still followed, not learned
        assert off(rig.fu.att["hdg"], 90.0) < 5.0 and abs(rig.fu.att["bias"][0] + 33.8) < 0.5
        assert rig.fu.mot["state"] == "TURNING" and not rig.fu.mot["still"]
    finally:
        BIAS = keep


def test_a_steady_gyro_is_not_enough_when_the_compass_swings_or_the_rover_shakes():
    mo = fz.Motion()
    for i in range(20):                                       # a smooth 30 deg/s yaw with no shake: the compass moves
        h = math.radians(30.0 * i * 0.1)
        mo.step(i * 0.1, (0.0, 0.0, 990.0 + (i % 2)), (0.1, 0.1, -30.0), mag=(-21.2 * math.cos(h), -21.2 * math.sin(h), -50.0))
    assert not mo.out["still"] and mo.rest is None
    mo = fz.Motion()
    for i in range(20):                                       # the same gyro, the compass steady: it is the zero
        mo.step(i * 0.1, (0.0, 0.0, 990.0 + (i % 2)), (0.1, 0.1, -30.0), mag=(10.0, -15.0, -31.0))
    assert mo.out["still"] and abs(mo.rest[2] + 30.0) < 0.01
    mo = fz.Motion()
    for i in range(20):                                       # shaking: never steady
        mo.step(i * 0.1, (20.0 * (-1) ** i, 0.0, 990.0), (0.1, 0.1, 0.1), mag=(10.0, -15.0, -31.0))
    assert not mo.out["still"] and mo.rest is None


def test_the_field_check_tells_a_centre_a_spin_would_fix_from_a_z_centre_it_would_not():
    """Seen on the rover 2026-12-28: before its spin the level part of the field read 15 uT at one heading (21 on
    the bench); after it 20 uT, with the vertical part still 31 against 50, which no level spin can fit."""
    global Z_OFF
    field = lambda rig: dict((r[0], r) for r in fz.cross_checks(rig.fu, rig.hist, rig.t))["MAGNETIC FIELD"]  # noqa: E731
    rig = Rig()
    rig.run(4.0)
    assert field(rig)[1] == "ok" and "spin" not in field(rig)[2] and "z centre" not in field(rig)[2]
    rig = Rig()
    rig.run(4.0, steel=10.0)                                  # the centre 10 uT out in x from the start
    assert field(rig)[1] == "warn" and "spin the rover once" in field(rig)[2], field(rig)
    keep, Z_OFF = Z_OFF, 19.0
    try:
        rig = Rig()
        rig.run(4.0)
    finally:
        Z_OFF = keep
    assert field(rig)[1] == "ok" and "z centre not fitted" in field(rig)[2], field(rig)


def test_a_new_compass_centre_starts_the_heading_and_the_usual_field_again():
    rig = Rig()
    rig.run(4.0)
    before = rig.fu.att["hdg"]
    for _ in range(30):                                       # the same readings, a centre 10 uT away: as after a fit
        rig.t += 0.1
        rig.fu.on_imu(rig.t, rig.frame(0.0, 0.0, 0.0, 2.4, 0.0, 0.0), (CENTRE[0] + 10.0, CENTRE[1]))
    att = rig.fu.att
    assert att["mag_used"] is True and att["mag_dev"] < 1.5 and off(att["hdg"], before) > 5.0
    assert off(att["hdg"], att["m_hdg"]) < 3.0                # on the new heading at once, not after 8 s of refusals


def test_the_compass_counts_for_less_while_the_rover_moves():
    """The motors' current shifts the compass by about 5 uT (two spins, 2026-12-28): up to 16 degrees of heading."""
    rig = Rig()
    rig.run(6.0)
    parked = rig.fu.att["k_hdg"]
    seen = []
    rig.run(4.0, turn=15.0, shake=20.0, steel=5.0, each=lambda r: seen.append((r.fu.att["k_hdg"], r.fu.att["hdg"], r.hdg)))
    assert max(k for k, _, _ in seen[5:]) < parked / 2.0, (parked, max(k for k, _, _ in seen[5:]))
    assert max(off(h, true) for _, h, true in seen) < 6.0     # the shifted compass does not drag the heading off


def test_the_feed_fuses_what_arrives_and_sends_nothing_for_it():
    tr = FakeRover()
    feed = Feed(lambda: tr, "test")                           # its own worker thread, as in the app
    try:
        end = time.monotonic() + 6.0
        while time.monotonic() < end and not (feed.fusion.bat and feed.fusion.per and feed.fusion.odo
                                              and feed.hist.last("f_hdg") is not None):
            time.sleep(0.05)
        time.sleep(1.5)
        fu, now = feed.fusion, time.monotonic()
        assert off(fu.att["hdg"], tr.yaw) < 8.0, (fu.att["hdg"], tr.yaw)
        assert fu.mot["state"] in fz.STATES and 0.0 <= fu.per["p"] <= 1.0 and fu.bat["ocv"] > 11.0
        for ch in ("f_hdg", "f_roll", "sd_hdg", "bias_z", "p_still", "f_v", "p_person", "ocv"):
            assert feed.hist.last(ch) is not None, ch
        rows = fz.cross_checks(fu, feed.hist, now)
        assert len(rows) >= 8 and all(r[1] in STATE for r in rows)
        health = dict((r[0], r) for r in checks.health_rows(feed, now))
        assert health["SENSORS AGREE"][1] in ("ok", "warn")
        snap = feed.snapshot()["fusion"]
        assert set(snap) == {"attitude", "motion", "odometry", "presence", "battery"} and "hdg" in snap["attitude"]
        cols = fz.fan(feed.zones, feed.amg)
        assert len(cols) == 8 and any(c[0] is not None for c in cols) and all(c[1] is not None for c in cols)
    finally:
        feed.close()
    assert {c.get("T") for c in tr.log} <= READS              # fusing costs the rover nothing: no extra command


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
