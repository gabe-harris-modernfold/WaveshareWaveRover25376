import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))

from wave_rover import HttpTransport, SerialTransport  # noqa: E402


def add_transport_args(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--serial", metavar="PORT", help="e.g. COM5 or /dev/ttyAMA0")
    g.add_argument("--http", metavar="HOST", help="e.g. 192.168.4.1")


def make_transport(args):
    return SerialTransport(args.serial) if args.serial else HttpTransport(args.http)
