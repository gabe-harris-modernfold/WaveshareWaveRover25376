# Communication

All control uses **JSON objects keyed by `"T"`**. The same JSON works on every transport.
Full reference: [json-command-set.md](json-command-set.md).

## Transports

| Transport | Details |
|---|---|
| USB-C (CP2102) | 115200 8N1 at boot, newline-terminated. Project firmware 2026-12-23: a host can ask for up to 2000000 baud with `T:163` ([serial link](serial-link.md); what the USB bridge passes is not measured ⚠️). Windows `COMx`, Linux `/dev/ttyUSB0`. **Most reliable.** Linux: add the user to `dialout`; consider a udev symlink `/dev/rover` |
| 40-pin UART | ESP32 UART0 (GPIO 1/3), shared with the USB CP2102. Pi pins 8 (TX) / 10 (RX); Pi 4 `/dev/serial0` (ttyS0), Pi 5 `/dev/ttyAMA0`, Orange Pi Zero 2W `/dev/ttyS0` ⚠️. Disable the serial console first. Often garbled for owners. The Orange Pi Zero 2W bridge is meant to run this faster than 115200 baud ([serial link](serial-link.md), not yet verified ⚠️) |
| HTTP over WiFi | `GET http://<ip>/js?json=<url-encoded JSON>`. The response body carries the reply JSON. **One connection per command and one client at a time** (Arduino `WebServer`, always `Connection: close`), so a host should have a single writer and send motion ahead of polls, as [Rover Deck's link](../../guides/rover-deck.md#the-link-one-writer-motion-first) does. Round trip measured 2026-12-22 over home Wi-Fi: 30 ms at best, 70 to 190 ms median, 500 ms worst ([robot-spec](../../ai-context/robot-spec.md)) |
| Web UI | `http://192.168.4.1` (AP). Shows voltage, RSSI, heading, IP, MAC. SLOW / MIDDLE / FAST buttons. Command box. Chromium browsers |
| ESP-NOW | Peer-to-peer between ESP32 boards. Follower by default. `cmd:1` + `megs` lets one rover drive others |

## WiFi

- A new unit boots in mode 1 (AP only): there is no `wifiConfig.json` yet, so the default `WIFI_MODE_ON_BOOT = 1` applies (`wifi_ctrl.h:19`; boot log "wifi mode on boot: AP", verified 2026-12-17). After the first successful STA join the firmware switches to mode 3 (AP+STA) (`defaultModeToAPSTA`, `wifi_ctrl.h:26`). AP SSID `UGV`, password `12345678`, IP `192.168.4.1`.
- Join a network: `{"T":404,"ap_ssid":"UGV","ap_password":"12345678","sta_ssid":"<ssid>","sta_password":"<pw>"}`. The STA IP shows on the OLED "ST" line (project firmware: the screen is dark from 1 min after boot; `{"T":-3}` lights it for a minute).
- WiFi broken: `{"T":604}` (clear NVS), then `{"T":600}` (reboot).
- **Security:** the default AP password is public. Change it with `T:402` before using a shared site network.

## Heartbeat / watchdog

The firmware stops the motors when no motion command arrives within `HEART_BEAT_DELAY` (default 3000 ms;
set with `{"T":136,"cmd":ms}`). Hosts must stream motion at ≥ 2–5 Hz. `core.Rover` does this automatically.

## Feedback

| Frame | When |
|---|---|
| `T:1001` base info | Continuous after `{"T":131,"cmd":1}` (default off in v0.9); once on `{"T":130}` |
| `T:1002` IMU | On `{"T":126}`. Project firmware 2026-12-23: pushed for every new sample after `{"T":131,"imu":10}` ([serial link](serial-link.md)) |
| Echo of commands | Default **on** in v0.9 (`uartCmdEcho = 1`). Disable with `{"T":143,"cmd":0}` |
| Debug text | `InfoPrint = 1` default. Plain text lines mixed in. Disable with `{"T":605,"cmd":0}` |

Hosts must tolerate non-JSON lines. The core `SerialTransport` passes them through as `{"raw": ...}`.

## Vendor Python demos (in `reference/vendor-code/python_demos/`)

- `serial_simple_ctrl.py <port>`: interactive JSON over serial, with a reader thread.
- `http_simple_ctrl.py <ip>`: interactive JSON over HTTP.
