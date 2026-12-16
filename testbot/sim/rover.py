"""Software copy of the ESP32 JSON interface, modelled on firmware v0.9 (see docs/subsystems/communication/json-command-set.md).

Anything marked APPROX is a guess, not a measurement. The sim cannot judge torque, traction, steps, rugs or Wi-Fi.
Sim results must never be written into the measured-facts dataset.
"""
from __future__ import annotations

import math
import random
import time
from typing import Callable, List, Optional, Tuple

MAX_WHEEL_SPEED = 0.85   # m/s at T:1 = 0.5 (community estimate, as in core/kinematics.py)
TRACK = 0.125            # m, firmware TRACK_WIDTH
DEADBAND = 0.05          # |T:1| below this does not turn the motors (docs: ~0.05 straight) APPROX
DEFAULT_HEARTBEAT_MS = 3000
SUBSTEP = 0.02           # s, integration step


def _num(x, default=None):
    """A JSON value as a finite float, else the default (ArduinoJson gives 0 for non-numbers)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return default
    x = float(x)
    return x if math.isfinite(x) else default


class SimRover:
    def __init__(self, clock: Callable[[], float] = time.monotonic, seed: int = 1, f1_bug: bool = True,
                 report_speed: bool = False, world=None):
        self.clock = clock
        self.world = world
        self.rng = random.Random(seed)
        self.f1_bug = f1_bug              # reproduce defect F1: T:136 <= 0 is not validated
        self.report_speed = report_speed  # F6: real L/R feedback is not usable; default 0
        self.events: List[Tuple[float, str, str]] = []
        self.reboots = 0
        self.down = False                 # link-level fault, used by transports
        self._boot()
        self.t_last = self.clock()

    # ---- state ------------------------------------------------------
    def _boot(self) -> None:
        self.x = self.y = self.theta = 0.0
        self.L = self.R = 0.0             # commanded T:1 values (after saturation)
        self.v = self.w = 0.0
        self.heartbeat_ms = DEFAULT_HEARTBEAT_MS
        self.last_motion_t = self.clock()
        self.lights = (0, 0)
        self.oled = ["", "", "", ""]
        self.flow = False
        self.module = 0
        self.yaw_deg = 0.0
        self.batt_override: Optional[float] = None
        self.batt_drain = 0.0
        self.roll = self.pitch = 0.0
        self.distance = 0.0

    def log(self, name: str, detail: str = "") -> None:
        self.events.append((self.clock(), name, detail))

    def reboot(self) -> None:
        self._boot()
        self.reboots += 1
        self.log("reboot")

    def event_names(self) -> List[str]:
        return [e[1] for e in self.events]

    # ---- protocol ---------------------------------------------------
    def handle(self, cmd) -> Optional[dict]:
        """Run one JSON command. Returns the reply frame, or None (the real HTTP server then replies `null`)."""
        self.advance()
        if not isinstance(cmd, dict):
            self.log("bad_cmd", "not an object")
            return None
        t = _num(cmd.get("T"))
        if t is None or t != int(t):
            self.log("bad_cmd", "no T")
            return None
        t = int(t)
        if t == 1:
            l, r = _num(cmd.get("L")), _num(cmd.get("R"))
            if l is None or r is None:          # firmware needs both keys, otherwise ignores the command
                self.log("bad_cmd", "T:1 needs numeric L and R")
                return None
            self._set_wheels(l, r)
        elif t == 11:
            l, r = _num(cmd.get("L")), _num(cmd.get("R"))
            if l is None or r is None:
                self.log("bad_cmd", "T:11 needs numeric L and R")
                return None
            self._set_wheels(l / 512.0, r / 512.0)   # +-255 raw PWM, same scale as T:1 (value x 512)
        elif t == 13:
            x, z = _num(cmd.get("X"), 0.0), _num(cmd.get("Z"), 0.0)
            self._set_wheels(x - z * TRACK / 2.0, x + z * TRACK / 2.0)   # open loop, same path as T:1
        elif t == 136:
            self._set_heartbeat(cmd.get("cmd"))
        elif t == 130:
            return self.feedback()
        elif t == 131:
            self.flow = bool(_num(cmd.get("cmd"), 0))
        elif t == 126:
            return self.imu_frame()
        elif t == 132:
            self.lights = (int(max(0, min(255, _num(cmd.get("IO4"), 0)))), int(max(0, min(255, _num(cmd.get("IO5"), 0)))))
        elif t == 3:
            n = _num(cmd.get("lineNum"), -1)
            if 0 <= n <= 3 and isinstance(cmd.get("Text"), str):
                self.oled[int(n)] = cmd["Text"]
            else:
                self.log("bad_cmd", "T:3")
        elif t == -3:
            self.oled = ["", "", "", ""]
        elif t == 4:
            self.module = int(_num(cmd.get("cmd"), 0))
        elif t in (143, 605, 2):
            pass
        else:
            self.log("unknown_cmd", str(t))
        return None

    def _set_wheels(self, l: float, r: float) -> None:
        if abs(l) > 0.5 or abs(r) > 0.5:
            self.log("over_range", f"L={l} R={r}")    # F5: not clamped before x512, saturates the 8-bit LEDC
        self.L = max(-0.5, min(0.5, l))
        self.R = max(-0.5, min(0.5, r))
        self.last_motion_t = self.clock()             # only T:1, T:11, T:13 reset the heartbeat

    def _set_heartbeat(self, value) -> None:
        v = _num(value)
        if v is None:
            self.log("bad_cmd", "T:136 not a number")
            return
        v = int(v)
        if v <= 0 and not self.f1_bug:
            self.log("bad_cmd", "T:136 <= 0 refused")
            return
        self.heartbeat_ms = v
        self.log("heartbeat_set", str(v))
        if v < 0:
            self.log("FAILSAFE_DISABLED", "F1: a negative heartbeat disables the motion failsafe")

    def failsafe_on(self) -> bool:
        return self.heartbeat_ms >= 0

    # ---- feedback ---------------------------------------------------
    def voltage(self) -> float:
        if self.batt_override is not None:
            return self.batt_override
        return round(12.4 - 0.5 * (abs(self.L) + abs(self.R)) - self.batt_drain, 2)   # APPROX

    def feedback(self) -> dict:
        n = lambda s: self.rng.gauss(0, s)
        frame = {"T": 1001, "L": round(self.L, 3) if self.report_speed else 0, "R": round(self.R, 3) if self.report_speed else 0,
                 "r": round(self.roll + n(0.2), 2), "p": round(self.pitch + n(0.2), 2), "y": round(self.yaw_deg % 360, 2),
                 "v": self.voltage()}        # no `temp` in v0.9
        return frame

    def imu_frame(self) -> dict:
        return {"T": 1002, "r": self.roll, "p": self.pitch, "y": round(self.yaw_deg % 360, 2), "ax": 0, "ay": 0, "az": 1000,
                "gx": 0, "gy": 0, "gz": round(math.degrees(self.w), 2), "mx": 0, "my": 0, "mz": 0, "temp": 30.0}

    # ---- physics ----------------------------------------------------
    def wheel_speeds(self) -> Tuple[float, float]:
        def one(c: float) -> float:
            return 0.0 if abs(c) < DEADBAND else c / 0.5 * MAX_WHEEL_SPEED
        return one(self.L), one(self.R)

    def advance(self) -> None:
        """Integrate motion, watchdog and battery up to the clock's current time."""
        now = self.clock()
        t = self.t_last
        while t < now - 1e-9:
            dt = min(SUBSTEP, now - t)
            t += dt
            self._substep(t, dt)
        self.t_last = now

    def _substep(self, t: float, dt: float) -> None:
        hb = self.heartbeat_ms
        if (self.L or self.R) and self.failsafe_on() and (t - self.last_motion_t) * 1000.0 > hb:
            self.L = self.R = 0.0
            self.events.append((t, "watchdog_stop", f"no motion command for {hb} ms"))
        vl, vr = self.wheel_speeds()
        scale = self.world.speed_scale(self) if self.world else 1.0
        self.v = (vl + vr) / 2.0 * scale
        self.w = (vr - vl) / TRACK * scale
        if self.v or self.w:
            th = self.theta + self.w * dt
            x = self.x + self.v * math.cos(th) * dt
            y = self.y + self.v * math.sin(th) * dt
            if self.world is None or self.world.accept(self, x, y, t):
                self.x, self.y, self.theta = x, y, th
                self.distance += abs(self.v) * dt
            else:
                self.v = 0.0
            self.yaw_deg += math.degrees(self.w * dt)
        self.batt_drain += 0.0003 * dt * (1 + 4 * (abs(self.L) + abs(self.R)))        # APPROX
        self.yaw_deg += 0.008 * dt                                                    # F7 drift APPROX (about 0.5 deg/min)
