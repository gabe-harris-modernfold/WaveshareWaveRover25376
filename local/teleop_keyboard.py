"""Keyboard teleop. W/S forward/back, A/D turn, Q/E arc, space stop, X quit.

  python local/teleop_keyboard.py --serial COM5
  python local/teleop_keyboard.py --http 192.168.4.1
"""
import argparse
import sys

from _common import add_transport_args, make_transport
from wave_rover import Rover

KEYS = {"w": (1, 0), "s": (-1, 0), "a": (0, 1), "d": (0, -1), "q": (1, 1), "e": (1, -1), " ": (0, 0)}


def getch() -> str:
    if sys.platform == "win32":
        import msvcrt
        return msvcrt.getwch()
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_transport_args(p)
    p.add_argument("--linear", type=float, default=0.4, help="m/s")
    p.add_argument("--angular", type=float, default=2.0, help="rad/s")
    args = p.parse_args()

    print(__doc__)
    with Rover(make_transport(args)) as rover:
        while True:
            k = getch().lower()
            if k in ("x", "\x03"):
                break
            if k in KEYS:
                lv, av = KEYS[k]
                rover.drive(lv * args.linear, av * args.angular)


if __name__ == "__main__":
    main()
