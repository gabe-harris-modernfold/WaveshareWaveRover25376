"""Transports to the ESP32 driver board: serial (UART/USB) and HTTP (WiFi)."""
from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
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
    """GET http://<host>/js?json=<cmd>. The response body (if JSON) is passed to the handler."""

    def __init__(self, host: str = "192.168.4.1", timeout: float = 1.0):
        self._base = f"http://{host}/js?json="
        self._timeout = timeout
        self._handler: Optional[FeedbackHandler] = None

    def send(self, cmd: Cmd) -> None:
        url = self._base + urllib.parse.quote(encode(cmd))
        with urllib.request.urlopen(url, timeout=self._timeout) as resp:
            body = resp.read().decode(errors="replace").strip()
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
