"""Test bot: a simulated user and AI agent that exercise the rover stack. Spec: docs/project/testbot-spec.md."""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "core"), os.path.join(_ROOT, "local"), os.path.join(_ROOT, "deck")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
