"""Live view of the P1 sensors streamed in T:1001 (project firmware, {"T":152}).

  python local/sensor_view.py --serial COM3
  python local/sensor_view.py --serial COM3 --tof 200 --amg 200 --as 1000 --rad 100 --fbms 50

Turns the background reads and the T:1001 stream on, draws the ToF and thermal grids, the spectral channels and the
radar in the terminal, and on Ctrl+C turns the reads and the stream off again and restores the T:1001 extra delay to 0.
The port is opened with DTR/RTS low so the ESP32 is not reset.
"""
import argparse
import json
import os
import re
import shutil
import sys
import time

import serial  # pyserial

ESC = "\x1b["


def c_to_f(c):
    return c * 9 / 5 + 32


def heat(v, lo, hi):
    """256-colour background for v between lo (blue) and hi (red)."""
    if hi <= lo:
        hi = lo + 1
    x = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    ramp = [17, 19, 21, 27, 33, 39, 45, 49, 48, 82, 118, 154, 190, 226, 220, 214, 208, 202, 196]
    return ramp[int(x * (len(ramp) - 1))]


def grid(title, vals, fmt, lo, hi, width=6):
    out = [title]
    if not vals or len(vals) != 64:
        return out + ["  (no reading yet)"] + [""] * 7
    for r in range(8):
        row = "  "
        for c in range(8):
            v = vals[r * 8 + c]
            bg = heat(v, lo, hi)
            fg = 16 if bg in (48, 82, 118, 154, 190, 226, 220, 214, 208) else 231
            row += f"{ESC}48;5;{bg}m{ESC}38;5;{fg}m{fmt(v):>{width - 1}} {ESC}0m"
        out.append(row)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--serial", required=True, metavar="PORT")
    p.add_argument("--tof", type=int, default=200, help="ToF interval ms (0 off)")
    p.add_argument("--amg", type=int, default=200, help="thermal interval ms (0 off)")
    p.add_argument("--as", dest="as7341", type=int, default=1000, help="spectral interval ms (0 off)")
    p.add_argument("--rad", type=int, default=100, help="radar interval ms (0 off)")
    p.add_argument("--seconds", type=float, default=0, help="stop after this many seconds (0 = until Ctrl+C)")
    p.add_argument("--fbms", type=int, default=50, help="T:1001 extra delay ms (T:142), keeps the link from filling")
    args = p.parse_args()

    os.system("")  # turn on ANSI colours in the Windows console
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = args.serial, 115200, 0.05
    s.dtr = False
    s.rts = False
    s.open()

    def send(cmd):
        s.write((json.dumps(cmd, separators=(",", ":")) + "\n").encode())
        time.sleep(0.05)

    send({"T": 142, "cmd": args.fbms})
    send({"T": 152, "tof": args.tof, "amg": args.amg, "as": args.as7341, "rad": args.rad})
    send({"T": 131, "cmd": 1})

    last = {}            # latest reading per sensor
    stamp = {}           # time of the latest reading per sensor
    count = {k: 0 for k in ("tof", "amg", "as", "rad")}
    errs = {k: 0 for k in count}
    base = {}
    nbase = 0
    t_start = time.time()
    buf = b""
    next_draw = 0.0
    print(f"{ESC}2J", end="")
    try:
        while True:
            buf += s.read(s.in_waiting or 1)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("T") == 1001:
                    nbase += 1
                    base = msg
                    for k in count:
                        if k in msg:
                            if "err" in msg[k]:
                                errs[k] += 1
                            else:
                                last[k] = msg[k]
                                stamp[k] = time.time()
                                count[k] += 1
            now = time.time()
            if args.seconds and now - t_start > args.seconds:
                break
            if now < next_draw:
                continue
            next_draw = now + 0.2
            el = max(now - t_start, 1e-6)

            def age(k):
                return f"{(now - stamp[k]) * 1000:5.0f} ms ago" if k in stamp else "      never"

            lines = [f"{ESC}1mWAVE ROVER P1 sensors{ESC}0m  {el:4.0f} s  T:1001 {nbase / el:4.1f}/s  "
                     f"battery {base.get('v', 0):.2f} V  roll {base.get('r', 0):5.1f}  pitch {base.get('p', 0):5.1f}"
                     f"  (Ctrl+C stops)"]
            lines.append("  ".join(f"{name} {count[k] / el:4.1f}/s {age(k)}{f' ERR {errs[k]}' if errs[k] else ''}"
                                   for k, name in (("tof", "ToF"), ("amg", "thermal"), ("as", "spectral"),
                                                   ("rad", "radar"))))
            tof = last.get("tof", {}).get("d")
            near = [v for v in (tof or []) if v < 4000]
            g1 = grid(f"ToF mm, - = no target, nearest {min(near) if near else '-'}", tof,
                      lambda v: "-" if v >= 4000 else str(v), 0, 2000)
            th = last.get("amg", {})
            t = [c_to_f(v) for v in th["t"]] if th.get("t") else None  # firmware sends °C
            g2 = grid(f"thermal F, board {c_to_f(th.get('th', 0)):.1f}, "
                      f"min {min(t) if t else 0:.1f} max {max(t) if t else 0:.1f}", t,
                      lambda v: f"{v:.1f}", min(t) if t else 0, max(t) if t else 1)
            for a, b in zip(g1, g2):
                lines.append(a + " " * max(52 - len(re.sub(r"\x1b\[[0-9;]*m", "", a)), 2) + b)
            sp = last.get("as")
            chans = (("F1", "415"), ("F2", "445"), ("F3", "480"), ("F4", "515"), ("F5", "555"),
                     ("F6", "590"), ("F7", "630"), ("F8", "680"), ("clr", "clr"), ("nir", "NIR"))
            if sp:
                mx = sp.get("max", 18000)
                blocks = " .:-=+*#%@"
                lines.append("spectral nm " + "".join(f"{nm:>7s}" for _, nm in chans) +
                             f"   gain {sp.get('g')}{'  SATURATED' if sp.get('sat') else ''}")
                lines.append("     counts " + "".join(f"{sp.get(ch, 0):>6d}{blocks[min(9, int(10 * sp.get(ch, 0) / mx))]}"
                                                   for ch, _ in chans))
            else:
                lines += ["spectral  (no reading yet)", ""]
            rd = last.get("rad")
            if not rd:
                lines.append("radar  (no reading yet)")
            elif rd.get("mode") == 0:
                lines.append(f"radar  presence mode: {'PRESENT' if rd.get('pres') else 'nobody'}")
            elif rd.get("n") == 1:
                lines.append(f"radar  target {rd['range']:.2f} m  speed {rd['speed']:+.2f} m/s "
                             f"({'approaching' if rd['speed'] < 0 else 'leaving' if rd['speed'] > 0 else 'still'})"
                             f"  energy {rd['energy']}")
            else:
                lines.append(f"radar  speed mode, no target")
            rows = shutil.get_terminal_size((120, 40)).lines - 1
            lines = lines[:max(rows, 1)]
            sys.stdout.write(f"{ESC}H" + "\n".join(l + f"{ESC}K" for l in lines) + f"\n{ESC}J")
            sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        send({"T": 152, "tof": 0, "amg": 0, "as": 0, "rad": 0})
        send({"T": 131, "cmd": 0})
        send({"T": 142, "cmd": 0})
        s.close()
        print("\nSensor reads and T:1001 stream turned off.")


if __name__ == "__main__":
    main()
