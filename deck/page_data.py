"""Rover Deck: the DATA page (Y, or the header button). A card per sensor group: the last 2 s above, the last 10 min
below (the Wi-Fi signal card, whose readings come seconds apart, shows the last minute above). Driving carries on
underneath. A mix-in of rover_deck.App."""
import time

from sensor_log import (FLOOR0, FRESH_S, GROUPS, LONG_S, SHORT_S, SLOW_CHANNELS, SLOW_FRESH_S, SLOW_GROUPS, SLOW_S, UNSIGNED,
                        WRAPS, fit_range, runs)
from theme import BLK, CHIP, FAINT, MUTED, YEL

COLS = 5                      # cards across; GROUPS fills two rows of them
CARD_W, CARD_H = 228, 284
CARD_DX, CARD_DY = 234, 294
CARD_X0, CARD_Y0 = 56, 166


class DataPage:
    def draw_data(self) -> None:
        """A card per sensor group: the last 2 s above, the last 10 min below. Every field the rover reports, and
        the link itself: both ends' Wi-Fi signal and how long each command takes."""
        self.panel(40, 110, 1200, 650, "DATA")
        self.status_chip()
        now = time.monotonic()
        for i, g in enumerate(GROUPS):
            self.draw_card(g, CARD_X0 + (i % COLS) * CARD_DX, CARD_Y0 + (i // COLS) * CARD_DY, CARD_W, CARD_H, now)

    def draw_card(self, g, x: int, y: int, w: int, h: int, now: float) -> None:
        key, title, unit, nd, min_span, chans = g
        pg, s = self.pg, self.screen
        pg.draw.rect(s, BLK, (x, y, w, h), border_radius=8)
        self.text(title, 30, YEL, x + 10, y + 4)
        self.text(unit, 26, MUTED, x + w - 10, y + 6, "topright")
        lx, signed = x + 10, key not in UNSIGNED
        for ch, label, col in chans:                   # the latest reading of each channel, in its line's colour
            last = self.link.log.last(ch)
            fresh = SLOW_FRESH_S if ch in SLOW_CHANNELS else FRESH_S
            val = (f"{last[1]:+.{nd}f}" if signed else f"{last[1]:.{nd}f}") if last and now - last[0] < fresh else "--"
            lx = self.text(f"{label} {val}".strip(), 26, col, lx, y + 36).right + 12
        self.draw_series(g, x + 6, y + 64, w - 12, 100, now, long=False)
        stamp, surf = self.long_cache.get(key, (None, None))
        if stamp != int(now) or surf is None:          # the 10 min graph moves 1 px per 4 s: redraw it once a second
            surf = pg.Surface((w - 12, 104))
            self.screen = surf
            try:
                self.draw_series(g, 0, 0, w - 12, 104, now, long=True)
            finally:
                self.screen = s
            self.long_cache[key] = (int(now), surf)
        s.blit(surf, (x + 6, y + 172))

    def draw_series(self, g, x: int, y: int, w: int, h: int, now: float, long: bool) -> None:
        """One graph: every channel of the group on a shared scale that fits the readings in view."""
        key, _, _, nd, min_span, chans = g
        pg, s = self.pg, self.screen
        slow = key in SLOW_GROUPS and not long         # readings seconds apart: a minute of one-second averages
        span = LONG_S if long else SLOW_S if slow else SHORT_S
        binned = long or slow
        pg.draw.rect(s, BLK, (x, y, w, h))
        pg.draw.rect(s, (28, 27, 23), (x, y, w, h), border_radius=6)
        log, series = self.link.log, {}
        for ch, _, _ in chans:
            pts = log.history(ch, now, span) if binned else log.recent(ch, now)
            if not long and pts and pts[-1][1] is not None and now - pts[-1][0] < (SLOW_FRESH_S if slow else 1.5):
                pts.append((now, pts[-1][1]))          # hold the last reading up to now (volts come twice a second)
            series[ch] = pts
        vals = [v for pts in series.values() for t, v in pts if v is not None and now - t <= span]
        px0, px1, py0, py1 = x + 54, x + w - 4, y + 6, y + h - 6
        label = "10 min" if long else "60 s" if slow else "2 s"
        if not vals:
            self.text("NO DATA YET", 26, FAINT, x + w // 2, y + h // 2, "center")
            return
        if long:
            lo, hi = fit_range(vals, min_span)
        else:
            lo, hi = self.data_views[key] = fit_range(vals, min_span, self.data_views.get(key))
        if key in FLOOR0 and lo < 0.0:                 # a time cannot be negative: the scale starts at zero
            lo, hi = 0.0, hi - lo

        def at(t, v):
            return (px1 - (now - t) / span * (px1 - px0), py1 - (v - lo) / (hi - lo) * (py1 - py0))

        for frac in (0.0, 0.5, 1.0):
            gy = py1 - frac * (py1 - py0)
            pg.draw.line(s, CHIP, (px0, gy), (px1, gy), 1)
        s.set_clip(pg.Rect(px0, y + 2, px1 - px0, h - 4))
        for ch, _, col in chans:
            for run in runs(series[ch], wrap=ch in WRAPS, gap=0.0 if binned else 1.5):
                pts = [at(t, v) for t, v in run]
                if len(pts) > 1:
                    pg.draw.lines(s, col, False, pts, 2)
                else:
                    pg.draw.circle(s, col, pts[0], 2)
        s.set_clip(None)
        self.text(f"{hi:.{nd}f}", 22, MUTED, x + 4, py0 - 2)
        self.text(f"{lo:.{nd}f}", 22, MUTED, x + 4, py1 - 20)
        self.text(label, 22, FAINT, x + 4, (py0 + py1) // 2, "midleft")   # in the gutter, clear of the lines
