// The on-board IMU chips at 400 kHz on the shared I2C bus. Project addition, see CHANGES.md.
//
// The bus runs at 100 kHz (Wire's default), and the P1 sensor modules are only known to work at that. The QMI8658C
// and the AK09918C are rated for 400 kHz (datasheets: fSCL 400 kHz, p. 23; "Standard and Fast modes", p. 7), and
// their read every 10 ms was the largest piece of work in loop(): 2.9 ms of bus time at 100 kHz.
//
// An I2cFast object raises the bus clock for as long as it lives and puts 100 kHz back when it goes, the way the
// OLED library already does around every redraw (Adafruit_SSD1306: clkDuring 400 kHz, clkAfter 100 kHz). Changing
// the clock is a few register writes (i2cSetClock in the core), no bus traffic.
//
// {"T":160,"i2c":0} switches it off for this boot, {"T":160,"i2c":1} on again. It switches itself off, and says so
// in the event log, if the IMU fails I2C_FAST_FAILS reads in a row at 400 kHz (IMU_ctrl.h).

#ifndef I2C_FAST_H
#define I2C_FAST_H

#define I2C_BASE_HZ 100000UL
#define I2C_FAST_HZ 400000UL
#define I2C_FAST_FAILS 5

bool i2cFastOn = true;
bool i2cFastFell = false;      // it switched itself off
uint8_t i2cFastFails = 0;      // failed IMU reads in a row at 400 kHz

struct I2cFast {
  bool on;
  I2cFast() : on(i2cFastOn) { if (on) { Wire.setClock(I2C_FAST_HZ); } }
  ~I2cFast() { if (on) { Wire.setClock(I2C_BASE_HZ); } }
};

#endif
