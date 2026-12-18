"""Pure gamepad mapping helpers (no pygame, no side effects). Shared by teleop_gamepad.py and deck/rover_deck.py."""
import math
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


TRIGGER_ON = 0.1   # one-hand mode: the trigger must be past this to drive; letting go stops
# The slowest the wheels can be asked to go and still start: wheels up, all four start at T:1 0.045 (23/255 duty, bench
# 2026-12-17), which is 0.077 m/s at the kinematics' 0.85 m/s per T:1 0.5. On the floor it will take more ⚠️.
START_V = 0.08     # m/s
START_W = 1.3      # rad/s: the same wheel speed in a spin on the 0.125 m track (0.08 / 0.0625)


def squeeze_frac(trig: float) -> float:
    """How far the trigger is squeezed past TRIGGER_ON: 0 at first touch (and below), 1 fully squeezed."""
    if trig < TRIGGER_ON:
        return 0.0
    return (min(1.0, trig) - TRIGGER_ON) / (1.0 - TRIGGER_ON)


def point_and_squeeze(lx: float, ly: float, trig: float, linear_max: float, angular_max: float,
                      dz: float = 0.3, snap_deg: float = 25.0, v_start: float = START_V,
                      w_start: float = START_W) -> Tuple[float, float]:
    """One-handed: the trigger is the throttle, the left stick only points the way.

    Up = forward, down = back, left/right = spin on the spot, diagonals = curves. How far the stick is pushed does not
    matter, only where it points. Pointing within snap_deg of straight up/down or straight sideways snaps to exactly
    straight or exactly a spin, so a crooked thumb still drives straight. Stick centred or trigger released: stop.
    The first touch of the trigger asks for v_start / w_start (just enough to turn the wheels, capped at the maximum),
    rising to the maximum fully squeezed, so no part of the trigger's travel does nothing.
    """
    mag = math.hypot(lx, ly)
    if trig < TRIGGER_ON or mag < dz:
        return 0.0, 0.0
    k = squeeze_frac(trig)
    v_mag = min(linear_max, v_start) + max(0.0, linear_max - v_start) * k
    w_mag = min(angular_max, w_start) + max(0.0, angular_max - w_start) * k
    fwd, turn = -ly / mag, -lx / mag            # stick up is -1; left is +w (counter-clockwise)
    snap = math.sin(math.radians(snap_deg))
    if abs(turn) < snap:
        fwd, turn = math.copysign(1.0, fwd), 0.0
    elif abs(fwd) < snap:
        fwd, turn = 0.0, math.copysign(1.0, turn)
    return fwd * v_mag, turn * w_mag


def trigger01(raw: float) -> float:
    """SDL triggers read -1 at rest and +1 fully pressed."""
    return max(0.0, min(1.0, (raw + 1.0) / 2.0))


def speed_scale(rt: float) -> float:
    """The speed fraction sticks_to_twist applies for a trigger value 0..1."""
    return 0.35 + 0.65 * max(0.0, min(1.0, rt))
