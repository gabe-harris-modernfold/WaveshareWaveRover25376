// Arduino String for the simulator, backed by std::string.
// Number formatting matches the Arduino core: String(float) has 2 decimals, bases 2..36.
#pragma once
#include <stdint.h>
#include <string>

class __FlashStringHelper;
#define F(string_literal) (reinterpret_cast<const __FlashStringHelper *>(string_literal))

class String {
public:
  String(const char *s = "");
  String(const __FlashStringHelper *s);
  String(const std::string &s);
  String(const String &other) = default;
  String &operator=(const String &other) = default;
  explicit String(char c);
  explicit String(unsigned char v, unsigned char base = 10);
  explicit String(int v, unsigned char base = 10);
  explicit String(unsigned int v, unsigned char base = 10);
  explicit String(long v, unsigned char base = 10);
  explicit String(unsigned long v, unsigned char base = 10);
  explicit String(long long v, unsigned char base = 10);
  explicit String(unsigned long long v, unsigned char base = 10);
  explicit String(float v, unsigned int decimals = 2);
  explicit String(double v, unsigned int decimals = 2);
  explicit String(bool v) : String((unsigned char)v) {}

  unsigned int length() const { return (unsigned int)s_.size(); }
  bool isEmpty() const { return s_.empty(); }
  const char *c_str() const { return s_.c_str(); }
  const std::string &std() const { return s_; }
  void reserve(unsigned int n) { s_.reserve(n); }

  String &operator+=(const String &rhs) { s_ += rhs.s_; return *this; }
  String &operator+=(const char *rhs) { if (rhs) s_ += rhs; return *this; }
  String &operator+=(char c) { s_ += c; return *this; }
  template <typename T> String &operator+=(T v) { s_ += String(v).s_; return *this; }
  template <typename T> bool concat(T v) { *this += v; return true; }

  char operator[](unsigned int i) const { return i < s_.size() ? s_[i] : 0; }
  char &operator[](unsigned int i);
  char charAt(unsigned int i) const { return (*this)[i]; }
  void setCharAt(unsigned int i, char c) { if (i < s_.size()) s_[i] = c; }

  bool operator==(const String &rhs) const { return s_ == rhs.s_; }
  bool operator==(const char *rhs) const { return s_ == (rhs ? rhs : ""); }
  bool operator!=(const String &rhs) const { return !(*this == rhs); }
  bool operator!=(const char *rhs) const { return !(*this == rhs); }
  bool operator<(const String &rhs) const { return s_ < rhs.s_; }
  bool equals(const String &rhs) const { return *this == rhs; }
  bool equalsIgnoreCase(const String &rhs) const;
  bool startsWith(const String &prefix) const;
  bool endsWith(const String &suffix) const;

  int indexOf(char c, unsigned int from = 0) const;
  int indexOf(const String &str, unsigned int from = 0) const;
  int lastIndexOf(char c) const;
  int lastIndexOf(const String &str) const;
  String substring(unsigned int from) const;
  String substring(unsigned int from, unsigned int to) const;

  void replace(const String &find, const String &with);
  void remove(unsigned int index);
  void remove(unsigned int index, unsigned int count);
  void toUpperCase();
  void toLowerCase();
  void trim();

  long toInt() const;
  float toFloat() const;
  double toDouble() const;

private:
  std::string s_;
};

String operator+(const String &a, const String &b);
String operator+(const String &a, const char *b);
String operator+(const char *a, const String &b);
String operator+(const String &a, char b);
template <typename T> String operator+(const String &a, T b) { String r(a); r += b; return r; }
