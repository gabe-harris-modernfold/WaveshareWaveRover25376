"""Builders for the ESP32 JSON command set.

See docs/subsystems/communication/json-command-set.md. Each function returns a dict that a
transport serialises to JSON.
"""
from __future__ import annotations

import json
from typing import Any, Dict

Cmd = Dict[str, Any]

SPEED_LIMIT = 0.5   # T:1 range is [-0.5, 0.5]; 0.5 = 100 % PWM
PWM_LIMIT = 255


def _clamp(v: float, lim: float) -> float:
    return max(-lim, min(lim, v))


# Motion -------------------------------------------------------------------
FB_READS = (1, 126, 130)   # "fb" on a motion command: 130 (or 1) brings back T:1001, 126 the IMU frame T:1002


def _with_fb(cmd: Cmd, fb: int | None) -> Cmd:
    """Project firmware from 2026-12-23: a motion command can carry one read, so driving and reading is one round
    trip. Older and stock firmware ignore the key and answer nothing."""
    if fb:
        if fb not in FB_READS:
            raise ValueError(f"fb must be one of {FB_READS}, got {fb}")
        cmd["fb"] = int(fb)
    return cmd


def speed(left: float, right: float, fb: int | None = None) -> Cmd:
    """T:1 CMD_SPEED_CTRL. left/right in [-0.5, 0.5] (fraction of full PWM x 0.5). fb: see _with_fb."""
    return _with_fb({"T": 1, "L": round(_clamp(left, SPEED_LIMIT), 3), "R": round(_clamp(right, SPEED_LIMIT), 3)}, fb)


def stop() -> Cmd:
    return speed(0.0, 0.0)


def pwm(left: int, right: int) -> Cmd:
    """T:11 raw PWM (debug only)."""
    return {"T": 11, "L": int(_clamp(left, PWM_LIMIT)), "R": int(_clamp(right, PWM_LIMIT))}


def ros_ctrl(linear_x: float, angular_z: float, fb: int | None = None) -> Cmd:
    """T:13. Vendor documents this as encoder-only; likely ineffective on WAVE ROVER. fb: see _with_fb."""
    return _with_fb({"T": 13, "X": linear_x, "Z": angular_z}, fb)


# Display ------------------------------------------------------------------
def oled_text(line: int, text: str) -> Cmd:
    if not 0 <= line <= 3:
        raise ValueError("OLED line must be 0-3")
    return {"T": 3, "lineNum": line, "Text": text}


def oled_restore() -> Cmd:
    return {"T": -3}


# Safety -------------------------------------------------------------------
HEARTBEAT_MIN_MS, HEARTBEAT_MAX_MS = 200, 3000


def heartbeat(ms: int) -> Cmd:
    """T:136 motion failsafe: motors stop after `ms` without a motion command.

    The firmware does not validate this (defect F1): a value <= 0 disables the failsafe, so refuse anything outside 200..3000.
    """
    if not HEARTBEAT_MIN_MS <= ms <= HEARTBEAT_MAX_MS:
        raise ValueError(f"heartbeat must be {HEARTBEAT_MIN_MS}..{HEARTBEAT_MAX_MS} ms, got {ms}")
    return {"T": 136, "cmd": int(ms)}


# Sensors / feedback -------------------------------------------------------
def imu_request() -> Cmd:
    return {"T": 126}


def feedback_request() -> Cmd:
    return {"T": 130}


def i2c_scan(quick: bool = False) -> Cmd:
    """Scan the ESP32 I2C bus; reply {"T":1006,"n":k,"addr":[...],"name":[...],"us":t}.

    quick=True probes only the known addresses (about 10x less bus time). Project firmware only, not stock v0.9.
    """
    return {"T": 145, "q": 1} if quick else {"T": 145}


def tof_frame() -> Cmd:
    """One SEN0628 8x8 frame; reply {"T":1007,"ok":1,"d":[64]}. Stops the motors; first call blocks ~5 s. Project firmware only."""
    return {"T": 146}


def eyes_emote(emote: int) -> Cmd:
    """JD RGB Eyes still emote: 0 off, 1 happy, 2 sad, 3 angry, 4 surprised, 5 calm. Project firmware only.
    Switches the emote engine off (eyes_engine(on=True) hands the eyes back): for animated emotes use eyes_engine."""
    return {"T": 147, "e": int(emote)}


def as7341_read(gain: int | None = None, led_ma: int | None = None) -> Cmd:
    """One AS7341 spectral reading (F1-F8, clear, NIR); gain 0-10 = 0.5x..512x. Project firmware only.

    led_ma: light the board's two white LEDs for this reading, 4-20 mA (the firmware's limit); off again after."""
    cmd: Cmd = {"T": 149}
    if gain is not None:
        cmd["g"] = max(0, min(10, int(gain)))
    if led_ma:
        cmd["led"] = max(4, min(20, int(led_ma)))
    return cmd


def c4001_read(mode: int | None = None) -> Cmd:
    """One C4001 radar reading; mode 0 presence, 1 speed and range (switching blocks ~1.5 s). Project firmware only."""
    if mode is None:
        return {"T": 150}
    if mode not in (0, 1):
        raise ValueError("C4001 mode must be 0 (presence) or 1 (speed and range)")
    return {"T": 150, "m": mode}


def amg8833_read(average: bool | None = None) -> Cmd:
    """One AMG8833 8x8 thermal frame; reply {"T":1011,"ave":0|1,"th":C,"t":[64 C]}. Project firmware only.

    average True / False first turns the sensor's own twice-moving-average output on / off (kept until reboot; the
    background poller's frames use it too). None leaves it as it is."""
    if average is None:
        return {"T": 151}
    return {"T": 151, "ave": 1 if average else 0}


def eyes_led(index: int, r: int, g: int, b: int) -> Cmd:
    """One JD RGB Eyes LED, index 0-17, levels 0-7. Project firmware only."""
    if not 0 <= index <= 17:
        raise ValueError("eyes LED index must be 0-17 (index 30 would rewrite the I2C address)")
    lv = lambda v: max(0, min(7, int(v)))
    return {"T": 148, "i": int(index), "r": lv(r), "g": lv(g), "b": lv(b)}


SENSOR_STREAM_MIN_MS = {"tof": 100, "amg": 100, "as": 200, "rad": 50}


def sensor_stream(tof: int | None = None, amg: int | None = None, as7341: int | None = None,
                  rad: int | None = None) -> Cmd:
    """Background read interval (ms, 0 = off) per P1 sensor; new readings ride in T:1001 under tof/amg/as/rad.

    Arguments left as None keep the board's current value; with none given the board only reports (T:1012).
    The firmware raises intervals below SENSOR_STREAM_MIN_MS to the minimum. Project firmware only.
    """
    cmd: Cmd = {"T": 152}
    for key, v in (("tof", tof), ("amg", amg), ("as", as7341), ("rad", rad)):
        if v is not None:
            if v < 0:
                raise ValueError(f"{key} interval must be >= 0 ms")
            cmd[key] = int(v)
    return cmd


def sensor_power(amg: bool | None = None, as7341: bool | None = None, rad: bool | None = None,
                 oled: bool | None = None, imu: bool | None = None, ina: bool | None = None,
                 eyes: bool | None = None) -> Cmd:
    """Switch I2C chips on (True) or into their own low-power mode (False) (T:156, replies T:1015).

    amg AMG8833 sleep, as7341 AS7341 LEDs off + power off, rad C4001 stop, oled SSD1306 display + charge pump off,
    imu QMI8658C + AK09918C off (r/p/y and the raw values freeze), ina INA219 power-down (v freezes),
    eyes JD eyes: tired, sleepy, tired, sleepy, asleep (about 12 s, the reply's "wind" ms), then dark with the emote
    engine off (as eyes_engine(on=False)); any eyes command during or after lights them again. eyes=True plays
    a wake-up (sleepy, surprised, curious, happy, about 9 s, the reply's "wake" ms) and restarts auto emote's idle
    clock, also when the eyes are already on.
    Arguments left as None keep their state; with none given the board only reports. While off, T:149/150/151
    reply err -7, the T:152 poller skips the sensor, and T:1001/T:1012 list it under "off". RAM only: all on
    after a reset. The SEN0628 ToF has no low-power mode, so there is no tof argument (the firmware refuses
    "tof":0). Project firmware only (sensor_sleep.h).
    """
    cmd: Cmd = {"T": 156}
    for key, v in (("amg", amg), ("as", as7341), ("rad", rad), ("oled", oled), ("imu", imu), ("ina", ina),
                   ("eyes", eyes)):
        if v is not None:
            cmd[key] = 1 if v else 0
    return cmd


def sleep_mode(asleep: bool = True, **keep: bool) -> Cmd:
    """Sleep mode (T:156 "all"): every switch of sensor_power off at once, eyes included; asleep=False wakes all.

    Keyword overrides use sensor_power's names and win for that one, e.g. sleep_mode(ina=True) keeps the battery
    voltage coming. The ToF keeps running (no low-power mode). Project firmware only (sensor_sleep.h).
    """
    cmd: Cmd = {"T": 156, "all": 0 if asleep else 1}
    cmd.update({k: v for k, v in sensor_power(**keep).items() if k != "T"})
    return cmd


SENSOR_HISTORY_KEYS = ("tof", "amg", "as", "rad", "imu")


def sensor_history(sensor: str | None = None, since: int | None = None, n: int | None = None,
                   clear: bool = False) -> Cmd:
    """Read the board's 30 s ring buffers (T:158 -> T:1017). Project firmware only.

    No sensor: a summary of every ring. sensor (tof, amg, as, rad or imu): its readings, oldest first, as rows
    [board ms, ...]. since: only rows with board ms > since (page on from the last row of a reply). n: at most n rows
    ("more": 1 in the reply when newer ones remain); over serial the board caps an unbounded request at a few rows,
    over HTTP it sends the whole window. clear: empty every ring first.
    """
    cmd: Cmd = {"T": 158}
    if sensor is not None:
        if sensor not in SENSOR_HISTORY_KEYS:
            raise ValueError(f"sensor must be one of {SENSOR_HISTORY_KEYS}")
        cmd["s"] = sensor
    if since is not None:
        if since < 0:
            raise ValueError("since must be >= 0 ms")
        cmd["since"] = int(since)
    if n is not None:
        if n < 1:
            raise ValueError("n must be >= 1")
        cmd["n"] = int(n)
    if clear:
        cmd["clr"] = 1
    return cmd


def diagnostics(tasks: bool = True, reset: bool = False) -> Cmd:
    """Board health (T:160 -> T:1019). Project firmware only.

    Build, uptime, why the board booted, loop rate and longest pass, heap, serial and command counters, IMU read
    mode and errors, battery, motor guard, Wi-Fi, log levels, crash record count. tasks: include the time each
    loop() task takes ([name, runs, average us, longest us]). reset: start the loop timings again afterwards.
    """
    cmd: Cmd = {"T": 160}
    if not tasks:
        cmd["tasks"] = 0
    if reset:
        cmd["rst"] = 1
    return cmd


def event_log(n: int | None = None, since: int | None = None, boot: bool = False, level: int | None = None,
              keep: int | None = None, echo: int | None = None, clear: bool = False) -> Cmd:
    """Read the board's event log (T:161 -> T:1020). Project firmware only.

    The log is kept over a reset (not over a power cycle); a "B" line marks each boot. Lines come as
    [board ms, letter (E, W, I, D or B), text]. n: the last n lines (with since: the first n after it). since: only
    lines after that position (the "next" of an earlier reply), for following the log. boot: only this boot's lines.
    level: only lines at least that severe (1 error, 2 warning, 3 info, 4 debug). keep: the level kept from now on
    (3 at boot). echo: the level also sent on serial as it happens (2 at boot, 0 none). clear: empty the log first.
    """
    cmd: Cmd = {"T": 161}
    if n is not None:
        if not 1 <= n <= 65535:
            raise ValueError("n must be 1..65535")
        cmd["n"] = int(n)
    if since is not None:
        if since < 0:
            raise ValueError("since must be >= 0")
        cmd["since"] = int(since)
    if boot:
        cmd["boot"] = 1
    for key, value, low in (("lvl", level, 1), ("keep", keep, 1), ("echo", echo, 0)):
        if value is not None:
            if not low <= value <= 4:
                raise ValueError(f"{key} must be {low}..4")
            cmd[key] = int(value)
    if clear:
        cmd["clr"] = 1
    return cmd


def crash_records(n: int | None = None, clear: bool = False, clear_dump: bool = False, nonce: bool = False) -> Cmd:
    """Crash records kept in the board's flash (T:162 -> T:1021). Project firmware only.

    No argument: why the board last booted, whether a core dump is in flash, and one line per record. n: that record
    in full (what was running, the black box, the core dump's backtrace addresses, the log before the reset).
    clear: delete the records; clear_dump (with clear): erase the core dump too. nonce: add a single-use nonce for
    GET /coredump. The deliberate test crashes ("test") are left to firmware/tools/crash.py.
    """
    cmd: Cmd = {"T": 162}
    if n is not None:
        if n < 1:
            raise ValueError("n must be >= 1")
        cmd["n"] = int(n)
    if clear:
        cmd["clr"] = 1
        if clear_dump:
            cmd["dump"] = 1
    elif clear_dump:
        raise ValueError("clear_dump needs clear")
    if nonce:
        cmd["nonce"] = 1
    return cmd


def eyes_frame_string(left: list, right: list | None = None) -> str:
    """Encode an eyes frame for T:153: each eye is 9 (r, g, b) tuples, levels 0-7, row-major from the top-left.

    With right=None the firmware mirrors the left eye onto the right (27 digits); otherwise both eyes are sent
    as given (54 digits, LED index order 0-17).
    """
    eyes = [left] if right is None else [left, right]
    out = []
    for eye in eyes:
        if len(eye) != 9:
            raise ValueError("each eye needs 9 (r, g, b) LEDs")
        for r, g, b in eye:
            for v in (r, g, b):
                if not 0 <= int(v) <= 7:
                    raise ValueError("eyes levels must be 0-7")
                out.append(str(int(v)))
    return "".join(out)


def _check_frame(frame: str) -> str:
    if len(frame) not in (27, 54) or any(c not in "01234567" for c in frame):
        raise ValueError("eyes frame must be 27 or 54 digits 0-7 (see eyes_frame_string)")
    return frame


def eyes_frame(frame: str, force: bool = False) -> Cmd:
    """Draw one custom eyes frame now (T:153 "p"); only changed LEDs are written unless force. Project firmware only."""
    cmd: Cmd = {"T": 153, "p": _check_frame(frame)}
    if force:
        cmd["f"] = 1
    return cmd


def eyes_animation(frames: list, ms: int = 100, loops: int = 0, force: bool = False) -> Cmd:
    """Play up to 8 custom eyes frames in the background, ms per frame (20-10000), loops (0 = until the next
    eyes command); the last frame stays on. Project firmware only."""
    if not 1 <= len(frames) <= 8:
        raise ValueError("eyes animation needs 1-8 frames")
    if not 20 <= ms <= 10000:
        raise ValueError("eyes animation ms must be 20-10000")
    if not 0 <= loops <= 10000:
        raise ValueError("eyes animation loops must be 0-10000")
    cmd: Cmd = {"T": 153, "a": [_check_frame(f) for f in frames], "ms": int(ms), "n": int(loops)}
    if force:
        cmd["f"] = 1
    return cmd


# The emote engine's 22 emotes, id 1-22 in this order (firmware/wave_rover/eyes_emote.h, EMO_NAME).
EYES_EMOTES = ("calm", "happy", "excited", "love", "curious", "thinking", "scanning", "focused", "surprised", "startled",
               "wary", "frustrated", "angry", "sad", "sleepy", "asleep", "dizzy", "tired", "confused", "determined", "alarmed", "sparkle")
# Light flashes on the AS7341 board's white LEDs, ids 1-8 (firmware eyes_emote.h FL_NAME)
EYES_FLASHES = ("pop", "heartbeat", "triple", "swell", "flicker", "fade", "landing", "twinkle")


def eyes_engine(emote: int | str | None = None, auto: bool | None = None, hold_ms: int | None = None,
                on: bool | None = None, brightness: int | None = None, names: bool = False,
                flashes: bool | None = None, flash: int | str | None = None) -> Cmd:
    """JD RGB Eyes emote engine (T:154, replies T:1013). Project firmware only. With no arguments it only reports.

    emote: 1-22 or a name from EYES_EMOTES. With auto emote on it holds for hold_ms (firmware default 6000,
    0 = until changed) and auto then carries on; with auto off it stays.
    auto: True lets the rover pick the emote from what it is doing (the boot default), False stops that.
    on: False switches the engine off and the eyes dark, True switches it back on.
    brightness: master brightness, 0-100 percent.  names: ask for the list of emote names in the reply.
    flashes: False stops auto emote flashing the AS7341 board's white LEDs at the moments it notices, True (the
    boot default) allows it.  flash: play one light flash now, 1-8 or a name from EYES_FLASHES."""
    cmd: Cmd = {"T": 154}
    if emote is not None:
        if isinstance(emote, str):
            if emote not in EYES_EMOTES:
                raise ValueError(f"eyes emote must be one of {', '.join(EYES_EMOTES)}")
            emote = EYES_EMOTES.index(emote) + 1
        if not 1 <= int(emote) <= len(EYES_EMOTES):
            raise ValueError(f"eyes emote must be 1-{len(EYES_EMOTES)}")
        cmd["e"] = int(emote)
    if hold_ms is not None:
        if not 0 <= int(hold_ms) <= 3600000:
            raise ValueError("eyes emote hold_ms must be 0-3600000")
        cmd["ms"] = int(hold_ms)
    if auto is not None:
        cmd["auto"] = 1 if auto else 0
    if on is not None:
        cmd["on"] = 1 if on else 0
    if brightness is not None:
        if not 0 <= int(brightness) <= 100:
            raise ValueError("eyes brightness must be 0-100")
        cmd["br"] = int(brightness)
    if flashes is not None:
        cmd["fl"] = 1 if flashes else 0
    if flash is not None:
        if isinstance(flash, str):
            if flash not in EYES_FLASHES:
                raise ValueError(f"eyes flash must be one of {', '.join(EYES_FLASHES)}")
            flash = EYES_FLASHES.index(flash) + 1
        if not 1 <= int(flash) <= len(EYES_FLASHES):
            raise ValueError(f"eyes flash must be 1-{len(EYES_FLASHES)}")
        cmd["flash"] = int(flash)
    if names:
        cmd["list"] = 1
    return cmd


def feedback_continuous(on: bool) -> Cmd:
    return {"T": 131, "cmd": 1 if on else 0}


def imu_stream(ms: int) -> Cmd:
    """Project firmware from 2026-12-23: push a T:1002 IMU frame on serial for every new sample, no closer than ms
    (10..60000; 0 = off). Each frame carries "ms", the board's millis() when the sample was taken. The T:1001 stream
    is left as it is. The line's speed sets how many fit: 34 a second at 115200 baud, 75 at 230400 and 89 (every
    sample) at 921600, measured on the unit as frames queued (serial_baud() changes the speed)."""
    ms = int(ms)
    if ms < 0 or ms > 60000:
        raise ValueError("imu stream interval must be 0 (off) or 10..60000 ms")
    return {"T": 131, "imu": ms}


SERIAL_BAUDS = (115200, 230400, 460800, 500000, 576000, 921600, 1000000, 1500000, 2000000)
SERIAL_BOOT_BAUD = 115200


def serial_baud(baud: int | None = None, trial_ms: int | None = None) -> Cmd:
    """Project firmware from 2026-12-23: report the serial line's speed (no arguments), or ask for another one.
    The board answers T:1022 at the present speed and then switches. A speed above 115200 has to carry one JSON
    line within trial_ms (default 3000) or the board returns to the speed it had; every boot starts at 115200.
    SerialTransport.set_baud() does the whole exchange."""
    cmd: Cmd = {"T": 163}
    if baud is not None:
        if int(baud) not in SERIAL_BAUDS:
            raise ValueError(f"baud must be one of {SERIAL_BAUDS}, got {baud}")
        cmd["baud"] = int(baud)
        if trial_ms is not None:
            if not 300 <= int(trial_ms) <= 30000:
                raise ValueError("trial_ms must be 300..30000")
            cmd["trial"] = int(trial_ms)
    return cmd


def echo(on: bool) -> Cmd:
    return {"T": 143, "cmd": 1 if on else 0}


# IO / modules -------------------------------------------------------------
def io_pwm(io4: int, io5: int) -> Cmd:
    return {"T": 132, "IO4": int(max(0, min(255, io4))), "IO5": int(max(0, min(255, io5)))}


MODULE_NONE, MODULE_ROARM_M2, MODULE_GIMBAL = 0, 1, 3


def module_type(kind: int) -> Cmd:
    return {"T": 4, "cmd": kind}


def gimbal(pan_deg: float, tilt_deg: float, spd: int = 0, acc: int = 0) -> Cmd:
    return {"T": 133, "X": pan_deg, "Y": tilt_deg, "SPD": spd, "ACC": acc}


# WiFi / ESP-NOW / missions ------------------------------------------------
def wifi_info() -> Cmd:
    """T:405 CMD_WIFI_INFO. Over HTTP the reply is {"ip", "rssi", "mac", "wifi_mode_on_boot", ...} with no "T" key.

    rssi is the board's signal on the network it has joined, dBm (0 when it is only its own hotspot). The reply also
    carries both Wi-Fi passwords in plain text: take what you need from it and never log the rest. Over serial the
    firmware prints the answer without a line end (wifi_ctrl.h), so it runs into the next line: ask over HTTP.
    """
    return {"T": 405}


def wifi_apsta(sta_ssid: str, sta_password: str, ap_ssid: str = "UGV", ap_password: str = "12345678") -> Cmd:
    return {"T": 404, "ap_ssid": ap_ssid, "ap_password": ap_password,
            "sta_ssid": sta_ssid, "sta_password": sta_password}


def espnow_mode(mode: int) -> Cmd:
    """0 = off, 3 = on (default)."""
    return {"T": 301, "mode": mode}


def espnow_add_peer(mac: str) -> Cmd:
    return {"T": 303, "mac": mac}


def espnow_remove_peer(mac: str) -> Cmd:
    return {"T": 304, "mac": mac}


def mission_append(name: str, step: Cmd) -> Cmd:
    return {"T": 222, "name": name, "step": json.dumps(step, separators=(",", ":"))}


def mission_delete(filename: str) -> Cmd:
    return {"T": 203, "name": filename}


def encode(cmd: Cmd) -> str:
    return json.dumps(cmd, separators=(",", ":"))
