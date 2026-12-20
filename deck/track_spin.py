"""Tracking spin for the Rover Deck's SCOPE page: the rover looks for a person and puts itself where it measures best.

Switched on and off by a tap on the CONTACT card. It works in **bursts**, one every PERIOD_S, and stands still in
between: the radar is not believed while the rover moves and for RAD_SETTLE_S after, and the thermal and ToF
backgrounds are learned afresh after every move (person_track), so a rover that kept moving would measure nothing.

One burst, never longer than BURST_MAX_S:

1. **Turn.** A person being tracked (person_track's bearing, from the thermal blob or the ToF): turn on the spot
   until they are on the nose, where the ToF, the thermal array and the radar beam all overlap. Nobody tracked: turn
   toward where the track was last seen, else one SEARCH_DEG step, always the same way round, so eight bursts look
   all the way round.
2. **Look.** Stand still SETTLE_S, so the sensors have a fresh parked reading. Still off the nose: one more turn.
3. **Creep.** Only with two sensors agreeing (TRACKING or better), the person within CREEP_AIM_DEG of the nose and
   a range from the ToF: drive straight toward RANGE_GOAL_M if they are past RANGE_BAND_M, back if they are inside it.

What keeps the creep safe (the rover has one ToF, looking forward, and no wheel encoders):

- **Forward** needs a ToF frame newer than TOF_FRESH_S on every frame, no drop anywhere in its path, and it ends
  the moment anything in its path or in the middle of the ToF's view is nearer than RANGE_GOAL_M. So it never comes
  nearer than that to a person, a wall or a chair leg. CREEP_MAX_M and CREEP_MAX_S cap each burst.
- **Backward is blind**, so it only goes back over floor it has itself just crept forward over: at most BACK_SHARE
  of that distance (the leash), and only while it still points within BACK_TURN_DEG of the way it crept. A turn or
  the driver's own driving empties the leash. Somebody who walks up to a rover that never crept is not backed away
  from: it holds and says so.
- Distances driven are the measured speeds at the creep's power (CREEP_FWD_MS, CREEP_BACK_MS) times the time (open loop): runs at
  that power agreed within 5 %, but a different floor or battery level will change it ⚠️.

This module only decides; rover_deck.App owns every stop (B, a trigger, NO LINK, a lost controller, another page, lost
focus) and calls stop() or pause(). No pygame, so the tests call it directly.

Every number here is a first guess ⚠️ until it has been tried on the rover.
"""
import math
from typing import NamedTuple, Optional

PERIOD_S = 30.0          # one burst every this long, start to start
ARM_S = 5.0              # the first burst comes this long after it is switched on (time to take the hand away)
BURST_MAX_S = 16.0       # a burst that is not over by now is ended
AIM_DEG = 8.0            # a person within this of the nose is on target: no turn (one ToF column is 7.5 degrees)
TURN_DPS = 40.0          # turn rate, held on the gyro (the scan spin's rate)
TURN_MIN_DPS = 15.0      # ... down to this for the last few degrees (gamepad_map.SPIN_MIN_DPS)
TURN_SLOW_K = 2.0        # ... the rate is this many deg/s per degree still to go
TURN_DONE_DEG = 3.0      # close enough
TURN_MAX_DEG = 90.0      # the most one turn goes (a last-seen bearing carried round by the gyro can be large)
TURN_MAX_S = 6.0         # a turn that has not arrived by now is given up (stuck on a rug edge)
SEARCH_DEG = 50.0        # a search step: the thermal and ToF arrays see 60 degrees, so steps overlap by 10
SETTLE_S = 2.5           # stand still this long after a turn before judging (RAD_SETTLE_S 1.5 s + the radar's 1 s window)
MAX_TURNS = 2            # turns in one burst: the first, and one more if the person is still off the nose
RANGE_BAND_M = (1.0, 1.8)   # no creep while the person is this far: an AMG8833 pixel is 0.13 to 0.24 m wide there
RANGE_GOAL_M = 1.4       # ... and a creep heads for this (a 0.45 m person is 2.5 thermal pixels; ToF ±5 % is 7 cm)
CREEP_MS = 0.15          # creep speed asked of the wheels: T:1 0.09, a little over the 0.05 that just moves them
CREEP_FWD_MS = 0.058    # what a forward creep really makes at that power, m/s, counted for the distance and the leash. Measured
                         # 2026-12-20 with the ToF on a wall: 0.093-0.100 m/s on one floor (drive-2s, three runs, floor not recorded)
                         # but 0.055-0.06 m/s in the hallway (laminate, four 0.5 m legs): the LOWER one, so the leash is never
                         # overstated. It is floor-dependent ⚠️
CREEP_BACK_MS = 0.100   # ... and a reverse creep: 0.104-0.106 on the first floor, about 0.10 in the hallway. The HIGHER one, so
                         # it never counts less travel back than there was. The asked 0.15 m/s was 1.6-2.6 times too fast
CREEP_MAX_M = 0.5        # the most one burst creeps
CREEP_MAX_S = 9.5        # ... and the longest it takes over it (0.5 m takes 8.6 s at the hallway's 0.058 m/s)
CREEP_MIN_M = 0.05       # a creep shorter than this is not worth starting
CREEP_AIM_DEG = 15.0     # creep only toward a person this near the nose (two ToF columns each side)
CREEP_LEVEL = 2          # ... and only with this many sensors agreeing (person_track's held level)
TOF_FRESH_S = 0.7        # a forward creep needs a ToF frame newer than this, every frame (it reads 5 a second)
BACK_SHARE = 0.5         # it backs over at most this share of what it crept forward (the reverse runs 5-7 % longer than
                         # the forward for the same time, so real travel back is about 0.55 of the forward: 1.8x spare)
BACK_TURN_DEG = 15.0     # ... and only while it points within this of the way it crept

OFF, WAIT, TURN, LOOK, CREEP = "off", "wait", "turn", "look", "creep"
NEAR = "near"


class Look(NamedTuple):
    """What one frame knows. turned: the gyro's turn added up, degrees, + = counter-clockwise (Link.turned);
    gyro: that number is live; fix: person_track's report or None; tof: a ToF frame newer than TOF_FRESH_S was
    sorted into zones; ahead: perception.tof_ahead() of it, (metres, "wall" | "drop") or (None, ""); near: the
    nearest solid thing in its middle columns, metres, or None."""
    now: float
    turned: float = 0.0
    gyro: bool = True
    fix: Optional[dict] = None
    tof: bool = False
    ahead: tuple = (None, "")
    near: Optional[float] = None


class Cmd(NamedTuple):
    """What to do this frame. v: m/s straight (0: none); spin: deg/s on the spot, + = counter-clockwise (0: none);
    hard: stop at once, no glide."""
    v: float = 0.0
    spin: float = 0.0
    hard: bool = False


def target(fix: Optional[dict]) -> Optional[float]:
    """The bearing (degrees right of the nose) of a person being tracked now, or None. The bearing comes from the
    thermal blob or the ToF; the radar alone has none, and a hot spot too hot to be a person is not one."""
    if not fix or fix.get("bearing") is None or not (fix.get("thermal") or fix.get("tof")):
        return None
    return float(fix["bearing"])


def clamp(x: float, lim: float) -> float:
    return max(-lim, min(lim, x))


class TrackSpin:
    """The tracking spin's state. start() switches it on, stop() off; step() every frame it may move the rover,
    pause() every frame something else moves it (the driver's trigger, a scan spin)."""

    def __init__(self):
        self.search_dir = -1.0             # a search turns this way: -1 clockwise (the gyro counts that down)
        self.stop()

    @property
    def on(self) -> bool:
        return self.phase != OFF

    def stop(self, why: str = "") -> None:
        self.phase = OFF
        self.why = why                     # why it went off, for the card
        self.note = ""                     # what it is doing or what the last burst came to, for the card
        self.next_at = 0.0
        self.burst_at = 0.0
        self.turn_from = self.turn_by = 0.0
        self.phase_at = 0.0
        self.turns = 0
        self.want = self.crept = 0.0       # a creep: how far it means to go (signed, + forward), how far it has
        self.step_at: Optional[float] = None
        self.leash = 0.0                   # forward metres crept at leash_turned, not yet backed over
        self.leash_turned = 0.0

    def start(self, now: float) -> None:
        self.stop()
        self.phase, self.next_at, self.note = WAIT, now + ARM_S, "ARMED"

    def pause(self, now: float) -> None:
        """The driver has the rover (or a scan spin does): the burst ends, the countdown starts again from here, and
        floor crept over no longer counts (the rover is somewhere else now)."""
        if self.on:
            self.phase, self.next_at, self.note, self.leash, self.step_at = WAIT, now + PERIOD_S, "PAUSED: YOU DRIVE", 0.0, None

    def due_in(self, now: float) -> Optional[float]:
        """Seconds to the next burst, or None while one runs or it is off."""
        return max(0.0, self.next_at - now) if self.phase == WAIT else None

    # ---- one frame
    def step(self, look: Look) -> Cmd:
        if self.phase == OFF:
            return Cmd()
        now = look.now
        dt = 0.0 if self.step_at is None else max(0.0, min(0.1, now - self.step_at))
        self.step_at = now
        if self.phase == WAIT:
            if now < self.next_at:
                return Cmd()
            return self._begin(look)
        if now - self.burst_at > BURST_MAX_S:
            return self._end("BURST TOO LONG", hard=True)
        if self.phase == TURN:
            return self._turn(look)
        if self.phase == LOOK:
            return self._look(look)
        return self._creep(look, dt)

    def _end(self, note: str, hard: bool = False) -> Cmd:
        self.phase, self.note = WAIT, note
        self.next_at = self.burst_at + PERIOD_S
        return Cmd(hard=hard)

    def _begin(self, look: Look) -> Cmd:
        self.burst_at, self.turns = look.now, 0
        if not look.gyro:
            return self._end("NO GYRO: HOLDING")
        b = target(look.fix)
        if b is not None:
            if abs(b) > AIM_DEG:
                return self._start_turn(look, -b, "TURNING TO PERSON")
            self.phase, self.phase_at = LOOK, look.now - SETTLE_S     # on the nose and parked: judge the range now
            return self._look(look)
        last = look.fix.get("last_bearing") if (look.fix and look.fix.get("seen_s") is not None) else None
        if last is not None and abs(last) > AIM_DEG:
            self.search_dir = -math.copysign(1.0, last)               # carry on that way round afterwards
            return self._start_turn(look, -last, "TURNING TO LAST SEEN")
        return self._start_turn(look, self.search_dir * SEARCH_DEG, "SEARCHING")

    def _start_turn(self, look: Look, by: float, note: str) -> Cmd:
        """Turn by this many degrees, + = counter-clockwise (a person at bearing b to the right needs -b)."""
        self.phase, self.phase_at, self.note = TURN, look.now, note
        self.turn_from, self.turn_by = look.turned, clamp(by, TURN_MAX_DEG)
        self.turns += 1
        return self._turn(look)

    def _turn(self, look: Look) -> Cmd:
        if not look.gyro:
            return self._end("NO GYRO: HOLDING", hard=True)
        left = self.turn_by - (look.turned - self.turn_from)
        if abs(left) <= TURN_DONE_DEG or left * self.turn_by < 0.0 or look.now - self.phase_at > TURN_MAX_S:
            self.phase, self.phase_at = LOOK, look.now
            return Cmd()
        return Cmd(spin=math.copysign(max(TURN_MIN_DPS, min(TURN_DPS, abs(left) * TURN_SLOW_K)), left))

    def _look(self, look: Look) -> Cmd:
        if look.now - self.phase_at < SETTLE_S:
            return Cmd()
        fix, b = look.fix, target(look.fix)
        if b is None:
            return self._end("NOBODY IN VIEW")
        if abs(b) > AIM_DEG and self.turns < MAX_TURNS:
            return self._start_turn(look, -b, "TURNING TO PERSON")
        if abs(b) > CREEP_AIM_DEG:
            return self._end("PERSON OFF THE NOSE")
        rng = fix.get("range")
        if rng is None or fix.get("range_src") != "ToF" or fix.get("hold", 0) < CREEP_LEVEL:
            return self._end("ON TARGET: NO SURE RANGE")
        if RANGE_BAND_M[0] <= rng <= RANGE_BAND_M[1]:
            return self._end("IN POSITION")
        if abs(look.turned - self.leash_turned) > BACK_TURN_DEG:
            self.leash, self.leash_turned = 0.0, look.turned          # pointing another way: what is behind is unknown
        if rng > RANGE_BAND_M[1]:
            why = self._blocked(look)
            if why:
                return self._end("PATH BLOCKED: HOLDING" if why == NEAR else why)
            self.want = min(rng - RANGE_GOAL_M, CREEP_MAX_M)
            self.note = "CLOSING IN"
        else:
            self.want = -min(RANGE_GOAL_M - rng, CREEP_MAX_M, self.leash * BACK_SHARE)
            if -self.want < CREEP_MIN_M:
                return self._end("TOO CLOSE: HOLDING")                # nothing known to be floor behind
            self.note = "BACKING OFF"
        self.phase, self.phase_at, self.crept = CREEP, look.now, 0.0
        return Cmd()

    @staticmethod
    def _blocked(look: Look) -> str:
        """Why the rover may not go forward now, or "" if it may. NEAR: something is RANGE_GOAL_M away or nearer."""
        if not look.tof:
            return "NO ToF: HOLDING"
        at, kind = look.ahead
        if kind == "drop":
            return "DROP AHEAD: HOLDING"
        if (at is not None and at <= RANGE_GOAL_M) or (look.near is not None and look.near <= RANGE_GOAL_M):
            return NEAR
        return ""

    def _creep(self, look: Look, dt: float) -> Cmd:
        fwd = self.want > 0.0
        if not look.tof:
            return self._end("NO ToF: HOLDING", hard=True)
        if target(look.fix) is None:
            return self._end("LOST SIGHT: HOLDING")
        if fwd:
            why = self._blocked(look)
            if why:
                return self._end("MOVED CLOSER" if why == NEAR else why, hard=why != NEAR)
        elif look.near is not None and look.near >= RANGE_GOAL_M:
            return self._end("IN POSITION")
        v = CREEP_FWD_MS if fwd else CREEP_BACK_MS
        self.crept += v * dt
        self.leash = max(0.0, self.leash + v * dt * (1.0 if fwd else -1.0))
        if self.crept >= abs(self.want) or look.now - self.phase_at > CREEP_MAX_S:
            return self._end("MOVED CLOSER" if fwd else "MOVED BACK")
        return Cmd(v=CREEP_MS if fwd else -CREEP_MS)
