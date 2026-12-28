"""Rover Console: this PC's own Wi-Fi signal, as channel "rssi_pc".

The link to the rover has two radio hops on the house network (PC to router, router to rover) and either can be the
weak one; the rover reports its own. A daemon thread reads the PC's every PERIOD_S:

  Windows   `netsh wlan show interfaces`: the Rssi line where there is one (Windows 11), else the Signal per cent
            turned into dBm by the usual rule (per cent / 2 - 100), which is only a guide. Read 2026-12-28 on the
            owner's PC: "Rssi : -47", "Band : 6 GHz".
  Linux     /proc/net/wireless, as Rover Deck does (deck/wifi_signal.py).

On a wired PC, or where Windows will not show the interface without location access, it reads nothing.
"""
import re
import subprocess
import sys
import threading
import time
from typing import Optional

import _paths  # noqa: F401
from wifi_signal import PROC, parse_proc

PERIOD_S = 2.0


def parse_netsh(text: str) -> tuple:
    """(dBm or None, band or "") from `netsh wlan show interfaces`."""
    rssi = re.search(r"^\s*Rssi\s*:\s*(-\d+)", text, re.M | re.I)
    pct = re.search(r":\s*(\d{1,3})\s*%", text)
    band = re.search(r"^\s*Band\s*:\s*([\d.]+\s*GHz)", text, re.M | re.I)
    dbm = float(rssi.group(1)) if rssi else (int(pct.group(1)) / 2.0 - 100.0 if pct else None)
    return dbm, band.group(1) if band else ""


class PcSignal:
    def __init__(self, hist, start: bool = True):
        self.hist = hist
        self.dbm: Optional[float] = None
        self.at = 0.0
        self.band = ""
        self._alive = True
        if start:
            threading.Thread(target=self._run, daemon=True, name="pc-wifi").start()

    def read(self) -> Optional[float]:
        try:
            if sys.platform == "win32":
                out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True,
                                     timeout=4, creationflags=0x08000000).stdout     # no console window
                dbm, self.band = parse_netsh(out)
                return dbm
            hit = parse_proc(PROC.read_text())
            return hit[1] if hit else None
        except (OSError, subprocess.SubprocessError):
            return None

    def _run(self) -> None:
        misses = 0
        while self._alive and misses < 5:                 # nothing to read here: stop asking
            dbm = self.read()
            if dbm is None:
                misses += 1
            else:
                misses = 0
                self.dbm, self.at = dbm, time.monotonic()
                self.hist.add(self.at, "rssi_pc", dbm)
            time.sleep(PERIOD_S)

    def stop(self) -> None:
        self._alive = False
