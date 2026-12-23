"""Rover Deck: the look and the layout. Colours, fonts, and the screen rectangles that are both drawn and tapped.

No pygame and no state: every other module of the app may import it.
"""
W, H = 1280, 800

# Look: an "under construction" job site in yellow and black, after the bumblebee-striped muscle cars of the
# late 60s. Status colours stay green (go) and red (stop) so they never read as part of the paint.
YEL = (250, 200, 20)          # body yellow
YEL_DIM = (120, 98, 22)       # yellow in shadow: idle rings, unselected outlines
BLK = (14, 13, 11)            # stripe black
BG = (22, 21, 18)             # asphalt
PANEL = (32, 30, 25)          # panel body
CHIP = (52, 49, 41)           # unselected field / switched-off key
INK = (246, 240, 222)         # text on dark
MUTED = (172, 162, 136)       # labels on dark
FAINT = (112, 106, 90)        # small print on dark
GOOD = (70, 210, 110)
AMBER = (255, 140, 0)        # the link lamp while connecting (yellow would vanish on the header)
BAD = (235, 60, 50)
CHROME, CHROME_DK = (214, 212, 204), (128, 126, 118)   # dial bezels and bolt heads
EARTH = (58, 46, 16)          # ground half of the attitude indicator
OD_COL = (255, 128, 20)       # overdrive: hot orange
# Condensed bold, if the system has it: DejaVu Sans Condensed on SteamOS, Bahnschrift on Windows. Otherwise pygame's own.
FACE_FILES = ("/usr/share/fonts/TTF/DejaVuSansCondensed-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
              "C:/Windows/Fonts/bahnschrift.ttf")

# Touch: these screen rectangles answer a tap as well as being drawn. A tap can stop the rover, toggle the lights,
# send the OLED message, open or change settings and clear the warning. It can never make the rover move, with one
# exception (the owner's request, 2026-12-20): a tap on the SCOPE page's CONTACT card switches the tracking spin on,
# and that moves the rover by itself, in a burst every 30 s (track_spin.py), until it is switched off or stopped.
FIELD_RECTS = ([(240 + i * 150, 220, 120, 70) for i in range(4)] +          # address octets
               [(240 + j * 280, 350, 260, 70) for j in range(2)] +          # max speed, max turn rate
               [(240, 480, 440, 70), (700, 480, 340, 70)] +                 # connection, power
               [(800, 350, 240, 70)])                                       # floor (picks the tuned spin set)
CYCLE_FIELDS = (6, 7, 8)       # choice fields: a tap in the middle steps to the next choice
SAVE_RECT, CANCEL_RECT = (240, 618, 300, 60), (560, 618, 240, 60)
WARN_OK_RECT = (420, 512, 440, 60)
DATA_RECT = (880, 22, 130, 52)  # header, above the CONTROLS panel: DATA page on and off (or Y)
BOOST_RECT = (735, 22, 130, 52) # header, left of DATA: BOOST on and off (tap only)
ROW_Y0, ROW_DY = 170, 52       # controls panel rows (11 of them)
TOF_RECT = (60, 466, 276, 278)      # SCOPE page: the ToF DEPTH card. A tap opens it out ...
BIG_RECT = (8, 110, 1264, 672)      # ... over everything between the two caution tapes, and a tap there closes it
CONTACT_RECT = (944, 466, 276, 278)  # SCOPE page: the CONTACT card. A tap switches the tracking spin on and off
REC_RECT = (60, 166, 336, 64)       # RECORDINGS page: record on and off (RB does the same, on every driving page)
REC_LIST = (60, 242, 336, 396)      # ... the list: LIVE VIEW, then the recordings, newest first
REC_ROW_H = 44                      # ... a row of it (REC_LIST holds 9): a tap picks it
REC_BAR = (432, 638, 768, 22)       # ... the timeline of the recording being played: a tap jumps there
REC_PLAY_RECT = (432, 692, 200, 46)   # ... play and pause (or A)
REC_DEL_RECT = (1000, 692, 200, 46)   # ... delete the picked recording: a second tap within REC_SURE_S does it
REC_COL = (120, 22, 16)             # the record key at rest: dark red
VIEW_DARK = (19, 18, 15)       # the drive view's floor where the ToF does not look
VIEW_FLOOR = (36, 34, 28)      # ... and inside its field of view
SEEN = (24, 62, 38)            # floor the ToF has seen (drive view), open space (plan): dark green
SEEN_EDGE = (40, 96, 58)
OPEN = (17, 42, 27)            # the plan: a column with no return at all, so probably open
HOLE = (86, 18, 14)            # a drop: the floor is missing


def mix(a: tuple, b: tuple, k: float) -> tuple:
    """Colour a on its way to colour b: k = 0 is a, 1 is b."""
    k = min(1.0, max(0.0, k))
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))
