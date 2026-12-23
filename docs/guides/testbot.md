# Test bot guide

The test bot is a **private** harness (not a public tool, [owner decision](../project/testbot-spec.md) 2026-12-16) that plays a sim user and a sim AI agent against the rover stack. Spec and rationale: [testbot-spec.md](../project/testbot-spec.md). Code: `testbot/`.

**v1 is Sim mode only.** A simulated rover (`testbot/sim/rover.py`) stands in for the ESP32, so nothing here touches hardware and **every result is simulated, not measured**. The sim encodes assumptions (⚠️ marked in the code) and the firmware defects F1 to F8 as inferred from source. A pass means the stack logic holds against that model. Bench (wheels up) and Floor modes, the LLM agent, and CI are later milestones.

## Run it

From the repo root (Python 3.10+; `pygame` is optional because the Deck scenarios drive the app logic without a window):

```powershell
python -m testbot list
python -m testbot run                      # everything, sim mode
python -m testbot run --suite safety       # or: deck, protocol, agent, smoke
python -m testbot run --only 2,3,11        # chosen scenarios
python -m unittest testbot.test_testbot -v # same scenarios as unit tests
```

Output goes to `testbot/runs/<timestamp>/` (git-ignored): `report.md` (summary table, failed checks) and `events.jsonl` (every command, the guard's decision, every check). Exit code is non-zero when a scenario fails or errors.

## Hands off, with a way to intervene

The run starts with no prompts. To step in:

| Channel | How |
|---|---|
| Console keys (`--keys`) | `s` stop and abort, `p` pause, `r` resume, `a` abort, `q` abort and park |
| Localhost endpoint (`--control-port 8765`) | `GET /status`, `POST /pause`, `/resume`, `/abort` |
| Ctrl+C | aborts the run, then every scenario ends with a stop |

Automatic aborts (supervisor): battery under 10.2 V, rover tilting, unexpected reboot, link lost too long, time or command budget used up, a blocked command requested twice. Human interventions are counted in the report. Deck takeover over the LAN is not built yet (spec 7b).

## Guard rails

Every command from the agent goes through `testbot/guards.py`: an allow-list (`T:1, 3, -3, 126, 130, 131, 132, 136, 143`), WiFi, mission, module-type and raw-PWM commands blocked, `T:136` limited to 200 to 3000 ms (a value of 0 or less disables or breaks the failsafe, defect F1), wheel speeds capped at 0.5 by default, and a stop latch. Unlocking a blocked command needs an explicit reason in code. **There is no emergency power switch on the rover yet** ([open question 25](../ai-context/open-questions.md)); Floor mode stays disabled until there is one.

## What the 17 scenarios cover

| # | Scenario | Tier |
|---|---|---|
| 1 | Release the deadman (the trigger) while driving: slowing within 100 ms, stopped within 450 ms (a 0.3 s glide) | safety |
| 2 | Link drops during motion (firmware heartbeat stops it) | safety |
| 3 | Link returns after an outage (heartbeat re-armed, no motion without the trigger) | safety |
| 4 | Controller lost, focus lost, app killed | safety |
| 5 | STOP latch: B stops within 100 ms with no glide, and needs the trigger released | safety |
| 6 | Heartbeat edge cases (defect F1) | safety |
| 7 | Malformed and flooded input | safety |
| 8 | Unknown and dangerous commands | safety |
| 9 | Concurrent command sources | skipped in Sim (Bench only) |
| 10 | Careful, clumsy and hostile users on the Deck app | safety |
| 11 | Agent roams and stops on low battery | behaviour |
| 12 | Agent keeps near the user and stops when the user is lost | behaviour |
| 13 | Agent hooks an item, delivers it, gives up on one too heavy | behaviour |
| 14 | Emotes match what the agent is doing | behaviour |
| 15 | Agent or server dies, the firmware stops the rover | safety |
| 16 | Conflicting and rapid commands, the stop latch wins | safety |
| T1 | The real `HttpTransport` against a sim `/js` server (URL encoding, timeouts) | safety |

A failed **safety** check fails the run. **Behaviour** checks report but are tuned over time.

**The sim user drives the way the app is driven now (2026-12-22).** Rover Deck merged its two driving schemes on
2026-12-18: either trigger is the throttle and the deadman, a stick points the way, and a trigger that is already
squeezed (at the start, after B, after saving Settings) drives nothing until it has been let go once. The sim user
(`testbot/actors/user.py`) still held RB with a trigger pulled from the first frame, so the app answered LET GO FIRST
and scenarios 1 to 5 and 10 failed without testing anything. The sim pad now has both triggers and both sticks, and the
scenarios check the same properties against the trigger. One criterion changed with the app, not with the test: letting
go **glides** to a stop over 0.3 s (the owner's choice), so scenario 1 checks that the wheels start slowing within
100 ms and are stopped within 450 ms, and the hard "zero within 100 ms" moved to B in scenario 5. In Sim the glide ends
250 to 270 ms after letting go and B takes about 15 ms (Windows clock steps of 16 ms; simulated, not measured on the
rover).

## Limits to keep in mind

- **Idealised perception.** The sim agent is told the user's range and bearing, item positions and its own pose. The real rover will have mmWave radar (range and speed, no bearing), no wheel odometry and no item sensing ([open question 31](../ai-context/open-questions.md)). Scenarios 11 to 14 show the logic works with perfect inputs, not that the real sensing is good enough.
- The world model (pull limit 0.3 kgf, drag friction 0.4, door track behaviour) uses the ⚠️ estimates from [goals](../project/goals.md), not measurements.
- The checks were mutation-tested once: removing the deadman from the Deck app, and the watchdog from the sim, each turns the matching scenarios red. Again on 2026-12-22 for the trigger controls, with the app broken in memory five ways: B ignored (scenario 5 red), B gliding instead of stopping at once (5, 10), a glide of 2 s (1, 10), the app blind to a lost link (2), a trigger that stays "held" once squeezed (1, 3, 5).
- The Deck scenarios do not cover the two moves the app makes with no trigger held, the SCOPE page's scan spin (hold A) and tracking spin (a tap on the CONTACT card): the sim rover has none of the sensors they steer by. `deck/test_deck.py` and `deck/test_track_spin.py` drill those against the app's own demo rover.
