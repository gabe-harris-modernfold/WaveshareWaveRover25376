"""IMU data-rate test for the ESP32 firmware over USB serial. No motors are commanded.

    python firmware/tools/imu_stream_test.py rates --port COM3 --out firmware/backups/imu-rates.json
    python firmware/tools/imu_stream_test.py turn  --port COM3 --secs 30 --out firmware/backups/imu-turn.json

rates: (A) T:126 request/response as fast as replies come back: rate, latency, timeouts.
       (B) T:126 pipelined at fixed rates (25/50/100/200 Hz): replies per second and loss.
       (C) T:131 stream of T:1001 with T:142 = 0/10/20/50 ms, and with T:126 polled at 25 Hz alongside.
       Freshness: share of consecutive T:1002 replies whose accel+gyro values repeat the previous reply.
       Restores T:142 0 and T:131 off at the end. The board is not reset.
turn:  logs T:126 as fast as possible while you turn the rover by hand (hold it still for a few seconds
       first, turn, then hold still again), then integrates gx/gy/gz over host time. The bias per axis comes
       from the quietest 1 s window. Prints a per-second trace; --out saves the raw samples.
       About 90 for a 90-degree turn means deg/s; about 1.57 means rad/s.
warmup: resets the board (keep it flat and still), then logs T:126 at 25 Hz for --mins minutes to a JSON-lines
       file, printing spike-rejected gyro bias, spike counts and temperatures each minute.

    python firmware/tools/imu_stream_test.py warmup --port COM3 --mins 20 --out firmware/backups/imu-warmup.jsonl

sixface: logs T:126 at 25 Hz while you put the rover on each of its six faces (any order, still about 10 s each),
       finds the still periods, and fits accel offset and scale per axis.

    python firmware/tools/imu_stream_test.py sixface --port COM3 --secs 240 --out firmware/backups/imu-sixface.jsonl
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__file__))
from api_parity import open_port  # noqa: E402

IMU_KEYS = ("ax", "ay", "az", "gx", "gy", "gz")


class Link:
    def __init__(self, port: str):
        self.s = open_port(port)
        self.buf = b""

    def send(self, line: str) -> None:
        self.s.write((line + "\n").encode())

    def frames(self) -> list[tuple[float, dict]]:
        # Non-blocking: a blocking read(4096) waits for the port timeout (50 ms) and throttles every test to ~17 Hz.
        n = self.s.in_waiting
        if not n:
            time.sleep(0.0005)
            return []
        self.buf += self.s.read(n)
        *lines, self.buf = self.buf.split(b"\n")
        now, out = time.perf_counter(), []
        for ln in lines:
            try:
                f = json.loads(ln)
            except ValueError:
                continue
            if isinstance(f, dict) and f.get("T") in (1001, 1002):
                out.append((now, f))
        return out

    def drain(self, secs: float = 0.3) -> None:
        end = time.time() + secs
        while time.time() < end:
            self.frames()


def repeats(fr: list[dict]) -> float:
    """Share of consecutive T:1002 frames whose accel+gyro values equal the previous frame's."""
    vals = [tuple(f.get(k) for k in IMU_KEYS) for f in fr]
    if len(vals) < 2:
        return float("nan")
    return round(sum(a == b for a, b in zip(vals, vals[1:])) / (len(vals) - 1), 3)


def test_request_response(link: Link, secs: float = 10.0) -> dict:
    lat, got, timeouts = [], [], 0
    end = time.time() + secs
    while time.time() < end:
        t0 = time.perf_counter()
        link.send('{"T":126}')
        ok = False
        while time.perf_counter() - t0 < 0.2:
            for t, f in link.frames():
                if f["T"] == 1002:
                    lat.append((t - t0) * 1000)
                    got.append(f)
                    ok = True
            if ok:
                break
        timeouts += not ok
    lat.sort()
    return {
        "replies_per_s": round(len(got) / secs, 1),
        "latency_ms_p50": round(statistics.median(lat), 1) if lat else None,
        "latency_ms_p95": round(lat[int(0.95 * (len(lat) - 1))], 1) if lat else None,
        "latency_ms_max": round(lat[-1], 1) if lat else None,
        "timeouts": timeouts,
        "repeat_share": repeats(got),
        "mag_repeat_share": repeats([{k: f.get(k2) for k, k2 in zip(IMU_KEYS, ("mx", "my", "mz", "mx", "my", "mz"))} for f in got]),
    }


def test_pipelined(link: Link, hz: float, secs: float = 5.0) -> dict:
    sent, got = 0, []
    period = 1.0 / hz
    nxt = time.perf_counter()
    end = nxt + secs
    while time.perf_counter() < end:
        if time.perf_counter() >= nxt:
            link.send('{"T":126}')
            sent += 1
            nxt += period
        got += [f for _, f in link.frames() if f["T"] == 1002]
    t_end = time.perf_counter() + 0.5      # late replies still count
    while time.perf_counter() < t_end:
        got += [f for _, f in link.frames() if f["T"] == 1002]
    return {"target_hz": hz, "sent": sent, "replies": len(got), "replies_per_s": round(len(got) / secs, 1),
            "loss": round(1 - len(got) / sent, 3) if sent else None, "repeat_share": repeats(got)}


def test_stream(link: Link, interval_ms: int, poll_hz: float = 0, secs: float = 3.0) -> dict:
    link.send(f'{{"T":142,"cmd":{interval_ms}}}')
    link.send('{"T":131,"cmd":1}')
    link.drain(0.3)
    base, imu, gaps, last = 0, 0, [], None
    nxt = time.perf_counter()
    end = nxt + secs
    while time.perf_counter() < end:
        if poll_hz and time.perf_counter() >= nxt:
            link.send('{"T":126}')
            nxt += 1.0 / poll_hz
        for t, f in link.frames():
            if f["T"] == 1001:
                base += 1
                if last is not None:
                    gaps.append((t - last) * 1000)
                last = t
            else:
                imu += 1
    link.send('{"T":131,"cmd":0}')
    link.drain(0.3)
    return {"interval_ms": interval_ms, "poll_hz": poll_hz, "t1001_per_s": round(base / secs, 1),
            "t1002_per_s": round(imu / secs, 1),
            "gap_ms_max": round(max(gaps), 1) if gaps else None}


def rates(port: str, out: str) -> None:
    link = Link(port)
    res: dict = {"time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        link.send('{"T":131,"cmd":0}')
        link.drain(0.5)
        res["request_response"] = rr = test_request_response(link)
        print(f"A  T:126 request/response: {rr['replies_per_s']} replies/s, latency p50 {rr['latency_ms_p50']} ms, "
              f"p95 {rr['latency_ms_p95']} ms, max {rr['latency_ms_max']} ms, timeouts {rr['timeouts']}, "
              f"accel+gyro repeats {rr['repeat_share']}, mag repeats {rr['mag_repeat_share']}")
        res["pipelined"] = []
        for hz in (25, 50, 100, 200):
            p = test_pipelined(link, hz)
            res["pipelined"].append(p)
            print(f"B  T:126 at {hz:3d} Hz: {p['replies_per_s']} replies/s, loss {p['loss']}, repeats {p['repeat_share']}")
            link.drain(0.5)
        res["stream"] = []
        for ms, poll in ((0, 0), (10, 0), (20, 0), (50, 0), (0, 25), (20, 25)):
            st = test_stream(link, ms, poll)
            res["stream"].append(st)
            print(f"C  T:131 with T:142 {ms:2d} ms, T:126 poll {poll:2d} Hz: T:1001 {st['t1001_per_s']}/s, "
                  f"T:1002 {st['t1002_per_s']}/s, longest T:1001 gap {st['gap_ms_max']} ms")
    finally:
        link.send('{"T":142,"cmd":0}')
        link.send('{"T":131,"cmd":0}')
        link.s.close()
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(f"written {out}")


def turn(port: str, secs: float, out: str | None = None) -> None:
    link = Link(port)
    try:
        link.send('{"T":131,"cmd":0}')
        link.drain(0.5)
        print(f"Logging for {secs} s: turn the rover by hand about 90 degrees now, then hold it still.")
        samples: list[tuple[float, dict]] = []
        end = time.time() + secs
        while time.time() < end:
            t0 = time.perf_counter()
            link.send('{"T":126}')
            while time.perf_counter() - t0 < 0.2:
                fr = [(t, f) for t, f in link.frames() if f["T"] == 1002]
                if fr:
                    samples += fr
                    break
    finally:
        link.s.close()
    if len(samples) < 10:
        raise SystemExit("too few samples")
    t_start = samples[0][0]
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump([{"t": t - t_start, **fr} for t, fr in samples], f)
    # Bias per axis from the quietest 1 s window (the rover is still before and after the turn).
    def window(i0: int) -> list[dict]:
        return [f for t, f in samples[i0:] if t - samples[i0][0] < 1.0]
    starts = [i for i, (t, _) in enumerate(samples) if samples[-1][0] - t >= 1.0] or [0]
    quiet = min(starts, key=lambda i: statistics.pstdev([f["gz"] for f in window(i)] or [0.0]))
    bias = {k: statistics.mean(f[k] for f in window(quiet)) for k in ("gx", "gy", "gz")}
    angle = {k: 0.0 for k in bias}
    trace: list[str] = []
    next_mark = 1.0
    for (t1, f1), (t2, f2) in zip(samples, samples[1:]):
        for k in angle:
            angle[k] += ((f1[k] + f2[k]) / 2 - bias[k]) * (t2 - t1)
        if t2 - t_start >= next_mark:
            dy = (f2["y"] - samples[0][1]["y"] + 180) % 360 - 180
            trace.append(f"  t={next_mark:4.0f}s  gz={f2['gz'] - bias['gz']:7.1f}  "
                         f"int gz={angle['gz']:7.1f}  fused yaw change={dy:6.1f}")
            next_mark += 1.0
    yaw0, yaw1 = samples[0][1]["y"], samples[-1][1]["y"]
    dyaw = (yaw1 - yaw0 + 180) % 360 - 180
    peak = max(abs(f["gz"] - bias["gz"]) for _, f in samples)
    print(f"{len(samples)} samples ({len(samples) / secs:.0f}/s). bias gx {bias['gx']:.3f} gy {bias['gy']:.3f} "
          f"gz {bias['gz']:.3f} (quietest 1 s from t={samples[quiet][0] - t_start:.1f} s), peak |gz| {peak:.1f}")
    print("\n".join(trace))
    print(f"integrated gx {angle['gx']:.2f}  gy {angle['gy']:.2f}  gz {angle['gz']:.2f}   "
          "(gz about 90 means deg/s, about 1.57 means rad/s; sign + = counter-clockwise if z is up)")
    print(f"fused yaw change: {dyaw:.1f} deg (firmware Mahony filter; yaw is known to be unreliable, F7)")


def reset_board(port: str) -> float:
    """Pulse RTS to reset the ESP32 and wait for the boot marker. Returns the boot time in seconds."""
    from api_parity import BOOT_DONE, BOOT_TIMEOUT_S
    s = open_port(port)
    try:
        s.dtr = False
        s.rts = True
        time.sleep(0.1)
        s.rts = False
        t0, buf = time.time(), b""
        while time.time() - t0 < BOOT_TIMEOUT_S:
            buf += s.read(s.in_waiting or 1)
            if BOOT_DONE.encode() in buf:
                return time.time() - t0
    finally:
        s.close()
    raise SystemExit("boot marker not seen")


def warmup(port: str, mins: float, out: str, hz: float = 25.0, reset: bool = True) -> None:
    """Log T:126 at a fixed rate for `mins` minutes with the board still. Writes one JSON line per sample to `out`
    (so a partial run survives) and prints a summary per minute: spike-rejected gyro means, temperatures, spike counts."""
    if reset:
        print(f"Resetting the board (keep it flat and still)... boot took {reset_board(port):.1f} s", flush=True)
        time.sleep(1.0)
    link = Link(port)
    period = 1.0 / hz
    t_start = time.perf_counter()
    minute: list[dict] = []
    next_min = 60.0
    print(" min  n    gx      gy      gz    (deg/s, spikes removed)  spikes x/y/z   imu_temp  esp_temp", flush=True)
    try:
        link.send('{"T":131,"cmd":0}')
        link.drain(0.5)
        with open(out, "w", encoding="utf-8") as f:
            while (now := time.perf_counter() - t_start) < mins * 60:
                t0 = time.perf_counter()
                link.send('{"T":126}')
                while time.perf_counter() - t0 < period:
                    for t, fr in link.frames():
                        if fr["T"] == 1002:
                            fr["t"] = round(t - t_start, 3)
                            f.write(json.dumps(fr) + "\n")
                            minute.append(fr)
                if now >= next_min and minute:
                    f.flush()
                    row = [f"{next_min / 60:4.0f} {len(minute):4d}"]
                    spikes = []
                    for k in ("gx", "gy", "gz"):
                        v = [m[k] for m in minute]
                        med = statistics.median(v)
                        keep = [x for x in v if abs(x - med) < 8.0]
                        spikes.append(len(v) - len(keep))
                        row.append(f"{statistics.mean(keep):7.3f}")
                    row.append(f"   {'/'.join(map(str, spikes)):>12}")
                    row.append(f"  {statistics.mean(m['imu_temp'] for m in minute):8.2f}")
                    row.append(f"  {statistics.mean(m['temp'] for m in minute):8.2f}")
                    print(" ".join(row), flush=True)
                    minute, next_min = [], next_min + 60.0
    finally:
        link.s.close()
    print(f"written {out}")


FACES = {("az", 1): "flat (wheels down)", ("az", -1): "upside down", ("ay", 1): "y up", ("ay", -1): "y down",
         ("ax", 1): "x up", ("ax", -1): "x down"}


def sixface_fit(samples: list[dict]) -> dict:
    """Find still 1 s windows, group them by which accel axis carries gravity and its sign, and fit offset and scale
    per axis: offset = (plus + minus) / 2, one g = (plus - minus) / 2 (mg)."""
    win = 25  # samples, about 1 s at 25 Hz
    groups: dict[tuple[str, int], list[dict]] = {}
    for i in range(0, len(samples) - win, win // 2):
        w = samples[i:i + win]
        acc = {k: [s[k] for s in w] for k in ("ax", "ay", "az")}
        gyr = max(abs(statistics.median(s[k] for s in w)) for k in ("gx", "gy", "gz"))
        if gyr > 1.5 or any(statistics.pstdev(v) > 8.0 for v in acc.values()):
            continue
        mean = {k: statistics.median(v) for k, v in acc.items()}
        axis = max(mean, key=lambda k: abs(mean[k]))
        if abs(mean[axis]) < 800:
            continue
        groups.setdefault((axis, 1 if mean[axis] > 0 else -1), []).append(mean)
    faces = {}
    for key, ms in groups.items():
        faces[key] = {k: statistics.median(m[k] for m in ms) for k in ("ax", "ay", "az")} | {"windows": len(ms)}
    fit = {}
    for ax in ("ax", "ay", "az"):
        p, m = faces.get((ax, 1)), faces.get((ax, -1))
        if p and m:
            fit[ax] = {"plus": round(p[ax], 1), "minus": round(m[ax], 1), "offset_mg": round((p[ax] + m[ax]) / 2, 1),
                       "one_g_mg": round((p[ax] - m[ax]) / 2, 1)}
    return {"faces": {f"{FACES[k]} ({k[0]}{'+' if k[1] > 0 else '-'})": v for k, v in faces.items()}, "fit": fit}


def sixface(port: str, secs: float, out: str) -> None:
    import serial  # noqa: PLC0415
    link = Link(port)
    samples: list[dict] = []
    t_start = time.perf_counter()
    try:
        link.send('{"T":131,"cmd":0}')
        link.drain(0.5)
        print(f"Logging for {secs:.0f} s: put the rover on each of its six faces, still for about 10 s each.", flush=True)
        with open(out, "w", encoding="utf-8") as f:
            while time.perf_counter() - t_start < secs:
                t0 = time.perf_counter()
                link.send('{"T":126}')
                while time.perf_counter() - t0 < 0.04:
                    for t, fr in link.frames():
                        if fr["T"] == 1002:
                            fr["t"] = round(t - t_start, 3)
                            samples.append(fr)
                            f.write(json.dumps(fr) + "\n")
                f.flush()
    except serial.SerialException as e:
        print(f"Serial link lost after {time.perf_counter() - t_start:.0f} s ({e}); fitting what was logged.", flush=True)
    finally:
        try:
            link.s.close()
        except serial.SerialException:
            pass
    res = sixface_fit(samples)
    print(f"{len(samples)} samples, written {out}")
    for name, v in res["faces"].items():
        print(f"  {name:28s} ax {v['ax']:8.1f}  ay {v['ay']:8.1f}  az {v['az']:8.1f}   ({v['windows']} still windows)")
    for ax, v in res["fit"].items():
        print(f"  {ax}: +g {v['plus']:8.1f}  -g {v['minus']:8.1f}  offset {v['offset_mg']:+6.1f} mg  1 g = {v['one_g_mg']:6.1f} mg")
    missing = [n for k, n in FACES.items() if f"{n} ({k[0]}{'+' if k[1] > 0 else '-'})" not in res["faces"]]
    if missing:
        print("  missing faces: " + ", ".join(missing))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("rates")
    r.add_argument("--port", required=True)
    r.add_argument("--out", required=True)
    t = sub.add_parser("turn")
    t.add_argument("--port", required=True)
    t.add_argument("--secs", type=float, default=8.0)
    t.add_argument("--out", help="optional JSON file for the raw samples")
    w = sub.add_parser("warmup")
    w.add_argument("--port", required=True)
    w.add_argument("--mins", type=float, default=20.0)
    w.add_argument("--out", required=True, help="JSON-lines file for the raw samples")
    w.add_argument("--no-reset", action="store_true", help="log without resetting the board first")
    x = sub.add_parser("sixface")
    x.add_argument("--port", required=True)
    x.add_argument("--secs", type=float, default=240.0)
    x.add_argument("--out", required=True, help="JSON-lines file for the raw samples")
    a = ap.parse_args()
    if a.mode == "sixface":
        sixface(a.port, a.secs, a.out)
        return 0
    if a.mode == "rates":
        rates(a.port, a.out)
    elif a.mode == "warmup":
        warmup(a.port, a.mins, a.out, reset=not a.no_reset)
    else:
        turn(a.port, a.secs, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
