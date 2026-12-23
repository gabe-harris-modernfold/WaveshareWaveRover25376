"""Drills for the Deck's own recordings (deck/recorder.py, deck/page_rec.py) with a fake pad and the demo rover.
Every recording here goes to a throwaway folder: the real ones are never read or touched.
Run: python deck/test_rec.py (or pytest). The page drills need pygame; the recorder's own do not."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(__file__))

import perception as pc  # noqa: E402
import recorder as rc  # noqa: E402
import theme  # noqa: E402


def folder() -> Path:
    return Path(tempfile.mkdtemp(prefix="rover-deck-rec-test-"))


def frame(mm: float = 1500.0, c: float = 22.0) -> dict:
    return {"tof": {"d": [mm] * 64}, "amg": {"th": 24.0, "t": [c] * 64}}


def record(store: rc.Store, secs: float = 4.0, start: float = 1000.0) -> rc.Recorder:
    """A made-up recording: five readings a second of a wall coming nearer and a room warming up."""
    rec = rc.Recorder(store)
    rec.start(start, {"host": "test", "tof_flip": "hv", "amg_flip": "v"})
    last = {}
    for i in range(int(secs * 5) + 1):
        now = start + i * 0.2
        f = frame(2000.0 - 100.0 * i, 20.0 + 0.5 * i)
        last = {"tof": (now, f["tof"]), "amg": (now, f["amg"])}
        rec.feed(now + 0.001, last, {"v": 0.3, "w": 0.0, "gz": None, "hdg": 45.0, "bat": 11.6})
    rec.stop(start + secs)
    assert store.idle()
    return rec


# ---------------------------------------------------------------- the recorder and its store (no pygame)
def test_a_recording_is_written_listed_and_read_back():
    store = rc.Store(folder())
    try:
        rec = record(store, 4.0)
        assert not rec.on and rec.why == "" and not store.failed and store.err == ""
        assert [i.path for i in store.items] == [rec.path] and rec.path.parent == store.folder
        item = store.items[0]
        assert abs(item.dur - 4.0) < 1e-6 and not item.live and item.size == rec.path.stat().st_size
        assert abs(item.started - time.time()) < 60
        head = json.loads(rec.path.read_text().splitlines()[0])
        assert head["rover_deck_recording"] == 1 and head["tof_flip"] == "hv" and head["host"] == "test"
        store.read(rec.path)
        assert store.idle() and store.clip is not None and store.loading is None
        clip = store.clip
        assert abs(clip.dur - 4.0) < 0.01 and clip.tof_flip == "hv" and clip.amg_flip == "v"
        assert len(clip.tracks["tof"][0]) == 21 and len(clip.tracks["amg"][0]) == 21      # every reading, once
        i, tof = clip.at("tof", 1.05)
        assert i == 5 and tof["d"][0] == 1500.0                    # the newest reading at that time, as it was sent
        assert clip.at("tof", -0.5) == (None, None)                # before the first one: nothing
        _, m = clip.at("m", 2.0, 0.5)
        assert m["v"] == 0.3 and m["hdg"] == 45.0 and "gz" not in m    # what was not known is not written
        assert len(clip.around("tof", 0)) == 2 and len(clip.around("tof", 5)) == 3
        lo, hi = clip.heat
        assert 20.0 <= lo < hi <= 30.0 and hi - lo >= 4.0          # one thermal scale for the whole recording
    finally:
        store.close()


def test_a_recording_cut_short_still_lists_and_plays():
    """The Deck lost power mid-write: no end mark, and half a line at the end."""
    store = rc.Store(folder())
    try:
        rec = record(store, 3.0)
        lines = rec.path.read_text().splitlines()
        assert json.loads(lines[-1]) == {"k": "end", "t": 3.0}
        rec.path.write_text("\n".join(lines[:-1]) + '\n{"t": 3.2, "k": "tof", "o": {"d": [15')
        store.refresh()
        assert store.idle() and len(store.items) == 1 and 2.5 < store.items[0].dur <= 3.1
        store.read(rec.path)
        assert store.idle() and store.clip is not None and 2.5 < store.clip.dur <= 3.1
        (store.folder / "rec-notes.jsonl").write_text("not a recording\n")       # anything else in the folder is
        (store.folder / "readme.txt").write_text("hello")                          # left out of the list, and left alone
        store.refresh()
        assert store.idle() and len(store.items) == 1
        store.read(store.folder / "rec-notes.jsonl")
        assert store.idle() and store.err and store.loading is None
    finally:
        store.close()


def test_delete_removes_the_file_and_never_the_one_being_written():
    store = rc.Store(folder())
    try:
        old = record(store, 1.0).path
        rec = rc.Recorder(store)
        rec.start(2000.0, {})
        assert rec.path != old                                     # started in the same second: its own name all the same
        assert store.idle() and sorted(i.live for i in store.items) == [False, True]
        store.delete(rec.path)                                     # the one being recorded: refused
        store.delete(old)
        assert store.idle() and rec.path.exists() and not old.exists()
        assert [i.path for i in store.items] == [rec.path]
        rec.stop(2001.0)
        assert store.idle() and not store.items[0].live
    finally:
        store.close()


def test_no_room_on_the_disk_stops_the_recording_and_says_so():
    store = rc.Store(folder())
    was = rc.MIN_FREE_MB
    try:
        rc.MIN_FREE_MB = 10 ** 12                                  # more than any disk has
        rec = rc.Recorder(store)
        rec.start(1000.0, {})
        assert store.idle() and store.failed and store.err == "DISK FULL"
        rec.feed(1000.1, {}, {})
        assert not rec.on and rec.why == "DISK FULL"
        assert store.idle() and not list(store.folder.glob("rec-*.jsonl"))      # nothing half-made is left behind
    finally:
        rc.MIN_FREE_MB = was
        store.close()


def test_a_recording_stops_by_itself_after_max_s():
    store = rc.Store(folder())
    try:
        rec = rc.Recorder(store)
        rec.start(1000.0, {})
        rec.feed(1000.0 + rc.MAX_S - 0.1, {}, {"v": 0.0})
        assert rec.on
        rec.feed(1000.0 + rc.MAX_S, {}, {"v": 0.0})
        assert not rec.on and rec.why.startswith("STOPPED AT")
        assert store.idle() and abs(store.items[0].dur - rc.MAX_S) < 0.01
    finally:
        store.close()


def test_readings_from_before_the_recording_and_repeats_are_left_out():
    store = rc.Store(folder())
    try:
        rec = rc.Recorder(store)
        rec.start(1000.0, {})
        f = frame()
        rec.feed(1000.05, {"tof": (999.5, f["tof"])}, {})          # arrived before RECORD was pressed
        for now in (1000.3, 1000.31, 1000.32):                     # the same reading, seen on three frames
            rec.feed(now, {"tof": (1000.3, f["tof"])}, {})
        rec.stop(1001.0)
        assert store.idle()
        store.read(rec.path)
        assert store.idle() and store.clip.tracks["tof"][0] == [0.3]
    finally:
        store.close()


def test_steady_takes_out_a_lone_reading_and_the_rovers_own_nose():
    far = [float(pc.TOF_NONE_MM)] * 64
    stray = list(far)
    stray[14] = 284.0                                             # one zone, one frame (seen 2026-12-22)
    assert rc.steady([far, stray, far])[14] == pc.TOF_NONE_MM
    wall = list(far)
    wall[14] = 900.0
    assert rc.steady([wall, stray, wall])[14] == 900.0             # a thing that stays is kept, at its middle reading
    assert rc.steady([far, wall, wall])[14] == 900.0
    nose = list(far)
    nose[62], nose[61] = 12.0, 126.0                               # the rover's own body, and its spill beside it
    calm = rc.steady([nose, nose, nose])
    assert calm[62] == pc.TOF_MIN_MM                               # under the minimum still counts as a reading ...
    kinds = [z.kind if z else "" for z in pc.tof_zones(calm)]
    assert kinds[62] == "self" and kinds[61] == "self"             # ... so tof_zones takes both for the rover itself
    assert rc.steady([]) is None and rc.steady([[1.0] * 3]) is None


# ---------------------------------------------------------------- the page (needs pygame)
def page():
    import test_deck as td
    app, link, pad, tr = td.make()
    assert td.wait(lambda: link.ok)
    return td, app, link, pad, tr


def to_rec(app) -> None:
    while app.mode != "rec":
        app.on_button("y")


def test_recordings_page_is_the_third_press_and_reads_the_sensors():
    td, app, link, pad, tr = page()
    try:
        import rover_deck as rd
        for want in ("data", "scope", "rec"):
            app.on_button("y")
            assert app.mode == want
        td.step(app, 1)
        assert link.sense_on and link.poll_s == rd.SCOPE_POLL_S     # LIVE VIEW needs the readings
        assert td.wait(lambda: td.sent(tr, 152, tof=pc.STREAM_MS["tof"]))
        now = time.monotonic
        assert td.wait(lambda: link.senses.get("tof", now()) and link.senses.get("amg", now()))
        app.draw()                                                  # the page draws: LIVE VIEW, nothing recorded yet
        assert app.rec_row() == 0 and not app.rec.on and not list(app.store.folder.glob("*"))
        td.squeeze(app, pad)                                        # driving carries on with the page up
        assert app.status == "DRIVING"
        app.on_button("b")                                          # and B still stops at once
        td.step(app, 1)
        assert app.drive == (0.0, 0.0)
        pad.ax["rt"] = 0.0
        td.step(app, 1)
        app.on_button("y")                                          # the fourth press: back to the dash
        td.step(app, 1)
        assert app.mode == "main" and not link.sense_on and link.poll_s == rd.POLL_S
        assert td.wait(lambda: td.sent(tr, 152, tof=0, amg=0, rad=0))
    finally:
        link.close()
        app.store.close()


def test_rb_records_on_any_page_and_the_recording_plays_back():
    td, app, link, pad, tr = page()
    try:
        import rover_deck as rd
        td.step(app, 1)
        assert not link.sense_on
        app.on_button("rb")                                         # RB on the dash: a recording starts
        td.step(app, 1)
        assert app.rec.on and app.mode == "main"
        assert link.sense_on and link.poll_s == rd.SCOPE_POLL_S     # the sensors are read for it, as for SCOPE
        t0 = time.monotonic()
        while time.monotonic() - t0 < 1.5:                          # a second and a half of frames
            td.step(app, 1)
            time.sleep(0.01)
        app.draw()                                                  # the header shows the red lamp on every page
        app.on_button("rb")                                         # RB again: stopped and kept
        td.step(app, 1)
        assert not app.rec.on and app.store.idle()
        assert not link.sense_on                                    # the dash leaves the sensors alone again
        assert len(app.store.items) == 1 and app.store.items[0].dur > 1.0 and not app.store.items[0].live
        assert app.store.items[0].path.parent == app.store.folder != rc.REC_DIR    # never the real folder in a test
        to_rec(app)
        td.step(app, 1)
        app.on_hat(0, -1)                                           # D-pad down: the recording under LIVE VIEW
        assert app.rec_row() == 1 and app.store.idle()
        clip = app.rec_clip()
        assert clip is not None and len(clip.tracks["tof"][0]) >= 3 and len(clip.tracks["amg"][0]) >= 3
        assert len(clip.tracks["m"][0]) >= 8 and clip.tof_flip == pc.TOF_FLIP
        view = app.rec_view(time.monotonic())
        assert not view["live"] and view["heat"] == clip.heat
        app.play_pos = 0.5
        view = app.rec_view(time.monotonic())
        assert view["t"] and len(view["t"]) == 64 and view["d"] and len(view["d"]) == 64 and view["calm"]
        app.draw()
        app.play_pos = 0.0
        app.on_button("a")                                          # A: it plays, in step with the clock
        assert app.playing
        assert td.wait(lambda: td.step(app, 1) or app.play_pos > 0.3)
        app.on_button("a")                                          # A again: paused where it is
        at = app.play_pos
        td.step(app, 5)
        assert not app.playing and app.play_pos == at
        engine, face = app.cfg.get("engine"), app.emote
        app.on_hat(1, 0)                                            # D-pad right: on by 5 s, to the end at most
        assert app.play_pos == clip.dur
        app.on_hat(-1, 0)
        assert app.play_pos == max(0.0, clip.dur - rd.REC_SKIP_S)
        assert app.cfg.get("engine") == engine and app.emote == face    # here the D-pad is the list's, not the engine's
        app.on_button("a")
        app.on_button("y")                                          # another page: the playback waits
        td.step(app, 2)
        assert not app.playing
        assert tr.log.count({"T": 1, "L": 0.0, "R": 0.0}) == len([m for m in tr.log if m.get("T") == 1])   # never moved
    finally:
        link.close()
        app.store.close()


def test_taps_record_pick_seek_and_delete_needs_two():
    td, app, link, pad, tr = page()
    try:
        import rover_deck as rd
        import page_rec
        rc.demo_recordings(app.store, n=3, secs=6.0)
        to_rec(app)
        assert app.store.idle() and len(app.store.items) == 3
        td.step(app, 1)
        x, y, w, h = theme.REC_LIST
        assert app.tap(x + 50, y + 1.5 * theme.REC_ROW_H) and app.rec_row() == 1     # a tap on a row picks it
        assert app.store.idle() and app.rec_clip() is not None
        bx, by, bw, bh = theme.REC_BAR
        assert app.tap(bx + bw // 2, by + bh // 2)                  # a tap on the timeline jumps there
        assert abs(app.play_pos - app.rec_clip().dur / 2) < 0.1
        assert app.tap(*td.centre(theme.REC_PLAY_RECT)) and app.playing
        picked = app.rec_picked().path
        assert app.tap(*td.centre(theme.REC_DEL_RECT))                 # DELETE once: it only asks
        td.step(app, 1)
        assert app.store.idle() and picked.exists() and len(app.store.items) == 3 and app.rec_del[0] == picked
        app.rec_del = (picked, time.monotonic() - page_rec.REC_SURE_S - 0.1)     # too late: the next tap asks again
        assert app.tap(*td.centre(theme.REC_DEL_RECT))
        assert app.store.idle() and picked.exists()
        assert app.tap(*td.centre(theme.REC_DEL_RECT))                 # twice in a row: gone for good
        assert app.store.idle() and not picked.exists()
        td.step(app, 1)
        assert len(app.store.items) == 2 and not app.playing
        assert app.rec_row() == 1 and app.rec_picked().path != picked     # the next one moved up and is picked
        assert app.tap(x + 50, y + 5)                               # LIVE VIEW
        assert app.rec_row() == 0 and app.rec_clip() is None
        assert app.tap(*td.centre(theme.REC_DEL_RECT)) and app.tap(*td.centre(theme.REC_DEL_RECT))
        assert app.store.idle() and len(app.store.items) == 2       # nothing picked: DELETE does nothing
        assert app.tap(*td.centre(theme.REC_RECT)) and app.rec.on      # the RECORD key
        td.step(app, 1)
        assert app.store.idle() and len(app.store.items) == 3 and app.store.items[0].live
        assert app.tap(x + 50, y + 1.5 * theme.REC_ROW_H)              # the one being recorded cannot be played or deleted
        assert app.rec_clip() is None
        assert app.tap(*td.centre(theme.REC_DEL_RECT)) and app.tap(*td.centre(theme.REC_DEL_RECT))
        assert app.store.idle() and app.rec.path.exists() and app.rec.on
        app.draw()
        assert app.tap(*td.centre(theme.REC_RECT)) and not app.rec.on
        for px in range(0, rd.W, 40):                               # no tap on the page reaches the wheels or B
            for py in range(110, rd.H, 40):
                app.tap(px, py)
        td.step(app, 2)
        assert app.mode == "rec" and not app.lights and not app.estop and app.drive == (0.0, 0.0)
        assert all(m == {"T": 1, "L": 0.0, "R": 0.0} for m in tr.log if m.get("T") == 1)
    finally:
        link.close()
        app.rec.stop(time.monotonic())
        app.store.close()


def test_the_list_scrolls_to_keep_the_picked_row_in_view():
    td, app, link, pad, tr = page()
    try:
        import rover_deck as rd
        import page_rec
        for j in range(14):                                         # more than the list shows at once
            (app.store.folder / f"rec-202612{j + 1:02d}-120000.jsonl").write_text(
                json.dumps({"rover_deck_recording": 1, "started": 1.8e9 + j * 86400}) + "\n"
                + json.dumps({"t": 1.0 + j, "k": "m", "v": 0.0}) + "\n")
        to_rec(app)
        assert app.store.idle() and len(app.store.items) == 14
        assert [i.dur for i in app.store.items[:2]] == [14.0, 13.0]    # newest first
        for _ in range(14):
            app.on_hat(0, -1)
        assert app.rec_row() == 14 and app.rec_top == 15 - page_rec.REC_ROWS
        app.draw()
        app.on_hat(0, -1)                                           # past the end: it stays on the last one
        assert app.rec_row() == 14
        for _ in range(20):
            app.on_hat(0, 1)
        assert app.rec_row() == 0 and app.rec_top == 0
        assert len(app.rec_targets()) == 1 + page_rec.REC_ROWS + 2  # RECORD, the rows on the screen, PLAY and DELETE
    finally:
        link.close()
        app.store.close()


def test_quitting_finishes_the_recording_in_hand():
    td, app, link, pad, tr = page()
    try:
        to_rec(app)
        app.on_button("rb")
        td.step(app, 3)
        path = app.rec.path
        assert app.rec.on and app.store.idle() and path.exists()
        app.rec.stop(time.monotonic())                              # what rover_deck.main() does on the way out
        app.store.close()
        last = json.loads(path.read_text().splitlines()[-1])
        assert last["k"] == "end" and last["t"] >= 0.0
    finally:
        link.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
