"""Rover Deck's session log: one text file per run, for finding faults after the fact.

~/.local/state/rover-deck/logs/rover-deck-YYYYmmdd-HHMMSS.log (the newest 20 kept). It gets: what was installed and
found at start (versions, settings, controllers, serial ports), everything the app prints, any crash with its traceback
(Python and native), every change of link, page, status, stop or controller as it happens, and every 5 s a line of the
running numbers (frame rate, volts, drive, wheels). About 1 MB an hour of driving. deck/diagnose.sh gathers it.
"""
import faulthandler
import json
import os
import platform
import sys
import threading
import time
import traceback
from pathlib import Path

LOG_DIR = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "rover-deck" / "logs"
KEEP = 20          # session files kept
TICK_S = 5.0       # the running-numbers line


class _Tee:
    """Writes to the original stream (when there is one) and to the log."""

    def __init__(self, stream, log: "SessionLog", tag: str):
        self._stream, self._log, self._tag = stream, log, tag

    def write(self, s: str) -> int:
        if self._stream is not None:
            try:
                self._stream.write(s)
            except Exception:  # noqa: BLE001  a closed console must never stop the app
                pass
        for ln in s.splitlines():
            if ln.strip():
                self._log.line(f"{self._tag} {ln}")
        return len(s)

    def flush(self) -> None:
        if self._stream is not None:
            try:
                self._stream.flush()
            except Exception:  # noqa: BLE001
                pass

    def isatty(self) -> bool:
        return False


class SessionLog:
    def __init__(self, log_dir: Path = LOG_DIR, keep: int = KEEP):
        log_dir.mkdir(parents=True, exist_ok=True)
        self.path = log_dir / time.strftime("rover-deck-%Y%m%d-%H%M%S.log")
        self._f = open(self.path, "a", buffering=1, encoding="utf-8")   # line-buffered: a crash loses nothing
        self._lock = threading.Lock()
        self._t0 = time.monotonic()
        self._last: dict = {}
        self._tick_at = 0.0
        for old in sorted(log_dir.glob("rover-deck-*.log"))[:-keep]:
            try:
                old.unlink()
            except OSError:
                pass

    # ---- writing
    def line(self, msg: str) -> None:
        with self._lock:
            if not self._f.closed:
                self._f.write(f"{time.strftime('%H:%M:%S')} {time.monotonic() - self._t0:9.2f} {msg}\n")

    def capture(self) -> None:
        """Copy stdout/stderr into the log and record crashes (uncaught, in any thread, and native faults)."""
        sys.stdout = _Tee(sys.stdout, self, "out")
        sys.stderr = _Tee(sys.stderr, self, "err")
        faulthandler.enable(self._f)

        def hook(kind, value, tb):
            self.line("CRASH " + "".join(traceback.format_exception(kind, value, tb)).rstrip().replace("\n", "\n    "))
        sys.excepthook = hook
        threading.excepthook = lambda a: hook(a.exc_type, a.exc_value, a.exc_traceback)

    def start(self, root: Path, cfg: dict, pygame, pads: list, ports: list) -> None:
        deployed = root / ".deployed"
        self.line(f"START Rover Deck {deployed.read_text().strip() if deployed.exists() else '(no .deployed)'}"
                  f" in {root}")
        self.line(f"python {platform.python_version()} on {platform.platform()}")
        self.line(f"pygame {pygame.version.ver} SDL {'.'.join(map(str, pygame.get_sdl_version()))}"
                  f" video {pygame.display.get_driver()} audio {os.environ.get('SDL_AUDIODRIVER', 'auto')}")
        self.line("settings " + json.dumps(cfg, sort_keys=True))
        self.line(f"controllers {pads or 'none'}; serial ports {ports or 'none'}")

    def watch(self, app, link, fps: float) -> None:
        """Call once a frame: logs what changed at once, and the running numbers every TICK_S."""
        pad = getattr(app.pad, "name", None) if app.pad else None
        now = {"link": "ok" if link.ok else "down", "err": link.err, "page": app.mode, "status": app.status,
               "estop": app.estop, "pad": pad, "focus": getattr(app, "focused", True)}
        tsp = getattr(app, "tspin", None)              # the tracking spin: each burst's steps and what it came to
        if tsp is not None:
            now["track"] = f"{tsp.phase}: {tsp.note or tsp.why}".rstrip(": ")
        changed = {k: v for k, v in now.items() if self._last.get(k, object()) != v}
        if changed:
            self.line("STATE " + " ".join(f"{k}={v!r}" for k, v in changed.items()))
            self._last = now
        t = time.monotonic()
        if t - self._tick_at >= TICK_S:
            self._tick_at = t
            fb = link.feedback or {}
            v = fb.get("v")
            self.line(f"TICK fps={fps:.0f} v={v if v is not None else '-'} drive={app.drive[0]:+.2f},{app.drive[1]:+.2f}"
                      f" wheels={link.wheels[0]:+.3f},{link.wheels[1]:+.3f} link={now['link']}"
                      f" torn_gz={getattr(getattr(link, 'gyro_filter', None), 'torn', 0)}" + self._link_numbers(app, link))

    @staticmethod
    def _link_numbers(app, link) -> str:
        """The link's health for the TICK line: round trips (smoothed, and the worst since the last line), commands
        sent and failed, transports reopened, and each end's Wi-Fi signal with the Deck's band."""
        if not hasattr(link, "stats"):
            return ""
        st = link.stats()
        ms = lambda v: "-" if v is None else f"{v:.0f}"   # noqa: E731
        deck, rover = app.signals() if hasattr(app, "signals") else (None, None)
        band = getattr(getattr(app, "signal", None), "band", "")
        return (f" rtt={ms(st['rtt'])}ms peak={ms(st['rtt_peak'])}ms sent={st['sent']} rode={st.get('rode', 0)} failed={st['failed']}"
                f" reopened={st['reopened']} sig_deck={ms(deck)}{'dBm ' + band if deck is not None and band else ''}"
                f" sig_rover={ms(rover)}")

    def close(self) -> None:
        self.line("END")
        with self._lock:
            faulthandler.disable()
            self._f.close()
        if isinstance(sys.stdout, _Tee):
            sys.stdout = sys.stdout._stream
        if isinstance(sys.stderr, _Tee):
            sys.stderr = sys.stderr._stream
