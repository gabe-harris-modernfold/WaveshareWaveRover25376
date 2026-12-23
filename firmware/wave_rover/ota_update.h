// Firmware update over Wi-Fi (OTA). Project addition, see CHANGES.md and firmware/README.md.
//
// The PC tool (firmware/tools/ota.py) sends a new image to POST /update on the existing port-80 web server. The image
// goes into the app slot that is not running (default partition table: app0/app1, 1.25 MB each), so a cut transfer
// or a refused image leaves the running firmware untouched.
//
// Who may update: a 32-byte key, set once over USB serial ({"T":157,"key":"<64 hex>"}, refused from HTTP, ESP-NOW and
// missions) and kept in NVS namespace "ota" (wiped by T:604). Each upload is signed with it:
//   sig = HMAC-SHA256(key, "wave-rover-ota1|" + nonce + "|" + len + "|" + sha + "|" + low)
// nonce: 32 hex from {"T":157,"nonce":1}, single use, 120 s; len: image bytes; sha: SHA-256 of the image (hex);
// low: 1 lets it run below OTA_MIN_V. The signature is checked before anything is written; the SHA-256 is checked
// over the received bytes before the new slot is made bootable. Uploads are accepted only on the home-network (STA)
// address: the rover's own access point (UGV) has the published vendor password.
//
// Before writing, the motors are stopped. An update is refused while the wheels are being driven (stop first) and,
// unless low=1, below OTA_MIN_V on the INA219 (USB-only power reads ~0.6 V: use flash.ps1 there). The upload blocks
// loop() for its 10-30 s, so the 3 s heartbeat stop cannot run meanwhile; hence the stop.
//
// Rollback: verifyRollbackLater() keeps the core from accepting a new image at boot. A freshly updated build stays
// "pending" until the PC tool confirms it ({"T":157,"ok":1}) or the STA link has been up for OTA_STA_GOOD_MS. If it
// resets before then (crash, watchdog, power cycle), the bootloader starts the previous build; if it is still
// pending after OTA_PENDING_MAX_MS (never reached the home network), it rolls itself back.
//
// {"T":157}                  status
// {"T":157,"nonce":1}        status plus a fresh nonce
// {"T":157,"ok":1}           accept the running build now (ends a pending rollback window)
// {"T":157,"key":"<64 hex>"} set the update key (USB serial only); {"T":157,"key":""} removes it (updates off)
// Reply: {"T":1016,"ok":1,"build":"5ef9535+","elf":"<16 hex>","part":"app0",
//         "state":"valid","key":1,"sta":1,"slot":1310720,"size":1084032,"last":"","up":42,"nonce":"<32 hex>"}
//   build: git commit at build time ("+" = uncommitted edits in firmware/wave_rover); elf: start of the ELF SHA-256
//   (ota.py compares it with the build it sent); part: running slot; state: valid / pending / new / undef;
//   slot: bytes one image may have; size: running image bytes; last: result of the last upload this boot;
//   up: seconds since boot.
// Errors: {"T":1016,"ok":0,"err":"..."}; nothing changes.

#include <Preferences.h>
#include <Update.h>
#include "esp_ota_ops.h"
#include "esp_partition.h"
#include "mbedtls/md.h"

#if __has_include("build_id.h")
#include "build_id.h"   // written by firmware/tools/build.ps1, git-ignored
#endif
#ifndef BUILD_ID
#define BUILD_ID "unknown"
#endif

#define FEEDBACK_OTA 1016
const float OTA_MIN_V = 10.0;                     // battery floor for an update (UPS cuts out near 9 V)
const unsigned long OTA_NONCE_MS = 120000;
const unsigned long OTA_STA_GOOD_MS = 30000;      // STA up this long accepts a pending build
const unsigned long OTA_PENDING_MAX_MS = 180000;  // still pending after this: roll back

uint8_t otaKey[32];
bool otaKeySet = false;
char otaNonce[33] = "";
unsigned long otaNonceAt = 0;
String otaLast = "";

bool otaPending = false;            // this build is on trial (rollback armed)
unsigned long otaStaSince = 0;      // millis() the STA link came up, 0 while down

// one upload in progress
bool otaWriting = false;
String otaErr = "";
size_t otaLen = 0, otaGot = 0;
uint8_t otaShaWant[32];
mbedtls_md_context_t otaShaCtx;
bool otaShaOpen = false;

WebServer* otaSrv = nullptr;

bool otaFromSerial = false;   // set by serialCtrl() for the line it is about to run; taken (and cleared) by
                              // jsonCmdReceiveHandler(), so steps of a mission that line plays do not inherit it


// Arduino core hook: we decide when a new image is good (see otaLoop), not initArduino().
extern "C" bool verifyRollbackLater() { return true; }


static int otaHexVal(char c) {
  if (c >= '0' && c <= '9') { return c - '0'; }
  if (c >= 'a' && c <= 'f') { return c - 'a' + 10; }
  if (c >= 'A' && c <= 'F') { return c - 'A' + 10; }
  return -1;
}

static bool otaHexDecode(const char* s, uint8_t* out, size_t n) {
  if (!s || strlen(s) != n * 2) { return false; }
  for (size_t i = 0; i < n; i++) {
    int a = otaHexVal(s[2 * i]), b = otaHexVal(s[2 * i + 1]);
    if (a < 0 || b < 0) { return false; }
    out[i] = (uint8_t)(a * 16 + b);
  }
  return true;
}

static void otaHexEncode(const uint8_t* in, size_t n, char* out) {
  static const char* d = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) { out[2 * i] = d[in[i] >> 4]; out[2 * i + 1] = d[in[i] & 15]; }
  out[2 * n] = 0;
}

static bool otaSameBytes(const uint8_t* a, const uint8_t* b, size_t n) {   // constant time
  uint8_t x = 0;
  for (size_t i = 0; i < n; i++) { x |= a[i] ^ b[i]; }
  return x == 0;
}


void otaLoadKey() {
  Preferences p;
  otaKeySet = false;
  if (p.begin("ota", true)) {
    otaKeySet = p.getBytes("key", otaKey, sizeof(otaKey)) == sizeof(otaKey);
    p.end();
  }
}


const char* otaStateName() {
  esp_ota_img_states_t st;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) != ESP_OK) { return "undef"; }
  switch (st) {
  case ESP_OTA_IMG_VALID:          return "valid";
  case ESP_OTA_IMG_PENDING_VERIFY: return "pending";
  case ESP_OTA_IMG_NEW:            return "new";
  case ESP_OTA_IMG_INVALID:        return "invalid";
  case ESP_OTA_IMG_ABORTED:        return "aborted";
  default:                         return "undef";
  }
}


void otaReply(bool withNonce) {
  StaticJsonDocument<448> doc;
  doc["T"] = FEEDBACK_OTA;
  doc["ok"] = 1;
  doc["build"] = BUILD_ID;
  char elf[17];
  esp_ota_get_app_elf_sha256(elf, sizeof(elf));
  doc["elf"] = elf;
  const esp_partition_t* run = esp_ota_get_running_partition();
  doc["part"] = run ? run->label : "?";
  doc["state"] = otaStateName();
  doc["key"] = otaKeySet ? 1 : 0;
  doc["sta"] = WiFi.status() == WL_CONNECTED ? 1 : 0;
  const esp_partition_t* next = esp_ota_get_next_update_partition(NULL);
  doc["slot"] = next ? next->size : 0;
  doc["size"] = ESP.getSketchSize();
  doc["last"] = otaLast;
  doc["up"] = millis() / 1000;
  if (withNonce) {
    uint8_t r[16];
    esp_fill_random(r, sizeof(r));
    otaHexEncode(r, sizeof(r), otaNonce);
    otaNonceAt = millis();
    doc["nonce"] = otaNonce;
  }
  projReply(doc);
}


void otaError(const char* err) {
  StaticJsonDocument<128> doc;
  doc["T"] = FEEDBACK_OTA;
  doc["ok"] = 0;
  doc["err"] = err;
  projReply(doc);
}


void otaAccept() {
  if (otaPending) {
    esp_ota_mark_app_valid_cancel_rollback();
    otaPending = false;
    rlog(LOG_I, "update: build %s accepted", BUILD_ID);
  }
}


void otaCmd(JsonDocument& cmd, bool fromSerial) {
  if (cmd.containsKey("key")) {
    if (!fromSerial) { otaError("key can only be set over USB serial"); return; }
    const char* k = cmd["key"] | "";
    Preferences p;
    if (!p.begin("ota", false)) { otaError("nvs"); return; }
    if (k[0] == 0) {
      p.remove("key");
      p.end();
      otaKeySet = false;
    } else {
      uint8_t nk[32];
      if (!otaHexDecode(k, nk, sizeof(nk))) { p.end(); otaError("key must be 64 hex digits"); return; }
      p.putBytes("key", nk, sizeof(nk));
      p.end();
      otaLoadKey();
      if (!otaKeySet) { otaError("key not saved"); return; }
    }
    otaNonce[0] = 0;
  }
  if ((cmd["ok"] | 0) == 1) { otaAccept(); }
  otaReply((cmd["nonce"] | 0) == 1);
}


bool otaMoving() {   // a drive command is still in force and a wheel has PWM on it
  return !heartbeatStopFlag && (emoPwmL != 0 || emoPwmR != 0);
}


bool otaCheckSig(String& err) {
  if (!otaKeySet) { err = "no key: set one over USB first (ota.py setkey)"; return false; }
  if (otaNonce[0] == 0 || millis() - otaNonceAt > OTA_NONCE_MS) { err = "no fresh nonce"; otaNonce[0] = 0; return false; }
  String nonce = otaNonce;
  otaNonce[0] = 0;   // single use, whatever happens next
  String len = otaSrv->arg("len"), sha = otaSrv->arg("sha"), sig = otaSrv->arg("sig"), low = otaSrv->arg("low");
  if (low != "1") { low = "0"; }
  uint8_t want[32];
  if (!otaHexDecode(sig.c_str(), want, sizeof(want))) { err = "bad sig"; return false; }
  String msg = "wave-rover-ota1|" + nonce + "|" + len + "|" + sha + "|" + low;
  uint8_t got[32];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), otaKey, sizeof(otaKey),
                  (const uint8_t*)msg.c_str(), msg.length(), got);
  if (!otaSameBytes(got, want, sizeof(got))) { err = "signature does not match the key"; return false; }
  if (!otaHexDecode(sha.c_str(), otaShaWant, sizeof(otaShaWant))) { err = "bad sha"; return false; }
  long n = len.toInt();
  const esp_partition_t* next = esp_ota_get_next_update_partition(NULL);
  if (!next) { err = "no update slot (partition table)"; return false; }
  if (n <= 0 || (size_t)n > next->size) { err = "image does not fit the slot"; return false; }
  otaLen = (size_t)n;
  if (WiFi.status() != WL_CONNECTED || otaSrv->client().localIP() != WiFi.localIP()) {
    err = "only over the home network, not the rover's own access point"; return false;
  }
  if (otaMoving()) { err = "wheels are driven: stop first"; return false; }
  if (inaOff) { inaPower(true); }   // the update reboots the board anyway
  inaDataUpdate();
  if (low != "1" && loadVoltage_V < OTA_MIN_V) {
    err = "battery " + String(loadVoltage_V, 2) + " V below " + String(OTA_MIN_V, 1) + " V"; return false;
  }
  return true;
}


void otaShaClose() {
  if (otaShaOpen) { mbedtls_md_free(&otaShaCtx); otaShaOpen = false; }
}


void otaFail(const String& err) {
  rlog(LOG_W, "update failed: %s", err.c_str());
  if (otaWriting) { Update.abort(); }
  otaWriting = false;
  otaShaClose();
  if (otaErr.length() == 0) { otaErr = err; }
}


void otaUpload() {   // WebServer upload callback, once per chunk
  HTTPUpload& up = otaSrv->upload();
  if (up.status == UPLOAD_FILE_START) {
    otaWriting = false;
    otaErr = "";
    otaGot = 0;
    String err;
    if (!otaCheckSig(err)) { otaErr = err; return; }
    setGoalSpeed(0, 0);           // stop before loop() stalls for the transfer
    heartbeatStopFlag = true;
    mbedtls_md_init(&otaShaCtx);
    otaShaOpen = true;
    if (mbedtls_md_setup(&otaShaCtx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 0) != 0 ||
        mbedtls_md_starts(&otaShaCtx) != 0) { otaFail("sha init"); return; }
    if (!Update.begin(otaLen, U_FLASH)) { otaFail(String("begin: ") + Update.errorString()); return; }
    otaWriting = true;
    rlog(LOG_I, "update: upload started, %u bytes", (unsigned)otaLen);
    Serial.println("{\"T\":1016,\"ok\":1,\"msg\":\"update started\"}");
  } else if (up.status == UPLOAD_FILE_WRITE) {
    if (!otaWriting) { return; }
    guardAlive();   // loop() waits for the whole upload: not a stuck loop() (guard.h)
    otaGot += up.currentSize;
    if (otaGot > otaLen) { otaFail("more bytes than len"); return; }
    mbedtls_md_update(&otaShaCtx, up.buf, up.currentSize);
    if (Update.write(up.buf, up.currentSize) != up.currentSize) { otaFail(String("write: ") + Update.errorString()); }
  } else if (up.status == UPLOAD_FILE_END) {
    if (!otaWriting) { return; }
    uint8_t got[32];
    mbedtls_md_finish(&otaShaCtx, got);
    otaShaClose();
    if (otaGot != otaLen) { otaFail("short image"); return; }
    if (!otaSameBytes(got, otaShaWant, sizeof(got))) { otaFail("sha-256 mismatch"); return; }
    if (!Update.end(false)) { otaFail(String("end: ") + Update.errorString()); return; }
    otaWriting = false;   // done: the new slot is set to boot
  } else if (up.status == UPLOAD_FILE_ABORTED) {
    otaFail("upload cut off");
  }
}


void otaDone() {   // WebServer handler, after the whole request
  bool ok = otaErr.length() == 0 && !otaWriting && otaGot == otaLen && otaLen > 0;
  if (otaWriting) { otaFail("no file part"); ok = false; }
  if (!ok && otaErr.length() == 0) { otaErr = "no image received"; }
  otaLast = ok ? "ok" : otaErr;
  StaticJsonDocument<192> doc;
  doc["T"] = FEEDBACK_OTA;
  doc["ok"] = ok ? 1 : 0;
  if (ok) { doc["msg"] = "rebooting"; doc["bytes"] = otaGot; } else { doc["err"] = otaErr; }
  String body;
  serializeJson(doc, body);
  Serial.println(body);
  otaSrv->send(ok ? 200 : 400, "application/json", body);
  otaLen = 0;
  otaGot = 0;
  if (ok) {
    otaSrv->client().stop();
    rlog(LOG_I, "update: image written, restarting into it");
    bbMarkRestart(BB_WHY_OTA);
    delay(300);
    ESP.restart();
  }
}


void otaRegister(WebServer& srv) {
  otaSrv = &srv;
  srv.on("/update", HTTP_POST, otaDone, otaUpload);
}


void otaSetup() {
  otaLoadKey();
  esp_ota_img_states_t st;
  otaPending = esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK &&
               st == ESP_OTA_IMG_PENDING_VERIFY;
  if (otaPending) {
    rlog(LOG_I, "update: new build %s on trial", BUILD_ID);
    Serial.println("{\"T\":1016,\"ok\":1,\"msg\":\"new build on trial\"}");
  }
}


void otaLoop() {
  if (!otaPending) { return; }
  unsigned long now = millis();
  if (WiFi.status() == WL_CONNECTED) {
    if (otaStaSince == 0) { otaStaSince = now ? now : 1; }
    if (now - otaStaSince >= OTA_STA_GOOD_MS) { otaAccept(); return; }
  } else {
    otaStaSince = 0;
  }
  if (now >= OTA_PENDING_MAX_MS) {
    Serial.println("{\"T\":1016,\"ok\":0,\"err\":\"new build never reached the home network: rolling back\"}");
    setGoalSpeed(0, 0);
    rlog(LOG_E, "update: build %s never reached the home network, rolling back", BUILD_ID);
    bbMarkRestart(BB_WHY_ROLLBACK);
    delay(100);
    esp_ota_mark_app_invalid_rollback_and_reboot();
  }
}
