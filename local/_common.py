import argparse
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))

from wave_rover import HttpTransport, SerialTransport  # noqa: E402


CONFIG_YAML = os.path.join(os.path.dirname(__file__), "config", "rover.yaml")


def config_http_host(default: str = "192.168.4.1") -> str:
    """The rover's address from local/config/rover.yaml (http_host), or default if it is missing."""
    try:
        with open(CONFIG_YAML, encoding="utf-8") as f:
            m = re.search(r"^http_host:\s*([^\s#]+)", f.read(), re.M)
        return m.group(1) if m else default
    except OSError:
        return default


def add_transport_args(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--serial", metavar="PORT", help="e.g. COM5 or /dev/ttyAMA0")
    g.add_argument("--http", metavar="HOST", help="e.g. 192.168.4.1")
    p.add_argument("--fast-baud", type=int, metavar="BAUD",
                   help="with --serial: ask the board for a faster line, e.g. 921600 (project firmware 2026-12-23)")


def make_transport(args):
    if not args.serial:
        return HttpTransport(args.http)
    link = SerialTransport(args.serial)
    if getattr(args, "fast_baud", None):
        got = link.fast_link(args.fast_baud)
        if got != args.fast_baud:
            print(f"serial line stayed at {got} baud (asked for {args.fast_baud})", file=sys.stderr)
    return link
