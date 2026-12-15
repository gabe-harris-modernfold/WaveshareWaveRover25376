"""Open-loop skid-steer kinematics: twist (m/s, rad/s) -> T:1 wheel commands.

The WAVE ROVER has no encoders, so this is a calibrated linear map, not velocity control.
Calibrate max_wheel_speed and track_width on the real robot (docs/ai-context/open-questions.md).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from .commands import SPEED_LIMIT


@dataclass
class DiffDriveConfig:
    track_width: float = 0.125       # m, firmware TRACK_WIDTH for WAVE ROVER (mainType 1)
    max_wheel_speed: float = 0.85    # m/s at T:1 = 0.5 (community estimate; vendor claims 1.25)
    deadband: float = 0.02           # below this sent as 0; motors need ~0.05 straight, ~0.18 to spin


def twist_to_wheels(v: float, w: float, cfg: DiffDriveConfig = DiffDriveConfig()) -> Tuple[float, float]:
    """Return (L, R) for T:1, each in [-0.5, 0.5]. Scales both sides to preserve curvature when saturated."""
    v_l = v - w * cfg.track_width / 2.0
    v_r = v + w * cfg.track_width / 2.0
    l = v_l / cfg.max_wheel_speed * SPEED_LIMIT
    r = v_r / cfg.max_wheel_speed * SPEED_LIMIT
    peak = max(abs(l), abs(r))
    if peak > SPEED_LIMIT:
        l, r = l * SPEED_LIMIT / peak, r * SPEED_LIMIT / peak
    l = 0.0 if abs(l) < cfg.deadband else l
    r = 0.0 if abs(r) < cfg.deadband else r
    return l, r
