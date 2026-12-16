"""Run the test bot:  python -m testbot run --suite all --mode sim

  python -m testbot list
  python -m testbot run --suite safety              # safety and protocol scenarios
  python -m testbot run --only 2,3,11               # chosen scenarios
  python -m testbot run --keys --control-port 8765  # console keys (s stop, p pause, r resume, a abort) and a localhost endpoint
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import scenarios  # noqa: F401  registers the scenarios
from .runner import REGISTRY, Limits, Run

ROOT = Path(__file__).resolve().parent


def select(suite: str, only: str):
    if only:
        ids = [s.strip() for s in only.split(",") if s.strip()]
        picked = [s for s in REGISTRY if s.id in ids]
        missing = set(ids) - {s.id for s in picked}
        if missing:
            raise SystemExit(f"unknown scenario(s): {', '.join(sorted(missing))}")
        return picked
    if suite == "all":
        return list(REGISTRY)
    picked = [s for s in REGISTRY if suite in s.suites]
    if not picked:
        raise SystemExit(f"unknown suite {suite!r}. Suites: all, " + ", ".join(sorted({x for s in REGISTRY for x in s.suites})))
    return picked


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="testbot", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list scenarios")
    r = sub.add_parser("run", help="run scenarios")
    r.add_argument("--mode", default="sim", choices=["sim", "bench", "floor"])
    r.add_argument("--suite", default="all")
    r.add_argument("--only", default="")
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--speed-cap", type=float, default=0.5)
    r.add_argument("--battery-floor", type=float, default=Limits.battery_floor)
    r.add_argument("--time-budget", type=float, default=Limits.time_budget_s)
    r.add_argument("--stop-on-safety-fail", action="store_true", help="abort the run when a safety check fails")
    r.add_argument("--keys", action="store_true", help="console keys: s stop, p pause, r resume, a abort, q abort and park")
    r.add_argument("--control-port", type=int, default=0, help="localhost endpoint: GET /status, POST /pause /resume /abort")
    r.add_argument("--out", default="", help="output folder (default testbot/runs/<timestamp>)")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        for s in REGISTRY:
            print(f"{s.id:>3}  {s.tier:9} {'real-time' if s.realtime else 'virtual  '} {','.join(s.suites):24} {s.title}")
        return 0

    picked = select(args.suite, args.only)
    out = Path(args.out) if args.out else ROOT / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S")
    run = Run(mode=args.mode, out=out, speed_cap=args.speed_cap, seed=args.seed, keep_going=not args.stop_on_safety_fail,
              limits=Limits(battery_floor=args.battery_floor, time_budget_s=args.time_budget))
    if args.keys:
        run.ctl.keys()
    srv = run.ctl.serve(args.control_port) if args.control_port else None
    print(f"Running {len(picked)} scenario(s) in {args.mode} mode. Output: {out}")
    try:
        results = run.run(picked)
    except KeyboardInterrupt:
        run.ctl.abort("Ctrl+C")
        results = run.results
    finally:
        if srv:
            srv.shutdown()
    for res in results:
        mark = {"pass": "ok  ", "fail": "FAIL", "error": "ERR ", "interrupted": "INT ", "skipped": "skip"}[res.status]
        print(f"  {mark} {res.id:>3} {res.title}" + (f"   [{res.note}]" if res.note else ""))
        for name, ok, detail in res.checks:
            if not ok:
                print(f"         FAILED: {name} {detail}")
    (out / "report.md").write_text(run.report(), encoding="utf-8")
    print(f"Report: {out / 'report.md'}")
    return 0 if run.ok else 1


if __name__ == "__main__":
    sys.exit(main())
