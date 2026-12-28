"""Rover Console: what the JD eyes are showing, drawn from the emote engine itself.

The board reports which emote is on and why ({"T":154} -> T:1013), not the 18 LEDs' colours. So the picture is
worked out here: firmware/eyes_sim runs the firmware's own emote engine (eyes_emote.h, compiled unchanged for the
PC) and this plays the frames it gives for the emote the board names. It is the same engine with the same emote,
but not the same moment: glances, blinks and sparkles are random, so the real eyes and the picture differ in
detail, and a blend from one emote into the next is not shown. The LED levels are the firmware's (0 to 7 per
colour); how bright each level really is behind the hood is not measured.

The frames come from a small program (firmware/eyes_sim/build/eyes_sim) built by
`python firmware/eyes_sim/eyes_sim.py sheet`. If it is not there and cannot be built, `available` is False and the
console draws no eyes.
"""
import subprocess
import sys
import threading
from typing import Optional

from _paths import ROOT

SIM_DIR = ROOT / "firmware" / "eyes_sim"
SECONDS = 16.0                # of each emote, played round and round
TICK_S = 0.04                 # the engine's own step
SEED = 7
NAMES = ("none calm happy excited love curious thinking scanning focused surprised startled wary frustrated angry "
         "sad sleepy asleep dizzy tired confused determined alarmed sparkle").split()   # EMO_NAME in eyes_emote.h


class EyeSim:
    def __init__(self):
        self._lock = threading.Lock()
        self._frames: dict = {}          # emote id -> [(18 x (r, g, b) levels 0-7, light mA)], or None while loading
        self.available: Optional[bool] = None    # None: not tried yet
        self.error = ""

    def _load(self, e: int) -> None:
        try:
            if str(SIM_DIR) not in sys.path:
                sys.path.insert(0, str(SIM_DIR))
            import eyes_sim as es
            exe = es.build()                               # only builds when the engine changed (needs a compiler)
            flags = 0x08000000 if sys.platform == "win32" else 0
            out = subprocess.run([str(exe), "emote", str(e), str(SECONDS), str(SEED)], capture_output=True,
                                 text=True, check=True, timeout=30, creationflags=flags).stdout
            frames = []
            for line in out.splitlines():
                _, _, digits, _, ma, _, _ = line.split(None, 6)
                frames.append(([tuple(int(d) for d in digits[3 * i:3 * i + 3]) for i in range(18)], int(ma)))
            with self._lock:
                self._frames[e] = frames
            self.available = True
        except (SystemExit, Exception) as err:  # noqa: BLE001  no compiler, no program: no picture
            self.available, self.error = False, str(err) or err.__class__.__name__
            with self._lock:
                self._frames.pop(e, None)

    def frames(self, e) -> Optional[list]:
        """The emote's frames, or None while they are being worked out (and when there is no simulator)."""
        if not isinstance(e, int) or not 1 <= e <= 22 or self.available is False:
            return None
        with self._lock:
            if e in self._frames:
                return self._frames[e]
            self._frames[e] = None
        threading.Thread(target=self._load, args=(e,), daemon=True, name=f"eyes-{e}").start()
        return None

    def frame(self, e, t: float) -> Optional[tuple]:
        """(LED levels, light mA) of emote e, t seconds after it came on (it loops after SECONDS)."""
        fr = self.frames(e)
        if not fr:
            return None
        return fr[int(t / TICK_S) % len(fr)]


def level_rgb(c: tuple, bright: float = 1.0) -> tuple:
    """Screen colour for LED levels 0-7 (the simulator's curve: level 1 is clearly lit, as on an LED)."""
    return tuple(int(round(255 * (v / 7.0) ** 0.55 * bright)) if v else 0 for v in c)
