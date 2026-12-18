"""Pure gamepad mapping helpers (no pygame, no side effects). Shared by teleop_gamepad.py and deck/rover_deck.py."""
from typing import Optional, Tuple

# Raw axis and button indices differ by pad, driver and OS. Prefer layout_from_sdl(): SDL's game-controller database
# names every input of a known pad. These tables are only the fallback for a pad SDL does not know.
LAYOUTS = {
    # Linux xpad driver (an Xbox 360 pad). NOT the Steam Deck: SDL opens the Deck's own controls through its HIDAPI
    # driver, with a different numbering (RB is button 10 there; button 5 is the Steam button). Measured 2026-12-18.
    "linux": {"lx": 0, "ly": 1, "rx": 3, "ry": 4, "lt": 2, "rt": 5,
              "a": 0, "b": 1, "x": 2, "y": 3, "lb": 4, "rb": 5, "back": 6, "start": 7},
    # Windows XInput.
    "windows": {"lx": 0, "ly": 1, "rx": 2, "ry": 3, "lt": 4, "rt": 5,
                "a": 0, "b": 1, "x": 2, "y": 3, "lb": 4, "rb": 5, "back": 6, "start": 7},
}

# SDL game-controller names -> the short names used here.
SDL_NAMES = {"a": "a", "b": "b", "x": "x", "y": "y", "back": "back", "start": "start",
             "leftshoulder": "lb", "rightshoulder": "rb", "dpup": "up", "dpdown": "down", "dpleft": "left",
             "dpright": "right", "leftx": "lx", "lefty": "ly", "rightx": "rx", "righty": "ry",
             "lefttrigger": "lt", "righttrigger": "rt"}
REQUIRED = ("lx", "ly", "rx", "rt", "a", "b", "rb")


def layout_from_sdl(mapping: dict) -> Optional[dict]:
    """Turn SDL's controller mapping ({"rightshoulder": "b10", "rightx": "a2", ...}) into a layout dict.

    Only plain button ("bN") and full-axis ("aN") entries are used; hats, half axes and inverted axes are skipped.
    Returns None when an input the rover needs is missing, so the caller falls back to LAYOUTS.
    """
    out: dict = {}
    for sdl, ours in SDL_NAMES.items():
        v = str(mapping.get(sdl, ""))
        if len(v) > 1 and v[0] in "ab" and v[1:].isdigit():
            out[ours] = int(v[1:])
    return out if all(k in out for k in REQUIRED) else None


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
