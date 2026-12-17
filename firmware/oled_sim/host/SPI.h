// SPI stub: the SSD1306 driver references SPI in its other constructors. The WAVE ROVER
// OLED is I2C, so nothing here is ever called.
#pragma once
#include <stdint.h>

#define SPI_HAS_TRANSACTION 1
#define MSBFIRST 1
#define LSBFIRST 0
#define SPI_MODE0 0

class SPISettings {
public:
  SPISettings() {}
  SPISettings(uint32_t, uint8_t, uint8_t) {}
};

class SPIClass {
public:
  void begin() {}
  void beginTransaction(SPISettings) {}
  void endTransaction() {}
  uint8_t transfer(uint8_t) { return 0; }
};

extern SPIClass SPI;
