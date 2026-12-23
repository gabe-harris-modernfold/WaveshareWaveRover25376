"""Human-sensing trials: record the P1 sensors in set scenes, then replay, score and tune person_track offline.

    python deck/human_trials.py list                                   # the trials, what to do in each
    python deck/human_trials.py record seated-2m --host 192.168.4.1    # or --port COM5; --truth range=1.95 to override
    python deck/human_trials.py replay data/human-trials/2026-12-21/seated-2m.jsonl
    python deck/human_trials.py score data/human-trials/2026-12-21     # every trial in the folder, one table
    python deck/human_trials.py tune data/human-trials/2026-12-21      # search the tracker's thresholds

A recording is JSON lines: a header {"trial", "truth", "started", "via", "ave", "stream", "radar_mode", "note"}, then
{"t": seconds from the start, "msg": <every reply the rover sent>, "rtt": <HTTP round trip, ms>}. The rover is parked
for every trial but `drive-2s`, which moves it about 0.1-0.3 m each way and only runs with --drive. Every other
command sent is T:152 (sensor stream), T:151 (thermal averaging), T:150 (radar mode), T:130 and T:126 (reads), plus
T:146 (one ToF frame) before a drive. Nothing here changes the radar's saved settings. A drive recording also has
{"t", "cmd": <motion command sent>} and {"t", "mark": "phase", "name"} lines, so the scorer can line the sensors up with
what the wheels were told.

Truth keys: people (0 = nobody in view), range (m, tape from the hood's front face), bearing (deg, right positive),
heat (1 = a non-person heat source is in view), motion (approach-leave, cross, still), orient (left, high: a hand held
close to check which way up the arrays are).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import statistics
import sys
import threading
import time
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "core"))

from gyro_filter import GyroDespike  # noqa: E402
import perception as pc  # noqa: E402
import person_track as pt  # noqa: E402

OUT_DIR = HERE.parent / "data" / "human-trials"
WARMUP_S = 5.0                # the first seconds of a trial are not scored (backgrounds and radar settling)
POLL_S, IMU_S = 0.1, 0.2      # T:130 (sensor readings ride in it) and T:126 (gyro) poll periods while recording

# name: (seconds, truth, radar mode or None (leave as it is), what to do)
TRIALS = {
    "empty": (120, {"people": 0}, 1,
              "Nobody in front of the rover (at least 5 m clear, or a wall), nobody walking behind it. Leave the room "
              "if you can. Baseline: false contacts, empty-room radar, thermal noise."),
    "empty-ave": (60, {"people": 0}, 1,
                  "Same as empty, recorded with --ave on. Compares the AMG8833's own averaging against off."),
    "heat-source": (180, {"people": 0, "heat": 1}, 1,
                    "Nobody in view; a mug of hot water (or a laptop, a lamp) about 1 m ahead. The tracker should "
                    "call it WARM BODY / HOT SPOT at first, then learn it into the room within ~2 min."),
    "orient-left": (15, {"people": 1, "orient": "left", "range": 0.3, "bearing": -20}, None,
                    "Hold a hand (palm to the rover) about 30 cm ahead of the rover's LEFT front corner, at hood "
                    "height. Checks which way round the thermal and ToF arrays are (open item in perception.py)."),
    "orient-high": (15, {"people": 1, "orient": "high", "range": 0.3, "bearing": 0}, None,
                    "Hold a hand about 30 cm ahead of the hood's centre, well ABOVE the hood (the top of the "
                    "sensors' view). Checks which way up the arrays are."),
    "seated-1m": (60, {"people": 1, "range": 1.0, "bearing": 0, "motion": "still"}, 1,
                  "Sit still straight ahead, 1.0 m from the hood (tape it). Breathe normally, no fidgeting."),
    "seated-2m": (60, {"people": 1, "range": 2.0, "bearing": 0, "motion": "still"}, 1, "As seated-1m at 2.0 m."),
    "seated-3m": (60, {"people": 1, "range": 3.0, "bearing": 0, "motion": "still"}, 1, "As seated-1m at 3.0 m."),
    "standing-left": (30, {"people": 1, "range": 2.0, "bearing": -20}, 1,
                      "Stand still 2.0 m out, 20 deg left of the nose (0.73 m to the left of the centre line)."),
    "standing-right": (30, {"people": 1, "range": 2.0, "bearing": 20}, 1, "As standing-left, 20 deg right."),
    "walk-toward": (45, {"people": 1, "motion": "approach-leave"}, 1,
                    "Start 4 m straight ahead. Walk slowly to 1 m (about 4 s), turn, walk back to 4 m. Repeat to the "
                    "end. Checks approaching / leaving and the radar's speed against the ToF's range (Q41)."),
    "cross": (30, {"people": 1, "range": 2.0, "motion": "cross"}, 1,
              "Walk across in front of the rover at 2 m, from well left of its view to well right and back, slowly."),
    "two-people": (30, {"people": 2, "range": 2.0}, 1,
                   "Two people standing 2 m out, one 15 deg left and one 15 deg right (0.55 m each side)."),
    "turn-by-hand": (30, {"people": 1, "range": 2.0, "bearing": 0}, 1,
                     "Someone stands 2 m ahead. Another person slowly turns the rover BY HAND about 30 deg left, "
                     "back, 30 deg right, back (wheels off the floor or on a smooth board). Checks the gyro-turned "
                     "bearing. Motors stay off."),
    "presence-seated": (60, {"people": 1, "range": 2.0, "bearing": 0, "motion": "still"}, 0,
                        "As seated-2m, with the radar in presence mode (mode 0). Open item: does presence mode "
                        "see a still, seated person? The tool puts the radar back in speed mode at the end."),
    "presence-empty": (60, {"people": 0}, 0, "As empty, radar in presence mode."),
    "drive-2s": (12, {"drive": 1}, 1,
                 "MOVES THE ROVER (needs --drive). Keep 0.5 m clear on every side, nobody near the wheels, and face a "
                 "wall 1-2 m away (the ToF range change needs one). It checks "
                 "the ToF ahead and the battery first, then holds still 3 s, drives forward 2 s at low power, holds "
                 "2 s, drives back 2 s, holds 3 s. Scores the ToF's range change and the gyro's turn per leg, the "
                 "vibration moving against still, the radar while moving, and the link's round trips."),
}

# The drive trial: (phase, seconds, direction), at --drive-power of full-scale (T:1 L/R, 0.5 = 100 % PWM).
DRIVE_PLAN = (("still-1", 3.0, 0), ("fwd", 2.0, 1), ("still-2", 2.0, 0), ("back", 2.0, -1), ("still-3", 3.0, 0))
DRIVE_TRIALS = ("drive-2s",)
DRIVE_POWER, DRIVE_MAX_POWER = 0.15, 0.25   # default and ceiling of --drive-power (0.15 = 30 % PWM, about 0.1-0.3 m in 2 s)
DRIVE_MIN_CLEAR_M = 0.45      # --drive-clear cannot go under this: a 2 s leg at 0.15 has moved the rover 0.36 m forward and 0.45 m back
DRIVE_CLEAR_M = 0.6           # ahead of the ToF this far must hold no wall or drop in the middle columns
DRIVE_MIN_V = 10.5            # a 3S pack is flat near 9 V and full at 12.6 V: do not drive on a sagging one
DRIVE_CMD_S = 0.5             # the motion command is repeated this often while moving (the board's heartbeat is 3 s)
DRIVE_LOOP_S = 0.04           # at least this long per loop: over a serial link nothing else slows the requests down
DRIVE_POLL_S = 0.2            # T:130 (the ToF, radar and thermal readings ride in it) this often while driving;
                              # T:126 goes every loop: a HTTP call takes 40-50 ms, so the gyro gets about 15 Hz
TURN_GAP_S = 0.35             # a gap between gyro samples longer than this in a leg and its turn is marked ? (it may have missed some)
TORN_DPS = 16.0               # a gyro read that stands this far off its neighbours: 256 LSB at the stock +-2048 dps range
                              # (16 LSB per dps), the size of a high byte that changed between the two bytes of a read
TORN_TOL = 1.5                # ... within this many dps of 16 (seen parked on 2026-12-20: +15.1, +14.9, +15.1, -16.5)
TOF_WALL_MIN_MM = 150         # the nearest wall reading the range-change score uses (the first drive ended 0.24 m from one)
SETTLE_S = 0.5                # a leg's turn and range change are measured this long past its last command


# ---------------------------------------------------------------- record
BOOT_WAIT_S = 12.0            # opening a USB serial port resets the ESP32: wait this long at most for it to answer


class _Session:
    """One link to the rover for one or more trials. Every reply goes to the open trial's file, if there is one."""

    def __init__(self, args):
        from wave_rover import HttpTransport, SerialTransport
        self.tr = SerialTransport(args.port, reset=False) if args.port else HttpTransport(args.host, timeout=1.0)
        self.lock = threading.Lock()
        self.f = None
        self.t0 = time.monotonic()
        self.seen_1001 = threading.Event()
        self.http = not args.port
        self.last: dict = {}                              # reply T -> (time, message), the newest of each kind
        self._sent = None
        self.tr.start_reader(self.on)

    def write(self, o) -> None:
        with self.lock:
            if self.f is not None:
                self.f.write(json.dumps(o) + "\n")

    def on(self, msg) -> None:
        now = time.monotonic()
        if isinstance(msg.get("T"), int):
            self.last[msg["T"]] = (now, msg)
        if msg.get("T") == 1001:
            self.seen_1001.set()
        row = {"t": round(now - self.t0, 3), "msg": msg}
        if self.http and self._sent is not None:          # over HTTP the reply comes inside send(): its round trip
            row["rtt"] = round((now - self._sent) * 1000)
        self.write(row)

    def send(self, cmd) -> None:
        self._sent = time.monotonic()
        try:
            self.tr.send(cmd)
        except OSError as e:                              # one lost HTTP reply is not the end of a trial
            self.write({"t": round(time.monotonic() - self.t0, 3), "msg": {"err": str(e)},
                        "rtt": round((time.monotonic() - self._sent) * 1000)})

    def ask(self, cmd, reply_t: int, timeout: float = 2.0):
        """Send cmd and return the reply of kind reply_t (None if none comes in `timeout` seconds)."""
        self.last.pop(reply_t, None)
        self.send(cmd)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if reply_t in self.last:
                return self.last[reply_t][1]
            time.sleep(0.02)
        return None

    def wait_ready(self) -> bool:
        """Poll T:130 until the board answers (it may be booting after the port opened)."""
        end = time.monotonic() + BOOT_WAIT_S
        while time.monotonic() < end:
            self.send({"T": 130})
            if self.seen_1001.wait(0.5):
                time.sleep(0.5)                           # let the boot mission's own output finish
                return True
        return False

    def close(self) -> None:
        self.tr.close()


def _truth(base: dict, text: str) -> dict:
    truth = dict(base)
    for kv in (text or "").split(","):
        if "=" in kv:
            k, v = kv.split("=", 1)
            try:
                truth[k.strip()] = float(v)
            except ValueError:
                truth[k.strip()] = v.strip()
    return truth


SPILL_NEAR_M = 0.30           # a "wall" nearer than this right beside a zone that sees the rover itself is spill from the
                              # hood's edge (seen 2026-12-20 facing a wall at 0.41 m: 0.16-0.25 m in columns 4-5, one frame in three)


def _touches_self(zones, r: int, col: int) -> bool:
    return any(0 <= r + dr < 8 and 0 <= col + dc < 8 and zones[(r + dr) * 8 + col + dc]
               and zones[(r + dr) * 8 + col + dc].kind == "self"
               for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc)


def front_blocked(d, *more, clear: float = DRIVE_CLEAR_M) -> Optional[str]:
    """Why the middle of the ToF's view is not clear for `clear` metres (a wall or a drop there), or None. `d` is the
    raw frame; the sensor's turn on the rover (perception.TOF_FLIP) is applied here. With more frames, a zone only
    blocks if it blocks in at least half of them (one stray reading in one frame is noise, a wall reads every time)."""
    frames = (d,) + more
    need = (len(frames) + 1) // 2
    seen: dict = {}
    for d_ in frames:
        # sure=0: a floor zone that reads nothing is not taken for a drop here. That rule (TOF_FLOOR_SURE_M) was
        # measured with the leaned hood and the Deck's lean setting; this sorts every frame as a level sensor's.
        zones = pc.tof_zones(pc.orient(d_, pc.TOF_FLIP), sure=0.0)
        if zones is None:
            return "no usable ToF frame"
        for col in range(2, 6):
            for r in range(8):
                z = zones[r * 8 + col]
                if z is None:
                    continue
                # a zone looking at the floor only counts if it reads well short of the floor (half the nearest
                # floor distance): a floor reading a centimetre under it is the sensor's noise and the rover's pitch
                if z.kind == "wall" and z.x < SPILL_NEAR_M and _touches_self(zones, r, col):
                    continue                              # a zone half blocked by the rover's own hood reads a mix
                if z.kind == "wall" and z.x < clear and (not z.near or z.x < 0.5 * z.near):
                    seen.setdefault((r, col, "wall"), []).append(f"a wall {z.x:.2f} m ahead (column {col})")
                elif z.kind == "drop" and z.near < clear:
                    seen.setdefault((r, col, "drop"), []).append(f"a drop {z.near:.2f} m ahead (column {col})")
    for hits in seen.values():
        if len(hits) >= need:
            return hits[0]
    return None


def front_wall_m(d) -> Optional[float]:
    """The nearest wall in the middle four columns of a raw ToF frame, metres, or None if there is none in view."""
    zones = pc.tof_zones(pc.orient(d, pc.TOF_FLIP))
    near = [z.x for r in range(8) for col in range(2, 6) for z in [zones[r * 8 + col]] if z and z.kind == "wall"] \
        if zones else []
    return min(near) if near else None


def drive_preflight(ses: _Session, clear: float = DRIVE_CLEAR_M) -> Optional[str]:
    """None if it is safe to drive, else why not: the ToF ahead must be clear and the battery healthy."""
    frames = []
    for k in range(3):                                    # three frames, 0.15 s apart: a stray zone is not a wall
        tof = ses.ask({"T": 146}, 1007)
        if not tof or pc.grid64(tof.get("d")) is None:
            return "no ToF frame came back, so the way ahead is unknown"
        frames.append(tof["d"])
        time.sleep(0.15)
    why = front_blocked(*frames, clear=clear)
    if why:
        return why
    if front_wall_m(frames[-1]) is None:
        print("  Note: no wall 0.15-3.5 m ahead, so the ToF range change cannot be scored (the gyro and the "
              "vibration still are). Face a wall about 1-2 m away for that.")
    base = ses.ask({"T": 130}, 1001)
    v = base.get("v") if base else None
    if not isinstance(v, (int, float)):
        return "no battery reading"
    if v < DRIVE_MIN_V:
        return f"the battery reads {v:.1f} V, under {DRIVE_MIN_V} V"
    return None


def phase_at(plan, elapsed: float):
    """(name, direction) of the plan at `elapsed` seconds; ('end', 0) past it."""
    t = 0.0
    for name, secs, direction in plan:
        t += secs
        if elapsed < t:
            return name, direction
    return "end", 0


def record_one(ses: _Session, trial: str, args, day: str) -> Path:
    from wave_rover import commands as c

    secs, truth, rmode, how = TRIALS.get(trial, (args.secs or 30, {}, None, "(not a listed trial)"))
    drive = trial in DRIVE_TRIALS
    power = min(abs(getattr(args, "drive_power", None) or DRIVE_POWER), DRIVE_MAX_POWER)
    clear = max(getattr(args, "drive_clear", None) or DRIVE_CLEAR_M, DRIVE_MIN_CLEAR_M)
    secs = sum(s for _, s, _ in DRIVE_PLAN) if drive else (args.secs or secs)
    truth = _truth(truth, args.truth)
    ave = args.ave or ("on" if trial == "empty-ave" else None)
    out = Path(args.out) if args.out else OUT_DIR / day / f"{trial}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    stream = dict(pc.STREAM_MS)
    if args.amg_ms:
        stream["amg"] = args.amg_ms
    print(f"\n=== {trial} ({secs:.0f} s) ===\n{how}")
    if rmode is not None:
        ses.send(c.c4001_read(mode=rmode))                # a mode change blocks ~1.5 s on the board
        time.sleep(2.0)
    if ave in ("on", "off"):
        ses.send(c.amg8833_read(average=ave == "on"))
    ses.send(c.sensor_stream(**stream))
    try:
        if not args.no_wait:
            input(("Clear 0.5 m on every side and keep hands off the wheels, then press Enter to DRIVE "
                   if drive else "Set the scene, then press Enter to start ") + "(Ctrl-C to abort)... ")
        if drive:
            why = drive_preflight(ses, clear)
            if why:
                raise SystemExit(f"Not driving: {why}.")
    except BaseException:
        ses.send(c.sensor_stream(**pc.STREAM_OFF))       # aborted at the prompt: leave the board quiet
        raise
    head = {"trial": trial, "truth": truth, "started": dt.datetime.now().isoformat(timespec="seconds"),
            "via": args.port or args.host, "ave": ave, "stream": stream, "radar_mode": rmode, "note": args.note}
    if drive:
        head["drive"] = {"plan": [list(p) for p in DRIVE_PLAN], "power": power, "clear_m": clear}
    with ses.lock:
        ses.f = out.open("w", encoding="utf-8")
        ses.f.write(json.dumps(head) + "\n")
    ses.write({"t": round(time.monotonic() - ses.t0, 3), "mark": "start"})
    try:
        began = time.monotonic()
        end, next_imu, next_poll, next_cmd, phase, moving = began + secs, 0.0, 0.0, 0.0, None, False
        while time.monotonic() < end:
            now = time.monotonic()
            if drive:
                name, direction = phase_at(DRIVE_PLAN, now - began)
                if name != phase:
                    phase = name
                    next_cmd = 0.0                        # a new phase: its command (or the stop) goes out at once
                    ses.write({"t": round(now - ses.t0, 3), "mark": "phase", "name": name})
                if (direction or moving) and now >= next_cmd:
                    cmd = c.speed(direction * power, direction * power)
                    ses.send(cmd)
                    ses.write({"t": round(time.monotonic() - ses.t0, 3), "cmd": cmd})
                    moving, next_cmd = bool(direction), now + DRIVE_CMD_S
                if now >= next_poll:                      # over HTTP about 22 calls a second in all: the gyro gets most
                    ses.send({"T": 130})
                    next_poll = now + DRIVE_POLL_S
                ses.send({"T": 126})
            else:
                ses.send({"T": 130})
                if now >= next_imu:
                    ses.send({"T": 126})
                    next_imu = now + IMU_S
            print(f"\r  recording: {max(0, end - time.monotonic()):5.1f} s left ", end="", flush=True)
            time.sleep(max(0.0, (DRIVE_LOOP_S if drive else POLL_S) - (time.monotonic() - now)))
        print("\r  done.                         ")
    finally:
        if drive:                                         # however it ends (Ctrl-C, an error): stop, three times
            for _ in range(3):
                ses.send(c.stop())
            ses.write({"t": round(time.monotonic() - ses.t0, 3), "cmd": c.stop()})
        with ses.lock:
            ses.f.close()
            ses.f = None
        ses.send(c.sensor_stream(**pc.STREAM_OFF))
        if rmode == 0:
            ses.send(c.c4001_read(mode=1))
            time.sleep(2.0)
    print(f"  saved {out}\n  " + summary_line(score_file(out)))
    return out


def record(args) -> list:
    """Record each trial named in args.trial (a name or a list), one after another on one link."""
    trials = args.trial if isinstance(args.trial, list) else [args.trial]
    unknown = [t for t in trials if t not in TRIALS]
    if unknown and not args.secs:
        raise SystemExit(f"unknown trial(s) {unknown}: give --secs, or see `list`")
    drives = [t for t in trials if t in DRIVE_TRIALS]
    if drives and not getattr(args, "drive", False):
        raise SystemExit(f"{drives} MOVES the rover (about 0.1-0.3 m each way). Add --drive to allow it.")
    day = dt.date.today().isoformat()
    ses = _Session(args)
    outs = []
    try:
        print(f"Connecting to {args.port or args.host} ...")
        if not ses.wait_ready():
            raise SystemExit("The rover did not answer T:130. Is the Deck app (or a serial monitor) using the link?")
        print("Rover answering. " + ("It will be driven only in " + ", ".join(drives) + "."
                                     if drives else "The rover is not driven by these trials."))
        for trial in trials:
            outs.append(record_one(ses, trial, args, day))
    finally:
        ses.close()
    if len(outs) > 1:
        print("\nAll recorded:")
        for o in outs:
            print("  " + summary_line(score_file(o)))
    return outs


# ---------------------------------------------------------------- replay
def load(path: Path) -> tuple:
    head, rows, started = None, [], 0.0
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            o = json.loads(line)
            if head is None:
                head = o
            elif o.get("mark") == "start":
                started = o["t"]
            elif isinstance(o.get("msg"), dict):
                rows.append((o["t"], o["msg"]))
    return head or {}, [(t - started, m) for t, m in rows if t >= started]


def replay(path: Path, tof_flip: str = pc.TOF_FLIP, amg_flip: str = pc.AMG_FLIP, rows=(0, 8)) -> dict:
    """Run a recording through a fresh Tracker as the Deck would (same freshness rules). Returns the head, every
    report with its time, and the raw series the score needs."""
    head, msgs = load(path)
    tr = pt.Tracker()
    last: dict = {}                                     # key -> (t, reading)
    gz, gz_at = None, -9.0
    despike = GyroDespike()                              # as the Deck's link does
    reps, raw = [], {"amg": [], "rad": [], "tof": [], "th": []}
    for t, m in msgs:
        if m.get("T") == 1001:
            for k in ("tof", "amg", "rad"):
                o = m.get(k)
                if isinstance(o, dict) and "err" not in o:
                    last[k] = (t, o)
                    if k == "amg" and pc.grid64(o.get("t")):
                        raw["amg"].append((t, o["t"]))
                        if isinstance(o.get("th"), (int, float)):
                            raw["th"].append(o["th"])
                    elif k == "rad":
                        raw["rad"].append((t, o))
                    elif k == "tof" and pc.grid64(o.get("d")):
                        raw["tof"].append((t, o["d"]))
        elif m.get("T") == 1002 and isinstance(m.get("gz"), (int, float)):
            gz, gz_at = despike.update(float(m["gz"])), t
        else:
            continue
        fresh = {k: v for k, v in last.items() if t - v[0] <= pc.FRESH_S[k]}
        gz_now = gz if t - gz_at < 1.0 else None
        d = pc.orient(fresh["tof"][1].get("d"), tof_flip) if "tof" in fresh else None
        th = pc.orient(fresh["amg"][1].get("t"), amg_flip) if "amg" in fresh else None
        rad = fresh["rad"][1] if "rad" in fresh else None
        stamps = {k: v[0] for k, v in fresh.items()}
        if gz_now is not None:
            stamps["gz"] = gz_at
        o = tr.update(t, d=d, t=th, rad=rad, stamps=stamps, parked=True, gz=gz_now, rows=rows)
        reps.append((t, o))
    return {"head": head, "reps": reps, "raw": raw}


# ---------------------------------------------------------------- score
def _med(v):
    return statistics.median(v) if v else None


def _corr(xs, ys):
    if len(xs) < 5:
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx > 0 and sy > 0 else None


def score_run(run: dict) -> dict:
    head, reps, raw = run["head"], run["reps"], run["raw"]
    truth = head.get("truth", {})
    body = [(t, o) for t, o in reps if t >= WARMUP_S]
    s = {"trial": head.get("trial"), "truth": truth, "n": len(body), "secs": body[-1][0] if body else 0.0}
    if not body:
        return s
    people = truth.get("people")
    tracking = [o["hold"] >= 2 for _, o in body]
    contact = [o["hold"] >= 1 for _, o in body]
    s["contact"] = sum(contact) / len(body)
    s["tracking"] = sum(tracking) / len(body)
    s["lock"] = sum(o["hold"] == 3 for _, o in body) / len(body)
    first = next((t for t, o in reps if o["hold"] >= 2), None)
    s["t_track"] = first
    if people is not None:
        s["right"] = s["tracking"] if people else 1.0 - s["contact"]   # the headline: was it right most of the time
    if isinstance(truth.get("range"), (int, float)):
        for src in ("ToF", "radar", "size", None):
            e = [abs(o["range"] - truth["range"]) for _, o in body
                 if o["range"] is not None and (src is None or o["range_src"] == src)]
            s[f"range_err{'_' + src if src else ''}"] = _med(e)
    if isinstance(truth.get("bearing"), (int, float)):
        s["bearing_err"] = _med([abs(o["bearing"] - truth["bearing"]) for _, o in body if o["bearing"] is not None])
    s["people_seen"] = _med([o["people"] for _, o in body])
    mo = truth.get("motion")
    if mo:
        labels = [o["motion"].split(" ")[0] for _, o in body if o["motion"]]
        want = {"still": ("STILL",), "cross": ("CROSSING",), "approach-leave": ("APPROACHING", "LEAVING")}.get(mo, ())
        s["motion_ok"] = sum(lb in want for lb in labels) / len(labels) if labels else None
    # raw sensor facts the docs ask for
    amg = [v for t, v in raw["amg"] if t >= WARMUP_S]
    if len(amg) >= 5:
        sd = [statistics.pstdev([f[i] for f in amg]) for i in range(64)]
        s["amg_noise_c"] = _med(sd)                       # per-pixel spread; only means noise in a still scene
        s["amg_median_c"] = _med([statistics.median(f) for f in amg])
        s["amg_fps"] = (len(amg) - 1) / (raw["amg"][-1][0] - raw["amg"][0][0]) if raw["amg"][-1][0] > raw["amg"][0][0] else None
    if raw["th"]:
        s["thermistor_c"] = _med(raw["th"])
    rad = [(t, o) for t, o in raw["rad"] if t >= WARMUP_S]
    if rad:
        hits = [o for _, o in rad if (o.get("mode") == 1 and o.get("n") == 1) or (o.get("mode") == 0 and o.get("pres"))]
        s["radar_hits"] = len(hits) / len(rad)
        rr = [o["range"] for o in hits if isinstance(o.get("range"), (int, float))]
        s["radar_range_med"] = _med(rr)
        if isinstance(truth.get("range"), (int, float)) and rr:
            s["radar_range_err"] = _med([abs(r - truth["range"]) for r in rr])
        # Q41: does the radar's speed match how the ToF says the range changes?
        tof_r = [(t, o["tof_m"]) for t, o in body if o.get("tof_m") is not None]
        xs, ys = [], []
        for t, o in rad:
            if not isinstance(o.get("speed"), (int, float)) or o.get("n") != 1:
                continue
            near = [(tt, m) for tt, m in tof_r if abs(tt - t) <= 0.6]
            if len(near) >= 3:
                xs.append(o["speed"])
                ys.append(pt.slope(near) or 0.0)
        s["speed_vs_tof"] = _corr(xs, ys)
    orient = truth.get("orient")
    if orient:
        blobs = [o["blob"] for _, o in body if o.get("blob")]
        objs = [o["obj"] for _, o in body if o.get("obj")]
        s["blob_col"] = _med([b["col"] for b in blobs])
        s["blob_row"] = _med([b["row"] for b in blobs])
        s["tof_col"] = _med([b["col"] for b in objs])
        if orient == "left":
            s["orient_ok"] = (s["blob_col"] is not None and s["blob_col"] < 3.5,
                              s["tof_col"] is not None and s["tof_col"] < 3.5)
        elif orient == "high":
            s["orient_ok"] = (s["blob_row"] is not None and s["blob_row"] < 3.5, None)
    return s


def _load_all(path) -> tuple:
    """(head, [(seconds from the start mark, line)]) with every line kept: replies, cmd and phase marks."""
    head, rows, started = None, [], None
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            o = json.loads(line)
            if head is None:
                head = o
            elif o.get("mark") == "start":
                started = o["t"]
            elif started is not None:
                rows.append((o["t"] - started, o))
    return head or {}, rows


def _span(vals):
    return max(vals) - min(vals) if len(vals) >= 2 else None


def despike_gz(samples) -> tuple:
    """Gyro z samples [(t, dps)] with the torn reads taken out, and how many there were. A sample that stands 16 +- 1.5
    dps off the median of the four nearest others is that sample minus 16 (or plus): the firmware reads each axis as
    two bytes and a high byte that changes between them is an error of exactly 256 LSB ⚠️ not proved on the board, but
    it fits every spike seen parked. Real motion does not produce a lone step of exactly that size."""
    out, torn = [], 0
    for i, (t, g) in enumerate(samples):
        near = [samples[j][1] for j in range(max(0, i - 2), min(len(samples), i + 3)) if j != i]
        if len(near) >= 2:
            d = g - statistics.median(near)
            if abs(abs(d) - TORN_DPS) <= TORN_TOL:
                g -= TORN_DPS if d > 0 else -TORN_DPS
                torn += 1
        out.append((t, g))
    return out, torn


def _turn_deg(imu, t0: float, t1: float) -> tuple:
    """The gyro's z turned through [t0, t1], degrees (trapezoids over the T:1002 samples), and the longest gap
    between samples in it, seconds. (None, gap) if there are under 3 samples. A point-sampled gyro misses a turn that
    happens between its samples: check the gap (TURN_GAP_S) and the firmware's yaw before believing the number."""
    s = [(t, g) for t, g in imu if t0 <= t <= t1]
    if len(s) < 3:
        return None, None
    gap = max(b[0] - a[0] for a, b in zip(s, s[1:]))
    return sum(0.5 * (g0 + g1) * (t1_ - t0_) for (t0_, g0), (t1_, g1) in zip(s, s[1:])), gap


def _yaw_deg(yaws, t0: float, t1: float) -> Optional[float]:
    """How far the firmware's fused yaw (T:1002 `y`) moved between t0 and t1, degrees, wrapped. It is not trusted
    on the WAVE ROVER (fixed dt, no magnetometer calibration): it is the second opinion beside the gyro."""
    a = [y for t, y in yaws if t <= t0]
    b = [y for t, y in yaws if t <= t1]
    if not a or not b:
        return None
    return (b[-1] - a[-1] + 180.0) % 360.0 - 180.0


def _tof_move_m(frames, before: tuple, after: tuple) -> Optional[float]:
    """How the room's distance changed between two still windows: the median change over the zones that are a wall
    (or overhead) in both and read 0.15-3.5 m (metres, positive = further; a drive forward at a wall gives a negative
    number). Floor zones are left out: the floor stays the same distance from the sensor however far it drives."""
    def window(w):
        fs = [d for t, d in frames if w[0] <= t <= w[1]]
        if len(fs) < 2:
            return None, None
        d = [statistics.median(f[i] for f in fs) for i in range(64)]
        return d, pc.tof_zones(pc.orient(d, pc.TOF_FLIP))
    (a, za), (b, zb) = window(before), window(after)
    if a is None or b is None:
        return None
    diffs = []
    oa, ob = pc.orient(a, pc.TOF_FLIP), pc.orient(b, pc.TOF_FLIP)
    for i in range(64):
        x, y = za[i], zb[i]
        if x and y and x.kind in ("wall", "over") and y.kind in ("wall", "over") and TOF_WALL_MIN_MM <= oa[i] <= 3500 \
                and TOF_WALL_MIN_MM <= ob[i] <= 3500:
            diffs.append((ob[i] - oa[i]) / 1000.0)
    return statistics.median(diffs) if len(diffs) >= 4 else None


def score_drive(path) -> dict:
    """The drive trial: per leg, the ToF's range change and the gyro's turn; vibration and radar moving against
    still; how often the sensors answered and how long the link took. The wheels have no encoders, so the ToF
    (against a wall) and the gyro are the only record of what a leg did."""
    head, rows = _load_all(path)
    marks = [(t, o["name"]) for t, o in rows if o.get("mark") == "phase"]
    last_t = rows[-1][0] if rows else 0.0
    win = {name: (t, marks[i + 1][0] if i + 1 < len(marks) else last_t) for i, (t, name) in enumerate(marks)}
    msgs = [(t, o["msg"]) for t, o in rows if isinstance(o.get("msg"), dict)]
    imu = [(t, m) for t, m in msgs if m.get("T") == 1002 and isinstance(m.get("gz"), (int, float))]
    frames = [(t, m["tof"]["d"]) for t, m in msgs if m.get("T") == 1001 and isinstance(m.get("tof"), dict)
              and pc.grid64(m["tof"].get("d"))]
    rad = [(t, m["rad"]) for t, m in msgs if m.get("T") == 1001 and isinstance(m.get("rad"), dict)
           and "err" not in m["rad"]]
    gz, torn = despike_gz([(t, float(m["gz"])) for t, m in imu])
    yaws = [(t, float(m["y"])) for t, m in imu if isinstance(m.get("y"), (int, float))]
    cmds = [o["cmd"] for _, o in rows if isinstance(o.get("cmd"), dict) and o["cmd"].get("T") == 1]
    s = {"trial": head.get("trial"), "drive": True, "phases": len(win), "cmds": len(cmds), "gz_torn": torn,
         "power": max((abs(m.get("L", 0)) for m in cmds), default=0.0)}
    if len(win) < 5:
        return s

    def settled(name):                                    # the last second of a still window: the wheels have stopped
        return win[name][1] - 1.0, win[name][1]
    legs = {"fwd": ("still-1", "still-2"), "back": ("still-2", "still-3")}
    for leg, (b, a) in legs.items():
        s[f"tof_{leg}_m"] = _tof_move_m(frames, settled(b), settled(a))
        s[f"turn_{leg}_deg"], s[f"turn_{leg}_gap_s"] = _turn_deg(gz, win[leg][0], win[leg][1] + SETTLE_S)
        s[f"yaw_{leg}_deg"] = _yaw_deg(yaws, win[leg][0], win[leg][1] + SETTLE_S)
    if s["turn_fwd_deg"] is not None and s["turn_back_deg"] is not None:
        s["turn_net_deg"] = s["turn_fwd_deg"] + s["turn_back_deg"]
    if s["yaw_fwd_deg"] is not None and s["yaw_back_deg"] is not None:
        s["yaw_net_deg"] = s["yaw_fwd_deg"] + s["yaw_back_deg"]
    moving = [m["az"] for t, m in imu if isinstance(m.get("az"), (int, float))
              and any(win[k][0] <= t < win[k][1] for k in ("fwd", "back"))]
    still = [m["az"] for t, m in imu if isinstance(m.get("az"), (int, float))
             and (win["still-1"][0] <= t < win["still-1"][1])]
    s["vib_move_mg"] = statistics.pstdev(moving) if len(moving) >= 3 else None
    s["vib_still_mg"] = statistics.pstdev(still) if len(still) >= 3 else None
    dur = max(1e-6, last_t)
    s["imu_hz"] = len(imu) / dur
    s["imu_gap_max_s"] = max((b[0] - a[0] for a, b in zip(imu, imu[1:])), default=None)
    s["tof_hz"] = len(frames) / dur

    def radar(names):
        w = [win[n] for n in names]
        rs = [o for t, o in rad if any(a <= t < b for a, b in w)]
        hits = [o["range"] for o in rs if o.get("n") == 1 and isinstance(o.get("range"), (int, float))]
        return (len(hits) / len(rs) if rs else None), _span(hits)
    s["radar_move_hits"], s["radar_move_span_m"] = radar(("fwd", "back"))
    s["radar_still_hits"], s["radar_still_span_m"] = radar(("still-1",))
    rtt = sorted(o["rtt"] for _, o in rows if isinstance(o.get("rtt"), (int, float)))
    if rtt:
        s["rtt_med_ms"] = rtt[len(rtt) // 2]
        s["rtt_p95_ms"] = rtt[min(len(rtt) - 1, int(0.95 * len(rtt)))]
        s["rtt_max_ms"] = rtt[-1]
    return s


def _head_of(path) -> dict:
    with Path(path).open(encoding="utf-8") as f:
        try:
            return json.loads(f.readline() or "{}")
        except json.JSONDecodeError:
            return {}


def score_file(path) -> dict:
    if _head_of(path).get("trial") in DRIVE_TRIALS:
        return score_drive(path)
    return score_run(replay(Path(path)))


def drive_line(s: dict) -> str:
    def f(k, fmt):
        v = s.get(k)
        return "-" if v is None else fmt.format(v)

    def turn(leg):                                        # the gyro's turn, marked ? when samples were missing, then yaw
        g = s.get(f"turn_{leg}_gap_s")
        return f"{f('turn_' + leg + '_deg', '{:+.0f}')}{'?' if g is not None and g > TURN_GAP_S else ''}" \
               f"/{f('yaw_' + leg + '_deg', '{:+.0f}')}"
    return (f"{s.get('trial', '?'):16} ToF fwd {f('tof_fwd_m', '{:+.2f}')} back {f('tof_back_m', '{:+.2f}')} m  "
            f"turn gyro/fw-yaw fwd {turn('fwd')} back {turn('back')} deg  vib move/still "
            f"{f('vib_move_mg', '{:.0f}')}/{f('vib_still_mg', '{:.0f}')} mg  radar span move/still "
            f"{f('radar_move_span_m', '{:.1f}')}/{f('radar_still_span_m', '{:.1f}')} m  imu {f('imu_hz', '{:.1f}')} Hz "
            f"(gap {f('imu_gap_max_s', '{:.2f}')} s, {s.get('gz_torn', 0)} torn gz) tof {f('tof_hz', '{:.1f}')} Hz  "
            f"rtt p95 {f('rtt_p95_ms', '{:.0f}')} max {f('rtt_max_ms', '{:.0f}')} ms")


def summary_line(s: dict) -> str:
    if s.get("drive"):
        return drive_line(s)

    def f(k, fmt):
        v = s.get(k)
        return "-" if v is None else (fmt.format(v) if not isinstance(v, tuple) else str(v))
    return (f"{s.get('trial', '?'):16} right {f('right', '{:.0%}'):>5}  track {f('tracking', '{:.0%}'):>5}  "
            f"lock {f('lock', '{:.0%}'):>5}  range err {f('range_err', '{:.2f}'):>5} m  bearing err "
            f"{f('bearing_err', '{:.0f}'):>3} deg  people {f('people_seen', '{:.0f}')}  motion "
            f"{f('motion_ok', '{:.0%}'):>5}  radar hits {f('radar_hits', '{:.0%}'):>5} err "
            f"{f('radar_range_err', '{:.2f}')}  noise {f('amg_noise_c', '{:.2f}')} C  orient {f('orient_ok', '')}")


def files_in(target) -> list:
    p = Path(target)
    return sorted(p.glob("*.jsonl")) if p.is_dir() else [p]


def overall(scores: list) -> float:
    """One number for tune: right most of the time, ranges and bearings close. Higher is better."""
    rights = [s["right"] for s in scores if s.get("right") is not None]
    rerr = [s["range_err"] for s in scores if s.get("range_err") is not None]
    berr = [s["bearing_err"] for s in scores if s.get("bearing_err") is not None]
    return (sum(rights) / len(rights) if rights else 0.0) - 0.2 * (_med(rerr) or 0.0) - 0.005 * (_med(berr) or 0.0)


# ---------------------------------------------------------------- tune
TUNABLE = {   # person_track constant: values tried
    "FG_C": (0.6, 0.8, 1.0, 1.3, 1.6),
    "BLOB_MIN_C": (1.0, 1.5, 2.0, 2.5),
    "BG_TAU_S": (15.0, 30.0, 60.0, 120.0),
    "RAD_HIT": (0.3, 0.4, 0.5, 0.6, 0.7),
    "HOLD_S": (0.8, 1.5, 2.5),
    "NEW_M": (0.15, 0.25, 0.4),
}


def tune(targets, passes: int = 2) -> dict:
    """Coordinate search over TUNABLE, scored by overall() on every recording. Prints the best values; the code is
    not changed (copy them into person_track.py once they make sense)."""
    files = [f for t in targets for f in files_in(t)]
    cache = {}

    def evaluate():
        key = tuple(getattr(pt, k) for k in TUNABLE)
        if key not in cache:
            cache[key] = overall([score_file(f) for f in files])
        return cache[key]

    best = evaluate()
    print(f"start {best:.3f}  " + "  ".join(f"{k}={getattr(pt, k)}" for k in TUNABLE))
    for _ in range(passes):
        for k, vals in TUNABLE.items():
            keep = getattr(pt, k)
            for v in vals:
                setattr(pt, k, v)
                sc = evaluate()
                if sc > best + 1e-6:
                    best, keep = sc, v
            setattr(pt, k, keep)
        print(f"pass  {best:.3f}  " + "  ".join(f"{k}={getattr(pt, k)}" for k in TUNABLE))
    return {k: getattr(pt, k) for k in TUNABLE}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    r = sub.add_parser("record")
    r.add_argument("trial", nargs="+", help="one or more trial names, recorded in order on one link")
    r.add_argument("--host", default=os.environ.get("ROVER_HOST", "192.168.4.1"))
    r.add_argument("--port", help="serial port instead of HTTP, e.g. COM5")
    r.add_argument("--secs", type=float)
    r.add_argument("--truth", help="override or add truth, e.g. range=1.95,bearing=-3")
    r.add_argument("--ave", choices=("on", "off"), help="AMG8833 twice-moving-average (project firmware T:151)")
    r.add_argument("--amg-ms", type=int, help="thermal read interval, ms (Deck default 200; 100 = the sensor's 10 fps)")
    r.add_argument("--note", default="")
    r.add_argument("--out")
    r.add_argument("--no-wait", action="store_true", help="start at once instead of waiting for Enter")
    r.add_argument("--drive", action="store_true", help="allow the trials that MOVE the rover (drive-2s)")
    r.add_argument("--drive-clear", type=float, default=DRIVE_CLEAR_M,
                   help=f"how far ahead the ToF must be clear of walls and drops, m (default {DRIVE_CLEAR_M}, floor {DRIVE_MIN_CLEAR_M})")
    r.add_argument("--drive-power", type=float, default=DRIVE_POWER,
                   help=f"drive trial power, T:1 L/R (0.5 = full PWM); default {DRIVE_POWER}, capped at {DRIVE_MAX_POWER}")
    for name in ("replay", "score", "tune"):
        p = sub.add_parser(name)
        p.add_argument("target", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for name, (secs, truth, rmode, how) in TRIALS.items():
            mode = {None: "radar as is", 0: "radar presence", 1: "radar speed"}[rmode]
            print(f"{name:16} {secs:4d} s  {mode:15} {json.dumps(truth)}\n    {how}\n")
    elif a.cmd == "record":
        record(a)
    elif a.cmd == "replay":
        for f in [f for t in a.target for f in files_in(t)]:
            if _head_of(f).get("trial") in DRIVE_TRIALS:
                print(summary_line(score_drive(f)))
                continue
            run = replay(f)
            for t, o in run["reps"][::10]:
                rng = f"{o['range']:.2f}{o['range_src'][:1]}" if o["range"] is not None else "  -  "
                brg = f"{o['bearing']:+5.1f}" if o["bearing"] is not None else "   - "
                print(f"{t:6.1f}  {o['level']:10} {o['what']:18} {rng:>6} {brg}  {o['motion']:18} {o['note']}")
            print(summary_line(score_run(run)))
    elif a.cmd == "score":
        scores = [score_file(f) for t in a.target for f in files_in(t)]
        for s in scores:
            print(summary_line(s))
        print(f"overall {overall(scores):.3f}")
    elif a.cmd == "tune":
        tune(a.target)


if __name__ == "__main__":
    main()
