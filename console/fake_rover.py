"""Rover Console: a pretend rover for --demo, the previews and the tests. No hardware.

It is the Rover Deck's demo rover (deck/demo.py: feedback, IMU, the made-up room for the P1 sensors) with the
project firmware's status replies added, shaped as firmware/wave_rover/*.h builds them: health (T:160), event log
(161), crash records (162), sensor poller counters (152), emote engine (154), clock (155), sensor power (156), build
(157), history rings (158), speech (159), serial line (163), I2C scan (145) and wheel trim (139). Every number in
them is made up. It logs each command it gets, so the tests can check what the console sent.

Its sensors tell one story, so that the fusion page has something true to find: every MOVES_S seconds the pretend
rover turns right and back, drives 0.9 m towards the wall ahead and back, and is picked up and put down (`pose`).
The IMU, the compass, the ToF's room, the board's own attitude and the battery current all follow that one motion;
the gyro has a bias, the compass meets a piece of steel for three seconds, and the board's yaw drifts.
"""
import math
import random
import time

import _paths  # noqa: F401
import perception as pc
from demo import DemoTransport
from eyes import NAMES

MOVES_S = 48.0                # one lap of the made-up motion
GYRO_BIAS = (0.35, -0.22, 0.28)   # deg/s: for the fusion to find
G_REST = 990.0                # mg the accelerometer totals at rest (the real one reads 980 to 1000)
FIELD_H, FIELD_V = 21.2, 50.4     # uT across and down: 54.7 uT at a 67.2 deg dip, as on the bench 2026-12-18
MAG_CENTRE = (-4.0, -28.0, -0.6)  # the magnetometer's hard-iron offsets (compass.MAG_CENTRE, fusion.MAG_CENTRE_Z)
PACK_OHM = 0.18               # the pack's internal resistance: also for the fusion to find
YAW_DRIFT_DPS = 0.05          # how fast the board's own yaw wanders


def _ease(s: float, t0: float, t1: float) -> float:
    """0 before t0, 1 after t1, a smooth step between."""
    x = max(0.0, min(1.0, (s - t0) / (t1 - t0)))
    return x * x * (3.0 - 2.0 * x)


def pose(s: float) -> tuple:
    """The made-up motion at second s of its lap: (degrees turned right, metres driven forward, roll, pitch, how
    far off the ground 0..1)."""
    s %= MOVES_S
    lift = _ease(s, 38.0, 39.0) - _ease(s, 41.0, 42.0)
    return (60.0 * (_ease(s, 5.0, 9.0) - _ease(s, 13.0, 17.0)), 0.9 * (_ease(s, 21.0, 25.0) - _ease(s, 30.0, 34.0)),
            lift * (-10.0 + 3.0 * math.sin(s * 5.0)), lift * (18.0 + 4.0 * math.sin(s * 3.3)), lift)

# The fake day the eyes live through: (seconds it lasts, emote, why), round and round.
EMOTE_SCRIPT = ((7, "sleepy", "waking"), (16, "calm", "idle"), (9, "happy", "sees you"), (5, "sparkle", "sees you"),
                (11, "happy", "sees you"), (8, "curious", "idle"), (12, "scanning", "cruising"),
                (6, "focused", "tracking"), (5, "wary", "obstacle"), (6, "frustrated", "blocked"),
                (7, "determined", "full power"), (5, "dizzy", "spinning"), (14, "calm", "idle"),
                (4, "alarmed", "picked up"), (6, "surprised", "idle"), (18, "thinking", "idle"),
                (10, "sleepy", "dozing"), (12, "asleep", "asleep"))
TASKS = (("serial", 0, 3, 310), ("http", 0, 12, 5200), ("module", 0, 1, 40), ("espnow", 0, 1, 60),
         ("wheels", 10, 14, 120), ("guard", 0, 1, 30), ("oled", 500, 380, 20600), ("imu", 10, 1040, 1580),
         ("hist", 0, 2, 240), ("sensors", 0, 21, 9400), ("eyes", 0, 9, 3100), ("time", 250, 6, 90),
         ("ota", 100, 4, 70), ("speech", 0, 1, 55), ("feedbk", 0, 2, 900), ("hbeat", 0, 1, 25),
         ("power", 1000, 2950, 3400), ("diag", 1000, 160, 420), ("logecho", 0, 1, 45))
SCAN = (("0x0C", "mag"), ("0x2A", "radar"), ("0x30", "tof"), ("0x39", "spec"), ("0x3C", "oled"), ("0x40", "speech"),
        ("0x42", "ina219"), ("0x50", "eyes"), ("0x69", "thermal"), ("0x6B", "imu"))
BOOT_LOG = ((29, "B", "boot 3 sw build 0588385"), (5438, "I", "imu: sample locking on"),
            (5999, "I", "no arm or gimbal set (module 0): servo start-up skipped"),
            (7445, "I", "wifi: home network up, 192.168.4.88"), (7778, "I", "ready in 7777 ms, heap 70488, 1 crash records"),
            (9120, "I", "time: synced by ntp"), (22790, "I", "i2c: late scan, 10 devices"))
LATER_LOG = ((31, "W", "loop pass 262 ms (oled)"), (58, "I", "ap: device joined"), (97, "W", "/js: not JSON"),
             (140, "I", "eyes: light flash sparkle"), (188, "E", "as7341: read failed (-4)"), (236, "I", "ap: device left"))
OLD_LOG = ((190794, "W", "crash test: panic"),)
CRASH = {"n": 1, "reason": "panic", "build": "bb0fa54+", "utc": 1798059297, "up": 190800, "stage": "diag",
         "stall": 0, "rst": [12, 12], "boot": 1, "streak": 1, "last": {"T": 162, "src": "http", "ms": 190292},
         "heap": 67184, "heap_min": 57200, "v": 11.81, "pwm": [0, 0], "sta": 1, "rssi": -44, "loop_max": 226, "cut": 0,
         "dump": {"task": "loopTask", "pc": "0x400d7529", "cause": 29, "vaddr": "0x00000000",
                  "bt": ["0x400d7529", "0x400d84cc", "0x400dafb7", "0x401037c9"], "corrupt": 0,
                  "elf": "3708998331fd5b46"},
         "log": [[185438, "I", "imu: sample locking on"], [190794, "W", "crash test: panic"]]}


class FakeRover(DemoTransport):
    def __init__(self, fail: bool = False, v: float = 11.62, lag: float = 0.0, t0: float = None):
        super().__init__(fail=fail, v=v, lag=lag)
        self.t0 = time.monotonic() if t0 is None else t0     # "boot": the fake uptime counts from here
        self.radar_mode = 1
        self._out = None
        self.power = {k: 1 for k in ("amg", "as", "rad", "oled", "imu", "ina", "eyes", "tof")}
        self.eyes = {"on": 1, "auto": 1, "br": 100, "fl": 1, "manual": None}
        self.baud = 115200
        self.cmds = 0
        self._rnd = random.Random(7)
        self._spun = 0.0                                      # degrees a typed wheel command has turned it (the demo's spin)
        self._spin = None                                     # (made at, the rings' rows): the scan spin T:158 hands out

    # ---- the made-up motion
    def moves(self) -> dict:
        """Where the pretend rover is in its lap, and how fast everything is changing."""
        s, h = self.up() - 400.0, 0.02
        now, a, b = pose(s), pose(s - h), pose(s + h)
        rate = [(y - x) / (2.0 * h) for x, y in zip(a, b)]
        acc = (a[1] - 2.0 * now[1] + b[1]) / (h * h)
        steel = 14.0 if 26.0 <= s % MOVES_S < 29.0 else 0.0   # uT on mx: a tool put down beside the rover
        moving = abs(rate[1]) > 0.02 or abs(rate[0]) > 1.0 or now[4] > 0.02
        return {"turn": now[0], "x": now[1], "roll": now[2], "pitch": now[3], "turn_dps": rate[0], "v": rate[1],
                "roll_dps": rate[2], "pitch_dps": rate[3], "acc": acc, "steel": steel, "moving": moving, "s": s}

    def amps(self) -> float:
        m, up = self.moves(), self.up()
        return (0.188 + 0.022 * math.sin(up / 4.0) + 0.009 * math.sin(up * 2.1) + 3.6 * abs(m["v"])
                + 0.03 * abs(m["turn_dps"]))

    def _imu(self, msg: dict) -> None:
        """The T:1002 frame the motion gives: accelerometer, gyro and magnetometer all from the one pose."""
        m, n = self.moves(), self._rnd.gauss
        shake, rattle = (20.0, 1.0) if m["moving"] else (2.4, 0.08)
        r, p, h = math.radians(m["roll"]), math.radians(m["pitch"]), math.radians(self.yaw)
        # the IMU's axes (x back, y right, z up) in north, east, up
        fwd, right, up = (math.cos(h), math.sin(h), 0.0), (-math.sin(h), math.cos(h), 0.0), (0.0, 0.0, 1.0)
        f1 = [f * math.cos(p) + u * math.sin(p) for f, u in zip(fwd, up)]            # nose up by the pitch
        u1 = [-f * math.sin(p) + u * math.cos(p) for f, u in zip(fwd, up)]
        y = [a * math.cos(r) + u * math.sin(r) for a, u in zip(right, u1)]           # left side down by the roll
        z = [-a * math.sin(r) + u * math.cos(r) for a, u in zip(right, u1)]
        x = [-v for v in f1]
        field = (FIELD_H, 0.0, -FIELD_V)                                             # north and down
        mag = [sum(a * b for a, b in zip(axis, field)) + c for axis, c in zip((x, y, z), MAG_CENTRE)]
        gz = msg.get("gz", 0.0) - m["turn_dps"]                                       # (the demo's spin is already in)
        msg.update(
            r=round(m["roll"] + 0.15 * n(0, 1), 2), p=round(m["pitch"] + 0.15 * n(0, 1), 2),
            y=round((180.0 - self.yaw + YAW_DRIFT_DPS * m["s"]) % 360.0 - 180.0, 1),
            ax=round(G_REST * x[2] - m["acc"] / 9.80665 * 1000.0 + n(0, shake)), ay=round(G_REST * y[2] + n(0, shake)),
            az=round(G_REST * z[2] + n(0, shake)),
            gx=round(m["roll_dps"] + GYRO_BIAS[0] + n(0, rattle), 2), gy=round(m["pitch_dps"] + GYRO_BIAS[1] + n(0, rattle), 2),
            gz=round(gz + GYRO_BIAS[2] + n(0, rattle), 2),
            mx=round(mag[0] + m["steel"]), my=round(mag[1]), mz=round(mag[2]))

    # ---- the made-up state
    def up(self) -> float:
        return time.monotonic() - self.t0 + 400.0            # it has been running a while

    def emote(self) -> tuple:
        """(emote id, name, why, light flashes started so far) at this moment."""
        if self.eyes["manual"]:
            e, until = self.eyes["manual"]
            if time.monotonic() < until:
                return e, NAMES[e], "manual", 0
            self.eyes["manual"] = None
        total = sum(s[0] for s in EMOTE_SCRIPT)
        t = self.up() - 400.0
        laps, at = divmod(t, total)
        flashes = int(laps) + (1 if at > 37 else 0)          # one a lap, with the sparkle
        for secs, name, why in EMOTE_SCRIPT:
            if at < secs:
                why = why if self.eyes["auto"] else "auto off"
                return NAMES.index(name), name, why, flashes
            at -= secs
        return 1, "calm", "idle", flashes

    def volts(self) -> float:
        """At the terminals: the rest voltage less what the current drops across the pack's resistance."""
        return round(self.v - 0.00004 * self.up() - PACK_OHM * self.amps(), 2)

    # ---- transport
    def start_reader(self, h) -> None:
        self._out = h
        self._h = self._dress

    def _dress(self, msg: dict) -> None:
        """The Deck demo's frames with the project firmware's extras."""
        t, up = msg.get("T"), self.up()
        if t == 1001:
            m = self.moves()
            msg.update(r=round(m["roll"], 2), p=round(m["pitch"], 2),
                       y=round((180.0 - self.yaw + YAW_DRIFT_DPS * m["s"]) % 360.0 - 180.0, 1))
            msg.update(v=self.volts(), temp=round(78.4 + 1.2 * math.sin(up / 40.0), 1),
                       utc=round(time.time() + 0.012 + 0.004 * math.sin(up / 11.0), 3))
            off = [k for k, on in self.power.items() if not on]
            if off:
                msg["off"] = off
            for k in ("amg", "as", "rad"):                    # a sensor switched off is not read
                if not self.power[k]:
                    msg.pop(k, None)
        elif t == 1002:
            self._imu(msg)
            msg.update(temp=round(78.4 + 1.2 * math.sin(up / 40.0), 1), imu_temp=round(35.6 + 0.3 * math.sin(up / 25.0), 2))
        elif t == 1012:
            n = lambda k: int((up - 400.0) * 1000.0 / self.stream[k]) if self.stream[k] else 0   # noqa: E731
            msg.update(reads={"tof": n("tof"), "amg": n("amg"), "as": n("as7341"), "rad": n("rad")},
                       errs={"tof": 0, "amg": 0, "as": int(up > 590), "rad": 0})
            off = [k for k in ("amg", "as", "rad") if not self.power[k]]
            if off:
                msg["off"] = off
        elif "rssi" in msg and "T" not in msg:                # T:405, with what the real reply also carries
            msg.update(ip="192.168.4.88", mac="AA:BB:CC:DD:EE:FF", wifi_mode_on_boot=3, sta_ssid="home",
                       ap_ssid="UGV", sta_password="not-a-real-password", ap_password="12345678")
        if self._out:
            self._out(msg)

    def send(self, cmd) -> None:
        if not self.fail:
            self.cmds += 1
        del self.log[:-2000]                                  # (the demo keeps every command: bound it)
        m, room = self.moves(), pc.DEMO_ROOM
        self.yaw = at = (30.0 + m["turn"] + self._spun) % 360.0
        pc.DEMO_ROOM = (room[0] - m["x"], room[1] + m["x"]) + room[2:]   # the room as seen from where it has driven to
        try:
            super().send(cmd)
        finally:
            pc.DEMO_ROOM = room
        self._spun += (self.yaw - at + 180.0) % 360.0 - 180.0     # a typed spin (the demo turns its own yaw)
        t = cmd.get("T")
        fn = getattr(self, f"_t{t}", None) if isinstance(t, int) and t >= 0 else None
        if fn and self._out:
            reply = fn(cmd)
            if reply is not None:
                self._out(reply)

    # ---- replies
    def _t160(self, cmd: dict) -> dict:
        up = self.up()
        busy = 1.0 + 0.25 * math.sin(up / 6.0)
        hz = int(6900 - 1500 * (busy - 1.0) * 4 + 120 * math.sin(up * 1.3))
        doc = {"T": 1019, "ok": 1, "build": "0588385", "up": int(up),
               "boot": {"n": 3, "reason": "sw", "ms": 7777},
               "loop": {"hz": hz, "max_ms": round(21.0 + 14.0 * abs(math.sin(up / 17.0)), 1), "slow": int(up > 431),
                        "n": int(up * 6500), "nap": 0},
               "heap": int(64800 + 900 * math.sin(up / 9.0)), "heap_min": 41800 if up > 440 else 56100,
               "heap_blk": int(48000 + 600 * math.sin(up / 13.0)),
               "ser": {"bad": 0, "ovf": 0, "drop": int(up / 90), "fb": 0, "baud": self.baud},
               "cmd": {"serial": 0, "http": self.cmds + 6200, "espnow": 0, "mission": 0, "bad_http": int(up > 497),
                       "last": 160},
               "imu": {"mode": "lock", "n": int(up * 99.7), "err": 0, "skip": int(up * 0.3), "mag_err": 0, "khz": 400},
               "pwr": {"v": f"{self.volts():.2f}", "ma": f"{1000.0 * self.amps():.0f}",
                       "mw": f"{1000.0 * self.amps() * self.volts():.0f}"},
               "guard": {"on": 1, "trips": 0, "stall": 231},
               "wifi": {"sta": 1, "rssi": round(-57 + 6 * math.sin(time.monotonic() / 7.0)), "drops": 0},
               "log": {"keep": 3, "echo": 2, "err": int(up > 588), "warn": 1 + int(up > 431) + int(up > 497),
                       "pos": 2000 + int(up)},
               "crashes": 1}
        if cmd.get("tasks", 1):
            doc["tasks"] = [[name, int(up * (1000.0 / per if per else hz)), int(avg * (busy if name in ("http", "sensors", "eyes") else 1.0)), mx]
                            for name, per, avg, mx in TASKS]
        return doc

    def _log_rows(self) -> list:
        up_ms = self.up() * 1000.0
        rows = [list(r) for r in OLD_LOG] + [list(r) for r in BOOT_LOG]
        rows += [[int(400_000 + s * 1000), l, m] for s, l, m in LATER_LOG if 400_000 + s * 1000 <= up_ms]
        return rows

    def _t161(self, cmd: dict) -> dict:
        rows = self._log_rows()
        since = cmd.get("since", 0)
        out = rows[since:]
        if cmd.get("n") and "since" not in cmd:
            out = rows[-cmd["n"]:]
        return {"T": 1020, "ok": 1, "boot": 3, "now": int(self.up() * 1000), "utc": round(time.time(), 3), "keep": 3,
                "echo": 2, "lines": out, "n": len(out), "next": len(rows), "more": 0}

    def _t162(self, cmd: dict) -> dict:
        if cmd.get("n") == 1:
            return {"T": 1021, "ok": 1, "rec": dict(CRASH)}
        if "n" in cmd:
            return {"T": 1021, "ok": 0, "err": "no such record"}
        short = {k: CRASH[k] for k in ("n", "reason", "build", "utc", "up", "stage", "stall")}
        short["dump"] = {"task": CRASH["dump"]["task"], "pc": CRASH["dump"]["pc"]}
        return {"T": 1021, "ok": 1, "boot": {"n": 3, "reason": "sw"}, "dump": {"size": 13120, "seen": 1}, "recs": [short]}

    def _t154(self, cmd: dict) -> dict:
        for k in ("on", "auto", "br", "fl"):
            if k in cmd:
                self.eyes[k] = cmd[k]
        e = cmd.get("e") or (NAMES.index(cmd["name"]) if cmd.get("name") in NAMES else None)
        if isinstance(e, int) and 1 <= e < len(NAMES):
            ms = cmd.get("ms", 6000)
            self.eyes["manual"] = (e, time.monotonic() + (ms / 1000.0 if ms else 1e9))
        e, name, why, flashes = self.emote()
        doc = {"T": 1013, "ok": 1, "on": self.eyes["on"] and self.power["eyes"], "auto": self.eyes["auto"], "e": e,
               "name": name, "why": why, "br": self.eyes["br"], "present": 1, "nack": 0, "fl": self.eyes["fl"],
               "fln": flashes, "led": 1}
        if cmd.get("list"):
            doc["names"] = list(NAMES[1:])
        return doc

    def _t155(self, cmd: dict) -> dict:
        now = time.time()
        return {"T": 1014, "ok": 1, "on": 1, "run": 1, "sta": 1, "valid": 1, "src": "ntp", "epoch": round(now, 3),
                "local": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now - 4 * 3600)), "tz": "<-04>4",
                "srv": "pool.ntp.org", "age": int(self.up() % 3600), "n": 1 + int(self.up() / 3600)}

    def _t156(self, cmd: dict) -> dict:
        if "all" in cmd:
            self.power.update({k: 1 if cmd["all"] else 0 for k in self.power if k != "tof"})
        for k in self.power:
            if k in cmd and k != "tof":
                self.power[k] = 1 if cmd[k] else 0
        return {"T": 1015, "ok": 0 if cmd.get("tof") == 0 else 1, **self.power}

    def _t157(self, cmd: dict) -> dict:
        return {"T": 1016, "ok": 1, "build": "0588385", "elf": "9f41c2d07ab3e615", "part": "app1", "state": "valid",
                "key": 1, "sta": 1, "slot": 1966080, "size": 1289472, "last": "", "up": int(self.up())}

    def _ring_rows(self, cmd: dict) -> dict:
        """A page of ring rows. The pretend rings hold one scan spin of a made-up room (tof_cloud.DEMO_SCENE), ended a
        few seconds ago, so the CLOUD page has an all-round cloud to build; the gyro counts 1.5 % too much and the
        frames are 0.22 s old, for the loop closing and the age fit to find."""
        from wave_rover import tof_cloud as tc
        now = int(self.up() * 1000)
        if self._spin is None or now - self._spin[0] > 25000:
            mount = tc.ToFMount(pitch_deg=pc.TOF_PITCH_DEG, height_m=pc.TOF_HEIGHT_M)
            tof, imu = tc.synth_spin(tc.DEMO_SCENE, mount, gyro_scale=1.015, lag_s=0.22, noise=0.008)
            shift = now - 3000 - imu[-1][0]
            amg = [[t + shift, 24.0, [22.0] * 64] for t, _ in tof]
            self._spin = (now, {"tof": [[t + shift, f] for t, f in tof], "imu": [[r[0] + shift] + r[1:] for r in imu],
                                "amg": amg})
        rows = self._spin[1].get(cmd["s"])
        if rows is None:
            return {"T": 1017, "ok": 0, "err": "the demo keeps tof, imu and amg rows only"}
        since = cmd.get("since")
        rows = [r for r in rows if since is None or r[0] > since]
        n = int(cmd.get("n") or len(rows))
        return {"T": 1017, "s": cmd["s"], "now": now, "utc": round(time.time(), 3), "n": len(rows[:n]),
                "more": int(len(rows) > n), "rows": rows[:n]}

    def _t158(self, cmd: dict) -> dict:
        if "s" in cmd:
            return self._ring_rows(cmd)

        def ring(key: str, cap: int) -> dict:
            iv = 100 if key == "imu" else self.stream["as7341" if key == "as" else key]
            n = min(cap, int(30000 / iv)) if iv else 0
            return {"n": n, "cap": cap, "iv": iv, "span": n * iv, "age": 40 if n else -1}

        return {"T": 1017, "ok": 1, "win": 30000, "now": int(self.up() * 1000), "utc": round(time.time(), 3),
                "s": {"tof": ring("tof", 160), "amg": ring("amg", 160), "as": ring("as", 160), "rad": ring("rad", 320),
                      "imu": ring("imu", 310)}}

    def _t159(self, cmd: dict) -> dict:
        return {"T": 1018, "ok": 1, "st": "idle", "left": 0, "q": 1024, "err": 0}

    def _t163(self, cmd: dict) -> dict:
        return {"T": 1022, "baud": self.baud, "was": self.baud, "trial": 0, "boot": 115200,
                "rates": [115200, 230400, 460800, 500000, 576000, 921600, 1000000, 1500000, 2000000]}

    def _t145(self, cmd: dict) -> dict:
        return {"T": 1006, "n": len(SCAN), "addr": [a for a, _ in SCAN], "name": [n for _, n in SCAN],
                "us": 1700 if cmd.get("q") else 15900, "q": 1 if cmd.get("q") else 0}

    def _t139(self, cmd: dict) -> dict:
        return {"T": 139, "L": 1, "R": 1}
