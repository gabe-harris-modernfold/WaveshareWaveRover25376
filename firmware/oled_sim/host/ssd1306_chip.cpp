#include "ssd1306_chip.h"

#include <string.h>

// Number of argument bytes that follow each command (SSD1306 datasheet rev 1.1, section 9).
static int argCount(uint8_t c) {
  switch (c) {
  case 0x81: // contrast
  case 0x20: // memory addressing mode
  case 0xA8: // multiplex ratio
  case 0xD3: // display offset
  case 0xD5: // clock divide / oscillator
  case 0xD9: // pre-charge period
  case 0xDA: // COM pins
  case 0xDB: // VCOMH deselect level
  case 0x8D: // charge pump
  case 0x23: // fade / blink (SSD1306B)
  case 0xD6: // zoom (SSD1306B)
    return 1;
  case 0x21: // column address
  case 0x22: // page address
  case 0xA3: // vertical scroll area
    return 2;
  case 0x26: // right horizontal scroll
  case 0x27: // left horizontal scroll
    return 6;
  case 0x29: // vertical + right horizontal scroll
  case 0x2A: // vertical + left horizontal scroll
    return 5;
  default:
    return 0;
  }
}

void Ssd1306Chip::i2cWrite(const uint8_t *buf, size_t n) {
  // Control byte: bit7 Co (1 = only the next byte, then another control byte), bit6 D/C#.
  size_t i = 0;
  while (i < n) {
    uint8_t control = buf[i++];
    bool isData = (control & 0x40) != 0;
    bool continuation = (control & 0x80) != 0;
    if (continuation) {
      if (i < n) {
        if (isData) data(buf[i]); else command(buf[i]);
        ++i;
      }
      continue;
    }
    for (; i < n; ++i) {
      if (isData) data(buf[i]); else command(buf[i]);
    }
  }
}

void Ssd1306Chip::command(uint8_t c) {
  if (cmdNeed_ > 0) {
    cmd_[cmdLen_++] = c;
    if (--cmdNeed_ == 0) runCommand();
    return;
  }
  cmdLen_ = 0;
  cmd_[cmdLen_++] = c;
  cmdNeed_ = argCount(c);
  if (cmdNeed_ == 0) runCommand();
}

void Ssd1306Chip::runCommand() {
  uint8_t c = cmd_[0];
  const uint8_t *a = cmd_ + 1;
  cmdLen_ = 0;

  if (c <= 0x0F) { col_ = (uint8_t)((col_ & 0xF0) | c); return; }               // lower column (page mode)
  if (c >= 0x10 && c <= 0x1F) { col_ = (uint8_t)((col_ & 0x0F) | ((c & 0x0F) << 4)) & 0x7F; return; }
  if (c >= 0x40 && c <= 0x7F) { startLine_ = c & 0x3F; visible(); return; }
  if (c >= 0xB0 && c <= 0xB7) { page_ = c & 0x07; return; }                     // page start (page mode)

  switch (c) {
  case 0x81: contrast_ = a[0]; visible(); break;
  case 0xA4: entireOn_ = false; visible(); break;
  case 0xA5: entireOn_ = true; visible(); break;
  case 0xA6: inverted_ = false; visible(); break;
  case 0xA7: inverted_ = true; visible(); break;
  case 0xAE: displayOn_ = false; visible(); break;
  case 0xAF: displayOn_ = true; visible(); break;
  case 0x8D: chargePump_ = (a[0] & 0x04) != 0; visible(); break;
  case 0xA0: segRemap_ = false; visible(); break;
  case 0xA1: segRemap_ = true; visible(); break;
  case 0xC0: comScanDec_ = false; visible(); break;
  case 0xC8: comScanDec_ = true; visible(); break;
  case 0xA8: mux_ = (a[0] & 0x3F) < 15 ? 15 : (a[0] & 0x3F); visible(); break;
  case 0xD3: offset_ = a[0] & 0x3F; visible(); break;
  case 0xD5: clockDiv_ = a[0]; break;
  case 0xD9: precharge_ = a[0]; break;
  case 0xDA: comPins_ = a[0]; break;
  case 0xDB: vcomh_ = a[0]; break;
  case 0x20: memMode_ = a[0] & 0x03; if (memMode_ == 3) memMode_ = 2; break;
  case 0x21:
    colStart_ = a[0] & 0x7F; colEnd_ = a[1] & 0x7F;
    col_ = colStart_;
    break;
  case 0x22:
    pageStart_ = a[0] & 0x07; pageEnd_ = a[1] & 0x07; // the driver sends 0xFF: the chip uses 3 bits
    page_ = pageStart_;
    break;
  case 0x26: case 0x27:
    scrollCmd_ = c; scrollStartPage_ = a[1] & 7; scrollInterval_ = a[2] & 7; scrollEndPage_ = a[3] & 7;
    scrollVOffset_ = 0;
    break;
  case 0x29: case 0x2A:
    scrollCmd_ = c; scrollStartPage_ = a[1] & 7; scrollInterval_ = a[2] & 7; scrollEndPage_ = a[3] & 7;
    scrollVOffset_ = a[4] & 0x3F;
    break;
  case 0xA3: vScrollTop_ = a[0] & 0x3F; vScrollRows_ = a[1] & 0x7F; break;
  case 0x2E: scrollActive_ = false; scrollAccUs_ = 0; vScrollPos_ = 0; visible(); break;
  case 0x2F: if (scrollCmd_) { scrollActive_ = true; scrollAccUs_ = 0; vScrollPos_ = 0; } break;
  default: break; // NOP (0xE3) and unsupported commands
  }
}

void Ssd1306Chip::data(uint8_t d) {
  ram_[page_][col_] = d;
  dirty_ = true;
  switch (memMode_) {
  case 0: // horizontal: column first, then page; wraps to the window start
    if (col_ >= colEnd_) {
      col_ = colStart_;
      if (page_ >= pageEnd_) {
        page_ = pageStart_;
        frameReady_ = true; // the whole window was written: the end of display()
      } else {
        ++page_;
      }
    } else {
      ++col_;
    }
    break;
  case 1: // vertical: page first, then column
    if (page_ >= pageEnd_) {
      page_ = pageStart_;
      if (col_ >= colEnd_) { col_ = colStart_; frameReady_ = true; } else ++col_;
    } else {
      ++page_;
    }
    break;
  default: // page mode: column wraps inside the page
    col_ = (col_ >= 127) ? 0 : col_ + 1;
    break;
  }
}

double Ssd1306Chip::framePeriodUs() const {
  // Frame frequency = Fosc / (D * K * MUX), datasheet section 8.3.
  // Fosc is about 370 kHz for the default D5 upper nibble 8 (typical value, varies per part).
  // K = phase1 + phase2 + 50 DCLKs. All of this is approximate.
  double fosc = 370000.0 * (1.0 + ((int)(clockDiv_ >> 4) - 8) * 0.05);
  int d = (clockDiv_ & 0x0F) + 1;
  int p1 = precharge_ & 0x0F, p2 = precharge_ >> 4;
  if (p1 == 0) p1 = 2;
  if (p2 == 0) p2 = 2;
  int k = p1 + p2 + 50;
  double hz = fosc / (d * k * (mux_ + 1));
  return 1e6 / hz;
}

void Ssd1306Chip::tick(double us) {
  if (!scrollActive_) return;
  // Scroll step interval in frames, indexed by the 3-bit setting (datasheet 10.1.1).
  static const int kFrames[8] = {5, 64, 128, 256, 3, 4, 25, 2};
  double step = kFrames[scrollInterval_] * framePeriodUs();
  scrollAccUs_ += us;
  while (scrollAccUs_ >= step) {
    scrollAccUs_ -= step;
    scrollStep();
  }
}

void Ssd1306Chip::scrollStep() {
  bool right = (scrollCmd_ == 0x26 || scrollCmd_ == 0x29);
  // Hardware scroll moves the data in GDDRAM, which is why the datasheet says to rewrite
  // RAM after 2Eh. "Right" means right on the panel. Under A1 (segment remap, the
  // Adafruit init) panel x equals the RAM column (see panel()); under A0 it is mirrored.
  bool ramRight = segRemap_ ? right : !right;
  for (int p = scrollStartPage_; p <= scrollEndPage_ && p < kPages; ++p) {
    uint8_t *row = ram_[p];
    if (ramRight) {
      uint8_t last = row[kCols - 1];
      memmove(row + 1, row, kCols - 1);
      row[0] = last;
    } else {
      uint8_t first = row[0];
      memmove(row, row + 1, kCols - 1);
      row[kCols - 1] = first;
    }
  }
  if (scrollVOffset_ && vScrollRows_) vScrollPos_ = (uint8_t)((vScrollPos_ + scrollVOffset_) % vScrollRows_);
  visible();
}

void Ssd1306Chip::panel(uint8_t out[kPanelW * kPanelH / 8]) const {
  memset(out, 0, kPanelW * kPanelH / 8);
  if (!displayOn()) return;
  int rows = mux_ + 1;
  for (int y = 0; y < kPanelH; ++y) {
    if (y >= rows) break;
    // Row on the panel -> COM line -> GDDRAM row.
    int com = comScanDec_ ? y : (rows - 1 - y);
    int ramRow = com;
    if (scrollActive_ && scrollVOffset_ && ramRow >= vScrollTop_ && ramRow < vScrollTop_ + vScrollRows_)
      ramRow = vScrollTop_ + (ramRow - vScrollTop_ + vScrollPos_) % vScrollRows_;
    ramRow = (ramRow + startLine_ + offset_) & 63;
    for (int x = 0; x < kPanelW; ++x) {
      int ramCol = segRemap_ ? x : (kCols - 1 - x);
      bool on = (ram_[ramRow >> 3][ramCol] >> (ramRow & 7)) & 1;
      if (entireOn_) on = true;
      else if (inverted_) on = !on;
      if (on) out[x + (y / 8) * kPanelW] |= (uint8_t)(1 << (y & 7));
    }
  }
}
