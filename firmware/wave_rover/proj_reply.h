// Replies of the project commands (T:145..153). Project addition, see CHANGES.md.
// Each reply goes out as one JSON line on Serial and is also copied into jsonInfoHttp, so a command sent over HTTP
// (/js?json=...) gets the same reply as its body. The vendor commands fill jsonInfoHttp themselves.

void projReply(const String& line) {
  Serial.println(line);
  jsonInfoHttp.clear();
  deserializeJson(jsonInfoHttp, line);
}

void projReply(JsonDocument& doc) {
  serializeJson(doc, Serial);
  Serial.println();
  jsonInfoHttp.set(doc);
}
