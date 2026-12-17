"""Wheels-up drive test for the ESP32 firmware over USB serial.

    python firmware/tools/drive_test.py run --port COM3 --out firmware/backups/drive-<name>.json
    python firmware/tools/drive_test.py compare firmware/backups/drive-stock.json firmware/backups/drive-project.json

**Wheels off the ground, board on battery power.** The rover has no encoders, so motor activity is measured as
chassis vibration: the spread of the gyro rate (|g| in T:1002) in short windows, compared with the at-rest baseline.
Duty = |L| x 512 / 255 (8-bit LEDC), so L=0.2 is 40 % and 0.05 is 10 %. Every drive phase is at most 40 % duty
and 2 s long, ends with a stop, and a stop is always sent on exit.

One phase at a time:  python firmware/tools/drive_test.py step --port COM3 --cmd '{"T":1,"L":0.2,"R":0.2}' --secs 2
(--once sends the command a single time and times the heartbeat stop by eye; no keep-alive).
Hold threshold: add --kick '{"T":11,"L":30,"R":30}' --kick-secs 1 to spin the wheels up first, then drop to --cmd.

Phases: T:1 forward, reverse, left only, right only; T:13 forward and spin; T:11 raw PWM; heartbeat stop after one
T:1 (default 3000 ms); heartbeat after T:136 cmd 1000, then T:136 cmd 3000 restored (RAM only, never <= 0).
T:1001 L/R are logged during driving (always 0 on WAVE ROVER).

LIMITATION (first run, 2026-12-17): with the wheels free, 40 % duty barely shakes the chassis, and T:126 polled at
about 25 Hz cannot see motor vibration. Readings at rest and while driving overlapped, so the run/idle and
heartbeat verdicts are NOT reliable. Only the start and stop jolts show. Needs a better signal (motor current from the
INA219, or a person watching) before compare means anything.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__file__))
from api_parity import BOOT_DONE, open_port, read_for  # noqa: E402

STOP = '{"T":1,"L":0,"R":0}'
POLL_S = 0.04       # T:126 poll period
KEEPALIVE_S = 0.5   # motion command resend period inside a phase
WIN_S = 0.25        # vibration window

# (name, command or None for rest, seconds, resend as keep-alive?)
DRIVE = [
    ("rest", None, 2.0),
    ("t1_forward_0.2", '{"T":1,"L":0.2,"R":0.2}', 2.0),
    ("t1_reverse_0.2", '{"T":1,"L":-0.2,"R":-0.2}', 2.0),
    ("t1_left_only", '{"T":1,"L":0.2,"R":0}', 2.0),
    ("t1_right_only", '{"T":1,"L":0,"R":0.2}', 2.0),
    ("t13_forward_x0.2", '{"T":13,"X":0.2,"Z":0}', 2.0),
    ("t13_spin_z3.2", '{"T":13,"X":0,"Z":3.2}', 2.0),   # 3.2 * 0.125 / 2 = +-0.2 per side
    ("t11_pwm_100", '{"T":11,"L":100,"R":100}', 2.0),   # raw PWM, about the same as T:1 0.2 (102)
    ("t1_low_0.05", '{"T":1,"L":0.05,"R":0.05}', 2.0),  # 10 % PWM: does it start?
]


class Rig:
    def __init__(self, port: str):
        self.s = open_port(port)
        self.buf = b""
        self.t0 = time.time()
        self.samples: list[tuple[float, float]] = []   # (t, |gyro|)
        self.base: list[dict] = []

    def send(self, line: str) -> None:
        self.s.write((line + "\n").encode())

    def pump(self) -> None:
        self.buf += self.s.read(4096)
        *lines, self.buf = self.buf.split(b"\n")
        now = time.time() - self.t0
        for ln in lines:
            try:
                f = json.loads(ln)
            except ValueError:
                continue
            if not isinstance(f, dict):
                continue
            if f.get("T") == 1002:
                self.samples.append((now, math.sqrt(f["gx"] ** 2 + f["gy"] ** 2 + f["gz"] ** 2)))
            elif f.get("T") == 1001:
                self.base.append({"t": round(now, 2), "L": f.get("L"), "R": f.get("R"), "v": f.get("v")})

    def run_for(self, seconds: float, keepalive: str | None = None, first: str | None = None) -> tuple[float, float]:
        """Poll T:126 (and T:130 twice a second) for `seconds`; return (start, end) times."""
        start = time.time() - self.t0
        if first:
            self.send(first)
        last_ka = last_fb = time.time()
        end = time.time() + seconds
        while time.time() < end:
            self.send('{"T":126}')
            if time.time() - last_fb > 0.5:
                self.send('{"T":130}')
                last_fb = time.time()
            if keepalive and time.time() - last_ka > KEEPALIVE_S:
                self.send(keepalive)
                last_ka = time.time()
            t = time.time() + POLL_S
            while time.time() < t:
                self.pump()
        return start, time.time() - self.t0

    def stop(self) -> None:
        for _ in range(3):
            self.send(STOP)
            time.sleep(0.05)

    def windows(self, a: float, b: float) -> list[tuple[float, float]]:
        """(window start, stdev of |gyro|) for each WIN_S window in [a, b)."""
        out, t = [], a
        while t + WIN_S <= b + 1e-6:
            xs = [g for (ts, g) in self.samples if t <= ts < t + WIN_S]
            if len(xs) >= 3:
                out.append((round(t - a, 2), statistics.pstdev(xs)))
            t += WIN_S
        return out


def wait_boot(r: Rig) -> float:
    r.s.rts = True
    time.sleep(0.15)
    r.s.rts = False
    t0, seen = time.time(), []
    while time.time() - t0 < 30:
        seen += read_for(r.s, 0.5)
        if any(BOOT_DONE in ln for ln in seen):
            read_for(r.s, 1.0)
            return time.time() - t0
    raise SystemExit("boot marker not seen; is this the WAVE ROVER firmware?")


def run(port: str, out: str) -> None:
    r = Rig(port)
    res: dict = {"port": port, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "phases": {}, "heartbeat": {}}
    try:
        print(f"boot {wait_boot(r):.1f} s. WHEELS UP: driving starts now.")
        r.samples.clear()
        r.base.clear()
        for name, cmd, secs in DRIVE:
            a, b = r.run_for(secs, keepalive=cmd, first=cmd)
            r.stop()
            ws = [v for _, v in r.windows(a + 0.25, b)]   # skip spin-up
            fb = [x for x in r.base if a <= x["t"] < b]
            res["phases"][name] = {
                "cmd": cmd,
                "vib_median": round(statistics.median(ws), 3) if ws else None,
                "n": len(ws),
                "L": sorted({x["L"] for x in fb}),
                "R": sorted({x["R"] for x in fb}),
            }
            print(f"{name:18s} vib {res['phases'][name]['vib_median']}  T:1001 L/R {res['phases'][name]['L']}/{res['phases'][name]['R']}")
            r.run_for(1.0)  # coast down between phases

        rest = res["phases"]["rest"]["vib_median"]
        for label, delay_cmd in (("default_3000", None), ("t136_1000", '{"T":136,"cmd":1000}')):
            if delay_cmd:
                r.send(delay_cmd)
                r.run_for(0.3)
            a, b = r.run_for(6.0, first='{"T":1,"L":0.2,"R":0.2}')  # one command, then silence
            ws = r.windows(a, b)
            thresh = max(3 * rest, (rest + statistics.median(v for _, v in ws[1:6])) / 2) if rest is not None else None
            running = [t for t, v in ws if v > thresh]
            stop_at = round(max(running) + WIN_S, 2) if running else None
            res["heartbeat"][label] = {"stop_after_s": stop_at, "threshold": round(thresh, 3), "trace": ws}
            print(f"heartbeat {label:13s} motors stopped about {stop_at} s after the single T:1")
            r.stop()
            r.run_for(1.0)
        r.send('{"T":136,"cmd":3000}')
        r.run_for(0.3)
        res["heartbeat"]["restored_3000"] = True
    finally:
        r.stop()
        r.send('{"T":136,"cmd":3000}')
        r.s.close()
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(f"written {out}")


def step(port: str, line: str, secs: float, once: bool, kick: str | None = None, kick_secs: float = 1.0) -> int:
    """One phase, no reset: optionally run `kick` for `kick_secs` first (to get the wheels turning), then send
    `line` (resent every KEEPALIVE_S unless `once`) for `secs` without stopping in between, then stop."""
    json.loads(line)  # refuse malformed input before touching the motors
    if kick:
        json.loads(kick)
    r = Rig(port)
    try:
        if kick:
            r.send(kick)
            print(f"kick {kick} for {kick_secs} s")
            r.run_for(kick_secs, keepalive=kick)
        r.send(line)
        print(f"sent {line}" + (" once (heartbeat should stop it)" if once else f", keep-alive for {secs} s"))
        r.run_for(secs, keepalive=None if once else line)
    finally:
        r.stop()
        r.s.close()
    print("stop sent")
    return 0


def compare(a_path: str, b_path: str) -> int:
    a, b = (json.load(open(p, encoding="utf-8")) for p in (a_path, b_path))
    ra, rb = a["phases"]["rest"]["vib_median"], b["phases"]["rest"]["vib_median"]
    fails = 0
    print(f"A = {a_path}\nB = {b_path}\nrest vibration A {ra}  B {rb}\n")
    for name, *_ in DRIVE[1:]:
        pa, pb = a["phases"][name], b["phases"][name]
        ma, mb = pa["vib_median"] / ra, pb["vib_median"] / rb   # x times rest
        on_a, on_b = ma > 3, mb > 3
        ok = on_a == on_b and (not on_a or 0.5 <= mb / ma <= 2)
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:18s} vib x rest  A {ma:5.1f} ({'run' if on_a else 'idle'})"
              f"  B {mb:5.1f} ({'run' if on_b else 'idle'})   L/R A {pa['L']}/{pa['R']}  B {pb['L']}/{pb['R']}")
    for k in ("default_3000", "t136_1000"):
        sa, sb = a["heartbeat"][k]["stop_after_s"], b["heartbeat"][k]["stop_after_s"]
        ok = sa is not None and sb is not None and abs(sa - sb) <= 0.5
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  heartbeat {k:13s} stop after A {sa} s  B {sb} s")
    print(f"\n{'DRIVE PARITY OK' if not fails else f'{fails} DRIVE PARITY FAILURE(S)'}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("run")
    c.add_argument("--port", required=True)
    c.add_argument("--out", required=True)
    st = sub.add_parser("step", help="one phase: send --cmd for --secs (keep-alive), then stop")
    st.add_argument("--port", required=True)
    st.add_argument("--cmd", dest="line", required=True)
    st.add_argument("--secs", type=float, default=2.0)
    st.add_argument("--once", action="store_true", help="send once, no keep-alive (heartbeat test)")
    st.add_argument("--kick", help="command to run first, then switch to --cmd without stopping (hold threshold)")
    st.add_argument("--kick-secs", type=float, default=1.0)
    d = sub.add_parser("compare")
    d.add_argument("a")
    d.add_argument("b")
    args = ap.parse_args()
    if args.cmd == "run":
        run(args.port, args.out)
        return 0
    if args.cmd == "step":
        return step(args.port, args.line, args.secs, args.once, args.kick, args.kick_secs)
    return compare(args.a, args.b)


if __name__ == "__main__":
    sys.exit(main())
