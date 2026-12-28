"""Rover Console: find the rover on the network when its address is not known (the router gave it a new one).

No Qt here. Two steps, both only on a network this PC is itself on:

  1  the PC's own neighbour table (`arp -a`, `ip neigh`): the devices it has talked to lately. Reading it sends
     nothing. A neighbour with the rover's remembered MAC address is asked first, then the other neighbours.
  2  a sweep: every other address of the /24 round the PC's own address is asked once.

"Asked" is one `{"T":130}` to `/js` on port 80, the same status read the console polls with. It moves nothing and
its reply carries no password (`{"T":405}` would: it is not used here). An address is the rover when the reply is a
`T:1001` frame. Only that address, the pack voltage in the frame and the MAC from the neighbour table are kept.
A device that takes the connection and then says nothing is asked once more (the rover serves one connection at a
time and may be busy with Rover Deck); every other device is asked once.

Limits built in: only private addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x) are ever asked, never more than the
254 of one /24, and only on the one network picked. On a network larger than a /24 the rover can sit outside the
swept part; step 1 still finds it if the PC has heard from it.
"""
import concurrent.futures
import http.client
import ipaddress
import json
import re
import socket
import subprocess
import sys
import threading
import urllib.parse
from typing import Callable, Optional

PROBE = {"T": 130}
PORT = 80
CONNECT_S = 1.0               # a wired device answers a connect in a few ms; an ESP32 dozing between Wi-Fi beacons,
                              # asked for the first time (address lookup, then the connect), can take a few 100 ms
REPLY_S = 1.5                 # ... and the rover its status read in tens of ms
RETRY_REPLY_S = 3.0           # one more try for a device that took the connection and then said nothing (busy)
WORKERS = 64                  # 254 addresses, most of them empty and so a full CONNECT_S each: about 4 s in all
MAX_HOSTS = 254
BODY_MAX = 8192

_IP = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
_MAC = re.compile(r"(?<![0-9A-Fa-f:-])([0-9A-Fa-f]{1,2}(?:[:-][0-9A-Fa-f]{1,2}){5})(?![0-9A-Fa-f:-])")


def norm_mac(mac: str) -> str:
    """AA:BB:CC:DD:EE:FF from any of aa-bb-cc-dd-ee-ff, a:b:c:d:e:f."""
    parts = re.split(r"[:-]", mac.strip())
    return ":".join(p.zfill(2).upper() for p in parts) if len(parts) == 6 else ""


def usable(ip: str) -> bool:
    """A private IPv4 unicast address: the only kind this module ever asks."""
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return a.is_private and not (a.is_loopback or a.is_link_local or a.is_multicast or a.is_unspecified) \
        and ip.rsplit(".", 1)[1] not in ("0", "255")


def subnet_of(ip: str) -> ipaddress.IPv4Network:
    """The /24 round an address: the most that is ever swept."""
    return ipaddress.IPv4Network(ip + "/24", strict=False)


def parse_neighbours(text: str) -> list:
    """[(ip, MAC)] from `arp -a` (Windows, Linux, macOS) or `ip neigh` output. Broadcast, multicast and incomplete
    entries are left out."""
    out, seen = [], set()
    for line in text.splitlines():
        ip, mac = _IP.search(line), _MAC.search(line)
        if not ip or not mac:
            continue
        m = norm_mac(mac.group(1))
        if not m or m in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00") or int(m[:2], 16) & 1:   # odd first byte: a group
            continue
        if usable(ip.group(1)) and ip.group(1) not in seen:
            seen.add(ip.group(1))
            out.append((ip.group(1), m))
    return out


def neighbours() -> list:
    """The PC's neighbour table as [(ip, MAC)]. Reads only: nothing goes out on the network."""
    cmds = (["arp", "-a"],) if sys.platform == "win32" else (["ip", "neigh"], ["arp", "-an"])
    flags = 0x08000000 if sys.platform == "win32" else 0   # no console window
    for cmd in cmds:
        try:
            text = subprocess.run(cmd, capture_output=True, text=True, timeout=4, creationflags=flags).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        found = parse_neighbours(text)
        if found:
            return found
    return []


def local_addresses(toward: str = "") -> list:
    """This PC's own private IPv4 addresses, the one it would use to reach `toward` first. No packet is sent: a UDP
    socket is only told where it would send."""
    out = []
    for peer in (toward, "192.168.4.1", "10.255.255.255"):
        if not peer:
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((peer, 9))
                out.append(s.getsockname()[0])
        except OSError:
            pass
    try:
        out += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    keep = []
    for ip in out:
        if usable(ip) and ip not in keep:
            keep.append(ip)
    return keep


def networks(toward: str = "") -> list:
    """[(this PC's address, its /24)] for every private network the PC is on, the likeliest first: the one holding
    `toward` (the rover's last address) if there is one."""
    nets = []
    for ip in local_addresses(toward):
        net = subnet_of(ip)
        if all(net != n for _, n in nets):
            nets.append((ip, net))
    if toward and usable(toward):
        nets.sort(key=lambda n: ipaddress.IPv4Address(toward) not in n[1])
    return nets


def probe(ip: str, port: int = PORT, connect_s: float = CONNECT_S, reply_s: float = REPLY_S) -> tuple:
    """Ask one address for its status. Returns (rover or None, what happened): rover is {"ip", "v"} when the reply
    is a T:1001 frame. What happened: "rover", "other" (it answered, and is something else), "silent" (it took the
    connection and said nothing in time) or "none" (nothing there)."""
    conn = http.client.HTTPConnection(ip, port, timeout=connect_s)
    try:
        conn.connect()
    except OSError:
        return None, "none"
    try:
        conn.sock.settimeout(reply_s)
        conn.request("GET", "/js?json=" + urllib.parse.quote(json.dumps(PROBE, separators=(",", ":"))))
        body = conn.getresponse().read(BODY_MAX)
    except (OSError, http.client.HTTPException):
        return None, "silent"
    finally:
        conn.close()
    try:
        msg = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return None, "other"
    if isinstance(msg, dict) and msg.get("T") == 1001:
        v = msg.get("v")
        return {"ip": ip, "v": v if isinstance(v, (int, float)) and not isinstance(v, bool) else None}, "rover"
    return None, "other"


def candidates(net: ipaddress.IPv4Network, own: list, table: list, saved_ip: str = "", saved_mac: str = "") -> list:
    """Who to ask, in order, as (ip, why): the remembered address, the neighbour with the remembered MAC, the other
    neighbours, then the rest of the network. Only addresses of `net` (cut to a /24), never the PC's own."""
    if net.prefixlen < 24:
        net = subnet_of(str(net.network_address + 1))
    inside = lambda ip: usable(ip) and ipaddress.IPv4Address(ip) in net and ip not in own   # noqa: E731
    out, seen = [], set()

    def add(ip: str, why: str) -> None:
        if inside(ip) and ip not in seen and len(out) < MAX_HOSTS:
            seen.add(ip)
            out.append((ip, why))

    add(saved_ip, "last address")
    want = norm_mac(saved_mac) if saved_mac else ""
    for ip, mac in table:
        if want and mac == want:
            add(ip, "neighbour table, the rover's MAC")
    for ip, _ in table:
        add(ip, "neighbour table")
    for host in net.hosts():
        add(str(host), "sweep")
    return out


def find(net: ipaddress.IPv4Network, own: list, saved_ip: str = "", saved_mac: str = "",
         on_progress: Optional[Callable] = None, stop: Optional[threading.Event] = None,
         ask: Callable = probe, table_of: Callable = neighbours, info: Optional[dict] = None) -> list:
    """Search one network. Returns the rovers found: [{"ip", "v", "mac", "how"}]. on_progress(done, total, text) is
    called from the worker threads' side as it goes; stop ends it early. The neighbours are asked before the sweep
    starts, so a rover the PC already knows is found in under a second. info, if given, gets "alive": how many
    devices the PC's neighbour table holds on that network afterwards (after a sweep, every device that is on)."""
    stop = stop or threading.Event()
    todo = candidates(net, own, table_of(), saved_ip, saved_mac)
    first = [c for c in todo if c[1] != "sweep"]
    rest = [c for c in todo if c[1] == "sweep"]
    found, done, lock = [], [0], threading.Lock()

    def one(item: tuple) -> None:
        ip, why = item
        if stop.is_set():
            return
        rover, what = ask(ip)
        if what == "silent" and not stop.is_set() and not (found and why != "sweep"):
            rover, _ = ask(ip, reply_s=RETRY_REPLY_S)      # (not once the rover is found among the known devices)
        with lock:
            done[0] += 1
            if rover:
                found.append(dict(rover, how=why, mac=""))
            if on_progress:
                on_progress(done[0], len(todo), f"{ip}: ROVER" if rover else f"asking {net} ({why})")

    for stage in (first, rest):
        if not stage or stop.is_set():
            continue
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(one, stage))
        if found and stage is first:
            break                                          # found among the devices already known: no sweep needed
    after = table_of()                                     # whatever answered at all is in the table by now
    macs = dict(after)
    for r in found:
        r["mac"] = macs.get(r["ip"], "")
    if info is not None:
        info["alive"] = sum(1 for ip, _ in after if ipaddress.IPv4Address(ip) in net)
        info["swept"] = bool(rest) and not (found and first) and not stop.is_set()
    return sorted(found, key=lambda r: ipaddress.IPv4Address(r["ip"]))


def choose(nets: list, saved_ip: str = "", named: str = "") -> tuple:
    """Which of the PC's networks to search: (its (address, network), "") or (None, why not). `named` is an address
    of the one wanted. Unnamed, it is the network the rover was last on; a PC on one network only searches that one.
    Otherwise it has to be named: a sweep is never started on a network nobody picked."""
    if named:
        try:
            want = ipaddress.IPv4Address(named.split("/")[0])
        except ValueError:
            return None, f"{named} is not an IPv4 address"
        for n in nets:
            if want in n[1]:
                return n, ""
        return None, f"this PC is on no private network holding {named}"
    if not nets:
        return None, "this PC is on no private IPv4 network"
    if saved_ip and usable(saved_ip):
        for n in nets:
            if ipaddress.IPv4Address(saved_ip) in n[1]:
                return n, ""
    if len(nets) == 1:
        return nets[0], ""
    return None, "this PC is on " + ", ".join(str(n) for _, n in nets) + ": name the one to search (--find 192.168.4.0)"


def main(named: str = "", saved_ip: str = "", saved_mac: str = "") -> Optional[list]:
    """`rover_console.py --find [NETWORK]`: search one network and print what was found. Returns the rovers, or
    None when nothing was searched."""
    nets = networks(saved_ip)
    pick, why = choose(nets, saved_ip, named)
    if pick is None:
        print(why)
        return None
    ip, net = pick
    known = sum(1 for a, _ in neighbours() if ipaddress.IPv4Address(a) in net)
    print(f"searching {net} from {ip}: {known} neighbours known, then the rest of its {MAX_HOSTS} addresses, "
          f"one status read each")
    last = [0]

    def show(done: int, total: int, text: str) -> None:
        if "ROVER" in text or done - last[0] >= 50 or done == total:
            last[0] = done
            print(f"  {done}/{total}  {text}")

    info: dict = {}
    found = find(net, [a for a, _ in nets], saved_ip, saved_mac, show, info=info)
    for r in found:
        print("ROVER at " + describe(r))
    if not found:
        print(nobody(info))
    return found


def nobody(info: dict) -> str:
    """What to say when no rover answered: how many devices are on the network tells an empty or wrong network
    from a rover that is off."""
    n = info.get("alive")
    seen = "" if n is None else f" {n} other device{'s are' if n != 1 else ' is'} on this network."
    return "No rover answered." + seen + " Is the rover switched on, and joined to this network?"


def describe(r: dict) -> str:
    volts = "" if r["v"] is None else f"  {r['v']:.2f} V"
    return f"{r['ip']}  {r['mac'] or 'MAC not in the neighbour table'}{volts}  ({r['how']})"
