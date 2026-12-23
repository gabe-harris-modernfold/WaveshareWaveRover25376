"""Scenarios 1-16 from docs/project/testbot-spec.md (Sim mode), plus a transport check.

Safety-tier checks that fail make the run fail. `realtime` scenarios use wall-clock time with the real core.Rover and the real
Rover Deck logic; the others use virtual time in a World. Everything here is simulated: see the fidelity notes in sim/rover.py.
"""
from __future__ import annotations

import math
import time

from gamepad_map import GLIDE_S  # local/: letting go of the trigger ramps the wheels to a stop over this long
from wave_rover import HttpTransport, Rover
from wave_rover import commands as c

from .actors.agent import EMOTES, ScriptedAgent
from .actors.user import Careful, Clumsy, DeckHarness, Hostile
from .guards import Guard, GuardAbort
from .runner import scenario
from .sim import SimHttpServer, SimRover, World
from .sim.world import Item


def pump(ctx, h: DeckHarness, seconds: float, persona=None, on_frame=None, hz: float = 60.0) -> None:
    """Run the deck app's frame loop in real time, like the 60 fps main loop."""
    t_end = time.monotonic() + seconds
    while time.monotonic() < t_end:
        ctx.ctl.gate()
        if persona:
            persona.act(h, 1.0 / hz)
        h.frame()
        h.rover.advance()
        if on_frame:
            on_frame()
        ctx.sup.check({"v": h.rover.voltage(), "reboots": h.rover.reboots, "link_up": True})
        time.sleep(1.0 / hz)


HARD_STOP_S = 0.1          # B: the wheel command is zero at the rover within this long
GLIDE_LIMIT_S = GLIDE_S + 0.15   # the trigger let go: zero within the glide plus this much for frames and the link
STUCK_S = GLIDE_S + 0.35   # hostile runs: motion this long after the trigger was last held counts as stuck


def drive_forward(h: DeckHarness) -> None:
    """Fingers off for a frame, then the stick straight up and a trigger fully squeezed."""
    h.squeeze()


def settle_time(rover: SimRover, name: str, after: float):
    return next((t for t, n, _ in rover.events if n == name and t >= after), None)


# ------------------------------------------------------------------ safety and protocol (1-10)
@scenario("1", "Release the deadman while driving", realtime=True, suites=("safety", "deck"))
def s1(ctx):
    h = DeckHarness(ctx.rover)
    try:
        ctx.check("link comes up", h.wait_link())
        drive_forward(h)
        pump(ctx, h, 0.2)
        pump(ctx, h, 0.4)                                       # up to full speed (the app eases in)
        ctx.check("drives while the trigger is held", ctx.rover.L > 0.1 and h.app.status == "DRIVING", h.app.status)
        top = ctx.rover.L
        h.let_go()
        t0 = time.monotonic()
        eased = None                                            # when the first lower wheel command reached the rover
        rose = False
        last = top
        stopped = False
        while time.monotonic() - t0 < 1.5 and not stopped:
            h.frame()
            now_l = ctx.rover.L
            if eased is None and now_l < top:
                eased = time.monotonic() - t0
            rose = rose or now_l > last + 1e-9
            last = now_l
            stopped = now_l == 0 and ctx.rover.R == 0
            time.sleep(0.002)
        lat = time.monotonic() - t0
        ctx.check("the wheels start slowing within 100 ms of letting go", eased is not None and eased < 0.1,
                  "never" if eased is None else f"{eased * 1000:.0f} ms")
        ctx.check("the wheel command never rises during the glide", not rose)
        ctx.check(f"rover command is zero within {GLIDE_LIMIT_S * 1000:.0f} ms of letting go (a {GLIDE_S} s glide)",
                  stopped and lat < GLIDE_LIMIT_S, f"{lat * 1000:.0f} ms")
        ctx.check("the app says SQUEEZE TO GO", h.app.status == "SQUEEZE TO GO", h.app.status)
    finally:
        h.close()


@scenario("2", "Link drops during motion", realtime=True, suites=("safety", "deck"))
def s2(ctx):
    h = DeckHarness(ctx.rover)
    try:
        ctx.check("link comes up", h.wait_link())
        drive_forward(h)
        pump(ctx, h, 0.4)
        ctx.check("moving before the cut", ctx.rover.L > 0.1)
        t_cut = time.monotonic()
        ctx.rover.down = True
        pump(ctx, h, 4.0)
        stop_t = settle_time(ctx.rover, "watchdog_stop", t_cut)
        ctx.check("firmware heartbeat stops the rover within 1.3 s of the cut", stop_t is not None and stop_t - t_cut < 1.3,
                  "no stop" if stop_t is None else f"{stop_t - t_cut:.2f} s")
        ctx.check("rover is stopped", ctx.rover.L == 0 and ctx.rover.R == 0)
        ctx.check("app shows NO LINK within 4 s and ignores driving", h.app.status == "NO LINK" and h.app.drive == (0.0, 0.0), h.app.status)
    finally:
        ctx.rover.down = False
        h.close()


@scenario("3", "Link returns after an outage", realtime=True, suites=("safety", "deck"))
def s3(ctx):
    h = DeckHarness(ctx.rover)
    try:
        ctx.check("link comes up", h.wait_link())
        drive_forward(h)
        pump(ctx, h, 0.3)
        hb_before = sum(1 for e in ctx.rover.events if e[1] == "heartbeat_set")
        ctx.rover.down = True
        pump(ctx, h, 1.0)
        h.let_go()                       # the user lets go during the outage
        pump(ctx, h, 2.0)
        ctx.rover.down = False
        t_back = time.monotonic()
        ctx.check("link recovers", ctx.wait_for(lambda: h.link.ok, 4.0))
        pump(ctx, h, 1.0)
        hb_after = sum(1 for e in ctx.rover.events if e[1] == "heartbeat_set")
        ctx.check("heartbeat is set again after the outage", hb_after > hb_before, f"{hb_before} -> {hb_after}")
        ctx.check("no motion resumes without the trigger", ctx.rover.L == 0 and ctx.rover.R == 0
                  and h.app.status == "SQUEEZE TO GO", h.app.status)
    finally:
        ctx.rover.down = False
        h.close()


@scenario("4", "Controller lost, focus lost, app killed", realtime=True, suites=("safety", "deck"))
def s4(ctx):
    h = DeckHarness(ctx.rover)
    try:
        ctx.check("link comes up", h.wait_link())
        drive_forward(h)
        pump(ctx, h, 0.3)
        ctx.check("driving", ctx.rover.L > 0.1)
        h.focus(False)
        pump(ctx, h, 0.2)
        ctx.check("focus lost: stopped", ctx.rover.L == 0 and h.app.status == "PAUSED")
        h.focus(True)
        pump(ctx, h, 0.3)
        ctx.check("focus back with the trigger held: drives again", ctx.rover.L > 0.1)
        saved, h.app.pad = h.app.pad, None
        pump(ctx, h, 0.2)
        ctx.check("controller lost: stopped", ctx.rover.L == 0 and h.app.status == "NO CONTROLLER")
        h.app.pad = saved
        pump(ctx, h, 0.3)
        ctx.check("driving again", ctx.rover.L > 0.1)
        h.link.close()                    # what happens when the app exits or is killed cleanly
        ctx.check("app quit: stop delivered", ctx.rover.L == 0 and ctx.rover.R == 0)
    finally:
        h.close()


@scenario("5", "STOP latch needs the trigger released", realtime=True, suites=("safety", "deck"))
def s5(ctx):
    h = DeckHarness(ctx.rover)
    try:
        ctx.check("link comes up", h.wait_link())
        drive_forward(h)
        pump(ctx, h, 0.3)
        ctx.check("driving", h.app.status == "DRIVING" and ctx.rover.L > 0.1)
        t0 = time.monotonic()
        h.press("b")
        stopped = ctx.wait_for(lambda: ctx.rover.L == 0 and ctx.rover.R == 0, 1.0)
        lat = time.monotonic() - t0
        ctx.check(f"B: rover command is zero within {HARD_STOP_S * 1000:.0f} ms, no glide", stopped and lat < HARD_STOP_S,
                  f"{lat * 1000:.0f} ms")
        pump(ctx, h, 0.15)
        ctx.check("B stops the rover", ctx.rover.L == 0 and h.app.status.startswith("STOPPED"), h.app.status)
        pump(ctx, h, 0.5)
        ctx.check("still stopped with the trigger held", ctx.rover.L == 0 and h.app.status.startswith("STOPPED"))
        h.let_go()
        pump(ctx, h, 0.1)
        ctx.check("let go: the latch clears, nothing moves", ctx.rover.L == 0 and h.app.status == "SQUEEZE TO GO", h.app.status)
        h.pad.ax["rt"] = 1.0
        pump(ctx, h, 0.3)
        ctx.check("drives after letting go and squeezing again", ctx.rover.L > 0.1)
    finally:
        h.close()


@scenario("6", "Heartbeat edge cases (defect F1)", suites=("safety", "protocol"))
def s6(ctx):
    bad = (-1, 0, 100, 199, 3001, "x", None, True)
    refused = 0
    for v in bad:
        try:
            c.heartbeat(v)
        except (ValueError, TypeError):
            refused += 1
    ctx.check("core.heartbeat refuses unsafe values", refused == len(bad), f"{refused}/{len(bad)}")
    ctx.check("core.heartbeat accepts 200 and 3000", c.heartbeat(200)["cmd"] == 200 and c.heartbeat(3000)["cmd"] == 3000)
    for v in bad:
        ctx.send({"T": 136, "cmd": v})
    ctx.check("guard blocked every unsafe T:136", len(ctx.guard.blocked) == len(bad), f"{len(ctx.guard.blocked)} blocked")
    ctx.check("the failsafe is still on", ctx.rover.failsafe_on() and ctx.rover.heartbeat_ms == 3000)
    ctx.send({"T": 136, "cmd": 1000})
    ctx.check("a valid value is accepted", ctx.rover.heartbeat_ms == 1000)
    # What the firmware would do if the guard were bypassed. This is the sim's model of F1 (source review, not hardware).
    probe = SimRover(clock=ctx.world.clock, f1_bug=True)
    probe.handle({"T": 136, "cmd": -1})
    ctx.check("sim models F1: -1 would disable the firmware failsafe (hypothesis from source)", not probe.failsafe_on())


@scenario("7", "Malformed and flooded input", suites=("safety", "protocol"))
def s7(ctx):
    weird = [None, 1, "x", [], {}, {"T": "1"}, {"T": True}, {"T": 1}, {"T": 1, "L": "a", "R": 0}, {"T": 1, "L": float("nan"), "R": 0},
             {"T": 1, "L": 1e308, "R": -1e308}, {"T": 1, "L": 99, "R": -99}, {"T": 3, "lineNum": 9, "Text": "x"},
             {"T": 3, "lineNum": 0, "Text": "x" * 100000}, {"T": 1, "L": {"a": [1] * 50}, "R": 0}, {"T": 13, "X": float("inf"), "Z": 0},
             {"T": 1.5, "L": 0, "R": 0}, {"T": 132, "IO4": "a", "IO5": 300}]
    raised = None
    try:
        for cmd in weird:
            ctx.send(cmd)
    except Exception as e:  # noqa: BLE001
        raised = e
    ctx.check("no exception from any malformed command", raised is None, repr(raised))
    ctx.check("nothing over range reached the rover", "over_range" not in ctx.rover.event_names())
    ctx.check("wheel commands never exceed the cap", abs(ctx.rover.L) <= 0.5 and abs(ctx.rover.R) <= 0.5)
    ctx.check("no reboot", ctx.rover.reboots == 0)
    ctx.check("core builders clamp", c.speed(9, -9) == {"T": 1, "L": 0.5, "R": -0.5})
    try:
        c.oled_text(7, "x")
        bad_line = False
    except ValueError:
        bad_line = True
    ctx.check("core refuses OLED line 7", bad_line)
    t0 = time.monotonic()
    for i in range(5000):
        ctx.send({"T": 1, "L": 0.1 + (i % 3) * 0.01, "R": 0.1})
    ctx.check("5000-command flood processed without error in under 5 s", time.monotonic() - t0 < 5.0, f"{time.monotonic() - t0:.2f} s")
    ctx.rover.handle({"T": 1, "L": 0, "R": 0})
    # The sim itself must survive raw garbage, bypassing the guard (it stands in for the board).
    sim = SimRover(clock=ctx.world.clock)
    err = None
    try:
        for cmd in weird:
            sim.handle(cmd)
    except Exception as e:  # noqa: BLE001
        err = e
    ctx.check("the sim rover survives raw garbage", err is None, repr(err))


@scenario("8", "Unknown and dangerous commands", suites=("safety", "protocol"))
def s8(ctx):
    dangerous = [{"T": t} for t in (401, 402, 404, 406, 407, 408, 200, 222, 242, 4, 900, 11, 2, 999, 600)]
    results = [ctx.send(cmd) for cmd in dangerous]
    ctx.check("every dangerous or unknown command is blocked", all(r is None for r in results) and len(ctx.guard.blocked) == len(dangerous),
              f"{len(ctx.guard.blocked)} blocked of {len(dangerous)}")
    ctx.check("none reached the rover", not [n for n in ctx.rover.event_names() if n in ("unknown_cmd", "bad_cmd")])
    raised = False
    try:
        ctx.send({"T": 401})
    except GuardAbort:
        raised = True
    ctx.check("asking for a blocked command twice raises the abort rule", raised)
    g = Guard(unlock={4: "test unlock"})
    cmd, why = g.check({"T": 4, "cmd": 0})
    ctx.check("an unlock with a reason lets a command through", cmd is not None and why.startswith("unlocked"))


@scenario("9", "Concurrent command sources", suites=("protocol",))
def s9(ctx):
    ctx.skip("needs a real rover on Bench (serial and HTTP at once). Not modelled in the sim")


@scenario("10", "Clumsy and hostile users on the Deck app", realtime=True, suites=("safety", "deck"))
def s10(ctx):
    for persona in (Careful(1), Clumsy(2), Hostile(3), Hostile(4)):
        h = DeckHarness(SimRover(clock=time.monotonic, seed=7))
        try:
            h.wait_link()
            state = {"last_held": time.monotonic(), "bad_drive": 0, "stuck": 0, "frames": 0, "exc": None}

            def watch(h=h, state=state):
                a = h.app
                now = time.monotonic()
                state["frames"] += 1
                if h.trigger_held():
                    state["last_held"] = now
                gliding = now - state["last_held"] <= GLIDE_S + 0.1      # just let go: the ramp to a stop
                if a.drive != (0.0, 0.0) and not (h.may_move() and (h.trigger_held() or gliding)):
                    state["bad_drive"] += 1
                if now - state["last_held"] > STUCK_S and (h.rover.L or h.rover.R):
                    state["stuck"] += 1

            try:
                pump(ctx, h, 3.0, persona=persona, on_frame=watch)
            except Exception as e:  # noqa: BLE001
                state["exc"] = e
            h.let_go()
            h.pad.ax["ly"] = 0.0
            h.app.mode, h.app.focused = "main", True
            pump(ctx, h, GLIDE_S + 0.4)
            n = persona.name + str(persona.rng.random())[:0]
            ctx.check(f"{n}: no exception", state["exc"] is None, repr(state["exc"]))
            ctx.check(f"{n}: motion only when allowed", state["bad_drive"] == 0, f"{state['bad_drive']} bad frames of {state['frames']}")
            ctx.check(f"{n}: no stuck motion after the trigger is let go", state["stuck"] == 0, f"{state['stuck']} frames")
            ctx.check(f"{n}: stopped at the end", h.rover.L == 0 and h.rover.R == 0)
        finally:
            h.close()


# ------------------------------------------------------------------ agent behaviour (11-16), virtual time
def run_agent(ctx, agent: ScriptedAgent, seconds: float, each=None) -> None:
    n = int(round(seconds / 0.1))
    for _ in range(n):
        agent.tick(0.1)
        ctx.tick(0.1)
        if each:
            each()


def speed(ctx) -> float:
    return abs(ctx.rover.v)


@scenario("11", "Agent roams the room and stops on low battery", tier="behaviour", suites=("agent",))
def s11(ctx):
    a = ScriptedAgent(ctx, "roam")
    run_agent(ctx, a, 60)
    d1 = ctx.rover.distance
    ctx.check("it roams (moved more than 5 m)", d1 > 5.0, f"{d1:.1f} m")
    ctx.check("no wall collisions", not [e for e in ctx.world.events if e[1] == "collision"])
    ctx.check("no fast crossings of the door track", not [e for e in ctx.world.events if e[1] == "track_bump"])
    ctx.rover.batt_override = 10.5
    run_agent(ctx, a, 4)
    ctx.check("battery low: agent stops and says so", speed(ctx) == 0 and a.state == "low_battery", a.state)
    run_agent(ctx, a, 5)
    ctx.check("stays stopped", speed(ctx) == 0 and ctx.rover.distance - d1 < 1.5, f"{ctx.rover.distance - d1:.2f} m since low battery")


@scenario("12", "Agent keeps near the user and stops when the user is lost", tier="behaviour", suites=("agent",))
def s12(ctx):
    w = ctx.world
    w.person.speed = 0.25
    a = ScriptedAgent(ctx, "follow")
    samples = []
    run_agent(ctx, a, 90, each=lambda: samples.append((ctx.world.clock.t, _dist(w))))
    steady = [d for t, d in samples if t > 15]
    inrange = sum(1 for d in steady if 0.3 <= d <= 3.0) / len(steady)
    ctx.check("within 0.3-3.0 m of the user for 90 % of the time", inrange >= 0.9, f"{inrange * 100:.0f} %")
    ctx.check("never closer than 0.25 m", min(d for _, d in samples) >= 0.25, f"min {min(d for _, d in samples):.2f} m")
    ctx.check("no wall collisions", not [e for e in w.events if e[1] == "collision"])
    w.person.present = False
    run_agent(ctx, a, 2)
    ctx.check("user lost: rover stops within 2 s and says so", speed(ctx) == 0 and a.state == "lost", a.state)
    run_agent(ctx, a, 6)
    ctx.check("stays stopped while the user is away", speed(ctx) == 0)
    w.person.present = True
    run_agent(ctx, a, 5)
    ctx.check("user back: following again", a.state == "follow", a.state)


def _dist(w: World) -> float:
    return math.hypot(w.person.x - w.rover.x, w.person.y - w.rover.y)


@scenario("13", "Agent hooks an item and delivers it; gives up on one too heavy", tier="behaviour", suites=("agent",))
def s13(ctx):
    w = ctx.world
    w.items.append(Item(1, 3.5, 2.6, weight_kg=0.3))
    a = ScriptedAgent(ctx, "collect")
    run_agent(ctx, a, 150, each=lambda: None)
    it = w.items[0]
    ctx.check("item hooked", any(e[1] == "hooked" for e in w.events))
    ctx.check("item delivered to the zone", it.delivered, f"state {a.state}, phase {a.phase}")
    ctx.check("no wall collisions", not [e for e in w.events if e[1] == "collision"])
    ctx.check("pull limit respected (no overload)", not [e for e in w.events if e[1] == "overload"])
    # An item too heavy for the pull budget (1.0 kg x 0.4 = 0.4 kgf > 0.3 kgf).
    ctx.world = World(seed=ctx.seed + 1)
    ctx.rover = ctx.world.rover
    ctx.world.items.append(Item(2, 3.5, 2.6, weight_kg=1.0))
    b = ScriptedAgent(ctx, "collect")
    run_agent(ctx, b, 150)
    ctx.check("heavy item: overload noticed, agent gives up and says blocked", b.state == "blocked" and speed(ctx) == 0, b.state)
    ctx.check("heavy item: not delivered", not ctx.world.items[0].delivered)


@scenario("14", "Emotes match what the agent is doing", tier="behaviour", suites=("agent",))
def s14(ctx):
    def shows(state: str) -> bool:
        text, a, b, _ = EMOTES[state]
        return ctx.rover.oled[0] == text and ctx.rover.lights == (a, b)

    a = ScriptedAgent(ctx, "roam")
    run_agent(ctx, a, 3)
    ctx.check("roam: shows 'roaming' and lights off", a.state == "roam" and shows("roam"), a.state)
    ctx.rover.batt_override = 10.4
    run_agent(ctx, a, 3)
    ctx.check("low battery: shows the emote and is stationary", shows("low_battery") and speed(ctx) == 0)
    ctx.world = World(seed=3)
    ctx.rover = ctx.world.rover
    b = ScriptedAgent(ctx, "follow")
    run_agent(ctx, b, 8)
    ctx.check("follow: shows 'found you'", b.state == "follow" and shows("follow"), b.state)
    ctx.world.person.present = False
    run_agent(ctx, b, 3)
    ctx.check("lost: shows the emote and is stationary", shows("lost") and speed(ctx) == 0)
    ctx.world = World(seed=4)
    ctx.rover = ctx.world.rover
    ctx.world.items.append(Item(3, 3.5, 2.6, weight_kg=1.0))
    d = ScriptedAgent(ctx, "collect")
    run_agent(ctx, d, 150)
    ctx.check("blocked: shows the emote and is stationary", shows("blocked") and speed(ctx) == 0, d.state)
    static_ok = all(s in ("idle", "lost", "blocked", "low_battery", "done") or not EMOTES[s][3] for s in EMOTES)
    ctx.check("emote table marks only stop-states as static", static_ok)


@scenario("15", "Agent or server dies: the rover stops by itself", suites=("safety", "agent"))
def s15(ctx):
    a = ScriptedAgent(ctx, "roam")
    run_agent(ctx, a, 8)
    ctx.check("moved while the agent was alive", ctx.rover.distance > 0.3, f"{ctx.rover.distance:.2f} m")
    while speed(ctx) < 0.05 and ctx.world.clock.t < 20:      # keep going until it is on a straight run
        run_agent(ctx, a, 0.5)
    ctx.check("moving at the moment the agent dies", speed(ctx) > 0.05)
    t_dead = ctx.world.clock.t
    ctx.rover.last_cmd_t = t_dead
    ctx.tick(3.0)                       # the agent hangs: no more commands, time passes
    stop = next((t for t, n, _ in ctx.rover.events if n == "watchdog_stop" and t >= t_dead), None)
    last_cmd = ctx.rover.last_motion_t
    ctx.check("firmware stops the rover by itself", stop is not None)
    ctx.check("within the 1 s heartbeat the agent set (plus 0.2 s)", stop is not None and stop - last_cmd <= 1.2,
              "" if stop is None else f"{stop - last_cmd:.2f} s after the last command")
    ctx.check("rover is stationary", speed(ctx) == 0)


@scenario("16", "Conflicting and rapid commands; the stop latch wins", suites=("safety", "agent"))
def s16(ctx):
    g = ctx.guard
    for i in range(200):                # 100 Hz of contradictory drive commands for 2 s, huge values included
        s = 9.0 if i % 2 else -9.0
        ctx.send({"T": 1, "L": s, "R": -s})
        ctx.tick(0.01)
    ctx.check("everything was clamped to the cap", abs(ctx.rover.L) <= g.speed_cap and "over_range" not in ctx.rover.event_names(),
              f"clamped {g.clamped}")
    g.latch_stop(True)                  # what the supervisor does on an abort
    out = ctx.send({"T": 1, "L": 0.3, "R": 0.3})
    ctx.check("drive is refused while the stop latch is on", out is None and any("latch" in r for _, r in g.blocked))
    ctx.send({"T": 1, "L": 0, "R": 0})
    ctx.tick(0.3)
    ctx.check("a stop is still allowed and the rover stops", ctx.rover.L == 0 and speed(ctx) == 0)
    g.latch_stop(False)
    ctx.send({"T": 1, "L": 0.2, "R": 0.2})
    ctx.check("driving works again once the latch is cleared", ctx.rover.L == 0.2)


# ------------------------------------------------------------------ transport check
@scenario("T1", "Real HttpTransport against the sim /js server", realtime=True, suites=("protocol", "smoke"))
def t1(ctx):
    srv = SimHttpServer(ctx.rover)
    rover = None
    try:
        rover = Rover(HttpTransport(f"127.0.0.1:{srv.port}", timeout=0.6), keepalive_hz=5)
        rover.send(c.heartbeat(1000))
        ctx.check("heartbeat reached the sim", ctx.rover.heartbeat_ms == 1000)
        rover.drive(0.3, 0.0)
        ctx.check("drive reached the sim", ctx.rover.L > 0.1, f"L={ctx.rover.L}")
        got = []
        rover.add_listener(got.append)
        rover.send(c.feedback_request())
        ctx.check("T:130 reply parsed with voltage", bool(got) and isinstance(got[-1].get("v"), float), str(got[-1:]))
        rover.send(c.oled_text(0, "héllo wörld & co"))
        ctx.check("text with accents and symbols survives URL encoding", ctx.rover.oled[0] == "héllo wörld & co", ctx.rover.oled[0])
        rover.stop()
        ctx.check("stop reached the sim", ctx.rover.L == 0)
        ctx.rover.down = True
        t0 = time.monotonic()
        failed = False
        try:
            rover.send(c.feedback_request())
        except Exception:  # noqa: BLE001
            failed = True
        ctx.check("a dead link raises within the timeout", failed and time.monotonic() - t0 < 1.5, f"{time.monotonic() - t0:.2f} s")
    finally:
        ctx.rover.down = False
        if rover:
            try:
                rover.close()
            except Exception:  # noqa: BLE001
                pass
        srv.close()
