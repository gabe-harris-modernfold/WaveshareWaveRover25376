"""Checks for the gamepad mapping and the heartbeat builder. Run: python local/test_gamepad_map.py (or pytest)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.dirname(__file__))

from gamepad_map import (GLIDE_S, OD_ARM_S, OD_FULL, START_V, START_W, TRIGGER_ON, Overdrive, Smoother,  # noqa: E402
                         layout_from_sdl, point_and_squeeze)
import math  # noqa: E402
from teleop_gamepad import deadzone, sticks_to_twist, trigger01  # noqa: E402
from wave_rover import commands as c  # noqa: E402


def test_deadzone():
    assert deadzone(0.1) == 0.0 and deadzone(-0.14) == 0.0
    assert deadzone(1.0) == 1.0 and deadzone(-1.0) == -1.0
    assert 0.0 < deadzone(0.5) < 0.5


def test_stick_up_drives_forward():
    v, w = sticks_to_twist(ly=-1.0, rx=0.0, rt=1.0, linear_max=0.3, angular_max=1.5)
    assert abs(v - 0.3) < 1e-9 and w == 0.0


def test_stick_down_reverses():
    v, _ = sticks_to_twist(1.0, 0.0, 1.0, 0.3, 1.5)
    assert v < 0


def test_right_stick_right_turns_right():
    _, w = sticks_to_twist(0.0, 1.0, 1.0, 0.3, 1.5)
    assert w < 0   # positive w is counter-clockwise (left)


def test_speed_scale_without_trigger():
    v, _ = sticks_to_twist(-1.0, 0.0, 0.0, 0.3, 1.5)
    assert abs(v - 0.3 * 0.35) < 1e-9


def test_trigger_range():
    assert trigger01(-1.0) == 0.0 and trigger01(1.0) == 1.0 and trigger01(-5.0) == 0.0


def test_heartbeat_rejects_unsafe_values():
    for bad in (-1, 0, 100, 3001):
        try:
            c.heartbeat(bad)
        except ValueError:
            continue
        raise AssertionError(f"heartbeat({bad}) was accepted")
    assert c.heartbeat(1000) == {"T": 136, "cmd": 1000}


# SDL's mapping for the Steam Deck's own controls (HIDAPI driver), as SDL 2.32 reports it on SteamOS. Every entry the
# rover uses was confirmed by pressing the buttons on a real Deck on 2026-12-18.
DECK_SDL = {"a": "b0", "b": "b1", "x": "b2", "y": "b3", "back": "b4", "guide": "b5", "start": "b6", "leftstick": "b7",
            "rightstick": "b8", "leftshoulder": "b9", "rightshoulder": "b10", "dpup": "b11", "dpdown": "b12",
            "dpleft": "b13", "dpright": "b14", "misc1": "b15", "leftx": "a0", "lefty": "a1", "rightx": "a2",
            "righty": "a3", "lefttrigger": "a4", "righttrigger": "a5", "platform": "Linux"}


def test_sdl_layout_for_the_deck():
    m = layout_from_sdl(DECK_SDL)
    assert m["rb"] == 10 and m["lb"] == 9            # not 5: button 5 is the Steam (guide) button on the Deck
    assert m["rx"] == 2 and m["ly"] == 1 and m["rt"] == 5
    assert (m["back"], m["start"]) == (4, 6)
    assert (m["up"], m["down"], m["left"], m["right"]) == (11, 12, 13, 14)


def test_sdl_layout_skips_hats_and_needs_the_drive_inputs():
    xbox = {"a": "b0", "b": "b1", "rightshoulder": "b5", "leftx": "a0", "lefty": "a1", "rightx": "a3",
            "righttrigger": "a5", "dpup": "h0.1", "lefttrigger": "+a2"}
    m = layout_from_sdl(xbox)
    assert m["rb"] == 5 and "up" not in m and "lt" not in m
    assert layout_from_sdl({"a": "b0"}) is None


def test_point_and_squeeze():
    f = lambda lx, ly, t: point_and_squeeze(lx, ly, t, 0.3, 1.5)  # noqa: E731
    assert f(0.0, -1.0, 1.0) == (0.3, 0.0)                 # up, full squeeze: full forward
    assert f(0.0, -0.4, 1.0) == (0.3, 0.0)                 # how far the stick goes does not matter
    assert f(0.25, -0.9, 1.0) == (0.3, 0.0)                # within 25 degrees of up: snaps straight
    assert f(0.0, 1.0, 1.0) == (-0.3, 0.0)                 # down: back
    assert f(-1.0, 0.1, 1.0) == (0.0, 1.5)                 # left: spin counter-clockwise
    v, w = f(-0.7, -0.7, 1.0)
    assert v > 0 and w > 0                                 # up-left: curve left
    assert f(0.0, -1.0, 0.05) == (0.0, 0.0)                # trigger barely touched: stop
    assert f(0.1, 0.1, 1.0) == (0.0, 0.0)                  # stick centred: stop
    assert f(0.0, -1.0, TRIGGER_ON) == (START_V, 0.0)       # first touch: just enough to start the wheels
    assert f(-1.0, 0.0, TRIGGER_ON) == (0.0, 1.5)          # spin start above this maximum: the maximum wins
    assert point_and_squeeze(-1.0, 0.0, TRIGGER_ON, 0.3, 9.0) == (0.0, START_W)   # first touch: spin at breakaway
    assert point_and_squeeze(0.0, -1.0, 1.0, 0.05, 1.5) == (0.05, 0.0)   # a maximum below the floor wins
    assert f(0.7071, -0.7071, 1.0) == (0.15, -0.75)                    # 45 degrees: half and half


def test_trigger_is_curved_for_fine_slow_control():
    half = TRIGGER_ON + (OD_FULL - TRIGGER_ON) / 2.0       # half way between first touch and the overdrive zone
    v, _ = point_and_squeeze(0.0, -1.0, half, 0.3, 9.0)
    assert abs(v - (START_V + (0.3 - START_V) * 0.25)) < 1e-9   # half the pull: a quarter of the way to top speed
    prev = START_V                                         # first touch
    for i in range(1, 101):                                # and it still rises steadily, with no step, to the top
        v, _ = point_and_squeeze(0.0, -1.0, TRIGGER_ON + (OD_FULL - TRIGGER_ON) * i / 100, 0.3, 9.0)
        assert prev < v <= 0.3 and v - prev < 0.3 * 0.025, (i, v, prev)
        prev = v
    assert prev == 0.3
    assert point_and_squeeze(0.0, -1.0, 1.0, 0.3, 9.0)[0] == 0.3            # the zone holds top speed until overdrive


def test_overdrive_needs_4_s_straight_and_a_fresh_push():
    od, t = Overdrive(), 0.0

    def go(trig, secs, v=0.3, w=0.0):
        nonlocal t
        out = None
        for _ in range(int(secs * 60)):
            t += 1 / 60
            out = od.step(v, w, trig, t, 0.3)
        return out

    assert go(1.0, OD_ARM_S - 0.1) == 0.3 and not od.armed               # full squeeze, not yet 4 s: top speed only
    assert go(1.0, 0.5) == 0.3 and od.armed and not od.on                 # armed while held in the zone: no kick
    assert go(0.8, 0.2) == 0.3 and not od.on                              # ease out of the zone...
    assert abs(go(1.0, 0.1) - 0.6) < 1e-9 and od.on                       # ...push in again: overdrive, 2 x top
    mid = go(OD_FULL + 0.075, 0.1)
    assert 0.3 < mid < 0.6 and od.on                                      # half into the zone: half the boost
    assert go(1.0, 0.1, v=0.2, w=1.0) == 0.2 and not od.on and not od.armed   # a turn drops it and disarms
    assert go(1.0, 1.0) == 0.3 and not od.armed                           # straight again: 4 s more to re-arm
    od2 = Overdrive()
    for i in range(int((OD_ARM_S + 0.5) * 60)):
        od2.step(0.3, 0.0, 0.5, i / 60, 0.3)                              # cruising below the zone for 4.5 s
    assert od2.armed and od2.step(0.3, 0.0, 1.0, OD_ARM_S + 0.6, 0.3) > 0.3   # then into the zone: kicks in
    assert Overdrive().step(-0.3, 0.0, 1.0, 10.0, 0.3) == -0.3            # never backwards


def test_smoother_eases_overdrive_in_gently_but_slows_at_full_rate():
    s, t = Smoother(), 0.0
    s.seed(0.3, 0.3)
    for _ in range(6):                                                    # 0.1 s at 0.75 m/s^2: +0.075
        t += 1 / 60
        v, _ = s.step(0.6, 0.0, t, accel=0.75)
    assert abs(v - 0.3 - 0.75 * 5 / 60) < 1e-6, v                       # (the first step has no dt)
    for _ in range(2):
        t += 1 / 60
        v2, _ = s.step(0.3, 0.0, t, accel=0.75)                           # dropping back uses the full 1.5 m/s^2
    assert abs((v - v2) - 1.5 * 2 / 60) < 1e-6, (v, v2)


def test_rolling_the_thumb_round_has_no_steps():
    prev = None
    for deg in range(0, 361):                              # a full circle of the stick, 1 degree at a time
        a = math.radians(deg)
        v, w = point_and_squeeze(math.sin(a), -math.cos(a), 1.0, 0.3, 9.0)
        if prev is not None:
            assert abs(v - prev[0]) <= 0.3 * 0.06 and abs(w - prev[1]) <= 9.0 * 0.06, (deg, v, w, prev)
        prev = v, w


def test_smoother_eases_and_glides():
    s = Smoother()
    t = 0.0
    s.step(0.3, 0.0, t)
    for _ in range(6):                                     # 0.1 s at 60 Hz: halfway to 0.30 m/s
        t += 1 / 60
        v, w = s.step(0.3, 0.0, t)
    assert abs(v - 0.15) < 1e-9 and w == 0.0
    for _ in range(6):
        t += 1 / 60
        v, w = s.step(0.3, 0.0, t)
    assert abs(v - 0.3) < 1e-9
    n = 0
    while (v, w) != (0.0, 0.0):                            # target zero: glide down over GLIDE_S
        t += 1 / 60
        n += 1
        v, w = s.step(0.0, 0.0, t)
        assert v >= 0.0
    assert abs(n / 60 - GLIDE_S) <= 1.5 / 60, n
    s.step(0.3, 0.0, t + 5.0)                              # a 5 s stall does not leap: at most 0.1 s of change
    assert abs(s.l - 0.15) < 1e-9
    s.reset()
    assert (s.l, s.r) == (0.0, 0.0)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
