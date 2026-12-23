"""Checks for the ToF calibration maths, on made-up frames. Run: python local/test_tof_cal.py (or pytest).
No rover: every frame comes from tof_cal.synth(), so these show the fits recover what was put in, not what the
real sensor does."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import tof_cal as tc  # noqa: E402
from tof_cal import pc  # noqa: E402


def near(a, b, tol):
    return abs(a - b) <= tol


def test_exact_frames_come_back_exactly():
    res = tc.analyse(tc.synth(wall=1.0, height=0.096))
    w, f = res["wall_num"], res["floor_num"]
    assert near(w["dist_m"], 1.0, 0.001) and near(w["pitch_deg"], 0.0, 0.05) and near(w["yaw_deg"], 0.0, 0.05)
    assert near(f["height_m"], 0.096, 0.001) and near(f["pitch_deg"], 0.0, 0.1) and near(f["roll_deg"], 0.0, 0.1)
    assert near(f["wall_angle_deg"], 90.0, 0.1)
    assert res["model"]["best"] == "axial" and res["model"]["clear"] and res["up_down"] == "ok"
    assert w["zones"] == 32 and f["zones"] == 24          # rows 0-3 see only wall, rows 5-7 only floor; row 4 both
    assert w["inner"]["zones"] == 18 and near(w["inner"]["dist_m"], 1.0, 0.001) and near(w["inner"]["pitch_deg"], 0.0, 0.05)


def test_pitch_roll_and_yaw():
    res = tc.analyse(tc.synth(wall=1.2, height=0.11, pitch=5.0, roll=2.0, yaw=-4.0))
    w, f = res["wall_num"], res["floor_num"]
    assert near(w["dist_m"], 1.2, 0.002)
    assert near(w["yaw_deg"], -4.0, 0.2)                  # turned left of square
    assert near(w["pitch_deg"], 5.0, 0.3)
    assert near(f["height_m"], 0.11, 0.002) and near(f["pitch_deg"], 5.0, 0.3) and near(f["roll_deg"], 2.0, 0.2)
    assert near(f["height_wall_pitch_m"], 0.11, 0.002)


def test_leaned_back_hood_one_floor_row():
    """The recording says the sensor is level; it leans back 15 degrees (the next hood). The second pass re-sorts
    the rows, and with one all-floor row left the height comes from that row and the wall's pitch."""
    rec = tc.synth(wall=1.0, pitch=15.0)
    assert rec["pitch_deg"] == pc.TOF_PITCH_DEG == 0.0
    res = tc.analyse(rec)
    f = res["floor_num"]
    assert near(res["wall_num"]["pitch_deg"], 15.0, 0.3)
    assert f["one_row"] and f["zones"] == 8 and near(f["height_m"], 0.096, 0.002)
    text = tc.report(res)
    assert "one row" in text and "\"tof_pitch_deg\": 15.0" in text


def test_line_of_sight_readings_are_told_apart():
    res = tc.analyse(tc.synth(wall=1.0, model="radial", noise_mm=4.0))
    assert res["model"]["best"] == "radial" and res["model"]["clear"] and res["used_model"] == "radial"
    assert near(res["wall_num"]["dist_m"], 1.0, 0.005)
    assert "LINE OF SIGHT" in tc.report(res)
    axial = tc.analyse(tc.synth(wall=1.0, model="axial", noise_mm=4.0))
    assert axial["model"]["best"] == "axial" and axial["model"]["clear"]


def test_scale():
    res = tc.analyse(tc.synth(wall=1.0, scale=1.05))
    assert near(res["wall_num"]["scale"], 1.05, 0.002)
    assert "5.0 % long" in tc.report(res)
    assert "NOT A MILLIMETRE" in tc.report(tc.analyse(tc.synth(wall=1.0, scale=0.5)))


def test_noisy_blurred_frames_with_the_rover_in_view():
    rec = tc.synth(wall=1.0, height=0.098, pitch=2.0, roll=1.0, yaw=3.0, noise_mm=3.0, noise_part=0.004, sub=5, own=True)
    res = tc.analyse(rec)
    w, f = res["wall_num"], res["floor_num"]
    assert near(w["dist_m"], 1.0, 0.005) and near(w["pitch_deg"], 2.0, 0.5) and near(w["yaw_deg"], 3.0, 0.5)
    assert near(f["height_m"], 0.098, 0.004) and near(f["pitch_deg"], 2.0, 1.5)
    assert res["own"] == [62, 63] and 55 in res["beside"]
    assert not set(res["floor"].used) & (set(res["own"]) | set(res["beside"]))
    n = res["noise"]
    assert n["on"] == "wall" and 5.5 < n["sigma_mm"] < 8.5        # 3 mm + 0.4 % of about 1.02 m = 7.1 mm


def test_floor_only():
    res = tc.analyse(tc.synth(wall=None, height=0.096, pitch=-3.0, noise_mm=1.0))
    assert "wall_num" not in res
    f = res["floor_num"]
    assert near(f["height_m"], 0.096, 0.003) and near(f["pitch_deg"], -3.0, 0.7)
    assert not res["model"]["clear"] and res["used_model"] == "axial"
    text = tc.report(res)
    assert "floor only" in text and "\"tof_height_m\"" in text


def test_upside_down_frame_is_caught():
    rec = tc.synth(wall=1.0)                              # made for the "hv" mounting
    res = tc.analyse(rec, flip="h")                       # ... read as if only mirrored
    assert res["up_down"] == "flipped"
    text = tc.report(res)
    assert "upside down" in text and "--flip \"hv\"" in text and "fix the flip first" in text


def test_spread_and_strays():
    rec = tc.synth(wall=1.0, noise_mm=5.0, frames=150)
    rec["tof"][10][1][0] = 300                            # one wild reading in one zone
    st = tc.zone_stats(tc.oriented(rec))
    wall = [s for s in st[:32]]
    assert all(3.5 < s.sigma < 6.5 for s in wall)
    assert sum(s.strays for s in st) >= 1
    assert all(s.share == 1.0 for s in wall)


def test_timing_counts_repeated_frames():
    rec = tc.synth(wall=1.0, noise_mm=3.0, frames=10)
    rec["tof"][4][1] = list(rec["tof"][3][1])
    t = tc.timing(rec["tof"])
    assert t == {"frames": 10, "gap_ms": 200, "gap_max_ms": 200, "repeats": 1}


def test_several_distances_give_scale_and_offset():
    results = []
    for d in (0.5, 1.0, 1.5):
        rec = tc.synth(wall=d, scale=1.02)
        for row in rec["tof"]:                            # and every reading 10 mm long
            row[1] = [v + 10 if v < pc.TOF_NONE_MM else v for v in row[1]]
        results.append(tc.analyse(rec))
    both = tc.combine(results)
    assert near(both["scale"], 1.02, 0.003) and near(both["offset_mm"], 10.0, 2.0)
    assert tc.combine(results[:1]) is None


def test_side_of():
    base = tc.oriented(tc.synth(wall=2.0, frames=1))[0]
    left, right = list(base), list(base)
    for r in range(1, 5):
        for c in (0, 1):
            left[r * 8 + c] = 300
            right[r * 8 + 7 - c] = 300
    assert tc.side_of(left) == "left" and tc.side_of(right) == "right"
    assert tc.side_of(base) == ""                         # the far wall and the floor are not a hand


def test_stillness():
    row = lambda gz: [0, 1.0, -0.5, 0, 0, 0, 1000, 0, 0, gz]  # noqa: E731
    still = tc.stillness([row(-0.6 + 0.2 * (k % 3)) for k in range(100)] + [row(16.0)])   # one torn gyro read
    assert still["gz_swing_dps"] < tc.STILL_DPS and still["roll_deg"] == 1.0 and still["pitch_deg"] == -0.5
    moved = tc.stillness([row(8.0 * (k % 4 - 1.5)) for k in range(100)])
    assert moved["gz_swing_dps"] > tc.STILL_DPS
    assert tc.stillness([]) is None


def test_own_body_under_the_sensors_minimum():
    """The zone on the rover's nose reads 9 to 38 mm, half of it under TOF_MIN_MM: still the rover."""
    rec = tc.synth(wall=1.0, noise_mm=2.0)
    for k, row in enumerate(rec["tof"]):
        frame = pc.orient(row[1], rec["flip"])
        frame[62] = 9 + k % 30
        row[1] = pc.orient(frame, rec["flip"])
    res = tc.analyse(rec)
    assert res["own"] == [62] and 63 in res["beside"] and 63 not in res["floor"].used


def test_leaned_back_hood_in_the_open():
    """One floor row, no wall: no fit, but the height at the assumed lean, the lean at the assumed height, the
    noise and the rover's spill into the zone beside its nose all still come out."""
    rec = tc.synth(wall=None, height=0.090, pitch=14.0, noise_mm=6.0, own=True)
    rec["pitch_deg"] = 15.0                               # what the Deck is told
    for k, row in enumerate(rec["tof"]):
        if k % 4 == 0:                                    # the nose shows in the zone beside it, one frame in four
            frame = pc.orient(row[1], rec["flip"])
            frame[61] = 15
            row[1] = pc.orient(frame, rec["flip"])
    res = tc.analyse(rec)
    f = res["floor_num"]
    assert f["one_row"] and f["no_wall"] and "wall_num" not in res
    # truth: 90 mm at 14 deg. Read as 15 deg it must come out lower; read as 96 mm, leaning less.
    assert 0.080 < f["height_m"] < 0.090 and 12.0 < f["pitch_at_nominal_height_deg"] < 14.0
    assert near(res["spill"][61], 0.25, 0.02)
    assert res["noise"]["on"] == "floor" and 4.0 < res["noise"]["sigma_mm"] < 8.0
    text = tc.report(res)
    assert "cannot be told apart" in text and "r7c5 in 25 % of frames" in text and "Nothing yet" in text


def test_zone_flipping_between_floor_and_wall_is_left_out():
    rec = tc.synth(wall=1.0, noise_mm=3.0)
    for k, row in enumerate(rec["tof"]):                  # a floor zone that reads the foot of the wall every other frame
        frame = pc.orient(row[1], rec["flip"])
        frame[59] = 480 if k % 2 else 900
        row[1] = pc.orient(frame, rec["flip"])
    res = tc.analyse(rec)
    assert res["unsteady"] == [59] and 59 not in res["floor"].used and 59 not in res["floor"].dropped
    assert near(res["floor_num"]["height_m"], 0.096, 0.003)
    assert "two surfaces" in tc.report(res)


def test_assumed_pitch_can_be_overridden():
    rec = tc.synth(wall=None, height=0.096, pitch=13.5)   # one floor row, in the open, recorded as "15 degrees"
    rec["pitch_deg"] = 15.0
    assert tc.analyse(rec)["floor_num"]["height_m"] < 0.090
    assert near(tc.analyse(rec, pitch=13.5)["floor_num"]["height_m"], 0.096, 0.001)


def test_too_few_frames():
    try:
        tc.analyse(tc.synth(frames=3))
    except ValueError as e:
        assert "too few" in str(e)
    else:
        raise AssertionError("no error")


def test_report_json_is_writable():
    import json
    res = tc.analyse(tc.synth(wall=1.0, noise_mm=2.0, own=True))
    blob = json.loads(json.dumps(tc.to_json(res)))
    assert len(blob["zones"]) == 64 and blob["wall_fit"]["used"] and "0" in blob["wall_fit"]["res_mm"]


def test_synth_matches_the_decks_geometry():
    """A level sensor 96 mm up: the floor rows read what deck/perception.py expects, and it sorts them as floor."""
    frame = tc.oriented(tc.synth(wall=None, frames=1))[0]
    for row, metres in ((7, 0.195), (6, 0.283), (5, 0.483)):
        assert near(frame[row * 8 + 3] / 1000.0, metres, 0.002)
    zones = pc.tof_zones(frame)
    assert all(zones[i].kind == "floor" for i in range(40, 64))


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"{len(tests)} checks passed")
