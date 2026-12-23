#include "web_page.h"

// Create AsyncWebServer object on port 80
WebServer server(80);

// project: send_P, not send: send() first copies the 50 kB page into a String on the heap, which left about 4.5 kB
// free (2026-12-23). send_P writes it straight from flash.
void handleRoot(){
  server.send_P(200, "text/html", index_html); //Send web page
}

// project: chunked body for the replies that are printed, not built in memory: the T:158 sensor history, the
// T:161 event log, a T:162 crash record (proj_reply.h, projStream).
class HttpChunkOut : public Print {
 public:
  size_t write(uint8_t c) override {
    buf[len++] = c;
    if (len == sizeof(buf)) { push(); }
    return 1;
  }
  size_t write(const uint8_t* p, size_t n) override {
    size_t left = n;
    while (left) {
      size_t k = sizeof(buf) - len;
      if (k > left) { k = left; }
      memcpy(buf + len, p, k);
      len += k; p += k; left -= k;
      if (len == sizeof(buf)) { push(); }
    }
    return n;
  }
  void push() {
    if (len) { server.sendContent((const char*)buf, len); len = 0; }
  }
 private:
  uint8_t buf[1024];
  size_t len = 0;
};
HttpChunkOut httpChunkOut;

// project: the reply of a /js command as ONE TCP write, header and body together. WebServer::send() writes the
// header and the body separately; the second small segment can then sit behind the first one's acknowledgement
// (Nagle on this side, delayed ACK on the other), which showed as tens of ms on some round trips. The header is
// the one send(200, "text/plane", body) produces ("plane" is the vendor's spelling; hosts may rely on it).
// The body is always in replyBuf, which has REPLY_HEAD_ROOM bytes in front of it for the header (proj_reply.h).
uint32_t httpBadLogAt = 0;

void httpSendOne(size_t n) {
  WiFiClient client = server.client();
  client.setNoDelay(true);
  char head[REPLY_HEAD_ROOM];
  int h = snprintf(head, sizeof(head), "HTTP/1.1 200 OK\r\nContent-Type: text/plane\r\nContent-Length: %u\r\n"
                                       "Connection: close\r\n\r\n", (unsigned)n);
  memcpy(replyBuf - h, head, (size_t)h);
  client.write((const uint8_t*)(replyBuf - h), (size_t)h + n);
}

void handleJs() {
  jsonInfoHttp.clear();   // project: a command that sets no reply returns null, not a stale one (boot mission)
  replyLen = 0;
  projStreamFn = nullptr;
  DeserializationError err = deserializeJson(jsonCmdReceive, server.arg(0));
  if (err == DeserializationError::Ok) {
    projHttp = true;
    cmdSrcNext = SRC_HTTP;
    jsonCmdReceiveHandler();
    projHttp = false;
  } else {                // answered with "null", as the vendor code does; now also counted and logged
    httpBad++;
    if (logEvery(httpBadLogAt, 5000)) { rlog(LOG_W, "http: /js argument is not JSON (%s)", err.c_str()); }
  }

  if (projStreamFn) {     // a printed reply: T:158, T:161, T:162
    ProjStreamFn fn = projStreamFn;
    projStreamFn = nullptr;
    server.client().setNoDelay(true);
    server.setContentLength(CONTENT_LENGTH_UNKNOWN);
    server.send(200, "text/plain", "");
    fn(httpChunkOut);
    httpChunkOut.push();
    server.sendContent("");
  } else if (replyLen > 0) {
    httpSendOne(replyLen);
  } else {                // a vendor command: its reply, if any, is in jsonInfoHttp
    size_t n = measureJson(jsonInfoHttp);
    if (n < REPLY_BUF_BYTES) {
      serializeJson(jsonInfoHttp, replyBuf, REPLY_BUF_BYTES);
      httpSendOne(n);
    } else {
      serializeJson(jsonInfoHttp, jsonFeedbackWeb);
      server.send(200, "text/plane", jsonFeedbackWeb);
      jsonFeedbackWeb = "";
    }
  }
  replyLen = 0;
  jsonInfoHttp.clear();
  jsonCmdReceive.clear();
}

// project: GET /coredump?sig=<hex>: the raw ESP-IDF core dump from flash (an ELF file), for firmware/tools/crash.py.
// Signed and home network only, see diag.h.
void handleCoredump() {
  const char* err = nullptr;
  size_t addr = 0, size = 0;
  uint32_t crc = 0;
  const esp_partition_t* part = crashDumpPart();
  if (!crashSigOk(server.arg("sig").c_str(), err)) {
  } else if (WiFi.status() != WL_CONNECTED || server.client().localIP() != WiFi.localIP()) {
    err = "only over the home network, not the rover's own access point";
  } else if (otaMoving()) {
    err = "wheels are driven: stop first";
  } else if (!part || !crashDumpInfo(addr, size, crc)) {
    err = "no core dump in flash";
  }
  if (err) {
    rlog(LOG_W, "coredump refused: %s", err);
    server.send(403, "application/json", String("{\"T\":1021,\"ok\":0,\"err\":\"") + err + "\"}");
    return;
  }
  rlog(LOG_I, "coredump: sending %u bytes", (unsigned)size);
  server.setContentLength(size);
  server.send(200, "application/octet-stream", "");
  WiFiClient client = server.client();
  size_t off = addr - part->address, left = size;
  while (left && client.connected()) {
    size_t k = left > sizeof(replyStore) ? sizeof(replyStore) : left;   // the reply buffer is free here
    if (esp_partition_read(part, off, replyStore, k) != ESP_OK) { break; }
    if (client.write((const uint8_t*)replyStore, k) != k) { break; }
    off += k;
    left -= k;
    guardAlive();
  }
}

void webCtrlServer(){
  server.on("/", handleRoot);

  server.on("/js", handleJs);

  server.on("/coredump", HTTP_GET, handleCoredump);

  otaRegister(server);   // project: POST /update, firmware over Wi-Fi (ota_update.h)

  // Start server
  server.enableDelay(loopNap);   // project: no 1 ms sleep per loop() pass, see loopNapSet() below
  server.begin();
  Serial.println("Server Starts.");
}

void initHttpWebServer(){
  webCtrlServer();
}

// project: WebServer::handleClient() sleeps 1 ms whenever no client is waiting (its _nullDelay, on by default).
// That sleep was most of a loop() pass: 0.73 of 1.19 ms on average (2026-12-22). It is off from boot
// (webCtrlServer() below); {"T":160,"nap":1} puts it back for this boot (diag.h). Measured 2026-12-23: about 7350
// passes a second idle against 930, and no difference in current that could be seen (187 mA either way).
void loopNapSet(bool on) {
  loopNap = on;
  server.enableDelay(on);
}

// project: one pass of the web server, from the loop table (wave_rover.ino).
void httpLoop() {
  server.handleClient();
}
