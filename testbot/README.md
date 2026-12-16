# testbot

Private test harness: a simulated user and AI agent exercising the rover stack. Sim mode only in v1.
Guide: [docs/guides/testbot.md](../docs/guides/testbot.md). Spec: [docs/project/testbot-spec.md](../docs/project/testbot-spec.md).

```
python -m testbot list
python -m testbot run [--suite safety|deck|protocol|agent|smoke] [--only 2,3] [--keys] [--control-port 8765]
python -m unittest testbot.test_testbot -v
```

- `sim/` simulated rover (`rover.py`), 2-D room (`world.py`), serial-like and HTTP transports (`transport.py`)
- `actors/` sim user personas driving the real Deck app logic (`user.py`), scripted agent (`agent.py`)
- `guards.py` allow-list, speed cap, stop latch; `runner.py` registry, recorder, supervisor, pause/abort control
- `scenarios.py` scenarios 1 to 16 plus T1; `__main__.py` CLI; `runs/` output (git-ignored)

All results are simulated, never measured data.
