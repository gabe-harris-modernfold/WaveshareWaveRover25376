"""Drills for the tracking spin (deck/track_spin.py) on a made-up rover and room. Nothing here is measured.
Run: python deck/test_track_spin.py (or pytest). No pygame needed."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import track_spin as ts  # noqa: E402

DT = 1 / 60


class World:
    """A rover that does exactly what it is told, and one person standing still. bearing: degrees right of the nose
    at the start; rng: metres. A turn (+ = counter-clockwise) moves the person the other way across the view; a creep
    changes the range. floor: metres of floor ahead before a drop (None: no drop); wall: something else in the path."""

    def __init__(self, bearing=None, rng=2.6, hold=3, src="ToF", floor=None, wall=None, tof=True, gyro=True):
        self.b0, self.rng, self.hold, self.src, self.floor, self.wall = bearing, rng, hold, src, floor, wall
        self.tof, self.gyro = tof, gyro
        self.turned = self.moved = 0.0
        self.now = 1000.0
        self.seen_s = None             # a track not seen for this long (with last_bearing) when nobody is in view
        self.last = None
        self.cmds = []

    def bearing(self):
        return None if self.b0 is None else self.b0 + self.turned

    def look(self) -> ts.Look:
        b = self.bearing()
        seen = b is not None and abs(b) <= 30.0                      # the arrays see 60 degrees
        rng = self.rng - self.moved
        fix = {"bearing": b if seen else None, "thermal": seen, "tof": seen and self.src == "ToF",
               "range": rng if seen else None, "range_src": self.src if seen else "", "hold": self.hold if seen else 0,
               "seen_s": 0.0 if seen else self.seen_s, "last_bearing": b if seen else self.last}
        near = rng if (seen and abs(b) <= 15.0) else None
        ahead = (None, "")
        if self.floor is not None:
            ahead = (self.floor - self.moved, "drop")
        elif self.wall is not None:
            ahead = (self.wall - self.moved, "wall")
        return ts.Look(self.now, self.turned, self.gyro, fix, self.tof, ahead, near)

    def run(self, t: ts.TrackSpin, secs: float, until=None) -> list:
        """Step the machine at 60 Hz; returns the commands. until(cmd): stop early when it says so."""
        out = []
        for _ in range(int(secs / DT)):
            self.now += DT
            cmd = t.step(self.look())
            self.turned += cmd.spin * DT
            self.moved += cmd.v * ((ts.CREEP_FWD_MS if cmd.v > 0 else ts.CREEP_BACK_MS) / ts.CREEP_MS) * DT      # the wheels make the measured speed, not the asked one
            out.append(cmd)
            if until and until(cmd):
                break
        self.cmds += out
        return out


def started(world=None, **kw):
    w = world or World(**kw)
    t = ts.TrackSpin()
    t.start(w.now)
    return t, w


def moved(cmds) -> bool:
    return any(c.v or c.spin for c in cmds)


def test_off_and_armed_do_nothing_and_bursts_come_a_period_apart():
    w = World(bearing=20.0)
    t = ts.TrackSpin()
    assert not t.on and not moved(w.run(t, 2.0)) and t.due_in(w.now) is None
    t.start(w.now)
    assert t.on and not moved(w.run(t, ts.ARM_S - 0.1)) and 0.0 < t.due_in(w.now) < 0.2      # time to step back
    first = w.now + t.due_in(w.now)
    assert moved(w.run(t, 1.0))
    assert abs(t.burst_at - first) < 2 * DT
    w.run(t, ts.BURST_MAX_S)
    assert t.phase == ts.WAIT and abs(t.next_at - (t.burst_at + ts.PERIOD_S)) < 1e-9          # start to start
    w.b0 += 25.0                                                     # the person steps aside between bursts
    assert not moved(w.run(t, t.due_in(w.now) - 0.1))                # ... and the rover stays put until the next one
    assert moved(w.run(t, 1.0)) and abs(t.burst_at - (first + ts.PERIOD_S)) < 2 * DT
    t.stop("X")
    assert not t.on and t.why == "X" and not moved(w.run(t, ts.PERIOD_S + 5.0))


def test_a_burst_turns_the_person_onto_the_nose_and_no_further():
    for b in (25.0, -22.0, 12.0):
        t, w = started(bearing=b, rng=1.4)
        w.run(t, ts.ARM_S + ts.BURST_MAX_S)
        spins = [c.spin for c in w.cmds if c.spin]
        assert spins and all((s < 0) == (b > 0) for s in spins), b   # to the right is clockwise: the gyro counts down
        assert max(abs(s) for s in spins) <= ts.TURN_DPS and min(abs(s) for s in spins) >= ts.TURN_MIN_DPS
        assert abs(w.bearing()) <= ts.TURN_DONE_DEG + 1.0, (b, w.bearing())
        assert t.note == "IN POSITION" and not any(c.v for c in w.cmds)
    t, w = started(bearing=5.0, rng=1.4)                             # already on the nose and in range: no burst
    assert not moved(w.run(t, ts.ARM_S + ts.BURST_MAX_S)) and t.note == "IN POSITION" and t.phase == ts.WAIT


def test_nobody_in_view_steps_round_the_same_way_and_stops_at_a_person():
    t, w = started()
    for i in range(8):                                               # eight bursts: all the way round
        w.run(t, (ts.ARM_S if i == 0 else ts.PERIOD_S - ts.BURST_MAX_S) + ts.BURST_MAX_S)
        assert abs(w.turned - -(i + 1) * ts.SEARCH_DEG) <= (i + 1) * (ts.TURN_DONE_DEG + 1.0), (i, w.turned)   # each a little short
        assert t.note == "NOBODY IN VIEW" and not any(c.v for c in w.cmds)
    assert abs(w.turned) >= 360.0
    t, w = started(bearing=70.0)                                     # out of view to the right: found by the search
    w.run(t, ts.ARM_S + ts.PERIOD_S + ts.BURST_MAX_S)
    assert abs(w.bearing()) <= ts.AIM_DEG and t.turns <= ts.MAX_TURNS, w.bearing()
    t, w = started()                                                 # a track last seen to the left: turn that way,
    w.seen_s, w.last = 6.0, -40.0                                    # ... and carry on that way round afterwards
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    assert abs(w.turned - 40.0) <= ts.TURN_DONE_DEG + 1.0 and t.search_dir == 1.0
    w.seen_s = w.last = None
    w.run(t, ts.PERIOD_S)
    assert w.turned > 40.0 + ts.SEARCH_DEG - 2 * (ts.TURN_DONE_DEG + 1.0)


def test_creep_closes_to_the_goal_range_and_no_nearer():
    t, w = started(bearing=3.0, rng=1.75)                            # inside the band: stays put
    assert not moved(w.run(t, ts.ARM_S + ts.BURST_MAX_S)) and t.note == "IN POSITION"
    t, w = started(bearing=18.0, rng=1.85)                           # 0.45 m too far: turn, look, creep to the goal
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    assert abs(w.rng - w.moved - ts.RANGE_GOAL_M) < 0.02 and t.note == "MOVED CLOSER", (w.moved, t.note)
    assert all(c.v in (0.0, ts.CREEP_MS) for c in w.cmds) and not any(c.v and c.spin for c in w.cmds)
    i = next(k for k, c in enumerate(w.cmds) if c.v)                 # it stood still SETTLE_S between turn and creep
    assert not moved(w.cmds[i - int(ts.SETTLE_S / DT) + 2:i])
    t, w = started(bearing=0.0, rng=3.4)                             # far off: one burst goes CREEP_MAX_M at most
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    assert abs(w.moved - ts.CREEP_MAX_M) < 0.02 and t.note == "MOVED CLOSER"
    w.run(t, ts.PERIOD_S * 4)                                        # ... and the next bursts finish the job
    assert abs(w.rng - w.moved - ts.RANGE_GOAL_M) < 0.02 or ts.RANGE_BAND_M[0] <= w.rng - w.moved <= ts.RANGE_BAND_M[1]


def test_creep_needs_two_sensors_a_tof_range_a_clear_path_and_no_drop():
    for kw, note in ((dict(hold=1), "ON TARGET: NO SURE RANGE"), (dict(src="radar"), "ON TARGET: NO SURE RANGE"),
                     (dict(src="size"), "ON TARGET: NO SURE RANGE"), (dict(tof=False), "NO ToF: HOLDING"),
                     (dict(floor=1.2), "DROP AHEAD: HOLDING"), (dict(floor=3.0), "DROP AHEAD: HOLDING"),
                     (dict(wall=1.1), "PATH BLOCKED: HOLDING"), (dict(gyro=False), "NO GYRO: HOLDING")):
        t, w = started(bearing=2.0, rng=3.0, **kw)
        assert not moved(w.run(t, ts.ARM_S + ts.BURST_MAX_S)) and t.note == note, (kw, t.note)
    t, w = started(bearing=2.0, rng=3.0, wall=1.7)                   # a chair 1.7 m off: it stops 1.4 m short of it
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    assert abs(w.moved - 0.3) < 0.02 and t.note == "MOVED CLOSER"
    t, w = started(bearing=2.0, rng=3.0)                             # mid-creep: a drop shows, or the ToF goes quiet
    for what in ("drop", "tof", "lost"):
        t, w = started(bearing=2.0, rng=3.0)
        w.run(t, ts.ARM_S + 5.0, until=lambda c: c.v > 0)
        assert t.phase == ts.CREEP
        w.run(t, 0.5)
        if what == "drop":
            w.floor = w.moved + 0.8
        elif what == "tof":
            w.tof = False
        else:
            w.b0 = None                                              # the person walks out of view
        end = w.run(t, 1.0)
        assert not moved(end) and t.phase == ts.WAIT, what
        assert end[0].hard == (what != "lost") and "HOLDING" in t.note, (what, t.note)


def test_it_backs_only_over_floor_it_crept_forward_over():
    t, w = started(bearing=0.0, rng=0.5)                             # somebody walks up to a rover that never crept
    assert not moved(w.run(t, ts.ARM_S + ts.BURST_MAX_S)) and t.note == "TOO CLOSE: HOLDING"
    t, w = started(bearing=0.0, rng=1.9)                             # it creeps 0.5 m forward, then they come closer
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    assert abs(w.moved - 0.5) < 0.02 and abs(t.leash - 0.5) < 0.02
    w.rng -= 0.9                                                     # now 0.5 m off: 0.9 m too near
    w.run(t, ts.PERIOD_S)
    back = 0.5 - w.moved
    assert t.note == "MOVED BACK" and abs(back - 0.5 * ts.BACK_SHARE) < 0.02, (back, t.note)   # half the leash, no more
    assert all(c.v in (0.0, -ts.CREEP_MS) for c in w.cmds[-int(ts.PERIOD_S / DT):])
    w.run(t, ts.PERIOD_S * 3)                                        # later bursts never take it behind its start
    assert w.moved > 0.0, w.moved
    t, w = started(bearing=0.0, rng=1.9)                             # crept, then turned away: nothing behind is known
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    w.b0, w.rng = 28.0, 1.0 + w.moved - 0.4
    w.run(t, ts.PERIOD_S)
    assert abs(w.bearing()) <= ts.AIM_DEG and t.note == "TOO CLOSE: HOLDING" and abs(w.moved - 0.5) < 0.02
    t, w = started(bearing=0.0, rng=1.9)                             # crept, then the driver drove: the same
    w.run(t, ts.ARM_S + ts.BURST_MAX_S)
    t.pause(w.now)
    assert t.leash == 0.0


def test_pause_ends_a_burst_and_restarts_the_countdown():
    t, w = started(bearing=25.0)
    w.run(t, ts.ARM_S + 3.0, until=lambda c: c.spin != 0.0)
    assert t.phase == ts.TURN
    t.pause(w.now)                                                   # the driver squeezes a trigger mid-turn
    assert t.on and t.phase == ts.WAIT and abs(t.due_in(w.now) - ts.PERIOD_S) < 1e-9 and "PAUSED" in t.note
    for _ in range(120):                                             # ... and holds it for 2 s: paused every frame
        w.now += DT
        t.pause(w.now)
    assert not moved(w.run(t, ts.PERIOD_S - 0.1))                    # a full period after letting go, not before
    assert moved(w.run(t, 1.0))
    off = ts.TrackSpin()
    off.pause(5.0)
    assert not off.on


def test_a_stuck_turn_and_a_long_burst_give_up():
    class Stuck(World):
        def run(self, t, secs, until=None):
            out = []
            for _ in range(int(secs / DT)):
                self.now += DT
                out.append(t.step(self.look()))                      # the wheels spin, the rover does not turn
            return out

    s = Stuck(bearing=25.0)
    t = ts.TrackSpin()
    t.start(s.now)
    cmds = s.run(t, ts.ARM_S + ts.BURST_MAX_S + 1.0)
    turning = sum(1 for c in cmds if c.spin) * DT
    assert turning <= ts.MAX_TURNS * (ts.TURN_MAX_S + 0.1) and t.phase == ts.WAIT and not cmds[-1].spin, turning
    assert turning <= ts.BURST_MAX_S + 0.1


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
