# Spec: Test bot (simulated user and AI agent)

**Status: v1 built (2026-12-16): Sim mode, sim user, scripted agent, scenarios 1 to 16 plus a transport check, run control. See [the guide](../guides/testbot.md). Bench, Floor, the LLM agent, CI and Deck takeover over the LAN are not built.** Run in a virtual sim only; no hardware has been touched.

## 1. Purpose

Exercise the whole system in many ways, repeatably, without a person at the sticks: the rover firmware, the `core`
library, the Rover Deck app, and later the Orange Pi bridge and server. The bot plays two roles that the real system will have:

| Actor | Stands in for | Does |
|---|---|---|
| **Sim user** | The owner with a Steam Deck, and the person the rover locates and monitors | Presses buttons and moves sticks (careful, clumsy or hostile). Also exists as a moving person in a 2-D map, so "find the user" can be tested |
| **Sim agent** | The server-side AI that will roam, collect trash and choose emotes | Reads status, decides, and sends commands over the same link a real agent will use |

The bot also records everything, so its results can feed the [measured-facts dataset](../plans/open-source-contribution-plan.md).

## 2. What is under test

| Target | How the bot reaches it |
|---|---|
| `core/wave_rover` (commands, transports, `Rover`, kinematics) | Direct calls |
| Rover Deck app | Headless, with gamepad events injected (the `deck/test_deck.py` approach, extended) |
| ESP32 firmware v0.9 and our modified builds | **Sim rover** (software) or the **real rover** over HTTP or USB serial |
| Orange Pi bridge and server (later) | Same link, once they exist |

## 3. Three modes

| Mode | Rover | Allowed | Used for |
|---|---|---|---|
| **Sim** | A software rover (section 5) | Everything, fast, in CI | Logic, safety drills, regressions, fuzzing |
| **Bench** | Real rover on a stand, **wheels off the ground**, USB or Wi-Fi | Motion at capped speed, all read-only queries, timing, failure drills | Verifying the sim against reality, firmware changes |
| **Floor** | Real rover on the floor, a person present | Slow, supervised scenarios only | Door track, rugs, range walks, pulling (with a human measuring) |

The default is **Sim**. Bench and Floor need an explicit flag and the guard rails in section 7.

## 4. Architecture

```
            +------------------ scenarios (YAML or Python) ------------------+
            |                                                                |
   Sim user (pad events, persona)      Sim agent (scripted, optionally LLM)
            |                                   |
            +----------------+------------------+
                             v
                      Bot runner  ---- recorder (JSONL, timestamps) ---> report
                             |
        +--------------------+---------------------+
        v                    v                     v
   core / Rover Deck     link adapters:      oracles (assertions:
   (system under test)   sim | HTTP | serial  stopped within N ms, etc.)
                             |
                     Sim rover  or  real rover
```

- One runner, many scenarios. Each scenario names its actors, mode, steps and pass/fail checks (oracles).
- Time is controllable in Sim (fast-forward), real in Bench and Floor.
- Every command and reply is logged with a timestamp and tagged `source: sim` or `source: real`. **Sim results are never
  written into the measured-facts dataset.**

## 5. Sim rover (digital twin of the ESP32 JSON interface)

A small Python server that speaks the same protocol as the board: HTTP `GET /js?json=` replying with the feedback frame, and an
in-process serial-style transport.

| Models | Notes |
|---|---|
| Commands: `T:1`, `T:11`, `T:13`, `T:130`, `T:131`, `T:126`, `T:132`, `T:3`, `T:-3`, `T:136`, and replies for unknown ones | Taken from [json-command-set.md](../subsystems/communication/json-command-set.md) and the v0.9 source |
| Heartbeat watchdog | Motors stop after `T:136` ms without a motion command. Optionally reproduces defect F1 (a value of 0 or less disables it) |
| Open-loop motion | Pose from `L`/`R` with a calibrated map. Skid-steer slip factor as a parameter |
| Battery | Voltage falls with load and time. Can be forced low |
| IMU | Roll, pitch and yaw with noise, drifting yaw (F7) |
| Faults | Dropped requests, delay, jitter, reboot, garbled replies, `L`/`R` reported as 0 (F6) |
| Not modelled | Wheel torque limits, traction, steps, rugs, Wi-Fi radio. Those need the real rover |

Fidelity is checked in Bench mode by running the same scenarios on the real board and comparing the logs. Where they disagree,
the sim is wrong and gets fixed.

## 6. Scenario catalogue

Status column: S = Sim, B = Bench, F = Floor.

### Safety and protocol

| # | Scenario | Pass criterion | Modes |
|---|---|---|---|
| 1 | Release the deadman (a trigger, since the app's controls were merged on 2026-12-18) while driving | The wheels start slowing within 100 ms, never speed up again, and the command is zero within 450 ms: the app glides to a stop over 0.3 s by the owner's choice, so the old "stop within 100 ms" now belongs to B (scenario 5) | S B |
| 2 | Link drop during motion (cut Wi-Fi or stop replying) | Firmware stops within the heartbeat time. App shows NO LINK within 3 s | S B |
| 3 | Link returns | Heartbeat re-sent, no motion resumes without a trigger squeezed | S B |
| 4 | Controller disconnect, app loses focus, app killed | Stop each time | S B |
| 5 | STOP latch | B zeroes the wheel command within 100 ms with no glide. Driving again needs the trigger let go and squeezed again | S |
| 6 | Heartbeat edge cases (F1): `T:136` of 0, −1, 100, 3001 | App and `core` refuse. Raw firmware probe **excluded**: it disables the failsafe and there is no spare board (owner, 2026-12-16) | S |
| 7 | Command flood and malformed input (F3, F5): overlong lines, no newline, huge or nested JSON, `L`/`R` beyond ±0.5, NaN, wrong types | Board neither crashes nor runs away. Reboots are detected. Real-board floods and garbage input **excluded** (no spare board). Only gentle malformed-input checks on Bench, if at all | S |
| 8 | Unknown and dangerous commands | Allow-list blocks them in Floor mode ([section 7](#7-guard-rails-for-the-real-rover)) | all |
| 9 | Concurrent sources (serial plus HTTP, F4) | Logged. No assertion until we know the behaviour | B |
| 10 | Rapid trigger and B toggling, triggers feathered round the threshold, button mashing, page and focus changes, stick wiggle (clumsy and hostile personas) | No exceptions. Motion only with the link up, no stop latch, the window focused and a driving page showing, and a trigger held or let go under 0.4 s ago (the glide). No motion more than 0.65 s after the trigger was last held. The SCOPE page's scan spin and tracking spin are not modelled | S |

### Agent behaviour

| # | Scenario | Pass criterion | Modes |
|---|---|---|---|
| 11 | Agent roams a simulated room, avoids walls and a door track | No collisions in the sim map, stops on low battery | S |
| 12 | Find the user: the sim user walks, the agent keeps within a set distance | Distance stays in range, rover stops if the user is lost | S |
| 13 | Collect and deliver: agent lines up the **printed hook** with an item's loop or handle, hooks it, drags it to a zone | Item ends in the zone, pull limit respected (about 0.1–0.3 kgf sustained, ⚠️ estimate). The sim cannot judge whether a real hook engages | S |
| 14 | Emotes: agent picks an emote for each state | Right emote shown for each state, no motion during a static emote | S, B (OLED, LEDs) |
| 15 | Server dies or agent hangs | Rover stops by itself (watchdog) | S B |
| 16 | Agent sends conflicting or rapid commands | Safety layer wins, logged | S |

### Measurements that become dataset rows (real rover only)

| # | Scenario | Maps to |
|---|---|---|
| 17 | Timed drives at several `T:1` values: speed, deadband, turn rate (with IMU yaw rate) | [open questions 1, 2, 3](../ai-context/open-questions.md) |
| 18 | Stop latency: command to IMU-detected stop | New |
| 19 | Battery sag under motor load, runtime log | New |
| 20 | Wi-Fi walk: signal, ping loss and latency by position, carried along the route | Open question 24 |
| 21 | Step climb at 5, 10, 15, 20 mm, loaded and unloaded | Open question 23 (a person supplies the steps) |
| 22 | Drawbar pull ramp with a spring scale | Open question 22 (a person reads the scale) |
| 23 | Current per motor (once INA219s are fitted) | Open question 18 |

Scenarios 20 to 22 need a person and equipment. The bot drives, logs and prompts the person to record readings; it does not replace them.

## 7. Guard rails for the real rover

1. **Allow-list.** Only commands the scenario declares may be sent. Defaults block Wi-Fi changes (`T:401`–`T:408`), mission
   writes and deletes (`T:2xx`), module changes (`T:4`), main type (`T:900`), and any `T:136` outside 200–3000, unless a scenario
   unlocks one with a reason and a `--i-know` flag.
2. **Speed cap.** Bench default 0.2 on `T:1`, Floor default 0.15, both below the 0.5 maximum.
3. **Time cap** per motion step and per run. A stop is sent at the end and on any error.
4. **Arm once, then hands off.** The operator arms a *session* once, by typing a confirmation that names the run profile
   (mode, speed cap, time budget, allowed commands) and states the physical setup ("wheels off the ground" for Bench, "someone
   watching with the stop in reach" for Floor). After that the bot runs its scenarios on its own inside that envelope, with no
   per-step prompts. See [section 7b](#7b-hands-off-runs-and-human-intervention).
5. **Always a stop.** Ctrl+C, an exception, a failed oracle and the end of every step send `T:1` zero and verify it.
6. **Short heartbeat** (1 s) set at the start of every real run.
7. **No monitoring of real people** by the bot. The sim user is software only.
8. **Everything logged**, including blocked commands.

## 7b. Hands-off runs and human intervention

Direction from the owner (2026-12-16): **lean toward automation and hands off, but a human can intervene if necessary.**

### Autonomy by mode

| Mode | Hands-off level | Condition |
|---|---|---|
| Sim | Fully automatic, including CI and scheduled runs | None |
| Bench | **Unattended is allowed.** Arm once, the bot runs a whole suite and parks | Rover on a stand, wheels off the ground, speed cap, time budget, firmware heartbeat 1 s |
| Floor | **Hands off, not unattended.** The bot drives the scenarios by itself, a person is nearby and watching | The rover has no obstacle sensors yet, so the bot cannot check that the floor is clear. Fully unattended Floor runs wait until the on-board safety layer (ToF stop, tilt stop) exists |

### Ways to intervene

| Channel | Action | Effect |
|---|---|---|
| Console keys | `s` stop everything now, `p` pause, `r` resume, `a` abort the run, `q` abort and park | Immediate stop command, verified |
| **Rover Deck takeover** | Any squeeze of a trigger, press of B or push of a stick on the Deck | The bot **yields**: it stops sending, the Deck drives. A button on the Deck (or `r` on the console) hands control back. The bot runs on the PC and the Deck is a separate device, so a local lock cannot arbitrate. Proposed: the bot owns the only link to the rover and exposes a small LAN endpoint. The Deck app announces a takeover to it (or sends its driving through it as a relay), so the firmware never sees two writers at once ⚠️ design to confirm |
| Control endpoint (localhost) | `POST /pause`, `/resume`, `/abort`, `GET /status` | For a script or a phone on the LAN later |
| Watchdogs | Firmware heartbeat (1 s). The bot's own supervisor stops the rover if the bot hangs or dies | Works with nobody present |

**No emergency power switch exists on the rover** (owner, 2026-12-16; to be discussed, [open question 25](../ai-context/open-questions.md)).
Until it is settled: there is no hard power cut, a USB cable only carries data (unplugging it does not stop the motors), and the only
backstops are the firmware heartbeat, the bot's stop and a person picking the rover up (it weighs 860 g). Proposed
rule: **Floor mode stays disabled** until an e-stop is fitted (BOM upgrade 11, an inline latching switch on the battery lead, or the
K10 handheld ESP-NOW remote) and Bench runs are the real-rover limit.

An intervention is logged as `human_intervention`. A scenario that was interrupted is marked **interrupted**, never failed or passed,
and can be re-queued.

### Automatic aborts (the bot intervenes on itself)

The bot stops, parks, writes the report and exits non-zero when any of these happen:

- a safety-tier oracle fails (for example the rover did not stop in time),
- the board reboots unexpectedly,
- battery voltage drops below the run's floor (default 10.2 V on a 3S pack, ⚠️ rough),
- roll or pitch passes a set limit while on the floor (the rover is tipping),
- the link is lost for longer than the run allows,
- the time budget or command budget is used up,
- a blocked (non-allow-listed) command is requested twice,
- any exception in the runner.

### Hands-off operation

- `testbot run --suite <name> --mode sim` for CI and scheduled runs.
- `testbot run --suite bench-safety --mode bench --arm` to arm and run a Bench suite unattended.
- Runs queue and resume: an aborted run can continue from the next scenario once the cause is fixed.
- At the end the bot parks the rover (stop sent and verified, lights off, OLED restored) and prints a one-screen result.
- Optional notification on finish or abort (console now, a push or webhook later).

## 8. The AI agent

| Level | What | Notes |
|---|---|---|
| **A. Scripted** (v1) | State machines for roam, find the user, collect, emote | Deterministic, free, runs in CI |
| B. LLM-driven (later) | A Claude model gets tools (`get_status`, `drive`, `stop`, `set_emote`, `read_sensors`) and a goal, and decides | Costs money per run and needs an API key you supply. Not repeatable, so used for exploration and finding surprises, not as a pass/fail gate. Every tool call still passes the guard rails |

The agent talks to the rover through the same adapter the real server will use, so the tests also prove the interface.

## 9. Outputs

- `testbot/runs/<timestamp>/` with a JSONL event log, a summary (`report.md`), and for real runs a CSV of measurements
  tagged with rover serial/firmware, battery voltage and floor type.
- Exit code for CI. A non-zero code on any failed oracle.
- A table of results by scenario: pass, fail, skipped (with the reason).

## 10. Tech and layout

| Item | Choice |
|---|---|
| Runs on | **This Windows PC for now** (owner, 2026-12-16). The rover is reached over USB serial or Wi-Fi |
| Language | Python 3.12, pytest as the runner |
| Location | `testbot/` at the repo root (`sim/`, `actors/`, `scenarios/`, `guards.py`, `runner.py`) |
| Sim transport | Standard-library HTTP server and an in-process transport. No new dependencies for Sim mode |
| Deck app tests | Reuse `deck/test_deck.py` and the `--demo` mode. Needs pygame |
| LLM agent (later) | The Anthropic Python SDK, optional extra |
| CI | A GitHub Actions workflow later (Sim mode only) |

## 11. Out of scope for v1

LLM agent, Floor mode, the Orange Pi bridge, firmware flashing as part of a run, video and LiDAR, multi-rover.

## 12. Risks and unknowns ⚠️

- **Idealised perception.** The sim agent is told the user's range and bearing, the item positions and its own pose. The real
  rover will have a radar (range and speed only), no pose from wheels, and no item sensing. Results for scenarios 11–14 show the
  logic works with perfect inputs, not that the real sensing is good enough.
- **Sim fidelity.** A sim can pass while the real rover fails. The Bench comparison in section 5 is the mitigation.
- **Raw firmware probes** (scenarios 6, 7) can crash the board or disable its failsafe. There is **no spare board**, so they are
  excluded from real-rover runs. They exist only in the sim and as a source review.
- **No emergency power switch** (section 7b): a runaway on the floor has no hard cut.
- **Defects F1–F8 are inferred from source** and not reproduced on hardware, so some "expected" results are hypotheses.
- The real rover cannot yet be flashed or reached from this PC in a test run (no board connected, flashing untested).
- Measurements that need a person (20 to 22) are only as good as the person's readings.

## 13. Decisions for you

1. **Interpretation.** Is "user" the Deck operator and the monitored person, and "agent" the server-side AI? (My reading.)
2. **v1 scope:** Sim mode, sim user, scripted agent, scenarios 1–16, no real rover in the run? (Recommended.) Bench mode next.
3. **LLM agent:** include it in v1, or keep it for later? (Recommended: later.)
4. ~~Real-rover runs~~ **Decided (owner, 2026-12-16): lean toward automation and hands off, with a human able to intervene.** Arm once per session, then no per-step prompts. Bench may run unattended. Floor runs are hands-off but supervised (section 7b).
5. **Where results go:** keep run logs in the repo (small summaries only) or outside it? (Recommended: summaries in `docs/`, raw logs git-ignored.)
6. Anything missing from the scenario list? For example RoArm or gimbal tests, the ESP-NOW e-stop, or Wi-Fi reconfiguration.

## 13b. Status of the ten questions (2026-12-16)

| # | Topic | Status |
|---|---|---|
| 1 | Top three failures to catch | **Open** ([open question 26](../ai-context/open-questions.md)) |
| 2 | Where it runs | **Answered:** this PC for now |
| 3 | Physical intervention and e-stop | **Answered in part:** no emergency power switch. Discuss later ([open question 25](../ai-context/open-questions.md)). Notification choice still open |
| 4 | Spare board | **Answered:** none, so no destructive probes on the real board |
| 5 | How the user's position is sensed | **Answered (2026-12-16): DFRobot human-sensing sensors** (taken to mean the C4001 mmWave radars, ⚠️ confirm). They give presence, range and speed, no bearing. The sim agent's perception is still idealised (range and bearing); a radar-only perception mode is a later task ([open question 31](../ai-context/open-questions.md)) |
| 6 | What "collect" means | **Answered:** a simple printed hook ([goals](goals.md)). Details open ([open question 32](../ai-context/open-questions.md)) |
| 7 | Pass/fail thresholds | **Open** ([open question 27](../ai-context/open-questions.md)) |
| 8 | When it runs (cadence, CI) | **Open** ([open question 28](../ai-context/open-questions.md)) |
| 9 | Claude-driven agent and budget | **Open** ([open question 29](../ai-context/open-questions.md)) |
| 10 | Community reuse | **Answered (2026-12-16): the bot is not a public tool.** It stays a private harness. Addresses and paths may be local, no packaging or setup docs for others. Its measurements can still feed the public dataset |

## 14. Milestones

1. Spec approved.
2. Sim rover and link adapters, 10 safety and protocol scenarios, pytest wired up. Run control from the start: arming, console
   keys, pause and abort, the automatic abort rules, and the control endpoint.
3. Sim user personas and Deck app drills inside the same runner.
4. Scripted agent and scenarios 11–16 with a 2-D room.
5. Bench mode with guard rails and unattended runs, the Deck takeover arbitration, then compare sim and real logs.
6. Dataset scenarios 17–23, LLM agent, CI.
