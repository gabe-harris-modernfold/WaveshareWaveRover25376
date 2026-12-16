"""A small 2-D room for the sim agent and sim user. Virtual time. Everything here is APPROX and idealised.

The room has walls, a door track strip, a person who walks about, hookable items and a delivery zone.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import List, Optional

from .rover import SimRover

ROVER_RADIUS = 0.10
PULL_LIMIT_KGF = 0.30      # sustained pull budget, ESTIMATE (docs/project/goals.md), not measured
DRAG_FRICTION = 0.4        # dragged object on hard floor, ESTIMATE
HOOK_OFFSET = 0.12         # hook point behind the rover centre (design open: open question 32)
HOOK_REACH = 0.07
TRACK_SAFE_SPEED = 0.20    # m/s: faster than this over the door track counts as a bump


class VClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


@dataclass
class Item:
    id: int
    x: float
    y: float
    weight_kg: float = 0.3
    hooked: bool = False
    delivered: bool = False


@dataclass
class Person:
    x: float
    y: float
    present: bool = True
    speed: float = 0.4
    target: Optional[tuple] = None
    pause: float = 0.0


@dataclass
class World:
    width: float = 6.0
    height: float = 4.0
    seed: int = 1
    door_x: float = 4.5            # a track across the room at this x, 0.1 m wide
    zone: tuple = (0.6, 0.6, 0.35) # delivery zone x, y, radius
    clock: VClock = field(default_factory=VClock)
    items: List[Item] = field(default_factory=list)
    events: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)
        self.rover = SimRover(clock=self.clock, seed=self.seed, world=self)
        self.rover.x, self.rover.y = 2.0, 2.0
        self.person = Person(x=3.0, y=1.0)

    def log(self, name: str, detail: str = "") -> None:
        self.events.append((self.clock.t, name, detail))

    # ---- time ---------------------------------------------------------
    def step(self, dt: float) -> None:
        end = self.clock.t + dt
        while self.clock.t < end - 1e-9:
            d = min(0.02, end - self.clock.t)
            self.clock.t += d
            self.rover.advance()
            self._person(d)
            self._hooks()

    # ---- constraints from the rover -------------------------------------
    def accept(self, rover: SimRover, x: float, y: float, t: float) -> bool:
        m = ROVER_RADIUS
        if not (m <= x <= self.width - m and m <= y <= self.height - m):
            if not self.events or self.events[-1][1] != "collision" or t - self.events[-1][0] > 0.5:
                self.events.append((t, "collision", "wall"))
            return False
        if abs(x - self.door_x) < 0.05 and abs(rover.v) > TRACK_SAFE_SPEED and abs(self.rover.x - self.door_x) >= 0.05:
            self.events.append((t, "track_bump", f"{abs(rover.v):.2f} m/s"))
        return True

    def hook_point(self) -> tuple:
        r = self.rover
        return r.x - HOOK_OFFSET * math.cos(r.theta), r.y - HOOK_OFFSET * math.sin(r.theta)

    def hooked_item(self) -> Optional[Item]:
        return next((i for i in self.items if i.hooked), None)

    def speed_scale(self, rover: SimRover) -> float:
        it = self.hooked_item()
        if not it:
            return 1.0
        need = it.weight_kg * DRAG_FRICTION          # kgf needed to drag it
        if need > PULL_LIMIT_KGF:
            if not self.events or self.events[-1][1] != "overload":
                self.log("overload", f"item {it.id} needs {need:.2f} kgf")
            return 0.0
        return 1.0 - 0.6 * need / PULL_LIMIT_KGF

    # ---- hooks and items ------------------------------------------------
    def _hooks(self) -> None:
        r = self.rover
        hx, hy = self.hook_point()
        it = self.hooked_item()
        if it is None:
            for c in self.items:
                if not c.delivered and math.hypot(c.x - hx, c.y - hy) < HOOK_REACH and abs(r.v) < 0.15:
                    c.hooked = True
                    self.log("hooked", f"item {c.id}")
                    break
        else:
            it.x, it.y = hx - 0.08 * math.cos(r.theta), hy - 0.08 * math.sin(r.theta)
            if math.hypot(it.x - self.zone[0], it.y - self.zone[1]) < self.zone[2]:
                it.hooked, it.delivered = False, True
                self.log("delivered", f"item {it.id}")

    # ---- the person -----------------------------------------------------
    def _person(self, dt: float) -> None:
        p = self.person
        if not p.present:
            return
        if p.pause > 0:
            p.pause -= dt
            return
        if math.hypot(p.x - self.rover.x, p.y - self.rover.y) < 0.35:
            return                     # a person does not walk into a rover; waits for it to move away
        if p.target is None:
            p.target = (self.rng.uniform(0.5, self.width - 0.5), self.rng.uniform(0.5, self.height - 0.5))
        dx, dy = p.target[0] - p.x, p.target[1] - p.y
        d = math.hypot(dx, dy)
        if d < 0.1:
            p.target, p.pause = None, self.rng.uniform(1.0, 3.0)
            return
        p.x += dx / d * p.speed * dt
        p.y += dy / d * p.speed * dt

    # ---- what the agent may perceive (IDEALISED stand-ins for sensors the rover does not have yet) ----------
    def sense(self) -> dict:
        r = self.rover

        def rel(x: float, y: float) -> tuple:
            return math.hypot(x - r.x, y - r.y), wrap(math.atan2(y - r.y, x - r.x) - r.theta)

        # ToF-like range ahead, 0.05 m steps up to 3 m
        ahead = 3.0
        for k in range(1, 61):
            d = k * 0.05
            x, y = r.x + d * math.cos(r.theta), r.y + d * math.sin(r.theta)
            if not (0.0 < x < self.width and 0.0 < y < self.height):
                ahead = d
                break
        out = {"wall_ahead": ahead, "pose": (r.x, r.y, r.theta), "door_x": self.door_x, "zone": rel(self.zone[0], self.zone[1]),
               "zone_r": self.zone[2], "user": None, "items": []}
        if self.person.present:
            d, b = rel(self.person.x, self.person.y)
            out["user"] = {"dist": d, "bearing": b}
        for i in self.items:
            if not i.delivered:
                d, b = rel(i.x, i.y)
                out["items"].append({"id": i.id, "dist": d, "bearing": b, "hooked": i.hooked, "weight_kg": i.weight_kg})
        return out
