// Minimal Arduino core for the OLED simulator (PC build).
// Only what the Adafruit GFX / SSD1306 sources, the firmware's oled_ctrl.h and the
// scenes need. Behaviour follows the ESP32 Arduino core 2.0.11 where it matters
// (std::min/std::max, String formatting, I2C buffer size).
#pragma once

#ifndef ARDUINO
#define ARDUINO 10819
#endif
#ifndef ESP32
#define ESP32 1 // the target; also stops the SSD1306 driver from including <util/delay.h>
#endif
#ifndef OLED_SIM
#define OLED_SIM 1 // lets sketch code tell it is running in the simulator
#endif

#ifdef _MSC_VER
#define __attribute__(x) // MSVC has no GCC attributes (SSD1306 uses always_inline)
#include <stdlib.h>
#define __builtin_bswap16 _byteswap_ushort // used by GFXcanvas16 in Adafruit_GFX.cpp
#endif
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES
#endif

#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#include <algorithm>
#include <cmath>

#include "pgmspace.h"
#include "WString.h"
#include "Print.h"
#include "HardwareSerial.h"

typedef uint8_t byte;
typedef bool boolean;
typedef unsigned int word;

#define HIGH 0x1
#define LOW 0x0
#define INPUT 0x01
#define OUTPUT 0x03
#define INPUT_PULLUP 0x05

#define PI 3.1415926535897932384626433832795
#define HALF_PI 1.5707963267948966192313216916398
#define TWO_PI 6.283185307179586476925286766559
#define DEG_TO_RAD 0.017453292519943295769236907684886
#define RAD_TO_DEG 57.295779513082320876798154814105

// Same macros as the ESP32 core (esp32-hal.h / Arduino.h).
#define constrain(amt, low, high) ((amt) < (low) ? (low) : ((amt) > (high) ? (high) : (amt)))
#define radians(deg) ((deg) * DEG_TO_RAD)
#define degrees(rad) ((rad) * RAD_TO_DEG)
#define sq(x) ((x) * (x))
#define bitRead(value, bit) (((value) >> (bit)) & 0x01)
#define bitSet(value, bit) ((value) |= (1UL << (bit)))
#define bitClear(value, bit) ((value) &= ~(1UL << (bit)))
#define bit(b) (1UL << (b))

// ESP32 core 2.x: `using std::min; using std::max;` (mixed-type min() fails there too).
using std::abs;
using std::max;
using std::min;

long map(long x, long in_min, long in_max, long out_min, long out_max);

// Time comes from the simulator's virtual clock (see sim_runtime.cpp).
unsigned long millis();
unsigned long micros();
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
void yield();

// GPIO is a no-op: the only GPIO the SSD1306 driver touches is the reset pin, and
// the firmware passes -1 (no reset pin).
void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t val);
int digitalRead(uint8_t pin);

// Seeded with 1 unless --seed is given, so renders are reproducible.
long random(long howbig);
long random(long howsmall, long howbig);
void randomSeed(unsigned long seed);
