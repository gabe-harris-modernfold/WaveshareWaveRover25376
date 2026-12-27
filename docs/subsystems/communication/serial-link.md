# Fast serial link (ESP32 ↔ host on the UART)

Project firmware from 2026-12-23. For the host on the ESP32's serial line: the Orange Pi Zero 2W on the 40-pin
header (the planned robot node, see [architecture](../../project/architecture.md)), or a PC on the board's USB port.
Stock firmware has none of this.

Sources: `firmware/wave_rover/serial_link.h`, `baud_trial.h`, `ugv_advance.h`, `core/wave_rover/transport.py`;
checks on the unit over Wi-Fi 2026-12-23 (`firmware/backups/serial-1223-streams.json`, not in git).

> ⚠️ **No serial host was connected when this was built.** The firmware side was checked on the unit over Wi-Fi
> (the command, the trial, the frame counters). That bytes arrive intact at a host at 921600 baud, on the Zero's UART
> or through the USB bridge, is **not verified**. Run `serial_probe.py` (below) when the Zero is on the header.

## Why

At 115200 baud the line carries 11.5 kB a second, so the size of a frame sets how fast anything can go:

| Frame | Bytes | At 115200 | At 921600 |
|---|---|---|---|
| `T:1002` IMU frame | 191 (measured) | 17 ms | 2.1 ms |
| `T:1001` with a thermal picture | 459 (measured) | 40 ms | 5.0 ms |
| `T:1001` with every sensor reading | about 1,200 | 104 ms | 13 ms |

Times are bytes × 10 bits ÷ baud. A host that asks `{"T":126}` for every IMU sample cannot get more than about
50 a second at 115200, whatever else it does.

## What there is

| Part | What it does |
|---|---|
| Line speed, `{"T":163}` | The host asks for 230400 to 2000000 baud; the board answers at the old speed and switches |
| Pushed IMU frames, `{"T":131,"imu":10}` | The board sends a `T:1002` frame for every new IMU sample, with the sample's time. No polling |
| Paced streams | Stream frames are queued only while the line is nearly idle (what it sends in 5 ms), so what arrives is fresh; the `T:1001` stream sends no faster than the IMU is read |
| A read with the motion command, `"fb":126` or `"fb":130` | One round trip for drive plus read ([command set](json-command-set.md#chassis-motion)); works on serial as over HTTP |
| Host: `SerialTransport.fast_link()` | Echo off, speed up at both ends, and back to a working line if that fails |
| Host: reader in chunks | One read for whatever arrived, split into lines, instead of a read per byte |

Already there since 2026-12-22: 2 kB receive and 4 kB transmit buffers on the board, and replies that do not block
`loop()`.

## Line speed

```json
{"T":163}
{"T":163,"baud":921600}
{"T":163,"baud":921600,"trial":1000}
{"T":163,"baud":115200}
```

Reply: `{"T":1022,"baud":921600,"was":115200,"trial":3000,"boot":115200,"rates":[115200,230400,460800,500000,576000,921600,1000000,1500000,2000000]}`.
`baud` is the speed in force once the reply has gone out. `err` names a speed that is not on the list.

Rules (in `baud_trial.h`, tested on the PC with `python firmware/host_tests/run.py`):

- **Every boot starts at 115200.** The speed is not stored. The ESP32's boot messages are at 115200 too.
- **Trial.** A speed above 115200 must carry one JSON line within the trial time (3 s; `trial` 300 to 30000 ms), or
  the board returns to the speed it had and logs a warning. Checked on the unit: asked for 921600 with a 1 s trial
  and no host on the line, it was back at 115200 after 1 s with the log line
  `serial: no command came at 921600 baud, back to 115200`.
- **Junk rule.** At a speed above 115200, 16 bytes that are not text with no good command for 2 s send the board
  back to 115200. This is what a host at another speed looks like (a serial monitor at 115200, a bridge that
  restarted). Tested on the PC only ⚠️.
- The command also works over HTTP, so a line left at a speed nobody talks can be looked at and put back from
  Wi-Fi: `{"T":163,"baud":115200}`.
- Bytes still queued leave at the old speed first; the board waits at most 200 ms for that.

Which speeds the wire can do is not measured ⚠️. The ESP32 UART goes to 3 Mbaud on paper. On the Orange
Pi Zero 2W, 921600 may be out of reach: if its UART runs from the usual 24 MHz Allwinner clock (inference), only
1500000 divided by a whole number works, so try **1500000**, then **500000**. On a Raspberry Pi or a USB bridge, start
with 921600.

## Pushed IMU frames

`{"T":131,"imu":10}` sends one `T:1002` frame per new IMU sample, no closer together than the given ms (10 to 60000;
`0` switches it off). Each frame has the usual `T:1002` fields plus `ms`: the board's `millis()` when the sample was
taken, so the host does not have to guess the sample time from when the frame arrived. `{"T":131,"cmd":1}` (the
`T:1001` stream) is separate and can run at the same time. Both are off after a boot. `T:152` reports `imums`.

A sample the line has no room for is left out and counted (`ser.imu_skip` in `T:1019`), never queued behind.

Measured on the unit, 5 s each, with nobody reading the line and Rover Deck polling over Wi-Fi about 10 times a
second meanwhile:

| Line speed | Pushed IMU frames a second | Samples left out a second | `loop()` passes a second |
|---|---|---|---|
| (no stream) | 0 | 0 | 5,280 |
| 115200 | 34 | 84 | 5,100 |
| 230400 | 75 | 38 | 4,920 |
| 921600 | 89 | 1 | 4,400 |
| 921600, with the `T:1001` stream too | 86, plus 87 `T:1001` | 0 | 4,000 |

89 a second is every sample: the IMU task runs 96 times a second idle and about 90 while it streams.
Building and queuing one IMU frame takes up to 0.9 ms of `loop()`, a `T:1001` frame up to 2.4 ms.

## Host side

```python
from wave_rover import SerialTransport, commands

link = SerialTransport("/dev/ttyS0")
link.start_reader(on_frame)
link.fast_link(921600)                 # returns the speed in force
link.send(commands.imu_stream(10))
```

- `fast_link(baud)`: switches the command echo off (`T:143`), then asks for `baud`. Returns the speed in force: the
  old one when the firmware has no `T:163`, or when the port or wire cannot do the speed.
- `set_baud(baud)`: the exchange itself. On failure it waits for the board's trial to end and finds the line again.
- `find_baud()`: for a board left at another speed (this program restarted, or the board did). Tries the port's own
  speed, 115200, then 921600, 460800, 230400, 1000000.
- `request(cmd, reply_t)`: sends a command and returns its reply; `last_rtt` is the round trip.
- **After the board restarts, call `fast_link()` again**, and switch the streams on again. The ROS driver does this
  when no frame has come for 2 s (parameters `fast_baud`, `imu_stream_ms`, both off by default; not run ⚠️).
- `local/cli.py`, `teleop_keyboard.py`, `teleop_gamepad.py`: `--serial <port> --fast-baud 921600`.

Tested against a fake board that follows the firmware's rules: `python -m pytest core/tests -q` (11 drills: a port
that cannot do the speed, an old firmware, a restarted host, a restarted board, speed change while frames stream).

## Check it on the real line

```bash
python firmware/tools/serial_probe.py --port /dev/ttyS0 --baud 1500000
```

Times `T:126`, `T:130` and `T:163` round trips at 115200 and at the fast speed, counts pushed IMU frames at both, and
leaves the line at 115200 with the streams off. Reads and serial settings only; it never sends a motion command.
"not reached: stayed at 115200" means the port or the wire cannot do that speed.

On the Orange Pi Zero 2W the header UART is the Linux debug console until it is freed, see the
[setup guide](../../guides/orange-pi-setup.md#5-serial-link-to-the-esp32-header-pins-810). On a Raspberry Pi use the PL011
([old guide](../../guides/raspberry-pi-setup.md#5-serial-link-to-the-esp32-40-pin-uart)).

## Limits

- **New sensor readings ride once.** A ToF, thermal, light or radar reading goes out in the next `T:1001` frame,
  whoever gets it. With the serial stream on and another client polling `T:130` over Wi-Fi (Rover Deck), the two
  split the readings between them. Use one reader of `T:1001` at a time.
- **The `T:1001` stream is capped at the IMU rate.** With short frames it ran at 108 to 140 frames a second at
  115200 baud before; it now sends at most one frame per 10 ms (51 a second measured at 115200, 85 at 921600).
  The frames above that repeated the same attitude.
- At 115200 the pushed IMU frames reach only 34 a second. Use them with a faster line.
- Not verified ⚠️: reception at any speed above 115200, the junk rule on hardware, round-trip times over serial.
