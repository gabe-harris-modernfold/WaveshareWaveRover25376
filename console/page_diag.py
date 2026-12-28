"""Rover Console: the DIAGNOSTICS page. Everything the board reports about itself ({"T":160} and the other status
replies) as values, the time each loop task takes, the console's own polls, and the board's numbers over time."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QScrollArea, QVBoxLayout, QWidget

from plots import strip
from theme import SERIES
from widgets import KV, Bars, Panel

STRIPS = ("loop", "lmax", "heap", "imuhz", "fwcmd", "task1", "task2", "cmds")
YES = {1: "yes", 0: "no", True: "yes", False: "no"}


def hms(s) -> str:
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


class DiagPage(QWidget):
    name = "DIAGNOSTICS"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        grid = QGridLayout(self)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setSpacing(4)
        self.board, self.bus, self.net = KV(2, 84), KV(2, 84), KV(2, 84)
        self.tasks, self.polls = Bars(58, 232), KV(1, 52)
        self.p_tasks = Panel("LOOP TASKS", self.tasks)
        grid.addWidget(self._column(Panel("BOARD", self.board), Panel("WI-FI, BUILD, CLOCK, SERIAL", self.net)), 0, 0)
        grid.addWidget(self._column(self.p_tasks, Panel("THIS CONSOLE'S POLLS", self.polls),
                                    Panel("I2C BUS, CHIPS, POLLER", self.bus)), 0, 1)
        charts = QGridLayout()
        charts.setSpacing(4)
        self.strips = [strip(k, self.feed.hist, win.unit) for k in STRIPS]
        for i, s in enumerate(self.strips):
            charts.addWidget(s, i // 2, i % 2)
        grid.addLayout(charts, 0, 2)
        grid.setColumnMinimumWidth(0, 420)
        grid.setColumnMinimumWidth(1, 470)
        grid.setColumnStretch(2, 1)

    @staticmethod
    def _column(*panels) -> QScrollArea:
        inner = QWidget()
        inner.setObjectName("plane")
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        for p in panels:
            col.addWidget(p)
        col.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        return area

    def refresh(self, now: float) -> None:
        f = self.feed
        d = f.frame(1019, 6.0)
        if not d:
            self.board.set([("T:160", "no reply: stock firmware, an older build, or no link")])
            self.tasks.set([])
        else:
            b, lp, im = d.get("boot", {}), d.get("loop", {}), d.get("imu", {})
            ser, cm, pw, g = d.get("ser", {}), d.get("cmd", {}), d.get("pwr", {}), d.get("guard", {})
            lg = d.get("log", {})
            self.board.set([
                (None, "BUILD AND BOOT"), ("build", d.get("build", "?")), ("up", hms(d.get("up"))),
                ("boots", b.get("n", "?")), ("last reset", b.get("reason", "?")), ("ready after", f"{b.get('ms', 0)} ms"),
                ("crash streak", b.get("streak", 0)), ("record at boot", b.get("crash", "none")),
                ("crash records", d.get("crashes", 0)),
                (None, "LOOP"), ("passes/s", lp.get("hz", "?")), ("longest", f"{lp.get('max_ms', '?')} ms"),
                ("over 250 ms", lp.get("slow", 0)), ("counted", lp.get("n", 0)), ("1 ms nap", YES.get(lp.get("nap"), "?")),
                (None, "MEMORY"), ("heap free", f"{d.get('heap', 0):,} B"), ("at worst", f"{d.get('heap_min', 0):,} B"),
                ("largest block", f"{d.get('heap_blk', 0):,} B"),
                (None, "POWER"), ("volts", f"{pw.get('v', '?')} V"), ("current", f"{pw.get('ma', '?')} mA"),
                ("power", f"{pw.get('mw', '?')} mW"),
                (None, "IMU BUS"), ("read mode", im.get("mode", "?")), ("bus speed", f"{im.get('khz', '?')} kHz"),
                ("samples", f"{im.get('n', 0):,}"), ("bus errors", im.get("err", 0)), ("no new sample", im.get("skip", 0)),
                ("mag errors", im.get("mag_err", 0)), ("fell to 100 kHz", YES.get(im.get("fell", 0))),
                ("not answering", YES.get(im.get("down", 0))),
                (None, "COMMANDS"), ("from http", f"{cm.get('http', 0):,}"), ("from serial", f"{cm.get('serial', 0):,}"),
                ("from esp-now", cm.get("espnow", 0)), ("from missions", cm.get("mission", 0)),
                ("bad /js", cm.get("bad_http", 0)), ("esp-now dropped", cm.get("espnow_drop", 0)),
                ("last T", cm.get("last", "?")),
                (None, "SERIAL"), ("baud", ser.get("baud", "?")), ("bad lines", ser.get("bad", 0)),
                ("too long", ser.get("ovf", 0)), ("copies left out", ser.get("drop", 0)),
                ("stream frames", ser.get("fb", 0)), ("imu frames", ser.get("imu", 0)),
                (None, "MOTOR GUARD, LOG"), ("guard on", YES.get(g.get("on"), "?")), ("motor cuts", g.get("trips", 0)),
                ("longest silence", f"{g.get('stall', 0)} ms"), ("log keeps", f"level {lg.get('keep', '?')}"),
                ("log echoes", f"level {lg.get('echo', '?')}"), ("errors", lg.get("err", 0)), ("warnings", lg.get("warn", 0)),
            ])
            up = max(1.0, float(d.get("up") or 1))
            rows = []
            for name, runs, avg, mx in sorted(d.get("tasks") or (), key=lambda r: -(r[1] * r[2])):
                share = runs * avg / 1e4 / up              # per cent of the time since boot (or since the timings were reset)
                rows.append((name, avg, f"avg {avg:>5} us  max {mx:>6}  {share:5.2f} %", SERIES[0], None))
            self.tasks.set(rows)
            self.p_tasks.set_title("LOOP TASKS: average (bar), longest, share of the time")
        scan, pwr, st = f.frame(1006), f.frame(1015, 15.0) or {}, f.frame(1012, 8.0) or {}
        rings = (f.frame(1017, 20.0) or {}).get("s", {})
        rows = [(None, "DEVICES FOUND" + (f" ({'quick' if scan.get('q') else 'full'} scan, {scan.get('us', 0)} us)" if scan else ""))]
        if scan:
            rows += [(a, n) for a, n in zip(scan.get("addr", ()), scan.get("name", ()))]
            for key in ("new", "lost"):
                if scan.get(key):
                    rows.append((key, " ".join(scan[key])))
        else:
            rows.append(("scan", "no reply yet"))
        rows.append((None, "SWITCHED ON (T:156)"))
        rows += [(k, YES.get(pwr.get(k), "?")) for k in ("imu", "ina", "tof", "amg", "as", "rad", "oled", "eyes")]
        rows.append((None, "POLLER INTERVALS, 30 s RINGS"))
        for k in ("tof", "amg", "as", "rad", "imu"):
            r = rings.get(k, {})
            iv = 100 if k == "imu" else st.get(k)
            rows.append((k, ("off" if not iv else f"{iv} ms") + (f", {r.get('n', 0)}/{r.get('cap', 0)} kept" if r else "")))
        rows.append(("T:1001 stream", YES.get(st.get("fb"), "?") + (f", imu every {st['imums']} ms" if st.get("imums") else "")))
        self.bus.set(rows)
        wf, ota, ntp = f.frame(405, 10.0) or {}, f.frame(1016, 30.0) or {}, f.frame(1014, 30.0) or {}
        sl, sp, trim = f.frame(1022, 60.0) or {}, f.frame(1018, 30.0) or {}, f.frame(139, 200.0) or {}
        dw = (d or {}).get("wifi", {})
        clk = f.hist.last("clk_ms", now, 5.0)
        self.net.set([
            (None, "WI-FI"), ("address", wf.get("ip", "?")), ("mac", wf.get("mac", "?")),
            ("home network", wf.get("sta_ssid", "?")), ("own AP", wf.get("ap_ssid", "?")),
            ("mode at boot", {0: "off", 1: "AP", 2: "STA", 3: "AP+STA"}.get(wf.get("wifi_mode_on_boot"), "?")),
            ("signal", f"{wf.get('rssi', dw.get('rssi', '?'))} dBm"), ("link lost", f"{dw.get('drops', 0)} times"),
            (None, "BUILD"), ("build", ota.get("build", "?")), ("elf", ota.get("elf", "?")),
            ("slot", f"{ota.get('part', '?')} ({ota.get('state', '?')})"), ("update key", YES.get(ota.get("key"), "?")),
            ("image", f"{ota.get('size', 0):,} of {ota.get('slot', 0):,} B"), ("last upload", ota.get("last") or "none"),
            (None, "CLOCK"), ("valid", YES.get(ntp.get("valid"), "?")), ("set by", ntp.get("src") or "nothing"),
            ("local", ntp.get("local") or "?"), ("zone", ntp.get("tz", "?")), ("server", ntp.get("srv", "?")),
            ("last set", f"{ntp.get('age', -1)} s ago"), ("syncs", ntp.get("n", 0)),
            ("minus this PC", "?" if clk is None else f"{clk:+.0f} ms"),
            (None, "SERIAL LINE, SPEECH, TRIM"), ("baud", f"{sl.get('baud', '?')} (boot {sl.get('boot', '?')})"),
            ("on trial", f"{sl.get('trial', 0)} ms"), ("speech", "not fitted" if sp.get("absent") else sp.get("st", "?")),
            ("queued", f"{sp.get('left', 0)} of {sp.get('q', 0)}"), ("trim L", trim.get("L", "?")), ("trim R", trim.get("R", "?")),
        ])
        rows = [(None, "name    every    sent  answered    ms   what")]
        for p in f.polls:
            state = "fail" if p.fail and not p.got else "na" if p.unsupported else "ok" if p.got else None
            rows.append((p.name, f"{p.period:5.2f} s {p.sent:6d} {p.got:7d} {'--' if p.ms is None else f'{p.ms:5.0f}'}   "
                                 + ("no reply: asked less often" if p.unsupported else p.what), state))
        self.polls.set(rows)
        for s in self.strips:
            s.refresh(now, self.win.span)
