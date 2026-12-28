"""Rover Console: the CONSOLE page. Type any JSON command, see every line that goes out and comes back.

A command goes through feed.submit: one that moves the rover is refused until ALLOW MOTION is ticked, one that
restarts, erases or changes Wi-Fi is asked about first, and a heartbeat of 0 or less is never sent. Passwords and
keys show as *** in the traffic, both ways.
"""
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QTableWidgetItem, QVBoxLayout, QWidget)

from page_log import table
from theme import CRIT, GOOD, INK2, INK3, SERIES, WARN
from widgets import Panel, clock

CATALOG = (
    ('{"T":130}', "feedback: volts, attitude, sensor readings (T:1001)"),
    ('{"T":126}', "raw IMU (T:1002)"),
    ('{"T":160}', "board health and loop task times"),
    ('{"T":160,"rst":1}', "health, then start the loop timings again"),
    ('{"T":161,"n":20}', "the last 20 lines of the event log"),
    ('{"T":162}', "crash records"),
    ('{"T":145}', "full I2C scan, 0x08 to 0x77"),
    ('{"T":145,"q":1}', "quick I2C scan: the known addresses only"),
    ('{"T":152}', "sensor poller: report only"),
    ('{"T":152,"tof":200,"amg":200,"as":1000,"rad":200}', "sensor poller on"),
    ('{"T":152,"tof":0,"amg":0,"as":0,"rad":0}', "sensor poller off"),
    ('{"T":149}', "one AS7341 reading"),
    ('{"T":150}', "one radar reading"),
    ('{"T":150,"cfg":1}', "radar reading with its detection settings"),
    ('{"T":151}', "one AMG8833 thermal frame"),
    ('{"T":154}', "emote engine: report only"),
    ('{"T":154,"list":1}', "emote and light-flash names"),
    ('{"T":154,"name":"happy"}', "show an emote for 6 s"),
    ('{"T":154,"auto":1}', "auto emote on"),
    ('{"T":154,"flash":"pop"}', "play one light flash"),
    ('{"T":155}', "the board's clock"),
    ('{"T":155,"sync":1}', "ask for a clock sync now"),
    ('{"T":156}', "which chips are switched on"),
    ('{"T":156,"all":1}', "wake every chip"),
    ('{"T":157}', "running build and update state"),
    ('{"T":158}', "the 30 s history rings: summary"),
    ('{"T":158,"s":"imu","n":10}', "ten rows of the IMU ring"),
    ('{"T":159}', "speech module: report only"),
    ('{"T":159,"say":"hello"}', "say something"),
    ('{"T":163}', "the serial line's speed"),
    ('{"T":405}', "Wi-Fi: address, signal, networks (passwords hidden here)"),
    ('{"T":139}', "wheel trim"),
    ('{"T":3,"lineNum":0,"Text":"hello"}', "a line on the OLED"),
    ('{"T":-3}', "OLED back to its status screen"),
    ('{"T":200}', "list the files in flash"),
    ('{"T":602}', "the boot mission"),
    ('{"T":601}', "free flash space"),
    ('{"T":302}', "the board's MAC address"),
    ('{"T":1,"L":0,"R":0}', "STOP the wheels (always allowed)"),
    ('{"T":136,"cmd":1000}', "heartbeat 1 s (asks first)"),
    ('{"T":146}', "one ToF frame: stops the motors (asks first)"),
    ('{"T":1,"L":0.1,"R":0.1}', "wheels forward at 20 % (needs ALLOW MOTION)"),
    ('{"T":600}', "restart the board (asks first)"),
)
DIR_INK = {"tx": SERIES[0], "rx": INK2, "er": CRIT}
MAX_ROWS = 2000


class Entry(QLineEdit):
    """The command line, with up and down through what was sent before."""

    def __init__(self):
        super().__init__()
        self.past, self.at = [], 0

    def keep(self, text: str) -> None:
        if text and (not self.past or self.past[-1] != text):
            self.past.append(text)
        self.at = len(self.past)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.past:
            self.at = max(0, min(len(self.past), self.at + (-1 if ev.key() == Qt.Key.Key_Up else 1)))
            self.setText(self.past[self.at] if self.at < len(self.past) else "")
            return
        super().keyPressEvent(ev)


class CmdPage(QWidget):
    name = "CONSOLE"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        self._n = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(6, 4, 6, 4)
        self.entry = Entry()
        self.entry.setPlaceholderText('a JSON command, for example {"T":160}   (Enter sends, Up and Down for earlier ones)')
        self.entry.returnPressed.connect(self.send)
        top.addWidget(self.entry, 1)
        send = QPushButton("SEND")
        send.clicked.connect(self.send)
        top.addWidget(send)
        self.motion = QCheckBox("ALLOW MOTION")
        self.motion.setToolTip("Let commands that move the rover through (wheels, arm, gimbal, missions). Wheels off the floor first.")
        self.motion.toggled.connect(lambda on: setattr(self.feed, "allow_motion", on))
        top.addWidget(self.motion)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addLayout(top)
        self.said = QLabel("nothing sent from here yet")
        self.said.setContentsMargins(8, 0, 8, 4)
        self.said.setStyleSheet(f"color:{INK2}")
        box.addWidget(self.said)
        lay.addWidget(Panel("COMMAND", box))
        body = QHBoxLayout()
        body.setSpacing(4)
        bar = QHBoxLayout()
        bar.setContentsMargins(6, 3, 6, 3)
        self.polls = QCheckBox("show the console's own polls")
        self.polls.toggled.connect(self._refill)
        bar.addWidget(self.polls)
        bar.addSpacing(14)
        self.hold = QCheckBox("hold")
        bar.addWidget(self.hold)
        bar.addSpacing(14)
        bar.addWidget(QLabel("only lines with"))
        self.find = QLineEdit()
        self.find.setMaximumWidth(220)
        self.find.textChanged.connect(self._refill)
        bar.addWidget(self.find)
        bar.addStretch(1)
        self.count = QLabel()
        self.count.setStyleSheet(f"color:{INK3}")
        bar.addWidget(self.count)
        self.tab = table(["TIME", "", "FROM", "T", "TEXT"], [70, 26, 86, 44])
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addLayout(bar)
        box.addWidget(self.tab)
        body.addWidget(Panel("TRAFFIC  (tx out, rx back, er failed; passwords and keys shown as ***)", box), 7)
        self.list = QListWidget()
        for text, what in CATALOG:
            item = QListWidgetItem(f"{text}\n    {what}")
            item.setData(Qt.ItemDataRole.UserRole, text)
            self.list.addItem(item)
        self.list.itemClicked.connect(lambda it: self.entry.setText(it.data(Qt.ItemDataRole.UserRole)))
        self.list.itemDoubleClicked.connect(lambda it: self.send())
        self.list.setStyleSheet("QListWidget { background: transparent; border: 0; font-family: Consolas; font-size: 8.5pt; }"
                                "QListWidget::item { border-bottom: 1px solid #262626; padding: 1px 4px; }")
        body.addWidget(Panel("COMMANDS  (click to fill in, double-click to send)", self.list), 3)
        lay.addLayout(body, 1)

    def _say(self, text: str, ink: str) -> None:
        self.said.setText(text)
        self.said.setStyleSheet(f"color:{ink}")

    def send(self) -> None:
        text = self.entry.text().strip()
        if not text:
            return
        try:
            cmd = json.loads(text)
        except json.JSONDecodeError as e:
            self._say(f"not JSON: {e.msg} at character {e.pos}", CRIT)
            return
        verdict, why = self.feed.submit(cmd)
        if verdict == "confirm":
            ask = QMessageBox.question(self, "Send this command?", f"{text}\n\nThis {why}.\n\nSend it?")
            if ask != QMessageBox.StandardButton.Yes:
                self._say("not sent", INK2)
                return
            verdict, why = self.feed.submit(cmd, confirmed=True)
        if verdict == "ok":
            self.entry.keep(text)
            self.entry.clear()
            self._say(f"sent: {text}", GOOD)
        else:
            self._say(f"REFUSED: {why}", WARN if verdict == "motion" else CRIT)

    def _refill(self, *_) -> None:
        self._n = 0
        self.tab.setRowCount(0)

    def refresh(self, now: float) -> None:
        if self.hold.isChecked():
            return
        rows = self.feed.traffic_since(self._n)
        want = self.find.text().strip().lower()
        polls = self.polls.isChecked()
        at_end = self.tab.verticalScrollBar().value() >= self.tab.verticalScrollBar().maximum() - 2
        for r in rows:
            self._n = r["n"]
            if not polls and r["kind"].startswith("poll") and r["dir"] != "er":
                continue
            if want and want not in r["text"].lower() and want not in r["kind"]:
                continue
            i = self.tab.rowCount()
            self.tab.insertRow(i)
            ink = QColor(DIR_INK[r["dir"]])
            cells = (clock(r["wall"]), r["dir"], r["kind"], "" if r["T"] is None else str(r["T"]), r["text"])
            for c, cell in enumerate(cells):
                item = QTableWidgetItem(cell)
                if c in (1, 2) or r["dir"] == "er":
                    item.setForeground(ink)
                elif c == 0:
                    item.setForeground(QColor(INK2))
                self.tab.setItem(i, c, item)
        while self.tab.rowCount() > MAX_ROWS:
            self.tab.removeRow(0)
        if rows and at_end:
            self.tab.scrollToBottom()
        self.count.setText(f"{self.tab.rowCount()} lines shown, {self.feed.sent} commands sent, {self.feed.failed} failed")
