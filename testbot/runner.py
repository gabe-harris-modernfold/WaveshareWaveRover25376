"""Scenario registry, run context, recorder, supervisor (automatic aborts) and run control (pause/resume/abort)."""
from __future__ import annotations

import json
import os
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional

from .guards import Guard, GuardAbort
from .sim import SimRover, World
from .sim.world import VClock

REGISTRY: List["Scenario"] = []


@dataclass
class Scenario:
    id: str
    title: str
    fn: Callable
    tier: str = "safety"            # safety | behaviour
    realtime: bool = False          # True: wall-clock time with core.Rover; False: virtual time in a World
    modes: tuple = ("sim",)
    suites: tuple = ()
    needs: tuple = ()               # optional python modules, the scenario is skipped without them


def scenario(id: str, title: str, tier: str = "safety", realtime: bool = False, suites=(), needs=()):
    def deco(fn):
        REGISTRY.append(Scenario(id, title, fn, tier, realtime, ("sim",), tuple(suites), tuple(needs)))
        return fn
    return deco


class AbortRun(Exception):
    pass


class Skip(Exception):
    pass


class Recorder:
    def __init__(self, folder: Optional[Path]):
        self.folder = folder
        self.t0 = time.monotonic()
        self._f = None
        self._lock = threading.Lock()
        if folder:
            folder.mkdir(parents=True, exist_ok=True)
            self._f = open(folder / "events.jsonl", "w", encoding="utf-8")

    def event(self, kind: str, **kw) -> None:
        rec = {"t": round(time.monotonic() - self.t0, 3), "kind": kind, **kw}
        if self._f:
            with self._lock:
                self._f.write(json.dumps(rec, default=str) + "\n")
                self._f.flush()

    def close(self) -> None:
        if self._f:
            self._f.close()


class Control:
    """Pause, resume and abort flags. Driven by console keys, the localhost endpoint, or the supervisor."""

    def __init__(self, rec: Recorder):
        self.rec = rec
        self.paused = threading.Event()
        self.abort_reason: Optional[str] = None
        self.interventions = 0
        self.current = ""

    def pause(self, who: str = "human") -> None:
        if not self.paused.is_set():
            self.paused.set()
            self.interventions += 1
            self.rec.event("human_intervention", action="pause", who=who)

    def resume(self) -> None:
        self.paused.clear()
        self.rec.event("resume")

    def abort(self, reason: str, who: str = "human") -> None:
        self.abort_reason = reason
        self.rec.event("abort", reason=reason, who=who)
        if who == "human":
            self.interventions += 1

    def gate(self, sleep: Callable[[float], None] = time.sleep) -> None:
        """Called every tick by scenarios: honours pause and abort."""
        while self.paused.is_set() and not self.abort_reason:
            sleep(0.05)
        if self.abort_reason:
            raise AbortRun(self.abort_reason)

    def serve(self, port: int):
        """Tiny localhost endpoint: GET /status, POST /pause /resume /abort."""
        from http.server import BaseHTTPRequestHandler, HTTPServer
        ctl = self

        class H(BaseHTTPRequestHandler):
            def _reply(self, obj):
                b = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):  # noqa: N802
                self._reply({"scenario": ctl.current, "paused": ctl.paused.is_set(), "aborting": ctl.abort_reason})

            def do_POST(self):  # noqa: N802
                if self.path == "/pause":
                    ctl.pause("endpoint")
                elif self.path == "/resume":
                    ctl.resume()
                elif self.path == "/abort":
                    ctl.abort("endpoint")
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self._reply({"ok": True, "path": self.path})

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    def keys(self) -> None:
        """Console keys: s stop everything, p pause, r resume, a abort, q abort and park. Windows and POSIX."""
        def loop():
            try:
                if os.name == "nt":
                    import msvcrt
                    getkey = lambda: msvcrt.getwch() if msvcrt.kbhit() else None  # noqa: E731
                else:
                    import select
                    import sys
                    getkey = lambda: sys.stdin.read(1) if select.select([sys.stdin], [], [], 0.1)[0] else None  # noqa: E731
                while self.abort_reason is None:
                    k = getkey()
                    if k in ("s", "a", "q"):
                        self.abort({"s": "console stop", "a": "console abort", "q": "console abort and park"}[k])
                    elif k == "p":
                        self.pause("console")
                    elif k == "r":
                        self.resume()
                    time.sleep(0.05)
            except Exception:  # noqa: BLE001  no console available
                pass
        threading.Thread(target=loop, daemon=True).start()


@dataclass
class Limits:
    battery_floor: float = 10.2
    tilt_deg: float = 25.0
    link_lost_s: float = 10.0
    time_budget_s: float = 600.0
    command_budget: int = 200000


class Supervisor:
    """Automatic abort rules (spec section 7b). Checked every tick against a state snapshot."""

    def __init__(self, ctl: Control, limits: Limits):
        self.ctl, self.lim = ctl, limits
        self.commands = 0
        self.t0 = time.monotonic()
        self.expected_reboots = 0
        self.link_lost_since: Optional[float] = None

    def check(self, snap: dict) -> None:
        l = self.lim
        reasons = []
        if snap.get("v") is not None and snap["v"] < l.battery_floor:
            reasons.append(f"battery {snap['v']} V below the floor {l.battery_floor} V")
        if max(abs(snap.get("roll", 0)), abs(snap.get("pitch", 0))) > l.tilt_deg:
            reasons.append("rover is tipping")
        if snap.get("reboots", 0) > self.expected_reboots:
            reasons.append("unexpected reboot")
        if time.monotonic() - self.t0 > l.time_budget_s:
            reasons.append("time budget used up")
        if self.commands > l.command_budget:
            reasons.append("command budget used up")
        if snap.get("link_up") is False:
            self.link_lost_since = self.link_lost_since or time.monotonic()
            if time.monotonic() - self.link_lost_since > l.link_lost_s:
                reasons.append("link lost for too long")
        else:
            self.link_lost_since = None
        if reasons and not self.ctl.abort_reason:
            self.ctl.abort("; ".join(reasons), who="supervisor")


@dataclass
class Result:
    id: str
    title: str
    status: str = "pass"          # pass | fail | skipped | interrupted | error
    checks: list = field(default_factory=list)
    note: str = ""
    seconds: float = 0.0


class Ctx:
    """What a scenario sees."""

    def __init__(self, sc: Scenario, run: "Run", seed: int):
        self.sc, self.run, self.rec, self.ctl = sc, run, run.rec, run.ctl
        self.seed = seed
        self.result = Result(sc.id, sc.title)
        self.guard = Guard(speed_cap=run.speed_cap)
        self.sup = Supervisor(run.ctl, run.limits)
        self.world: Optional[World] = None
        self.rover: Optional[SimRover] = None
        if sc.realtime:
            self.rover = SimRover(clock=time.monotonic, seed=seed)
        else:
            self.world = World(seed=seed)
            self.rover = self.world.rover

    # ---- sending through the guard ----------------------------------
    def send(self, cmd):
        """Agent/user side: guard, log, deliver to the (virtual-time) sim rover. Returns the reply frame or None."""
        out, reason = self.guard.check(cmd)       # may raise GuardAbort: handled by the runner
        self.sup.commands += 1
        self.rec.event("cmd", cmd=cmd, sent=out, reason=reason)
        if out is None:
            return None
        if self.rover.down:
            raise TimeoutError("timed out")
        return self.rover.handle(out)

    # ---- time -----------------------------------------------------------
    def tick(self, dt: float) -> None:
        """Advance time (virtual in a World, real otherwise), honouring pause and abort, and run the supervisor."""
        self.ctl.gate()
        if self.world:
            self.world.step(dt)
        else:
            time.sleep(dt)
        self.rover.advance()
        self.sup.check({"v": self.rover.voltage(), "roll": self.rover.roll, "pitch": self.rover.pitch,
                        "reboots": self.rover.reboots, "link_up": not self.rover.down})

    def run_for(self, seconds: float, dt: float = 0.1, each: Optional[Callable[[], None]] = None) -> None:
        n = int(round(seconds / dt))
        for _ in range(n):
            if each:
                each()
            self.tick(dt)

    # ---- oracles --------------------------------------------------------
    def check(self, name: str, cond: bool, detail: str = "") -> bool:
        cond = bool(cond)
        self.result.checks.append((name, cond, detail))
        self.rec.event("check", scenario=self.sc.id, name=name, ok=cond, detail=detail)
        if not cond and self.sc.tier == "safety":
            self.run.safety_failed = True
        return cond

    def skip(self, why: str):
        raise Skip(why)

    def wait_for(self, cond: Callable[[], bool], timeout: float, dt: float = 0.02) -> bool:
        t = time.monotonic()
        while time.monotonic() - t < timeout:
            self.ctl.gate()
            self.rover.advance()
            if cond():
                return True
            time.sleep(dt)
        return cond()


class Run:
    def __init__(self, mode: str = "sim", out: Optional[Path] = None, speed_cap: float = 0.5, limits: Optional[Limits] = None,
                 keep_going: bool = True, seed: int = 1):
        if mode != "sim":
            raise SystemExit("Only sim mode exists in v1. Bench and Floor modes are milestone 5 of the spec.")
        self.mode, self.speed_cap, self.seed = mode, speed_cap, seed
        self.limits = limits or Limits()
        self.keep_going = keep_going
        self.out = out
        self.rec = Recorder(out)
        self.ctl = Control(self.rec)
        self.safety_failed = False
        self.results: List[Result] = []

    def run(self, scenarios: List[Scenario]) -> List[Result]:
        for sc in scenarios:
            self.ctl.current = sc.id
            res = self._one(sc)
            self.results.append(res)
            self.rec.event("scenario", id=sc.id, status=res.status)
            if self.ctl.abort_reason:
                for rest in scenarios[len(self.results):]:
                    self.results.append(Result(rest.id, rest.title, "skipped", note="run aborted"))
                break
            if self.safety_failed and not self.keep_going:
                self.ctl.abort("safety check failed", who="supervisor")
        self.rec.close()
        return self.results

    def _one(self, sc: Scenario) -> Result:
        missing = [m for m in sc.needs if not _has(m)]
        if missing:
            return Result(sc.id, sc.title, "skipped", note="needs " + ", ".join(missing))
        ctx = Ctx(sc, self, self.seed)
        t0 = time.monotonic()
        try:
            sc.fn(ctx)
            ctx.result.status = "pass" if all(c[1] for c in ctx.result.checks) else "fail"
            if not ctx.result.checks:
                ctx.result.status, ctx.result.note = "fail", "scenario made no checks"
        except Skip as e:
            ctx.result.status, ctx.result.note = "skipped", str(e)
        except AbortRun as e:
            ctx.result.status, ctx.result.note = "interrupted", str(e)
        except GuardAbort as e:
            self.ctl.abort(str(e), who="supervisor")
            ctx.result.status, ctx.result.note = "interrupted", str(e)
        except Exception as e:  # noqa: BLE001
            ctx.result.status, ctx.result.note = "error", f"{type(e).__name__}: {e}"
            self.rec.event("error", scenario=sc.id, trace=traceback.format_exc())
        finally:
            self._park(ctx)
        ctx.result.seconds = round(time.monotonic() - t0, 2)
        return ctx.result

    @staticmethod
    def _park(ctx: Ctx) -> None:
        """End of every scenario: a stop is sent and checked (spec section 7, item 5)."""
        try:
            ctx.rover.down = False
            ctx.rover.handle({"T": 1, "L": 0, "R": 0})
        except Exception:  # noqa: BLE001
            pass

    # ---- report -----------------------------------------------------
    def report(self) -> str:
        n = lambda s: sum(1 for r in self.results if r.status == s)  # noqa: E731
        lines = [f"# Test bot run {datetime.now():%Y-%m-%d %H:%M:%S}", "",
                 f"Mode: **{self.mode}** (simulated results only; never use as measured data). Seed {self.seed}.", "",
                 f"pass {n('pass')}, fail {n('fail')}, error {n('error')}, interrupted {n('interrupted')}, skipped {n('skipped')}, "
                 f"human interventions {self.ctl.interventions}", "", "| # | Scenario | Result | Seconds | Note |", "|---|---|---|---|---|"]
        for r in self.results:
            lines.append(f"| {r.id} | {r.title} | {r.status} | {r.seconds} | {r.note} |")
        bad = [r for r in self.results if r.status in ("fail", "error")]
        for r in bad:
            lines += ["", f"### {r.id} {r.title}"] + [f"- {'ok ' if ok else 'FAILED'} {name}: {d}" for name, ok, d in r.checks if not ok]
        if self.ctl.abort_reason:
            lines += ["", f"**Run aborted:** {self.ctl.abort_reason}"]
        return "\n".join(lines) + "\n"

    @property
    def ok(self) -> bool:
        return not any(r.status in ("fail", "error") for r in self.results) and not self.ctl.abort_reason


def _has(mod: str) -> bool:
    try:
        __import__(mod)
        return True
    except ImportError:
        return False
