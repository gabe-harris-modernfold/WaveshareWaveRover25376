"""Rover Console: the LOG page. The board's event log as it grows (it survives a reset, so the lines from before
a crash are there), and the crash records in its flash: click one to read it in full."""
import time

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from theme import INK2, INK3, LOG_INK
from widgets import Panel, clock

LEVELS = {"E": "ERROR", "W": "WARN", "I": "INFO", "D": "DEBUG", "B": "BOOT"}
RANK = {"E": 1, "W": 2, "B": 2, "I": 3, "D": 4}
CAUSES = {0: "illegal instruction", 2: "instruction fetch error", 3: "load/store error", 6: "integer divide by zero",
          9: "unaligned load/store", 20: "instruction fetch from a bad address", 28: "load from a bad address",
          29: "store to a bad address"}                    # as firmware/tools/crash.py names them


def table(cols: list, widths: list) -> QTableWidget:
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setMinimumSectionSize(14)
    t.verticalHeader().setDefaultSectionSize(17)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.horizontalHeader().setStretchLastSection(True)
    for c, w in enumerate(widths):
        t.setColumnWidth(c, w)
    return t


def record_text(rec: dict) -> str:
    """One crash record in words (the layout of firmware/tools/crash.py show, without the source lines: for those
    run `python firmware/tools/crash.py show <n>`, which has the build's ELF)."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rec["utc"])) if rec.get("utc") else "clock not set"
    out = [f"Crash record {rec.get('n')}: {rec.get('reason')}  (reset codes {rec.get('rst')}, crash {rec.get('streak')} in a row)"]
    if rec.get("old"):
        out.append("  The core dump is from an earlier run than the one before this boot; no black box for it.")
    elif rec.get("box") == 0:
        out.append("  No black box: the board was powered off before, or its RTC memory was lost.")
    else:
        out.append(f"  build {rec.get('build')}, boot {rec.get('boot')}, up {rec.get('up', 0) / 1000:.1f} s, {when}")
        out.append(f"  loop task running: {rec.get('stage')}" + ("   (the guard reset a stuck loop)" if rec.get("stall") else ""))
        if rec.get("cut"):
            out.append("  the motor guard had cut the motors: a drive command was in force with loop() not running")
        c = rec.get("cmd") or rec.get("last")
        if c:
            out.append(f"  {'command running' if rec.get('cmd') else 'last command finished'}: T:{c.get('T')} from {c.get('src')} at {c.get('ms')} ms")
        out.append(f"  heap {rec.get('heap')} (low {rec.get('heap_min')}), battery {rec.get('v')} V, wheel PWM {rec.get('pwm')}, "
                   f"home Wi-Fi {'up' if rec.get('sta') else 'down'}, rssi {rec.get('rssi')}, longest loop pass {rec.get('loop_max')} ms")
    d = rec.get("dump") or {}
    if d.get("task"):
        cause = d.get("cause")
        out.append(f"  crashed task: {d.get('task')}, PC {d.get('pc')}, cause {cause}"
                   + (f" ({CAUSES[cause]})" if cause in CAUSES else "") + f", address {d.get('vaddr')}")
        out.append(f"  backtrace (ELF {d.get('elf')}.elf): " + " ".join(d.get("bt") or []))
        out.append(f"  source lines: python firmware/tools/crash.py show {rec.get('n')}")
    else:
        out.append("  no core dump")
    if rec.get("log"):
        out.append("  event log before the reset:")
        out += [f"    {row[0] / 1000:10.3f}  {LEVELS.get(row[1], row[1]):5}  {row[2]}" for row in rec["log"] if len(row) >= 3]
    return "\n".join(out)


class LogPage(QWidget):
    name = "LOG"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        self._n, self._crash_key, self._picked = 0, None, None
        self._list = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        bar = QHBoxLayout()
        bar.setContentsMargins(6, 3, 6, 3)
        bar.addWidget(QLabel("SHOW"))
        self.level = QComboBox()
        self.level.addItems(["everything", "info and worse", "warnings and errors", "errors only"])
        self.level.currentIndexChanged.connect(self._refill)
        bar.addWidget(self.level)
        self.follow = QCheckBox("follow the newest line")
        self.follow.setChecked(True)
        bar.addWidget(self.follow)
        bar.addStretch(1)
        self.count = QLabel()
        self.count.setStyleSheet(f"color:{INK3}")
        bar.addWidget(self.count)
        self.log = table(["WHEN", "BOARD s", "LEVEL", "TEXT"], [70, 84, 56])
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addLayout(bar)
        box.addWidget(self.log)
        lay.addWidget(Panel("EVENT LOG  (kept over a reset, lost at power-off; WHEN is known for this boot only)", box), 5)
        right = QVBoxLayout()
        right.setSpacing(4)
        self.boot = QLabel()
        self.boot.setContentsMargins(6, 3, 6, 3)
        self.crashes = table(["N", "WHEN", "REASON", "BUILD", "UP", "IN TASK", "WHERE"], [28, 126, 70, 84, 58, 60])
        self.crashes.itemSelectionChanged.connect(self._pick)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.boot)
        box.addWidget(self.crashes)
        right.addWidget(Panel("CRASH RECORDS IN FLASH  (click one)", box), 2)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        right.addWidget(Panel("RECORD", self.detail), 3)
        lay.addLayout(right, 4)

    def _refill(self, *_) -> None:
        self._n = 0
        self.log.setRowCount(0)

    def refresh(self, now: float) -> None:
        f = self.feed
        with f.lock:
            rows = [r for r in f.log_lines if r[0] >= self._n]
            total = len(f.log_lines)
        worst = (4, 3, 2, 1)[self.level.currentIndex()]
        for n, ms, letter, text, wall in rows:
            self._n = n + 1
            if RANK.get(letter, 3) > worst:
                continue
            r = self.log.rowCount()
            self.log.insertRow(r)
            ink = QColor(LOG_INK.get(letter, INK2))
            for c, cell in enumerate((clock(wall) if wall else "", f"{ms / 1000:.3f}", LEVELS.get(letter, letter), text)):
                item = QTableWidgetItem(cell)
                if c == 2 or letter in ("E", "W", "B"):
                    item.setForeground(ink)
                elif c < 2:
                    item.setForeground(QColor(INK2))
                self.log.setItem(r, c, item)
        if rows and self.follow.isChecked():
            self.log.scrollToBottom()
        self.count.setText(f"{self.log.rowCount()} of {total} lines")
        got = f.frame(1021)
        if got and "recs" in got:                         # (a reply about one record has "rec" and no list)
            self._list = got
        lst = self._list
        if lst:
            recs = lst.get("recs") or []
            key = tuple(r.get("n") for r in recs)
            b, dump = lst.get("boot", {}), lst.get("dump", {})
            self.boot.setText(f"boot {b.get('n', '?')} since power-on, last reset: <b>{b.get('reason', '?')}</b>;  core dump in flash: "
                              + (f"{dump.get('size'):,} bytes" if dump.get("size") else "none"))
            if key != self._crash_key:
                self._crash_key = key
                self.crashes.setRowCount(len(recs))
                for r, rec in enumerate(recs):
                    d = rec.get("dump") or {}
                    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(rec["utc"])) if rec.get("utc") else "clock not set"
                    cells = (str(rec.get("n")), when, rec.get("reason", "?"), rec.get("build", "?"),
                             f"{rec.get('up', 0) / 1000:.0f} s", rec.get("stage", "?"),
                             f"{d['task']} at {d['pc']}" if d.get("task") else "no core dump") if not rec.get("bad") else \
                            (str(rec.get("n")), "(unreadable)", "", "", "", "", "")
                    for c, cell in enumerate(cells):
                        self.crashes.setItem(r, c, QTableWidgetItem(cell))
                if recs and self._picked is None:
                    self.crashes.selectRow(0)             # (asks the rover for that record: a read)
        else:
            self.boot.setText(f'<span style="color:{INK3}">no T:162 reply yet</span>')
        if self._picked is not None:
            rec = f.crash_recs.get(self._picked)
            text = record_text(rec) if rec else f"asking the rover for record {self._picked}…"
            if text != self.detail.toPlainText():
                self.detail.setPlainText(text)

    def _pick(self) -> None:
        row = self.crashes.currentRow()
        item = self.crashes.item(row, 0) if row >= 0 else None
        if item is None or not item.text().isdigit():
            return
        self._picked = int(item.text())
        if self._picked not in self.feed.crash_recs:
            self.feed.ask({"T": 162, "n": self._picked})
