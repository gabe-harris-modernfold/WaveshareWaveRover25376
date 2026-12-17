#include "WString.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>

static std::string utoa_base(unsigned long long v, unsigned char base) {
  if (base < 2 || base > 36) base = 10;
  if (v == 0) return "0";
  std::string out;
  while (v) {
    unsigned d = (unsigned)(v % base);
    out += (char)(d < 10 ? '0' + d : 'a' + d - 10);
    v /= base;
  }
  std::reverse(out.begin(), out.end());
  return out;
}

static std::string itoa_base(long long v, unsigned char base) {
  // Like the Arduino core: only base 10 gets a minus sign; other bases print the raw bits.
  if (base == 10 && v < 0) return "-" + utoa_base((unsigned long long)(-(v + 1)) + 1, 10);
  return utoa_base((unsigned long long)v, base);
}

static std::string ftoa(double v, unsigned int decimals) {
  if (std::isnan(v)) return "nan";
  if (std::isinf(v)) return v < 0 ? "-inf" : "inf";
  char buf[64];
  std::snprintf(buf, sizeof buf, "%.*f", (int)decimals, v);
  return buf;
}

String::String(const char *s) : s_(s ? s : "") {}
String::String(const __FlashStringHelper *s) : s_(s ? reinterpret_cast<const char *>(s) : "") {}
String::String(const std::string &s) : s_(s) {}
String::String(char c) : s_(1, c) {}
String::String(unsigned char v, unsigned char base) : s_(utoa_base(v, base)) {}
String::String(int v, unsigned char base) : s_(base == 10 ? itoa_base(v, base) : utoa_base((unsigned int)v, base)) {}
String::String(unsigned int v, unsigned char base) : s_(utoa_base(v, base)) {}
String::String(long v, unsigned char base) : s_(base == 10 ? itoa_base(v, base) : utoa_base((unsigned long)v, base)) {}
String::String(unsigned long v, unsigned char base) : s_(utoa_base(v, base)) {}
String::String(long long v, unsigned char base) : s_(itoa_base(v, base)) {}
String::String(unsigned long long v, unsigned char base) : s_(utoa_base(v, base)) {}
String::String(float v, unsigned int decimals) : s_(ftoa(v, decimals)) {}
String::String(double v, unsigned int decimals) : s_(ftoa(v, decimals)) {}

char &String::operator[](unsigned int i) {
  static char dummy;
  if (i < s_.size()) return s_[i];
  dummy = 0;
  return dummy;
}

bool String::equalsIgnoreCase(const String &rhs) const {
  if (s_.size() != rhs.s_.size()) return false;
  for (size_t i = 0; i < s_.size(); ++i)
    if (std::tolower((unsigned char)s_[i]) != std::tolower((unsigned char)rhs.s_[i])) return false;
  return true;
}
bool String::startsWith(const String &p) const { return s_.compare(0, p.s_.size(), p.s_) == 0 && s_.size() >= p.s_.size(); }
bool String::endsWith(const String &p) const {
  return s_.size() >= p.s_.size() && s_.compare(s_.size() - p.s_.size(), p.s_.size(), p.s_) == 0;
}

int String::indexOf(char c, unsigned int from) const {
  size_t p = s_.find(c, from);
  return p == std::string::npos ? -1 : (int)p;
}
int String::indexOf(const String &str, unsigned int from) const {
  size_t p = s_.find(str.s_, from);
  return p == std::string::npos ? -1 : (int)p;
}
int String::lastIndexOf(char c) const {
  size_t p = s_.rfind(c);
  return p == std::string::npos ? -1 : (int)p;
}
int String::lastIndexOf(const String &str) const {
  size_t p = s_.rfind(str.s_);
  return p == std::string::npos ? -1 : (int)p;
}
String String::substring(unsigned int from) const { return from >= s_.size() ? String("") : String(s_.substr(from)); }
String String::substring(unsigned int from, unsigned int to) const {
  if (from > to) std::swap(from, to);
  if (from >= s_.size()) return String("");
  return String(s_.substr(from, std::min<size_t>(to, s_.size()) - from));
}

void String::replace(const String &find, const String &with) {
  if (find.s_.empty()) return;
  size_t p = 0;
  while ((p = s_.find(find.s_, p)) != std::string::npos) {
    s_.replace(p, find.s_.size(), with.s_);
    p += with.s_.size();
  }
}
void String::remove(unsigned int index) { if (index < s_.size()) s_.erase(index); }
void String::remove(unsigned int index, unsigned int count) { if (index < s_.size()) s_.erase(index, count); }
void String::toUpperCase() { for (auto &c : s_) c = (char)std::toupper((unsigned char)c); }
void String::toLowerCase() { for (auto &c : s_) c = (char)std::tolower((unsigned char)c); }
void String::trim() {
  size_t a = s_.find_first_not_of(" \t\r\n");
  size_t b = s_.find_last_not_of(" \t\r\n");
  s_ = (a == std::string::npos) ? std::string() : s_.substr(a, b - a + 1);
}

long String::toInt() const { return std::strtol(s_.c_str(), nullptr, 10); }
float String::toFloat() const { return (float)std::strtod(s_.c_str(), nullptr); }
double String::toDouble() const { return std::strtod(s_.c_str(), nullptr); }

String operator+(const String &a, const String &b) { String r(a); r += b; return r; }
String operator+(const String &a, const char *b) { String r(a); r += b; return r; }
String operator+(const char *a, const String &b) { String r(a); r += b; return r; }
String operator+(const String &a, char b) { String r(a); r += b; return r; }
