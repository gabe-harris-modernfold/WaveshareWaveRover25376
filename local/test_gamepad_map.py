"""Checks for the gamepad mapping and the heartbeat builder. Run: python local/test_gamepad_map.py (or pytest)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.dirname(__file__))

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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
