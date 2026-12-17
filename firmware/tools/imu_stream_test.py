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
    a = ap.parse_args()
    if a.mode == "rates":
        rates(a.port, a.out)
    else:
        turn(a.port, a.secs, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
