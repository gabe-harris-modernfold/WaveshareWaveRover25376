"""Rover Deck: puts the repo's core/ (the wave_rover package) and local/ (gamepad_map, compass) on the import path.
Every module of the app that needs either imports this first."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "local", ROOT / "core"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
