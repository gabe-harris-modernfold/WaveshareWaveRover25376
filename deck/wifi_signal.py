"""Rover Deck: the Steam Deck's own Wi-Fi signal, for the DATA page and the header.

The link to the rover has two radio hops when both are on the house network (Deck to router, router to rover), and
either can be the weak one. The rover reports its hop itself (T:405, link.py). This module reads the Deck's:

  /proc/net/wireless   the level in dBm, every PERIOD_S. One small file, no program to run. (SteamOS has it:
                       checked on the Deck 2026-12-22, `wlan0: 0000   39.  -71.  -256`.)
  iw dev <if> link     the band (2.4, 5 or 6 GHz) every BAND_S, and the level if /proc gave none.

A daemon thread reads and adds each level to the sensor log as channel "rssi_deck", so the UI and the link worker never
wait on it. On a system with neither source (Windows, a wired PC) it reads nothing and the thread ends at once.
"""
import math
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

PERIOD_S = 2.0               # the level is read this often
BAND_S = 20.0                # ... and the band this often (it only changes when the Deck roams)
FRESH_S = 8.0                # a reading older than this is not shown
PROC = Path("/proc/net/wireless")
# How a level reads, dBm (the usual rule of thumb for Wi-Fi): bars lit out of 4, and below WEAK_DBM a warning colour.
BARS_DBM = (-80.0, -72.0, -64.0, -55.0)
WEAK_DBM = -75.0


def bars(dbm: Optional[float]) -> int:
    """0..4 bars for a level in dBm (None: 0)."""
    return 0 if dbm is None else sum(1 for edge in BARS_DBM if dbm >= edge)


def parse_proc(text: str) -> Optional[tuple]:
    """(interface, dBm) from /proc/net/wireless, or None when no interface is listed. The level column is dBm when
    it is negative; a few old drivers give 0..255 there, which is the dBm value plus 256."""
    for line in text.splitlines()[2:]:
        name, _, rest = line.partition(":")
        cols = rest.split()
        if len(cols) < 3:
            continue
        try:
            level = float(cols[2].rstrip("."))
        except ValueError:
            continue
        if level > 0:
            level -= 256.0
        if -120.0 <= level < 0.0:
            return name.strip(), level
    return None


def parse_iw(text: str) -> tuple:
    """(dBm or None, band or "") from `iw dev <if> link`."""
    sig = re.search(r"signal:\s*(-?\d+(?:\.\d+)?)\s*dBm", text)
    freq = re.search(r"freq:\s*(\d+)", text)
    band = ""
    if freq:
        mhz = int(freq.group(1))
        band = "2.4 GHz" if mhz < 3000 else "5 GHz" if mhz < 5925 else "6 GHz"
    return (float(sig.group(1)) if sig else None), band


def interfaces() -> list:
    """The wireless interfaces by name, from /sys."""
    try:
        return sorted(p.parent.name for p in Path("/sys/class/net").glob("*/wireless"))
    except OSError:
        return []


class DeckSignal:
    def __init__(self, log, start: bool = True):
        self.log = log                    # a sensor_log.SensorLog: levels go to its "rssi_deck" channel
        self.dbm: Optional[float] = None
        self.at = 0.0
        self.band = ""                    # "6 GHz" and so on, once iw has said
        self.iface = ""
        self.source = ""                  # "proc", "iw" or "" (nothing to read here)
        self._iw_ok = True
        self._band_at = 0.0
        self._alive = True
        self._thread = None
        if start and (PROC.exists() or interfaces()):
            self._thread = threading.Thread(target=self._run, daemon=True, name="deck-signal")
            self._thread.start()

    def fresh(self, now: Optional[float] = None) -> Optional[float]:
        """The level if it was read lately, else None."""
        now = time.monotonic() if now is None else now
        return self.dbm if (self.dbm is not None and now - self.at < FRESH_S) else None

    def close(self) -> None:
        self._alive = False

    def take(self, dbm: Optional[float], now: float) -> None:
        if dbm is not None and math.isfinite(dbm):
            self.dbm, self.at = float(dbm), now
            self.log.add(now, "rssi_deck", self.dbm)

    def read(self, now: float) -> None:
        """One reading: /proc for the level, and iw now and then for the band (or for the level, without /proc)."""
        hit = None
        try:
            hit = parse_proc(PROC.read_text())
        except OSError:
            pass
        if hit:
            self.iface, self.source = hit[0], "proc"
            self.take(hit[1], now)
        if self._iw_ok and (not hit or now - self._band_at >= BAND_S):
            self._band_at = now
            iface = self.iface or next(iter(interfaces()), "")
            if not iface:
                return
            try:
                out = subprocess.run(["iw", "dev", iface, "link"], capture_output=True, text=True, timeout=2.0).stdout
            except (OSError, subprocess.SubprocessError):
                self._iw_ok = False       # no iw here: do not ask again
                return
            dbm, band = parse_iw(out)
            self.band = band
            if not hit and dbm is not None:
                self.iface, self.source = iface, "iw"
                self.take(dbm, now)

    def _run(self) -> None:
        while self._alive:
            try:
                self.read(time.monotonic())
            except Exception:  # noqa: BLE001  a reading is never worth a crash
                pass
            time.sleep(PERIOD_S)


class DemoSignal(DeckSignal):
    """A made-up Deck signal for --demo and the previews: it wanders between about -58 and -72 dBm on 5 GHz."""

    def __init__(self, log):
        super().__init__(log, start=False)
        self.band, self.source = "5 GHz", "demo"
        self._thread = threading.Thread(target=self._run, daemon=True, name="deck-signal-demo")
        self._thread.start()

    def read(self, now: float) -> None:
        self.take(round(-65.0 + 6.0 * math.sin(now / 5.0) + 1.5 * math.sin(now * 2.1)), now)

    def _run(self) -> None:
        while self._alive:
            self.read(time.monotonic())
            time.sleep(0.5)
