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


TRIGGER_ON = 0.1   # the trigger must be past this to drive; letting go stops
# The slowest the wheels can be asked to go and still start: wheels up, all four start at T:1 0.045 (23/255 duty, bench
# 2026-12-17), which is 0.077 m/s at the kinematics' 0.85 m/s per T:1 0.5. On the floor it will take more ⚠️.
START_V = 0.08     # m/s
# Spins are different: on the floor the tyres must scrub sideways. Gyro spin sweeps on flat rug carpet (2026-12-18): no
# rotation at all below about 41-45 % PWM (T:1 0.21-0.23), breaking loose at about 45 % in both directions; a spin
# already going stalls at about 40 %; 66 % turned about 70 deg/s, 70 % about 80-100 deg/s. So the first touch of the
# trigger asks for 6.0 rad/s (T:1 0.22, 44 %): just at breakaway, and the whole trigger is a usable spin. Hard floor
# will likely break loose lower, so the first touch may spin there ⚠️ (not measured).
START_W = 6.0      # rad/s (wheels 0.375 m/s each way on the 0.125 m track; was 1.3, the wheels-up start)


# The Deck's trigger reads smoothly over its whole travel (logged 2026-12-18: a slow squeeze rose evenly 0.1 -> 0.5 ->
# 0.9 over 1.8 s, no early jump to full), but the travel is only a few mm, so a straight-line throttle felt "too tight":
# every mm was a big step in speed. TRIGGER_EXPO bends it so the first half of the pull covers the slow end finely
# (half squeezed = a quarter of the way from start to top speed) and the top end comes in the last part of the pull.
TRIGGER_EXPO = 2.0

# Overdrive (2026-12-18, user's idea): the last OD_ZONE of the trigger's travel is a special zone. Normally it just holds
# the configured top speed. After OD_ARM_S of driving straight forward, pushing the trigger into the zone kicks in
# overdrive: up to OD_FACTOR x the top speed at the end of the pull (never past full PWM, OD_TOP_MS), eased in at
# OD_ACCEL. Turning, backing, letting go, B or easing out of the zone drops it at once; it re-arms after another
# OD_ARM_S straight. A trigger already in the zone when it arms must ease out and push in again: no surprise kick.
OD_ZONE = 0.15           # the top 15 % of the trigger
OD_ARM_S = 4.0           # s of straight forward driving before the zone becomes overdrive
OD_FACTOR = 2.0          # overdrive top = this x the configured top speed (0.30 -> 0.60 m/s, about 70 % PWM)
OD_TOP_MS = 0.85         # m/s: full PWM (T:1 0.5), the most there is
OD_ACCEL = 0.75          # m/s^2 per wheel while overdrive eases in (0.30 -> 0.60 m/s in 0.4 s)
OD_FULL = 1.0 - OD_ZONE  # trigger value where the normal range ends


def squeeze_frac(trig: float) -> float:
    """The throttle for a trigger value: 0 at first touch (and below), 1 at the start of the overdrive zone and above,
    curved by TRIGGER_EXPO."""
    if trig < TRIGGER_ON:
        return 0.0
    return min(1.0, (trig - TRIGGER_ON) / (OD_FULL - TRIGGER_ON)) ** TRIGGER_EXPO


def od_frac(trig: float) -> float:
    """How far into the overdrive zone the trigger is: 0 at its start (and below), 1 fully squeezed."""
    return max(0.0, min(1.0, (trig - OD_FULL) / OD_ZONE))


class Overdrive:
    """Watches the driving and says when overdrive is armed and engaged; step() returns the speed to ask for."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.since: Optional[float] = None   # when straight forward driving began
        self.armed = False
        self.on = False
        self._in_zone = True                 # as if already in the zone: arming never engages by itself

    def step(self, v: float, w: float, trig: float, now: float, linear_max: float) -> float:
        if not (v > 0.0 and w == 0.0):      # straight forward only (within the stick's snap to straight)
            self.reset()
            return v
        if self.since is None:
            self.since = now
        self.armed = now - self.since >= OD_ARM_S
        in_zone = trig >= OD_FULL
        if self.armed and in_zone and not self._in_zone:
            self.on = True                   # pushed into the zone after arming
        if not in_zone:
            self.on = False
        self._in_zone = in_zone
        if self.on:
            top = min(OD_TOP_MS, max(linear_max, OD_FACTOR * linear_max))
            return linear_max + (top - linear_max) * od_frac(trig)
        return v


def point_and_squeeze(lx: float, ly: float, trig: float, linear_max: float, angular_max: float,
                      dz: float = 0.3, snap_deg: float = 25.0, v_start: float = START_V,
                      w_start: float = START_W) -> Tuple[float, float]:
    """One-handed: the trigger is the throttle, the left stick only points the way.

    Up = forward, down = back, left/right = spin on the spot, diagonals = curves. How far the stick is pushed does not
    matter, only where it points. Pointing within snap_deg of straight up/down or straight sideways gives exactly
    straight or exactly a spin, so a crooked thumb still drives straight. Between the two the drive blends smoothly
    from straight to spin (an S-curve with no step at either edge, so rolling the thumb round eases into the turn
    instead of kicking into it; until 2026-12-18 it jumped at the snap edge). Stick centred or trigger released: stop.
    The first touch of the trigger asks for v_start / w_start (just enough to turn the wheels, capped at the maximum),
    rising to the maximum fully squeezed, so no part of the trigger's travel does nothing.
    """
    mag = math.hypot(lx, ly)
    if trig < TRIGGER_ON or mag < dz:
        return 0.0, 0.0
    k = squeeze_frac(trig)
    v_mag = min(linear_max, v_start) + max(0.0, linear_max - v_start) * k
    w_mag = min(angular_max, w_start) + max(0.0, angular_max - w_start) * k
    fwd, turn = -ly, -lx                        # stick up is -1; left is +w (counter-clockwise)
    off = math.degrees(math.atan2(abs(turn), abs(fwd)))        # 0 = straight up or down, 90 = straight sideways
    s = min(1.0, max(0.0, (off - snap_deg) / (90.0 - 2.0 * snap_deg)))
    s = s * s * (3.0 - 2.0 * s)                 # smoothstep: 0 = straight, 1 = spin, flat at both ends
    v = math.copysign(1.0, fwd) * (1.0 - s) * v_mag
    w = math.copysign(1.0, turn) * s * w_mag
    return v + 0.0, w + 0.0                     # + 0.0 turns -0.0 into 0.0


HALF_TRACK = 0.0625   # m, half the firmware's 0.125 m track
ACCEL = 1.5           # m/s^2 per wheel: 0 to 0.30 m/s in 0.2 s, 0 to a 9 rad/s spin in about 0.4 s
GLIDE_S = 0.3         # s: letting go (or centring the stick) ramps the wheels to a stop over this long


class Smoother:
    """Eases the wheels toward what the driver asks for, so speed and manoeuvre changes glide instead of stepping.

    Works on the two wheel speeds, which is what the motors feel: going from straight into a spin, from forward into
    reverse, or from a light squeeze to a hard one, each wheel changes by at most ACCEL per second. A target of zero
    (trigger let go, stick centred) glides to a stop over GLIDE_S from wherever the wheels were. Hard stops (B, no
    link, paused) must not come through here: call reset() and send zero.
    """

    def __init__(self, accel: float = ACCEL, glide_s: float = GLIDE_S, half_track: float = HALF_TRACK):
        self.accel, self.glide_s, self.ht = accel, glide_s, half_track
        self.reset()

    def reset(self) -> None:
        self.l = self.r = 0.0
        self._glide: Optional[Tuple[float, float]] = None
        self._t: Optional[float] = None

    def seed(self, left: float, right: float) -> None:
        """Carry on from these wheel speeds (m/s), e.g. where a gyro-held spin left them."""
        self.l, self.r, self._glide = left, right, None

    @staticmethod
    def _toward(x: float, target: float, step: float) -> float:
        return target if abs(target - x) <= step else x + math.copysign(step, target - x)

    def step(self, v: float, w: float, now: float, accel: Optional[float] = None) -> Tuple[float, float]:
        """accel: a gentler ease for this step (overdrive coming in); slowing down always uses the normal accel."""
        dt = 0.0 if self._t is None else min(0.1, max(0.0, now - self._t))   # a stalled frame must not leap
        self._t = now
        if v == 0.0 and w == 0.0:
            if self._glide is None:
                self._glide = (abs(self.l), abs(self.r))
            gl, gr = self._glide
            self.l = self._toward(self.l, 0.0, gl / self.glide_s * dt)
            self.r = self._toward(self.r, 0.0, gr / self.glide_s * dt)
        else:
            self._glide = None
            tl, tr = v - w * self.ht, v + w * self.ht
            up = accel if accel is not None else self.accel
            self.l = self._toward(self.l, tl, (up if abs(tl) > abs(self.l) else self.accel) * dt)
            self.r = self._toward(self.r, tr, (up if abs(tr) > abs(self.r) else self.accel) * dt)
        return (self.l + self.r) / 2.0, (self.r - self.l) / (2.0 * self.ht)


def trigger01(raw: float) -> float:
    """SDL triggers read -1 at rest and +1 fully pressed."""
    return max(0.0, min(1.0, (raw + 1.0) / 2.0))


def speed_scale(rt: float) -> float:
    """The speed fraction sticks_to_twist applies for a trigger value 0..1."""
    return 0.35 + 0.65 * max(0.0, min(1.0, rt))


# ---- Spins held on the gyro (2026-12-18). Open loop, a carpet spin sits still until about 45 % PWM, then breaks loose
# and whips round, then grabs again (stick-slip; spin sweeps above). Instead the spin asks for a turn rate in deg/s and
# the power is set from the gyro's gz: feed-forward from the sweep, plus a PI correction. Numbers are T:1 units (0.5 =
# 100 % PWM) and deg/s. The gains were evolved on the real rug carpet by deck/spin_tune.py (2026-12-18: 85 spins, 20
# and 55 deg/s, left and right in turn; smoothness score, lower is better, 0.91 for the hand-set gains, 0.43 for these
# averaged over repeats, and no start-up overshoot in any of their trials). Hard floor not tuned ⚠️.
SPIN_DPS_PER_RADS = 70.0 / 9.0   # the 9.0 rad/s maximum the user chose spun about 70 deg/s on rug carpet
SPIN_MIN_DPS = 15.0              # first touch of the trigger: a slow, steady turn
SPIN_RAMP_DPS2 = 153.0           # the asked-for rate eases at this: 0 to 70 deg/s in about 0.45 s, and back (evolved)
SPIN_HOLD = 0.201                # T:1 where a carpet spin already going stalls (sweep: about 40 %; evolved 0.201)
SPIN_FF = 0.00158                # T:1 per deg/s above SPIN_HOLD (sweep: 1/580 = 0.00172; evolved)
SPIN_KP = 0.00097                # T:1 per deg/s of error (evolved; hand-set 0.0008)
SPIN_KI = 0.0056                 # T:1 per deg of accumulated error (evolved; hand-set 0.004)
SPIN_I_MAX = 0.12
SPIN_U_MAX = 0.40                # never more than 80 % PWM
SPIN_GZ_STALE_S = 0.5            # no fresh gyro reading for this long: stop
SPIN_KD = 0.0                    # T:1 per (deg/s per s) of measured rate change; the evolution drove it to ~0
# Break-loose reset (2026-12-18): while the tyres are stuck the integral winds up, and when they break loose that stored
# power whipped slow spins to 2-3x the asked-for rate (carpet round 2: every controller did it now and then). So the
# moment gz shows the rover moving (SPIN_LOOSE_DPS), the integral is cut to at most SPIN_DROP.
SPIN_LOOSE_DPS = 6.0
SPIN_DROP = -0.02                # on a simulated whippy carpet: peak 1.69x the asked-for rate without, 1.29x with
# Clockwise spins were rougher on carpet (236 spins: at 20 deg/s median score 1.17 vs 0.76 and stalled 17 % vs 3 % of
# the time; at 55 deg/s 0.47 vs 0.23). The back-right motor is the stiffest (wheels-up start test). So a clockwise spin
# gets its own extra hold power.
SPIN_CW = 0.015
SPIN_GAINS = {"hold": SPIN_HOLD, "ff": SPIN_FF, "kp": SPIN_KP, "ki": SPIN_KI, "kd": SPIN_KD, "ramp": SPIN_RAMP_DPS2,
              "drop": SPIN_DROP, "cw": SPIN_CW}
# One set per floor. Carpet: the gains above (evolved on rug carpet; the break-loose drop and the clockwise extra were
# added after and are not yet tried on real carpet ⚠️). Laminate: evolved on bare laminate by deck/spin_tune.py
# (2026-12-18, 144 spins; mean score 0.55 over 8 spins against 1.21 for the carpet set there; worst start-up 1.6x the
# asked-for rate instead of 3-4x). Laminate breaks loose easily, so it wants about half the feed-forward, a hard cut
# of the stored power at break-loose and the slowest ease-in; no clockwise extra. ramp and drop sat at the edge of the
# search range, so a wider search may do better.
SPIN_FLOORS = {
    "carpet": SPIN_GAINS,
    "laminate": {"hold": 0.1675, "ff": 0.000688, "kp": 0.00104, "ki": 0.01266, "kd": 0.0, "ramp": 80.0,
                 "drop": -0.0582, "cw": 0.0005},
}
FLOOR_CHOICES = ("auto", "carpet", "laminate")

# Floor detection (2026-12-18): the power a spin needs to keep going, once it has settled, with the part that buys the
# measured rate taken out (mean |u| - 0.0017 x mean |gz|). Over all tuning spins: carpet p10-p90 0.226-0.304, median
# 0.27; laminate 0.114-0.17, median 0.14. One spin is enough; the app still waits for 2 of the last 3 to agree.
FLOOR_SPLIT = 0.20
HOLD_RATE_FF = 0.0017


def floor_from_hold(hold: float) -> str:
    return "carpet" if hold > FLOOR_SPLIT else "laminate"


# Curves held on the gyro: while driving, the turn asked for (w, rad/s) is expected to give CURVE_K[floor] deg/s of
# real turn per rad/s; a PI on gz trims the left/right difference around the open-loop command to hold that, so
# the curve keeps the open-loop feel but stops lurching. None: that floor's curves stay open loop (not yet measured).
CURVE_K = {"carpet": None, "laminate": None}
CURVE_KP = 0.001                 # T:1 per deg/s of turn error
CURVE_KI = 0.005
CURVE_C_MAX = 0.12               # the most the trim may add to one side and take from the other


class CurveLoop:
    """Trims a curve's left/right difference so the gyro's turn rate matches target_dps. Returns c: add to R, take
    from L (T:1 units)."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.i = 0.0
        self.c = 0.0
        self._t: Optional[float] = None

    def step(self, target_dps: float, gz: Optional[float], gz_age: float, now: float) -> float:
        dt = 0.0 if self._t is None else min(0.1, max(0.0, now - self._t))
        self._t = now
        if not target_dps or gz is None or gz_age > SPIN_GZ_STALE_S:
            self.reset()
            return 0.0
        err = target_dps - gz                    # deg/s, + = should turn more counter-clockwise
        self.i = max(-CURVE_C_MAX, min(CURVE_C_MAX, self.i + CURVE_KI * err * dt))
        self.c = max(-CURVE_C_MAX, min(CURVE_C_MAX, CURVE_KP * err + self.i))
        return self.c


def spin_target_dps(w: float, trig: float, angular_max: float) -> float:
    """The turn rate (deg/s, + = counter-clockwise) a spin asks for: SPIN_MIN_DPS at first touch of the trigger,
    angular_max x SPIN_DPS_PER_RADS fully squeezed. 0 when w is 0."""
    if w == 0.0:
        return 0.0
    top = max(SPIN_MIN_DPS, angular_max * SPIN_DPS_PER_RADS)
    return math.copysign(SPIN_MIN_DPS + (top - SPIN_MIN_DPS) * squeeze_frac(trig), w)


class SpinLoop:
    """Holds a spin at the asked-for rate using the gyro: returns the T:1 value for the right wheels (left = minus it)."""

    def __init__(self, gains: Optional[dict] = None):
        self.g = dict(SPIN_GAINS, **(gains or {}))   # deck/spin_tune.py evolves these on the real carpet
        self.holds: list = []                        # one settled hold-power estimate per spin (floor detection)
        self._samples: list = []
        self._reached: Optional[float] = None
        self.reset()

    def _finish(self) -> None:
        """End of a spin: turn the settled samples into one hold-power estimate."""
        s, self._samples, self._reached = self._samples, [], None
        if len(s) >= 8:
            u = sum(a for a, _ in s) / len(s)
            rate = sum(b for _, b in s) / len(s)
            self.holds.append(round(u - HOLD_RATE_FF * rate, 4))

    def reset(self) -> None:
        if getattr(self, "_samples", None):
            self._finish()
        self.cur = 0.0        # the eased target, deg/s
        self.i = 0.0
        self.u = 0.0
        self._t: Optional[float] = None
        self._gz: Optional[float] = None
        self.moving = False

    @property
    def active(self) -> bool:
        return self.cur != 0.0

    def step(self, target_dps: float, gz: Optional[float], gz_age: float, now: float) -> float:
        dt = 0.0 if self._t is None else min(0.1, max(0.0, now - self._t))
        self._t = now
        if target_dps and self.cur and math.copysign(1.0, target_dps) != math.copysign(1.0, self.cur):
            target_dps = 0.0                     # reversing: ease to zero first
        g = self.g
        step = g["ramp"] * dt
        self.cur = target_dps if abs(target_dps - self.cur) <= step else self.cur + math.copysign(step, target_dps - self.cur)
        if self.cur == 0.0 or gz is None or gz_age > SPIN_GZ_STALE_S:
            stale = self.cur != 0.0
            self.reset()
            self._t = None if stale else now     # stale gyro: start again from zero next time
            return 0.0
        s = math.copysign(1.0, self.cur)
        err = abs(self.cur) - s * gz             # + = turning too slowly
        self.i = max(-SPIN_I_MAX, min(SPIN_I_MAX, self.i + g["ki"] * err * dt))
        if not self.moving and s * gz > SPIN_LOOSE_DPS:
            self.moving = True                   # just broke loose: throw away the power stored while stuck
            self.i = min(self.i, g["drop"])
        elif self.moving and s * gz < 2.0:
            self.moving = False                  # stuck again
        rate_change = 0.0 if self._gz is None or dt <= 0 else s * (gz - self._gz) / dt
        self._gz = gz
        if abs(self.cur) == abs(target_dps):
            self._reached = self._reached or now
        else:
            self._finish()                       # the settled part (if any) is over: one estimate from it
        u = g["hold"] + (g["cw"] if s < 0 else 0.0) + g["ff"] * abs(self.cur) + g["kp"] * err + self.i - g["kd"] * rate_change
        self.u = s * max(0.0, min(SPIN_U_MAX, u))
        if self._reached and now - self._reached >= 0.6 and s * gz > 0.5 * abs(self.cur):
            self._samples.append((abs(self.u), s * gz))
        return self.u
