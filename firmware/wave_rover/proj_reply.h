// Replies of the commands: serial line and HTTP body. Project addition, see CHANGES.md.
//
// A reply is serialised once, into replyBuf. It goes out as one JSON line on serial and, when the command came over
// HTTP (/js?json=...), the same bytes are the response body (http_server.h). The vendor commands that only fill
// jsonInfoHttp still work: the /js handler serialises that document when no reply was set.
//
// Serial never blocks loop() for an HTTP command: the serial copy of its reply is sent only if the transmit buffer
// has room for all of it (serDropped counts the copies left out). A reply to a command that came from serial always
// goes out whole, as before.
//
// Large replies (sensor history, the event log, a crash record) are not built in memory: the command hands
// projStream() a function that prints the reply. From serial it runs at once; from HTTP the /js handler runs it into
// a chunked body after the command returns.

// The static data segment of this sketch is nearly full (the sensor history takes most of it), so the buffer is no
// larger than the longest replies need (T:1001 with every sensor, T:1019 with the task list: about 1.2 kB; anything
// longer takes the slower path through jsonInfoHttp), and the HTTP header is put in the REPLY_HEAD_ROOM bytes in
// front of it rather than in a buffer of its own (http_server.h).
#define REPLY_BUF_BYTES 1792
#define REPLY_HEAD_ROOM 128

bool projHttp = false;              // the /js handler is running a command
char replyStore[REPLY_HEAD_ROOM + REPLY_BUF_BYTES];
char* const replyBuf = replyStore + REPLY_HEAD_ROOM;
size_t replyLen = 0;                // > 0: replyBuf holds the reply of the HTTP command being run
uint32_t serDropped = 0;            // serial copies of HTTP replies left out (buffer full)

typedef void (*ProjStreamFn)(Print& out);
ProjStreamFn projStreamFn = nullptr;

void wireLine(const char* s, size_t n) {
  if (projHttp && (size_t)Serial.availableForWrite() < n + 2) { serDropped++; return; }
  Serial.write((const uint8_t*)s, n);
  Serial.write((const uint8_t*)"\r\n", 2);
}

void projReply(const char* s, size_t n) {
  wireLine(s, n);
  if (!projHttp) { return; }
  if (n < REPLY_BUF_BYTES) {
    if (s != replyBuf) { memcpy(replyBuf, s, n); }
    replyBuf[n] = 0;
    replyLen = n;
  } else {                          // too long for the buffer: let the handler serialise it from the document
    replyLen = 0;
    jsonInfoHttp.clear();
    deserializeJson(jsonInfoHttp, s, n);
  }
}

void projReply(const String& line) { projReply(line.c_str(), line.length()); }
void projReply(const char* line) { projReply(line, strlen(line)); }

void projReply(JsonDocument& doc) {
  size_t n = measureJson(doc);
  if (n < REPLY_BUF_BYTES) {
    serializeJson(doc, replyBuf, REPLY_BUF_BYTES);
    wireLine(replyBuf, n);
    if (projHttp) { replyLen = n; }
    return;
  }
  if (!projHttp || (size_t)Serial.availableForWrite() >= n + 2) {
    serializeJson(doc, Serial);
    Serial.println();
  } else {
    serDropped++;
  }
  if (projHttp) {
    replyLen = 0;
    if (&doc != &jsonInfoHttp) { jsonInfoHttp.set(doc); }
  }
}

void projStream(ProjStreamFn fn) {
  if (projHttp) { projStreamFn = fn; return; }
  fn(Serial);
  Serial.println();
}
