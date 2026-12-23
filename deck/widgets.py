"""Rover Deck: what every page is drawn with. Text, caution tape, panels, keys, lamps, meters, dials, the heading tape
and the header. A mix-in of rover_deck.App."""
import math
import time

from theme import (AMBER, BAD, BLK, BOOST_RECT, CHIP, CHROME, CHROME_DK, DATA_RECT, FAINT, GOOD, INK, MUTED, OD_COL,
                   PANEL, W, YEL, YEL_DIM)
from wifi_signal import WEAK_DBM, bars

WEAK_INK = (150, 22, 14)     # a weak signal, written on the yellow header
BAR_OFF = (196, 156, 18)     # an unlit signal bar on the header

GLYPHS_MAX = 600             # rendered pieces of text kept per generation (text())


class Widgets:
    def font(self, size: int):
        """Condensed bold where the system has one, scaled so its capitals match pygame's own font at `size`."""
        if size not in self.fonts:
            Font = self.pg.font.Font
            if self.face and self.face_k is None:
                cap = lambda f: f.metrics("H")[0][3]
                self.face_k = cap(Font(None, 100)) / max(1, cap(Font(self.face, 100)))
            self.fonts[size] = Font(self.face, max(8, round(size * self.face_k))) if self.face else Font(None, size)
        return self.fonts[size]

    def text(self, s: str, size: int, color, x: int, y: int, anchor: str = "topleft"):
        """Words on the screen. Rendering them is the dearest thing a frame does, and most are the same every frame,
        so each (words, size, colour) is rendered once and kept. Two generations: one in use this while, one from
        before; a full one retires the older, so labels stay and numbers that have moved on are forgotten."""
        key = (s, size, tuple(color))
        new, old = self.glyphs
        img = new.get(key)
        if img is None:
            img = old.get(key)
            if img is None:
                img = self.font(size).render(s, True, color)
            if len(new) >= GLYPHS_MAX:
                self.glyphs = new, old = ({}, new)
            new[key] = img
        r = img.get_rect(**{anchor: (x, y)})
        self.screen.blit(img, r)
        return r

    def paint_once(self, key, rect, paint) -> None:
        """A piece of the screen that never changes (a panel, the header band, a dial face): paint() draws it the
        first time, what it left inside rect is kept, and from then on it is copied. key names it, with everything
        it depends on. It must be painted before anything that moves over it. Painted afresh every time when the
        target is not the real screen, and when text() has been swapped (the tests listen to what is drawn)."""
        s = self.screen
        if s is not self.canvas or "text" in self.__dict__:
            paint()
            return
        kept = self.stills.get(key)
        if kept is None:
            paint()
            area = self.pg.Rect(rect).clip(s.get_rect())
            self.stills[key] = (s.subsurface(area).copy(), area.topleft)
        else:
            s.blit(*kept)

    def hazard(self, x: int, y: int, w: int, h: int, stripe: int = 22) -> None:
        """Yellow and black caution tape, stripes at 45 degrees. Each size is drawn once and kept."""
        key = (w, h, stripe)
        tape = self.tape.get(key)
        if tape is None:
            pg = self.pg
            tape = pg.Surface((w, h))
            tape.fill(YEL)
            for i in range(-h, w + h, stripe * 2):
                pg.draw.polygon(tape, BLK, [(i, h), (i + stripe, h), (i + stripe + h, 0), (i + h, 0)])
            self.tape[key] = tape
        self.screen.blit(tape, (x, y))

    def bolt(self, bx: int, by: int) -> None:
        pg, s = self.pg, self.screen
        pg.draw.circle(s, (60, 57, 50), (bx + 1, by + 2), 8)          # shadow
        pg.draw.circle(s, CHROME_DK, (bx, by), 8)
        pg.draw.circle(s, CHROME, (bx - 1, by - 1), 6)
        pg.draw.line(s, (70, 68, 62), (bx - 4, by + 3), (bx + 3, by - 4), 2)

    def key(self, rect, fill) -> None:
        """A chunky key: a darker base under a face with a lit top edge."""
        pg, s = self.pg, self.screen
        x, y, w, h = rect
        pg.draw.rect(s, tuple(int(c * 0.5) for c in fill), (x, y + 5, w, h), border_radius=8)
        pg.draw.rect(s, fill, (x, y, w, h), border_radius=8)
        pg.draw.line(s, tuple(min(255, c + 45) for c in fill), (x + 8, y + 3), (x + w - 9, y + 3), 2)

    def panel(self, x, y, w, h, title: str = "") -> None:
        """A yellow panel with its title bar, caution cap and bolts, on the page's bare background."""
        self.paint_once(("panel", x, y, w, h, title), (x, y, w + 4, h + 6), lambda: self.paint_panel(x, y, w, h, title))

    def paint_panel(self, x, y, w, h, title: str = "") -> None:
        pg, s = self.pg, self.screen
        pg.draw.rect(s, (0, 0, 0), (x + 4, y + 6, w, h), border_radius=16)           # drop shadow
        pg.draw.rect(s, YEL, (x, y, w, h), border_radius=16)
        body = (x + 8, y + 48, w - 16, h - 56)
        pg.draw.rect(s, PANEL, body, border_radius=10)
        pg.draw.rect(s, YEL_DIM, body, 2, border_radius=10)
        r = self.text(title, 34, BLK, x + 36, y + 25, "midleft") if title else None
        cx0 = max(x + w - 130, r.right + 14 if r else 0)                             # caution cap, after the title
        if x + w - 34 - cx0 >= 24:
            cap = (cx0, y + 11, x + w - 34 - cx0, 26)
            self.hazard(cap[0], cap[1], cap[2], cap[3], 10)
            pg.draw.rect(s, BLK, cap, 2)
        for bx, by in ((x + 18, y + 24), (x + w - 18, y + 24), (x + 26, y + h - 24), (x + w - 26, y + h - 24)):
            self.bolt(bx, by)

    def bee(self, cx: int, cy: int) -> None:
        """A small cartoon bee for the header: our own drawing, not any maker's badge."""
        pg, s = self.pg, self.screen
        wings = pg.Surface((56, 40), pg.SRCALPHA)
        for r in ((2, 2, 26, 34), (24, 8, 26, 28)):
            pg.draw.ellipse(wings, (255, 255, 255, 190), r)
            pg.draw.ellipse(wings, BLK, r, 2)
        s.blit(wings, (cx - 28, cy - 42))
        body = pg.Rect(0, 0, 66, 40)
        body.center = (cx, cy)
        pg.draw.polygon(s, BLK, [(cx - 30, cy - 6), (cx - 46, cy), (cx - 30, cy + 6)])   # sting
        pg.draw.ellipse(s, YEL, body)
        s.set_clip(body)
        for dx in (-12, 6):
            pg.draw.rect(s, BLK, (cx + dx, cy - 20, 11, 40))
        s.set_clip(None)
        pg.draw.ellipse(s, BLK, body, 3)
        pg.draw.circle(s, BLK, (cx + 36, cy - 4), 14)                                     # head
        pg.draw.circle(s, INK, (cx + 41, cy - 8), 4)
        for tip in ((cx + 50, cy - 34), (cx + 60, cy - 28)):                              # feelers
            pg.draw.line(s, BLK, (cx + 38, cy - 16), tip, 3)
            pg.draw.circle(s, BLK, tip, 4)

    def paint_header_band(self) -> None:
        pg, s = self.pg, self.screen
        pg.draw.rect(s, YEL, (0, 0, W, 92))
        # the bumblebee band: one wide and one narrow black stripe, as round the tail of a 1969 muscle car
        pg.draw.rect(s, BLK, (600, 0, 66, 92))
        pg.draw.rect(s, BLK, (682, 0, 22, 92))
        self.hazard(0, 92, W, 12, 12)
        r = self.text("SUPER BEE", 72, BLK, 34, 48, "midleft")   # the rover's nickname; the app is still Rover Deck
        self.bee_at = ((r.right if r else 296) + 70, 50)
        self.bee(*self.bee_at)

    def draw_header(self) -> None:
        self.paint_once("header", (0, 0, W, 104), self.paint_header_band)
        if not self.cfg.get("engine_fx", True):              # the sound tapped off: say so under the bee
            self.text("SOUND OFF", 26, BLK, self.bee_at[0] + 8, 70, "midtop")
        self.key(BOOST_RECT, OD_COL if self.boost else BLK)  # BOOST: lit orange while on
        bx, by, bw, bh = BOOST_RECT
        self.text("BOOST", 34, BLK if self.boost else YEL, bx + bw // 2, by + bh // 2, "center")
        self.key(DATA_RECT, BLK)                             # DATA page button (Y does the same)
        x, y, w, h = DATA_RECT
        label = {"main": "DATA", "data": "SCOPE", "scope": "REC"}.get(self.mode, "DASH")   # where a press goes next
        self.text(label, 34, YEL, x + w // 2, y + h // 2, "center")
        link = self.link
        if link.ok:
            label, col, lit = "LINK OK", GOOD, True
        elif not link.ever_ok and not link.err:
            label, col, lit = "CONNECTING", AMBER, int(time.monotonic() * 2) % 2 == 0     # blinks while it tries
        else:
            label, col, lit = "NO LINK", BAD, True
        # lamp on the right, lined up with the panels' right edge; label to its left; the address only when it fails
        self.lamp(W - 62, 46, col, lit)
        if link.ok:
            name, dbm = self.weakest_signal()
            if dbm is None:               # no Wi-Fi reading (a USB link, or none yet): the label alone
                self.text(label, 34, BLK, W - 98, 46, "midright")
                return
            self.text(label, 34, BLK, W - 98, 33, "midright")
            ink = WEAK_INK if dbm < WEAK_DBM else BLK
            r = self.text(f"{name} {dbm:.0f} dBm", 26, ink, W - 98, 66, "midright")   # the weaker of the two hops
            self.signal_bars((r.left if r else W - 240) - 36, 55, bars(dbm), ink)
            return
        self.text(label, 34, BLK, W - 98, 33, "midright")
        host = "demo" if self.demo else (f"USB {self.cfg['serial_port']}" if self.cfg.get("serial_port") else self.cfg["host"])
        self.text(host, 26, BLK, W - 98, 66, "midright")

    def signal_bars(self, x: int, y: int, n: int, col, h: int = 20) -> None:
        """Four rising bars, the first n lit: a Wi-Fi level at a glance (wifi_signal.bars)."""
        for i in range(4):
            bh = 5 + i * (h - 5) // 3
            self.pg.draw.rect(self.screen, col if i < n else BAR_OFF, (x + i * 7, y + h - bh, 5, bh))

    def lamp(self, cx: int, cy: int, col, lit: bool = True, r: int = 15) -> None:
        """A dash indicator light in a chrome bezel; it glows when lit. It stands on the header band."""
        self.paint_once(("lamp", cx, cy, tuple(col), lit, r), (cx - 2 * r, cy - 2 * r, 4 * r, 4 * r),
                   lambda: self.paint_lamp(cx, cy, col, lit, r))

    def paint_lamp(self, cx: int, cy: int, col, lit: bool, r: int) -> None:
        pg, s = self.pg, self.screen
        if lit:
            glow = pg.Surface((4 * r, 4 * r), pg.SRCALPHA)
            for i in range(6):
                pg.draw.circle(glow, col + (22,), (2 * r, 2 * r), 2 * r - i * r // 6)
            s.blit(glow, (cx - 2 * r, cy - 2 * r))
        pg.draw.circle(s, BLK, (cx + 1, cy + 3), r + 7)
        pg.draw.circle(s, CHROME_DK, (cx, cy), r + 6)
        pg.draw.circle(s, CHROME, (cx, cy), r + 4)
        pg.draw.circle(s, BLK, (cx, cy), r + 1)
        pg.draw.circle(s, col if lit else tuple(c // 4 for c in col), (cx, cy), r)
        if lit:
            pg.draw.circle(s, tuple(min(255, c + 90) for c in col), (cx, cy), r // 2)
        pg.draw.circle(s, (255, 255, 255), (cx - r // 3, cy - r // 3), max(2, r // 4))   # glass glint

    def segments(self, x: int, y: int, w: int, h: int, n: int, frac: float, col, vertical: bool = False) -> None:
        """A segmented meter: n cells, the first frac of them lit (from the bottom when vertical)."""
        gap = 4
        lit = round(max(0.0, min(1.0, frac)) * n)
        for i in range(n):
            if vertical:
                sh = (h - gap * (n - 1)) / n
                r = (x, round(y + h - (i + 1) * sh - i * gap), w, round(sh))
            else:
                sw = (w - gap * (n - 1)) / n
                r = (round(x + i * (sw + gap)), y, round(sw), h)
            self.pg.draw.rect(self.screen, col if i < lit else CHIP, r, border_radius=3)

    def draw_compass(self, x: int, y: int, w: int, h: int, heading) -> None:
        """Heading tape: the card slides under a fixed pointer, like an aircraft's heading indicator."""
        pg, s = self.pg, self.screen
        box = pg.Rect(x, y, w, h)
        pg.draw.rect(s, BLK, box, border_radius=8)
        cx = box.centerx
        if heading is None:
            self.text("NO DATA YET", 30, FAINT, cx, box.centery, "center")
            return
        k = 2.0                                        # px per degree: the tape shows about +-80 degrees
        s.set_clip(box.inflate(-6, -6))
        base = int(heading // 10) * 10
        for deg in range(base - 90, base + 100, 10):
            px = cx + (deg - heading) * k
            d = deg % 360
            major = d % 30 == 0
            pg.draw.line(s, INK if major else MUTED, (px, y + 6), (px, y + (20 if major else 13)), 2)
            if major:
                lab = {0: "N", 90: "E", 180: "S", 270: "W"}.get(d, str(d))
                self.text(lab, 30 if lab.isalpha() else 24, YEL if lab.isalpha() else INK, px, y + 24, "midtop")
        s.set_clip(None)
        pg.draw.polygon(s, YEL, [(cx, y + h - 22), (cx - 9, y + h - 6), (cx + 9, y + h - 6)])   # fixed pointer
        pg.draw.line(s, YEL, (cx, y + 4), (cx, y + 22), 3)

    def dial(self, cx: int, cy: int, r: int, dx: float, dy: float) -> None:
        """Stick gauge in a chrome bezel, like an old dash dial."""
        pg, s = self.pg, self.screen
        self.paint_once(("dial", cx, cy, r), (cx - r - 12, cy - r - 12, 2 * r + 28, 2 * r + 30), lambda: self.paint_dial(cx, cy, r))
        dot = (int(cx + dx * (r - 22)), int(cy + dy * (r - 22)))
        pg.draw.circle(s, YEL, dot, 18)
        pg.draw.circle(s, BLK, dot, 18, 3)

    def paint_dial(self, cx: int, cy: int, r: int) -> None:
        pg, s = self.pg, self.screen
        pg.draw.circle(s, (0, 0, 0), (cx + 3, cy + 5), r + 11)
        pg.draw.circle(s, CHROME_DK, (cx, cy), r + 11)
        pg.draw.circle(s, CHROME, (cx, cy), r + 8)
        pg.draw.arc(s, (250, 250, 245), (cx - r - 8, cy - r - 8, 2 * r + 16, 2 * r + 16), math.radians(95), math.radians(175), 4)
        pg.draw.circle(s, CHROME_DK, (cx, cy), r + 2)
        pg.draw.circle(s, BLK, (cx, cy), r)
        for i in range(24):
            t = math.radians(i * 15)
            r0 = r - (12 if i % 6 == 0 else 6)
            pg.draw.line(s, MUTED if i % 6 == 0 else FAINT, (cx + r0 * math.cos(t), cy + r0 * math.sin(t)),
                         (cx + (r - 2) * math.cos(t), cy + (r - 2) * math.sin(t)), 2)
        pg.draw.line(s, CHIP, (cx - r + 14, cy), (cx + r - 14, cy), 2)
        pg.draw.line(s, CHIP, (cx, cy - r + 14), (cx, cy + r - 14), 2)

    # ---- DATA page (Y or the header's DATA button; driving carries on underneath)
    def status_chip(self) -> None:
        """The drive status and speed in the page's title bar (the DATA and SCOPE pages hide the DRIVE panel)."""
        col = {"DRIVING": GOOD, "OVERDRIVE": OD_COL, "NO LINK": BAD, "NO CONTROLLER": BAD}.get(
            self.status, GOOD if self.status.startswith("TRACK") else YEL)
        msg = f"{self.status}   {self.drive[0]:+.2f} m/s"
        tw = self.font(30).size(msg)[0]
        chip = self.pg.Rect(1096 - tw - 28, 115, tw + 28, 40)
        self.pg.draw.rect(self.screen, BLK, chip, border_radius=8)
        self.text(msg, 30, col, chip.centerx, chip.centery, "center")

    # ---- SCOPE page: the rover's perception (Y twice, or the header button; driving carries on underneath)
    def card(self, x: int, y: int, w: int, h: int, title: str, right: str = "", col=MUTED) -> None:
        self.pg.draw.rect(self.screen, BLK, (x, y, w, h), border_radius=8)
        self.text(title, 30, YEL, x + 10, y + 4)
        if right:
            self.text(right, 26, col, x + w - 10, y + 6, "topright")
