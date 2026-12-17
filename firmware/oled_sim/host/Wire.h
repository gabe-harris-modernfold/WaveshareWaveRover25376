// I2C bus for the simulator. Writes to address 0x3C go to the emulated SSD1306
// (ssd1306_chip.h). Every transaction advances the virtual clock by its bus time, so
// display() costs roughly what it costs on the real board.
#pragma once
#include "Arduino.h"

// Same as the ESP32 core 2.0.11 Wire.h. The SSD1306 driver splits its transfers into
// WIRE_MAX = min(256, I2C_BUFFER_LENGTH) = 128-byte transactions on the board.
#define I2C_BUFFER_LENGTH 128

class TwoWire {
public:
  bool begin() { return true; }
  bool begin(int sda, int scl, uint32_t frequency = 0) {
    (void)sda; (void)scl;
    if (frequency) clock_ = frequency;
    return true;
  }
  void setClock(uint32_t hz) { clock_ = hz ? hz : 100000; }
  uint32_t getClock() const { return clock_; }
  void setTimeOut(uint16_t) {}
  void setWireTimeout(uint32_t = 25000, bool = false) {}

  void beginTransmission(uint8_t address) { addr_ = address; len_ = 0; overflow_ = false; }
  void beginTransmission(int address) { beginTransmission((uint8_t)address); }
  size_t write(uint8_t b);
  size_t write(const uint8_t *data, size_t n);
  uint8_t endTransmission(bool sendStop = true);

  uint8_t requestFrom(uint8_t, uint8_t, bool = true) { return 0; }
  uint8_t requestFrom(int, int, int = 1) { return 0; }
  int available() { return 0; }
  int read() { return -1; }

private:
  uint8_t addr_ = 0;
  uint8_t buf_[I2C_BUFFER_LENGTH];
  size_t len_ = 0;
  bool overflow_ = false;
  uint32_t clock_ = 100000;
};

extern TwoWire Wire;
