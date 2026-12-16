"""Pure gamepad mapping helpers (no pygame, no side effects). Shared by teleop_gamepad.py and deck/rover_deck.py."""
from typing import Tuple

# Axis and button indices as pygame 2 / SDL reports them. They differ by OS, so check with `teleop_gamepad.py --probe`.
LAYOUTS = {
    # Linux xpad driver and Steam Input's virtual Xbox 360 pad (the Steam Deck).
    "linux": {"lx": 0, "ly": 1, "rx": 3, "ry": 4, "lt": 2, "rt": 5,
              "a": 0, "b": 1, "x": 2, "y": 3, "lb": 4, "rb": 5, "back": 6, "start": 7},
    # Windows XInput.
    "windows": {"lx": 0, "ly": 1, "rx": 2, "ry": 3, "lt": 4, "rt": 5,
                "a": 0, "b": 1, "x": 2, "y": 3, "lb": 4, "rb": 5, "back": 6, "start": 7},
}


def deadzone(x: float, dz: float = 0.15) -> float:
    """Zero inside the dead zone, rescaled so the output still reaches +-1."""
    if abs(x) < dz:
        return 0.0
    return (abs(x) - dz) / (1.0 - dz) * (1.0 if x > 0 else -1.0)


def sticks_to_twist(ly: float, rx: float, rt: float, linear_max: float, angular_max: float,
                    dz: float = 0.15) -> Tuple[float, float]:
    """Stick positions to (v m/s, w rad/s). ly: up is -1. rx: right is +1. rt: trigger, 0..1.

    Positive w is counter-clockwise (left), as in core/wave_rover/kinematics.py.
    """
    scale = 0.35 + 0.65 * max(0.0, min(1.0, rt))
    v = -deadzone(ly, dz) * linear_max * scale
    w = -deadzone(rx, dz) * angular_max * scale
    return v, w


def trigger01(raw: float) -> float:
    """SDL triggers read -1 at rest and +1 fully pressed."""
    return max(0.0, min(1.0, (raw + 1.0) / 2.0))


def speed_scale(rt: float) -> float:
    """The speed fraction sticks_to_twist applies for a trigger value 0..1."""
    return 0.35 + 0.65 * max(0.0, min(1.0, rt))
