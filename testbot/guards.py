"""Guard rails between the bot and any rover (spec section 7). The same guard is used in Sim so it is tested too."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

DRIVE_CMDS = (1, 11, 13)
# Commands a scenario may send by default.
DEFAULT_ALLOW = {1, 3, -3, 126, 130, 131, 132, 136, 143}
# Never allowed without an explicit unlock, whatever the scenario (spec section 7, item 1).
BLOCKED_NOTES = {
    **{t: "WiFi configuration" for t in range(401, 409)},
    **{t: "mission write/delete/play" for t in range(200, 250)},
    4: "module type", 900: "main type", 2: "motor PID", 11: "raw PWM (debug only)",
}


class GuardAbort(Exception):
    """Raised when a blocked command is requested twice (an automatic abort rule)."""


class Guard:
    def __init__(self, speed_cap: float = 0.5, allow=None, unlock: Optional[dict] = None):
        self.speed_cap = speed_cap
        self.allow = set(DEFAULT_ALLOW if allow is None else allow)
        self.unlock = dict(unlock or {})          # {T: reason}; spec: an unlock needs a reason
        self.blocked: List[Tuple[str, str]] = []  # (command text, reason)
        self.latched = False                      # stop latch: refuses motion until cleared
        self.clamped = 0

    def latch_stop(self, on: bool = True) -> None:
        self.latched = on

    def check(self, cmd) -> Tuple[Optional[dict], str]:
        """Returns (command to send or None, reason). A clamped command is returned changed, with reason 'clamped'."""
        if not isinstance(cmd, dict) or isinstance(cmd.get("T"), bool) or not isinstance(cmd.get("T"), int):
            return self._block(cmd, "not a command object with an integer T")
        t = cmd["T"]
        if t in self.unlock:
            return cmd, "unlocked: " + self.unlock[t]
        if t in BLOCKED_NOTES:
            return self._block(cmd, f"blocked: {BLOCKED_NOTES[t]}")
        if t not in self.allow:
            return self._block(cmd, f"T:{t} is not on the allow-list")
        if t == 136:
            v = cmd.get("cmd")
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 200 <= v <= 3000:
                return self._block(cmd, "T:136 must be 200..3000 ms (a value <= 0 disables the failsafe, defect F1)")
        if t in DRIVE_CMDS:
            vals = [cmd.get(k) for k in ("L", "R")] if t != 13 else [cmd.get("X"), cmd.get("Z")]
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vals):
                return self._block(cmd, "drive values must be finite numbers")
            moving = any(abs(v) > 1e-9 for v in vals)
            if moving and self.latched:
                return self._block(cmd, "stop latch is on")
            if t == 1:
                fixed = {"T": 1, "L": self._cap(cmd["L"]), "R": self._cap(cmd["R"])}
                if fixed != cmd:
                    self.clamped += 1
                    return fixed, "clamped"
        return cmd, "ok"

    def _cap(self, v: float) -> float:
        return round(max(-self.speed_cap, min(self.speed_cap, float(v))), 3)

    def _block(self, cmd, reason: str):
        text = str(cmd)[:120]
        if any(text == b[0] for b in self.blocked):
            self.blocked.append((text, reason))
            raise GuardAbort(f"blocked command requested twice: {text} ({reason})")
        self.blocked.append((text, reason))
        return None, reason
