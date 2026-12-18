"""Floor spin sweep: ramp a spin slowly from 0 and log gyro gz, to find where the rover breaks loose and how fast it
turns at each power. Over Wi-Fi HTTP. Usage: python spin_sweep.py left|right [max_T1=0.35] [ramp_s=7] [out.csv]"""
import csv
import json
import sys
import time
import urllib.parse
import urllib.request

HOST = "192.168.4.79"


def call(cmd):
    u = f"http://{HOST}/js?json=" + urllib.parse.quote(json.dumps(cmd, separators=(",", ":")))
    body = urllib.request.urlopen(u, timeout=1.0).read().decode()
    try:
        return json.loads(body)
    except ValueError:
        return {}


def main():
    side = sys.argv[1]
    top = float(sys.argv[2]) if len(sys.argv) > 2 else 0.35
    ramp = float(sys.argv[3]) if len(sys.argv) > 3 else 7.0
    out = sys.argv[4] if len(sys.argv) > 4 else f"spin_{side}.csv"
    down = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0   # s: after the hold, ramp back down to 0 over this
    sgn = 1.0 if side == "left" else -1.0           # left = counter-clockwise = L back, R forward
    assert 0 < top <= 0.4
    rows, t0, last_cmd, x = [], time.monotonic(), -1.0, 0.0
    ang, prev = 0.0, None                            # gz integrated: stop after one turn so the power cord can't wrap
    try:
        while True:
            t = time.monotonic() - t0
            if t > ramp + 1.0 + down:                # ramp, hold the top for 1 s, then ramp down if asked
                break
            x = top * min(1.0, t / ramp) if t <= ramp + 1.0 else top * max(0.0, 1.0 - (t - ramp - 1.0) / down)
            if time.monotonic() - last_cmd >= 0.2:
                call({"T": 1, "L": round(-sgn * x, 3), "R": round(sgn * x, 3)})
                last_cmd = time.monotonic()
            m = call({"T": 126})
            if m.get("T") == 1002:
                now = time.monotonic() - t0
                if prev is not None:
                    ang += m["gz"] * (now - prev)
                prev = now
                rows.append((round(now, 3), round(x, 3), m["gz"]))
                if abs(ang) >= 360.0:
                    print(f"one turn at t={now:.2f} s, T1={x:.3f}")
                    break
    finally:
        for _ in range(3):
            try:
                call({"T": 1, "L": 0, "R": 0})
            except Exception:  # noqa: BLE001
                pass
    tail_t = time.monotonic()
    while time.monotonic() - tail_t < 1.0:          # coast-down after the stop
        m = call({"T": 126})
        if m.get("T") == 1002:
            rows.append((round(time.monotonic() - t0, 3), 0.0, m["gz"]))
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "T1", "gz_dps"])
        w.writerows(rows)
    print(f"{len(rows)} samples -> {out}")


if __name__ == "__main__":
    main()
