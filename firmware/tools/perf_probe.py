"""Round-trip times of read-only commands over the rover's HTTP API, for before/after firmware comparisons.

    python firmware/tools/perf_probe.py --host 192.168.4.106 [--n 100] [--out firmware/backups/perf-<name>.json]

Sends only reads (T:126, T:130, T:152 report, T:405, and T:160 when the build has it), one connection per command,
as the Deck does. Never drives a motor. Prints min / median / p90 / max per command and, on a build with diagnostics
(T:160), the board's own loop statistics.

--poller switches the background sensor poller on for the run (ToF 200 ms, thermal 200 ms, radar 100 ms, the Deck's
SCOPE page settings), so T:130 carries the sensor readings, and puts the intervals back as they were at the end.

--i2c 0|1 and --nap 0|1 set two switches of the build of 2026-12-23 before the run, for before/after numbers
without reflashing: the IMU read at 100 or 400 kHz, and the web server's 1 ms sleep per loop() pass kept (1) or
dropped (0). They stay as set until the board restarts (boot defaults: --i2c 1 --nap 0). The board line then shows
what each costs: loop rate, the imu task's time, and the 5 V branch current.
"""
import argparse
import http.client
import json
import statistics
import sys
import time
import urllib.parse

PROBES = [
    ("imu T:126", {"T": 126}),
    ("base T:130", {"T": 130}),
    ("poller T:152", {"T": 152}),
    ("wifi T:405", {"T": 405}),
]


def ask(host: str, cmd: dict, timeout: float = 3.0):
    """One command, one connection. Returns (seconds, parsed reply or None)."""
    path = "/js?json=" + urllib.parse.quote(json.dumps(cmd, separators=(",", ":")))
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection(host, 80, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Connection": "close"})
        body = conn.getresponse().read()
    finally:
        conn.close()
    dt = time.perf_counter() - t0
    try:
        return dt, json.loads(body)
    except ValueError:
        return dt, None


def ask_retry(host: str, cmd: dict, tries: int = 4):
    """ask(), tried again after a failed connection. Returns the reply or None."""
    for _ in range(tries):
        try:
            return ask(host, cmd)[1]
        except OSError:
            time.sleep(0.3)
    return None


SCOPE_POLLER = {"tof": 200, "amg": 200, "rad": 100}


def run(host: str, n: int, gap: float, poller: bool = False, switches: dict = None) -> dict:
    out = {"host": host, "n": n, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "probes": {}}
    ota = ask_retry(host, {"T": 157})
    if ota is None:
        sys.exit(f"no answer from {host}")
    if switches:
        got = ask_retry(host, {"T": 160, "tasks": 0, **switches}) or {}
        if "nap" not in got.get("loop", {}) or "khz" not in got.get("imu", {}):
            sys.exit("this build has no --i2c / --nap switches (they came with the build of 2026-12-23)")
        out["switches"] = switches
    ask_retry(host, {"T": 160, "tasks": 0, "rst": 1})   # the loop and task timings cover this run only
    out["build"] = (ota or {}).get("build")
    out["up_s"] = (ota or {}).get("up")
    before = ask_retry(host, {"T": 152}) or {}
    poll = ask_retry(host, {"T": 152, **SCOPE_POLLER}) if poller else before
    if poller:
        time.sleep(1.0)   # first readings in
    try:
        return _measure(host, n, gap, out, poll)
    finally:
        if poller:
            ask_retry(host, {"T": 152, **{k: before.get(k, 0) for k in ("tof", "amg", "as", "rad")}})


def _measure(host: str, n: int, gap: float, out: dict, poll) -> dict:
    out["poller"] = {k: (poll or {}).get(k) for k in ("tof", "amg", "as", "rad", "fb")}
    print(f"build {out['build']}  up {out['up_s']} s  poller {out['poller']}")
    for name, cmd in PROBES:
        times, fails, size = [], 0, 0
        for _ in range(n):
            try:
                dt, reply = ask(host, cmd)
                times.append(dt * 1000.0)
                size = max(size, len(json.dumps(reply, separators=(",", ":"))) if reply is not None else 0)
            except OSError:
                fails += 1
            time.sleep(gap)
        if not times:
            print(f"{name:14s} no reply ({fails} failed)")
            continue
        times.sort()
        row = {
            "min": round(times[0], 1), "med": round(statistics.median(times), 1),
            "p90": round(times[int(len(times) * 0.9) - 1], 1), "max": round(times[-1], 1),
            "fails": fails, "bytes": size,
        }
        out["probes"][name] = row
        print(f"{name:14s} min {row['min']:6.1f}  med {row['med']:6.1f}  p90 {row['p90']:6.1f}  "
              f"max {row['max']:7.1f} ms   {fails} failed   reply {size} B")
    diag = ask_retry(host, {"T": 160})
    if diag and diag.get("T") == 1019:
        out["diag"] = diag
        loop = diag.get("loop", {})
        print(f"board: loop {loop.get('hz')} Hz, longest pass {loop.get('max_ms')} ms, "
              f"heap {diag.get('heap')} (low {diag.get('heap_min')})")
        if "nap" in loop:
            imu, pwr = diag.get("imu", {}), diag.get("pwr", {})
            print(f"       nap {loop.get('nap')}, IMU at {imu.get('khz')} kHz"
                  f"{' (fell back on its own)' if imu.get('fell') else ''}, {imu.get('err')} IMU read errors, "
                  f"{pwr.get('ma')} mA at {pwr.get('v')} V")
        for t in diag.get("tasks", []):
            print(f"  {t[0]:8s} runs {t[1]:8d}  avg {t[2]:6d} us  max {t[3]:7d} us")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--n", type=int, default=100, help="round trips per command")
    ap.add_argument("--gap", type=float, default=0.02, help="pause between commands, s")
    ap.add_argument("--poller", action="store_true", help="sensor poller on for the run (see above)")
    ap.add_argument("--i2c", type=int, choices=(0, 1), help="IMU read at 100 kHz (0) or 400 kHz (1) from here on")
    ap.add_argument("--nap", type=int, choices=(0, 1), help="1 ms sleep per loop() pass: kept (1) or dropped (0)")
    ap.add_argument("--out", help="save the numbers as JSON")
    a = ap.parse_args()
    switches = {k: v for k, v in (("i2c", a.i2c), ("nap", a.nap)) if v is not None}
    res = run(a.host, a.n, a.gap, a.poller, switches)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
        print("saved", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
