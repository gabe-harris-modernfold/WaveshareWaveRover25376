"""Human-sensing trials: record the P1 sensors in set scenes, then replay, score and tune person_track offline.

    python deck/human_trials.py list                                   # the trials, what to do in each
    python deck/human_trials.py record seated-2m --host 192.168.4.1    # or --port COM5; --truth range=1.95 to override
    python deck/human_trials.py replay data/human-trials/2026-12-21/seated-2m.jsonl
    python deck/human_trials.py score data/human-trials/2026-12-21     # every trial in the folder, one table
    python deck/human_trials.py tune data/human-trials/2026-12-21      # search the tracker's thresholds

A recording is JSON lines: a header {"trial", "truth", "started", "via", "ave", "stream", "radar_mode", "note"}, then
{"t": seconds from the start, "msg": <every reply the rover sent>}. The rover is parked for every trial and is never
driven by this tool: the only commands sent are T:152 (sensor stream), T:151 (thermal averaging), T:150 (radar mode),
T:130 and T:126 (reads). Nothing here changes the radar's saved settings.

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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "core"))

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
}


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
        self.tr.start_reader(self.on)

    def write(self, o) -> None:
        with self.lock:
            if self.f is not None:
                self.f.write(json.dumps(o) + "\n")

    def on(self, msg) -> None:
        if msg.get("T") == 1001:
            self.seen_1001.set()
        self.write({"t": round(time.monotonic() - self.t0, 3), "msg": msg})

    def send(self, cmd) -> None:
        try:
            self.tr.send(cmd)
        except OSError as e:                              # one lost HTTP reply is not the end of a trial
            self.write({"t": round(time.monotonic() - self.t0, 3), "msg": {"err": str(e)}})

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


def record_one(ses: _Session, trial: str, args, day: str) -> Path:
    from wave_rover import commands as c

    secs, truth, rmode, how = TRIALS.get(trial, (args.secs or 30, {}, None, "(not a listed trial)"))
    secs = args.secs or secs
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
            input("Set the scene, then press Enter to start (Ctrl-C to abort)... ")
    except BaseException:
        ses.send(c.sensor_stream(**pc.STREAM_OFF))       # aborted at the prompt: leave the board quiet
        raise
    head = {"trial": trial, "truth": truth, "started": dt.datetime.now().isoformat(timespec="seconds"),
            "via": args.port or args.host, "ave": ave, "stream": stream, "radar_mode": rmode, "note": args.note}
    with ses.lock:
        ses.f = out.open("w", encoding="utf-8")
        ses.f.write(json.dumps(head) + "\n")
    ses.write({"t": round(time.monotonic() - ses.t0, 3), "mark": "start"})
    try:
        end, next_imu = time.monotonic() + secs, 0.0
        while time.monotonic() < end:
            now = time.monotonic()
            ses.send({"T": 130})
            if now >= next_imu:
                ses.send({"T": 126})
                next_imu = now + IMU_S
            print(f"\r  recording: {max(0, end - time.monotonic()):5.1f} s left ", end="", flush=True)
            time.sleep(max(0.0, POLL_S - (time.monotonic() - now)))
        print("\r  done.                         ")
    finally:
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
    day = dt.date.today().isoformat()
    ses = _Session(args)
    outs = []
    try:
        print(f"Connecting to {args.port or args.host} ...")
        if not ses.wait_ready():
            raise SystemExit("The rover did not answer T:130. Is the Deck app (or a serial monitor) using the link?")
        print("Rover answering. The rover is never driven by this tool.")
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
            gz, gz_at = float(m["gz"]), t
        else:
            continue
        fresh = {k: v for k, v in last.items() if t - v[0] <= pc.FRESH_S[k]}
        d = pc.orient(fresh["tof"][1].get("d"), tof_flip) if "tof" in fresh else None
        th = pc.orient(fresh["amg"][1].get("t"), amg_flip) if "amg" in fresh else None
        rad = fresh["rad"][1] if "rad" in fresh else None
        o = tr.update(t, d=d, t=th, rad=rad, stamps={k: v[0] for k, v in fresh.items()}, parked=True,
                      gz=gz if t - gz_at < 1.0 else None, rows=rows)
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


def score_file(path) -> dict:
    return score_run(replay(Path(path)))


def summary_line(s: dict) -> str:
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
