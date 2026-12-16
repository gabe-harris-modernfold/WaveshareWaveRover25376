"""Scripted sim agent (spec section 8, level A): the server-side AI stand-in. It only talks to the rover through ctx.send,
so every command passes the guard, and it only perceives what World.sense() gives it (idealised sensors)."""
from __future__ import annotations

import math

from wave_rover import commands as c
from wave_rover.kinematics import twist_to_wheels

from ..sim.world import wrap

LOW_V = 10.8
# state -> (OLED line 0, IO4, IO5, static: the rover must be stationary while this emote shows)
EMOTES = {
    "idle": ("hello", 0, 0, True),
    "roam": ("roaming", 0, 0, False),
    "follow": ("found you", 255, 255, False),
    "lost": ("where are you", 30, 30, True),
    "seek": ("hunting", 90, 90, False),
    "carry": ("got it", 150, 150, False),
    "blocked": ("blocked", 255, 0, True),
    "low_battery": ("battery low", 255, 0, True),
    "done": ("all done", 0, 255, True),
}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


class ScriptedAgent:
    def __init__(self, ctx, goal: str = "roam"):
        self.ctx, self.goal = ctx, goal
        self.state = "idle"
        self.emoted = None
        self.target = None
        self.phase = "approach"
        self.v_last = 0.0
        self.t_last_fb = -9.0
        self.battery = None
        self.lost_for = 0.0
        self.item_id = None
        self.stuck = 0.0
        self.progress_ref = None
        self.history = []                 # (virtual time, state) transitions
        ctx.send(c.heartbeat(1000))

    # ---- helpers --------------------------------------------------------
    MIN_TURN = 2.0     # rad/s: smaller turn commands fall under the motor deadband (~0.05 T:1) and do nothing

    def drive(self, v: float, w: float) -> None:
        if abs(v) < 0.01 and 0.05 < abs(w) < self.MIN_TURN:
            w = math.copysign(self.MIN_TURN, w)
        l, r = twist_to_wheels(v, w)
        self.v_last = v
        self.ctx.send(c.speed(l, r))

    def set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.history.append((round(self.ctx.world.clock.t, 2), state))
        if state != self.emoted:
            text, a, b, _ = EMOTES[state]
            self.ctx.send(c.oled_text(0, text))
            self.ctx.send(c.io_pwm(a, b))
            self.emoted = state

    # ---- one control tick -----------------------------------------------
    def tick(self, dt: float = 0.1) -> None:
        ctx = self.ctx
        w = ctx.world
        if w.clock.t - self.t_last_fb >= 1.0:
            fb = ctx.send(c.feedback_request())
            self.t_last_fb = w.clock.t
            if fb and isinstance(fb.get("v"), (int, float)):
                self.battery = fb["v"]
        obs = w.sense()
        if self.battery is not None and self.battery < LOW_V:
            self.drive(0.0, 0.0)
            self.set_state("low_battery")
            return
        getattr(self, "_" + self.goal)(obs, dt)

    # ---- goal: roam -------------------------------------------------------
    def _goto(self, obs, tx, ty, speed=0.25, reach=0.3) -> bool:
        x, y, th = obs["pose"]
        if math.hypot(tx - x, ty - y) < reach:
            return True
        ang = wrap(math.atan2(ty - y, tx - x) - th)
        wz = clamp(2.0 * ang, -1.5, 1.5) if abs(ang) > 0.12 else 0.0
        v = speed if abs(ang) < 0.5 else 0.0
        if obs["wall_ahead"] < 0.45:
            v, wz = 0.0, 1.2
        if abs(x - obs["door_x"]) < 0.35:
            v = min(v, 0.15)             # slow over the door track
        self.drive(v, wz)
        return False

    def _roam(self, obs, dt) -> None:
        self.set_state("roam")
        w = self.ctx.world
        if self.target is None or self._goto(obs, *self.target):
            self.target = (w.rng.uniform(0.6, w.width - 0.6), w.rng.uniform(0.6, w.height - 0.6))

    # ---- goal: follow the user ----------------------------------------------
    def _follow(self, obs, dt) -> None:
        u = obs["user"]
        if u is None:
            self.lost_for += dt
            self.drive(0.0, 0.0)
            self.set_state("lost")
            return
        self.lost_for = 0.0
        self.set_state("follow")
        v = clamp(0.5 * (u["dist"] - 1.2), 0.0, 0.3)
        wz = clamp(2.0 * u["bearing"], -1.5, 1.5)
        if abs(u["bearing"]) > 0.8 or obs["wall_ahead"] < 0.45:
            v = 0.0
        if obs["wall_ahead"] < 0.45 and abs(u["bearing"]) < 0.3:
            wz = 1.0                      # wall in the way: turn instead of pushing on
        if abs(obs["pose"][0] - obs["door_x"]) < 0.35:
            v = min(v, 0.15)
        self.drive(v, wz)

    # ---- goal: collect with the printed hook and deliver ------------------------
    def _collect(self, obs, dt) -> None:
        items = obs["items"]
        if not items:
            self.drive(0.0, 0.0)
            self.set_state("done")
            return
        it = self.item_id and next((i for i in items if i["id"] == self.item_id), None) or min(items, key=lambda i: i["dist"])
        self.item_id = it["id"]
        w = self.ctx.world
        item = next(i for i in w.items if i.id == it["id"])
        zx, zy, _ = w.zone
        dx, dy = zx - item.x, zy - item.y
        n = math.hypot(dx, dy) or 1.0
        ux, uy = dx / n, dy / n                       # direction item -> zone
        x, y, th = obs["pose"]
        if item.hooked:
            self.phase = "carry"
        if self.phase == "approach":
            self.set_state("seek")
            if self._goto(obs, item.x + 0.45 * ux, item.y + 0.45 * uy, speed=0.25, reach=0.08):
                self.phase = "align"
        elif self.phase == "align":
            err = wrap(math.atan2(uy, ux) - th)
            if abs(err) < 0.12:
                self.phase = "reverse"
                self.progress_ref = (x, y, w.clock.t)
            else:
                self.drive(0.0, math.copysign(1.0, err))
        elif self.phase == "reverse":
            # steer the hook point onto the item while backing up
            hx, hy = w.hook_point()
            lat = (item.y - hy) * math.cos(th) - (item.x - hx) * math.sin(th)     # item left (+) or right (-) of the heading line
            self.drive(-0.11, clamp(-3.0 * lat, -0.6, 0.6))
            if math.hypot(x - self.progress_ref[0], y - self.progress_ref[1]) > 1.0:
                self.phase = "approach"       # missed it: line up again
        elif self.phase == "carry":
            self.set_state("carry")
            if self._moving_no_progress(obs, dt):
                self.drive(0.0, 0.0)
                self.set_state("blocked")     # cannot pull it (overload): give up instead of stalling forever
                self.phase = "gave_up"
                return
            self._goto(obs, zx, zy, speed=0.2, reach=0.05)
        elif self.phase == "gave_up":
            self.drive(0.0, 0.0)

    def _moving_no_progress(self, obs, dt) -> bool:
        x, y, _ = obs["pose"]
        w = self.ctx.world
        if self.progress_ref is None or math.hypot(x - self.progress_ref[0], y - self.progress_ref[1]) > 0.05:
            self.progress_ref = (x, y, w.clock.t)
            return False
        return w.clock.t - self.progress_ref[2] > 3.0
