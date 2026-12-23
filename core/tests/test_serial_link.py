"""Drills for the fast serial link in core/wave_rover/transport.py, against a fake board that follows the firmware's
rules (firmware/wave_rover/baud_trial.h): the speed goes on trial, a trial nobody answers ends at the old speed, and
bytes at a wrong speed bring a fast line back to 115200. No port and no board needed.

    python -m pytest core/tests -q
"""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wave_rover import SerialTransport, commands  # noqa: E402

BOOT = 115200
JUNK_QUIET = 0.4      # the firmware's 2 s, shortened so the drills run fast


class FakeBoard:
    """A pyserial-like port with the board behind it. cannot: speeds this port (or the wire) garbles.
    old=True: a firmware without {"T":163}."""

    def __init__(self, baud=BOOT, cannot=(), old=False, echo=True):
        self.baudrate = baud          # the host port's speed
        self.timeout = 0.02
        self.board = BOOT             # the board's speed
        self.back = BOOT
        self.trial_until = None
        self.good_at = time.monotonic()
        self.junk = 0
        self.cannot = set(cannot)
        self.old = old
        self.echo = echo
        self.out = []                 # (speed it was sent at, bytes)
        self.lock = threading.Lock()
        self.reads = 0
        self.seen = []                # commands the board understood

    # the board ---------------------------------------------------------------------------------------------
    def _tick(self):
        if self.trial_until is not None and time.monotonic() >= self.trial_until:
            self.trial_until = None
            self.board = self.back
            self.good_at = time.monotonic()
            self.junk = 0

    def _emit(self, frame):
        self.out.append((self.board, (json.dumps(frame, separators=(",", ":")) + "\r\n").encode()))

    def _clean(self, speed):
        return speed == self.board and speed not in self.cannot

    def _command(self, cmd):
        now = time.monotonic()
        self.trial_until = None
        self.good_at = now
        self.junk = 0
        self.seen.append(cmd)
        if self.echo:
            self._emit(cmd)
        t = cmd.get("T")
        if t == 143:
            self.echo = bool(cmd.get("cmd"))
        elif t == 130:
            self._emit({"T": 1001, "v": 11.9})
        elif t == 126:
            self._emit({"T": 1002, "gz": 0.1})
        elif t == 163 and not self.old:
            was = self.board
            want = cmd.get("baud")
            reply = {"T": 1022, "was": was, "boot": BOOT}
            if want is not None and want not in commands.SERIAL_BAUDS:
                reply["err"] = "baud not on the list"
                want = None
            trial = cmd.get("trial", 3000) if want not in (None, BOOT, was) else 0
            reply.update(baud=want or was, trial=trial)
            self._emit(reply)                       # at the old speed
            if want and want != was:
                self.back, self.board = was, want
                self.good_at = now
                if want != BOOT:
                    self.trial_until = now + trial / 1000.0

    def reboot(self):
        with self.lock:
            self.board, self.back, self.trial_until, self.echo = BOOT, BOOT, None, True

    def stream(self, n):
        """n pushed IMU frames, as {"T":131,"imu":10} sends them."""
        with self.lock:
            for i in range(n):
                self._emit({"T": 1002, "ms": 1000 + 10 * i, "gz": i})

    # the port ----------------------------------------------------------------------------------------------
    def write(self, data):
        with self.lock:
            self._tick()
            if self._clean(self.baudrate):
                for line in data.split(b"\n"):
                    if line.strip():
                        self._command(json.loads(line))
                return len(data)
            self.junk += len(data)                  # a wrong speed arrives as bytes that are not text
            now = time.monotonic()
            if self.board != BOOT and self.junk >= 16 and now - self.good_at >= JUNK_QUIET:
                self.board, self.back, self.trial_until = BOOT, BOOT, None
                self.good_at, self.junk = now, 0
            return len(data)

    @property
    def in_waiting(self):
        with self.lock:
            return sum(len(b) for _, b in self.out)

    def read(self, n=1):
        self.reads += 1
        end = time.monotonic() + self.timeout
        while True:
            with self.lock:
                self._tick()
                if self.out:
                    speed, take = self.out[0][0], b""
                    while self.out and self.out[0][0] == speed and len(take) < n:   # up to n bytes, as a port gives
                        data = self.out.pop(0)[1]
                        room = n - len(take)
                        take += data[:room]
                        if data[room:]:
                            self.out.insert(0, (speed, data[room:]))
                    clean = speed == self.baudrate and speed not in self.cannot
                    return take if clean else b"\xf8\x00" * (len(take) // 2 + 1)
            if time.monotonic() >= end:
                return b""
            time.sleep(0.001)

    def reset_input_buffer(self):
        with self.lock:
            self.out.clear()

    def close(self):
        pass


def link_for(board):
    return SerialTransport(None, ser=board)


def talks(link, board):
    """The link works: a command gets its answer, and both ends are at the same speed."""
    reply = link.request(commands.feedback_request(), 1001)
    return bool(reply) and link.baud == board.board == board.baudrate


def test_a_faster_speed_is_taken_at_both_ends_and_the_line_keeps_working():
    board = FakeBoard()
    link = link_for(board)
    assert link.baud == BOOT and talks(link, board)
    assert link.set_baud(921600, trial_ms=400)
    assert link.baud == 921600 and board.board == 921600
    assert board.trial_until is None                    # the check that followed ended the trial
    time.sleep(0.5)                                     # and it does not fall back afterwards
    assert talks(link, board) and link.last_rtt is not None
    assert link.set_baud(BOOT) and talks(link, board)   # down again needs no trial
    assert link.baud == BOOT


def test_a_port_that_cannot_do_the_speed_gets_its_working_line_back():
    board = FakeBoard(cannot={921600})
    link = link_for(board)
    t0 = time.monotonic()
    assert not link.set_baud(921600, trial_ms=400)
    assert time.monotonic() - t0 < 3.0
    assert link.baud == BOOT and talks(link, board)
    assert link.set_baud(460800, trial_ms=400) and talks(link, board)   # a speed it can do still works
    # from a fast speed that works, a failed step up comes back to a line that works
    assert not link.set_baud(921600, trial_ms=400)
    assert talks(link, board)


def test_a_firmware_without_the_command_is_left_at_its_speed_quickly():
    board = FakeBoard(old=True)
    link = link_for(board)
    t0 = time.monotonic()
    assert link.fast_link(921600) == BOOT
    assert time.monotonic() - t0 < 2.0
    assert not link.set_baud(921600, trial_ms=400)
    assert talks(link, board)


def test_fast_link_switches_the_echo_off_and_the_speed_up():
    board = FakeBoard()
    link = link_for(board)
    assert link.fast_link(921600, trial_ms=400) == 921600
    assert board.echo is False and talks(link, board)
    assert link.fast_link(921600, trial_ms=400) == 921600    # again: nothing to do, still fine
    assert talks(link, board)


def test_a_restarted_host_finds_a_board_left_at_a_fast_speed():
    board = FakeBoard()
    first = link_for(board)
    assert first.fast_link(921600, trial_ms=400) == 921600
    board.baudrate = BOOT                                    # the bridge restarts: its port opens at 115200
    board.reset_input_buffer()
    again = link_for(board)
    assert again.baud == BOOT and board.board == 921600
    assert again.fast_link(921600, trial_ms=400) == 921600
    assert talks(again, board)


def test_a_restarted_board_is_found_at_its_boot_speed():
    board = FakeBoard()
    link = link_for(board)
    assert link.fast_link(921600, trial_ms=400) == 921600
    board.reboot()
    assert link.request(commands.feedback_request(), 1001, timeout=0.2) is None
    assert link.find_baud() == BOOT
    assert talks(link, board)
    assert link.fast_link(921600, trial_ms=400) == 921600 and talks(link, board)


def test_a_quiet_host_at_another_speed_brings_a_fast_board_back_to_115200():
    board = FakeBoard()
    link = link_for(board)
    assert link.set_baud(1500000, trial_ms=400)              # a speed find_baud() does not try by itself
    board.baudrate = BOOT
    again = link_for(board)
    time.sleep(JUNK_QUIET + 0.1)
    assert again.find_baud() == BOOT                         # its tries at other speeds are what sent it back
    assert talks(again, board)


def test_the_reader_takes_what_arrived_in_one_read_and_splits_it():
    board = FakeBoard(echo=False)
    link = link_for(board)
    got = []
    board.stream(300)
    board.out.append((BOOT, b"not json\r\n[1,2]\r\n\r\n{\"T\":1002,\"half\":"))
    before = board.reads
    link.start_reader(got.append)
    deadline = time.monotonic() + 2.0
    while len(got) < 302 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert [m["gz"] for m in got[:300]] == list(range(300))          # every frame, in order
    assert got[300:302] == [{"raw": "not json"}, {"raw": "[1,2]"}]
    assert board.reads - before < 60                                 # not a read per byte (9,900 of them)
    board.out.append((BOOT, b"1}\r\n"))                              # the rest of the half line
    deadline = time.monotonic() + 2.0
    while len(got) < 303 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert got[302] == {"T": 1002, "half": 1}
    link.close()


def test_requests_and_a_change_of_speed_work_while_the_reader_runs_and_frames_stream():
    board = FakeBoard()                                              # echo on: each command also comes back
    link = link_for(board)
    got = []
    link.start_reader(got.append)
    board.stream(50)
    reply = link.request(commands.feedback_request(), 1001)
    assert reply == {"T": 1001, "v": 11.9}
    assert reply in got and {"T": 130} in got                        # the handler still sees reply and echo
    assert link.set_baud(921600, trial_ms=400)
    board.stream(50)
    assert talks(link, board)
    assert link.request({"T": 126}, 1002)["T"] == 1002
    assert link.request(commands.serial_baud(), 4711, timeout=0.15) is None   # no such reply: None, in time
    link.close()


def test_the_builders_refuse_what_the_board_would():
    assert commands.serial_baud() == {"T": 163}
    assert commands.serial_baud(921600) == {"T": 163, "baud": 921600}
    assert commands.serial_baud(921600, 1000) == {"T": 163, "baud": 921600, "trial": 1000}
    assert commands.imu_stream(10) == {"T": 131, "imu": 10} and commands.imu_stream(0) == {"T": 131, "imu": 0}
    for bad in (lambda: commands.serial_baud(9600), lambda: commands.serial_baud(921600, 5),
                lambda: commands.imu_stream(-1), lambda: commands.imu_stream(70000)):
        try:
            bad()
        except ValueError:
            continue
        raise AssertionError("accepted a value the board refuses")


def test_the_probe_tool_measures_both_speeds_and_leaves_the_line_at_115200():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "firmware", "tools"))
    import serial_probe

    class Streaming(FakeBoard):                     # answers {"T":131,"imu":10} with a few pushed frames
        def _command(self, cmd):
            super()._command(cmd)
            if cmd.get("T") == 131 and cmd.get("imu"):
                for i in range(20):
                    self._emit({"T": 1002, "ms": 5000 + 10 * i})

    board = Streaming()
    result = serial_probe.measure(link_for(board), n=5, secs=0.3, fast=921600)
    assert result["firmware_has_T163"] and result["left_at"] == BOOT and board.board == BOOT
    for speed in ("115200", "921600"):
        got = result["speeds"][speed]
        assert got["round_trip_ms"]["imu T:126"]["n"] == 5 and got["round_trip_ms"]["imu T:126"]["lost"] == 0
        assert got["imu_stream"]["gap_ms_median"] == 10
    cannot = Streaming(cannot={921600})
    result = serial_probe.measure(link_for(cannot), n=2, secs=0.2, fast=921600)
    assert result["speeds"]["921600"] == {"stayed_at": BOOT} and result["left_at"] == BOOT
