"""High-level Rover API with keep-alive for the firmware's ~3 s motion watchdog."""
from __future__ import annotations

import threading
import time
from typing import Callable, List, Optional, Tuple

from . import commands as c
from .kinematics import DiffDriveConfig, twist_to_wheels


class Rover:
    def __init__(self, transport, keepalive_hz: float = 5.0, kinematics: DiffDriveConfig = DiffDriveConfig()):
        self.t = transport
        self.kin = kinematics
        self._period = 1.0 / keepalive_hz
        self._wheels: Tuple[float, float] = (0.0, 0.0)
        self._lock = threading.Lock()
        self._listeners: List[Callable[[dict], None]] = []
        self.last_feedback: Optional[dict] = None
        self._running = True
        self.t.start_reader(self._on_feedback)
        self._thread = threading.Thread(target=self._keepalive, daemon=True)
        self._thread.start()

    # motion ------------------------------------------------------------
    def set_wheels(self, left: float, right: float) -> None:
        with self._lock:
            self._wheels = (left, right)
        self.t.send(c.speed(left, right))

    def drive(self, v: float, w: float) -> None:
        """Drive with linear v (m/s) and angular w (rad/s), open loop."""
        self.set_wheels(*twist_to_wheels(v, w, self.kin))

    def stop(self) -> None:
        self.set_wheels(0.0, 0.0)

    # other -------------------------------------------------------------
    def send(self, cmd: dict) -> None:
        self.t.send(cmd)

    def add_listener(self, fn: Callable[[dict], None]) -> None:
        self._listeners.append(fn)

    def _on_feedback(self, msg: dict) -> None:
        self.last_feedback = msg
        for fn in self._listeners:
            fn(msg)

    def _keepalive(self) -> None:
        while self._running:
            time.sleep(self._period)
            with self._lock:
                l, r = self._wheels
            if l or r:
                try:
                    self.t.send(c.speed(l, r))
                except Exception:  # transport hiccup; next tick retries
                    pass

    def close(self) -> None:
        self._running = False
        try:
            self.stop()
        finally:
            self._thread.join(timeout=1.0)
            self.t.close()

    def __enter__(self) -> "Rover":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
