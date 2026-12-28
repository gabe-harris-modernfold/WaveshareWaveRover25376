"""Rover Console: the GRAPHS page. Every chart there is (plots.CHARTS), in a grid: pick which groups and how many across (the time
shown is set in the top bar, for every page)."""
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from plots import CATEGORIES, CHARTS, WIDE, Strip

ROW_H = 124


class GraphsPage(QWidget):
    name = "GRAPHS"

    def __init__(self, win):
        super().__init__()
        self.win, self.feed = win, win.feed
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        bar = QHBoxLayout()
        bar.setSpacing(4)
        bar.addWidget(QLabel("GROUPS"))
        self.cats = {}
        for cat in CATEGORIES:
            b = QPushButton(cat)
            b.setCheckable(True)
            b.setChecked(cat != "FUSION")                  # (they have a page of their own: here on request)
            b.clicked.connect(self._layout)
            self.cats[cat] = b
            bar.addWidget(b)
        bar.addSpacing(16)
        bar.addWidget(QLabel("ACROSS"))
        self.cols = QComboBox()
        self.cols.addItems([str(n) for n in range(2, 9)])
        self.cols.setCurrentText(str(win.cfg.get("graph_cols", 6)))
        self.cols.currentTextChanged.connect(self._layout)
        bar.addWidget(self.cols)
        bar.addStretch(1)
        self.note = QLabel("point at a graph for the values at that moment")
        self.note.setStyleSheet("color:#6b6b6b")
        bar.addWidget(self.note)
        lay.addLayout(bar)
        self.strips = [Strip(spec, self.feed.hist, win.unit) for spec in CHARTS]
        self.inner = QWidget()
        self.inner.setObjectName("plane")
        self.grid = QGridLayout(self.inner)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.inner)
        lay.addWidget(scroll, 1)
        self._layout()

    def _layout(self, *_) -> None:
        cols = int(self.cols.currentText())
        self.win.cfg["graph_cols"] = cols
        for s in self.strips:
            self.grid.removeWidget(s)
            s.setVisible(False)
        shown = [s for s in self.strips if self.cats[s.cat].isChecked()]
        at = 0
        for s in shown:
            wide = min(3, cols - 1) if WIDE in s.opts and cols > 2 else 1
            if at % cols + wide > cols:
                at += 1
            s.setMinimumHeight(ROW_H)
            self.grid.addWidget(s, at // cols, at % cols, 1, wide)
            s.setVisible(True)
            at += wide
        for c in range(8):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
            self.grid.setColumnMinimumWidth(c, 0)

    def refresh(self, now: float) -> None:
        for s in self.strips:
            if s.isVisible():
                s.refresh(now, self.win.span)
