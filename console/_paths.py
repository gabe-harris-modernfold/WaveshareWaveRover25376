"""Rover Console: puts the repo's core/ (the wave_rover package), local/ (compass) and deck/ (perception, the person
tracker and the demo rover, all free of pygame) on the import path. Every module that needs one imports this first.

The console's own folder goes first and the others last: deck/ has its own theme.py, widgets.py and _paths.py, and
the console's must win. (deck/demo.py's "import _paths" then gets this file, which is fine: it wants local/ on the
path and this puts it there.)"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))
for _p in (ROOT / "deck", ROOT / "local", ROOT / "core"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))
