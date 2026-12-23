"""Rover Deck: a pretend rover and a pretend pad, for --demo, the previews and the tests. No hardware."""
import math
import time

import _paths  # noqa: F401  local/ on the import path
import perception as pc
from compass import MAG_CENTRE



class DemoTransport:
    """Pretends to be a rover: answers T:130 with a feedback frame. fail=True simulates a dead link."""

    wifi = True                       # the link asks it for a Wi-Fi signal, as it asks a rover over HTTP
    fb = True                         # answers a wheel command's "fb" read, as the project firmware does

    def __init__(self, fail: bool = False, v: float = 11.6, lag: float = 0.0):
        self.fail, self.v, self._h, self.log = fail, v, None, []
        self.lag = lag                # seconds each command takes, as a Wi-Fi round trip would (0: none)
        self.right = 0.0              # last T:1 R, for a crude carpet spin in T:126 replies
        self.yaw, self._yaw_at = 30.0, None   # demo heading, deg clockwise from north, turned by the fake gz
        self.stream = dict(pc.STREAM_OFF)     # T:152 intervals, ms: the made-up P1 sensors (perception.demo_scene)
        self.radar_mode = 0                   # the fake radar starts in presence mode, so the Deck has to switch it
        self._due = {}

    def send(self, cmd) -> None:
        if self.fail:
            raise TimeoutError("timed out")
        if self.lag:                  # a made-up round trip: mostly quick, now and then a slow one
            time.sleep(self.lag * (1.0 + 0.5 * math.sin(time.monotonic() * 1.7) + (2.5 if len(self.log) % 23 == 0 else 0.0)))
        self.log.append(cmd)
        if cmd.get("T") == 405 and self._h:          # the rover's Wi-Fi signal: it drifts between -50 and -64 dBm
            now = time.monotonic()
            self._h({"ip": "demo", "rssi": round(-57 + 6 * math.sin(now / 7.0) + math.sin(now * 1.3)), "mac": "demo"})
        if cmd.get("T") == 1:
            self.right = float(cmd.get("R", 0.0)) if cmd.get("L", 0.0) == -cmd.get("R", 0.0) else 0.0
        if cmd.get("T") == 152 and self._h:
            for k, key in (("tof", "tof"), ("amg", "amg"), ("as7341", "as"), ("rad", "rad")):
                if key in cmd:
                    self.stream[k] = cmd[key]
            self._h({"T": 1012, "tof": self.stream["tof"], "amg": self.stream["amg"], "as": self.stream["as7341"],
                     "rad": self.stream["rad"], "fb": 0, "fbms": 0, "present": list(pc.KEYS)})
        if cmd.get("T") == 150 and self._h:
            self.radar_mode = cmd.get("m", self.radar_mode)
            self._h(dict(pc.demo_scene(time.monotonic(), self.radar_mode, self.yaw)["rad"], T=1010, ok=1))
        ask = cmd.get("T")
        if ask == 1 and cmd.get("fb") and self.fb:   # a wheel command that brings a reading back with it
            ask = 130 if cmd["fb"] == 1 else cmd["fb"]
        if ask == 130 and self._h:
            msg = {"T": 1001, "L": 0, "R": 0, "r": 1.2, "p": -0.8, "y": 143.5, "temp": 31.2, "v": self.v}
            now = time.monotonic()
            scene = None
            for k, key in (("tof", "tof"), ("amg", "amg"), ("as7341", "as"), ("rad", "rad")):
                if self.stream[k] and now >= self._due.get(k, 0.0):      # each new reading rides once
                    scene = scene or pc.demo_scene(now, self.radar_mode, self.yaw)
                    msg[key] = scene[key]
                    self._due[k] = now + self.stream[k] / 1000.0
            self._h(msg)
        if ask == 126 and self._h:                   # still below 0.21, then about 580 deg/s per unit (spin sweeps)
            a = abs(self.right)
            gz = math.copysign((a - 0.20) * 580.0, self.right) if a >= 0.21 else 0.0
            now = time.monotonic()
            if self._yaw_at is not None:
                self.yaw = (self.yaw - gz * min(0.5, now - self._yaw_at)) % 360.0
            self._yaw_at = now
            h = math.radians(self.yaw)                # field as the magnetometer would see it (x back, y right)
            k = now * 6.0                             # a little made-up rumble on everything else
            self._h({"T": 1002, "r": round(1.2 + 0.4 * math.sin(k / 2), 2), "p": round(-0.8 + 0.3 * math.sin(k / 3), 2),
                     "y": round((180.0 - self.yaw) % 360.0 - 180.0, 1),
                     "ax": round(-14 + 9 * math.sin(k * 1.7)), "ay": round(6 + 6 * math.sin(k * 1.3)),
                     "az": round(1004 + 14 * math.sin(k * 2.3)), "gx": round(0.6 * math.sin(k * 1.1), 2),
                     "gy": round(-0.4 * math.sin(k * 0.9), 2), "gz": gz,
                     "mx": round(MAG_CENTRE[0] - 20.0 * math.cos(h)), "my": round(MAG_CENTRE[1] - 20.0 * math.sin(h)),
                     "mz": round(-38 + math.sin(k / 9)), "temp": 31.2})

    def start_reader(self, h) -> None:
        self._h = h

    def close(self) -> None:
        pass


class DemoPad:
    name = "Demo pad (simulated)"

    def __init__(self, active: bool = True):
        self.t0, self.active = time.monotonic(), active

    def axis(self, k: str) -> float:
        t = time.monotonic() - self.t0
        return {"ly": -0.7, "lx": 0.6 * math.sin(t), "rt": 0.5}.get(k, 0.0) if self.active else 0.0

    def button(self, k: str) -> bool:
        return False
