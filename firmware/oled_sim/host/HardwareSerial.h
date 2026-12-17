// Serial for the simulator: whatever a scene prints shows up in the viewer's log pane
// (sent as "L <line>" records on the simulator's stdout).
#pragma once
#include <string>

#include "Print.h"

class HardwareSerial : public Print {
public:
  void begin(unsigned long baud, uint32_t config = 0, int8_t rxPin = -1, int8_t txPin = -1) {
    (void)baud; (void)config; (void)rxPin; (void)txPin;
  }
  void end() {}
  int available() { return 0; }
  int read() { return -1; }
  int peek() { return -1; }
  void flush();
  operator bool() const { return true; }
  size_t write(uint8_t c) override;
  using Print::write;

private:
  std::string line_;
};

extern HardwareSerial Serial;
