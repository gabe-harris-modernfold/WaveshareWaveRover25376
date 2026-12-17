// Emulated SSD1306 controller. It receives the raw I2C byte stream that the real
// Adafruit_SSD1306 driver sends, decodes the command set, keeps the 128x64 GDDRAM and
// produces the pixels the 128x32 panel shows.
//
// Covered: addressing modes, column/page windows, start line, segment remap, COM scan
// direction, contrast, normal/inverse, entire-display-on, display on/off, charge pump,
// horizontal and diagonal hardware scroll (which rotates GDDRAM, as on the chip).
// Not covered: fade/blink (SSD1306B 0x23) and zoom (0xD6); they are parsed and ignored.
// Orientation is calibrated so the Adafruit init sequence (A1 + C8) shows buffer
// pixel (0,0) top-left.
#pragma once
#include <stddef.h>
#include <stdint.h>

class Ssd1306Chip {
public:
  static const int kCols = 128;
  static const int kPages = 8;      // GDDRAM is 128 x 64 even on a 128x32 panel
  static const int kPanelW = 128;
  static const int kPanelH = 32;

  // One I2C write transaction addressed to the chip (control byte(s) included).
  void i2cWrite(const uint8_t *buf, size_t n);

  // Advance the chip's own clock (drives hardware scroll).
  void tick(double us);

  // Pixels as shown on the panel, in SSD1306 buffer layout: byte x + (y/8)*128, bit y&7.
  void panel(uint8_t out[kPanelW * kPanelH / 8]) const;

  // Visible state changed since the last takeFrame()? frameReady means a full frame
  // write finished or a visible setting changed (a good moment to show a frame).
  bool dirty() const { return dirty_; }
  bool frameReady() const { return frameReady_; }
  void takeFrame() { dirty_ = frameReady_ = false; }

  uint8_t contrast() const { return contrast_; }
  bool displayOn() const { return displayOn_ && chargePump_; }
  bool inverted() const { return inverted_; }
  bool scrolling() const { return scrollActive_; }
  double framePeriodUs() const; // panel refresh period from the D5/D9/A8 settings

private:
  void command(uint8_t c);
  void runCommand();
  void data(uint8_t d);
  void scrollStep();
  void visible() { dirty_ = true; frameReady_ = true; }

  uint8_t ram_[kPages][kCols] = {};

  // Registers (power-on reset values from the datasheet).
  bool displayOn_ = false, inverted_ = false, entireOn_ = false, chargePump_ = false;
  bool segRemap_ = false, comScanDec_ = false;
  uint8_t contrast_ = 0x7F, mux_ = 63, startLine_ = 0, offset_ = 0;
  uint8_t clockDiv_ = 0x80, precharge_ = 0x22, comPins_ = 0x12, vcomh_ = 0x20;
  uint8_t memMode_ = 2; // 0 horizontal, 1 vertical, 2 page
  uint8_t colStart_ = 0, colEnd_ = 127, pageStart_ = 0, pageEnd_ = 7;
  uint8_t col_ = 0, page_ = 0;

  // Scroll setup.
  bool scrollActive_ = false;
  uint8_t scrollCmd_ = 0, scrollStartPage_ = 0, scrollEndPage_ = 7, scrollInterval_ = 0, scrollVOffset_ = 0;
  uint8_t vScrollTop_ = 0, vScrollRows_ = 64;
  uint8_t vScrollPos_ = 0;
  double scrollAccUs_ = 0;

  // Command parser.
  uint8_t cmd_[8] = {};
  int cmdLen_ = 0, cmdNeed_ = 0;

  bool dirty_ = false, frameReady_ = false;
};
