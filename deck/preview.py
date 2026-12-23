"""A picture of a Rover Deck page, with no rover, no Steam Deck and no installed copy touched.

    python deck/preview.py out.png                         # the SCOPE page in the demo room
    python deck/preview.py out.png --page tof              # ... with the ToF DEPTH card opened out
    python deck/preview.py out.png --page scan             # ... after a scan spin of the demo room
    python deck/preview.py out.png --page track            # ... with the tracking spin switched on (CONTACT card)
    python deck/preview.py out.png --page rec              # the RECORDINGS page playing a made-up recording
    python deck/preview.py out.png --page recording        # ... and with a recording running (LIVE VIEW)
    python deck/preview.py out.png --page tof --tof real1  # a ToF frame recorded off the rover, in place of the demo's
    python deck/preview.py out.png --tof frame.json        # your own: a JSON list of 64 mm, as the rover sends them

It runs the real app headless against its demo rover (rover_deck.py --demo --shot), so the picture is what the Deck
would draw. It needs pygame-ce and numpy (local/requirements-gamepad.txt). Settings are read from and written to a
throwaway file, never ~/.config/wave-rover/deck.json. See docs/guides/rover-deck.md.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# ToF frames read off the rover on 2026-12-20 ({"T":130} over Wi-Fi), in the order it sends them (the app turns them
# with TOF_FLIP). Where the rover stood is not recorded ⚠️: real1 from the morning's diagnostics report (on its
# cells), real2 from the afternoon (on USB power, probably on a desk: the left of the frame reads past the floor).
FRAMES = {
    "real1": [127, 108, 95, 116, 155, 174, 189, 196, 124, 58, 64, 47, 154, 251, 264, 291,
              4000, 22, 4000, 4000, 4000, 4000, 396, 384, 4000, 4000, 4000, 4000, 951, 1086, 387, 376,
              4000, 4000, 4000, 4000, 4000, 1077, 936, 376, 4000, 4000, 4000, 4000, 693, 1074, 912, 374,
              4000, 4000, 0, 0, 4000, 1061, 907, 353, 4000, 7, 0, 4000, 4000, 1078, 886, 356],
    "real2": [148, 143, 133, 148, 167, 174, 187, 203, 168, 83, 56, 46, 78, 116, 551, 516,
              4000, 60, 80, 489, 479, 294, 432, 582, 4000, 4000, 576, 565, 550, 510, 619, 4000,
              4000, 4000, 4000, 597, 606, 4000, 4000, 1456, 4000, 4000, 4000, 646, 627, 395, 4000, 4000,
              4000, 4000, 39, 22, 604, 4000, 4000, 4000, 4000, 13, 25, 602, 584, 4000, 4000, 4000],
}
PAGES = ("main", "settings", "nolink", "warning", "stopped", "usbpower", "adapter", "data", "scope", "tof", "scan", "track", "rec", "recording")


def tof_frame(name: str) -> list:
    """A recorded frame by name, or the 64 numbers in a JSON file."""
    d = FRAMES.get(name)
    if d is None:
        d = json.loads(Path(name).read_text())
        d = d.get("tof", d).get("d", d) if isinstance(d, dict) else d
    if not (isinstance(d, list) and len(d) == 64):
        sys.exit(f"{name}: not a frame of 64 numbers")
    return list(d)


def main() -> None:
    ap = argparse.ArgumentParser(description="Render one Rover Deck page to a PNG, headless.")
    ap.add_argument("png")
    ap.add_argument("--page", default="scope", choices=PAGES)
    ap.add_argument("--tof", metavar="NAME|JSON", help=f"a recorded ToF frame ({', '.join(FRAMES)}) or a JSON file")
    args = ap.parse_args()
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    sys.path.insert(0, str(HERE))
    import perception as pc
    import rover_deck as rd
    rd.CONFIG_PATH = Path(tempfile.mkdtemp(prefix="rover-deck-preview-")) / "deck.json"
    if args.tof:
        frame, demo = tof_frame(args.tof), pc.demo_scene

        def scene(t: float, mode: int = 1, yaw: float = 30.0) -> dict:
            return dict(demo(t, mode, yaw), tof={"d": list(frame)})

        pc.demo_scene = scene
    sys.argv = ["rover_deck.py", "--demo", "--shot", args.png, "--scenario", args.page]
    rd.main()


if __name__ == "__main__":
    main()
