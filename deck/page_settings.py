"""Rover Deck: the settings sheet and the first-run warning, drawn over whatever page is up. A mix-in of
rover_deck.App."""
from theme import (BG, BLK, CANCEL_RECT, CHIP, CYCLE_FIELDS, FAINT, FIELD_RECTS, H, INK, MUTED, SAVE_RECT, W,
                   WARN_OK_RECT, YEL)



class SettingsPage:
    def dim(self) -> None:
        shade = self.pg.Surface((W, H), self.pg.SRCALPHA)
        shade.fill((0, 0, 0, 180))
        self.screen.blit(shade, (0, 0))

    def field_box(self, i: int) -> None:
        x, y, w, h = FIELD_RECTS[i]
        sel = self.field == i
        self.key((x, y, w, h), YEL if sel else CHIP)
        lo, hi = ("<", ">") if i in CYCLE_FIELDS else ("-", "+")   # tap the ends to step
        col = BLK if sel else FAINT
        self.text(lo, 28, col, x + 9, y + h // 2, "midleft")
        self.text(hi, 28, col, x + w - 9, y + h // 2, "midright")

    def button(self, rect, label: str, primary: bool) -> None:
        self.key(rect, YEL if primary else CHIP)
        x, y, w, h = rect
        self.text(label, 34, BLK if primary else INK, x + w // 2, y + h // 2, "center")

    def draw_settings(self) -> None:
        pg, s = self.pg, self.screen
        self.dim()
        self.hazard(200, 90, 880, 620, 26)
        pg.draw.rect(s, BG, (214, 104, 852, 592))
        self.text("SETTINGS", 48, YEL, 240, 120)
        usb = bool(self.edit["port"])
        self.text("Wi-Fi address", 34, MUTED, 240, 176)      # greyed while USB is chosen
        for i, o in enumerate(self.edit["ip"]):
            x = 240 + i * 150
            sel = self.field == i
            self.field_box(i)
            self.text(str(o), 48, (BLK if sel else FAINT) if usb else (BLK if sel else INK), x + 60, 255, "center")
        for j, (label, val) in enumerate((("Max speed", f"{self.edit['linear']:.2f} m/s"),
                                          ("Max turn", f"{self.edit['angular']:.1f} rad/s"))):
            sel = self.field == 4 + j
            x, _, w, _ = FIELD_RECTS[4 + j]
            self.text(label, 34, MUTED, x, 306)
            self.field_box(4 + j)
            self.text(val, 40, BLK if sel else INK, x + w // 2, 385, "center")
        self.text("Link", 34, MUTED, 240, 436)
        self.field_box(6)
        self.text(f"USB  {self.edit['port']}" if usb else "Wi-Fi", 40, BLK if self.field == 6 else INK, 460, 515, "center")
        self.text("Power", 34, MUTED, 700, 436)
        self.field_box(7)
        self.text("Charger" if self.edit["power"] == "adapter" else "Cells", 40, BLK if self.field == 7 else INK, 870, 515, "center")
        self.text("Floor", 34, MUTED, 800, 306)
        self.field_box(8)
        self.text(self.edit["floor"].capitalize(), 40, BLK if self.field == 8 else INK, 920, 385, "center")
        self.button(SAVE_RECT, "A   SAVE", True)
        self.button(CANCEL_RECT, "B   CANCEL", False)

    def draw_warning(self) -> None:
        pg, s = self.pg, self.screen
        self.dim()
        self.hazard(240, 200, 800, 400, 26)
        pg.draw.rect(s, YEL, (256, 216, 768, 368))
        pg.draw.rect(s, BLK, (256, 216, 768, 368), 4)
        self.text("BEFORE YOU DRIVE", 52, BLK, 640, 238, "midtop")
        for i, line in enumerate(("First test: wheels OFF the ground.", "LT/RT: go.   Let go or B: stop.",
                                  "Keep it in sight and in Wi-Fi range.")):
            self.text(line, 40, BLK, 640, 318 + i * 60, "midtop")
        pg.draw.rect(s, BLK, WARN_OK_RECT)
        self.text("A   OK", 40, YEL, 640, WARN_OK_RECT[1] + 30, "center")
