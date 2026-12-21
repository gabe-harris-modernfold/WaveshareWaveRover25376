#include "web_page.h"

// Create AsyncWebServer object on port 80
WebServer server(80);

void handleRoot(){
  server.send(200, "text/html", index_html); //Send web page
}

// project: chunked body for the T:158 sensor history (sensor_hist.h), too big to build as a JsonDocument.
class HttpChunkOut : public Print {
 public:
  size_t write(uint8_t c) override {
    buf[len++] = c;
    if (len == sizeof(buf)) { push(); }
    return 1;
  }
  size_t write(const uint8_t* p, size_t n) override {
    for (size_t i = 0; i < n; i++) { write(p[i]); }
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

void webCtrlServer(){
  server.on("/", handleRoot);

  server.on("/js", [](){
    String jsonCmdWebString = server.arg(0);
    jsonInfoHttp.clear();   // project: a command that sets no reply returns null, not a stale one (boot mission)
    deserializeJson(jsonCmdReceive, jsonCmdWebString);
    projHttp = true;
    jsonCmdReceiveHandler();
    projHttp = false;
    if (histReq.pending) {    // project: T:158 streams its reply here (sensor_hist.h)
      histReq.pending = false;
      server.setContentLength(CONTENT_LENGTH_UNKNOWN);
      server.send(200, "text/plain", "");
      histWrite(httpChunkOut);
      httpChunkOut.push();
      server.sendContent("");
      jsonInfoHttp.clear();
      jsonCmdReceive.clear();
      return;
    }
    serializeJson(jsonInfoHttp, jsonFeedbackWeb);
    server.send(200, "text/plane", jsonFeedbackWeb);
    jsonFeedbackWeb = "";
    jsonInfoHttp.clear();
    jsonCmdReceive.clear();
  });

  otaRegister(server);   // project: POST /update, firmware over Wi-Fi (ota_update.h)

  // Start server
  server.begin();
  Serial.println("Server Starts.");
}

void initHttpWebServer(){
  webCtrlServer();
}