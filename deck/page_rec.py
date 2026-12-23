"""Rover Deck: the RECORDINGS page (Y three times, or the header button). The Deck records what the rover's thermal
camera and ToF show, keeps the recordings itself (recorder.py: nothing is stored on the rover and nothing is sent
anywhere), and plays them back here: the thermal picture beside the ToF depth picture, with what the rover was doing.

  RB, or a tap on RECORD      start and stop a recording. It carries on over every page (a red lamp in the header
                              shows it) and stops by itself after recorder.MAX_S.
  D-pad up and down, or a tap pick a row of the list: LIVE VIEW (what the sensors show now), or a recording
  A, or a tap on PLAY         play and pause the picked recording
  D-pad left and right        5 s back and on; a tap on the timeline jumps there
  a tap on DELETE, twice      delete the picked recording for good

Driving carries on underneath, as on the DATA and SCOPE pages, and nothing on this page can move the rover. On this
page the D-pad works the list, not the engine volume and the face. A mix-in of rover_deck.App."""
import time
from typing import Optional

import perception as pc
import recorder as rc
from theme import (BAD, BLK, CHIP, FAINT, GOOD, INK, MUTED, REC_BAR, REC_COL, REC_DEL_RECT, REC_LIST, REC_PLAY_RECT,
                   REC_RECT, REC_ROW_H, YEL, YEL_DIM)

REC_ROWS = REC_LIST[3] // REC_ROW_H     # rows of the list on the screen at once
REC_SURE_S = 3.0             # DELETE: the second tap has to come within this long of the first
REC_SKIP_S = 5.0             # D-pad left and right
PIC = 372                    # the two pictures, px square
THERMAL_CARD, DEPTH_CARD = (412, 166, 398, 424), (822, 166, 398, 424)
DECK_BOX = (412, 598, 808, 146)         # under the pictures: what is playing, the timeline, the keys


class RecPage:
    # ---- what the page does
    def rec_open(self) -> None:
        """The page comes up: look at the folder again."""
        self.store.refresh()

    def rec_rows(self) -> list:
        """The list as shown: None (LIVE VIEW) and then each recording, newest first."""
        return [None] + list(self.store.items)

    def rec_picked(self) -> Optional["rc.Info"]:
        """The recording picked in the list, or None on LIVE VIEW (and once the picked one has gone)."""
        if self.rec_path is None:
            return None
        return next((i for i in self.store.items if i.path == self.rec_path), None)

    def rec_clip(self) -> Optional["rc.Clip"]:
        """The picked recording, read back and ready to play; None while it is being read, and on LIVE VIEW."""
        clip = self.store.clip
        return clip if (clip is not None and self.rec_path is not None and clip.path == self.rec_path) else None

    def rec_toggle(self) -> None:
        """RECORD: start a recording, or stop the one running. Starting puts the page on LIVE VIEW."""
        now = time.monotonic()
        if self.rec.on:
            self.rec.stop(now)
            return
        host = "demo" if self.demo else (self.cfg.get("serial_port") or self.cfg.get("host", ""))
        self.rec.start(now, {"host": host, "tof_flip": str(self.cfg.get("tof_flip", pc.TOF_FLIP)),
                             "amg_flip": str(self.cfg.get("amg_flip", pc.AMG_FLIP))})
        self.rec_pick(0)

    def rec_pick(self, row: int) -> None:
        """Pick a row of the list. A recording is read back at once (by the store's thread) and waits at its start."""
        rows = self.rec_rows()
        row = max(0, min(len(rows) - 1, row))
        item = rows[row]
        path = item.path if item is not None else None
        if path != self.rec_path:
            self.rec_path, self.playing, self.play_pos, self.rec_del = path, False, 0.0, (None, 0.0)
            if item is not None and not item.live:
                self.store.read(path)
        self.rec_top = max(min(self.rec_top, row), row - REC_ROWS + 1)

    def rec_row(self) -> int:
        """Which row of the list is picked (0: LIVE VIEW)."""
        for n, item in enumerate(self.rec_rows()):
            if item is not None and item.path == self.rec_path:
                return n
        return 0

    def rec_step(self, d: int) -> None:
        self.rec_pick(self.rec_row() + d)

    def rec_play(self) -> None:
        """PLAY: play or pause the picked recording; from its end, play it again from the start."""
        clip = self.rec_clip()
        if clip is None:
            return
        if not self.playing and self.play_pos >= clip.dur - 0.05:
            self.play_pos = 0.0
        self.playing = not self.playing
        self.play_at = time.monotonic()

    def rec_seek(self, to: float) -> None:
        clip = self.rec_clip()
        if clip is not None:
            self.play_pos = max(0.0, min(clip.dur, to))

    def rec_delete(self) -> None:
        """DELETE: the first tap asks, a second within REC_SURE_S deletes the picked recording for good. Never the
        one being recorded."""
        item, now = self.rec_picked(), time.monotonic()
        if item is None or item.live:
            return
        path, at = self.rec_del
        if path != item.path or now - at > REC_SURE_S:
            self.rec_del = (item.path, now)
            return
        row = self.rec_row()
        self.store.delete(item.path)
        self.rec_del, self.rec_path, self.playing, self.play_pos = (None, 0.0), None, False, 0.0
        self.rec_after_delete = row              # the row that moves up into its place is picked once the list is back

    def rec_tick(self) -> None:
        """Once a frame, on every page: hand the recorder what has arrived, and move the playback on."""
        now = time.monotonic()
        link = self.link
        if self.rec.on:
            gz = link.gz if (link.gz is not None and now - link.gz_at < 1.0) else None
            hdg = link.compass.heading if (link.compass.heading is not None and now - link.compass.at < 2.0) else None
            bat = link.feedback.get("v") if link.ok else None
            self.rec.feed(now, link.senses.last, {
                "v": self.drive[0], "w": self.drive[1], "gz": None if gz is None else round(gz, 2),
                "hdg": None if hdg is None else round(hdg, 1),
                "bat": round(bat, 2) if isinstance(bat, (int, float)) else None})
        if self.rec_after_delete is not None and self.store.listed != self.rec_listed:
            row, self.rec_after_delete = self.rec_after_delete, None
            self.rec_pick(row)
        self.rec_listed = self.store.listed
        if self.rec_path is not None and self.rec_picked() is None and self.store.loading is None \
                and self.rec_after_delete is None and self.store.listed:
            self.rec_path, self.playing = None, False      # the picked recording is gone: back to LIVE VIEW
        clip = self.rec_clip()
        if self.playing and (clip is None or self.mode != "rec"):
            self.playing = False                 # another page: the playback waits where it is
        if self.playing:
            self.play_pos += max(0.0, min(0.25, now - self.play_at))
            if self.play_pos >= clip.dur:
                self.play_pos, self.playing = clip.dur, False
        self.play_at = now

    def rec_targets(self) -> list:
        """What a tap reaches on the page (rover_deck.App.targets)."""
        x, y, w, h = REC_LIST
        rows = [((x, y + n * REC_ROW_H, w, REC_ROW_H), (lambda r: lambda dx, ww: self.rec_pick(r))(self.rec_top + n))
                for n in range(min(REC_ROWS, len(self.rec_rows()) - self.rec_top))]
        bx, by, bw, bh = REC_BAR
        clip = self.rec_clip()
        bar = [((bx, by - 12, bw, bh + 24), lambda dx, ww: self.rec_seek(dx / ww * clip.dur))] if clip else []
        return ([(REC_RECT, lambda dx, ww: self.rec_toggle())] + rows + bar +
                [(REC_PLAY_RECT, lambda dx, ww: self.rec_play()), (REC_DEL_RECT, lambda dx, ww: self.rec_delete())])

    # ---- what the page shows
    def rec_view(self, now: float) -> dict:
        """What the two pictures and the lines under them show this frame: the picked recording at play_pos, or the
        sensors now. t: the thermal frame, turned (deg C); d: the ToF frame, turned (mm); calm: the ToF frame the
        range readout is taken from (recorder.steady); heat: the thermal scale (cold, hot) or None to fit the frame;
        m: the motion line (v, w, gz, hdg, bat); ids: what tells one frame from the next, for the picture cache."""
        clip = self.rec_clip()
        if clip is not None:
            ia, amg = clip.at("amg", self.play_pos)
            it, tof = clip.at("tof", self.play_pos)
            _, m = clip.at("m", self.play_pos, 0.5)
            t = pc.orient(amg.get("t"), clip.amg_flip) if amg else None
            d = pc.orient(tof.get("d"), clip.tof_flip) if tof else None
            near = [pc.orient(o.get("d"), clip.tof_flip) for o in clip.around("tof", it)] if tof else []
            return {"live": False, "t": t, "d": d, "calm": rc.steady(near), "heat": clip.heat, "m": m or {},
                    "ids": (str(clip.path), ia, it), "why": ("NO DATA", "NO DATA")}
        sn, link = self.link.senses, self.link
        amg, tof = sn.get("amg", now), sn.get("tof", now)
        t = pc.orient(amg.get("t"), str(self.cfg.get("amg_flip", pc.AMG_FLIP))) if amg else None
        d = pc.orient(tof.get("d"), str(self.cfg.get("tof_flip", pc.TOF_FLIP))) if tof else None
        stamp = sn.last.get("tof", (None,))[0]
        if d is None:
            self.rec_live = []
        elif not self.rec_live or self.rec_live[-1][0] != stamp:
            self.rec_live = (self.rec_live + [(stamp, d)])[-3:]     # the last three frames: the readout's middle one
        m = {"v": self.drive[0], "w": self.drive[1], "bat": link.feedback.get("v") if link.ok else None,
             "gz": link.gz if (link.gz is not None and now - link.gz_at < 1.0) else None,
             "hdg": link.compass.heading if (link.compass.heading is not None and now - link.compass.at < 2.0) else None}
        return {"live": True, "t": t, "d": d, "calm": rc.steady([f for _, f in self.rec_live]), "heat": None, "m": m,
                "ids": ("live", sn.last.get("amg", (None,))[0], stamp),
                "why": (sn.why_not("amg", now), sn.why_not("tof", now))}

    def rec_picture(self, slot: str, key, colours, ix: int, iy: int) -> None:
        """An 8x8 frame as a smooth picture, PIC px square. It is made once a frame of the sensor, not once a frame of
        the screen: key says which frame this is."""
        pg = self.pg
        kept = self.rec_pics.get(slot)
        if kept is None or kept[0] != key:
            small = pg.Surface((8, 8))
            for i, c in enumerate(colours()):
                small.set_at((i % 8, i // 8), c)
            kept = self.rec_pics[slot] = (key, pg.transform.smoothscale(small, (PIC, PIC)))
        self.screen.blit(kept[1], (ix, iy))
        pg.draw.rect(self.screen, YEL_DIM, (ix - 1, iy - 1, PIC + 2, PIC + 2), 2)

    def rec_thermal(self, view: dict) -> None:
        """The thermal frame, as the SCOPE page's THERMAL card draws it, in Fahrenheit. A recording keeps one colour
        scale from its first frame to its last; LIVE VIEW fits the scale to the frame, at least 4 C across."""
        x, y, w, h = THERMAL_CARD
        ix, iy = x + (w - PIC) // 2, y + 40
        t = view["t"]
        if t is None:
            self.card(x, y, w, h, "THERMAL")
            self.rec_heat = None
            self.pg.draw.rect(self.screen, (28, 27, 23), (ix, iy, PIC, PIC), border_radius=6)
            self.text(view["why"][0], 26, FAINT, ix + PIC // 2, iy + PIC // 2, "center")
            return
        if view["heat"]:
            lo, hi = view["heat"]
        else:
            lo, hi = min(t), max(max(t), min(t) + 4.0)
            if self.rec_heat:                                  # eased, so the colours do not pump
                plo, phi = self.rec_heat
                lo, hi = min(plo + 0.15 * (lo - plo), lo), max(phi + 0.15 * (hi - phi), hi)
            self.rec_heat = (lo, hi)
        self.card(x, y, w, h, "THERMAL", f"{pc.c_to_f(min(t)):.0f} to {pc.c_to_f(max(t)):.0f}°F")
        self.rec_picture("heat", (view["ids"][0], view["ids"][1], round(lo, 1), round(hi, 1)),
                         lambda: [pc.heat_colour((v - lo) / (hi - lo)) for v in t], ix, iy)
        hot = pc.hot_spot(t)
        if hot:
            col, row, peak, warm = hot["col"], hot["row"], hot["c"], True
        else:
            i = t.index(max(t))
            col, row, peak, warm = i % 8, i // 8, t[i], False
        self.cell_mark(ix, iy, PIC, col, row, f"{pc.c_to_f(peak):.0f}°F", INK if warm else MUTED, plate=True)

    def rec_depth(self, view: dict) -> None:
        """The ToF frame as the SCOPE page's ToF DEPTH card draws it: white is nearest, black furthest, black too
        where a zone read nothing or the rover's own nose. Every reading is drawn as it came; the crosshair and the
        distance in the corner are the nearest thing in the way, taken from the steadied frame (recorder.steady), so
        one stray reading does not move them."""
        x, y, w, h = DEPTH_CARD
        ix, iy = x + (w - PIC) // 2, y + 40
        d = view["d"]
        if d is None:
            self.card(x, y, w, h, "ToF DEPTH")
            self.pg.draw.rect(self.screen, (28, 27, 23), (ix, iy, PIC, PIC), border_radius=6)
            self.text(view["why"][1], 26, FAINT, ix + PIC // 2, iy + PIC // 2, "center")
            return
        key = ("tof",) + tuple(view["ids"])
        if self.rec_tof[0] != key:                            # sorted into walls and floor once a sensor frame
            mount = (self.tof_height(), self.tof_own(), self.tof_pitch(), self.tof_sure())
            zones = pc.tof_zones(d, *mount) or [None] * 64
            calm = pc.tof_zones(view["calm"], *mount) or [None] * 64
            walls = [i for i, z in enumerate(calm) if z and z.kind == "wall"]
            i = min(walls, key=lambda j: calm[j].x) if walls else None
            greys = [int(255 * pc.depth_shade(z.x * 1000.0)) if z and z.kind != "self" else 0 for z in zones]
            self.rec_tof = (key, greys, None if i is None else (i, calm[i].x))
        _, greys, near = self.rec_tof
        if near is None:
            self.card(x, y, w, h, "ToF DEPTH", "OPEN", GOOD)
        else:
            self.card(x, y, w, h, "ToF DEPTH", f"{near[1]:.2f} m", INK)
        self.rec_picture("depth", key, lambda: [(g, g, g) for g in greys], ix, iy)
        if near is not None:
            self.cell_mark(ix, iy, PIC, near[0] % 8, near[0] // 8, f"{near[1]:.2f} m", INK, room=100, plate=True)

    def draw_rec(self) -> None:
        pg, s = self.pg, self.screen
        now = time.monotonic()
        self.panel(40, 110, 1200, 650, "RECORDINGS")
        self.status_chip()
        view = self.rec_view(now)
        self.rec_thermal(view)
        self.rec_depth(view)
        self.draw_rec_list(now)
        self.draw_rec_deck(view, now)

    def draw_rec_list(self, now: float) -> None:
        """The record key, the list under it, and how much the recordings take up."""
        pg, s = self.pg, self.screen
        on = self.rec.on
        self.key(REC_RECT, BAD if on else REC_COL)
        rx, ry, rw, rh = REC_RECT
        if on:
            pg.draw.rect(s, INK, (rx + 24, ry + rh // 2 - 11, 22, 22), border_radius=3)
            self.text(f"STOP   {rc.clock(self.rec.elapsed(now))}", 36, INK, rx + 64, ry + rh // 2, "midleft")
        else:
            pg.draw.circle(s, BAD, (rx + 35, ry + rh // 2), 13)
            self.text("RECORD", 36, INK, rx + 64, ry + rh // 2, "midleft")
        self.text("RB", 26, INK if on else MUTED, rx + rw - 16, ry + rh // 2, "midright")
        x, y, w, h = REC_LIST
        pg.draw.rect(s, BLK, REC_LIST, border_radius=8)
        rows, picked = self.rec_rows(), self.rec_row()
        self.rec_top = max(0, min(self.rec_top, len(rows) - REC_ROWS))
        for n, item in enumerate(rows[self.rec_top:self.rec_top + REC_ROWS]):
            row, yy = self.rec_top + n, y + n * REC_ROW_H
            sel = row == picked
            if sel:
                pg.draw.rect(s, YEL, (x + 4, yy + 3, w - 8, REC_ROW_H - 6), border_radius=6)
            ink = BLK if sel else INK
            if item is None:
                self.text("LIVE VIEW", 30, ink, x + 16, yy + REC_ROW_H // 2, "midleft")
            elif item.live:
                self.text(rc.stamp(item.started), 30, ink, x + 16, yy + REC_ROW_H // 2, "midleft")
                self.text("REC", 30, BLK if sel else BAD, x + w - 18, yy + REC_ROW_H // 2, "midright")
            else:
                self.text(rc.stamp(item.started), 30, ink, x + 16, yy + REC_ROW_H // 2, "midleft")
                self.text(rc.clock(item.dur), 30, BLK if sel else MUTED, x + w - 18, yy + REC_ROW_H // 2, "midright")
        if len(rows) > REC_ROWS:                               # more than fit: a bar says where in the list this is
            bh = max(24, h * REC_ROWS // len(rows))
            by = y + (h - bh) * self.rec_top // max(1, len(rows) - REC_ROWS)
            pg.draw.rect(s, YEL_DIM, (x + w - 6, by + 4, 4, bh - 8), border_radius=2)
        items = self.store.items
        used = sum(i.size for i in items) / 1e6
        self.text(f"{len(items)} RECORDING{'' if len(items) == 1 else 'S'}   {used:.1f} MB", 24, MUTED, x + 4, y + h + 8)
        free, note = self.store.free_mb, self.rec.why or self.store.err
        if note:
            self.text(note.upper(), 24, BAD, x + 4, y + h + 32)
        elif free is not None:
            self.text(f"{free / 1000:.1f} GB FREE ON THE DECK", 24, FAINT, x + 4, y + h + 32)

    def draw_rec_deck(self, view: dict, now: float) -> None:
        """Under the pictures: what they are showing, the timeline, what the rover was doing, and the keys."""
        pg, s = self.pg, self.screen
        x, y, w, h = DECK_BOX
        pg.draw.rect(s, BLK, DECK_BOX, border_radius=8)
        bx, by, bw, bh = REC_BAR
        pg.draw.rect(s, CHIP, REC_BAR, border_radius=6)
        clip, item = self.rec_clip(), self.rec_picked()
        if clip is not None:
            frac = self.play_pos / clip.dur
            self.text("PLAYING" if self.playing else "PAUSED", 30, GOOD if self.playing else YEL, x + 20, y + 8)
            self.text(rc.stamp(clip.started), 30, INK, x + 150, y + 8)
            self.text(f"{rc.clock(self.play_pos)} / {rc.clock(clip.dur)}", 30, INK, x + w - 20, y + 8, "topright")
            pg.draw.rect(s, YEL, (bx, by, max(8, int(bw * frac)), bh), border_radius=6)
            pg.draw.circle(s, INK, (bx + int(bw * frac), by + bh // 2), 13)
            pg.draw.circle(s, BLK, (bx + int(bw * frac), by + bh // 2), 13, 3)
        elif item is not None and not item.live:
            self.text("READING..." if self.store.loading else (self.store.err or "CANNOT READ").upper(), 30, MUTED, x + 20, y + 8)
        elif self.rec.on:
            el = self.rec.elapsed(now)
            lit = int(now * 2) % 2 == 0
            pg.draw.circle(s, BAD if lit else REC_COL, (x + 32, y + 24), 11)
            self.text("RECORDING", 30, BAD, x + 52, y + 8)
            self.text(f"{rc.clock(el)} / {rc.clock(rc.MAX_S)}", 30, INK, x + w - 20, y + 8, "topright")
            pg.draw.rect(s, BAD, (bx, by, max(8, int(bw * min(1.0, el / rc.MAX_S))), bh), border_radius=6)
        else:
            self.text("LIVE VIEW", 30, GOOD, x + 20, y + 8)
            self.text("NOT RECORDING", 30, MUTED, x + w - 20, y + 8, "topright")
        m = view["m"]

        def num(k: str, nd: int, unit: str, sign: str = "") -> str:
            v = m.get(k)
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                return "--"
            return f"{round(v, nd) + 0.0:{sign}.{nd}f}{unit}"       # (+ 0.0: no "-0")

        line = (f"SPEED {num('v', 2, ' m/s', '+')}    TURN {num('gz', 0, '°/s', '+')}    "
                f"HDG {num('hdg', 0, '°', '03')}    {num('bat', 1, ' V')}")
        self.text(line, 26, MUTED, x + w // 2, by + bh + 8, "midtop")
        can_play = clip is not None
        self.key(REC_PLAY_RECT, YEL if can_play else CHIP)
        px, py, pw, ph = REC_PLAY_RECT
        self.text("PAUSE" if self.playing else "PLAY", 30, BLK if can_play else FAINT, px + pw // 2, py + ph // 2, "center")
        sure = item is not None and self.rec_del[0] == item.path and now - self.rec_del[1] <= REC_SURE_S
        can_del = item is not None and not item.live
        self.key(REC_DEL_RECT, BAD if sure else CHIP)
        dx, dy, dw, dh = REC_DEL_RECT
        self.text("TAP AGAIN" if sure else "DELETE", 30, INK if can_del else FAINT, dx + dw // 2, dy + dh // 2, "center")
        self.text("A PLAY    D-PAD PICK, 5 s BACK AND ON", 22, FAINT, (px + pw + dx) // 2, py + ph // 2, "center")

    def draw_rec_lamp(self) -> None:
        """On every page while a recording runs: a red lamp and the time, on the header's black stripe."""
        if not self.rec.on:
            return
        now = time.monotonic()
        self.pg.draw.circle(self.screen, BAD if int(now * 2) % 2 == 0 else REC_COL, (633, 30), 12)
        self.text("REC", 22, INK, 633, 46, "midtop")
        self.text(rc.clock(self.rec.elapsed(now)), 24, INK, 633, 64, "midtop")
