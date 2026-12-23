"""Round-trip times and stream rates over the rover's serial line, at 115200 baud and at a faster speed.

    python firmware/tools/serial_probe.py --port /dev/ttyAMA0 [--baud 921600] [--n 100] [--out file.json]
    python firmware/tools/serial_probe.py --port COM5 --no-reset

For the host on the UART (the Pi Zero 2 W on the 40-pin header, or a PC on the board's USB port). Sends only reads
and serial settings (T:126, T:130, T:131, T:143, T:163); never a motion command. It measures at 115200, asks the
board for --baud ({"T":163}, project firmware from 2026-12-23), measures again, and puts the line back at 115200 with
the streams off. A port or wire that cannot do the speed shows as "stayed at 115200": the board returns by itself.

--no-reset opens a USB port without resetting the ESP32. See docs/subsystems/communication/serial-link.md.
"""
import argparse
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "core"))

from wave_rover import SerialTransport, commands  # noqa: E402

PROBES = [("imu T:126", {"T": 126}, 1002), ("base T:130", {"T": 130}, 1001), ("line T:163", {"T": 163}, 1022)]


def round_trips(link: SerialTransport, n: int) -> dict:
    out = {}
    for name, cmd, reply_t in PROBES:
        times, lost = [], 0
        for _ in range(n):
            if link.request(cmd, reply_t, timeout=0.5) is None:
                lost += 1
            else:
                times.append(link.last_rtt * 1000.0)
        times.sort()
        out[name] = {"n": len(times), "lost": lost}
        if times:
            out[name].update(min=round(times[0], 2), median=round(statistics.median(times), 2),
                             p90=round(times[int(0.9 * (len(times) - 1))], 2), max=round(times[-1], 2))
    return out


def stream_rate(link: SerialTransport, frames: list, secs: float) -> dict:
    """Pushed IMU frames for secs: how many arrive a second, and the spread of the board's own sample times."""
    frames.clear()
    link.send(commands.imu_stream(10))
    time.sleep(secs)
    link.send(commands.imu_stream(0))
    time.sleep(0.2)
    stamps = [m["ms"] for m in frames if m.get("T") == 1002 and "ms" in m]
    gaps = sorted(b - a for a, b in zip(stamps, stamps[1:]))
    out = {"frames_per_s": round(len(stamps) / secs, 1)}
    if gaps:
        out.update(gap_ms_median=gaps[len(gaps) // 2], gap_ms_max=gaps[-1])
    return out


def measure(link: SerialTransport, n: int, secs: float, fast: int) -> dict:
    frames: list = []
    link.start_reader(frames.append)
    link.send(commands.echo(False))
    out = {"firmware_has_T163": link.request(commands.serial_baud(), 1022) is not None, "speeds": {}}
    for want in (commands.SERIAL_BOOT_BAUD, fast):
        if want != link.baud and not link.set_baud(want):
            out["speeds"][str(want)] = {"stayed_at": link.baud}
            continue
        out["speeds"][str(link.baud)] = {"round_trip_ms": round_trips(link, n),
                                         "imu_stream": stream_rate(link, frames, secs)}
    link.send(commands.imu_stream(0))
    link.set_baud(commands.SERIAL_BOOT_BAUD)
    out["left_at"] = link.baud
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Time the rover's serial line. Reads only; never drives a motor.")
    ap.add_argument("--port", required=True, help="e.g. /dev/ttyAMA0, /dev/ttyUSB0 or COM5")
    ap.add_argument("--baud", type=int, default=921600, choices=commands.SERIAL_BAUDS, help="the fast speed to try")
    ap.add_argument("--n", type=int, default=100, help="round trips per command")
    ap.add_argument("--secs", type=float, default=5.0, help="seconds of pushed IMU frames per speed")
    ap.add_argument("--no-reset", action="store_true", help="do not reset the ESP32 when opening a USB port")
    ap.add_argument("--out", help="save the numbers as JSON")
    args = ap.parse_args()
    link = SerialTransport(args.port, reset=not args.no_reset)
    try:
        if link.find_baud() is None:
            print("No answer to {\"T\":163} at any speed: is this the project firmware of 2026-12-23 or later?")
        result = measure(link, args.n, args.secs, args.baud)
    finally:
        link.close()
    for speed, got in result["speeds"].items():
        print(f"{speed} baud")
        if "stayed_at" in got:
            print(f"  not reached: stayed at {got['stayed_at']}")
            continue
        for name, row in got["round_trip_ms"].items():
            print(f"  {name:12s} " + "  ".join(f"{k} {v}" for k, v in row.items()))
        print(f"  pushed IMU   " + "  ".join(f"{k} {v}" for k, v in got["imu_stream"].items()))
    print(f"line left at {result['left_at']} baud")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
