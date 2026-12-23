"""Transports to the ESP32 driver board: serial (UART/USB) and HTTP (WiFi)."""
from __future__ import annotations

import http.client
import json
import os
import selectors
import socket
import threading
import time
import urllib.parse
from typing import Callable, Optional

from .commands import Cmd, encode

FeedbackHandler = Callable[[dict], None]


class SerialTransport:
    """Newline-delimited JSON over UART or USB at 115200 baud."""

    def __init__(self, port: str, baud: int = 115200, timeout: float = 0.1, reset: bool = True):
        """reset=False opens the port with DTR and RTS low, so a USB-serial ESP32 board is not reset by the opening
        (it carries on as it was, without a boot)."""
        import serial  # pyserial

        if reset:
            self._ser = serial.Serial(port, baud, timeout=timeout)
        else:
            self._ser = serial.Serial()
            self._ser.port, self._ser.baudrate, self._ser.timeout = port, baud, timeout
            self._ser.dtr = self._ser.rts = False
            self._ser.open()
        self._lock = threading.Lock()
        self._reader: Optional[threading.Thread] = None
        self._running = False

    def send(self, cmd: Cmd) -> None:
        line = (encode(cmd) + "\n").encode()
        with self._lock:
            self._ser.write(line)

    def start_reader(self, handler: FeedbackHandler) -> None:
        """Call handler(dict) for every JSON line received; non-JSON lines arrive as {"raw": line}."""
        self._running = True

        def loop() -> None:
            while self._running:
                raw = self._ser.readline()
                if not raw:
                    continue
                text = raw.decode(errors="replace").strip()
                if not text:
                    continue
                try:
                    msg = json.loads(text)
                    if not isinstance(msg, dict):
                        msg = {"raw": text}
                except json.JSONDecodeError:
                    msg = {"raw": text}
                handler(msg)

        self._reader = threading.Thread(target=loop, daemon=True)
        self._reader.start()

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
