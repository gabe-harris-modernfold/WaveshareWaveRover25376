"""Rover Deck: the SCOPE page, the rover's perception (Y twice, or the header button): a top-down plan, the ToF drive
view, the thermal camera, the light spectrum and the contact verdict. Driving carries on underneath. A mix-in of
rover_deck.App; it also holds what the page works out from the sensors each frame (the tracker's report, the ToF's
mounting from deck.json), which the tracking spin uses too."""
import math
import time

import perception as pc
import track_spin as ts
from theme import (AMBER, BAD, BIG_RECT, BLK, CHIP, CHROME_DK, CONTACT_RECT, FAINT, GOOD, HOLE, INK, MUTED, OD_COL, OPEN,
                   SEEN, SEEN_EDGE, TOF_RECT, VIEW_DARK, VIEW_FLOOR, YEL, YEL_DIM, mix)
try:
    import heat_flow  # the thermal card's in-between frames; needs numpy
except ImportError:
    heat_flow = None



class ScopePage:
    def tof_rows(self) -> tuple:
        """The ToF rows the scope looks at: deck.json "tof_rows": [first, end], so rows that see the floor can go."""
        r = self.cfg.get("tof_rows")
        if isinstance(r, list) and len(r) == 2 and all(isinstance(v, int) for v in r) and 0 <= r[0] < r[1] <= 8:
            return (r[0], r[1])
        return (0, 8)

    def draw_scope(self) -> None:
        """What the rover perceives. In the middle, what is ahead from above and to scale (the plan), under a heading
        tape. Round it: the thermal camera, the ToF drive view, the light spectrum and the contact verdict. A tap on
        the ToF card opens it out over the whole page, with the plan beside it."""
        pg = self.pg
        now = time.monotonic()
        sn = self.link.senses
        tof, amg, spec, rad = (sn.get(k, now) for k in pc.KEYS)
        t = pc.orient(amg.get("t"), str(self.cfg.get("amg_flip", pc.AMG_FLIP))) if amg else None
        d = pc.orient(tof.get("d"), str(self.cfg.get("tof_flip", pc.TOF_FLIP))) if tof else None
        gz = self.link.gz if (self.link.gz is not None and now - self.link.gz_at < 1.0) else 0.0
        self.tof_steady.push(sn.last.get("tof", (None,))[0], d, now, self.tof_height(), self.tof_own(),
                             turning=abs(gz) > pc.TOF_TURN_DPS, pitch=self.tof_pitch(), sure=self.tof_sure())
        calm = self.tof_steady.view(now)                      # the frame steadied and eased: what the views draw
        zones = calm.zones if calm else None
        fix = self.track(d, t, rad, now)
        glide = self.heat_glide(t, now)
        heat, blob = None, fix["blob"]                        # the warm blob the tracker picked (not just the warmest)
        if blob:
            b = fix["bearing"] if (fix["thermal"] and fix["bearing"] is not None) else pc.bearing_of(blob["col"], pc.AMG_FOV)
            heat = {"col": blob["col"], "row": blob["row"], "c": blob["c"], "delta": blob["rise"], "bearing": b}
            if glide and glide.hot and abs(glide.col - blob["col"]) <= 1.5:   # the bearing line glides with the card
                heat.update(c=glide.peak, bearing=b + pc.bearing_of(glide.col, pc.AMG_FOV) - pc.bearing_of(blob["col"], pc.AMG_FOV))
        any_data = any((tof, amg, spec, rad))
        hdg, hdg_text = self.heading(now)
        if self.tof_big:
            self.draw_tof_big(calm, fix, heat, rad, any_data, now, hdg_text or "NO COMPASS")
            return
        self.panel(40, 110, 1200, 650, "PERCEPTION")
        self.status_chip()
        self.draw_thermal(60, 166, 276, 290, t, pc.hot_spot(t), glide, now)
        self.draw_depth(*TOF_RECT, calm, now)
        self.draw_light(944, 166, 276, 290, spec, now)
        self.draw_contact(*CONTACT_RECT, fix, rad, heat, zones, t, now)
        if hdg is None:
            pg.draw.rect(self.screen, BLK, (346, 166, 588, 76), border_radius=8)
            self.text("NO COMPASS", 30, FAINT, 640, 204, "center")
        else:
            self.draw_compass(346, 166, 588, 76, hdg)
        self.draw_plan(pg.Rect(346, 250, 588, 494), calm, fix, heat, rad, any_data, now, hdg_text)

    def glide(self, key: str, value, now: float, tau: float = 0.25):
        """A drawn number on its way to the one just read, so it slides instead of jumping (perception.ease). None
        forgets it: the next value starts where it is."""
        if value is None:
            self.glides.pop(key, None)
            return None
        shown, at = self.glides.get(key, (None, now))
        shown = pc.ease(shown, float(value), min(0.25, now - at), tau)
        self.glides[key] = (shown, now)
        return shown

    def appear(self, key: str, value, now: float, tau: float = 0.25) -> tuple:
        """glide() for a thing that comes and goes: (the number as drawn, 0..1 how much of it is there). It fades in
        when a value comes and out, where it last was, when the value goes; (None, 0.0) once it has gone."""
        shown, level, at = self.fades.get(key, (None, 0.0, now))
        dt = min(0.25, now - at)
        if value is None:
            level -= dt / pc.TOF_FADE_S
            if shown is None or level <= 0.0:
                self.fades.pop(key, None)
                return None, 0.0
        else:
            level, shown = min(1.0, level + dt / pc.TOF_FADE_S), pc.ease(shown, float(value), dt, tau)
        self.fades[key] = (shown, level, now)
        return shown, level

    def track(self, d, t, rad, now: float) -> dict:
        """The person tracker (person_track) fed with the newest readings, each used once (by its arrival time)."""
        sn = self.link.senses
        stamps = {}
        for k in ("tof", "amg", "rad"):
            hit = sn.last.get(k)
            if hit is not None:
                stamps[k] = hit[0]
        gz = self.link.gz if (self.link.gz is not None and now - self.link.gz_at < 1.0) else None
        if gz is not None:
            stamps["gz"] = self.link.gz_at                    # when that sample arrived: the tracker counts distinct ones
        return self.tracker.update(now, d=d, t=t, rad=rad, stamps=stamps, parked=self.still(), gz=gz,
                                   rows=self.tof_rows())

    def heading(self, now: float) -> tuple:
        """The compass heading if it is fresh, and the words for it: (degrees or None, "HDG 045° NE" or "")."""
        cp = self.link.compass
        if cp.heading is None or now - cp.at >= 2.0:
            return None, ""
        rose = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((cp.heading + 22.5) // 45) % 8]
        note = "" if cp.fits or self.cfg.get("mag_centre") else "  SPIN TO CAL"
        return cp.heading, f"HDG {cp.heading:03.0f}° {rose}{note}"

    def heat_glide(self, t, now: float):
        """The thermal picture for this 60 Hz frame (heat_flow.View): between readings, the last one blended and slid
        toward the newest. None without numpy or without a fresh frame."""
        if self.heat_flow is None:
            return None
        if t is None:
            self.heat_flow.reset()
            return None
        stamp = self.link.senses.last.get("amg", (None,))[0]
        self.heat_flow.push(stamp, t, 8, str(self.cfg.get("amg_flip", pc.AMG_FLIP)))
        return self.heat_flow.view(now)

    def draw_plan(self, area, calm, fix: dict, hot, rad, any_data: bool, now: float, foot: str = "") -> None:
        """What is ahead, from above and to scale, the rover at the bottom with its nose up. Green is open space out
        to each ToF column's nearest wall (a thick yellow bar); what lies behind a wall stays dark. The two white
        lines are the path the rover sweeps if it drives straight on, the red bar across them is where it ends, with
        the distance. Red patches are drops, dashes are things overhead. The radar's range is an arc across its beam
        (it has no bearing), the thermal hot spot a dashed bearing line. The view is 4 m, or 2 m once a wall is close.
        After a scan spin (hold A) the rover moves to the middle and the plan shows all round it, 4 m each way: what
        the spin saw in dimmer green and yellow, turning as the rover turns, with a bright green arc on the rim at each
        opening and how wide it is. The map goes once the rover has driven off the spot.
        calm is the ToF frame steadied and eased (perception.Steady): walls and the path's end slide to where they
        are read, and come and go by fading, so nothing flashes."""
        pg, s = self.pg, self.screen
        zones = calm.zones if calm else None
        walls = pc.tof_nearest(zones) or [None] * 8
        drawn = calm.walls if calm else [(None, 0.0)] * 8     # each column's wall as drawn: (metres, 0..1 there)
        self.plan_goal = pc.plan_range(min((z.x for z in walls if z), default=None), self.plan_goal)
        self.plan_m = self.glide("plan", self.plan_goal, now, 0.3)   # the zoom glides between the two
        pg.draw.rect(s, BLK, area, border_radius=8)
        inner = area.inflate(-8, -8)
        tail = 0.27                                           # metres kept behind the ToF, for the rover itself
        th = math.tan(math.radians(pc.TOF_FOV / 2))
        k = min(inner.h / (self.plan_m + tail), (inner.w / 2 - 4) / (self.plan_m * th))   # pixels per metre
        ox, oy = inner.centerx, inner.bottom - tail * k
        scan, reach = self.scan, pc.TOF_NONE_MM / 1000.0
        if scan:                                              # all round: the rover in the middle, 4 m each way
            k = (min(inner.w, inner.h) / 2 - 6) / reach
            ox, oy = inner.centerx, inner.centery
        top = (oy - inner.y) / k + 0.05                       # metres ahead at the top edge

        def at(x: float, y: float) -> tuple:
            return (ox + y * k, oy - x * k)

        def ray(b: float, r: float) -> tuple:
            """A point r metres out at bearing b (degrees right of the nose)."""
            return at(r * math.cos(math.radians(b)), r * math.sin(math.radians(b)))

        s.set_clip(inner)
        pg.draw.polygon(s, VIEW_FLOOR, [at(0, 0), at(top, -top * th), at(top, top * th)])   # the ToF's view: not known
        step = math.radians(pc.TOF_FOV / 8)
        ahead, what, said = (calm.ahead, calm.what, calm.said) if calm else (None, "", None)
        ways = []
        if scan:
            turn = self.scan_from - self.link.turned          # degrees the nose has turned clockwise since the scan began
            for i, r in enumerate(scan.bins):                 # what the spin saw: open space, and what ends it
                if r is not None:
                    b0, b1 = i * pc.SCAN_BIN - turn - 0.3, (i + 1) * pc.SCAN_BIN - turn + 0.3
                    pg.draw.polygon(s, OPEN, [at(0, 0), ray(b0, min(r, reach)), ray(b1, min(r, reach))])
                    if r < reach:
                        pg.draw.line(s, YEL_DIM, ray(b0, r), ray(b1, r), 4)
            ways = [] if self.scanning else scan.openings()
            for mid, span, across in ways:                    # the ways out: an arc on the rim, and how wide
                n = max(2, int(span / 5))
                pg.draw.lines(s, GOOD, False, [ray(mid - turn - span / 2 + span * j / n, reach * 0.985) for j in range(n + 1)], 7)
            for m in range(1, int(reach) + 1):
                pg.draw.circle(s, CHIP, (ox, oy), int(m * k), 1)
        if zones is not None:
            for c in range(8):                                # open space out to each column's nearest wall
                t0, t1 = math.tan(-4 * step + c * step), math.tan(-3 * step + c * step)
                xe = min(drawn[c][0], top)
                pg.draw.polygon(s, SEEN if any(zones[c::8]) else OPEN, [at(0, 0), at(xe, xe * t0), at(xe, xe * t1)])
        grid = 0.5 if (self.plan_goal <= pc.PLAN_NEAR_M and not scan) else 1.0
        for i in range(1, int(top / grid) + 1):               # a line across every half metre (every metre zoomed out)
            py = oy - i * grid * k
            if not scan:                                      # (all round: the rings are the scale)
                pg.draw.line(s, CHIP, (inner.x, py), (inner.right, py), 1)
            self.text(f"{i * grid:g} m", 22, FAINT, inner.x + 6, py - 2, "bottomleft")
        here = bool(rad and fix["radar"] and fix["mode"] == 0)   # presence mode: someone is in the beam, somewhere
        beam = tuple(int(c * (0.6 + 0.4 * math.sin(now * 4.0))) for c in OD_COL) if here else CHIP
        for side in (-1, 1):                                  # the radar's beam edges
            pg.draw.line(s, beam, at(0, 0), ray(side * pc.RAD_FOV / 2, top * 2), 3 if here else 1)
        for z, lv in (calm.drawn if calm else ()):
            if z.kind == "drop" and z.near < top:             # no floor where there should be some
                a, b, f = z.y0 / z.x, z.y1 / z.x, min(z.far, top)
                hole = [at(z.near, z.near * a), at(z.near, z.near * b), at(f, f * b), at(f, f * a)]
                pg.draw.polygon(s, mix(SEEN, HOLE, lv), hole)
                pg.draw.polygon(s, mix(SEEN, BAD, lv), hole, 2)
        over = pc.tof_nearest(zones, ("over",)) or [None] * 8
        thick = 8.0 / k
        for c in range(8):
            z, o = walls[c], over[c]
            if o and o.x < top and (z is None or o.x < z.x - 0.05):   # overhead, nearer than the wall: dashes
                for i in range(3):
                    y0, y1 = (o.y0 + (o.y1 - o.y0) * (i + f) / 3 for f in (0.15, 0.85))
                    pg.draw.line(s, MUTED, at(o.x, y0), at(o.x, y1), 3)
            wx, lv = drawn[c]
            if lv > 0.0 and wx < top:                         # the wall: a bar across its column, its face at wx
                y0, y1 = wx * math.tan(-4 * step + c * step), wx * math.tan(-3 * step + c * step)
                pg.draw.polygon(s, mix(SEEN, YEL, lv), [at(wx, y0), at(wx, y1), at(wx + thick, y1), at(wx + thick, y0)])
        hw = pc.PATH_HALF_M
        xe = top if ahead is None else min(ahead, top)
        for side in (-1, 1):                                  # the rover's own path
            pg.draw.line(s, INK, at(0, side * hw), at(xe, side * hw), 2)
        mark = None                                           # the contact, where both range and bearing are known
        both = fix["range"] is not None and fix["bearing"] is not None
        mr, mark_lv = self.appear("mark_m", fix["range"] if both else None, now)
        mb, _ = self.appear("mark_deg", fix["bearing"] if both else None, now)
        if mr is not None and mb is not None:                 # (it slides to a new place, and fades in and out)
            rim = (top - 0.05 - 30 / k) / max(0.3, math.cos(math.radians(mb)))
            mark = ray(mb, min(mr, rim))                      # past the top edge: held at the edge
        if ahead is not None and ahead < top:
            pg.draw.line(s, BAD, at(ahead, -hw), at(ahead, hw), 7)
            (lx, ly), side = at(ahead, hw), "midleft"
            lx += 12
            if mark and abs(mark[1] - ly) < 46:               # the contact is at the bar: keep clear of its label
                if mark[0] <= ox:
                    lx, side = min(at(ahead, -hw)[0] - 12, mark[0] - 34), "midright"
                else:
                    lx = max(lx, mark[0] + 34)
            words = "" if said is None else f"{said:.2f} m" + (" DROP" if what == "drop" else "")
            for dx, dy, col in ((1, 2, BLK), (0, 0, INK)):
                self.text(words, 34, col, lx + dx, ly + dy, side)

        rng = fix.get("radar_m", rad.get("range") if rad else None) if (fix["mode"] == 1 and fix["radar"]) else None
        rng, rng_lv = self.appear("radar", rng if isinstance(rng, (int, float)) else None, now)
        aim = hot.get("bearing", fix["bearing"]) if hot else None   # the hot spot's bearing
        if rng is not None and rng * math.cos(math.radians(pc.RAD_FOV / 2)) < top:   # range but no bearing: an arc
            pg.draw.lines(s, mix(VIEW_FLOOR, INK, rng_lv), False, [ray(b, rng) for b in range(-50, 51, 5)], 3)
        if hot:                                               # thermal: the hot spot's bearing, dashed
            heat, r0 = pc.heat_colour(0.78), 0.3
            rim = top / max(0.3, math.cos(math.radians(aim)))
            while r0 < rim:
                pg.draw.line(s, heat, ray(aim, r0), ray(aim, r0 + 9 / k), 3)
                r0 += 22 / k
        if mark is None and rng is not None and rng_lv >= 0.5:
            ly = max(inner.y + 30, oy - rng * k - 6)
            self.text(f"RADAR {rng:.1f} m", 26, INK, ox, ly, "midbottom")
        if mark:
            mx, my = int(mark[0]), int(mark[1])
            agree = fix.get("hold", fix["agree"])              # (a tracker holds the level, so the marks do not flicker)
            col = (FAINT, YEL, OD_COL, GOOD)[agree]
            for r in (16, 11):
                pg.draw.circle(s, BLK, (mx, my), max(1, round(r * mark_lv)))
            pg.draw.circle(s, INK, (mx, my), max(1, round(7 * mark_lv)))
            if agree >= 2 and both and mark_lv >= 0.5:        # two sensors agree: bracket it; three: locked on
                g = 20 + (0 if agree == 3 else int(3 * (1 + math.sin(now * 6.0))))
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    px, py = mx + sx * g, my + sy * g
                    pg.draw.lines(s, col, False, [(px - sx * 10, py), (px, py), (px, py - sy * 10)], 3)
            side = "midleft" if mx <= ox else "midright"
            lx = mx + (30 if mx <= ox else -30)
            for dx, dy, c2 in ((1, 2, BLK), (0, 0, INK)):
                if both and mark_lv >= 0.5:
                    self.text(f"{'~' if fix.get('range_src') == 'size' else ''}{fix['range']:.1f} m", 28, c2, lx + dx,
                              my - 10 + dy, side)
            if agree == 3 and both and mark_lv >= 0.5:
                self.text("LOCK", 24, GOOD, lx, my + 12, side)
        if hot:
            hx, hy = ray(aim, (top - 0.05 - 14 / k) / max(0.3, math.cos(math.radians(aim))))
            hx = min(max(hx, inner.x + 8), inner.right - 70)
            self.text(f"{pc.c_to_f(hot['c']):.0f}°F", 24, pc.heat_colour(0.85), hx + 8, hy, "midleft")

        for mid, span, across in ways:
            lx, ly = ray(mid - turn, reach * 0.84)
            lx, ly = min(max(lx, inner.x + 44), inner.right - 44), min(max(ly, inner.y + 44), inner.bottom - 60)
            for dx, dy, col in ((1, 2, BLK), (0, 0, GOOD)):
                self.text("OPEN" if across is None else f"{across:.1f} m", 26, col, lx + dx, ly + dy, "center")
        g = max(k, 110.0)                                     # the rover: to scale, but never too small to see
        for side in (-1, 1):                                  # four tyres, the body, its nose at the ToF
            for x0 in (-0.08, -0.18):
                pg.draw.rect(s, CHROME_DK, (ox + side * 0.074 * g - 0.011 * g, oy - x0 * g - 0.08 * g, 0.022 * g + 1,
                                            0.08 * g), border_radius=2)
        pg.draw.rect(s, YEL, (ox - 0.06 * g, oy, 0.12 * g + 1, 0.18 * g), border_radius=4)
        pg.draw.polygon(s, BLK, [(ox, oy + 0.02 * g), (ox - 0.035 * g, oy + 0.075 * g), (ox + 0.035 * g, oy + 0.075 * g)])
        s.set_clip(None)
        if foot:
            self.text(foot, 28, INK, inner.x + 8, inner.bottom - 4, "bottomleft")
        self.text("VIEW 4 m ALL ROUND" if scan else f"VIEW {self.plan_goal:g} m", 22, FAINT, inner.right - 8,
                  inner.bottom - 4, "bottomright")
        if self.scanning:
            self.text(f"SCANNING {min(360.0, scan.turned):.0f}°", 28, YEL, inner.right - 8, inner.bottom - 28, "bottomright")
        elif scan:
            words = "NO WAY OUT SEEN" if not ways else "OPEN ALL ROUND" if ways[0][2] is None else \
                f"{len(ways)} OPENING{'S' if len(ways) > 1 else ''}"
            self.text(f"SCAN: {words}", 24, GOOD if ways else MUTED, inner.right - 8, inner.bottom - 28, "bottomright")
        elif any_data:
            self.text("HOLD A: SCAN ALL ROUND", 22, FAINT, inner.right - 8, inner.bottom - 28, "bottomright")
        if not any_data:
            self.text("NO SENSOR DATA", 30, FAINT, ox, inner.centery, "center")
        elif rad and rad.get("mode") == 0:
            self.text("RADAR: PRESENCE MODE" + ("" if self.still() else ", STOP FOR RANGE"), 22, FAINT, inner.right - 8,
                      inner.bottom - 54, "bottomright")

    def draw_thermal(self, x: int, y: int, w: int, h: int, t, hot, glide, now: float) -> None:
        """The 8x8 thermal frame as a smooth picture, a crosshair on the warmest spot. Fahrenheit. glide: the frame
        in between readings (heat_glide), or None to draw the newest reading as it is."""
        pg, s = self.pg, self.screen
        n = 240
        ix, iy = x + (w - n) // 2, y + 40
        if t is None:
            self.card(x, y, w, h, "THERMAL")
            self.heat_view = None
            pg.draw.rect(s, (28, 27, 23), (ix, iy, n, n), border_radius=6)
            self.text(self.link.senses.why_not("amg", now), 26, FAINT, ix + n // 2, iy + n // 2, "center")
            return
        lo, hi = min(t), max(max(t), min(t) + 4.0)             # at least 4 C across, so an empty room stays dark
        if self.heat_view:
            plo, phi = self.heat_view
            lo, hi = min(plo + 0.15 * (lo - plo), lo), max(phi + 0.15 * (hi - phi), hi)
        self.heat_view = (lo, hi)
        self.card(x, y, w, h, "THERMAL", f"{pc.c_to_f(min(t)):.0f} to {pc.c_to_f(max(t)):.0f}°F")
        if glide is not None:                                  # in between readings: a new picture every frame
            px_rgb = heat_flow.rgb(glide.img, lo, hi)
            pic = pg.image.frombuffer(px_rgb.tobytes(), (px_rgb.shape[1], px_rgb.shape[0]), "RGB")
            s.blit(pg.transform.smoothscale(pic, (n, n)), (ix, iy))
            col, row, peak, warm = glide.col, glide.row, glide.peak, glide.hot
        else:
            stamp = self.link.senses.last.get("amg", (None,))[0]
            if self.heat_img[0] != stamp or self.heat_img[1] is None:
                small = pg.Surface((8, 8))
                for i, v in enumerate(t):
                    small.set_at((i % 8, i // 8), pc.heat_colour((v - lo) / (hi - lo)))
                self.heat_img = (stamp, pg.transform.smoothscale(small, (n, n)))
            s.blit(self.heat_img[1], (ix, iy))
            if hot:
                col, row, peak, warm = hot["col"], hot["row"], hot["c"], True
            else:
                i = t.index(max(t))
                col, row, peak, warm = i % 8, i // 8, t[i], False
        pg.draw.rect(s, YEL_DIM, (ix - 1, iy - 1, n + 2, n + 2), 2)
        self.cell_mark(ix, iy, n, col, row, f"{pc.c_to_f(peak):.0f}°F", INK if warm else MUTED)

    def cell_mark(self, ix: int, iy: int, n: int, col: float, row: float, label: str, mark, room: int = 70,
                  plate: bool = False) -> None:
        """A crosshair on one spot of an 8x8 picture (n pixels square at ix, iy; col and row 0..7, fractions allowed)
        and a label beside it, on the side with `room` pixels to spare. plate: the label stands on a black plate, for
        a picture that is white round the spot."""
        pg, s = self.pg, self.screen
        px, py = int(ix + (col + 0.5) / 8 * n), int(iy + (row + 0.5) / 8 * n)
        s.set_clip(pg.Rect(ix, iy, n, n))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pg.draw.line(s, BLK, (px + dx * 9, py + dy * 9), (px + dx * 24, py + dy * 24), 5)
            pg.draw.line(s, mark, (px + dx * 9, py + dy * 9), (px + dx * 24, py + dy * 24), 2)
        pg.draw.circle(s, mark, (px, py), 9, 2)
        s.set_clip(None)
        left = px > ix + n - room                              # the label goes where there is room
        lx, ly = (px - 14 if left else px + 14), (py + 30 if py < iy + 40 else py - 22)
        anchor = "midright" if left else "midleft"
        if plate:
            r = self.font(28).render(label, True, INK).get_rect(**{anchor: (lx, ly)})
            pg.draw.rect(s, BLK, r.inflate(12, 2), border_radius=4)
        for ox, oy, c2 in ((1, 2, BLK), (0, 0, INK)):
            self.text(label, 28, c2, lx + ox, ly + oy, anchor)

    def tof_height(self) -> float:
        """The ToF's height above the floor: deck.json "tof_height_m", else the default. It decides which returns are
        the floor."""
        v = self.cfg.get("tof_height_m")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 0.5 else pc.TOF_HEIGHT_M

    def tof_pitch(self) -> float:
        """How far above level the ToF looks: deck.json "tof_pitch_deg", else the default (0: level; 15 on the leaned
        hood). It decides which rows look at the floor."""
        v = self.cfg.get("tof_pitch_deg")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and -30.0 <= v <= 45.0 else pc.TOF_PITCH_DEG

    def tof_own(self) -> float:
        """ToF returns nearer than this are taken as the rover itself: deck.json "tof_self_m", else the default."""
        v = self.cfg.get("tof_self_m")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 0.5 else pc.TOF_SELF_M

    def tof_sure(self) -> float:
        """A ToF zone whose floor begins nearer than this and reads nothing is a drop: deck.json "tof_floor_sure_m",
        else the default. 0 switches that off (a floor too dark or shiny to read would show as a drop)."""
        v = self.cfg.get("tof_floor_sure_m")
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 2.0 else pc.TOF_FLOOR_SURE_M

    def draw_depth(self, x: int, y: int, w: int, h: int, calm, now: float) -> None:
        """The ToF card: the 8x8 frame as a smooth picture of distance, like the thermal card beside it but in greys:
        white is nearest, black is furthest, and black too where a zone read nothing or read the rover's own nose
        (perception.depth_shade; the scale is fixed, so a thing coming nearer gets brighter). It is drawn from the
        steadied frame, each zone's grey eased to it, so it does not flash. A crosshair marks the nearest thing in the way with its distance; the
        header says how far the rover's path is open. A tap opens the drive view out (draw_tof_big)."""
        pg, s = self.pg, self.screen
        n = 230
        ix, iy = x + (w - n) // 2, y + 40
        if calm is None:
            self.card(x, y, w, h, "ToF DEPTH")
            self.depth_px = None
            pg.draw.rect(s, (28, 27, 23), (ix, iy, n, n), border_radius=6)
            self.text(self.link.senses.why_not("tof", now), 26, FAINT, ix + n // 2, iy + n // 2, "center")
            return
        said, what = calm.said, calm.what
        if said is None:
            self.card(x, y, w, h, "ToF DEPTH", "OPEN", GOOD)
        else:
            self.card(x, y, w, h, "ToF DEPTH", f"{'DROP ' if what == 'drop' else ''}{said:.2f} m", BAD if what == "drop" else INK)
        goal = [pc.depth_shade(z.x * 1000.0) if z and z.kind != "self" else 0.0 for z in calm.zones]
        was, at = self.depth_px or (goal, now)
        px = [pc.ease(a, b, min(0.25, now - at), pc.TOF_FADE_S) for a, b in zip(was, goal)]
        self.depth_px = (px, now)
        key = tuple(int(v * 255) for v in px)
        if self.depth_img[0] != key:
            small = pg.Surface((8, 8))
            for i, v in enumerate(key):
                small.set_at((i % 8, i // 8), (v, v, v))
            self.depth_img = (key, pg.transform.smoothscale(small, (n, n)))
        s.blit(self.depth_img[1], (ix, iy))
        pg.draw.rect(s, YEL_DIM, (ix - 1, iy - 1, n + 2, n + 2), 2)
        walls = [i for i, z in enumerate(calm.zones) if z and z.kind == "wall"]
        if not walls:                                          # nothing in the way: nothing to mark
            self.glide("depth_col", None, now)
            self.glide("depth_row", None, now)
            return
        i = min(walls, key=lambda j: calm.zones[j].x)
        self.cell_mark(ix, iy, n, self.glide("depth_col", i % 8, now), self.glide("depth_row", i // 8, now),
                       f"{calm.zones[i].x:.2f} m", INK, room=100, plate=True)

    def draw_tof_big(self, calm, fix: dict, hot, rad, any_data: bool, now: float, foot: str) -> None:
        """The ToF card opened out between the two caution tapes: the drive view on the left, the plan on the right."""
        pg, s = self.pg, self.screen
        x, y, w, h = BIG_RECT
        pg.draw.rect(s, BLK, BIG_RECT, border_radius=12)
        r = self.text("ToF DEPTH", 34, YEL, x + 16, y + 6)
        self.text("TAP TO CLOSE", 24, FAINT, (r.right if r else x + 190) + 18, y + 16)
        self.status_chip()
        view = pg.Rect(x + 8, y + 52, 652, h - 60)
        if calm is None:
            self.text(self.link.senses.why_not("tof", now), 34, FAINT, view.centerx, view.centery, "center")
        else:
            self.drive_scene(view, calm, True)
        pg.draw.rect(s, CHIP, view, 1, border_radius=6)
        self.draw_plan(pg.Rect(view.right + 8, view.y, x + w - 16 - view.right, view.h), calm, fix, hot, rad, any_data,
                       now, foot)
        pg.draw.rect(s, YEL_DIM, BIG_RECT, 2, border_radius=12)

    def drive_scene(self, area, calm, big: bool) -> None:
        """The ToF's frame as the driver would see it from a seat raised just behind the rover, in perspective: the
        floor runs away to a horizon with a line across every half metre, and each zone's return stands on it where
        it is, as a block one zone wide. Near things are big and far things small; a little dimmer with distance, in
        one colour. Solid blocks are in the way. Hollow ones are overhead. Green floor has been seen, a red patch is a
        drop. The two white lines are the path the rover sweeps if it drives straight on; the red bar is where it
        ends, with the distance. Returns from the rover's own nose are left out.
        calm is the frame steadied and eased (perception.Steady): a block slides to where it is read, rises out of the
        floor when it comes and sinks back when it goes; floor and drops fade in and out."""
        pg, s = self.pg, self.screen
        ahead, what, said = calm.ahead, calm.what, calm.said
        f_px = area.h / 1.48                                  # focal length: the view runs 0.70 below centre, 0.78 above
        cx, cy = area.centerx, area.y + 0.78 * f_px
        th = math.tan(math.radians(pc.TOF_FOV / 2))
        far = pc.TOF_NONE_MM / 1000.0

        def at(x: float, y: float, z: float = 0.0) -> tuple:
            v = pc.drive_view((x, y, z))
            return (cx + v[0] * f_px, cy - v[1] * f_px) if v else (cx, area.bottom + 999.0)

        def face(col, pts: list, edge=None, width: int = 1) -> None:
            pg.draw.polygon(s, col, pts)
            if edge:
                pg.draw.polygon(s, edge, pts, width)

        s.set_clip(area)
        hy = cy - math.tan(math.radians(pc.VIEW_CAM[2])) * f_px   # the horizon
        pg.draw.rect(s, VIEW_DARK, (area.x, hy, area.w, area.bottom - hy))
        pg.draw.polygon(s, VIEW_FLOOR, [at(0, 0), at(far * 4, -far * 4 * th), at(far * 4, far * 4 * th)])
        pg.draw.line(s, CHIP, (area.x, hy), (area.right, hy), 1)
        last = None
        for i in range(1, 9):                                 # a line across the floor every half metre
            m, whole = i * 0.5, i % 2 == 0
            a, b = at(m, -m * th), at(m, m * th)
            pg.draw.line(s, YEL_DIM if whole else CHIP, a, b, 2 if (whole and big) else 1)
            if (whole or big) and (last is None or last - a[1] >= (24 if big else 15)):
                self.text(f"{m:g} m", 24 if big else 18, MUTED if whole else FAINT, a[0] - 6, a[1], "midright")
                last = a[1]
        drop_at = None
        for z, lv in calm.drawn:                              # the floor it has seen, and where there is none
            if z.kind not in ("floor", "drop"):
                continue
            a, b, n = z.y0 / z.x, z.y1 / z.x, z.near
            f = min(z.far, far) if (z.kind == "drop" or z.far < far) else min(far, max(z.x, n * 1.15))
            pts = [at(n, n * a), at(n, n * b), at(f, f * b), at(f, f * a)]
            if z.kind == "floor":
                face(mix(VIEW_FLOOR, SEEN, lv), pts, mix(VIEW_FLOOR, SEEN_EDGE, lv))
            else:
                face(mix(VIEW_FLOOR, HOLE, lv), pts, mix(VIEW_FLOOR, BAD, lv), 2)
                if lv >= 0.5 and (drop_at is None or n < drop_at[0]):
                    drop_at = (n, at((n + f) / 2, (n + f) / 2 * (a + b) / 2))
        hw = pc.PATH_HALF_M
        xe = far if ahead is None else ahead
        for side in (-1, 1):                                  # the rover's own path
            pg.draw.line(s, INK, at(0, side * hw), at(xe, side * hw), 3 if big else 2)
        blocks = [(z, lv) for z, lv in calm.drawn if z.kind in ("wall", "over")]
        for z, lv in sorted(blocks, key=lambda b: (-b[0].x, -b[0].z1)):
            lit = 0.32 + 0.68 * math.exp(-z.x / 1.3)          # furthest first; dimmer with distance
            if z.kind == "wall":                              # a wall stands on the floor (and rises out of it)
                top = z.z1 * lv
                pts = [at(z.x, z.y0), at(z.x, z.y1), at(z.x, z.y1, top), at(z.x, z.y0, top)]
                face(tuple(int(c * lit) for c in YEL), pts, BLK)
                pg.draw.line(s, INK, pts[0], pts[1], 3 if big else 2)   # where it meets the floor
            else:                                             # overhead hangs (and fades in)
                pts = [at(z.x, z.y0, z.z0), at(z.x, z.y1, z.z0), at(z.x, z.y1, z.z1), at(z.x, z.y0, z.z1)]
                face(tuple(int(c * lit * 0.22 * lv) for c in YEL), pts, tuple(int(c * lit * 0.75 * lv) for c in YEL))
        if ahead is not None:                                 # where the path ends
            a, b = at(ahead, -hw), at(ahead, hw)
            pg.draw.line(s, BAD, a, b, 8 if big else 5)
            for dx, dy, col in ((1, 2, BLK), (0, 0, INK)):
                self.text("" if said is None else f"{said:.2f} m", 44 if big else 26, col,
                          b[0] + (14 if big else 8) + dx, b[1] + dy, "midleft")
        if drop_at and big:
            self.text("DROP", 30, INK, drop_at[1][0], drop_at[1][1], "center")

        for x0, x1 in ((0.0, -0.08), (-0.10, -0.18)):         # the rover from behind: front tyres, rear tyres, body
            for side in (-1, 1):
                y0, y1 = side * 0.063, side * 0.085
                face((44, 43, 39), [at(x0, y0, 0.08), at(x0, y1, 0.08), at(x1, y1, 0.08), at(x1, y0, 0.08)], BLK)
                face((28, 27, 25), [at(x1, y0, 0.0), at(x1, y1, 0.0), at(x1, y1, 0.08), at(x1, y0, 0.08)], BLK)
        face(YEL_DIM, [at(-0.18, -0.06, 0.03), at(-0.18, 0.06, 0.03), at(-0.18, 0.06, 0.10), at(-0.18, -0.06, 0.10)], BLK)
        face(YEL, [at(-0.18, -0.06, 0.10), at(-0.18, 0.06, 0.10), at(0.0, 0.06, 0.10), at(0.0, -0.06, 0.10)], BLK)
        face(BLK, [at(-0.075, -0.06, 0.10), at(-0.075, 0.06, 0.10), at(-0.045, 0.06, 0.10), at(-0.045, -0.06, 0.10)])
        sx, sy = at(0.0, 0.0, self.tof_height())
        pg.draw.circle(s, INK, (int(sx), int(sy)), 5 if big else 3)
        s.set_clip(None)
        if not big:
            return
        if said is None:
            cap, val, col = "PATH", "OPEN", GOOD
        else:
            cap, val, col = ("DROP AHEAD", f"{said:.2f} m", BAD) if what == "drop" else ("AHEAD", f"{said:.2f} m", INK)
        self.text(cap, 28, MUTED, area.x + 16, area.bottom - 112)
        self.text(val, 84, col, area.x + 14, area.bottom - 92)
        key = ((YEL, BLK, "IN THE WAY"), (tuple(int(c * 0.22) for c in YEL), YEL_DIM, "OVERHEAD"),
               (SEEN, SEEN_EDGE, "FLOOR SEEN"), (HOLE, BAD, "DROP"))
        for i, (fill, edge, label) in enumerate(key):
            ky = area.bottom - 100 + i * 24
            pg.draw.rect(s, fill, (area.right - 150, ky, 22, 16))
            pg.draw.rect(s, edge, (area.right - 150, ky, 22, 16), 1)
            self.text(label, 20, MUTED, area.right - 122, ky + 8, "midleft")

    def draw_light(self, x: int, y: int, w: int, h: int, sp, now: float) -> None:
        """The AS7341 as a stacked histogram: the eight colour bands stacked in one column in their own colours, each
        as tall as its share of the light (415 nm at the bottom, 680 nm at the top), the shares listed beside it, and
        clear and near-infrared as two reference bars against full scale. A swatch shows the light's overall colour."""
        pg, s = self.pg, self.screen
        self.card(x, y, w, h, "LIGHT")
        if sp is None:
            self.text(self.link.senses.why_not("as", now), 26, FAINT, x + w // 2, y + h // 2 + 16, "center")
            return
        num = lambda k: sp.get(k) if isinstance(sp.get(k), (int, float)) else 0
        rgb = pc.spectrum_rgb(sp)
        if rgb:
            pg.draw.rect(s, rgb, (x + w - 78, y + 8, 66, 24), border_radius=6)
            pg.draw.rect(s, INK, (x + w - 78, y + 8, 66, 24), 2, border_radius=6)
        g = sp.get("g")
        gain = f"GAIN {0.5 * 2 ** g:g}x" if isinstance(g, int) else ""
        full = num("max") or 18000
        top = max(max(num(k) for k, _, _ in pc.CHANNELS), 1)
        if sp.get("sat"):
            self.text(f"{gain}   SATURATED", 24, BAD, x + 12, y + 42)
        else:
            self.text(f"{gain}   {100 * top / full:.0f}% OF FULL SCALE", 24, MUTED, x + 12, y + 42)
        tall, sy = 184, y + 72                                # the stack and its legend share these 184 px
        sx, sw = x + 14, 84
        pg.draw.rect(s, (28, 27, 23), (sx, sy, sw, tall), border_radius=4)
        shares = pc.spectrum_shares(sp)
        if shares is not None:                                # (a reading a second: the stack slides between them)
            shares = [self.glide(f"light{i}", v, now, 0.3) for i, v in enumerate(shares)]
        if shares is None:
            self.text("DARK", 26, FAINT, sx + sw // 2, sy + tall // 2, "center")
        else:
            edge = float(sy + tall)                           # stacked from the bottom: violet first, red on top
            for (key, label, col), share in zip(pc.CHANNELS[:8], shares):
                y1, edge = edge, edge - share * tall
                seg = pg.Rect(sx, round(edge), sw, max(1, round(y1) - round(edge)))
                pg.draw.rect(s, col, seg)
                pg.draw.line(s, tuple(min(255, c2 + 90) for c2 in col), (sx + 3, seg.y + 1), (sx + sw - 4, seg.y + 1), 1)
                pg.draw.line(s, BLK, (sx, seg.bottom - 1), (sx + sw - 1, seg.bottom - 1), 1)
            pg.draw.rect(s, YEL_DIM, (sx - 1, sy - 1, sw + 2, tall + 2), 2)
        lx, row = sx + sw + 12, tall / 8                      # legend, in the stack's order: 680 at the top
        for i, (key, label, col) in enumerate(reversed(pc.CHANNELS[:8])):
            yy = round(sy + (i + 0.5) * row)
            pg.draw.rect(s, col, (lx, yy - 7, 12, 14), border_radius=3)
            self.text(label, 22, MUTED, lx + 18, yy, "midleft")
            if shares is not None:
                self.text(f"{100 * shares[7 - i]:.0f}%", 22, INK, lx + 88, yy, "midright")
        for i, (key, label, col) in enumerate(pc.CHANNELS[8:]):   # clear and NIR: how bright, against full scale
            bx = x + w - 62 + i * 32
            pg.draw.rect(s, (28, 27, 23), (bx, sy, 18, tall), border_radius=3)
            bar = max(3, round(tall * self.glide(f"light-{key}", min(1.0, num(key) / full), now, 0.3)))
            pg.draw.rect(s, col, (bx, sy + tall - bar, 18, bar), border_radius=3)
            self.text(label, 20, FAINT, bx + 9, sy + tall + 6, "midtop")
        self.text("nm, SHARE OF COLOUR", 20, FAINT, sx, sy + tall + 6)

    def draw_contact(self, x: int, y: int, w: int, h: int, fix: dict, rad, hot, d, t, now: float) -> None:
        """What the sensors add up to: how many agree, the range, and each sensor's own word. The key in its top
        right corner is the tracking spin (a tap anywhere on the card: toggle_track): off, the seconds to its next
        burst, or what the burst is doing; the small line under the motion says what the last burst came to."""
        pg, s = self.pg, self.screen
        sn = self.link.senses
        n = fix.get("hold", fix["agree"])                     # the level is held HOLD_S, so it does not flicker
        col = (FAINT, YEL, OD_COL, GOOD)[n]
        self.card(x, y, w, h, "CONTACT")
        tsp = self.tspin
        due = tsp.due_in(now)
        word = "TRACK OFF" if not tsp.on else f"TRACK {math.ceil(due):.0f} s" if due is not None else \
            {ts.TURN: "TURNING", ts.LOOK: "LOOKING", ts.CREEP: "MOVING"}.get(tsp.phase, "TRACK ON")
        pg.draw.rect(s, GOOD if tsp.on else CHIP, (x + w - 136, y + 5, 128, 28), border_radius=6)
        self.text(word, 24, BLK if tsp.on else INK, x + w - 72, y + 19, "center")
        if tsp.on:
            pg.draw.rect(s, GOOD, (x, y, w, h), 2, border_radius=8)
        self.lamp(x + 32, y + 68, col if n else MUTED, n > 0, r=11)
        self.text(fix["level"], 40, col, x + 62, y + 69, "midleft")
        self.text(f"{fix['agree']} OF 3 AGREE", 22, col if n else MUTED, x + w - 12, y + 108, "midright")
        if fix["range"] is not None:
            approx = "~" if fix.get("range_src") == "size" else ""   # from the warm blob's width: rough
            self.text(f"{approx}{fix['range']:.1f} m", 64, INK, x + 14, y + 96)
            self.text(fix.get("range_src", "").upper(), 22, FAINT, x + w - 12, y + 130, "midright")
        elif fix.get("last_range") is not None and fix.get("seen_s") is not None:
            self.text(f"{fix['last_range']:.1f} m", 64, FAINT, x + 14, y + 96)
        else:
            self.text("-- m", 64, FAINT, x + 14, y + 96)
        people = fix.get("people", 0)
        self.text(fix["what"] + (f"  ({people} WARM)" if people > 1 else ""), 28, col, x + 14, y + 145)
        self.text(fix["motion"], 26, INK, x + 14, y + 170)
        said = tsp.note if tsp.on else tsp.why                # the tracking spin's word, else the tracker's own
        if said:
            self.text("TRACK: " + said, 20, GOOD if tsp.on else AMBER, x + 14, y + 191)
        elif fix.get("note"):
            self.text(fix["note"], 20, FAINT, x + 14, y + 191)
        if rad is None:
            radar = sn.why_not("rad", now)
        elif not fix.get("parked", True):
            radar = "PAUSED"
        elif rad.get("mode") == 1:
            radar = f"{fix['radar_m']:.2f} m" if (fix["radar"] and fix.get("radar_m") is not None) else "CLEAR"
        else:
            radar = "PRESENT" if fix["radar"] else "NOBODY"
        if t is None:
            thermal = sn.why_not("amg", now)
        else:
            thermal = f"{pc.c_to_f(hot['c']):.0f}°F  +{hot['delta'] * 1.8:.0f}" if hot else "NO HOT SPOT"
        if d is None:
            tof = sn.why_not("tof", now)
        else:
            tof = f"{fix['tof_m']:.2f} m" if fix["tof_m"] is not None else "CLEAR"
        for i, (label, val, on) in enumerate((("RADAR", radar, fix["radar"]), ("THERMAL", thermal, fix["thermal"]),
                                             ("ToF", tof, fix["tof"]))):
            yy = y + 216 + i * 24
            pg.draw.circle(s, BLK, (x + 22, yy), 9)
            pg.draw.circle(s, GOOD if on else CHIP, (x + 22, yy), 7)
            self.text(label, 24, MUTED, x + 40, yy, "midleft")
            self.text(val, 24, INK if on else MUTED, x + w - 12, yy, "midright")
