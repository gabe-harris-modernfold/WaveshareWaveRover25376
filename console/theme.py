"""Rover Console: colours, fonts and the Qt style sheet.

The chart colours are the dark column of the dataviz reference palette, in its fixed order, on its dark surface
(#191919). That order is what keeps neighbouring lines apart for colour-blind readers, so a chart's channels take
the slots in order (x, y, z are blue, orange, aqua on every chart) and a slot is never reused for a state.
States (OK, WARN, FAIL) have their own four colours and always come with the word.
"""
SURFACE = "#191919"          # a chart or panel
PLANE = "#0b0b0b"            # the window behind them
RAISED = "#232323"           # a header strip, a selected row
INK = "#efefef"
INK2 = "#9c9c9c"             # axis ticks, labels, units
INK3 = "#6b6b6b"             # the faintest text that still has to be read
GRID = "#303030"
AXIS = "#474747"
SERIES = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263")
GOOD, WARN, SERIOUS, CRIT = "#0aac23", "#fbb315", "#f18a59", "#dc3c3d"
STATE = {"ok": (GOOD, "OK"), "warn": (WARN, "WARN"), "fail": (CRIT, "FAIL"), "off": (INK3, "OFF"), "na": (INK3, "--")}
LOG_INK = {"E": CRIT, "W": WARN, "I": INK, "D": INK2, "B": SERIES[0]}

FONT_UI = "Segoe UI"
FONT_MONO = "Consolas"

# One colour per emote for the history timeline, by mood (cool = at rest, warm = stirred up, red = trouble). There
# are 22, far past what hue alone can tell apart, so every segment also carries its name wherever it fits and the
# table beside the timeline lists each change in words.
EMOTE_INK = {
    "none": "#3a3a3a", "calm": "#338ced", "happy": "#d28e05", "excited": "#e76624", "love": "#e24d8b",
    "curious": "#00a888", "thinking": "#9887ef", "scanning": "#2bb7c9", "focused": "#84b9f3", "surprised": "#f2c94c",
    "startled": "#f18a59", "wary": "#b98a2e", "frustrated": "#c8562a", "angry": "#dc3c3d", "sad": "#5b7fb5",
    "sleepy": "#6a5fb0", "asleep": "#44446a", "dizzy": "#c561d6", "tired": "#7d7396", "confused": "#a56ad8",
    "determined": "#0aac23", "alarmed": "#ff4d4f", "sparkle": "#f5d76e",
}

# The motion filter's four states, in the chart palette's fixed order: the same colour in the probability graph, the
# bars and the history band (which also writes each state's name).
MOTION_INK = {"STILL": SERIES[0], "DRIVING": SERIES[1], "TURNING": SERIES[2], "HANDLED": SERIES[3]}

QSS = f"""
* {{ font-family: "{FONT_UI}"; font-size: 9pt; color: {INK}; }}
QMainWindow, QWidget#plane {{ background: {PLANE}; }}
QFrame#panel {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 3px; }}
QLabel#ptitle {{ color: {INK2}; font-size: 8pt; font-weight: 600; letter-spacing: 1px; padding: 2px 6px;
                background: {RAISED}; border-bottom: 1px solid {GRID}; }}
QLabel#mono, QPlainTextEdit, QLineEdit, QTableView, QTableWidget {{ font-family: "{FONT_MONO}"; }}
QScrollArea, QScrollArea > QWidget > QWidget#plane {{ background: {PLANE}; border: 0; }}
QTabWidget::pane {{ border: 0; background: {PLANE}; }}
QTabBar::tab {{ background: {PLANE}; color: {INK2}; padding: 4px 14px; border: 0; border-bottom: 2px solid {PLANE};
               font-weight: 600; letter-spacing: 1px; }}
QTabBar::tab:selected {{ color: {INK}; border-bottom: 2px solid {INK}; }}
QTabBar::tab:hover {{ color: {INK}; }}
QPushButton, QComboBox, QToolButton {{ background: {RAISED}; border: 1px solid {AXIS}; border-radius: 3px;
               padding: 2px 8px; min-height: 18px; }}
QPushButton:hover, QComboBox:hover, QToolButton:hover {{ border-color: {INK2}; }}
QPushButton:checked, QToolButton:checked {{ background: {INK}; color: {PLANE}; border-color: {INK}; }}
QPushButton:disabled {{ color: {INK3}; }}
QComboBox QAbstractItemView {{ background: {RAISED}; selection-background-color: {AXIS}; }}
QLineEdit, QPlainTextEdit {{ background: {PLANE}; border: 1px solid {AXIS}; border-radius: 3px; padding: 2px 4px;
               selection-background-color: {SERIES[0]}; }}
QDialog {{ background: {PLANE}; }}
QListWidget {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 3px; outline: 0; }}
QListWidget::item:selected {{ background: {AXIS}; color: {INK}; }}
QProgressBar {{ background: {RAISED}; border: 0; border-radius: 3px; }}
QProgressBar::chunk {{ background: {SERIES[0]}; border-radius: 3px; }}
QTableWidget, QTableView {{ background: {SURFACE}; alternate-background-color: #1e1e1e; gridline-color: {GRID};
               border: 0; selection-background-color: {AXIS}; }}
QTableView {{ outline: 0; }}
QTableView::item {{ border: 0; padding: 0 3px; }}
QTableView::item:selected {{ background: {AXIS}; color: {INK}; }}
QHeaderView::section {{ background: {RAISED}; color: {INK2}; border: 0; border-right: 1px solid {GRID};
               border-bottom: 1px solid {GRID}; padding: 1px 4px; font-size: 8pt; font-weight: 600; }}
QScrollBar:vertical {{ background: {PLANE}; width: 10px; }} QScrollBar:horizontal {{ background: {PLANE}; height: 10px; }}
QScrollBar::handle {{ background: {AXIS}; border-radius: 4px; min-height: 20px; min-width: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QCheckBox::indicator {{ width: 12px; height: 12px; border: 1px solid {INK2}; border-radius: 2px; background: {PLANE}; }}
QCheckBox::indicator:checked {{ background: {INK}; }}
QToolTip {{ background: {RAISED}; color: {INK}; border: 1px solid {AXIS}; }}
QSplitter::handle {{ background: {PLANE}; }}
QStatusBar {{ background: {PLANE}; color: {INK2}; }}
"""
