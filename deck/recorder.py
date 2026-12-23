"""Rover Deck: recordings of what the rover's sensors showed, kept on the Deck and nowhere else.

A recording is what the Deck received while it ran: every thermal, ToF, light and radar reading as it arrived, and ten
times a second what the rover was asked to do and how it turned. Nothing is asked of the rover to make one (the
sensors are read as for the SCOPE page), nothing is stored on the rover, and nothing is sent anywhere: the files stay
in ~/.local/share/rover-deck/recordings/ until they are deleted on the RECORDINGS page (page_rec.py).

One file a recording, rec-YYYYmmdd-HHMMSS.jsonl, a line of JSON each:

  {"rover_deck_recording": 1, "started": <unix time>, "host": ..., "tof_flip": "hv", "amg_flip": "v"}
  {"t": 0.21, "k": "tof", "o": {"d": [64 mm]}}             a sensor reading as the rover sent it, t seconds in
  {"t": 0.24, "k": "amg", "o": {"th": 24.3, "t": [64 C]}}
  {"t": 0.30, "k": "m", "v": 0.3, "w": 0.0, "gz": 1.2, "hdg": 45.0, "bat": 11.6}     motion
  {"k": "end", "t": 57.2}                                   written by a clean stop; a file without it still plays

About 4 kB a second: 15 MB an hour. No pygame here, and the disk is only ever touched by the Store's own thread, so
a slow card can not hold up a frame of the driving.
"""
import bisect
import json
import os
import queue
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import NamedTuple, Optional

import perception as pc

REC_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "rover-deck" / "recordings"
MAX_S = 600.0              # a recording stops by itself after this long
MIN_FREE_MB = 200          # ... and none starts, or carries on, with less room than this left on the disk
MOTION_S = 0.1             # the motion line is written this often
FLUSH_S = 1.0              # what is written reaches the disk at least this often: a crash loses a second
HOLD_S = 1.5               # playback: a reading older than this is "no data", as on the SCOPE page
QUEUE_MAX = 4000           # lines waiting for the disk; past this they are dropped and counted


class Info(NamedTuple):
    """One recording in the list."""
    path: Path
    started: float          # unix time it began (0: unknown)
    dur: float              # seconds
    size: int               # bytes
    live: bool              # it is being written now


def stamp(started: float) -> str:
    """A recording's name on the screen: "22 DEC 21:43"."""
    return time.strftime("%d %b %H:%M", time.localtime(started)).upper() if started else "?"


def clock(secs: float) -> str:
    """Seconds as m:ss."""
    secs = max(0, int(secs))
    return f"{secs // 60}:{secs % 60:02d}"


def info(path: Path, live: bool = False) -> Optional[Info]:
    """What the list shows of a file: its first line and its last, never the middle. None: not a recording."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            head = json.loads(f.readline().decode("utf-8", "replace") or "{}")
            f.seek(max(0, size - 4096))
            tail = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, ValueError):
        return None
    if not isinstance(head, dict) or "rover_deck_recording" not in head:
        return None
    dur = 0.0
    for ln in reversed(tail):                      # the last whole line: the end mark, or the last reading
        try:
            row = json.loads(ln)
            dur = float(row["t"])
            break
        except (ValueError, KeyError, TypeError):
            continue
    started = head.get("started")
    return Info(path, float(started) if isinstance(started, (int, float)) else 0.0, dur, size, live)


class Clip:
    """A recording read back, for playing."""

    def __init__(self, path: Path, head: dict, rows: list):
        self.path, self.head = path, head
        self.tracks: dict = {}                     # key -> ([seconds], [readings])
        end = 0.0
        for row in rows:
            k, t = row.get("k"), row.get("t")
            if not isinstance(t, (int, float)):
                continue
            end = max(end, float(t))
            if k == "end":
                continue
            ts, objs = self.tracks.setdefault(k, ([], []))
            ts.append(float(t))
            objs.append(row.get("o") if k != "m" else row)
        self.dur = max(0.2, end)
        self.started = head.get("started") if isinstance(head.get("started"), (int, float)) else 0.0
        self.tof_flip = str(head.get("tof_flip", pc.TOF_FLIP))
        self.amg_flip = str(head.get("amg_flip", pc.AMG_FLIP))
        temps = [v for o in self.tracks.get("amg", ((), ()))[1] for v in (o.get("t") or ()) if isinstance(v, (int, float))]
        if temps:                                  # one thermal scale for the whole recording: at least 4 C across
            temps.sort()
            lo, hi = temps[len(temps) // 100], temps[min(len(temps) - 1, len(temps) * 997 // 1000)]
            self.heat = (lo, max(hi, lo + 4.0))
        else:
            self.heat = (18.0, 34.0)

    def at(self, key: str, t: float, hold: float = HOLD_S) -> tuple:
        """(index, reading) of the newest reading of `key` at t seconds in, or (None, None) if there is none within
        `hold` seconds before it."""
        ts, objs = self.tracks.get(key, ((), ()))
        i = bisect.bisect_right(ts, t) - 1
        if i < 0 or t - ts[i] > hold:
            return None, None
        return i, objs[i]

    def around(self, key: str, i: int, within: float = 0.5) -> list:
        """Reading i of `key` and the one either side of it, those that are within `within` seconds of it."""
        ts, objs = self.tracks.get(key, ((), ()))
        return [objs[j] for j in (i - 1, i, i + 1) if 0 <= j < len(ts) and abs(ts[j] - ts[i]) <= within]


def load(path: Path) -> Clip:
    """Read a recording whole. A torn last line (the Deck lost power mid-write) is left out."""
    rows, head = [], {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for n, ln in enumerate(f):
            try:
                row = json.loads(ln)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            if n == 0:
                head = row
            else:
                rows.append(row)
    if "rover_deck_recording" not in head:
        raise ValueError("not a recording")
    return Clip(path, head, rows)


def steady(frames: list) -> Optional[list]:
    """A ToF frame for the range readout out of up to three frames in a row: zone by zone the middle reading, "no
    target" counting as the furthest. A zone that read something in one frame only (a stray return, or the rover's
    own nose spilling into the zone beside it) is "nothing there". A return under TOF_MIN_MM counts as TOF_MIN_MM:
    the zone that sees the rover's own body reads 12 to 28 mm (seen 2026-12-22), and only while it counts as a
    reading does tof_zones take it, and the spill beside it, for the rover itself. None without a whole frame.
    (local/ir_tof_video.py steadies its readout the same way.)"""
    frames = [f for f in frames if isinstance(f, list) and len(f) == 64]
    if not frames:
        return None

    def mm(v) -> float:
        if not isinstance(v, (int, float)) or v <= 0 or v >= pc.TOF_NONE_MM:
            return pc.TOF_NONE_MM
        return max(v, pc.TOF_MIN_MM)

    return [sorted(mm(f[z]) for f in frames)[len(frames) // 2] for z in range(64)]


class Store:
    """The recordings folder, worked by one thread of its own: it writes the recording in hand, lists what is there,
    reads one back for playing and deletes. The UI only ever puts a job on its queue and reads what it left:

      items      the list, newest first (Info), as of `listed` (a count that goes up with every fresh list)
      clip       the recording last read back (Clip), or None
      loading    the path being read now, or None
      free_mb    room left on the disk, or None when it could not be asked
      err        why the last job failed ("" when it did not), shown on the page
      failed     the recording in hand could not be written (no room, no folder): the Recorder stops on it
      dropped    lines lost because the disk fell too far behind

    folder None: a throwaway folder made at first use, for the demo, the previews and the tests, which must never see
    or touch the real recordings."""

    def __init__(self, folder: Optional[Path] = REC_DIR):
        self._folder = folder
        self._q: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._thread: Optional[threading.Thread] = None
        self._f = None
        self._flushed = 0.0
        self._named: set = set()             # the names given out by begin() in this run
        self.writing: Optional[Path] = None
        self.items: list = []
        self.listed = 0
        self.clip: Optional[Clip] = None
        self.loading: Optional[Path] = None
        self.free_mb: Optional[float] = None
        self.err = ""
        self.failed = False
        self.dropped = 0

    @property
    def folder(self) -> Path:
        if self._folder is None:
            self._folder = Path(tempfile.mkdtemp(prefix="rover-deck-rec-"))
        return self._folder

    # ---- UI side (never blocks, never touches the disk)
    def _put(self, job: tuple) -> bool:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="rover-rec")
            self._thread.start()
        try:
            self._q.put_nowait(job)
            return True
        except queue.Full:
            self.dropped += 1
            return False

    def refresh(self) -> None:
        self._put(("list",))

    def read(self, path: Path) -> None:
        self.loading = path
        self._put(("load", path))

    def delete(self, path: Path) -> None:
        if self.clip is not None and self.clip.path == path:
            self.clip = None
        self._put(("delete", path))

    def begin(self, started: float, head: dict) -> Path:
        """Open a new recording. Returns where it goes; `failed` says later if it could not be opened. Two started
        in the same second get different names, and a file that is already there is never written over (_do)."""
        stem = time.strftime("rec-%Y%m%d-%H%M%S", time.localtime(started))
        taken = {i.path.name for i in self.items} | self._named
        name = next(n for n in (f"{stem}{tag}.jsonl" for tag in [""] + [f"-{k}" for k in range(2, 100)]) if n not in taken)
        self._named.add(name)
        path = self.folder / name
        self.failed, self.writing = False, path
        self._put(("open", path, dict(head, rover_deck_recording=1, started=round(started, 3))))
        return path

    def row(self, row: dict) -> None:
        self._put(("row", row))

    def end(self, dur: float) -> None:
        self._put(("close", round(dur, 3)))

    def idle(self, secs: float = 3.0) -> bool:
        """Wait until every job asked for so far is done (the tests, the previews, and quitting)."""
        until = time.monotonic() + secs
        while self._q.unfinished_tasks and time.monotonic() < until:
            time.sleep(0.005)
        return not self._q.unfinished_tasks

    def close(self) -> None:
        """At quit: finish the file in hand and stop the thread."""
        if self._thread is None:
            return
        self._q.put(None)
        self._thread.join(timeout=3.0)
        self._thread = None

    # ---- the thread
    def _run(self) -> None:
        while True:
            try:
                job = self._q.get(timeout=FLUSH_S)
            except queue.Empty:
                self._flush()
                continue
            try:
                if job is None:
                    self._shut(None)
                    return
                self._do(job)
            except Exception as e:  # noqa: BLE001  a bad disk must never stop the app: say so on the page
                self.err = (str(e) or e.__class__.__name__)[:60]
                if job and job[0] in ("open", "row"):
                    self.failed = True
                    self._shut(None)
                if job and job[0] == "load":
                    self.loading = None
            finally:
                self._q.task_done()

    def _do(self, job: tuple) -> None:
        what = job[0]
        if what == "row":
            if self._f is not None:
                self._f.write(json.dumps(job[1], separators=(",", ":")) + "\n")
                if time.monotonic() - self._flushed >= FLUSH_S:
                    self._flush()
                    if self._room() is not None and self.free_mb < MIN_FREE_MB:
                        raise OSError("DISK FULL")
        elif what == "open":
            self._shut(None)
            path, head = job[1], job[2]
            path.parent.mkdir(parents=True, exist_ok=True)
            if self._room() is not None and self.free_mb < MIN_FREE_MB:
                raise OSError("DISK FULL")
            self._f = open(path, "x", encoding="utf-8")     # "x": never over a recording that is already there
            self.writing = path
            self._f.write(json.dumps(head, separators=(",", ":")) + "\n")
            self._flush()
            self.err = ""
            self._list()
        elif what == "close":
            self._shut(job[1])
            self._list()
        elif what == "list":
            self._list()
        elif what == "load":
            try:
                self.clip = load(job[1])
                self.err = ""
            finally:
                if self.loading == job[1]:
                    self.loading = None
        elif what == "delete":
            if job[1] != self.writing:
                job[1].unlink(missing_ok=True)
            self._list()

    def _flush(self) -> None:
        if self._f is not None:
            self._f.flush()
            self._flushed = time.monotonic()

    def _shut(self, dur: Optional[float]) -> None:
        f, self._f = self._f, None
        self.writing = None
        if f is not None:
            try:
                if dur is not None:
                    f.write(json.dumps({"k": "end", "t": dur}) + "\n")
            finally:
                f.close()

    def _room(self) -> Optional[float]:
        try:
            self.free_mb = shutil.disk_usage(self.folder).free / 1e6
        except OSError:
            self.free_mb = None
        return self.free_mb

    def _list(self) -> None:
        self._flush()
        out = []
        try:
            for p in self.folder.glob("rec-*.jsonl"):
                i = info(p, live=p == self.writing)
                if i is not None:
                    out.append(i)
        except OSError:
            pass
        out.sort(key=lambda i: (i.started, i.path.name), reverse=True)
        self._room()
        self.items = out
        self.listed += 1


class Recorder:
    """The recording in hand: what the UI keeps of it. feed() is called once a frame and passes on each reading the
    link has taken in since the last call, once, with the time it arrived."""

    def __init__(self, store: Store):
        self.store = store
        self.t0: Optional[float] = None    # when it began (the app's monotonic clock); None: not recording
        self.path: Optional[Path] = None
        self.why = ""                      # why the last one stopped by itself ("" when the user stopped it)
        self._seen: dict = {}
        self._motion_at = 0.0

    @property
    def on(self) -> bool:
        return self.t0 is not None

    def elapsed(self, now: float) -> float:
        return 0.0 if self.t0 is None else max(0.0, now - self.t0)

    def start(self, now: float, head: dict) -> None:
        if self.on:
            return
        self.t0, self.why, self._motion_at = now, "", 0.0
        self._seen = {}
        self.path = self.store.begin(time.time(), head)

    def stop(self, now: float, why: str = "") -> None:
        if not self.on:
            return
        self.store.end(self.elapsed(now))
        self.t0, self.why = None, why

    def feed(self, now: float, senses_last: dict, motion: dict) -> None:
        """One frame. senses_last: perception.Senses.last (key -> (arrival time, reading)). motion: what goes in the
        motion line (v, w, gz, hdg, bat), written every MOTION_S."""
        if not self.on:
            return
        if self.store.failed:
            self.stop(now, self.store.err or "CANNOT WRITE")
            return
        if now - self.t0 >= MAX_S:
            self.stop(now, f"STOPPED AT {clock(MAX_S)}")
            return
        for key in pc.KEYS:
            hit = senses_last.get(key)
            if hit is None or hit[0] < self.t0 or self._seen.get(key) == hit[0]:
                continue
            self._seen[key] = hit[0]
            self.store.row({"t": round(hit[0] - self.t0, 3), "k": key, "o": hit[1]})
        if now - self._motion_at >= MOTION_S:
            self._motion_at = now
            self.store.row(dict({"t": round(now - self.t0, 3), "k": "m"},
                                **{k: v for k, v in motion.items() if v is not None}))


def demo_recordings(store: Store, n: int = 3, secs: float = 40.0) -> None:
    """Made-up recordings of the demo room for the previews: the rover turning slowly while the demo person paces."""
    base = time.time() - 3600.0
    for j in range(n):
        store.begin(base + j * 900.0, {"host": "demo", "tof_flip": pc.TOF_FLIP, "amg_flip": pc.AMG_FLIP})
        length = secs * (1.0 + 0.5 * j)
        for i in range(int(length * 5)):
            t = i / 5.0
            yaw = 30.0 + 25.0 * (t / length) * (1 if j % 2 == 0 else -1)
            scene = pc.demo_scene(100.0 * j + t, 1, yaw)
            for key in ("tof", "amg", "rad"):
                store.row({"t": round(t + 0.01 * pc.KEYS.index(key), 3), "k": key, "o": scene[key]})
            for half in (0.0, 0.1):
                store.row({"t": round(t + half, 3), "k": "m", "v": 0.3 if (t % 20) < 12 else 0.0, "w": 0.0,
                           "gz": round(-25.0 / length * (1 if j % 2 == 0 else -1), 2), "hdg": round(yaw % 360.0, 1),
                           "bat": round(11.6 - 0.002 * t, 2)})
            store.idle()                           # in step with the disk: the queue never fills
        store.end(length)
    store.idle()
