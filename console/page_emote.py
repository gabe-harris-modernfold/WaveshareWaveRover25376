"""Rover Console: the EMOTES page. The JD eyes as they are now (played from the firmware's own emote engine, see
eyes.py: the board names the emote, it does not report the LEDs), what the engine says about itself, and the
history: which emote showed when and why, every change as a line, and how the time was shared out.

The board is asked once a second ({"T":154}), so a change shows up to a second late and an emote that came and went
inside one second is missed. The history starts when the console connects: the board keeps none itself.
"""
from collections import defaultdict

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from eyes import NAMES
from theme import EMOTE_INK, INK2, INK3
from widgets import KV, Bars, Eyes, Panel, Timeline, clock

SPANS = (("2 min", 120.0), ("10 min", 600.0), ("1 h", 3600.0), ("ALL", 0.0))


class EmotePage(QWidget):
    name = "EMOTES"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        self.span, self._rows = 600.0, -1
        grid = QGridLayout(self)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setSpacing(4)
        left = QVBoxLayout()
        left.setSpacing(4)
        self.eyes = Eyes(pad=14)
        self.eyes.setMinimumHeight(170)
        self.now_text = QLabel()
        self.now_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box = QVBoxLayout()
        box.setContentsMargins(4, 4, 4, 6)
        box.addWidget(self.eyes, 1)
        box.addWidget(self.now_text)
        left.addWidget(Panel("EYES NOW  (played from the emote engine, not read off the LEDs)", box), 3)
        self.state = KV(2, 92)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 4)
        box.addWidget(self.state)
        row = QHBoxLayout()
        row.setContentsMargins(6, 0, 6, 0)
        self.auto = QPushButton("AUTO EMOTE")
        self.auto.setCheckable(True)
        self.auto.setToolTip("The rover picks its own emote from what it is doing ({\"T\":154,\"auto\":0|1})")
        self.auto.clicked.connect(lambda on: self.feed.ask({"T": 154, "auto": 1 if on else 0}))
        row.addWidget(self.auto)
        row.addStretch(1)
        box.addLayout(row)
        left.addWidget(Panel("ENGINE", box))
        gal = QGridLayout()
        gal.setContentsMargins(4, 4, 4, 4)
        gal.setSpacing(3)
        self.thumbs = {}
        for i, name in enumerate(NAMES[1:]):
            e = i + 1
            cell = QVBoxLayout()
            cell.setSpacing(0)
            eye = Eyes(pad=2)
            eye.setMinimumHeight(30)
            eye.setCursor(Qt.CursorShape.PointingHandCursor)
            eye.setToolTip(f"show {name} for 6 s")
            eye.clicked.connect(lambda e=e: self.feed.ask({"T": 154, "e": e, "ms": 6000}))
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setStyleSheet(f"color:{INK2};font-size:7.5pt")
            cell.addWidget(eye, 1)
            cell.addWidget(lab)
            gal.addLayout(cell, i // 5, i % 5)
            self.thumbs[e] = eye
        left.addWidget(Panel("ALL 22 EMOTES, PLAYING  (click one to show it on the rover for 6 s)", gal), 4)
        grid.addLayout(left, 0, 0)
        right = QVBoxLayout()
        right.setSpacing(4)
        bar = QHBoxLayout()
        bar.setContentsMargins(6, 3, 6, 3)
        bar.addWidget(QLabel("SHOW THE LAST"))
        group = QButtonGroup(self)
        self.span_buttons = []
        for label, secs in SPANS:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(secs == self.span)
            b.clicked.connect(lambda _=False, s=secs: setattr(self, "span", s))
            group.addButton(b)
            bar.addWidget(b)
            self.span_buttons.append(b)
        bar.addStretch(1)
        self.count = QLabel()
        self.count.setStyleSheet(f"color:{INK3}")
        bar.addWidget(self.count)
        self.timeline = Timeline()
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addLayout(bar)
        box.addWidget(self.timeline)
        right.addWidget(Panel("HISTORY: WHICH EMOTE, AND WHY  (▼ a light flash; point at a stretch for its times)", box))
        low = QHBoxLayout()
        low.setSpacing(4)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["AT", "EMOTE", "WHY", "HELD"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setMinimumSectionSize(14)
        self.table.verticalHeader().setDefaultSectionSize(17)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for c, w in enumerate((70, 104, 150)):
            self.table.setColumnWidth(c, w)
        low.addWidget(Panel("EVERY CHANGE, NEWEST FIRST", self.table), 5)
        shares = QVBoxLayout()
        shares.setSpacing(4)
        self.by_emote, self.by_why = Bars(78, 104), Bars(78, 104)
        self.p_emote = Panel("TIME EACH EMOTE SHOWED", self.by_emote)
        shares.addWidget(self.p_emote, 3)
        shares.addWidget(Panel("TIME BY REASON", self.by_why), 2)
        low.addLayout(shares, 4)
        right.addLayout(low, 1)
        grid.addLayout(right, 0, 1)
        grid.setColumnMinimumWidth(0, 440)
        grid.setColumnStretch(1, 1)

    def refresh(self, now: float) -> None:
        f, sim = self.feed, self.win.eyes
        e = f.frame(1013, 5.0)
        with f.lock:
            segs, flashes = list(f.emotes), list(f.flashes)
        seg = segs[-1] if segs else None
        held = now - seg["t"] if seg else 0.0
        if e:
            fr = sim.frame(e.get("e"), held) if e.get("on") else None
            note = ("engine off" if not e.get("on") else "no simulator: python firmware/eyes_sim/eyes_sim.py sheet"
                    if sim.available is False else "" if fr else "working out the frames…")
            self.eyes.set(fr[0] if fr else None, fr[1] if fr else 0, (e.get("br", 100) or 0) / 100.0, note)
            self.now_text.setText(f'<span style="font-size:15pt;font-weight:700">{e.get("name", "?")}</span>'
                                  f'&nbsp;&nbsp;<span style="color:{INK2}">because</span>&nbsp;<b>{e.get("why", "?")}</b>'
                                  f'&nbsp;&nbsp;<span style="color:{INK3}">for {held:.0f} s</span>')
            yes = {1: "yes", 0: "no"}
            self.state.set([
                ("emote", f"{e.get('e')}  {e.get('name', '?')}"), ("why", e.get("why", "?")),
                ("engine on", yes.get(e.get("on"), "?")), ("auto emote", yes.get(e.get("auto"), "?")),
                ("brightness", f"{e.get('br', '?')} %"), ("eyes answer", yes.get(e.get("present"), "?"), None if e.get("present") else "fail"),
                ("writes refused", e.get("nack", 0), "warn" if e.get("nack") else None),
                ("light flashes", "on" if e.get("fl") else "off"), ("flashes begun", e.get("fln", 0)),
                ("flash LEDs", "answer" if e.get("led") else "not found"), ("LED write errors", e.get("lerr", 0)),
                ("seen here", f"{len(flashes)} flashes, {sum(1 for s in segs if s['e'] is not None)} changes"),
            ])
            if not self.auto.isDown():
                self.auto.setChecked(bool(e.get("auto")))
        else:
            self.eyes.set(None, note="NO DATA")
            self.now_text.setText(f'<span style="color:{INK3}">no T:154 reply: no link, or a firmware without the emote engine</span>')
            self.state.set([])
        for n in range(1, 23):                             # every emote playing; worked out one at a time
            fr = sim.frame(n, now)
            if fr is None:
                break
            self.thumbs[n].set(fr[0], fr[1])
        first = segs[0]["t"] if segs else now
        span = self.span or max(60.0, now - first)
        self.timeline.set(segs, flashes, now, span)
        self.count.setText(f"history kept since {clock(segs[0]['wall'])}" if segs else "no history yet")
        self._table(segs, now)
        by_e, by_w = defaultdict(float), defaultdict(float)
        for i, s in enumerate(segs):
            end = segs[i + 1]["t"] if i + 1 < len(segs) else now
            if s["e"] is None:
                continue
            by_e[s["name"] if s.get("on") else "(off)"] += end - s["t"]
            by_w[s["why"]] += end - s["t"]
        total = sum(by_e.values()) or 1.0
        fmt = lambda v: f"{v:6.0f} s  {100 * v / total:4.1f} %"   # noqa: E731
        self.by_emote.set([(k, v, fmt(v), EMOTE_INK.get(k, INK3), None) for k, v in sorted(by_e.items(), key=lambda kv: -kv[1])])
        self.by_why.set([(k, v, fmt(v), "#8a8a8a", None) for k, v in sorted(by_w.items(), key=lambda kv: -kv[1])])

    def _table(self, segs: list, now: float) -> None:
        rows = [s for s in segs if s["e"] is not None]
        if len(rows) != self._rows:
            self._rows = len(rows)
            self.table.setRowCount(len(rows))
            for r, s in enumerate(reversed(rows)):
                for c, text in enumerate((clock(s["wall"]), s["name"] if s.get("on") else "(engine off)", s["why"], "")):
                    self.table.setItem(r, c, QTableWidgetItem(text))
        ends = {id(s): (segs[i + 1]["t"] if i + 1 < len(segs) else now) for i, s in enumerate(segs)}
        for r, s in enumerate(list(reversed(rows))[:40]):  # the stretch still running counts up
            item = self.table.item(r, 3)
            if item is not None:
                item.setText(f"{ends[id(s)] - s['t']:.0f} s" + ("  (now)" if r == 0 else ""))
