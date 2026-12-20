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


def make_transport(args):
    return SerialTransport(args.serial) if args.serial else HttpTransport(args.http)
