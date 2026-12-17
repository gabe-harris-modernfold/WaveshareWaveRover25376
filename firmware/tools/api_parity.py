"""JSON API parity check for the ESP32 firmware over USB serial.

Capture how a firmware answers a fixed set of SAFE probes, then compare two captures (for example the stock
firmware before a flash and the project build after it).

    python firmware/tools/api_parity.py capture --port COM3 --out firmware/backups/api-stock.json
    python firmware/tools/api_parity.py compare firmware/backups/api-stock.json firmware/backups/api-new.json

Probes only read state, send zero-speed motion, toggle the feedback stream on and back off, and send bad input.
Nothing writes flash, changes Wi-Fi, moves a servo or drives a motor. Captures can contain Wi-Fi credentials
(T:405), so keep them in firmware/backups/ (git-ignored).
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import serial  # pyserial

BAUD = 115200
BOOT_DONE = "missionPlay finished."  # last setup() line of the v0.9 firmware
BOOT_TIMEOUT_S = 30.0

# (name, line to send, listen seconds, compare: "exact" values or "shape" only)
PROBES = [
    ("base_feedback", '{"T":130}', 0.6, "shape"),
    ("imu_data", '{"T":126}', 0.6, "shape"),
    ("imu_offset", '{"T":128}', 0.6, "exact"),
    ("spd_rate", '{"T":139}', 0.6, "exact"),
    ("wifi_info", '{"T":405}', 0.8, "exact"),
    ("mac_address", '{"T":302}', 0.6, "exact"),
    ("scan_files", '{"T":200}', 1.0, "exact"),
    ("free_flash", '{"T":601}', 0.8, "exact"),
    ("boot_mission", '{"T":602}', 0.8, "exact"),
    ("speed_ctrl_zero", '{"T":1,"L":0,"R":0}', 0.6, "exact"),
    ("ros_ctrl_zero", '{"T":13,"X":0,"Z":0}', 0.6, "exact"),
    ("unknown_cmd", '{"T":9999}', 0.6, "exact"),
    ("malformed_json", '{"T":130', 0.6, "exact"),
]


def open_port(port: str) -> serial.Serial:
    # DTR/RTS low before opening, so the auto-download circuit neither resets the chip nor holds IO0.
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, BAUD, 0.05
    s.dtr = False
    s.rts = False
    s.open()
    return s


def read_for(s: serial.Serial, seconds: float) -> list[str]:
    buf = b""
    end = time.time() + seconds
    while time.time() < end:
        buf += s.read(4096)
    return [ln.strip() for ln in buf.decode("utf-8", "replace").splitlines() if ln.strip()]


def parse(lines: list[str], sent: str | None = None) -> dict:
    frames, text = [], []
    for ln in lines:
        if sent is not None and ln == sent.strip():
            text.append(f"<echo> {ln}")
            continue
        try:
            obj = json.loads(ln)
            frames.append(obj) if isinstance(obj, dict) else text.append(ln)
        except ValueError:
            text.append(ln)
    return {"frames": frames, "text": text}


def capture(port: str, out: str) -> None:
    result: dict = {"port": port, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "probes": {}}
    with open_port(port) as s:
        # Boot log: pulse EN through RTS (DTR stays low so IO0 is high: normal boot).
        s.rts = True
        time.sleep(0.15)
        s.rts = False
        # The stock setup() scans the servo bus, starts Wi-Fi and plays boot.mission (about 10 s);
        # commands sent before it ends are lost. Wait for its last line, then a short settle.
        boot: list[str] = []
        t0 = time.time()
        while time.time() - t0 < BOOT_TIMEOUT_S:
            boot += read_for(s, 0.5)
            if any(BOOT_DONE in ln for ln in boot):
                boot += read_for(s, 1.0)
                break
        result["boot_log"] = boot
        result["boot_seconds"] = round(time.time() - t0, 1)
        done = any(BOOT_DONE in ln for ln in boot)
        print(f"boot log: {len(boot)} lines, {result['boot_seconds']} s, "
              f"{'finished' if done else 'NO ' + BOOT_DONE + ' marker (timed out)'}")

        for name, cmd, wait, _ in PROBES:
            s.reset_input_buffer()
            s.write((cmd + "\n").encode())
            got = parse(read_for(s, wait), cmd)
            result["probes"][name] = {"sent": cmd, **got}
            print(f"{name:16s} {cmd:28s} -> {len(got['frames'])} frame(s), {len(got['text'])} text line(s)")

        # Feedback stream: on for 2 s, then off, then confirm silence.
        s.reset_input_buffer()
        s.write(b'{"T":131,"cmd":1}\n')
        t0 = time.time()
        on = parse(read_for(s, 2.0), '{"T":131,"cmd":1}')
        dur = time.time() - t0
        s.write(b'{"T":131,"cmd":0}\n')
        time.sleep(0.3)
        s.reset_input_buffer()
        after = parse(read_for(s, 1.0))
        fb = [f for f in on["frames"] if f.get("T") == 1001]
        result["stream"] = {
            "frames_2s": len(fb),
            "rate_hz": round(len(fb) / dur, 1),
            "sample": fb[0] if fb else None,
            "frames_after_off": len(after["frames"]),
        }
        print(f"stream: {len(fb)} T:1001 frames in {dur:.1f} s, {len(after['frames'])} after cmd:0")

    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"written {out}")


def shape(frames: list[dict]) -> list:
    return [(f.get("T"), sorted((k, type(v).__name__) for k, v in f.items())) for f in frames]


def superset_keys(fa: list[dict], fb: list[dict]) -> list[str]:
    """Keys B adds, if B's frames keep every key of A's with the same type and T; else []."""
    if len(fa) != len(fb) or not fa:
        return []
    added: list[str] = []
    for a, b in zip(fa, fb):
        if a.get("T") != b.get("T") or any(k not in b or type(b[k]) is not type(v) for k, v in a.items()):
            return []
        added += [k for k in b if k not in a]
    return added


def compare(a_path: str, b_path: str) -> int:
    a, b = (json.load(open(p, encoding="utf-8")) for p in (a_path, b_path))
    fails = 0
    print(f"A = {a_path} ({a['time']})\nB = {b_path} ({b['time']})\n")
    for name, cmd, _, mode in PROBES:
        pa, pb = a["probes"].get(name), b["probes"].get(name)
        if pa is None or pb is None:
            print(f"SKIP  {name}: missing in one capture")
            continue
        same_shape = shape(pa["frames"]) == shape(pb["frames"])
        added = superset_keys(pa["frames"], pb["frames"])
        # Exact probes also print plain text (MAC, flash stats, file names), so that has to match too.
        same_vals = pa["frames"] == pb["frames"] and (mode == "shape" or pa["text"] == pb["text"])
        # B may add keys (old clients ignore them) only on live-value probes; it may never drop or retype one.
        ok = (same_shape and (same_vals or mode == "shape")) or (mode == "shape" and added)
        fails += not ok
        tag = "PASS" if ok else "FAIL"
        detail = ("identical" if same_vals else "same shape, live values differ" if same_shape
                  else f"compatible, adds {', '.join(added)}" if ok else "SHAPE DIFFERS")
        print(f"{tag}  {name:16s} {cmd:28s} {detail}")
        if not ok:
            print(f"        A: {pa['frames']}\n        B: {pb['frames']}")
        if pa["text"] != pb["text"]:
            print(f"        note: text lines differ\n        A: {pa['text']}\n        B: {pb['text']}")

    sa, sb = a["stream"], b["stream"]
    s_shape = shape([sa["sample"]] if sa["sample"] else []) == shape([sb["sample"]] if sb["sample"] else [])
    # A faster stream is fine (shorter frames on a baud-limited link); more than 30 % slower is a regression.
    rate_ok = sa["rate_hz"] and sb["rate_hz"] >= 0.7 * sa["rate_hz"]
    off_ok = sa["frames_after_off"] == sb["frames_after_off"] == 0
    ok = s_shape and rate_ok and off_ok
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  stream T:131      rate {sa['rate_hz']} -> {sb['rate_hz']} Hz, "
          f"frame shape {'same' if s_shape else 'DIFFERS'}, stops on cmd:0 {'yes' if off_ok else 'NO'}")

    ba, bb = a["boot_log"], b["boot_log"]
    print(f"INFO  boot log        {len(ba)} -> {len(bb)} lines")
    only_a = [ln for ln in ba if ln not in bb]
    only_b = [ln for ln in bb if ln not in ba]
    for ln in only_a[:15]:
        print(f"        - {ln}")
    for ln in only_b[:15]:
        print(f"        + {ln}")
    print(f"\n{'PARITY OK' if not fails else f'{fails} PARITY FAILURE(S)'}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--port", required=True)
    c.add_argument("--out", required=True)
    d = sub.add_parser("compare")
    d.add_argument("a")
    d.add_argument("b")
    args = ap.parse_args()
    if args.cmd == "capture":
        capture(args.port, args.out)
        return 0
    return compare(args.a, args.b)


if __name__ == "__main__":
    sys.exit(main())
