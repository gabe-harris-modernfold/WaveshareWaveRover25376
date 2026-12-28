"""Drills for finding the rover on the network (find_rover.py, find_dialog.py). Nothing here touches a real network:
the neighbour table is made-up text, the devices asked are a made-up function, and the one real HTTP exchange is with
a pretend rover on this PC's own loopback address.

    console/.venv/Scripts/python.exe console/test_find.py        (or pytest console/test_find.py)
"""
import http.server
import ipaddress
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _paths  # noqa: E402,F401
import find_rover as fr  # noqa: E402

NET = ipaddress.IPv4Network("192.168.4.0/24")
OWN = ["192.168.4.50"]
ROVER_MAC = "A0:B7:65:11:22:33"

WINDOWS = """
Interface: 192.168.4.50 --- 0x12
  Internet Address      Physical Address      Type
  192.168.4.1           3c-52-a1-00-11-22     dynamic
  192.168.4.64         50-5a-65-0a-0b-0c     dynamic
  192.168.4.37          a0-b7-65-11-22-33     dynamic
  192.168.4.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
  239.255.255.250       01-00-5e-7f-ff-fa     static

Interface: 10.20.30.40 --- 0x7
  Internet Address      Physical Address      Type
  10.20.30.1            00-11-22-33-44-55     dynamic
"""
LINUX = """192.168.4.1 dev wlan0 lladdr 3c:52:a1:00:11:22 REACHABLE
192.168.4.37 dev wlan0 lladdr a0:b7:65:11:22:33 STALE
192.168.4.99 dev wlan0  FAILED
fe80::1 dev wlan0 lladdr 3c:52:a1:00:11:22 router REACHABLE
"""
MACOS = """? (192.168.4.1) at 3c:52:a1:0:11:22 on en0 ifscope [ethernet]
? (192.168.4.37) at a0:b7:65:11:22:33 on en0 ifscope [ethernet]
? (192.168.4.77) at (incomplete) on en0 ifscope [ethernet]
? (224.0.0.251) at 1:0:5e:0:0:fb on en0 ifscope permanent [ethernet]
"""


# ------------------------------------------------------------------ reading the neighbour table
def test_the_neighbour_table_is_read_on_windows_linux_and_macos():
    win = fr.parse_neighbours(WINDOWS)
    assert win == [("192.168.4.1", "3C:52:A1:00:11:22"), ("192.168.4.64", "50:5A:65:0A:0B:0C"),
                   ("192.168.4.37", ROVER_MAC), ("10.20.30.1", "00:11:22:33:44:55")]      # no broadcast, no multicast
    assert fr.parse_neighbours(LINUX) == [("192.168.4.1", "3C:52:A1:00:11:22"), ("192.168.4.37", ROVER_MAC)]
    assert fr.parse_neighbours(MACOS) == [("192.168.4.1", "3C:52:A1:00:11:22"), ("192.168.4.37", ROVER_MAC)]
    assert fr.parse_neighbours("") == [] and fr.parse_neighbours("No ARP Entries Found.") == []
    assert fr.norm_mac("a0-b7-65-1-22-33") == "A0:B7:65:01:22:33" and fr.norm_mac("nonsense") == ""


def test_only_private_addresses_count():
    for ip in ("192.168.4.88", "10.0.0.7", "172.16.5.5"):
        assert fr.usable(ip), ip
    for ip in ("8.8.8.8", "127.0.0.1", "169.254.3.4", "224.0.0.1", "0.0.0.0", "192.168.4.0", "192.168.4.255",
               "172.32.0.1", "not an address", ""):
        assert not fr.usable(ip), ip


# ------------------------------------------------------------------ who is asked, and in what order
def test_the_likeliest_are_asked_first_and_nobody_outside_the_one_network():
    table = fr.parse_neighbours(WINDOWS)
    todo = fr.candidates(NET, OWN, table, saved_ip="192.168.4.88", saved_mac="a0-b7-65-11-22-33")
    ips = [ip for ip, _ in todo]
    assert todo[0] == ("192.168.4.88", "last address")
    assert todo[1] == ("192.168.4.37", "neighbour table, the rover's MAC")
    assert todo[2:4] == [("192.168.4.1", "neighbour table"), ("192.168.4.64", "neighbour table")]
    assert all(why == "sweep" for _, why in todo[4:])
    assert len(ips) == len(set(ips)) == 253                 # every address of the /24 once, but this PC's own
    assert "192.168.4.50" not in ips and "10.20.30.1" not in ips
    assert all(ipaddress.IPv4Address(ip) in NET for ip in ips)


def test_a_sweep_is_never_wider_than_254_addresses_and_never_on_a_public_network():
    big = ipaddress.IPv4Network("10.20.0.0/16")
    todo = fr.candidates(big, ["10.20.0.9"], [("10.20.77.5", "00:11:22:33:44:55")], saved_ip="10.20.200.1")
    assert len(todo) == 253 and all(ip.startswith("10.20.0.") for ip, _ in todo)      # the first /24 of it only
    assert fr.candidates(ipaddress.IPv4Network("8.8.8.0/24"), [], [("8.8.8.8", "00:11:22:33:44:55")], "8.8.8.8") == []
    assert fr.candidates(NET, OWN, [], saved_ip="8.8.8.8")[0][1] == "sweep"            # a public last address: skipped


class Devices:
    """A made-up network: what answers at each address, and a count of how often each was asked."""

    def __init__(self, rovers=(), others=(), silent=()):
        self.rovers, self.others, self.silent = set(rovers), set(others), set(silent)
        self.asked, self.lock = [], threading.Lock()

    def ask(self, ip, reply_s=fr.REPLY_S):
        with self.lock:
            self.asked.append(ip)
        if ip in self.rovers:
            return {"ip": ip, "v": 11.6}, "rover"
        return None, "other" if ip in self.others else "silent" if ip in self.silent else "none"


def test_a_rover_the_pc_already_knows_is_found_without_a_sweep():
    net = Devices(rovers=["192.168.4.37"], others=["192.168.4.1"])
    table = fr.parse_neighbours(WINDOWS)
    found = fr.find(NET, OWN, "192.168.4.88", ROVER_MAC, ask=net.ask, table_of=lambda: table)
    assert found == [{"ip": "192.168.4.37", "v": 11.6, "how": "neighbour table, the rover's MAC", "mac": ROVER_MAC}]
    assert sorted(net.asked) == sorted(["192.168.4.88", "192.168.4.37", "192.168.4.1", "192.168.4.64"])


def test_the_sweep_asks_every_other_address_once_and_finds_a_rover_the_pc_has_not_heard_from():
    net = Devices(rovers=["192.168.4.203"], others=["192.168.4.1"])
    table = [("192.168.4.1", "3C:52:A1:00:11:22")]
    seen = []
    found = fr.find(NET, OWN, "192.168.4.88", "", on_progress=lambda d, t, text: seen.append((d, t, text)),
                    ask=net.ask, table_of=lambda: table)
    assert [r["ip"] for r in found] == ["192.168.4.203"] and found[0]["how"] == "sweep" and found[0]["mac"] == ""
    assert len(net.asked) == len(set(net.asked)) == 253 and "192.168.4.50" not in net.asked     # once each
    assert seen[-1][0] == seen[-1][1] == 253 and any("ROVER" in text for _, _, text in seen)


def test_only_a_device_that_took_the_connection_and_said_nothing_is_asked_again():
    net = Devices(others=["192.168.4.1"], silent=["192.168.4.64"])
    table = fr.parse_neighbours(WINDOWS)
    info = {}
    assert fr.find(NET, OWN, "", "", ask=net.ask, table_of=lambda: table, info=info) == []
    assert info == {"alive": 3, "swept": True} and "3 other devices are" in fr.nobody(info)
    assert fr.nobody({"alive": 1}).startswith("No rover answered. 1 other device is on")
    assert net.asked.count("192.168.4.64") == 2 and net.asked.count("192.168.4.1") == 1
    assert max(net.asked.count(ip) for ip in set(net.asked) - {"192.168.4.64"}) == 1


def test_stop_ends_the_search_early():
    net, stop = Devices(), threading.Event()
    fr.find(NET, OWN, ask=net.ask, table_of=lambda: [], stop=stop,
            on_progress=lambda d, t, text: stop.set() if d >= 10 else None)
    assert 10 <= len(net.asked) < 10 + 2 * fr.WORKERS, len(net.asked)


# ------------------------------------------------------------------ the one read itself
class _Pretend(http.server.BaseHTTPRequestHandler):
    seen: list = []
    reply = b""

    def do_GET(self):                                       # noqa: N802
        type(self).seen.append(self.path)
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.reply)))
        self.end_headers()
        self.wfile.write(self.reply)

    def log_message(self, *a):
        pass


def test_the_read_is_one_status_request_and_a_rover_is_known_by_its_reply():
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Pretend)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    quiet = socket.socket()                                 # takes the connection, never answers
    quiet.bind(("127.0.0.1", 0))
    quiet.listen(1)
    try:
        _Pretend.seen = []
        _Pretend.reply = json.dumps({"T": 1001, "L": 0, "R": 0, "v": 11.63, "sta_password": "nope"}).encode()
        rover, what = fr.probe("127.0.0.1", port)
        assert what == "rover" and rover == {"ip": "127.0.0.1", "v": 11.63}        # nothing else of the reply kept
        assert len(_Pretend.seen) == 1
        path = urllib.parse.urlsplit(_Pretend.seen[0])
        assert path.path == "/js" and json.loads(urllib.parse.parse_qs(path.query)["json"][0]) == {"T": 130}
        for reply in (b'{"T":1005,"ip":"x"}', b"<html>a printer</html>", b"[1001]", b""):
            _Pretend.reply = reply
            assert fr.probe("127.0.0.1", port) == (None, "other"), reply
        assert fr.probe("127.0.0.1", quiet.getsockname()[1], reply_s=0.3) == (None, "silent")
        shut = socket.socket()
        shut.bind(("127.0.0.1", 0))
        closed = shut.getsockname()[1]
        shut.close()
        assert fr.probe("127.0.0.1", closed) == (None, "none")
    finally:
        srv.shutdown()
        srv.server_close()
        quiet.close()


# ------------------------------------------------------------------ which network
def test_a_network_is_searched_only_if_the_rover_was_on_it_or_it_is_the_only_one_or_it_was_named():
    home, work = ("192.168.4.50", NET), ("10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24"))
    assert fr.choose([work, home], "192.168.4.88") == (home, "")
    assert fr.choose([work], "192.168.4.88") == (work, "")             # the only one there is
    pick, why = fr.choose([work, home], "172.16.0.9")
    assert pick is None and "name the one" in why                       # two, and the rover was on neither
    assert fr.choose([work, home], "172.16.0.9", named="10.20.30.0") == (work, "")
    assert fr.choose([work, home], "", named="192.168.4.0/24") == (home, "")
    assert fr.choose([home], "", named="10.9.9.0")[0] is None and fr.choose([home], "", named="x")[0] is None
    assert fr.choose([], "192.168.4.88")[0] is None


# ------------------------------------------------------------------ the dialog and the console round it
def test_the_dialog_sends_nothing_until_search_is_pressed_and_hands_back_the_address_picked():
    from PySide6.QtWidgets import QApplication

    from find_dialog import FindDialog
    app = QApplication.instance() or QApplication([])
    calls = []

    def finder(net, own, saved_ip, saved_mac, on_progress, stop, info=None):
        calls.append((str(net), list(own), saved_ip, saved_mac))
        on_progress(253, 253, "192.168.4.203: ROVER")
        return [{"ip": "192.168.4.203", "v": 11.6, "mac": ROVER_MAC, "how": "sweep"}]

    nets = [("10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24")), ("192.168.4.50", NET)]
    dlg = FindDialog(None, "192.168.4.88", ROVER_MAC, nets=nets, finder=finder)
    assert dlg.net.currentIndex() == 1 and "Nothing has been sent yet" in dlg.note.text()   # the rover's network
    assert not calls and not dlg.use.isEnabled()
    dlg.search()
    end = time.monotonic() + 5.0
    while time.monotonic() < end and not dlg.found:
        app.processEvents()
        time.sleep(0.01)
    assert calls == [("192.168.4.0/24", ["10.20.30.40", "192.168.4.50"], "192.168.4.88", ROVER_MAC)]
    assert dlg.list.count() == 1 and "192.168.4.203" in dlg.list.item(0).text() and dlg.use.isEnabled()
    assert dlg.go.text() == "SEARCH" and "1 rover found" in dlg.note.text()
    dlg.take()
    assert (dlg.chosen, dlg.chosen_mac) == ("192.168.4.203", ROVER_MAC)

    away = FindDialog(None, "192.168.4.88", "", nets=nets[:1], finder=finder)      # the PC is somewhere else
    assert "not on that network" in away.note.text()
    none = FindDialog(None, "192.168.4.88", "", nets=[], finder=finder)
    assert not none.go.isEnabled() and "nothing to search" in none.note.text()
    empty = FindDialog(None, "", "", nets=nets[1:], finder=lambda *a, info: info.update(alive=7) or [])
    empty.search()
    end = time.monotonic() + 5.0
    while time.monotonic() < end and empty.go.text() != "SEARCH":
        app.processEvents()
        time.sleep(0.01)
    assert "No rover answered. 7 other devices are on this network" in empty.note.text() and not empty.use.isEnabled()
    assert len(calls) == 1


def test_the_console_keeps_the_address_and_mac_of_the_one_rover_found():
    import rover_console as rc
    assert rc.is_address("192.168.4.88") and not any(rc.is_address(t) for t in ("demo", "COM3", "/dev/ttyUSB0", ""))
    keep_path, keep_main = rc.CONFIG_PATH, fr.main
    rc.CONFIG_PATH = Path(tempfile.mkdtemp(prefix="console-find-")) / "console.json"
    try:
        fr.main = lambda named, ip, mac: [{"ip": "192.168.4.203", "v": 11.6, "mac": ROVER_MAC, "how": "sweep"}]
        assert rc.find_main("", dict(rc.DEFAULTS)) == 0
        cfg = rc.load_config(rc.CONFIG_PATH)
        assert cfg["host"] == "192.168.4.203" and cfg["mac"] == ROVER_MAC and rc.default_host(cfg) == "192.168.4.203"
        rc.CONFIG_PATH.unlink()
        fr.main = lambda named, ip, mac: [dict(ip=f"192.168.4.{n}", v=None, mac="", how="sweep") for n in (7, 8)]
        assert rc.find_main("", dict(rc.DEFAULTS)) == 0 and not rc.CONFIG_PATH.exists()      # two: none is picked
        fr.main = lambda named, ip, mac: []
        assert rc.find_main("", dict(rc.DEFAULTS)) == 1
        fr.main = lambda named, ip, mac: None
        assert rc.find_main("", dict(rc.DEFAULTS)) == 2 and not rc.CONFIG_PATH.exists()
    finally:
        rc.CONFIG_PATH, fr.main = keep_path, keep_main


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                import traceback
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    print(f"{failed} failed" if failed else "all passed")
    sys.exit(1 if failed else 0)
