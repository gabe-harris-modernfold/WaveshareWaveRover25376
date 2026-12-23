"""Transports to the ESP32 driver board: serial (UART/USB) and HTTP (WiFi)."""
from __future__ import annotations

import http.client
import json
import os
import queue
import selectors
import socket
import threading
import time
import urllib.parse
from typing import Callable, Optional

from . import commands
from .commands import Cmd, encode

FeedbackHandler = Callable[[dict], None]


class SerialTransport:
    """Newline-delimited JSON over UART or USB. The board starts at 115200 baud on every boot.

    The reader takes whatever has arrived in one read and splits it into lines (a read per byte, as readline()
    does, costs a Pi Zero most of a core once the board streams at 921600 baud).

    For a fast link (project firmware from 2026-12-23, see docs/subsystems/communication/serial-link.md):

        link = SerialTransport("/dev/ttyAMA0")
        link.start_reader(on_frame)
        link.fast_link(921600)            # echo off, then 921600 baud if board and port can do it
        link.send(imu_stream(10))         # the board pushes T:1002 frames, no polling

    request() sends a command and returns its reply; set_baud() changes the speed at both ends and comes back to a
    working line if that fails; find_baud() finds the speed of a board that was left at another one (this program
    restarted, or the board did). last_rtt is the newest request()'s round trip, seconds.

    ser: an already-open pyserial-like port, used instead of opening `port` (the tests pass a fake board)."""

    MAX_LINE = 65536                      # bytes without a line end before they are thrown away (a wrong speed)
    FIND_ORDER = (921600, 460800, 230400, 1000000)   # after the port's own speed and 115200

    def __init__(self, port: Optional[str], baud: int = 115200, timeout: float = 0.1, reset: bool = True, ser=None):
        """reset=False opens the port with DTR and RTS low, so a USB-serial ESP32 board is not reset by the opening
        (it carries on as it was, without a boot)."""
        if ser is not None:
            self._ser = ser
        else:
            import serial  # pyserial

            if reset:
                self._ser = serial.Serial(port, baud, timeout=timeout)
            else:
                self._ser = serial.Serial()
                self._ser.port, self._ser.baudrate, self._ser.timeout = port, baud, timeout
                self._ser.dtr = self._ser.rts = False
                self._ser.open()
        self.baud = int(self._ser.baudrate)
        self._lock = threading.Lock()                 # writes
        self._io = threading.Lock()                   # reads, and the port's speed
        self._io_wanted = threading.Event()           # a change of speed is waiting: the reader lets it in
        self._buf = bytearray()
        self._handler: Optional[FeedbackHandler] = None
        self._waiters: list = []                      # (reply T, queue) of the request() calls in flight
        self._wlock = threading.Lock()
        self._reader: Optional[threading.Thread] = None
        self._running = False
        self.last_rtt: Optional[float] = None
        self.rx_lines = 0

    def send(self, cmd: Cmd) -> None:
        line = (encode(cmd) + "\n").encode()
        with self._lock:
            self._ser.write(line)

    def _pump(self) -> None:
        """Read what has arrived (waiting at most the port's timeout for the first byte) and hand out whole lines."""
        with self._io:
            chunk = self._ser.read(max(1, self._ser.in_waiting))
            if not chunk:
                return
            self._buf += chunk
            if b"\n" not in chunk:
                if len(self._buf) > self.MAX_LINE:
                    self._buf.clear()
                return
            *lines, rest = self._buf.split(b"\n")
            self._buf = bytearray(rest)
        for raw in lines:
            text = raw.decode(errors="replace").strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
                if not isinstance(msg, dict):
                    msg = {"raw": text}
            except json.JSONDecodeError:
                msg = {"raw": text}
            self.rx_lines += 1
            with self._wlock:
                hit = [q for want, q in self._waiters if want == msg.get("T")]
            for q in hit:
                q.put(msg)
            if self._handler:
                self._handler(msg)

    def start_reader(self, handler: FeedbackHandler) -> None:
        """Call handler(dict) for every JSON line received; non-JSON lines arrive as {"raw": line}."""
        self._handler = handler
        self._running = True

        def loop() -> None:
            while self._running:
                if self._io_wanted.is_set():          # or this loop takes the lock again before the other gets it
                    time.sleep(0.001)
                    continue
                self._pump()

        self._reader = threading.Thread(target=loop, daemon=True)
        self._reader.start()

    def request(self, cmd: Cmd, reply_t: int, timeout: float = 0.5) -> Optional[dict]:
        """Send cmd and return the first frame with "T" == reply_t, or None after timeout seconds. Works with the
        reader running (it hands the frame over; the handler still gets it too) and without it."""
        q: queue.Queue = queue.Queue()
        entry = (reply_t, q)
        with self._wlock:
            self._waiters.append(entry)
        try:
            reader = self._reader
            own = reader is None or not reader.is_alive() or threading.current_thread() is reader
            t0 = time.perf_counter()
            self.send(cmd)
            deadline = time.monotonic() + timeout
            while True:
                left = deadline - time.monotonic()
                try:
                    msg = q.get_nowait() if own else q.get(timeout=max(0.0, left))
                    self.last_rtt = time.perf_counter() - t0
                    return msg
                except queue.Empty:
                    if not own or left <= 0:
                        return None
                    self._pump()
        finally:
            with self._wlock:
                self._waiters.remove(entry)

    def _port_baud(self, baud: int) -> None:
        self._io_wanted.set()
        try:
            with self._io:
                self._ser.baudrate = baud
                self._ser.reset_input_buffer()
                self._buf.clear()
        finally:
            self._io_wanted.clear()
        self.baud = baud

    def set_baud(self, baud: int, trial_ms: int = 3000) -> bool:
        """Move board and port to another speed. True: both are there and a command got through. False: the line is
        back at a speed that works (the board returns by itself when its trial ends, which this waits for), or the
        firmware has no {"T":163}."""
        if baud == self.baud:
            return True
        ask = commands.serial_baud(baud, trial_ms if baud != commands.SERIAL_BOOT_BAUD else None)
        reply = self.request(ask, 1022)
        if not reply or reply.get("baud") != baud:
            return False
        end = time.monotonic() + trial_ms / 1000.0
        try:
            self._port_baud(baud)
            for _ in range(3):
                check = self.request(commands.serial_baud(), 1022, timeout=0.3)
                if check and check.get("baud") == baud:
                    return True
        except (ValueError, OSError):
            pass                                                 # this port cannot be set to that speed
        self._port_baud(int(reply.get("was", commands.SERIAL_BOOT_BAUD)))
        time.sleep(max(0.0, end - time.monotonic()) + 0.2)      # the board's trial runs out
        self.find_baud()
        return False

    def find_baud(self, rates: Optional[tuple] = None, timeout: float = 0.2) -> Optional[int]:
        """Find the speed the board is at and set the port to it: the port's own speed first, then 115200, then
        rates. None: no answer at any (the port is put back as it was). Two rounds, because bytes sent at a wrong
        speed are what makes a board at a fast speed return to 115200, possibly after 115200 was tried."""
        start = self.baud
        order = []
        for b in (start, commands.SERIAL_BOOT_BAUD) + tuple(rates or self.FIND_ORDER):
            if b not in order:
                order.append(b)
        for _ in range(2):
            for b in order:
                if b != self.baud:
                    self._port_baud(b)
                for _ in range(2):
                    if self.request(commands.serial_baud(), 1022, timeout=timeout):
                        return b
        self._port_baud(start)
        return None

    def fast_link(self, baud: int = 921600, echo: bool = False, trial_ms: int = 3000) -> int:
        """Set the line up for a host that talks a lot: command echo off (the board repeats every command line by
        default) and `baud` at both ends. Returns the speed in force, which is the old one when the firmware, the
        port or the wire cannot do `baud`. Call it again after the board restarts (it boots at 115200)."""
        if self.request(commands.serial_baud(), 1022) is None:
            if self.request(commands.feedback_request(), 1001) is not None:
                return self.baud                                 # a firmware without {"T":163}
            if self.find_baud() is None:
                return self.baud
        if not echo:
            self.send(commands.echo(False))
        if baud != self.baud:
            self.set_baud(baud, trial_ms)
        return self.baud

    def close(self) -> None:
        self._running = False
        if self._reader:
            self._reader.join(timeout=1.0)
        self._ser.close()


class HttpTransport:
    """GET http://<host>/js?json=<cmd>. The response body (if JSON) is passed to the handler.

    Each command is its own TCP connection: the board's web server (Arduino WebServer) answers "Connection: close",
    so there is nothing to keep open. timeout covers the request and its reply; connect_timeout (default: timeout)
    covers opening the connection. With connect_tries > 1 a second attempt to open it starts connect_hedge seconds
    after the first, and the first carries on: whichever opens first is used and the other is closed. Nothing has
    been sent at that point, so the command cannot arrive twice. A first packet lost on the way then costs
    connect_hedge instead of the kernel's 1 s wait, and one that is only late still gets its full connect_timeout.
    last_rtt is the newest command's round trip, seconds."""

    def __init__(self, host: str = "192.168.4.1", timeout: float = 1.0, connect_timeout: Optional[float] = None,
                 connect_tries: int = 1, connect_hedge: float = 0.35):
        self._host = host
        self._timeout = timeout
        self._connect_timeout = timeout if connect_timeout is None else connect_timeout
        self._tries = max(1, int(connect_tries))
        self._hedge = connect_hedge
        self._handler: Optional[FeedbackHandler] = None
        self.last_rtt: Optional[float] = None
        self.connect_retries = 0          # how many times a second attempt to connect was started

    def _target(self, attempt: int) -> tuple:
        """(family, type, proto, address) for one attempt to connect (the tests point an attempt elsewhere)."""
        probe = http.client.HTTPConnection(self._host)          # only to split "host:port" the usual way
        family, kind, proto, _, addr = socket.getaddrinfo(probe.host, probe.port, type=socket.SOCK_STREAM)[0]
        return family, kind, proto, addr

    def _connect(self) -> socket.socket:
        deadline = time.monotonic() + self._connect_timeout
        racing, started, hedge_at, last, won = [], 0, 0.0, None, None
        sel = selectors.DefaultSelector()
        try:
            while True:
                now = time.monotonic()
                if started < self._tries and now < deadline and (not racing or now >= hedge_at):
                    family, kind, proto, addr = self._target(started)
                    s = socket.socket(family, kind, proto)
                    s.setblocking(False)
                    s.connect_ex(addr)                           # returns at once; the selector says how it went
                    sel.register(s, selectors.EVENT_WRITE)
                    racing.append(s)
                    started += 1
                    self.connect_retries += started > 1
                    hedge_at = now + self._hedge
                if not racing and (started >= self._tries or now >= deadline):
                    raise last or TimeoutError("timed out")
                if now >= deadline:
                    raise TimeoutError("timed out")
                wake = min(deadline, hedge_at) if started < self._tries else deadline
                for key, _ in sel.select(max(0.0, wake - now)):
                    s = key.fileobj
                    sel.unregister(s)
                    racing.remove(s)
                    err = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    if err == 0:
                        won = s
                        s.setblocking(True)
                        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        return s
                    s.close()
                    last = OSError(err, os.strerror(err))
        finally:
            for s in racing:
                if s is not won:
                    s.close()
            sel.close()

    def send(self, cmd: Cmd) -> None:
        path = "/js?json=" + urllib.parse.quote(encode(cmd))
        t0 = time.perf_counter()
        conn = http.client.HTTPConnection(self._host, timeout=self._timeout)
        conn.sock = self._connect()
        try:
            conn.sock.settimeout(self._timeout)
            conn.request("GET", path, headers={"Connection": "close"})
            resp = conn.getresponse()
            body = resp.read().decode(errors="replace").strip()
            if resp.status >= 400:
                raise OSError(f"HTTP {resp.status} from {self._host}")
        finally:
            conn.close()
        self.last_rtt = time.perf_counter() - t0
        if self._handler and body:
            try:
                msg = json.loads(body)
                self._handler(msg if isinstance(msg, dict) else {"raw": body})
            except json.JSONDecodeError:
                self._handler({"raw": body})

    def start_reader(self, handler: FeedbackHandler) -> None:
        self._handler = handler

    def close(self) -> None:
        pass
