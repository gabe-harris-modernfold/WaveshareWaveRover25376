// 30 s history of each sensor in RAM ring buffers, read back by sensor. Project addition, see CHANGES.md.
//
// What is kept: every reading the background poller (sensor_poll.h, T:152) takes of the ToF, thermal, light and radar
// sensors, and the IMU sampled every HIST_IMU_MS (always on, also with the poller off). Readings from the one-shot
// commands (T:146, 149, 150, 151) are not kept. Readings older than HIST_WIN_MS are never sent. Each ring holds a
// fixed number of readings (HIST_CAP_*): at a poller interval shorter than HIST_WIN_MS / cap the ring fills before
// 30 s and the window is shorter ("span" in the summary says how long it really is).
//
// Command: {"T":158}                         summary of every sensor
//          {"T":158,"s":"tof"}               readings of one sensor: tof, amg, as, rad or imu, oldest first
//          {"T":158,"s":"tof","since":t}     only readings with board time > t (ms, from an earlier reply's rows)
//          {"T":158,"s":"tof","n":k}         at most k readings; "more":1 says there are newer ones to page through
//          {"T":158,"clr":1}                 empty every ring (then the summary)
// Summary: {"T":1017,"win":30000,"now":ms,["utc":s.ms,]
//           "s":{"tof":{"n":k,"cap":160,"iv":ms,"span":ms,"age":ms},...}}
//          n readings in the window, cap ring size, iv poller interval (0 off), span oldest to newest in the window,
//          age of the newest (-1 when n is 0).
// Readings: {"T":1017,"s":"tof","now":ms,["utc":s.ms,]"cols":[...],"n":k,"more":0|1,"rows":[[t,...],...]}
//          t is the board's millis() when the reading came in. Wall time of a row = utc - (now - t) / 1000 once the
//          clock is valid ("utc" is left out before that). Columns per sensor:
//            tof  [t, [64 distances, mm]]                    as T:1007 "d"
//            amg  [t, th, [64 pixels, deg C]]                as T:1011
//            as   [t, g, F1..F8, clr, nir, sat]              as T:1009 (raw counts)
//            rad  [t, mode, run, pres, n, range, speed, energy]   as T:1010; fields the mode does not have are null
//            imu  [t, r, p, y, ax, ay, az, gx, gy, gz, mx, my, mz] as T:1002 (deg, mg, deg/s, uT)
//          Errors: {"T":1017,"ok":0,"err":"..."}.
// Size: a full 30 s of tof or amg at 200 ms is about 40 kB of JSON. Over HTTP (/js) the reply is streamed in chunks,
// whole window by default. Over serial every byte blocks loop() (115200 baud, about 11.5 kB/s), so a serial request
// without "n" gets at most HIST_SERIAL_N_* readings (about 2 kB, under 0.2 s); page with "since".

#define HIST_WIN_MS 30000UL
#define HIST_IMU_MS 100
#define HIST_CAP_TOF 160    // 30 s at 190 ms or slower (the Deck uses 200)
#define HIST_CAP_AMG 160
#define HIST_CAP_AS  160
#define HIST_CAP_RAD 320    // 30 s at 95 ms or slower
#define HIST_CAP_IMU (HIST_WIN_MS / HIST_IMU_MS + 10)

enum { HS_TOF, HS_AMG, HS_AS, HS_RAD, HS_IMU, HS_N };
const char* const HS_KEY[HS_N] = {"tof", "amg", "as", "rad", "imu"};
const uint16_t HS_SERIAL_N[HS_N] = {8, 8, 40, 60, 25};

template <typename R, uint16_t CAP>
struct HistRing {
  R r[CAP];
  uint16_t head = 0;   // next slot to write
  uint16_t n = 0;      // readings held
  R& push() {
    R& x = r[head];
    head = (head + 1) % CAP;
    if (n < CAP) { n++; }
    return x;
  }
  const R& at(uint16_t i) const { return r[(head + CAP - n + i) % CAP]; }   // 0 = oldest
};

struct HistTof { uint32_t t; uint16_t d[64]; };
struct HistAmg { uint32_t t; uint16_t th; int16_t px[64]; };
struct HistAs  { uint32_t t; uint16_t c[10]; uint8_t g; };          // F1..F8, clr, nir
struct HistRad { uint32_t t; uint8_t st; uint8_t res[7]; };
struct HistImu { uint32_t t; float f[9]; int16_t m[3]; };          // r p y ax ay az gx gy gz, mx my mz

HistRing<HistTof, HIST_CAP_TOF> hTof;
HistRing<HistAmg, HIST_CAP_AMG> hAmg;
HistRing<HistAs,  HIST_CAP_AS>  hAs;
HistRing<HistRad, HIST_CAP_RAD> hRad;
HistRing<HistImu, HIST_CAP_IMU> hImu;
uint32_t histImuLast = 0;

// A request read over HTTP is written by the /js handler (http_server.h) after the command handler returns, so it
// can be streamed; over serial it is written at once.
struct HistReq { bool pending; int8_t s; uint32_t since; uint16_t n; bool hasSince; };
HistReq histReq = {false, -1, 0, 0, false};

// Called from sensorPoll() (sensor_poll.h) with the poller slot that just took a new reading.
void histPush(uint8_t s) {
  uint32_t t = millis();
  switch (s) {
  case SP_TOF: { HistTof& x = hTof.push(); x.t = t; memcpy(x.d, tofD, sizeof(x.d)); break; }
  case SP_AMG: { HistAmg& x = hAmg.push(); x.t = t; x.th = amgThRaw; memcpy(x.px, amgPx, sizeof(x.px)); break; }
  case SP_AS: {
    HistAs& x = hAs.push(); x.t = t; x.g = asGainUsed;
    for (uint8_t k = 0; k < 4; k++) { x.c[k] = asLo[k]; }
    for (uint8_t k = 0; k < 6; k++) { x.c[4 + k] = asHi[k]; }
    break;
  }
  default: { HistRad& x = hRad.push(); x.t = t; x.st = radSt; memcpy(x.res, radRes, sizeof(x.res)); break; }
  }
}

// Called from loop() after updateIMUData().
void histImuTick() {
  uint32_t t = millis();
  if (t - histImuLast < HIST_IMU_MS) { return; }
  histImuLast = t;
  HistImu& x = hImu.push();
  x.t = t;
  x.f[0] = icm_roll; x.f[1] = icm_pitch; x.f[2] = icm_yaw;
  x.f[3] = ax; x.f[4] = ay; x.f[5] = az;
  x.f[6] = gx; x.f[7] = gy; x.f[8] = gz;
  x.m[0] = (int16_t)mx; x.m[1] = (int16_t)my; x.m[2] = (int16_t)mz;
}

uint16_t histCount(uint8_t s) {
  switch (s) {
  case HS_TOF: return hTof.n;
  case HS_AMG: return hAmg.n;
  case HS_AS:  return hAs.n;
  case HS_RAD: return hRad.n;
  default:     return hImu.n;
  }
}

uint16_t histCap(uint8_t s) {
  switch (s) {
  case HS_TOF: return HIST_CAP_TOF;
  case HS_AMG: return HIST_CAP_AMG;
  case HS_AS:  return HIST_CAP_AS;
  case HS_RAD: return HIST_CAP_RAD;
  default:     return HIST_CAP_IMU;
  }
}

uint32_t histT(uint8_t s, uint16_t i) {
  switch (s) {
  case HS_TOF: return hTof.at(i).t;
  case HS_AMG: return hAmg.at(i).t;
  case HS_AS:  return hAs.at(i).t;
  case HS_RAD: return hRad.at(i).t;
  default:     return hImu.at(i).t;
  }
}

// Index of the first reading inside the window (and after `since` when given); count when there is none.
uint16_t histFirst(uint8_t s, uint32_t now, bool hasSince, uint32_t since) {
  uint16_t n = histCount(s);
  uint16_t i = 0;
  while (i < n) {
    uint32_t t = histT(s, i);
    bool inWin = now - t <= HIST_WIN_MS;
    bool after = !hasSince || (int32_t)(t - since) > 0;
    if (inWin && after) { break; }
    i++;
  }
  return i;
}

void histClear() {
  hTof.n = hAmg.n = hAs.n = hRad.n = hImu.n = 0;
  hTof.head = hAmg.head = hAs.head = hRad.head = hImu.head = 0;
}

void histPrintUtc(Print& out) {
  struct timeval tv;
  gettimeofday(&tv, NULL);
  if (tv.tv_sec < NTP_VALID_AFTER) { return; }
  char buf[32];
  snprintf(buf, sizeof(buf), ",\"utc\":%lu.%03lu", (unsigned long)tv.tv_sec, (unsigned long)(tv.tv_usec / 1000));
  out.print(buf);
}

void histPrintSummary(Print& out) {
  uint32_t now = millis();
  out.print("{\"T\":");
  out.print(FEEDBACK_SENSOR_HIST);
  out.print(",\"win\":");
  out.print(HIST_WIN_MS);
  out.print(",\"now\":");
  out.print(now);
  histPrintUtc(out);
  out.print(",\"s\":{");
  for (uint8_t s = 0; s < HS_N; s++) {
    uint16_t first = histFirst(s, now, false, 0);
    uint16_t cnt = histCount(s);
    uint16_t inWin = cnt - first;
    if (s) { out.print(','); }
    out.print('"'); out.print(HS_KEY[s]); out.print("\":{\"n\":"); out.print(inWin);
    out.print(",\"cap\":"); out.print(histCap(s));
    out.print(",\"iv\":"); out.print(s < SP_N ? sp[s].interval : (uint32_t)HIST_IMU_MS);
    out.print(",\"span\":"); out.print(inWin ? histT(s, cnt - 1) - histT(s, first) : 0);
    out.print(",\"age\":");
    if (inWin) { out.print(now - histT(s, cnt - 1)); } else { out.print(-1); }
    out.print('}');
  }
  out.print("}}");
}

void histPrintRow(Print& out, uint8_t s, uint16_t i) {
  out.print('[');
  switch (s) {
  case HS_TOF: {
    const HistTof& x = hTof.at(i);
    out.print(x.t); out.print(",[");
    for (uint8_t k = 0; k < 64; k++) { if (k) { out.print(','); } out.print(x.d[k]); }
    out.print(']');
    break;
  }
  case HS_AMG: {
    const HistAmg& x = hAmg.at(i);
    out.print(x.t); out.print(',');
    out.print((x.th & 0x07FF) * 0.0625 * ((x.th & 0x0800) ? -1.0 : 1.0), 4);
    out.print(",[");
    for (uint8_t k = 0; k < 64; k++) { if (k) { out.print(','); } out.print(x.px[k] * 0.25, 2); }
    out.print(']');
    break;
  }
  case HS_AS: {
    const HistAs& x = hAs.at(i);
    uint32_t maxc = (uint32_t)(AS7341_ATIME_VAL + 1) * (AS7341_ASTEP_VAL + 1);
    if (maxc > 65535) { maxc = 65535; }
    bool sat = false;
    out.print(x.t); out.print(','); out.print(x.g);
    for (uint8_t k = 0; k < 10; k++) { out.print(','); out.print(x.c[k]); if (x.c[k] >= maxc) { sat = true; } }
    out.print(','); out.print(sat ? 1 : 0);
    break;
  }
  case HS_RAD: {
    const HistRad& x = hRad.at(i);
    int mode = (x.st >> 1) & 1;
    out.print(x.t); out.print(','); out.print(mode); out.print(','); out.print(x.st & 1);
    if (mode == 0) {
      out.print(','); out.print(x.res[0] & 1); out.print(",null,null,null,null");
    } else {
      out.print(",null,"); out.print(x.res[0]);
      if (x.res[0] == 1) {
        int16_t rng = (int16_t)(x.res[1] | (x.res[2] << 8));
        int16_t spd = (int16_t)(x.res[3] | (x.res[4] << 8));
        out.print(','); out.print(rng / 100.0, 2);
        out.print(','); out.print(spd / 100.0, 2);
        out.print(','); out.print((uint16_t)(x.res[5] | (x.res[6] << 8)));
      } else {
        out.print(",null,null,null");
      }
    }
    break;
  }
  default: {
    const HistImu& x = hImu.at(i);
    const uint8_t dp[9] = {2, 2, 2, 1, 1, 1, 4, 4, 4};
    out.print(x.t);
    for (uint8_t k = 0; k < 9; k++) { out.print(','); out.print(x.f[k], dp[k]); }
    for (uint8_t k = 0; k < 3; k++) { out.print(','); out.print(x.m[k]); }
    break;
  }
  }
  out.print(']');
}

const char* const HS_COLS[HS_N] = {
  "[\"t\",\"d\"]",
  "[\"t\",\"th\",\"t64\"]",
  "[\"t\",\"g\",\"F1\",\"F2\",\"F3\",\"F4\",\"F5\",\"F6\",\"F7\",\"F8\",\"clr\",\"nir\",\"sat\"]",
  "[\"t\",\"mode\",\"run\",\"pres\",\"n\",\"range\",\"speed\",\"energy\"]",
  "[\"t\",\"r\",\"p\",\"y\",\"ax\",\"ay\",\"az\",\"gx\",\"gy\",\"gz\",\"mx\",\"my\",\"mz\"]",
};

// maxN 0 = no limit.
void histPrintRows(Print& out, uint8_t s, bool hasSince, uint32_t since, uint16_t maxN) {
  uint32_t now = millis();
  uint16_t first = histFirst(s, now, hasSince, since);
  uint16_t cnt = histCount(s);
  uint16_t k = cnt - first;
  bool more = maxN && k > maxN;
  if (more) { k = maxN; }
  out.print("{\"T\":");
  out.print(FEEDBACK_SENSOR_HIST);
  out.print(",\"s\":\""); out.print(HS_KEY[s]);
  out.print("\",\"now\":"); out.print(now);
  histPrintUtc(out);
  out.print(",\"cols\":"); out.print(HS_COLS[s]);
  out.print(",\"n\":"); out.print(k);
  out.print(",\"more\":"); out.print(more ? 1 : 0);
  out.print(",\"rows\":[");
  for (uint16_t i = 0; i < k; i++) {
    if (i) { out.print(','); }
    histPrintRow(out, s, first + i);
  }
  out.print("]}");
}

// Writes the reply for the request in histReq (summary when s < 0).
void histWrite(Print& out) {
  if (histReq.s < 0) { histPrintSummary(out); }
  else { histPrintRows(out, histReq.s, histReq.hasSince, histReq.since, histReq.n); }
}

void histCmd(JsonDocument& cmd) {
  histReq = {false, -1, 0, 0, false};
  if ((cmd["clr"] | 0) != 0) { histClear(); }
  if (cmd["s"].is<const char*>()) {
    const char* name = cmd["s"];
    for (uint8_t s = 0; s < HS_N; s++) { if (strcmp(name, HS_KEY[s]) == 0) { histReq.s = s; } }
    if (histReq.s < 0) {
      projReply("{\"T\":" + String(FEEDBACK_SENSOR_HIST) + ",\"ok\":0,\"err\":\"unknown sensor\"}");
      return;
    }
  }
  if (cmd["since"].is<long>() || cmd["since"].is<unsigned long>()) {
    histReq.hasSince = true;
    histReq.since = cmd["since"].as<unsigned long>();
  }
  long n = cmd["n"] | 0L;
  if (n < 0) { n = 0; }
  if (n > 65535) { n = 65535; }
  histReq.n = (uint16_t)n;
  if (projHttp) {                    // streamed by the /js handler once this returns
    histReq.pending = true;
    return;
  }
  if (histReq.s >= 0 && histReq.n == 0) { histReq.n = HS_SERIAL_N[histReq.s]; }
  histWrite(Serial);
  Serial.println();
}
