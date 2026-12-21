"""Update the rover's ESP32 firmware over Wi-Fi (see firmware/wave_rover/ota_update.h).

    python firmware/tools/ota.py setkey --port COM3       # once, over USB: give the rover an update key
    python firmware/tools/ota.py status --host 192.168.4.57
    python firmware/tools/ota.py push   --host 192.168.4.57   # send firmware/build/wave_rover.ino.bin

`.\\firmware\\tools\\ota.ps1` builds first and then runs `push`. The first build with the update code still goes on
over USB (flash.ps1); every build after that can go over Wi-Fi.

The key is 32 random bytes kept in ~/.wave_rover/ota_key (outside the repo) and on the rover in NVS. It is never
printed. Each upload is signed with it (HMAC-SHA256 over a one-time nonce from the rover, the length and the
SHA-256 of the image), so the key itself never crosses Wi-Fi. The rover only takes updates on its home-network
address, not on its own access point (UGV, published password).

push: reads the rover's status, stops the wheels ({"T":1,"L":0,"R":0}), gets a nonce, uploads, waits for the
reboot, checks that the rover now runs the build that was sent (ELF SHA-256 prefix) and accepts it
({"T":157,"ok":1}). Until it is accepted the new build is on trial: if it resets before then, or never reaches the
home network within 3 min, the rover goes back to the previous build by itself.
The last host used is remembered in ~/.wave_rover/ota.json, so --host can be left off after the first time.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import http.client
import json
import secrets
import sys
import time
import urllib.parse
from pathlib import Path

FW_ROOT = Path(__file__).resolve().parent.parent
BUILD = FW_ROOT / "build"
CONF_DIR = Path.home() / ".wave_rover"
KEY_FILE = CONF_DIR / "ota_key"
CONF_FILE = CONF_DIR / "ota.json"
SIG_TAG = "wave-rover-ota1"
BAUD = 115200
BOOT_DONE = "missionPlay finished."


# ---------------------------------------------------------------- key and settings

def load_key(path: Path) -> bytes:
    if not path.exists():
        raise SystemExit(f"No update key at {path}. Run 'ota.py setkey --port COMx' over USB first.")
    key = bytes.fromhex(path.read_text().strip())
    if len(key) != 32:
        raise SystemExit(f"{path} does not hold a 32-byte key.")
    return key


def remember_host(host: str) -> None:
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    conf = json.loads(CONF_FILE.read_text()) if CONF_FILE.exists() else {}
    conf["host"] = host
    CONF_FILE.write_text(json.dumps(conf, indent=2) + "\n")


def pick_host(arg: str | None) -> str:
    if arg:
        return arg
    if CONF_FILE.exists():
        host = json.loads(CONF_FILE.read_text()).get("host")
        if host:
            return host
    raise SystemExit("Give the rover's home-network address with --host (OLED line ST:<ip>, or wifi_join.py).")


def sign(key: bytes, nonce: str, length: int, sha_hex: str, low: bool) -> str:
    msg = f"{SIG_TAG}|{nonce}|{length}|{sha_hex}|{1 if low else 0}"
    return hmac.new(key, msg.encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- HTTP

def js(host: str, cmd: dict, timeout: float = 3.0) -> dict | None:
    """One JSON command through the rover's /js endpoint; returns its reply (None for 'null')."""
    conn = http.client.HTTPConnection(host, 80, timeout=timeout)
    try:
        conn.request("GET", "/js?json=" + urllib.parse.quote(json.dumps(cmd, separators=(",", ":"))))
        body = conn.getresponse().read().decode("utf-8", "replace").strip()
    finally:
        conn.close()
    return json.loads(body) if body and body != "null" else None


def status(host: str, nonce: bool = False, timeout: float = 3.0) -> dict:
    cmd = {"T": 157, "nonce": 1} if nonce else {"T": 157}
    r = js(host, cmd, timeout)
    if not r or r.get("T") != 1016:
        raise RuntimeError(f"no T:1016 reply (got {r!r}): is this build without the update code? Flash it over USB")
    if not r.get("ok"):
        raise RuntimeError(r.get("err", "refused"))
    return r


def upload(host: str, image: bytes, query: dict, timeout: float = 180.0) -> dict:
    boundary = "----waverover" + secrets.token_hex(12)
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"firmware\"; filename=\"wave_rover.ino.bin\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    conn = http.client.HTTPConnection(host, 80, timeout=timeout)
    try:
        conn.putrequest("POST", "/update?" + urllib.parse.urlencode(query))
        conn.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        conn.putheader("Content-Length", str(len(head) + len(image) + len(tail)))
        conn.endheaders()
        conn.send(head)
        sent, step, t0 = 0, 16384, time.time()
        while sent < len(image):
            conn.send(image[sent:sent + step])
            sent += min(step, len(image) - sent)
            print(f"\r  sent {sent * 100 // len(image):3d} %  ({sent / 1024 / max(time.time() - t0, 1e-3):.0f} KB/s)",
                  end="", flush=True)
        conn.send(tail)
        print()
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", "replace").strip()
    finally:
        conn.close()
    try:
        return json.loads(body)
    except ValueError:
        return {"ok": 0, "err": f"HTTP {resp.status}: {body[:200]}"}


# ---------------------------------------------------------------- commands

def cmd_setkey(args) -> int:
    import serial  # pyserial; only this command needs it

    path = Path(args.key_file)
    if path.exists() and not args.new:
        key = load_key(path)
        print(f"Using the existing key in {path} (--new makes a fresh one; other rovers keep the old one).")
    else:
        key = secrets.token_bytes(32)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key.hex() + "\n")
        print(f"New key written to {path}.")

    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = args.port, BAUD, 0.2
    ser.dtr = False
    ser.rts = False
    ser.open()
    try:
        seen, end = "", time.time() + 2.0
        while time.time() < end:
            seen += ser.read(4096).decode("utf-8", "replace")
        if seen.strip() and BOOT_DONE not in seen:   # the port open rebooted it: wait for setup() to end
            end = time.time() + 30.0
            while BOOT_DONE not in seen and time.time() < end:
                seen += ser.read(4096).decode("utf-8", "replace")
        ser.reset_input_buffer()
        ser.write((json.dumps({"T": 157, "key": key.hex()}) + "\n").encode())
        ser.flush()
        reply, end = None, time.time() + 3.0
        buf = ""
        while time.time() < end and reply is None:
            buf += ser.read(4096).decode("utf-8", "replace")
            for line in buf.splitlines():   # the firmware echo repeats the command, key included: never print it
                if line.startswith('{"T":1016'):
                    try:
                        reply = json.loads(line)
                    except ValueError:
                        pass
    finally:
        ser.close()
    if not reply:
        print("No T:1016 reply. Does the rover run a build with the update code (flash.ps1 first)?")
        return 2
    if not reply.get("ok") or not reply.get("key"):
        print("Refused:", reply.get("err", reply))
        return 2
    print(f"Rover {args.port} has the key. Build {reply.get('build')} ({reply.get('part')}, {reply.get('state')}).")
    if args.host:
        remember_host(args.host)
    return 0


def cmd_status(args) -> int:
    host = pick_host(args.host)
    r = status(host)
    print(json.dumps(r, indent=2))
    remember_host(host)
    return 0


def wait_back(host: str, limit_s: float) -> dict | None:
    """Poll {"T":157} until the rover answers from a fresh boot (its uptime is shorter than our wait)."""
    t0 = time.time()
    time.sleep(3.0)
    while time.time() - t0 < limit_s:
        try:
            r = status(host, timeout=1.5)
            if r.get("up", 1e9) <= time.time() - t0 + 2:
                return r
        except (OSError, RuntimeError, ValueError, http.client.HTTPException):
            pass
        time.sleep(1.0)
    return None


def cmd_push(args) -> int:
    host = pick_host(args.host)
    key = load_key(Path(args.key_file))
    image = Path(args.bin).read_bytes()
    elf_sha = hashlib.sha256(Path(args.elf).read_bytes()).hexdigest()
    sha = hashlib.sha256(image).hexdigest()
    if image[:1] != b"\xe9":
        raise SystemExit(f"{args.bin} is not an ESP32 app image.")

    before = status(host)
    print(f"Rover {host}: build {before['build']} ({before['part']}, {before['state']}), elf {before['elf']}")
    print(f"Sending:    {len(image):,} bytes, elf {elf_sha[:16]}, slot {before['slot']:,} bytes "
          f"({len(image) * 100 / max(before['slot'], 1):.0f} % full)")
    if len(image) > before["slot"]:
        raise SystemExit("The image does not fit the update slot. A bigger partition table needs one USB flash.")
    if not before.get("key"):
        raise SystemExit("The rover has no update key. Run 'ota.py setkey --port COMx' over USB.")
    if not before.get("sta"):
        raise SystemExit("The rover reports no home-network link; updates are refused over its own access point.")
    if before["elf"] == elf_sha[:16] and not args.force:
        print("The rover already runs this build. Nothing sent (--force sends it anyway).")
        remember_host(host)
        return 0
    if before["state"] == "pending":
        # The slot we are about to overwrite holds the rover's fallback. It answers over Wi-Fi, so accept it first.
        status_ok = js(host, {"T": 157, "ok": 1})
        print(f"Accepted the build on trial first (state now {status_ok and status_ok.get('state')}).")

    js(host, {"T": 1, "L": 0, "R": 0})   # stop; the rover refuses while a drive command is in force
    time.sleep(0.2)
    nonce = status(host, nonce=True)["nonce"]
    query = {"len": len(image), "sha": sha, "sig": sign(key, nonce, len(image), sha, args.low)}
    if args.low:
        query["low"] = 1
    t0 = time.time()
    r = upload(host, image, query)
    if not r.get("ok"):
        print(f"Update refused: {r.get('err', r)}. The rover still runs build {before['build']}.")
        return 2
    print(f"Written in {time.time() - t0:.1f} s; the rover is rebooting ...")

    after = wait_back(host, args.wait)
    if not after:
        print(f"No answer within {args.wait:.0f} s. If the new build never reaches the home network it rolls back "
              "by itself after 3 min; check with 'ota.py status', or over USB.")
        return 3
    if after["elf"] != elf_sha[:16]:
        print(f"The rover came back on elf {after['elf']}, not the build sent ({elf_sha[:16]}): it rolled back.")
        return 3
    if args.no_accept:
        print(f"Running build {after['build']} on trial ({after['state']}); not accepted (--no-accept).")
    else:
        acc = js(host, {"T": 157, "ok": 1}) or {}
        print(f"Running build {after['build']} ({after['part']}), state {acc.get('state', '?')}. "
              f"{time.time() - t0:.0f} s in all.")
    remember_host(host)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--key-file", default=str(KEY_FILE))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("setkey", help="give the rover the update key, over USB serial")
    p.add_argument("--port", required=True)
    p.add_argument("--new", action="store_true", help="make a fresh key even if one exists")
    p.add_argument("--host", help="also remember this address for status/push")
    p.set_defaults(fn=cmd_setkey)

    p = sub.add_parser("status", help="build, slot and trial state")
    p.add_argument("--host")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("push", help="send a build over Wi-Fi")
    p.add_argument("--host")
    p.add_argument("--bin", default=str(BUILD / "wave_rover.ino.bin"))
    p.add_argument("--elf", default=str(BUILD / "wave_rover.ino.elf"))
    p.add_argument("--low", action="store_true", help="allow it below 10 V (bench power without cells)")
    p.add_argument("--force", action="store_true", help="send even if the rover already runs this build")
    p.add_argument("--no-accept", action="store_true", help="leave the new build on trial")
    p.add_argument("--wait", type=float, default=90.0, help="seconds to wait for the reboot")
    p.set_defaults(fn=cmd_push)

    args = ap.parse_args()
    try:
        return args.fn(args)
    except (OSError, RuntimeError, http.client.HTTPException) as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
