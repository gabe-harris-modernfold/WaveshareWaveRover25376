"""Send raw JSON commands to the rover, or listen to its feedback.

  python local/cli.py --serial COM5 '{"T":126}'
  python local/cli.py --serial COM5 --listen
"""
import argparse
import json
import time

from _common import add_transport_args, make_transport


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_transport_args(p)
    p.add_argument("json", nargs="*", help="one or more JSON commands")
    p.add_argument("--listen", action="store_true", help="print feedback until Ctrl+C")
    p.add_argument("--wait", type=float, default=0.5, help="seconds to wait for replies")
    args = p.parse_args()

    t = make_transport(args)
    t.start_reader(lambda m: print(json.dumps(m)))
    try:
        for s in args.json:
            t.send(json.loads(s))
        if args.listen:
            while True:
                time.sleep(1)
        time.sleep(args.wait)
    except KeyboardInterrupt:
        pass
    finally:
        t.close()


if __name__ == "__main__":
    main()
