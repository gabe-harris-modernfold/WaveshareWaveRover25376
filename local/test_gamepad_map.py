"""Checks for the gamepad mapping and the heartbeat builder. Run: python local/test_gamepad_map.py (or pytest)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.dirname(__file__))

from gamepad_map import START_V, START_W, TRIGGER_ON, layout_from_sdl, point_and_squeeze  # noqa: E402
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
    assert f(-1.0, 0.0, TRIGGER_ON) == (0.0, START_W)
    assert point_and_squeeze(0.0, -1.0, 1.0, 0.05, 1.5) == (0.05, 0.0)   # a maximum below the floor wins


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
