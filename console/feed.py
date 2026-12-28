"""Rover Console: the feed. One worker thread owns the transport, asks the rover for everything it can report, and
keeps what comes back for the window to draw. No Qt here: the tests drive it against the fake rover.

What it sends on its own is a fixed list of status requests (POLLS), each of which only reads, plus, while
"P1 reads" is on, the sensor poller's intervals ({"T":152}: it never blocks and never touches the motors). It never
sends a motion command. A command typed by the user goes through `submit`, which sorts it first (`classify`):

  never     refused whatever is ticked: a heartbeat of 0 or less switches the firmware's motion failsafe off
  motion    wheels, arm, gimbal, missions: refused until "allow motion" is ticked
  confirm   restarts, erases, changes Wi-Fi, stops the motors or crashes the board: the window asks first
  ok        the rest

Over Wi-Fi each command is its own HTTP connection and the board serves one at a time, so the slot goes to the poll
that is most overdue; when the link is slow everything thins out evenly. A poll the firmware does not answer (stock
firmware, an older project build) is asked eight times less often. Passwords and the update key never reach the
traffic view, the stored frames or a snapshot (`redact`).
"""
import json
import math
import threading
import time
from collections import deque
from typing import Callable, Optional

import _paths  # noqa: F401  core/, local/ and deck/ on the import path
import perception as pc
from compass import FIT_BINS, FIT_R, FIT_RES, Compass, fit_circle
from fusion import Fusion
from history import History
from wave_rover import SerialTransport
from wave_rover import commands as c

LINK_TIMEOUT_S = 3.0
SERIAL_REPLY_S = 0.6          # serial: how long a poll waits for its reply
RATES = {"FAST": 0.5, "NORMAL": 1.0, "SLOW": 3.0}      # every poll's period is multiplied by this
STREAM_MS = {"tof": 200, "amg": 200, "as": 1000, "rad": 200}   # P1 read intervals this console asks for
QUIET_AFTER = 3               # a poll unanswered this many times running is taken as not supported
QUIET_K = 8.0                 # ... and asked this many times less often
FIRMWARE_FAILSAFE_S = 3.0     # the firmware stops the wheels this long after the last motion command (default)
TEXT_MAX = 3000               # a frame's text in the traffic view is cut here

MOTION_T = {1, 11, 13}
MOVES_T = MOTION_T | set(range(100, 126)) | {133, 134, 137, 141, 144, 210, 242, 1041, 113, 114, 132}
CONFIRM_T = {
    2: "sets the motor PID", 4: "changes the module type", 127: "calibrates the IMU: keep the rover still",
    129: "overwrites the IMU offsets", 138: "changes the wheel trim", 140: "saves the wheel trim to flash",
    146: "stops the motors and may block for 9 s", 201: "writes a file to flash", 203: "deletes a file",
    204: "edits a file", 205: "edits a file", 206: "edits a file", 208: "edits a file",
    300: "changes ESP-NOW", 301: "changes ESP-NOW", 303: "changes ESP-NOW", 304: "changes ESP-NOW",
    305: "sends over ESP-NOW", 306: "sends over ESP-NOW",
    401: "changes Wi-Fi: the link may be lost", 402: "changes Wi-Fi: the link may be lost",
    403: "changes Wi-Fi: the link may be lost", 404: "changes Wi-Fi: the link may be lost",
    406: "saves the Wi-Fi settings", 407: "changes Wi-Fi: the link may be lost", 408: "switches Wi-Fi off",
    501: "changes a servo's ID", 502: "sets a servo's middle", 503: "sets a servo's PID",
    600: "restarts the board", 603: "resets the boot mission", 604: "erases the saved settings (NVS)",
    900: "changes the chassis type",
}
CONFIRM_T.update({t: "edits a mission" for t in range(220, 232)})
SECRET_KEYS = ("password", "key", "nonce")
WIFI_KEEP = ("ip", "rssi", "mac", "wifi_mode_on_boot", "sta_ssid", "ap_ssid")
EMOTE_KEEP = 5000


def classify(cmd) -> tuple:
    """(verdict, why) for a command the user typed: "ok", "confirm", "motion" or "never"."""
    if not isinstance(cmd, dict) or not isinstance(cmd.get("T"), int) or isinstance(cmd.get("T"), bool):
        return "never", "not a command: it needs a whole number T"
    t = cmd["T"]
    if t == 136:
        ms = cmd.get("cmd")
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not 200 <= ms <= 3000:
            return "never", "heartbeat must be 200..3000 ms: 0 or less switches the motion failsafe off"
        return "confirm", "changes how long the wheels run without a command"
    if t in MOTION_T and all(cmd.get(k, 0) == 0 for k in ("L", "R", "X", "Z")):
        return "ok", ""                                    # a stop is never refused
    if t in MOVES_T:
        return "motion", "moves the rover or a part of it"
    if t in CONFIRM_T:
        return "confirm", CONFIRM_T[t]
    if t == 162 and "test" in cmd:
        return "confirm", "crashes the board on purpose"
    if t in (158, 161, 162) and cmd.get("clr"):
        return "confirm", "deletes what the board has recorded"
    if t == 157 and ("key" in cmd or "ok" in cmd):
        return "confirm", "changes the update key or accepts the build on trial"
    if t == 163 and "baud" in cmd:
        return "confirm", "changes the serial line's speed"
    if t == 150 and any(k in cmd for k in ("m", "save", "restart", "thr", "min", "max", "micro")):
        return "confirm", "stops the motors; a radar save is kept in its flash"
    if t == 155 and any(k in cmd for k in ("srv", "tz", "on", "epoch")):
        return "confirm", "changes the clock settings (saved)"
    return "ok", ""


def redact(obj):
    """A copy with every password, key and nonce replaced by ***."""
    if isinstance(obj, dict):
        return {k: ("***" if any(s in str(k).lower() for s in SECRET_KEYS) and not isinstance(v, (dict, list))
                    and v not in (0, 1, "", None) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def compact(obj) -> str:
    s = json.dumps(obj, separators=(",", ":"))
    return s if len(s) <= TEXT_MAX else s[:TEXT_MAX] + f" … ({len(s)} B)"


CENTRE_FAR_UT = 8.0          # a newly fitted compass centre this far from the kept one is a new centre (parts moved),
                             # not the motors' shift (about 5 uT)
WAY_GZ_DPS = 10.0            # turning at least this fast one way: the reading belongs to a spin that way
WAY_KEEP = 600               # readings kept for each way
WAY_EVERY = 10               # fit again after this many new ones


def _apart(a: tuple, b: tuple) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


class CentreKeeper:
    """Which hard-iron centre the compass uses. A spin under power fits a centre shifted by the motors' current, one
    way for a counter-clockwise spin and the other way for a clockwise one (measured 2026-12-28: +4.6 and -5.4 uT
    along the rover; the midpoint was 0.5 uT from the parked centre). So the readings of each way are fitted apart,
    and a full circle each way gives their midpoint. The compass's own fit mixes both ways and the parked readings:
    it is used only when nothing is kept yet, or when it is far from what is kept."""

    def __init__(self, kept: Optional[tuple] = None):
        self.kept = kept
        self.by_way: dict = {}                 # "ccw" / "cw" -> the centre fitted from a full circle that way
        self._pts = {"ccw": deque(maxlen=WAY_KEEP), "cw": deque(maxlen=WAY_KEEP)}
        self._new = {"ccw": 0, "cw": 0}
        self.changes = 0                       # times the centre in use changed
        self.note = ""

    def reset(self, kept: Optional[tuple]) -> None:
        self.kept, self.by_way, self.note = kept, {}, ""
        for q in self._pts.values():
            q.clear()

    def _use(self, centre: tuple, note: str) -> None:
        self.note = note
        if centre != self.kept:
            self.kept = centre
            self.changes += 1

    def sample(self, mx, my, gz) -> None:
        """One magnetometer reading with the turn rate (gyro zero taken off), + = counter-clockwise."""
        if not all(isinstance(v, (int, float)) for v in (mx, my, gz)) or abs(gz) < WAY_GZ_DPS:
            return
        way = "ccw" if gz > 0 else "cw"
        pts = self._pts[way]
        pts.append((float(mx), float(my)))
        self._new[way] += 1
        if self._new[way] < WAY_EVERY:
            return
        self._new[way] = 0
        f = fit_circle(pts)
        if f is None:
            return
        cx, cy, r, res = f
        bins = {int((math.degrees(math.atan2(y - cy, x - cx)) % 360.0) // (360.0 / FIT_BINS)) for x, y in pts}
        if len(bins) < FIT_BINS - 1 or not FIT_R[0] <= r <= FIT_R[1] or res > FIT_RES:
            return
        pts.clear()
        self.by_way[way] = (cx, cy)
        other = self.by_way.get("cw" if way == "ccw" else "ccw")
        if other is not None and _apart(other, (cx, cy)) > 2.0 * CENTRE_FAR_UT:
            del self.by_way["cw" if way == "ccw" else "ccw"]          # not the motors' shift: the old one is stale
            other = None
        if other is not None:
            self._use((round((cx + other[0]) / 2.0, 1), round((cy + other[1]) / 2.0, 1)), "midpoint of a spin each way")
        else:
            self.mixed((round(cx, 1), round(cy, 1)))

    def mixed(self, centre: tuple) -> None:
        """A fit that is not from a spin each way (the compass's own, or one way only)."""
        if len(self.by_way) == 2:
            return
        if self.kept is None or _apart(centre, self.kept) > CENTRE_FAR_UT:
            self._use(centre, "from one spin: spin the other way too (the motors shift it about 5 µT)")
        else:
            self.note = "kept: a spin one way is not enough to move it"


class Poll:
    def __init__(self, name: str, cmd, reply: Optional[int], period: float, what: str):
        self.name, self._cmd, self.reply, self.period, self.what = name, cmd, reply, period, what
        self.at = 0.0             # when it was last sent
        self.rx_at = 0.0          # when it was last answered
        self.sent = self.got = self.fail = self.quiet = 0
        self.ms: Optional[float] = None

    def cmd(self) -> dict:
        return self._cmd() if callable(self._cmd) else dict(self._cmd)

    @property
    def unsupported(self) -> bool:
        return self.quiet >= QUIET_AFTER


class Feed:
    def __init__(self, factory: Callable[[], object], where: str = "", tof_height: float = pc.TOF_HEIGHT_M,
                 tof_pitch: float = pc.TOF_PITCH_DEG, tof_flip: str = pc.TOF_FLIP, amg_flip: str = pc.AMG_FLIP,
                 start: bool = True):
        self._factory, self.where = factory, where
        self.tof_height, self.tof_pitch, self.tof_flip, self.amg_flip = tof_height, tof_pitch, tof_flip, amg_flip
        self.lock = threading.Lock()
        self._wake = threading.Event()
        self.hist = History()
        self.senses = pc.Senses()
        self.compass = Compass()
        self.centres = CentreKeeper()          # (the window gives it the centre kept from the last run)
        self._fits = 0
        self.fusion = Fusion(self.hist)        # estimates made from several sensors at once (fusion.py)
        self.frames: dict = {}                 # reply T -> (time, frame); the T:405 reply is kept under 405
        self.traffic: deque = deque(maxlen=4000)   # dicts: n, wall, dir (tx, rx, er), kind, T, text, ms
        self._traffic_n = 0
        self.log_lines: list = []              # [n, board ms, letter, text, wall time or None]
        self._log_next: Optional[int] = None
        self.crash_recs: dict = {}             # record number -> the full record, once asked for
        self.emotes: list = []                 # segments: {"t", "wall", "e", "name", "why", "on", "auto"}
        self.flashes: list = []                # (time, how many light flashes started)
        self._fln: Optional[int] = None
        self._eyes_at = 0.0
        self.zones: Optional[list] = None      # the newest ToF frame sorted (perception.tof_zones)
        self.tof: Optional[list] = None        # ... and turned to how the sensor sits, mm
        self.amg: Optional[list] = None        # the newest thermal frame turned, deg C
        self.gz: Optional[float] = None
        self.gz_at = 0.0
        self.rings: Optional[dict] = None      # the board's tof, imu and amg rings as last pulled whole (pull_rings)
        self.rings_n = 0                       # ... how many pulls have finished, and what went wrong with the last
        self.rings_err = ""
        self._rings_want = False
        self.stream: dict = {}                 # the poller's intervals as last reported
        self._stream_ours: set = set()         # sensors this console switched on
        self.p1_reads = True                   # keep the P1 sensors read in the background
        self.allow_motion = False
        self.paused = False
        self.rate = "NORMAL"
        self.rx_at = 0.0
        self.err = ""
        self.sent = self.failed = self.rx_n = self.rx_bytes = 0
        self.rtt_ms: Optional[float] = None
        self._serial = False
        self.wifi = False
        self._t = None
        self._user: deque = deque()            # commands waiting to go out, oldest first
        self._moved = False                    # a motion command was sent this session: stop on the way out
        self._wheel_at = 0.0
        self._wheel = (0.0, 0.0)
        self._kind = ""
        self._got: list = []
        self._prev: dict = {}                  # counters of the last frame of a kind, for rates
        self._tick_at = time.monotonic()
        self._tick = (0, 0, 0)
        self.polls = [
            Poll("fb", {"T": 130}, 1001, 0.25, "volts, attitude and the P1 sensor readings"),
            Poll("imu", {"T": 126}, 1002, 0.10, "raw accelerometer, gyro and magnetometer"),
            Poll("diag", {"T": 160}, 1019, 1.0, "board health and the time each loop task takes"),
            Poll("eyes", {"T": 154}, 1013, 1.0, "the emote engine: what the eyes show and why"),
            Poll("wifi", {"T": 405}, None, 2.0, "the rover's Wi-Fi signal"),
            Poll("stream", {"T": 152}, 1012, 2.0, "the sensor poller: intervals, reads and errors"),
            Poll("log", self._log_cmd, 1020, 2.0, "new lines of the event log"),
            Poll("power", {"T": 156}, 1015, 5.0, "which chips are switched on"),
            Poll("hist", {"T": 158}, 1017, 5.0, "the board's 30 s sensor rings"),
            Poll("ntp", {"T": 155}, 1014, 10.0, "the board's clock"),
            Poll("ota", {"T": 157}, 1016, 10.0, "the running build and its update state"),
            Poll("speech", {"T": 159}, 1018, 10.0, "the speech module"),
            Poll("serial", {"T": 163}, 1022, 15.0, "the serial line's speed"),
            Poll("scan", {"T": 145, "q": 1}, 1006, 20.0, "which I2C devices answer (quick scan)"),
            Poll("crash", {"T": 162}, 1021, 30.0, "crash records in flash"),
            Poll("trim", {"T": 139}, 139, 60.0, "the wheel trim"),     # (answered as T:139 with L and R: seen on
                                                                       #  the rover 2026-12-28, not T:138)
        ]
        self._on = {1001: self._on_base, 1002: self._on_imu, 1019: self._on_diag, 1012: self._on_stream,
                    1013: self._on_eyes, 1020: self._on_log, 1021: self._on_crash, 1010: self._on_radar,
                    405: self._on_wifi}
        self._alive = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="console-feed")
        if start:
            self._thread.start()

    # ------------------------------------------------------------------ window side (never blocks)
    @property
    def ok(self) -> bool:
        return self.rx_at > 0 and time.monotonic() - self.rx_at < LINK_TIMEOUT_S

    def frame(self, t: int, max_age: Optional[float] = None) -> Optional[dict]:
        hit = self.frames.get(t)
        if hit is None or (max_age is not None and time.monotonic() - hit[0] > max_age):
            return None
        return hit[1]

    def frame_age(self, t: int) -> Optional[float]:
        hit = self.frames.get(t)
        return None if hit is None else time.monotonic() - hit[0]

    def submit(self, cmd, confirmed: bool = False) -> tuple:
        """Queue a command the user typed. Returns (verdict, why): "ok" means it was queued."""
        verdict, why = classify(cmd)
        if verdict == "never":
            return verdict, why
        if verdict == "motion" and not self.allow_motion:
            return verdict, why + ": tick ALLOW MOTION first"
        if verdict == "confirm" and not confirmed:
            return verdict, why
        with self.lock:
            self._user.append(dict(cmd))
        self._wake.set()
        return "ok", ""

    def ask(self, cmd: dict) -> None:
        """Queue one of the window's own read requests (a crash record in full, a full I2C scan)."""
        with self.lock:
            self._user.append(dict(cmd))
        self._wake.set()

    def pull_rings(self) -> None:
        """Ask the worker to read the board's 30 s ToF, IMU and thermal rings whole (reads: {"T":158}, paged). The
        result lands in .rings and .rings_n goes up; other polls wait the second or two it takes."""
        self._rings_want = True
        self._wake.set()

    def traffic_since(self, n: int) -> list:
        with self.lock:
            return [r for r in self.traffic if r["n"] > n]

    def snapshot(self) -> dict:
        """Everything known right now, for a file: the newest frame of every kind with its age, and the link."""
        now = time.monotonic()
        with self.lock:
            frames = {str(t): {"age_s": round(now - at, 2), "frame": f} for t, (at, f) in sorted(self.frames.items())}
            polls = {p.name: {"sent": p.sent, "answered": p.got, "failed": p.fail, "ms": p.ms,
                              "unsupported": p.unsupported} for p in self.polls}
            emotes = [dict(s, t=round(s["t"] - now, 1)) for s in self.emotes[-200:]]
        return {"taken": time.strftime("%Y-%m-%d %H:%M:%S"), "rover": self.where, "link_ok": self.ok,
                "sent": self.sent, "failed": self.failed, "rtt_ms": self.rtt_ms, "frames": frames, "polls": polls,
                "emotes": emotes, "log": [r[1:4] for r in self.log_lines[-200:]], "fusion": self.fusion.summary()}

    def reconfigure(self, factory: Callable[[], object], where: str = "") -> None:
        with self.lock:
            self._factory, self.where = factory, where
            self._reset = True
        self._wake.set()

    def close(self) -> None:
        """Stop the worker. Puts the sensor poller back as it was found and, if a motion command was sent from
        here, stops the wheels."""
        self._alive = False
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2.5)
        t = self._t
        if t is not None:
            final = []
            if self._moved:
                final.append(c.speed(0.0, 0.0))
            if self._stream_ours:
                final.append({"T": 152, **{k: 0 for k in self._stream_ours}})
            for cmd in final:
                try:
                    t.send(cmd)
                except Exception:  # noqa: BLE001  a dead link must not block shutdown
                    pass
            try:
                t.close()
            except Exception:  # noqa: BLE001
                pass
        self._t = None

    # ------------------------------------------------------------------ worker side
    _reset = False

    def _run(self) -> None:
        while self._alive:
            nap = 0.01
            try:
                nap = self.step()
            except Exception as e:  # noqa: BLE001
                self.failed += 1
                self.err = _short(e)
                self._note("er", self._kind, None, self.err)
                nap = 0.3 if not self.ok else 0.05
            self._wake.wait(nap)
            self._wake.clear()

    def step(self) -> float:
        """One pass: at most one command. Returns how long the worker may sleep."""
        now = time.monotonic()
        with self.lock:
            reset, self._reset = self._reset, False
            factory = self._factory
        if reset and self._t is not None:
            try:
                self._t.close()
            except Exception:  # noqa: BLE001
                pass
            self._t = None
            self.rx_at = 0.0
            self.fusion.reset()                            # another rover: what was worked out is not about it
        if self._t is None:
            self._kind = "open"
            t = factory()
            t.start_reader(self._handle)
            self._serial = isinstance(t, SerialTransport)
            self.wifi = bool(getattr(t, "wifi", not self._serial))
            self._t = t
        self._second(now)
        with self.lock:
            cmd = self._user.popleft() if self._user else None
        if cmd is not None:
            self._send(cmd, "user")
            if cmd.get("T") in MOTION_T:
                self._moved = True
                self._note_wheels(cmd)
            return 0.0
        if self._rings_want:
            self._rings_want = False
            try:
                self._pull_rings()
            except Exception as e:  # noqa: BLE001
                self.rings_err = _short(e)
                self.rings_n += 1
                raise
            return 0.0
        if self.paused:
            return 0.1
        auto = self._auto()
        if auto is not None:
            self._send(auto, "auto")
            return 0.0
        k = RATES[self.rate] * (2.0 if self._serial else 1.0)
        due = []
        for p in self.polls:
            if p.name == "wifi" and not self.wifi:
                continue
            if not self.ok and p.name != "fb":
                continue                                   # no link (yet): only knock, with the one cheap poll
            period = p.period * k * (QUIET_K if p.unsupported else 1.0)
            late = (now - p.at) / period
            if late >= 1.0:
                due.append((late, -p.period, p))            # the most overdue for its own period goes first, so on
                #                                             a slow link every poll is thinned out alike, none starved
        if not due:
            return 0.01
        p = max(due, key=lambda d: d[:2])[2]
        p.at = now
        p.sent += 1
        try:
            got, ms = self._send(p.cmd(), "poll:" + p.name, p.reply)
        except Exception:
            p.fail += 1
            raise
        if got:
            p.got += 1
            p.quiet, p.ms, p.rx_at = 0, ms, time.monotonic()
        else:
            p.quiet += 1
        return 0.0

    RING_PAGE = {"tof": 25, "imu": 60, "amg": 25}      # rows a request: each reply stays small and quick

    def _pull_rings(self) -> None:
        """The tof, imu and amg rings, oldest first. The window slides while it is read and the oldest rows are the
        ones about to go, so every ring gives up its oldest page before any gives its next (local/ir_tof_video.py)."""
        out = {k: [] for k in self.RING_PAGE}
        since, todo = {k: None for k in out}, set(out)
        for _ in range(90):
            for k in ("tof", "imu", "amg"):
                if k not in todo:
                    continue
                cmd = {"T": 158, "s": k, "n": self.RING_PAGE[k]}
                if since[k] is not None:
                    cmd["since"] = since[k]
                got, _ms = self._send(cmd, "rings", 1017)
                reply = next((m for m in got if m.get("T") == 1017 and "rows" in m), None)
                if reply is None:
                    err = next((m.get("err") for m in got if m.get("T") == 1017 and m.get("ok") == 0), "no answer")
                    raise RuntimeError(f"rings: {k}: {err}")
                rows = reply.get("rows") or []
                out[k] += rows
                out["now"], out["utc"] = reply.get("now"), reply.get("utc")
                if rows:
                    since[k] = rows[-1][0]
                if not rows or not reply.get("more"):
                    todo.discard(k)
            if not todo:
                break
        out["host"], out["recorded"] = self.where, time.strftime("%Y-%m-%dT%H:%M:%S")
        self.rings, self.rings_err = out, ""
        self.rings_n += 1

    def _auto(self) -> Optional[dict]:
        """The one thing sent unasked that is not a read: the P1 sensors' background intervals. Only sensors found
        off are switched on, so nobody else's setting is changed, and only those are switched off again."""
        if not self.stream or not self.ok:
            return None                                    # the poller has not reported yet
        if self.p1_reads:
            want = {k: ms for k, ms in STREAM_MS.items() if self.stream.get(k) == 0}
            if want:
                self._stream_ours |= set(want)
                self.stream.update(want)                   # (the reply corrects it)
                return {"T": 152, **want}
        elif self._stream_ours:
            off = {k: 0 for k in self._stream_ours if self.stream.get(k) == STREAM_MS[k]}
            self._stream_ours.clear()
            if off:
                self.stream.update(off)
                return {"T": 152, **off}
        return None

    def _send(self, cmd: dict, kind: str, reply: Optional[int] = None) -> tuple:
        """One command out and what came back with it. Raises when the link fails."""
        self._kind, self._got = kind, []
        self._note("tx", kind, cmd.get("T"), compact(redact(cmd)))
        t0 = time.perf_counter()
        if self._serial and reply is not None:
            self._t.request(cmd, reply, timeout=SERIAL_REPLY_S)
        else:
            self._t.send(cmd)
        ms = (time.perf_counter() - t0) * 1000.0
        self.sent += 1
        got = list(self._got)
        if got and (not self._serial or reply is not None):
            now = time.monotonic()
            self.rtt_ms = ms if self.rtt_ms is None else self.rtt_ms + 0.2 * (ms - self.rtt_ms)
            self.hist.add(now, "rtt", ms)
            self.err = ""
        return got, ms

    def _second(self, now: float) -> None:
        """Once a second: the link's own rates, and the wheel trace falling back to zero."""
        dt = now - self._tick_at
        if dt < 1.0:
            return
        sent, failed, rxb = self._tick
        self.hist.add(now, "cmd_s", (self.sent - sent) / dt)
        self.hist.add(now, "fail_s", (self.failed - failed) / dt)
        self.hist.add(now, "rx_kb", (self.rx_bytes - rxb) / dt / 1000.0)
        self._tick_at, self._tick = now, (self.sent, self.failed, self.rx_bytes)
        if self._wheel != (0.0, 0.0) and now - self._wheel_at > FIRMWARE_FAILSAFE_S:
            self._wheel = (0.0, 0.0)                       # the firmware's failsafe has stopped them by now
            self.fusion.on_wheels(now, 0.0, 0.0)
            self.hist.add(now, "wl", 0.0)
            self.hist.add(now, "wr", 0.0)

    def _note_wheels(self, cmd: dict) -> None:
        full = {1: 0.5, 11: 255.0}.get(cmd["T"])
        if full is None:                                   # T:13: the firmware's own conversion, track 0.125 m
            x, z = float(cmd.get("X", 0.0)), float(cmd.get("Z", 0.0))
            l, r, full = x - z * 0.125 / 2.0, x + z * 0.125 / 2.0, 0.5
        else:
            l, r = float(cmd.get("L", 0.0)), float(cmd.get("R", 0.0))
        now = time.monotonic()
        self._wheel = (max(-100.0, min(100.0, l / full * 100.0)), max(-100.0, min(100.0, r / full * 100.0)))
        self._wheel_at = now
        self.fusion.on_wheels(now, *self._wheel)
        self.hist.add(now, "wl", self._wheel[0])
        self.hist.add(now, "wr", self._wheel[1])

    def _note(self, way: str, kind: str, t, text: str, ms: Optional[float] = None) -> None:
        with self.lock:
            self._traffic_n += 1
            self.traffic.append({"n": self._traffic_n, "wall": time.time(), "dir": way, "kind": kind, "T": t,
                                 "text": text, "ms": ms})

    def _handle(self, msg: dict) -> None:
        """Every frame the transport hands over (its reader thread, for serial)."""
        now = time.monotonic()
        t = msg.get("T")
        if t is None and ("rssi" in msg or "ip" in msg):
            t, msg = 405, {k: msg[k] for k in WIFI_KEEP if k in msg}     # the passwords stop here
        safe = redact(msg)
        text = compact(safe)
        self.rx_n += 1
        self.rx_bytes += len(text)
        self._note("rx", self._kind, t, text)
        if not isinstance(t, int) or isinstance(t, bool):
            return                                         # debug text, or "null": no reply
        if t < 1000 and t != 405 and not (t == 139 and "L" in msg and "R" in msg):
            return                                         # serial: the board echoing a command line
        self._got.append(msg)
        self.rx_at = now
        if t == 1020 and "lines" not in msg:
            return                                         # serial: a live log line; the log poll brings it too
        if t == 1017 and "rows" in msg:
            return                                         # a page of ring rows (pull_rings): not the rings' summary
        with self.lock:
            self.frames[t] = (now, safe)
        fn = self._on.get(t)
        if fn:
            fn(now, msg)

    def _rate(self, key: str, now: float, count) -> Optional[float]:
        """Per second, from a counter that only goes up (None the first time, and after the board restarted)."""
        if not isinstance(count, (int, float)) or isinstance(count, bool):
            return None
        prev, self._prev[key] = self._prev.get(key), (now, count)
        if prev is None or count < prev[1] or now - prev[0] < 0.2:
            return None
        return (count - prev[1]) / (now - prev[0])

    # ---- frames
    def _on_base(self, now: float, m: dict) -> None:
        h = self.hist
        for k in ("v", "r", "p", "y", "temp"):
            h.add(now, k, m.get(k))
        if isinstance(m.get("utc"), (int, float)):
            h.add(now, "clk_ms", (m["utc"] - time.time()) * 1000.0)
        if "rssi" in m:
            self._on_wifi(now, m)
        self.senses.add_frame(now, m)
        tof = m.get("tof")
        if isinstance(tof, dict) and "d" in tof:
            d = pc.orient(tof["d"], self.tof_flip)
            if d is not None:
                seen = [mm for mm in d if pc.tof_ok(mm)]
                zones = pc.tof_zones(d, self.tof_height, pitch=self.tof_pitch, before=self.tof)
                self.tof, self.zones = d, zones
                h.add(now, "tof_n", len(seen))
                walls = [z.x for z in zones if z and z.kind in ("wall", "over")]
                if walls:
                    h.add(now, "tof_near", min(walls))
                ahead, _ = pc.tof_ahead(zones)
                h.add(now, "tof_ahead", pc.TOF_NONE_MM / 1000.0 if ahead is None else ahead)
                self.fusion.on_tof(now, zones)
        amg = m.get("amg")
        if isinstance(amg, dict) and "t" in amg:
            t = pc.orient(amg["t"], self.amg_flip)
            if t is not None:
                self.amg = t
                h.add(now, "amg_min", min(t))
                h.add(now, "amg_max", max(t))
                h.add(now, "amg_mean", sum(t) / 64.0)
                h.add(now, "amg_th", amg.get("th"))
        sp = m.get("as")
        if isinstance(sp, dict) and "err" not in sp:
            for key, _, _ in pc.CHANNELS:
                h.add(now, "as_" + key, sp.get(key))
            if sp.get("max"):
                top = max((sp.get(k, 0) for k, _, _ in pc.CHANNELS), default=0)
                h.add(now, "as_top", 100.0 * top / sp["max"])
        rad = m.get("rad")
        if isinstance(rad, dict) and "err" not in rad:
            self._radar(now, rad)
        sn = self.senses
        self.fusion.on_senses(now, self.tof if sn.get("tof", now) else None, self.amg if sn.get("amg", now) else None,
                              sn.get("rad", now), {k: sn.last[k][0] for k in ("tof", "amg", "rad") if k in sn.last})

    def _radar(self, now: float, rad: dict) -> None:
        h = self.hist
        if rad.get("mode") == 1:
            h.add(now, "rad_n", rad.get("n"))
            if rad.get("n") == 1:
                for k in ("range", "speed", "energy"):
                    h.add(now, "rad_" + k, rad.get(k))
        else:
            h.add(now, "rad_n", rad.get("pres"))

    def _on_radar(self, now: float, m: dict) -> None:
        self.senses.add_radar(now, m)

    def _on_imu(self, now: float, m: dict) -> None:
        h = self.hist
        for k in ("r", "p", "y", "ax", "ay", "az", "gx", "gy", "gz", "mx", "my", "mz", "temp", "imu_temp"):
            h.add(now, k, m.get(k))
        num = lambda *ks: all(isinstance(m.get(k), (int, float)) for k in ks)   # noqa: E731
        if num("ax", "ay", "az"):
            h.add(now, "a_mag", math.sqrt(m["ax"] ** 2 + m["ay"] ** 2 + m["az"] ** 2))
        if num("mx", "my", "mz"):
            h.add(now, "m_mag", math.sqrt(m["mx"] ** 2 + m["my"] ** 2 + m["mz"] ** 2))
        if num("gz"):
            self.gz, self.gz_at = float(m["gz"]), now
        self.compass.update(m.get("mx"), m.get("my"), self.gz, now)
        if self.compass.fits != self._fits:                # the compass fitted a circle by itself: both ways mixed
            self._fits = self.compass.fits
            self.centres.mixed(self.compass.centre)
        if num("gz"):
            zero = self.fusion.motion.rest
            self.centres.sample(m.get("mx"), m.get("my"), float(m["gz"]) - (zero[2] if zero else 0.0))
        if self.centres.kept is not None:
            self.compass.centre = self.centres.kept
        h.add(now, "hdg", self.compass.heading)
        self.fusion.on_imu(now, m, self.compass.centre)

    def _on_diag(self, now: float, m: dict) -> None:
        h = self.hist
        lp, pw, wf, im = m.get("loop", {}), m.get("pwr", {}), m.get("wifi", {}), m.get("imu", {})
        h.add(now, "loop_hz", lp.get("hz"))
        h.add(now, "loop_max", _num(lp.get("max_ms")))
        h.add(now, "loop_slow", lp.get("slow"))
        for k in ("heap", "heap_min", "heap_blk"):
            if isinstance(m.get(k), (int, float)):
                h.add(now, k, m[k] / 1000.0)
        h.add(now, "ma", _num(pw.get("ma")))
        mw = _num(pw.get("mw"))
        h.add(now, "w", None if mw is None else mw / 1000.0)
        self.fusion.on_power(now, _num(pw.get("v")), _num(pw.get("ma")))
        if wf.get("sta") and "rssi" in wf:
            self._on_wifi(now, wf)
        h.add(now, "wifi_drops", wf.get("drops"))
        h.add(now, "imu_hz", self._rate("imu_n", now, im.get("n")))
        h.add(now, "imu_err", im.get("err"))
        h.add(now, "imu_skip_s", self._rate("imu_skip", now, im.get("skip")))
        h.add(now, "guard_stall", m.get("guard", {}).get("stall"))
        cm = m.get("cmd", {})
        for src in ("http", "serial", "espnow", "mission"):
            h.add(now, "cmd_" + src, self._rate("cmd_" + src, now, cm.get(src)))
        for row in m.get("tasks") or ():
            if isinstance(row, list) and len(row) >= 4:
                h.add(now, "task_" + str(row[0]), row[2])
                h.add(now, "taskmax_" + str(row[0]), row[3])

    def _on_wifi(self, now: float, m: dict) -> None:
        v = m.get("rssi")                                  # 0: not joined to a network, so no reading
        if isinstance(v, (int, float)) and not isinstance(v, bool) and -120 <= v < 0:
            self.hist.add(now, "rssi_rover", float(v))

    def _on_stream(self, now: float, m: dict) -> None:
        self.senses.add_status(m)
        self.stream = {k: m[k] for k in STREAM_MS if isinstance(m.get(k), (int, float))}
        reads, errs = m.get("reads"), m.get("errs")
        for k in STREAM_MS:
            if isinstance(reads, dict):
                self.hist.add(now, "reads_" + k, self._rate("reads_" + k, now, reads.get(k)))
            if isinstance(errs, dict):
                self.hist.add(now, "errs_" + k, errs.get(k))

    def _on_eyes(self, now: float, m: dict) -> None:
        if m.get("ok") != 1:
            return
        with self.lock:
            if self.emotes and now - self._eyes_at > 5.0:          # the link was away: what showed then is not known
                self.emotes.append({"t": self._eyes_at, "wall": time.time() - (now - self._eyes_at), "e": None,
                                    "name": "", "why": "no link", "on": 0, "auto": 0})
            self._eyes_at = now
            last = self.emotes[-1] if self.emotes else None
            key = (m.get("e"), m.get("why"), m.get("on"))
            if last is None or (last["e"], last["why"], last["on"]) != key:
                self.emotes.append({"t": now, "wall": time.time(), "e": m.get("e"), "name": str(m.get("name", "")),
                                    "why": str(m.get("why", "")), "on": m.get("on"), "auto": m.get("auto")})
                del self.emotes[:-EMOTE_KEEP]
            fln = m.get("fln")
            if isinstance(fln, int):
                if self._fln is not None and fln > self._fln:
                    self.flashes.append((now, fln - self._fln))
                    del self.flashes[:-EMOTE_KEEP]
                self._fln = fln
        self.fusion.board_why = str(m.get("why", "")) if m.get("on") else ""
        self.hist.add(now, "eyes_br", m.get("br"))
        self.hist.add(now, "eyes_nack", m.get("nack"))

    def _log_cmd(self) -> dict:
        return {"T": 161} if self._log_next is None else {"T": 161, "since": self._log_next}

    def _on_log(self, now: float, m: dict) -> None:
        lines = m.get("lines")
        if m.get("ok") != 1 or not isinstance(lines, list):
            return
        first = self._log_next is None
        if isinstance(m.get("next"), int):
            self._log_next = m["next"]
        utc, board = m.get("utc"), m.get("now")
        this_boot = not first                               # a follow-up reply: lines of the boot that is running
        start = max((i for i, r in enumerate(lines) if isinstance(r, list) and len(r) > 1 and r[1] == "B"), default=-1)
        with self.lock:
            for i, row in enumerate(lines):
                if not (isinstance(row, list) and len(row) >= 3):
                    continue
                ms, letter, text = row[0], str(row[1]), str(row[2])
                mine = i >= start if start >= 0 else this_boot or first
                wall = (utc - (board - ms) / 1000.0) if (mine and isinstance(utc, (int, float))
                                                         and isinstance(board, (int, float))) else None
                self.log_lines.append([len(self.log_lines), ms, letter, text, wall])
            del self.log_lines[:-5000]

    def _on_crash(self, now: float, m: dict) -> None:
        rec = m.get("rec")
        if isinstance(rec, dict) and "n" in rec:
            with self.lock:
                self.crash_recs[rec["n"]] = redact(rec)


def _num(v) -> Optional[float]:
    """A number the firmware may have sent as text ("11.82")."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _short(e: Exception) -> str:
    s = str(getattr(e, "reason", e)) or e.__class__.__name__
    return s if len(s) < 70 else s[:67] + "..."
