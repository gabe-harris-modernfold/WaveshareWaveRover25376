"""Join the rover to your home Wi-Fi over USB serial, so Rover Deck can reach it on the home network.

    python firmware/tools/wifi_join.py --port COM3

You type the network name and password at the prompt; the password is not echoed, not printed and not saved
anywhere on the PC. The script sends one T:407 command: the ESP32 keeps its own access point (UGV) and joins
your network as well (mode 3, AP+STA), saves both to /wifiConfig.json in its flash and reconnects on every boot.
If the join fails (wrong password, 5 GHz-only network) the firmware falls back to its own access point after 15 s,
and USB keeps working either way, so running this again fixes it.

One command, not T:403 then T:401: the v0.9 firmware keeps the network name and password as pointers into the
receive buffer (wifi_ctrl.h `const char* sta_ssid`), so a second command overwrites them before T:401 saves.
T:407 connects and saves inside the same call. Nothing here drives a motor.
"""
from __future__ import annotations

import argparse
import getpass
import json
import re
import sys
import time

import serial  # pyserial

BAUD = 115200
BOOT_DONE = "missionPlay finished."
JOIN_WAIT_S = 25.0  # firmware gives up after 15 s, plus margin


def mask(text: str, secrets: list) -> str:
    text = re.sub(r'("(?:ap_|sta_)?password"\s*:\s*")[^"]*', r"\1***", text)
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


def open_quiet(port: str) -> serial.Serial:
    """Open without pulsing DTR/RTS where the driver allows; if the board rebooted anyway, wait for setup() to end."""
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = port, BAUD, 0.2
    ser.dtr = False
    ser.rts = False
    ser.open()
    seen, end = "", time.time() + 2.0
    while time.time() < end:
        seen += ser.read(4096).decode("utf-8", "replace")
    if seen.strip() and BOOT_DONE not in seen:
        end = time.time() + 30.0
        while BOOT_DONE not in seen and time.time() < end:
            seen += ser.read(4096).decode("utf-8", "replace")
    ser.reset_input_buffer()
    return ser


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="COM3")
    ap.add_argument("--ap-ssid", default="UGV", help="the rover's own access point name (firmware default UGV)")
    ap.add_argument("--ap-password", default="12345678", help="its password (firmware default 12345678)")
    args = ap.parse_args()

    ssid = input("Home Wi-Fi name (2.4 GHz): ").strip()
    if not ssid:
        print("No network name given; nothing sent.")
        return 1
    pw = getpass.getpass("Home Wi-Fi password (not shown): ")
    if pw and not 8 <= len(pw) <= 63:
        print("A WPA password is 8 to 63 characters; nothing sent.")
        return 1

    cmd = {"T": 407, "mode": 3, "ap_ssid": args.ap_ssid, "ap_password": args.ap_password,
           "sta_ssid": ssid, "sta_password": pw}
    secrets = [pw, args.ap_password]
    with open_quiet(args.port) as ser:
        print(f"Sending the join command to {args.port}; the rover tries for up to 15 s ...")
        ser.write((json.dumps(cmd) + "\n").encode())
        ser.flush()
        buf, ip, ok, end = "", None, None, time.time() + JOIN_WAIT_S
        while time.time() < end and ok is None:
            buf += ser.read(4096).decode("utf-8", "replace")
            if "STA connection succeed" in buf:
                ok = True
            elif "STA connection timeout" in buf:
                ok = False
        time.sleep(0.5)
        buf += ser.read(4096).decode("utf-8", "replace")
        for line in buf.splitlines():
            if line.strip() and not line.startswith("<echo>"):  # the echo repeats the command, password included
                print("  rover:", mask(line.strip(), secrets))
        m = re.search(r"IP: (\d+\.\d+\.\d+\.\d+)", buf)
        ip = m.group(1) if m else None
        if ok and not ip:
            ser.write(b'{"T":405}\n')
            time.sleep(0.8)
            m = re.search(r'"ip"\s*:\s*"(\d+\.\d+\.\d+\.\d+)"', ser.read(4096).decode("utf-8", "replace"))
            ip = m.group(1) if m else None

    if ok:
        print(f"\nJoined '{ssid}'. Rover address on your network: {ip or 'unknown (see the OLED: ST:<ip>)'}")
        print("Saved to the rover's flash: it rejoins on every boot. Put this address in Rover Deck Settings.")
        return 0
    if ok is False:
        print(f"\nCould not join '{ssid}' (wrong password, or a 5 GHz-only network?). The rover is back on its "
              "own access point; run this again to retry.")
    else:
        print("\nNo answer from the rover. Is another program holding the port?")
    return 2


if __name__ == "__main__":
    sys.exit(main())
