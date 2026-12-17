// PROGMEM is ordinary memory on the PC (and on the ESP32, where flash is memory-mapped).
#pragma once
#include <stdint.h>

#define PROGMEM
#define PGM_P const char *
#define PSTR(s) (s)
#define pgm_read_byte(addr) (*(const unsigned char *)(addr))
#define pgm_read_word(addr) (*(const unsigned short *)(addr))
#define pgm_read_dword(addr) (*(const uint32_t *)(addr))
#define pgm_read_float(addr) (*(const float *)(addr))
#define memcpy_P memcpy
#define strlen_P strlen
