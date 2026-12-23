"""Rover Deck: the link to the rover.

One worker thread owns the transport and is the only thing that ever writes to it, so a dead link never freezes the
UI and no two commands are ever on the wire at once. That matters over Wi-Fi: the board's web server takes one
connection at a time and each command is its own (measured 2026-12-22 from a PC, three runs: 30 ms at best, 70 to
190 ms median, 500 ms worst), so the wire carries only 5 to 14 commands a second and the worker spends them in this
order:

  1. the firmware heartbeat (T:136), once per link-up;
  2. motion: a stop or a changed drive command at once, a gyro-held spin or curve step, and the keep-alive (the last
     wheel command again every KEEPALIVE_S while the rover is asked to move, so the firmware's failsafe stays fed);
  3. at most one other command, then back to motion: a one-shot from the UI (lights, face, radar mode), the SCOPE
     page's sensor setting, or whichever poll is most overdue (gyro, volts and sensors, Wi-Fi signal).

On a firmware that answers a wheel command's "fb" key with a reading (project build of 2026-12-23), a poll that is
due while the rover is driven does not go out on its own: the wheel command goes again with the poll riding on it,
so the same round trip feeds the failsafe and brings the reading back. A stop always goes out plain. The gyro loops
still read gz with a command of their own, as tuned; only their volts-and-sensors poll rides.

So when the link is slow the graphs thin out and the driving does not. A stop waits for at most the one command
already on the wire. The worker also times every round trip (`rtt_ms`, and the "rtt" channel of the DATA page) and
asks the rover for its Wi-Fi signal (`rssi`, channel "rssi_rover").

After a failure the command in hand is dropped and the pass starts again from the top: a short blip just carries on,
an outage long enough for the board to have rebooted (RESUME_S) sets the heartbeat and the sensor reads again, and a
link that keeps failing for REOPEN_S gets its transport closed and opened afresh (a USB cable pulled and put back).
"""
import threading
import time
from collections import deque
from typing import Callable, Optional

import _paths  # noqa: F401  core/ and local/ on the import path
import perception as pc
from compass import Compass
from gamepad_map import CurveLoop, SpinLoop
from gyro_filter import GyroDespike
from sensor_log import SensorLog
from wave_rover import HttpTransport, SerialTransport
from wave_rover import commands as c
from wave_rover.kinematics import twist_to_wheels

LINK_TIMEOUT_S = 3.0
POLL_S = 1.0
VHIST_S = 180.0              # the dash's voltage graph shows up to this many seconds
IMU_POLL_S = 0.2             # the gyro is read this often when nothing is held on it, for the dash's turn rate
DATA_IMU_POLL_S = 0.08       # ... and this often while the DATA page is up, for its 2 s graphs (HTTP manages ~20/s)
DATA_POLL_S = 0.5            # T:130 (volts) this often on the DATA page, 1 s otherwise
SCOPE_POLL_S = 0.2           # ... and this often on the SCOPE page: the P1 sensor readings ride in its T:1001 reply
SCOPE_IMU_POLL_S = 0.15      # T:126 on the SCOPE page, for the compass ring
SENSE_REFRESH_S = 5.0        # T:152 is sent again this often while the SCOPE page is up (the board may have rebooted)
SPIN_PERIOD_S = 0.04         # a gyro-held spin reads gz and sets the power at most this often (HTTP manages about 20/s)
FAILSAFE_MS = 1000          # firmware heartbeat (T:136), allowed range 200..3000 (c.heartbeat checks)
KEEPALIVE_S = 0.2            # a wheel command that is not zero is sent again this often (5 of them per failsafe window)
SIGNAL_POLL_S = 2.0          # T:405 (the rover's Wi-Fi signal) this often, Wi-Fi links only, never during a gyro loop
RESUME_S = 1.0               # an outage this long may have been a reboot: set the board up again when it answers
REOPEN_S = 2.0               # failing for this long: close the transport and open a fresh one
SERIAL_REOPEN_S = 10.0       # USB serial, writes fine but no reply for this long: the same
ONESHOT_KEEP_S = 2.0         # a one-shot that failed is tried again while it is younger than this, then dropped
HTTP_TIMEOUT_S = 1.0         # Wi-Fi: a command and its reply, and as long again to open its connection
HTTP_HEDGE_S = 0.35          # ... a connection not open by then gets a second attempt alongside the first
RTT_EASE = 0.2               # rtt_ms moves this fraction toward each new round trip
FB_REPLY = {126: 1002, 130: 1001}   # the frame a wheel command's "fb" read brings back


def wifi_transport(host: str) -> HttpTransport:
    """The Deck's Wi-Fi transport. A connection whose first packet is lost gets a second attempt after HTTP_HEDGE_S
    (the kernel would wait 1 s), and one that is only slow to open is not given up for it."""
    return HttpTransport(host, timeout=HTTP_TIMEOUT_S, connect_tries=2, connect_hedge=HTTP_HEDGE_S)


class Link:
    def __init__(self, factory: Callable[[], object]):
        self._factory = factory
        self._reset = True
        self._reply_based = False   # serial: writes succeed even with the rover off, so only replies count
        self._wifi = False          # the transport goes over Wi-Fi: the rover has a signal strength to ask for
        self._opened_at = 0.0
        self._stale = False
        self.rx_at = 0.0
        self._lock = threading.Lock()
        self._wake = threading.Event()   # set by the UI when there is something new to send
        self._drive = (0.0, 0.0)
        self._spin_dps = 0.0          # a gyro-held spin's asked-for rate, deg/s (0: drive open loop from _drive)
        self._curve_dps = 0.0         # a gyro-trimmed curve's turn rate, deg/s (0: the curve stays open loop)
        self.curve = CurveLoop()
        self._hard = False            # a hard stop: end a spin at once, no easing
        self.spin = SpinLoop()
        self.gz: Optional[float] = None
        self.gz_at = 0.0
        self.gyro_filter = GyroDespike()   # takes the lone +-16 dps torn reads out of gz (gyro_filter.py)
        self.turned = 0.0             # the gyro's turn rate added up, degrees, + = counter-clockwise (the scan spin)
        self.compass = Compass()      # heading from the magnetometer and gyro in every T:1002
        self.v_hist: deque = deque(maxlen=int(VHIST_S / POLL_S) + 20)   # (time, volts) for the dash graph
        self.log = SensorLog()        # every reading, for the DATA page
        self.senses = pc.Senses()     # the P1 sensors' newest readings, for the SCOPE page
        self.sense_on = False         # the app sets this while the SCOPE page is up: background reads on (T:152)
        self._sense_sent: Optional[bool] = False   # what the board was last told; None: unknown, tell it again
        self._sense_at = 0.0
        self.wheels = (0.0, 0.0)      # the last T:1 sent, L and R (0.5 = full power)
        self._wheels_at = 0.0         # ... and when
        self.imu_poll_s, self.poll_s = IMU_POLL_S, POLL_S   # the app speeds these up on the DATA page
        self._spin_at = 0.0
        self._imu_at = 0.0
        self._sent: Optional[tuple] = None
        self._oneshots: list = []     # (when asked, command), oldest first
        self._t = None                # the transport, or None: to be opened
        self._hb_done = False
        self._last_poll = 0.0
        self._signal_at = 0.0
        self._ask_at: Optional[float] = None   # serial: when the T:130 now awaiting its reply was written
        self._fail_since: Optional[float] = None
        self.ok_at = 0.0
        self.err = ""
        self.feedback: dict = {}
        self.rtt_ms: Optional[float] = None    # a command's round trip, smoothed
        self._rtt_peak = 0.0
        self.rssi: Optional[float] = None      # the rover's Wi-Fi signal, dBm (None: not known, or not over Wi-Fi)
        self._rssi_rides = False               # the firmware puts rssi in T:1001 itself: no T:405 needed
        self._fb: Optional[bool] = None        # a wheel command's "fb" read is answered (None: not tried yet)
        self._rx_n = {1001: 0, 1002: 0}        # frames received, by kind
        self.rode = 0                          # polls that rode on a wheel command instead of going out alone
        self.sent = self.failed = self.reopened = 0   # commands sent, commands failed, transports opened afresh
        self._alive = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="rover-link")
        self._thread.start()

    # ---- UI side (never blocks)
    @property
    def ok(self) -> bool:
        t = self.rx_at if self._reply_based else self.ok_at
        return time.monotonic() - t < LINK_TIMEOUT_S

    @property
    def ever_ok(self) -> bool:
        return (self.rx_at if self._reply_based else self.ok_at) > 0

    def set_drive(self, v: float, w: float, spin_dps: float = 0.0, hard: bool = False, curve_dps: float = 0.0) -> None:
        """Open-loop (v, w); with spin_dps a spin held on the gyro; with curve_dps a curve trimmed on the gyro.
        hard=True stops a spin at once."""
        with self._lock:
            new = ((v, w), spin_dps, curve_dps)
            changed = new != (self._drive, self._spin_dps, self._curve_dps) or (hard and not self._hard)
            self._drive, self._spin_dps, self._curve_dps = new
            self._hard = self._hard or hard
        if changed:
            self._wake.set()          # the worker sends it now, not after its nap

    def send_once(self, cmd: dict) -> None:
        with self._lock:
            self._oneshots.append((time.monotonic(), cmd))
        self._wake.set()

    def reconfigure(self, factory: Callable[[], object]) -> None:
        with self._lock:
            self._factory = factory
            self._reset = True
            self.ok_at = self.rx_at = 0.0
            self.feedback = {}
            self.v_hist.clear()
            self.rtt_ms = self.rssi = None
        self._wake.set()

    def stats(self) -> dict:
        """The running numbers for the session log. The round-trip peak starts again at each call."""
        peak, self._rtt_peak = self._rtt_peak, 0.0
        return {"sent": self.sent, "failed": self.failed, "reopened": self.reopened, "rtt": self.rtt_ms,
                "rtt_peak": peak, "rssi": self.rssi, "rode": self.rode}

    def close(self, final: tuple = ()) -> None:
        """Stop the worker and the rover. final: commands sent last, each on a best effort (the radar's mode, put back
        at quit)."""
        self._alive = False
        self._wake.set()
        self._thread.join(timeout=2.0)
        t = self._t
        if t is not None:
            if self._sense_sent is not False:
                final = (c.sensor_stream(**pc.STREAM_OFF),) + tuple(final)
            for cmd in (c.speed(0.0, 0.0),) + tuple(final):   # the stop first: nothing after it can hold it up
                try:
                    t.send(cmd)
                except Exception:  # noqa: BLE001  a dead link must not block shutdown
                    pass
        self._close_transport(stop=False)

    # ---- worker side
    def _on_feedback(self, msg: dict) -> None:
        now = time.monotonic()
        kind = msg.get("T")
        if "T" in msg:
            self.rx_at = now
        elif "rssi" in msg:               # the T:405 reply has no T. Only its rssi is kept (it also carries passwords)
            self._take_rssi(now, msg.get("rssi"))
            return
        if kind in (1001, 1002):
            self._rx_n[kind] += 1
            self.log.add_frame(now, msg)
        if kind == 1001:
            self.feedback = msg
            self.senses.add_frame(now, msg)
            if self._ask_at is not None:  # serial: the answer to the T:130 written at _ask_at
                self._took((now - self._ask_at) * 1000.0, now)
                self._ask_at = None
            if "rssi" in msg:             # a firmware that reports its signal in every frame
                self._rssi_rides = True
                self._take_rssi(now, msg["rssi"])
            # the SCOPE and DATA pages poll faster than the dash: keep the graph's 3 minutes at about one a second
            if isinstance(msg.get("v"), (int, float)) and (not self.v_hist or now - self.v_hist[-1][0] >= POLL_S * 0.9):
                self.v_hist.append((now, float(msg["v"])))
        elif kind == 1010:
            self.senses.add_radar(now, msg)
        elif kind == 1012:
            self.senses.add_status(msg)
        elif kind == 1002 and isinstance(msg.get("gz"), (int, float)):
            gz = self.gyro_filter.update(float(msg["gz"]))
            if self.gz is not None and now - self.gz_at < 0.5:     # add the turn up (between two readings close together)
                self.turned += (self.gz + gz) / 2.0 * (now - self.gz_at)
            self.gz, self.gz_at = gz, now
            self.compass.update(msg.get("mx"), msg.get("my"), self.gz, self.gz_at)
            self.log.add(now, "hdg", self.compass.heading)
            self._log_wheels(now)

    def _take_rssi(self, now: float, v) -> None:
        """The rover's Wi-Fi signal, dBm. The firmware answers 0 when it is not joined to a network (its own hotspot
        only): that is no reading."""
        if isinstance(v, (int, float)) and not isinstance(v, bool) and -120 <= v < 0:
            self.rssi = float(v)
            self.log.add(now, "rssi_rover", self.rssi)
        else:
            self.rssi = None

    def _took(self, ms: float, now: float) -> None:
        self.rtt_ms = ms if self.rtt_ms is None else self.rtt_ms + RTT_EASE * (ms - self.rtt_ms)
        self._rtt_peak = max(self._rtt_peak, ms)
        self.log.add(now, "rtt", ms)

    def _log_wheels(self, now: float) -> None:
        l, r = self.wheels
        self.log.add(now, "wl", l / 0.5 * 100.0)
        self.log.add(now, "wr", r / 0.5 * 100.0)

    def _tx(self, cmd: dict) -> None:
        """One command out and, over Wi-Fi, its reply back. Raises when the link fails."""
        t0 = time.perf_counter()               # (the fine clock: Windows' monotonic one steps in 16 ms)
        self._t.send(cmd)
        took = (time.perf_counter() - t0) * 1000.0
        now = time.monotonic()
        self.sent += 1
        if not self._reply_based:
            self._took(took, now)
        self._mark_ok(now)

    def _due_polls(self, now: float, looping: bool) -> list:
        """The polls that are due, as (periods overdue, rank, which): the most overdue goes, and at a tie the
        higher rank."""
        due = []
        late = lambda since, period: min(3.0, (now - since) / period)   # noqa: E731
        ip = self.imu_poll_s
        if not looping and now - self.gz_at >= ip and now - self._imu_at >= ip:
            due.append((late(self._imu_at, ip), 1, "imu"))          # for the dash's measured turn rate
        if now - self._last_poll >= self.poll_s:
            due.append((late(self._last_poll, self.poll_s), 2, "feedback"))
        if self._wifi and not looping and not self._rssi_rides and now - self._signal_at >= SIGNAL_POLL_S:
            due.append((late(self._signal_at, SIGNAL_POLL_S), 0, "signal"))
        return due

    def _rider(self, now: float, looping: bool) -> int:
        """The read a wheel command going out now should bring back: 126 (gyro), 130 (volts and sensors), 0 (none).
        Over Wi-Fi only, where every command is a round trip of its own, and not on a firmware found not to answer."""
        if self._reply_based or self._fb is False:
            return 0
        due = [d for d in self._due_polls(now, looping) if d[2] != "signal"]
        return {"imu": 126, "feedback": 130}[max(due)[2]] if due else 0

    def _send_wheels(self, l: float, r: float, looping: bool = False) -> None:
        now = time.monotonic()
        ride = self._rider(now, looping) if (l, r) != (0.0, 0.0) else 0   # a stop goes out plain
        if ride:
            before = self._rx_n[FB_REPLY[ride]]
        self._tx(c.speed(l, r, fb=ride or None))
        if ride:
            self._fb = self._rx_n[FB_REPLY[ride]] != before    # no frame back: a firmware without it, ask no more
            if self._fb:
                self.rode += 1
                if ride == 126:
                    self._imu_at = now
                else:
                    self._last_poll = now
        self.wheels = (l, r)
        self._wheels_at = time.monotonic()
        self._log_wheels(self._wheels_at)

    def _close_transport(self, stop: bool) -> None:
        t, self._t = self._t, None
        if t is None:
            return
        try:
            if stop:
                t.send(c.speed(0.0, 0.0))
        except Exception:  # noqa: BLE001  a dead link must not block shutdown
            pass
        try:
            t.close()
        except Exception:  # noqa: BLE001
            pass

    def _open(self, factory: Callable[[], object]) -> None:
        t = factory()
        t.start_reader(self._on_feedback)
        self._reply_based = isinstance(t, SerialTransport)
        self._wifi = bool(getattr(t, "wifi", isinstance(t, HttpTransport)))
        self._opened_at = time.monotonic()
        self._ask_at = None
        self._t = t

    def _run(self) -> None:
        while self._alive:
            nap = 0.005 if (self.spin.active or self._curve_dps) else 0.02
            try:
                self._pass()
                self._fail_since = None
            except Exception as e:  # noqa: BLE001
                nap = self._failed(e)
            self._wake.wait(nap)
            self._wake.clear()

    def _failed(self, e: Exception) -> float:
        """A command (or opening the transport) failed. Returns how long to wait before the next pass."""
        now = time.monotonic()
        self.failed += 1
        self.err = _short(e)
        first = self._fail_since is None
        if first:
            self._fail_since = now
        self._sent = None          # resend the current drive command
        self.spin.reset()          # a spin never resumes on its own after a dropout
        self.curve.reset()
        if now - self.ok_at >= RESUME_S:
            self._hb_done = False     # set the heartbeat again when the link returns (the board may have rebooted)
            self._fb = None           # ... and find out again whether it answers "fb" (it may have a new build)
            if self._sense_sent:
                self._sense_sent = None    # ... and turn the sensor reads on again
        if self._t is not None and now - max(self._fail_since, self._opened_at) >= REOPEN_S:
            self._close_transport(stop=False)   # it keeps failing: a fresh transport (a USB cable put back in)
            self.reopened += 1
        return 0.05 if first else 0.3   # one blip: try again almost at once

    def _pass(self) -> None:
        with self._lock:
            reset, factory = self._reset, self._factory
            self._reset = False
        if reset:
            self._close_transport(stop=True)
            self._hb_done, self._sent, self._last_poll, self._stale = False, None, 0.0, False
            self._sense_sent = False if self._sense_sent is False else None
            self._rssi_rides = False
            self._fb = None
            self.senses.clear()
        if self._t is None:
            self._open(factory)
        if self._reply_based:
            self._check_replies()
        if not self._hb_done:
            self._tx(c.heartbeat(FAILSAFE_MS))
            self._hb_done = True
        with self._lock:
            drive, spin, hard, self._hard = self._drive, self._spin_dps, self._hard, False
            curve = self._curve_dps if drive != (0.0, 0.0) and not spin else 0.0
        looping = self._motion(drive, spin, hard, curve)
        self._other(looping)

    def _motion(self, drive: tuple, spin: float, hard: bool, curve: float) -> bool:
        """This pass's wheel command, if one is due. Returns True while a gyro loop (spin or curve) has the wheels."""
        if hard or (not spin and drive != (0.0, 0.0)):
            self.spin.reset()              # a hard stop, or the driver left the spin for a curve
        if not curve:
            self.curve.reset()
        looping = bool(spin or self.spin.active or curve)
        now = time.monotonic()
        if looping and now - self._spin_at < SPIN_PERIOD_S:
            pass                           # gyro passes: at most 25 a second (serial is 115200)
        elif curve:                        # a curve trimmed on the gyro
            self._spin_at = now
            self._tx(c.imu_request())
            now = time.monotonic()
            k = self.curve.step(curve, self.gz, now - self.gz_at, now)
            l, r = twist_to_wheels(*drive)
            self._send_wheels(l - k, r + k, looping=True)
            self._sent = None
        elif looping:                      # gyro-held spin: read gz, set the power
            self._spin_at = now
            self._tx(c.imu_request())
            now = time.monotonic()
            u = self.spin.step(spin, self.gz, now - self.gz_at, now)
            self._send_wheels(-u, u, looping=True)
            self._sent = None              # whatever comes next is sent fresh
        elif drive != self._sent:
            self._send_wheels(*twist_to_wheels(*drive))
            self._sent = drive
        elif self.wheels != (0.0, 0.0) and now - self._wheels_at >= KEEPALIVE_S:
            self._send_wheels(*self.wheels)    # the keep-alive: the firmware stops the motors without it
        return looping

    def _other(self, looping: bool) -> None:
        """At most one command that is not motion: a one-shot, the sensor setting, or the most overdue poll."""
        with self._lock:
            item = self._oneshots.pop(0) if self._oneshots else None
        if item is not None:
            asked, cmd = item
            if cmd.get("T") == 150 and "m" in cmd:
                self._send_slow(cmd)
                return
            try:
                self._tx(cmd)
            except Exception:
                if time.monotonic() - asked < ONESHOT_KEEP_S:
                    with self._lock:
                        self._oneshots.insert(0, item)   # the link blinked: it goes out on the next pass
                raise
            return
        now = time.monotonic()
        want = self.sense_on
        if want != self._sense_sent or (want and now - self._sense_at >= SENSE_REFRESH_S):
            self._sense_at = now               # P1 background reads on for the SCOPE page, off after it
            self._tx(c.sensor_stream(**(pc.STREAM_MS if want else pc.STREAM_OFF)))
            self._sense_sent = want
            return
        due = self._due_polls(now, looping)
        if not due:
            return
        poll = max(due)[2]
        if (poll != "signal" and not looping and self.wheels != (0.0, 0.0) and not self._reply_based
                and self._fb is not False):
            self._send_wheels(*self.wheels)    # driven: the poll rides on the wheel command, which is a keep-alive too
            if self._fb:
                return
            now = time.monotonic()             # a firmware without "fb": the poll goes out on its own after all
        if poll == "imu":
            self._imu_at = now
            self._tx(c.imu_request())
        elif poll == "feedback":
            self._last_poll = now
            if self._reply_based and self._ask_at is None:
                self._ask_at = now
            self._tx(c.feedback_request())
        else:
            self._signal_at = now
            self._tx(c.wifi_info())

    def _send_slow(self, cmd: dict) -> None:
        """A radar mode change: the board stops the motors and is deaf for about 1.5 s (c4001.h), longer than the
        HTTP timeout. A reply that never comes is expected, so it is not an error; the worker just waits it out.
        The app only asks for one while the rover stands still."""
        t0 = time.monotonic()
        try:
            self._t.send(cmd)
            self._mark_ok(time.monotonic())
        except Exception:  # noqa: BLE001
            time.sleep(max(0.0, 1.9 - (time.monotonic() - t0)))
        self._sent = None                  # the board stopped the motors: send the drive command fresh

    def _mark_ok(self, now: float) -> None:
        self.ok_at = now
        if not self._reply_based:
            self.err = ""

    def _check_replies(self) -> None:
        """Serial only: the rover answers the 1 s T:130 poll. No answer for LINK_TIMEOUT_S means no link."""
        now = time.monotonic()
        quiet = now - max(self.rx_at, self._opened_at)
        if quiet >= LINK_TIMEOUT_S:
            self.err = "no reply from rover"
            self._stale = True
            self._ask_at = None
            if quiet >= SERIAL_REOPEN_S:       # the port may have gone and come back under us: open it afresh
                self._close_transport(stop=False)
                self.reopened += 1
                raise ConnectionError("no reply from rover")
        elif self._stale and now - self.rx_at < LINK_TIMEOUT_S:
            self._stale = False
            self.err = ""
            self._hb_done = False     # replies are back: the board may have rebooted, so set the heartbeat again
            self._sent = None
            if self._sense_sent:
                self._sense_sent = None


def _short(e: Exception) -> str:
    s = str(getattr(e, "reason", e)) or e.__class__.__name__
    return s if len(s) < 60 else s[:57] + "..."
