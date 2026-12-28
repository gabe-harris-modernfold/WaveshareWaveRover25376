"""One scan spin from the PC, then its point cloud. **This tool moves the rover**: one slow turn on the spot.

  python local/tof_spin.py --spin                    one turn counter-clockwise (365 deg at 40 deg/s), then the cloud
  python local/tof_spin.py --spin --dps -40          clockwise
  python local/tof_spin.py --spin --ms 100           read the ToF every 100 ms for the spin (put back afterwards)

It does what the Deck's scan spin does (SCOPE page, hold A): the turn rate is held on the gyro with the Deck's own
loop (`gamepad_map.SpinLoop`), each wheel command carries `"fb":126` so the answer is the gyro reading. Without
`--spin` it only says what it would do. `local/tof_cloud.py` stays reads-only; this is the one cloud tool that drives.

It stops the wheels, and says why, when: the turn is complete; the time is up; the gyro says the rover does not turn
(something holds it: a cable, a chair leg); it is tipped or picked up; the rover stops answering (the firmware's own
heartbeat then stops the motors after 3 s as well); Ctrl-C.

Before: the rover on a clear floor, every cable off, standing still and level.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "core"))

import tof_cloud as cli                                  # noqa: E402
from gamepad_map import SPIN_FLOORS, SpinLoop, floor_from_hold   # noqa: E402
from wave_rover import tof_cloud as tc                   # noqa: E402

STILL_S = 2.0            # stand still this long before and after: frames to fit the frame age from
PERIOD_S = 0.04          # one wheel command (and gyro reading) this often, as the Deck's link
MAX_DPS = 60.0           # never asked to turn faster
MAX_TURN = 400.0
STALL_DPS = 8.0          # under this for STALL_S while power is on: something holds the rover
STALL_S = 1.5
START_S = 2.5            # ... not counted this long after the start (the tyres have to break loose)
TIP_DPS = 60.0           # roll or pitch rate over this: picked up or tipping
TILT_DEG = 8.0           # not started when tilted more than this
MIN_V = 10.0             # not started under this (3S pack)
STOP = {"T": 1, "L": 0, "R": 0}


def stop(host: str) -> bool:
    ok = False
    for _ in range(3):
        try:
            cli.ask(host, STOP, timeout=2.0)
            ok = True
        except OSError:
            time.sleep(0.1)
    return ok


def rest(host: str, seconds: float) -> tuple:
    """Stand still for `seconds`: the gyro's rest value and how much it moves, deg/s."""
    gz, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        r = cli.ask(host, {"T": 126}, timeout=3.0)
        if isinstance(r.get("gz"), (int, float)):
            gz.append(float(r["gz"]))
        time.sleep(0.05)
    if len(gz) < 5:
        raise SystemExit("The rover gave no gyro readings.")
    mid = sorted(gz)[len(gz) // 2]
    return mid, max(abs(g - mid) for g in gz)


def spin(host: str, dps: float, turn: float, floor: str) -> dict:
    """The turn itself. Returns what happened: how far (gyro, degrees), how long, and why it ended."""
    bias, wobble = rest(host, STILL_S)
    if wobble > 3.0:
        raise SystemExit(f"The rover is not standing still (gyro moves by {wobble:.1f} deg/s): not started.")
    loop = SpinLoop(SPIN_FLOORS[floor])
    turned, last, slow_since, why = 0.0, None, None, ""
    t0 = time.monotonic()
    limit = abs(turn) / abs(dps) * 1.6 + 4.0
    peak, n, late = 0.0, 0, 0
    gz, gz_at = 0.0, t0
    try:
        while True:
            now = time.monotonic()
            want = dps if abs(turned) < abs(turn) and not why else 0.0
            u = loop.step(want, gz, now - gz_at, now)
            if want == 0.0 and not loop.active:
                break
            try:
                r = cli.ask(host, {"T": 1, "L": round(-u, 4), "R": round(u, 4), "fb": 126}, timeout=1.0)
            except OSError as e:
                why = f"the rover stopped answering ({e})"
                break
            got = time.monotonic()
            late += got - now > 0.15
            if not isinstance(r.get("gz"), (int, float)):
                why = "no gyro reading came back with the wheel command"
                break
            new = float(r["gz"]) - bias
            if last is not None:
                turned += (gz + new) / 2.0 * min(0.2, got - last)
            gz, gz_at, last = new, got, got
            n += 1
            peak = max(peak, abs(gz))
            if not why:
                if max(abs(float(r.get("gx") or 0.0)), abs(float(r.get("gy") or 0.0))) > TIP_DPS:
                    why = "tipped or picked up"
                elif got - t0 > limit:
                    why = f"time up ({limit:.0f} s)"
                elif got - t0 > START_S and abs(gz) < STALL_DPS and abs(u) > 0.1:
                    slow_since = slow_since or got
                    if got - slow_since > STALL_S:
                        why = "the rover does not turn: something holds it"
                else:
                    slow_since = None
                if why in ("tipped or picked up", "the rover does not turn: something holds it"):
                    break                                           # no easing down: stop now
            time.sleep(max(0.0, PERIOD_S - (time.monotonic() - now)))
    except KeyboardInterrupt:
        why = "Ctrl-C"
    finally:
        stopped = stop(host)
    loop.reset()                                   # closes the settled part: one hold-power estimate, if it settled
    hold = loop.holds[-1] if loop.holds else None
    return {"turned": turned, "seconds": time.monotonic() - t0, "why": why, "stopped": stopped, "bias": bias,
            "peak": peak, "commands": n, "late": late, "floor": floor, "asked": dps, "hold": hold,
            "floor_seen": floor_from_hold(hold) if hold is not None else None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--spin", action="store_true", help="really turn the rover (without it: only say what would happen)")
    ap.add_argument("--host")
    ap.add_argument("--dps", type=float, default=40.0, help="turn rate, + = counter-clockwise (default 40, as the Deck)")
    ap.add_argument("--turn", type=float, default=365.0, help="how far, degrees")
    ap.add_argument("--floor", choices=sorted(SPIN_FLOORS), default="carpet",
                    help="whose spin gains. With laminate's on carpet the rover sticks and slips for seconds "
                         "(2026-12-28); the line it prints after a spin says which floor the power it took points to")
    ap.add_argument("--ms", type=int, default=0, help="read the ToF this often for the spin, ms (0: as it is)")
    ap.add_argument("--note", default="")
    ap.add_argument("--still", action="store_true")
    ap.add_argument("--which", type=int)
    ap.add_argument("--lag", type=float)
    ap.add_argument("--no-fit", action="store_true")
    a = ap.parse_args()
    if not 5.0 <= abs(a.dps) <= MAX_DPS or not 20.0 <= abs(a.turn) <= MAX_TURN:
        raise SystemExit(f"--dps must be 5 to {MAX_DPS:.0f} either way, --turn 20 to {MAX_TURN:.0f}.")
    host = a.host or cli.default_host()
    mount = tc.ToFMount.load(cli.MOUNT_FILE) if cli.MOUNT_FILE.exists() else tc.ToFMount()
    s = cli.ask(host, {"T": 130})
    way = "counter-clockwise" if a.dps > 0 else "clockwise"
    print(f"  {host}: {s.get('v', 0):.2f} V, roll {s.get('r', 0):+.1f}, pitch {s.get('p', 0):+.1f} deg. "
          f"One turn of {abs(a.turn):.0f} deg {way} at {abs(a.dps):.0f} deg/s, about "
          f"{abs(a.turn) / abs(a.dps) + 2 * STILL_S + 1:.0f} s.", flush=True)
    if not a.spin:
        print("  Not started: add --spin to turn the rover (clear floor, every cable off).")
        return 0
    if max(abs(s.get("r", 0.0)), abs(s.get("p", 0.0))) > TILT_DEG:
        raise SystemExit("The rover is not level: not started.")
    if s.get("v", 0.0) < MIN_V:
        raise SystemExit(f"The battery is under {MIN_V} V: not started.")
    with cli.Reading(host):
        before = None
        if a.ms:
            before = cli.ask(host, {"T": 152}).get("tof")
            cli.ask(host, {"T": 152, "tof": a.ms})
        try:
            got = spin(host, a.dps, a.turn, a.floor)
            print(f"  turned {got['turned']:+.0f} deg in {got['seconds']:.1f} s (peak {got['peak']:.0f} deg/s, "
                  f"{got['commands']} commands, {got['late']} late"
                  + (f"; the power it took says {got['floor_seen']}, hold {got['hold']:.3f}" if got["hold"] else "") + ")"
                  + (f"; STOPPED EARLY: {got['why']}" if got["why"] else "")
                  + ("" if got["stopped"] else "; THE STOP WAS NOT ANSWERED"), flush=True)
            time.sleep(STILL_S)                       # frames standing still after the turn
            rec = cli.pull_rings(host)
        finally:
            if before is not None:
                cli.ask(host, {"T": 152, "tof": before})
    rec.update(host=host, recorded=dt.datetime.now().isoformat(timespec="seconds"), made_by="tof_spin.py", spin=got)
    return cli.run_spin(rec, mount, a)


if __name__ == "__main__":
    raise SystemExit(main())
