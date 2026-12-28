"""Rover Console: the two check lists, worked out from what the feed holds. No Qt.

sensor_rows: one row per chip on the I2C bus: is it there, is it switched on, is it being read, what does it say.
health_rows: one row per thing that can be wrong with the board or the link.
Each row's state is "ok", "warn", "fail", "off" or "na" (nothing to judge by). The limits are the firmware's own
where it has one (low battery 9.9 V, low heap 20 kB, a slow pass 250 ms: docs/subsystems/firmware/diagnostics.md);
the others are marked as guesses.
"""
import time

import _paths  # noqa: F401
import fusion
import perception as pc

# (scan name, label, part, usual address, T:156 key, T:152 key)
DEVICES = (
    ("imu", "IMU", "QMI8658C", "0x6B", "imu", None), ("mag", "MAGNETOMETER", "AK09918C", "0x0C", "imu", None),
    ("ina219", "POWER MONITOR", "INA219", "0x42", "ina", None), ("tof", "ToF 8x8", "SEN0628", "0x30", None, "tof"),
    ("thermal", "THERMAL 8x8", "AMG8833", "0x69", "amg", "amg"), ("spec", "SPECTRAL", "AS7341", "0x39", "as", "as"),
    ("radar", "RADAR", "C4001", "0x2A", "rad", "rad"), ("oled", "OLED", "SSD1306", "0x3C", "oled", None),
    ("eyes", "EYES", "JD RGB", "0x50", "eyes", None), ("speech", "SPEECH", "DFR0760", "0x40", None, None),
)
LOW_BATT_V = 9.9              # the firmware's own low-battery warning
USB_ONLY_V = 6.0              # below this the board is on USB power alone (Rover Deck's rule)
LOW_HEAP_B = 20000            # the firmware's own low-heap warning
WEAK_DBM = -75.0              # Rover Deck's rule of thumb
FIELD_UT = (15.0, 90.0)       # a believable total field at the magnetometer, hard iron included (a guess)
BAD_BOOTS = ("panic", "int_wdt", "task_wdt", "wdt", "brownout")


def f_of(c: float, unit: str = "F") -> float:
    return pc.c_to_f(c) if unit == "F" else c


def sensor_rows(feed, now: float, unit: str = "F") -> list:
    """[(label, part, address, state, detail)]"""
    scan, power, diag = feed.frame(1006), feed.frame(1015) or {}, feed.frame(1019) or {}
    found = dict(zip(scan.get("name", ()), scan.get("addr", ()))) if scan else None
    stream = feed.frame(1012) or {}
    errs = stream.get("errs") if isinstance(stream.get("errs"), dict) else {}
    out = []
    for name, label, part, addr, pkey, skey in DEVICES:
        there = None if found is None else name in found
        addr = (found or {}).get(name, addr)
        state, detail = "na", ""
        if pkey and power.get(pkey) == 0:
            state, detail = "off", "switched off (T:156)"
        elif there is False:
            state, detail = "fail", "does not answer on the bus"
        elif skey:
            state, detail = _p1(feed, now, skey, errs.get(skey), unit)
        elif name == "imu":
            im = diag.get("imu")
            age = feed.hist.age("gz", now)
            if not im:
                state, detail = ("ok", "answering") if age is not None and age < 2 else ("na", "no reading")
            elif im.get("mode") == "none" or im.get("down"):
                state, detail = "fail", "not answering"
            else:
                hz = feed.hist.last("imu_hz")
                detail = f"{im.get('mode')}, {im.get('khz', '?')} kHz" + (f", {hz:.0f} Hz" if hz else "") + f", {im.get('err', 0)} errors"
                state = "warn" if im.get("err") or im.get("fell") or im.get("mode") == "plain" else "ok"
        elif name == "mag":
            b = feed.hist.last("m_mag", now, 3.0)
            me = (diag.get("imu") or {}).get("mag_err", 0)
            if b is None:
                state, detail = "na", "no reading"
            else:
                odd = not FIELD_UT[0] <= b <= FIELD_UT[1]
                state = "warn" if odd or me else "ok"
                detail = f"field {b:.0f} uT" + (", odd: steel or a magnet near?" if odd else "") + (f", {me} errors" if me else "")
        elif name == "ina219":
            v, ma = feed.hist.last("v", now, 5.0), feed.hist.last("ma", now, 5.0)
            state = "na" if v is None else "ok"
            detail = "no reading" if v is None else f"{v:.2f} V" + (f", {ma:.0f} mA" if ma is not None else "")
        elif name == "eyes":
            e = feed.frame(1013, 10.0)
            if e:
                state = "ok" if e.get("present") and not e.get("nack") else "warn" if e.get("present") else "fail"
                detail = f"{e.get('name', '?')}, {e.get('nack', 0)} writes not acknowledged" if e.get("present") else "not answering"
            elif there:
                state, detail = "ok", "on the bus"
        elif name == "speech":
            s = feed.frame(1018, 30.0)
            if s and s.get("absent"):
                state, detail = "na", "not fitted"
            elif s:
                state, detail = ("warn" if s.get("err") else "ok"), f"{s.get('st', '?')}, {s.get('err', 0)} refused"
            elif there:
                state, detail = "ok", "on the bus"
        elif there:
            state, detail = "ok", "on the bus"
        out.append((label, part, addr, state, detail))
    return out


def _p1(feed, now: float, key: str, errs, unit: str) -> tuple:
    iv = feed.stream.get(key)
    hit = feed.senses.last.get(key)
    age = None if hit is None else now - hit[0]
    if iv == 0:
        return "na", "not being read (P1 READS off)"
    if age is None or age > max(3.0, 4.0 * (iv or 1000) / 1000.0):
        err = feed.senses.errs.get(key)
        if err and now - err[0] < 5.0:
            return "fail", f"read error {err[1]}"
        return ("fail", "no reading") if iv else ("na", "no reading yet")
    r = hit[1]
    if key == "tof":
        d = r.get("d") or []
        seen = [mm for mm in d if pc.tof_ok(mm)]
        text = f"{len(seen)}/64 zones" + (f", nearest {min(seen) / 1000:.2f} m" if seen else "")
        state = "ok" if seen else "warn"
    elif key == "amg":
        t = r.get("t") or [0]
        text = f"{f_of(min(t), unit):.0f} to {f_of(max(t), unit):.0f} {unit}, board {f_of(r.get('th', 0), unit):.0f} {unit}"
        state = "ok"
    elif key == "as":
        text = f"clear {r.get('clr', 0)}, gain step {r.get('g', '?')}" + (", SATURATED" if r.get("sat") else "")
        state = "warn" if r.get("sat") else "ok"
    else:
        if r.get("mode") == 1:
            text = f"range {r.get('range', 0):.2f} m, {r.get('speed', 0):+.2f} m/s" if r.get("n") else "speed mode, no target"
        else:
            text = "presence mode: " + ("somebody" if r.get("pres") else "nobody")
        state = "ok" if r.get("run", 1) else "warn"
    hz = feed.hist.last("reads_" + key, now, 6.0)
    text += f"  ({hz:.1f}/s)" if hz else ""
    if errs:
        text += f", {errs} read errors"
        state = "warn" if state == "ok" else state
    return state, text


def health_rows(feed, now: float) -> list:
    """[(label, state, detail)]"""
    out = []
    d, h = feed.frame(1019, 6.0), feed.hist
    if feed.ok:
        cs = h.last("cmd_s")
        out.append(("LINK", "ok", f"{feed.where}  {feed.rtt_ms or 0:.0f} ms" + (f", {cs:.0f} cmd/s" if cs else "")))
    else:
        quiet = "never answered" if not feed.rx_at else f"quiet {time.monotonic() - feed.rx_at:.0f} s"
        out.append(("LINK", "fail", f"{feed.where}  {quiet}" + (f": {feed.err}" if feed.err else "")))
    if d:
        out.append(("FIRMWARE", "ok", f"build {d.get('build', '?')}, up {_hms(d.get('up', 0))}"))
    else:
        out.append(("FIRMWARE", "na" if not feed.ok else "warn",
                    "no link" if not feed.ok else "no T:160 reply: stock firmware or an older build"))
    v = h.last("v", now, 5.0)
    if v is None:
        out.append(("BATTERY", "na", "no reading"))
    elif v < USB_ONLY_V:
        out.append(("BATTERY", "warn", f"{v:.2f} V: board on USB power, motors off"))
    elif v < LOW_BATT_V:
        out.append(("BATTERY", "fail", f"{v:.2f} V: low (under {LOW_BATT_V} V)"))
    else:
        ma = h.last("ma", now, 5.0)
        out.append(("BATTERY", "ok", f"{v:.2f} V" + (f", {ma:.0f} mA, {v * ma / 1000:.2f} W" if ma is not None else "")))
    state, text = fusion.verdict(fusion.cross_checks(feed.fusion, h, now))
    out.append(("SENSORS AGREE", state, text))
    if not d:
        return out
    b = d.get("boot", {})
    bad = b.get("reason") in BAD_BOOTS or b.get("streak")
    out.append(("LAST BOOT", "warn" if bad else "ok",
                f"boot {b.get('n', '?')}: {b.get('reason', '?')}, ready in {b.get('ms', 0) / 1000:.1f} s"
                + (f", {b['streak']} crashes in a row" if b.get("streak") else "")
                + (f", crash record {b['crash']} written" if b.get("crash") else "")))
    lp = d.get("loop", {})
    slow = lp.get("slow", 0)
    out.append(("MAIN LOOP", "warn" if slow or lp.get("hz", 0) < 300 else "ok",
                f"{lp.get('hz', 0)} passes/s, longest {lp.get('max_ms', '?')} ms"
                + (f", {slow} over 250 ms" if slow else "")))
    low = d.get("heap_min", 0)
    out.append(("HEAP", "warn" if low < LOW_HEAP_B else "ok",
                f"{d.get('heap', 0) / 1000:.1f} kB free, {low / 1000:.1f} at worst, block {d.get('heap_blk', 0) / 1000:.1f}"))
    g = d.get("guard", {})
    out.append(("MOTOR GUARD", "fail" if not g.get("on") else "warn" if g.get("trips") else "ok",
                ("on" if g.get("on") else "OFF") + f", {g.get('trips', 0)} cuts, longest loop silence {g.get('stall', 0)} ms"))
    wf = d.get("wifi", {})
    rssi = wf.get("rssi")
    weak = isinstance(rssi, (int, float)) and rssi < WEAK_DBM
    out.append(("ROVER WI-FI", "warn" if weak or wf.get("drops") else "ok" if wf.get("sta") else "na",
                (f"home network, {rssi} dBm" if wf.get("sta") else "own access point only")
                + (", weak" if weak else "") + f", lost {wf.get('drops', 0)} times"))
    ser, cm = d.get("ser", {}), d.get("cmd", {})
    junk = ser.get("bad", 0) + ser.get("ovf", 0) + cm.get("bad_http", 0)
    out.append(("COMMAND INPUT", "warn" if junk else "ok",
                f"{ser.get('bad', 0)} bad serial lines, {ser.get('ovf', 0)} too long, {cm.get('bad_http', 0)} bad /js"))
    lg = d.get("log", {})
    out.append(("EVENT LOG", "warn" if lg.get("err") else "ok",
                f"{lg.get('err', 0)} errors, {lg.get('warn', 0)} warnings this boot"))
    n = d.get("crashes", 0)
    out.append(("CRASH RECORDS", "warn" if n else "ok", f"{n} in flash" if n else "none"))
    ntp = feed.frame(1014, 30.0)
    off = h.last("clk_ms", now, 5.0)
    if ntp:
        late = off is not None and abs(off) > 2000.0
        out.append(("CLOCK", "ok" if ntp.get("valid") and not late else "warn",
                    (f"set by {ntp.get('src') or '?'}" if ntp.get("valid") else "not set (no RTC)")
                    + (f", {off:+.0f} ms from this PC" if off is not None else "")))
    ota = feed.frame(1016, 30.0)
    if ota:
        trial = ota.get("state") == "pending"
        out.append(("BUILD STATE", "warn" if trial else "ok",
                    f"{ota.get('part', '?')} {ota.get('state', '?')}" + (": ON TRIAL, rolls back unless accepted" if trial else "")
                    + ("" if ota.get("key") else ", no update key set")))
    pw = feed.frame(1015, 15.0)
    if pw:
        off_keys = [k for k in ("amg", "as", "rad", "oled", "imu", "ina", "eyes") if pw.get(k) == 0]
        out.append(("CHIPS OFF", "off" if off_keys else "ok", ", ".join(off_keys) if off_keys else "all switched on"))
    return out


def _hms(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"
