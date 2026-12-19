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
def speed(left: float, right: float) -> Cmd:
    """T:1 CMD_SPEED_CTRL. left/right in [-0.5, 0.5] (fraction of full PWM x 0.5)."""
    return {"T": 1, "L": round(_clamp(left, SPEED_LIMIT), 3), "R": round(_clamp(right, SPEED_LIMIT), 3)}


def stop() -> Cmd:
    return speed(0.0, 0.0)


def pwm(left: int, right: int) -> Cmd:
    """T:11 raw PWM (debug only)."""
    return {"T": 11, "L": int(_clamp(left, PWM_LIMIT)), "R": int(_clamp(right, PWM_LIMIT))}


def ros_ctrl(linear_x: float, angular_z: float) -> Cmd:
    """T:13. Vendor documents this as encoder-only; likely ineffective on WAVE ROVER."""
    return {"T": 13, "X": linear_x, "Z": angular_z}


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
    """JD RGB Eyes emote: 0 off, 1 happy, 2 sad, 3 angry, 4 surprised, 5 calm. Project firmware only."""
    return {"T": 147, "e": int(emote)}


def as7341_read(gain: int | None = None) -> Cmd:
    """One AS7341 spectral reading (F1-F8, clear, NIR); gain 0-10 = 0.5x..512x. Project firmware only."""
    if gain is None:
        return {"T": 149}
    return {"T": 149, "g": max(0, min(10, int(gain)))}


def c4001_read(mode: int | None = None) -> Cmd:
    """One C4001 radar reading; mode 0 presence, 1 speed and range (switching blocks ~1.5 s). Project firmware only."""
    if mode is None:
        return {"T": 150}
    if mode not in (0, 1):
        raise ValueError("C4001 mode must be 0 (presence) or 1 (speed and range)")
    return {"T": 150, "m": mode}


def amg8833_read() -> Cmd:
    """One AMG8833 8x8 thermal frame; reply {"T":1011,"th":C,"t":[64 C]}. Project firmware only."""
    return {"T": 151}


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


def feedback_continuous(on: bool) -> Cmd:
    return {"T": 131, "cmd": 1 if on else 0}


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
