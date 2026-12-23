"""Health, event log and crash records of the rover's ESP32, over Wi-Fi (firmware diag.h, crash_box.h, rover_log.h).

    python firmware/tools/crash.py                 # crash records held, and why the board last booted
    python firmware/tools/crash.py show 3          # one record: what was running, backtrace as source lines, log tail
    python firmware/tools/crash.py log             # the event log (lines from before the last reset are kept)
    python firmware/tools/crash.py log --follow    # ... and keep printing new lines
    python firmware/tools/crash.py health          # loop rate, time per loop task, heap, counters ({"T":160})
    python firmware/tools/crash.py dump            # fetch the raw core dump (needs the update key), ready for gdb
    python firmware/tools/crash.py decode 0x400d1234 0x400e5678   # addresses -> function, file:line
    python firmware/tools/crash.py clear --dump    # delete the records and the core dump
    python firmware/tools/crash.py test panic --yes   # crash the board on purpose, to check all of the above

The rover's address is the one ota.py last used (~/.wave_rover/ota.json), or --host.

Addresses are turned into source lines with the ELF file of the build that crashed. build.ps1 keeps the ELF of
every build in firmware/backups/elf/<first 16 hex of its SHA-256>.elf (the newest 8), and a crash record names the
build by the same 16 digits, so an old crash can still be decoded after later builds.

The core dump holds the stacks of all tasks, which can contain secrets, so the rover only gives it out on its
home-network address and against a signature made with the update key (ota.py setkey); `dump` signs the request
with ~/.wave_rover/ota_key. The file is saved under firmware/backups/ (git-ignored).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import http.client
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ota  # noqa: E402  (key, host and /js helpers)

FW_ROOT = Path(__file__).resolve().parent.parent
BUILD_ELF = FW_ROOT / "build" / "wave_rover.ino.elf"
ELF_DIR = FW_ROOT / "backups" / "elf"
TOOLS = FW_ROOT / ".arduino" / "data" / "packages" / "esp32" / "tools" / "xtensa-esp32-elf-gcc"
DUMP_TAG = "wave-rover-dump1"
LEVELS = {"E": "error", "W": "warn ", "I": "info ", "D": "debug", "B": "BOOT "}

# Xtensa exception causes worth naming (EXCCAUSE).
CAUSES = {0: "illegal instruction", 2: "instruction fetch error", 3: "load/store error", 6: "integer divide by zero",
          9: "unaligned load/store", 20: "instruction fetch from a bad address", 28: "load from a bad address",
          29: "store to a bad address"}


# ---------------------------------------------------------------- rover

def ask(host: str, cmd: dict, want: int, timeout: float = 5.0) -> dict:
    r = ota.js(host, cmd, timeout)
    if not r or r.get("T") != want:
        raise SystemExit(f"no T:{want} reply from {host} (got {r!r}): does it run a build with diagnostics?")
    if not r.get("ok", 1):
        raise SystemExit(f"the rover refused: {r.get('err', '?')}")
    return r


# ---------------------------------------------------------------- addresses -> source lines

def find_tool(name: str) -> Path | None:
    hits = sorted(TOOLS.glob(f"*/bin/{name}*"))
    return hits[0] if hits else None


def elf_for(sha16: str | None) -> Path | None:
    """The ELF of the build with this SHA-256 prefix: the archive first, then the last build if it matches."""
    if sha16:
        kept = ELF_DIR / f"{sha16}.elf"
        if kept.exists():
            return kept
        if BUILD_ELF.exists() and hashlib.sha256(BUILD_ELF.read_bytes()).hexdigest().startswith(sha16):
            return BUILD_ELF
        return None
    return BUILD_ELF if BUILD_ELF.exists() else None


def decode(addrs: list[str], elf: Path) -> list[str]:
    tool = find_tool("xtensa-esp32-elf-addr2line")
    if not tool:
        return [f"{a}  (no addr2line: run firmware/tools/setup.ps1)" for a in addrs]
    out = subprocess.run([str(tool), "-pfiaC", "-e", str(elf), *addrs], capture_output=True, text=True).stdout
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return [ln.replace(str(FW_ROOT) + "\\", "").replace(str(FW_ROOT).replace("\\", "/") + "/", "") for ln in lines]


# ---------------------------------------------------------------- printing

def when(rec: dict) -> str:
    utc = rec.get("utc")
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(utc)) if utc else "clock not set"


def print_list(r: dict) -> None:
    boot = r.get("boot", {})
    line = f"Boot {boot.get('n', '?')} since power-on, last reset: {boot.get('reason', '?')}"
    if boot.get("crash"):
        line += f"  -> crash record {boot['crash']} written at this boot"
    print(line)
    dump = r.get("dump", {})
    if dump.get("size"):
        print(f"Core dump in flash: {dump['size']:,} bytes" + ("" if dump.get("seen") else " (no record yet)"))
    else:
        print("Core dump in flash: none")
    recs = r.get("recs", [])
    if not recs:
        print("No crash records.")
        return
    print(f"{len(recs)} crash record(s):")
    for rec in recs:
        if rec.get("bad"):
            print(f"  {rec['n']:>3}  (unreadable)")
            continue
        d = rec.get("dump", {})
        where = f"task {d['task']} at {d['pc']}" if d.get("task") else "no core dump"
        cmd = f", in command T:{rec['cmd']['T']}" if rec.get("cmd") else ""
        stall = ", loop stuck" if rec.get("stall") else ""
        print(f"  {rec['n']:>3}  {when(rec):19}  {rec.get('reason', '?'):9} build {rec.get('build', '?'):12} "
              f"up {rec.get('up', 0) / 1000:.0f} s, in '{rec.get('stage', '?')}'{cmd}{stall}; {where}")


def print_record(rec: dict) -> None:
    print(f"Crash record {rec.get('n')}: {rec.get('reason')}  (reset codes {rec.get('rst')}, crash {rec.get('streak')} in a row)")
    if rec.get("old"):
        print("  The core dump is from an earlier run than the one before this boot; no black box for it.")
    elif rec.get("box") == 0:
        print("  No black box: the board was powered off before, or its RTC memory was lost.")
    else:
        print(f"  build {rec.get('build')}, boot {rec.get('boot')}, up {rec.get('up', 0) / 1000:.1f} s, {when(rec)}")
        print(f"  loop task running: {rec.get('stage')}" + ("   (the guard reset a stuck loop)" if rec.get("stall") else ""))
        if rec.get("cut"):
            print("  the motor guard had cut the motors: a drive command was in force with loop() not running")
        if rec.get("cmd"):
            print(f"  inside command T:{rec['cmd']['T']} from {rec['cmd'].get('src')}")
        if rec.get("last"):
            print(f"  last command finished: T:{rec['last']['T']} from {rec['last'].get('src')} at {rec['last'].get('ms')} ms")
        print(f"  heap {rec.get('heap')} (low {rec.get('heap_min')}), battery {rec.get('v', 0):.2f} V, wheel PWM {rec.get('pwm')}, "
              f"home Wi-Fi {'up, rssi ' + str(rec.get('rssi')) if rec.get('sta') else 'down'}, longest loop pass {rec.get('loop_max')} ms")
    d = rec.get("dump")
    if d and d.get("task"):
        elf = elf_for(d.get("elf"))
        addrs = [d["pc"]] + [a for a in d.get("bt", []) if a != d["pc"]]
        lines = decode(addrs, elf) if elf else []
        if any("panic_abort" in ln for ln in lines[:1]):
            # abort() is not a CPU exception: the cause and address fields hold nothing of use
            why = "abort() called" + (" by the motor guard" if rec.get("stall") else "")
        elif rec.get("reason") == "int_wdt":
            why = "interrupt watchdog: interrupts were off, or the CPU was stuck, for too long"
        else:
            cause = CAUSES.get(d.get("cause"), "")
            why = f"cause {d.get('cause')}" + (f" ({cause})" if cause else "") + f", address {d.get('vaddr')}"
        print(f"  crashed task: {d['task']}, PC {d['pc']}, {why}" + (", backtrace damaged" if d.get("corrupt") else ""))
        if elf:
            print(f"  backtrace (ELF {elf.name}):")
            for ln in lines:
                print("    " + ln)
        else:
            print(f"  backtrace, not decoded (no ELF kept for build elf {d.get('elf')}): " + " ".join(addrs))
    elif d:
        print(f"  core dump of {d.get('size')} bytes, summary not readable")
    else:
        print("  no core dump for this reset (a brown-out or a watchdog without one)")
    if rec.get("log"):
        print("  event log before the reset:")
        for ln in rec["log"]:
            print_log_line(ln.split(" ", 2))


def print_log_line(parts) -> None:
    ms, letter, text = (list(parts) + ["", "", ""])[:3]
    try:
        stamp = f"{int(ms) / 1000:10.3f}"
    except ValueError:
        stamp = f"{ms:>10}"
    print(f"    {stamp}  {LEVELS.get(letter, letter):5}  {text}")


# ---------------------------------------------------------------- commands

def cmd_list(args) -> int:
    print_list(ask(args.host, {"T": 162}, 1021))
    return 0


def cmd_show(args) -> int:
    r = ask(args.host, {"T": 162, "n": args.n}, 1021)
    if args.json:
        print(json.dumps(r["rec"], indent=2))
    else:
        print_record(r["rec"])
    return 0


def cmd_log(args) -> int:
    cmd: dict = {"T": 161}
    if args.n:
        cmd["n"] = args.n
    if args.boot:
        cmd["boot"] = 1
    if args.lvl:
        cmd["lvl"] = args.lvl
    r = ask(args.host, cmd, 1020)
    for row in r["lines"]:
        print_log_line(row)
    while args.follow:
        time.sleep(1.0)
        try:
            r = ask(args.host, {"T": 161, "since": r["next"], **({"lvl": args.lvl} if args.lvl else {})}, 1020)
        except (OSError, SystemExit) as e:
            print(f"    ... no answer ({e}); trying again")
            time.sleep(2.0)
            continue
        for row in r["lines"]:
            print_log_line(row)
    return 0


def cmd_health(args) -> int:
    r = ask(args.host, {"T": 160, **({"rst": 1} if args.reset else {})}, 1019)
    if args.json:
        print(json.dumps(r, indent=2))
        return 0
    b, lp, im, pw, wf = r["boot"], r["loop"], r["imu"], r["pwr"], r["wifi"]
    print(f"build {r['build']}, up {r['up']} s, boot {b['n']} ({b['reason']}), ready after {b['ms']} ms"
          + (f", crash record {b['crash']} written" if b.get("crash") else ""))
    print(f"loop {lp['hz']} Hz, longest pass {lp['max_ms']} ms, {lp['slow']} slow of {lp['n']}")
    print(f"heap {r['heap']} free, {r['heap_min']} at worst, largest block {r['heap_blk']}")
    print(f"battery {pw['v']} V, {pw['ma']} mA, {pw['mw']} mW")
    print(f"imu {im['mode']}: {im['n']} samples, {im['err']} bus errors, {im['skip']} no-new-sample, {im['mag_err']} magnetometer errors"
          + (", NOT ANSWERING" if im.get("down") else ""))
    print(f"serial: {r['ser']['bad']} bad lines, {r['ser']['ovf']} too long, {r['ser']['drop']} reply copies left out, "
          f"{r['ser']['fb']} stream frames")
    print("commands: " + ", ".join(f"{k} {v}" for k, v in r["cmd"].items()))
    print(f"wifi: home network {'up, rssi ' + str(wf.get('rssi')) if wf['sta'] else 'down'}, lost {wf['drops']} time(s)")
    print(f"guard: {'on' if r['guard']['on'] else 'OFF'}, {r['guard']['trips']} motor cut(s), longest loop silence {r['guard']['stall']} ms")
    print(f"log: {r['log']['err']} errors, {r['log']['warn']} warnings this boot; crash records: {r['crashes']}")
    if r.get("tasks"):
        print("loop tasks (runs, average and longest time):")
        for name, runs, avg, mx in r["tasks"]:
            print(f"  {name:8} {runs:>9}  avg {avg:>6} us  max {mx:>8} us")
    return 0


def cmd_dump(args) -> int:
    key = ota.load_key(Path(args.key_file))
    r = ask(args.host, {"T": 162, "nonce": 1}, 1021)
    if not r.get("dump", {}).get("size"):
        print("No core dump in flash.")
        return 1
    sig = hmac.new(key, f"{DUMP_TAG}|{r['nonce']}".encode(), hashlib.sha256).hexdigest()
    conn = http.client.HTTPConnection(args.host, 80, timeout=30)
    try:
        conn.request("GET", f"/coredump?sig={sig}")
        resp = conn.getresponse()
        body = resp.read()
    finally:
        conn.close()
    if resp.status != 200:
        print(f"The rover refused ({resp.status}): {body.decode('utf-8', 'replace')}")
        return 1
    start = body.find(b"\x7fELF", 0, 64)
    if start < 0:
        print("That is not an ELF core dump (flash format not ELF?); saved as it came.")
        start = 0
    core = body[start:len(body) - 4] if start else body      # header before, CRC32 after
    out = Path(args.out) if args.out else FW_ROOT / "backups" / f"coredump-{time.strftime('%Y%m%d-%H%M%S')}.elf"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(core)
    print(f"Saved {len(core):,} bytes to {out}")
    gdb = find_tool("xtensa-esp32-elf-gdb.exe") or find_tool("xtensa-esp32-elf-gdb")
    recs = [x for x in r.get("recs", []) if x.get("dump")]
    elf = elf_for(None)
    if recs:                                    # the ELF of the build the newest dump belongs to, if kept
        full = ota.js(args.host, {"T": 162, "n": recs[-1]["n"]}) or {}
        elf = elf_for(full.get("rec", {}).get("dump", {}).get("elf")) or elf
    print("Open it with the ELF of the build that crashed (see 'crash.py show'), for example:")
    print(f'  "{gdb or "xtensa-esp32-elf-gdb"}" "{elf or "<build>.elf"}" "{out}" -ex "info threads" -ex "bt"')
    if recs:
        print(f"The newest record with a dump is number {recs[-1]['n']}.")
    return 0


def cmd_decode(args) -> int:
    elf = elf_for(args.elf) if args.elf and len(args.elf) == 16 and not Path(args.elf).exists() else Path(args.elf or BUILD_ELF)
    if not elf or not elf.exists():
        print(f"No ELF file ({args.elf or BUILD_ELF}). Build first, or name one with --elf.")
        return 1
    for ln in decode(args.addr, elf):
        print(ln)
    return 0


def cmd_clear(args) -> int:
    r = ask(args.host, {"T": 162, "clr": 1, **({"dump": 1} if args.dump else {})}, 1021)
    print_list(r)
    return 0


def cmd_test(args) -> int:
    if not args.yes:
        print(f"This crashes the rover's controller on purpose ({args.kind}); it reboots by itself. Add --yes to do it.")
        return 1
    r = ask(args.host, {"T": 162, "test": args.kind, "sure": 1}, 1021)
    print(f"Test '{r.get('test')}' accepted; the board goes down within about a second"
          + (" (a 'stall' takes 3 s more)." if args.kind == "stall" else "."))
    back = ota.wait_back(args.host, 60.0)       # compares the rover's uptime with the time since now
    if not back:
        print("The rover did not come back within 60 s.")
        return 1
    time.sleep(1.0)
    print_list(ask(args.host, {"T": 162}, 1021))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", help="the rover's home-network address (default: the one ota.py last used)")
    p.add_argument("--key-file", default=str(ota.KEY_FILE))
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("list", help="crash records held (the default)").set_defaults(fn=cmd_list)
    s = sub.add_parser("show", help="one crash record in full")
    s.add_argument("n", type=int)
    s.add_argument("--json", action="store_true", help="the record as stored")
    s.set_defaults(fn=cmd_show)
    s = sub.add_parser("log", help="the event log")
    s.add_argument("--n", type=int, default=0, help="only the last N lines")
    s.add_argument("--boot", action="store_true", help="only lines since the last boot")
    s.add_argument("--lvl", type=int, choices=[1, 2, 3, 4], help="only lines at least this severe (1 error .. 4 debug)")
    s.add_argument("--follow", action="store_true", help="keep printing new lines")
    s.set_defaults(fn=cmd_log)
    s = sub.add_parser("health", help="loop timing, heap, counters")
    s.add_argument("--json", action="store_true")
    s.add_argument("--reset", action="store_true", help="start the loop timings again from zero afterwards")
    s.set_defaults(fn=cmd_health)
    s = sub.add_parser("dump", help="fetch the raw core dump")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_dump)
    s = sub.add_parser("decode", help="addresses to source lines")
    s.add_argument("addr", nargs="+")
    s.add_argument("--elf", help="an ELF file, or the 16-digit build id from a crash record")
    s.set_defaults(fn=cmd_decode)
    s = sub.add_parser("clear", help="delete the crash records")
    s.add_argument("--dump", action="store_true", help="also erase the core dump in flash")
    s.set_defaults(fn=cmd_clear)
    s = sub.add_parser("test", help="crash the board on purpose")
    s.add_argument("kind", choices=["panic", "abort", "int_wdt", "stall"])
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_test)
    args = p.parse_args()
    if not args.cmd:
        args.fn = cmd_list
    if args.cmd != "decode":
        args.host = ota.pick_host(args.host)
    try:
        return args.fn(args)
    except OSError as e:
        print(f"No connection to the rover at {getattr(args, 'host', '?')}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
