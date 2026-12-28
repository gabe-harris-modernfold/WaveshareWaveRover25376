"""Rover Console: the FIND dialog. It shows which network would be searched and what that means before anything is
sent, runs find_rover.find() on a thread of its own, and hands back the address picked (`chosen`, with `chosen_mac`).
Nothing goes out until SEARCH is pressed."""
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar,
                               QPushButton, QVBoxLayout)

import find_rover
from theme import INK2

WHAT = ("Asks the devices on this PC's network for the rover's status: one read, {\"T\":130}, on port 80. First the "
        "last address and the devices this PC already knows (its neighbour table); if the rover is not among them, "
        "every other address of the network, once each. Nothing is changed on any device. "
        "Search only a network that is yours.")


class _Wire(QObject):
    progress = Signal(int, int, str)
    done = Signal(list)


class FindDialog(QDialog):
    def __init__(self, parent=None, saved_ip: str = "", saved_mac: str = "", nets=None, finder=find_rover.find):
        super().__init__(parent)
        self.setWindowTitle("Find the rover")
        self.setMinimumSize(640, 330)                      # (room for the wrapped text: Qt sizes a dialog too
                                                           # short for word-wrapped labels)
        self.saved_ip, self.saved_mac, self.finder = saved_ip, saved_mac, finder
        self.nets = find_rover.networks(saved_ip) if nets is None else list(nets)
        self.chosen, self.chosen_mac, self.found = "", "", []
        self._stop, self._thread, self._info = threading.Event(), None, {}
        self._wire = _Wire(self)
        self._wire.progress.connect(self._on_progress)
        self._wire.done.connect(self._on_done)

        box = QVBoxLayout(self)
        what = QLabel(WHAT)
        what.setWordWrap(True)
        what.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(what)
        row = QHBoxLayout()
        row.addWidget(QLabel("NETWORK"))
        self.net = QComboBox()
        for ip, net in self.nets:
            self.net.addItem(f"{net}   (this PC is {ip})")
        pick, _ = find_rover.choose(self.nets, saved_ip)
        if pick in self.nets:
            self.net.setCurrentIndex(self.nets.index(pick))
        row.addWidget(self.net, 1)
        self.go = QPushButton("SEARCH")
        self.go.clicked.connect(self.search)
        row.addWidget(self.go)
        box.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setRange(0, 1)
        box.addWidget(self.bar)
        self.note = QLabel(self._start_note())
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)   # ("ST:<address>" is text, not a tag)
        self.note.setStyleSheet(f"color: {INK2}")
        self.note.setMinimumHeight(2 * self.note.fontMetrics().lineSpacing())
        box.addWidget(self.note)
        self.list = QListWidget()
        self.list.setObjectName("mono")
        self.list.setMinimumHeight(70)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemSelectionChanged.connect(lambda: self.use.setEnabled(bool(self.list.selectedItems())))
        self.list.itemDoubleClicked.connect(lambda _: self.take())
        box.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.use = QPushButton("CONNECT TO IT")
        self.use.setEnabled(False)
        self.use.clicked.connect(self.take)
        close = QPushButton("CLOSE")
        close.clicked.connect(self.reject)
        row.addWidget(self.use)
        row.addWidget(close)
        box.addLayout(row)
        if not self.nets:
            self.go.setEnabled(False)
            self.net.setEnabled(False)

    def _start_note(self) -> str:
        if not self.nets:
            return "This PC is on no private IPv4 network (192.168.x.x, 10.x.x.x, 172.16-31.x.x): nothing to search."
        pick, _ = find_rover.choose(self.nets, self.saved_ip)
        last = f"The rover's last address was {self.saved_ip}. " if self.saved_ip else ""
        if pick is None or (self.saved_ip and find_rover.usable(self.saved_ip)
                            and find_rover.subnet_of(self.saved_ip) != pick[1]):
            return last + "This PC is not on that network now: pick the network the rover is on."
        return last + "Nothing has been sent yet."

    def search(self) -> None:
        if self._thread and self._thread.is_alive():       # the button reads STOP while it runs
            self._stop.set()
            self.note.setText("stopping ...")
            return
        ip, net = self.nets[self.net.currentIndex()]
        self.list.clear()
        self.found = []
        self.use.setEnabled(False)
        self.bar.setRange(0, 0)                            # busy until the first count arrives
        self.note.setText(f"searching {net} ...")
        self.go.setText("STOP")
        self.net.setEnabled(False)
        self._stop = stop = threading.Event()
        self._info = {}
        own = [a for a, _ in self.nets]

        def work() -> None:
            found = []
            try:
                found = self.finder(net, own, self.saved_ip, self.saved_mac, self._emit_progress, stop,
                                    info=self._info)
            finally:
                try:
                    self._wire.done.emit(found)
                except RuntimeError:                       # the dialog was closed meanwhile
                    pass

        self._thread = threading.Thread(target=work, name="find-rover", daemon=True)
        self._thread.start()

    def _emit_progress(self, done: int, total: int, text: str) -> None:
        try:
            self._wire.progress.emit(done, total, text)
        except RuntimeError:
            pass

    def _on_progress(self, done: int, total: int, text: str) -> None:
        self.bar.setRange(0, max(1, total))
        self.bar.setValue(done)
        self.note.setText(f"{done} of {total} asked.  {text}")

    def _on_done(self, found: list) -> None:
        stopped = self._stop.is_set()
        self.found = found
        self.go.setText("SEARCH")
        self.net.setEnabled(True)
        self.bar.setRange(0, 1)
        self.bar.setValue(0 if stopped else 1)
        for r in found:
            item = QListWidgetItem(find_rover.describe(r))
            item.setData(Qt.ItemDataRole.UserRole, r)
            self.list.addItem(item)
        if found:
            self.list.setCurrentRow(0)
            self.note.setText("1 rover found." if len(found) == 1 else f"{len(found)} rovers found: pick one.")
        elif stopped:
            self.note.setText("Stopped before the end. No rover found so far.")
        else:
            self.note.setText(find_rover.nobody(self._info) + " (Its OLED shows ST:<address> when it is; with no "
                              "home network it makes its own, at 192.168.4.1.)")

    def take(self) -> None:
        items = self.list.selectedItems()
        if items:
            r = items[0].data(Qt.ItemDataRole.UserRole)
            self.chosen, self.chosen_mac = r["ip"], r.get("mac", "")
            self.accept()

    def done(self, code: int) -> None:                     # closed any way at all: the search ends
        self._stop.set()
        super().done(code)
