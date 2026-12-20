"""Checks on the JD eyes emote engine through the PC harness. Run: python firmware/eyes_sim/test_eyes.py (or pytest).

These run the firmware's own eyes_emote.h on the PC. They show the engine does what it is meant to; they say nothing
about how the LEDs look on the unit."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "core"))
import eyes_sim as es  # noqa: E402
from wave_rover import commands as c  # noqa: E402

ENGINE = (HERE.parent / "wave_rover" / "eyes_emote.h").read_text(encoding="utf-8")


def test_names_match_in_firmware_simulator_and_core():
    block = re.search(r"EMO_NAME\[EMO_COUNT \+ 1\] = \{(.*?)\};", ENGINE, re.S).group(1)
    names = re.findall(r'"(\w+)"', block)
    assert names[0] == "none" and len(names) == 22
    assert tuple(names[1:]) == c.EYES_EMOTES == tuple(es.NAMES[1:])


def test_every_emote_lights_up_moves_and_stays_inside_the_bus_budget():
    for e in range(1, len(es.NAMES)):
        rows = es.run("emote", e, 60, 3)
        assert all(r[1] == e for r in rows), es.NAMES[e]
        assert max(r[3] for r in rows) <= 8, es.NAMES[e]                      # EMO_WRITE_BUDGET
        assert all(0 <= v <= 7 for r in rows for px in r[2] for v in px)
        body = rows[50:]
        assert any(any(max(px) >= 3 for px in r[2]) for r in body), es.NAMES[e]      # it is lit
        assert len({tuple(r[2]) for r in body}) >= 40, es.NAMES[e]                   # and it moves
        assert len({max(px) for r in body for px in r[2]}) >= 4, es.NAMES[e]         # using brightness, not on/off


def test_an_emote_does_not_loop():
    for e in range(1, len(es.NAMES)):
        s = es.stats(e, 300, 5)
        assert s["repeated_2s_windows"] <= 0.05 * s["windows"], s                    # asleep may hold still a moment


def test_two_runs_differ_but_a_seed_repeats():
    a, b, a2 = es.run("emote", 1, 20, 11), es.run("emote", 1, 20, 12), es.run("emote", 1, 20, 11)
    assert [r[2] for r in a] == [r[2] for r in a2]          # same seed: the same frames (the firmware seeds from esp_random)
    assert [r[2] for r in a] != [r[2] for r in b]


def test_a_change_of_emote_blends_and_never_jumps_the_whole_face():
    rows = es.run("cycle", 4, 2)
    for prev, cur in zip(rows, rows[1:]):
        changed = sum(1 for p, q in zip(prev[2], cur[2]) if p != q)
        assert changed <= 8                                                  # at most the write budget in one step
    for e in range(1, len(es.NAMES)):                                        # each emote is on screen 2 s after it is asked for
        at = [r for r in rows if r[1] == e][50:]
        assert any(any(max(px) >= 2 for px in r[2]) for r in at), es.NAMES[e]


def test_auto_emote_picks_the_emote_from_what_the_rover_is_doing():
    rows = es.run("tour", 7)
    seen = {}
    for ms, e, _, _, why, _, _ in rows:
        seen.setdefault((es.NAMES[e], why), ms / 1000)
    want = {("asleep", "boot"): 0, ("excited", "drive start"): 25, ("determined", "full power"): 40,
            ("wary", "reversing"): 46, ("dizzy", "spinning"): 55, ("startled", "bump"): 62, ("angry", "bumped again"): 73,
            ("surprised", "handled"): 82, ("curious", "looking"): 83, ("dizzy", "shaken"): 92,
            ("dizzy", "upside down"): 103, ("confused", "link lost"): 121, ("sad", "alone"): 166,
            ("wary", "obstacle"): 296, ("frustrated", "blocked"): 297, ("love", "hello"): 312, ("happy", "sees you"): 315,
            ("curious", "someone there"): 326, ("tired", "low battery"): 349, ("wary", "tilted"): 368,
            ("sleepy", "dozing"): 290, ("asleep", "asleep"): 639,
            ("alarmed", "picked up"): 714.2, ("surprised", "set down"): 720.6}
    for key, t in want.items():
        assert key in seen, key
        assert abs(seen[key] - t) < 2.5, (key, seen[key])
    link_lost = [r for r in rows if 122_000 <= r[0] < 160_000]
    assert all(r[1] in (es.NAMES.index("confused"),) for r in link_lost)       # nothing else shows while the link is down
    assert max(r[3] for r in rows) <= 8


def _flashes_per_second(rows):
    """The most times the light comes on (dark to lit) inside any one second of a run."""
    ons = [cur[0] for prev, cur in zip(rows, rows[1:]) if cur[5] and not prev[5]]
    return max((sum(1 for u in ons if t <= u < t + 1000) for t in ons), default=0)


def test_light_flashes_mark_the_moments_auto_emote_notices():
    rows = es.run("tour", 7)
    plays = es.flash_plays(rows)
    want = [("swell", 25), ("pop", 62), ("triple", 73), ("pop", 82.2), ("flicker", 93.4), ("flicker", 103.4),
            ("flicker", 121.3), ("heartbeat", 312), ("pop", 326), ("fade", 349.3), ("fade", 639.3), ("swell", 700),
            ("landing", 720.6)]
    for name, t in want:
        assert any(n == name and abs(at - t) < 2.5 for at, n, _ in plays), (name, t)
    whys = {r[0]: r[4] for r in rows}
    for at, name, _ in plays:                                   # never on a fidget or an everyday state
        assert whys[int(at * 1000)] not in ("fidget", "idle", "cruising", "obstacle", "blocked", "dozing"), (at, name)
    assert len(plays) <= 30                                     # a 12 minute day with every event in it
    assert {r[5] for r in rows} <= {0, *range(4, es.FLASH_MAX_MA + 1, 2)}
    assert _flashes_per_second(rows) <= 3


def test_light_flashes_are_short_capped_and_never_strobe():
    rows = es.run("flash", 240, 9)                              # asked for by hand as fast as they are accepted
    plays = es.flash_plays(rows)
    assert {n for _, n, _ in plays} == set(es.FLASHES)
    assert {r[5] for r in rows} <= {0, *range(4, es.FLASH_MAX_MA + 1, 2)}
    assert max(r[5] for r in rows) == es.FLASH_MAX_MA
    assert _flashes_per_second(rows) <= 3
    for (at, name, mas), nxt in zip(plays, plays[1:]):
        assert len(mas) * es.TICK_MS <= 1900, name               # no pattern lasts 2 s
        assert nxt[0] - (at + len(mas) * es.TICK_MS / 1000) >= 0.55, name    # dark between patterns
    for name in es.FLASHES:                                     # two plays of a pattern are not the same
        if name != "pop":
            assert len({tuple(m) for _, n, m in plays if n == name}) > 1, name
    assert len({len(m) for _, n, m in plays if n == "swell"}) > 1


def test_picked_up_shows_flashing_red_crosses_and_landing_flashes_the_light():
    rows = es.run("tour", 7)
    alarmed = es.NAMES.index("alarmed")
    held = [r for r in rows if r[4] == "picked up"]
    assert held and all(r[1] == alarmed for r in held)
    assert 714.0 <= held[0][0] / 1000 <= 714.3                  # lifted at 714 s: within the push up
    assert 720.3 < held[-1][0] / 1000 < 720.7                   # touched down at 720.3 s
    assert not any(r[5] for r in held)                          # no light while it is in the air
    body = held[25:]                                            # once blended in: red crosses, flashing
    cross = {0, 2, 4, 6, 8}
    for r in body:
        for i, (red, green, blue) in enumerate(r[2]):
            assert blue == 0 and green <= 1, r                   # red (a touch of orange at most)
            if i % 9 not in cross:
                assert red == 0, r                               # nothing off the cross
    lit = [sum(px[0] for px in r[2]) for r in body]
    ons = sum(1 for p, q in zip(lit, lit[1:]) if q >= 20 and p < 20)
    secs = len(body) * es.TICK_MS / 1000
    assert 1.5 * secs <= ons <= 4.5 * secs, (ons, secs)         # flashing at about 3 Hz
    land = [(at, n) for at, n, _ in es.flash_plays(rows) if n == "landing"]
    assert len(land) == 1 and 720.3 < land[0][0] < 720.7        # the light right as it lands, once
    assert max(m for at, n, mas in es.flash_plays(rows) if n == "landing" for m in mas) == es.FLASH_MAX_MA
    after = [r for r in rows if 720.3 <= r[0] / 1000 < 725]
    assert not any(r[4] in ("bump", "bumped again", "handled") for r in after)    # the thud is not a bump


def test_no_light_flash_while_an_emote_is_held_by_hand_or_at_rest():
    for e in (4, 10, 13, 19):                                   # love, startled, angry, confused, held with auto off
        assert not any(r[5] for r in es.run("emote", e, 30, 2)), es.NAMES[e]
    assert not any(r[5] for r in es.run("idle", 280, 4))        # sitting still, awake: nothing to mark


def test_core_builder():
    assert c.eyes_engine() == {"T": 154}
    assert c.eyes_engine(auto=False) == {"T": 154, "auto": 0}
    assert c.eyes_engine("happy", hold_ms=0) == {"T": 154, "e": 2, "ms": 0}
    assert c.eyes_engine(20, auto=False, brightness=60) == {"T": 154, "e": 20, "auto": 0, "br": 60}
    assert c.eyes_engine(on=False, names=True) == {"T": 154, "on": 0, "list": 1}
    assert c.eyes_engine(flashes=False) == {"T": 154, "fl": 0}
    assert c.eyes_engine(flash="heartbeat") == {"T": 154, "flash": 2}
    assert c.eyes_engine(flash=6, flashes=True) == {"T": 154, "fl": 1, "flash": 6}
    assert c.eyes_engine(flash="landing") == {"T": 154, "flash": 7} and c.eyes_engine("alarmed") == {"T": 154, "e": 21}
    assert c.EYES_FLASHES == tuple(es.FLASHES)
    assert tuple(re.findall(r'"(\w+)"', re.search(r"FL_NAME\[FL_COUNT \+ 1\] = \{(.*?)\};", ENGINE, re.S).group(1))[1:]) == c.EYES_FLASHES
    assert c.as7341_read(led_ma=8) == {"T": 149, "led": 8} and c.as7341_read(4, led_ma=99) == {"T": 149, "g": 4, "led": 20}
    for bad in (dict(emote=0), dict(emote=22), dict(emote="grumpy"), dict(brightness=101), dict(hold_ms=-1),
                dict(flash=0), dict(flash=8), dict(flash="strobe")):
        try:
            c.eyes_engine(**bad)
        except ValueError:
            continue
        raise AssertionError(bad)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
