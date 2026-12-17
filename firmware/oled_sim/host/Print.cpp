#include "Print.h"

#include <stdio.h>
#include <vector>

size_t Print::write(const uint8_t *buffer, size_t size) {
  size_t n = 0;
  while (size--) n += write(*buffer++);
  return n;
}

size_t Print::printf(const char *format, ...) {
  va_list args;
  va_start(args, format);
  va_list copy;
  va_copy(copy, args);
  int len = vsnprintf(nullptr, 0, format, copy);
  va_end(copy);
  if (len <= 0) {
    va_end(args);
    return 0;
  }
  std::vector<char> buf((size_t)len + 1);
  vsnprintf(buf.data(), buf.size(), format, args);
  va_end(args);
  return write((const uint8_t *)buf.data(), (size_t)len);
}
