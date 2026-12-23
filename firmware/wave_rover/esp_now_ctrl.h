const int MAX_FOLLOWERS = 10;  // Maximum number of follower devices

typedef struct struct_message {
  byte devCode;
  float base;
  float shoulder;
  float elbow;
  float hand;
  byte cmd;
  char message[210];
} struct_message;

struct_message espNowMessage;
struct_message espNowMegsRecv;
esp_now_peer_info_t peerInfo;

#define ESP_NOW_CHANNEL 0
#define ESP_NOW_ENCRYPT false

uint8_t thisDevMac[6];
uint8_t singleFollowerDev[6];


// input a mac[6]:{0xFF,0xFF,0xFF,0xFF,0xFF,0xFF}
// return String: "FF:FF:FF:FF:FF:FF"
String macToString(uint8_t mac[6]) {
  char macStr[18]; // 6 pairs of 2 characters + null terminator
  snprintf(macStr, sizeof(macStr), "%02X:%02X:%02X:%02X:%02X:%02X", 
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  return String(macStr);
}


void getThisDevMacAddress() {
  WiFi.macAddress(thisDevMac);

  thisMacStr = macToString(thisDevMac);

  jsonInfoHttp.clear();
  jsonInfoHttp["mac"] = thisMacStr;

  Serial.println(thisMacStr);
}


void changeEspNowMode(byte inputMode) {
  switch(inputMode) {
  case 0: espNowMode = inputMode;
    if (InfoPrint == 1) {Serial.println("esp-now mode: none");}
    screenLine_3 = "ESP-NOW: NONE";
    oled_update();

    jsonInfoHttp.clear();
    jsonInfoHttp["info"] = "esp-now mode: none";

    break;
  case 1: espNowMode = inputMode;
    espNowMessage.cmd = 0;
    if (InfoPrint == 1) {Serial.println("esp-now mode: flow-leader(group)");}
    screenLine_3 = "ESP-NOW: F-LEADER-B";
    oled_update();

    jsonInfoHttp.clear();
    jsonInfoHttp["info"] = "esp-now mode: flow-leader(group)";

    break;
  case 2: espNowMode = inputMode;
    espNowMessage.cmd = 0;
    if (InfoPrint == 1) {Serial.println("esp-now mode: flow-leader(single)");}
    screenLine_3 = "ESP-NOW: F-LEADER-S";
    oled_update();

    jsonInfoHttp.clear();
    jsonInfoHttp["info"] = "esp-now mode: flow-leader(single)";

    break;
  case 3: espNowMode = inputMode;
    if (InfoPrint == 1) {Serial.println("esp-now mode: follower");}
    screenLine_3 = "ESP-NOW: > FOLLOWER <";
    oled_update();

    jsonInfoHttp.clear();
    jsonInfoHttp["info"] = "esp-now mode: follower";

    break;
  }
}


// callback when data is sent
void OnDataSent(const uint8_t *mac_addr, esp_now_send_status_t status) {
  char macStr[18];
  // Serial.print("Packet to: ");
  // Copies the sender mac address to a string
  snprintf(macStr, sizeof(macStr), "%02x:%02x:%02x:%02x:%02x:%02x",
           mac_addr[0], mac_addr[1], mac_addr[2], mac_addr[3], mac_addr[4], mac_addr[5]);

  // project: this runs in the Wi-Fi task, so it no longer builds its line in jsonInfoHttp, which loop() owns.
  char line[112];
  snprintf(line, sizeof(line), "{\"T\":%d,\"mac\":\"%s\",\"status\":%d,\"megs\":\"%s\"}", CMD_ESP_NOW_SEND, macStr,
           status == ESP_NOW_SEND_SUCCESS ? 1 : 0, status == ESP_NOW_SEND_SUCCESS ? "Delivery Success" : "Delivery Fail");
  Serial.println(line);
}


void macStringToByteArray(const String& macString, uint8_t* byteArray) {
  for (int i = 0; i < 6; i++) {
    byteArray[i] = strtol(macString.substring(i * 3, i * 3 + 2).c_str(), NULL, 16);
  }
  return;
}


// project: ESP-NOW receive, in two halves (firmware defect F4). The callback runs in the Wi-Fi task; the vendor
// code parsed the message into jsonCmdReceive and ran the command right there, while loop() could be in the middle
// of another command on the same documents, and it copied a full struct whatever the length received. Now the
// callback only copies the message (as many bytes as arrived) into a small queue, and espNowLoop(), from loop(),
// does what the callback used to do. Message types 1 (run now) and 2 (run in loop()) are therefore the same.
#define ESPNOW_Q 4
struct EspNowIn { uint8_t mac[6]; struct_message msg; };
EspNowIn* espNowQ = nullptr;       // ESPNOW_Q entries, from the heap in initEspNow()
volatile uint8_t espNowQHead = 0, espNowQTail = 0;   // one writer (Wi-Fi task), one reader (loop())
volatile uint32_t espNowDropped = 0;
uint32_t espNowLogAt = 0;

void OnDataRecv(const unsigned char* mac, const unsigned char* incomingData, int len) {
  if (espNowMode != 3 || len <= 0 || !espNowQ){
    return;
  }
  uint8_t head = espNowQHead;
  uint8_t next = (head + 1) % ESPNOW_Q;
  if (next == espNowQTail) { espNowDropped++; return; }
  EspNowIn& in = espNowQ[head];
  memset(&in.msg, 0, sizeof(in.msg));
  memcpy(&in.msg, incomingData, (size_t)len < sizeof(in.msg) ? (size_t)len : sizeof(in.msg));
  in.msg.message[sizeof(in.msg.message) - 1] = 0;
  memcpy(in.mac, mac, 6);
  espNowQHead = next;
}

// Called every loop() pass: one received message.
void espNowLoop() {
  if (!espNowQ || espNowQTail == espNowQHead) { return; }
  EspNowIn& in = espNowQ[espNowQTail];
  const uint8_t* mac = in.mac;
  espNowMegsRecv = in.msg;
  espNowQTail = (espNowQTail + 1) % ESPNOW_Q;

  if (espNowMegsRecv.cmd == 3) {
    char macStr[18];
    snprintf(macStr, sizeof(macStr), "%02x:%02x:%02x:%02x:%02x:%02x",
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);

    jsonInfoHttp.clear();
    jsonInfoHttp["T"] = CMD_ESP_NOW_RECV;
    jsonInfoHttp["mac"] = macStr;
    jsonInfoHttp["megs"] = espNowMegsRecv.message;
    
    String getInfoJsonString;
    serializeJson(jsonInfoHttp, getInfoJsonString);
    Serial.println(getInfoJsonString);
  }

  if (!ctrlByBroadcast) {
    if (memcmp(mac, mac_whitelist_broadcast, 6) != 0) {
      return;
    }
  }

  switch(espNowMegsRecv.cmd) {
    case 0: {
      RoArmM2_allJointAbsCtrl(espNowMegsRecv.base,
                              espNowMegsRecv.shoulder,
                              espNowMegsRecv.elbow,
                              espNowMegsRecv.hand,
                              0,
                              0);break;
    }
    case 1:
    case 2: {
      DeserializationError err = deserializeJson(jsonCmdReceive, (const char*)espNowMegsRecv.message);
        if (err == DeserializationError::Ok) {
          if (logEvery(espNowLogAt, 30000)) {
            rlog(LOG_I, "espnow: command T:%d from %02x:%02x:%02x:%02x:%02x:%02x", jsonCmdReceive["T"] | 0,
                 mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
          }
          cmdSrcNext = SRC_ESPNOW;
          jsonCmdReceiveHandler();
        };break;
    }
  }
}


void initEspNow() {
  if (!espNowQ) { espNowQ = (EspNowIn*)calloc(ESPNOW_Q, sizeof(EspNowIn)); }
  if (!espNowQ) { rlog(LOG_E, "espnow: no memory for the receive queue, messages are dropped"); }
  if (esp_now_init() != ESP_OK) {
    // Serial.println("Error initializing ESP-NOW");
    jsonInfoHttp.clear();
    jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
    jsonInfoHttp["status"] = 2;
    jsonInfoHttp["megs"] = "Error initializing ESP-NOW";

    String getInfoJsonString;
    serializeJson(jsonInfoHttp, getInfoJsonString);
    Serial.println(getInfoJsonString);
    return;
  }

  // register esp-now sending call back function.
  esp_now_register_send_cb(OnDataSent);

  // register esp-now receving call back function.
  esp_now_register_recv_cb(OnDataRecv);

  // register peer
  peerInfo.channel = ESP_NOW_CHANNEL;  
  peerInfo.encrypt = ESP_NOW_ENCRYPT;
}


void registerNewFollowerToPeer(String inputMac) {
  if (inputMac.length() != 17) {
    // Serial.println("invalid MAC address format.");
    jsonInfoHttp.clear();
    jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
    jsonInfoHttp["status"] = 3;
    jsonInfoHttp["megs"] = "invalid MAC address format.";

    String getInfoJsonString;
    serializeJson(jsonInfoHttp, getInfoJsonString);
    Serial.println(getInfoJsonString);
    return;
  }

  uint8_t macArray[6];
  macStringToByteArray(inputMac, macArray);
  for (int i = 0; i < 6; i++) {
    singleFollowerDev[i] = macArray[i];
  }
  memcpy(peerInfo.peer_addr, macArray, 6);
  if (esp_now_add_peer(&peerInfo) != ESP_OK) {
    // Serial.println("Failed to add peer: " + inputMac);
    jsonInfoHttp.clear();
    jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
    jsonInfoHttp["status"] = 4;
    jsonInfoHttp["megs"] = "Failed to add peer.";
    jsonInfoHttp["mac"] = inputMac;

    String getInfoJsonString;
    serializeJson(jsonInfoHttp, getInfoJsonString);
    Serial.println(getInfoJsonString);
    return;
  }
  // Serial.println("add peer: " + inputMac);
  jsonInfoHttp.clear();
  jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
  jsonInfoHttp["status"] = 5;
  jsonInfoHttp["megs"] = "add peer.";
  jsonInfoHttp["mac"] = inputMac;

  String getInfoJsonString;
  serializeJson(jsonInfoHttp, getInfoJsonString);
  Serial.println(getInfoJsonString);
}


void deleteFollower(String inputMac) {
  if (inputMac.length() != 17) {
    // Serial.println("invalid MAC address format.");
    jsonInfoHttp.clear();
    jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
    jsonInfoHttp["status"] = 3;
    jsonInfoHttp["megs"] = "invalid MAC address format.";

    String getInfoJsonString;
    serializeJson(jsonInfoHttp, getInfoJsonString);
    Serial.println(getInfoJsonString);
    return;
  }

  uint8_t macArray[6];
  macStringToByteArray(inputMac, macArray);
  esp_now_del_peer(macArray);

  jsonInfoHttp.clear();
  jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
  jsonInfoHttp["status"] = 6;
  jsonInfoHttp["megs"] = "delete peer.";
  jsonInfoHttp["mac"]  = inputMac;

  String getInfoJsonString;
  serializeJson(jsonInfoHttp, getInfoJsonString);
  Serial.println(getInfoJsonString);

  // if (InfoPrint == 1) {
  //   Serial.println("delete peer: " + inputMac);
  // }
}


void espNowGroupSend(byte devCodeIn, float bIn, float sIn, float eIn, float hIn, byte cmdIn, String messageIn) {
  espNowMessage.devCode  = devCodeIn;
  espNowMessage.base     = bIn;
  espNowMessage.shoulder = sIn;
  espNowMessage.elbow    = eIn;
  espNowMessage.hand     = hIn;
  espNowMessage.cmd      = cmdIn;
  strcpy(espNowMessage.message, messageIn.c_str());

  esp_err_t result = esp_now_send(0, (uint8_t *) &espNowMessage, sizeof(struct_message));
  // if (result == ESP_OK) {
  //   Serial.println("Sent with success");
  // }
  // else {
  //   Serial.println("Error sending the data");
  // }
  jsonInfoHttp.clear();
  jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
  jsonInfoHttp["status"] = (result == ESP_OK ? 8 : 7);
  jsonInfoHttp["megs"] = (result == ESP_OK ? "sent with success." : "error sending the data.");

  String getInfoJsonString;
  serializeJson(jsonInfoHttp, getInfoJsonString);
  Serial.println(getInfoJsonString);
}


void espNowSingleDevSend(String inputMac, byte devCodeIn, float bIn, float sIn, float eIn, float hIn, byte cmdIn, String messageIn){
  if (inputMac.length() != 17) {
    // Serial.println("invalid MAC address format.");
    jsonInfoHttp.clear();
    jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
    jsonInfoHttp["status"] = 3;
    jsonInfoHttp["megs"] = "invalid MAC address format.";

    String getInfoJsonString;
    serializeJson(jsonInfoHttp, getInfoJsonString);
    Serial.println(getInfoJsonString);
    return;
  }

  espNowMessage.devCode  = devCodeIn;
  espNowMessage.base     = bIn;
  espNowMessage.shoulder = sIn;
  espNowMessage.elbow    = eIn;
  espNowMessage.hand     = hIn;
  espNowMessage.cmd      = cmdIn;
  // espNowMessage.message  = messageIn;
  strcpy(espNowMessage.message, messageIn.c_str());

  uint8_t macArray[6];
  macStringToByteArray(inputMac, macArray);
  for (int i = 0; i < 6; i++) {
    singleFollowerDev[i] = macArray[i];
  }
  esp_err_t result = esp_now_send(
    macArray, 
    (uint8_t *) &espNowMessage,
    sizeof(struct_message));

  // if (result == ESP_OK) {
  //   Serial.println("Sent with success");
  // }
  // else {
  //   Serial.println("Error sending the data");
  // }
  jsonInfoHttp.clear();
  jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
  jsonInfoHttp["status"] = (result == ESP_OK ? 8 : 7);
  jsonInfoHttp["megs"] = (result == ESP_OK ? "sent with success." : "error sending the data.");

  String getInfoJsonString;
  serializeJson(jsonInfoHttp, getInfoJsonString);
  Serial.println(getInfoJsonString);
}


void espNowSingleDevFlowCtrl() {
  espNowMessage.base     = radB;
  espNowMessage.shoulder = radS;
  espNowMessage.elbow    = radE;
  espNowMessage.hand     = radG;

  esp_err_t result = esp_now_send(singleFollowerDev, 
                                  (uint8_t *) &espNowMessage,
                                  sizeof(struct_message));

  // if (result == ESP_OK) {
  //   Serial.println("Sent with success");
  // }
  // else {
  //   Serial.println("Error sending the data");
  // }
  jsonInfoHttp.clear();
  jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
  jsonInfoHttp["status"] = (result == ESP_OK ? 8 : 7);
  jsonInfoHttp["megs"] = (result == ESP_OK ? "sent with success." : "error sending the data.");

  String getInfoJsonString;
  serializeJson(jsonInfoHttp, getInfoJsonString);
  Serial.println(getInfoJsonString);
}


void espNowGroupDevsFlowCtrl() {
  espNowMessage.base     = radB;
  espNowMessage.shoulder = radS;
  espNowMessage.elbow    = radE;
  espNowMessage.hand     = radG;

  esp_err_t result = esp_now_send(0, (uint8_t *) &espNowMessage, sizeof(struct_message));
  // if (result == ESP_OK) {
  //   Serial.println("Sent with success");
  // }
  // else {
  //   Serial.println("Error sending the data");
  // }
  jsonInfoHttp.clear();
  jsonInfoHttp["T"] = CMD_ESP_NOW_SEND;
  jsonInfoHttp["status"] = (result == ESP_OK ? 8 : 7);
  jsonInfoHttp["megs"] = (result == ESP_OK ? "sent with success." : "error sending the data.");

  String getInfoJsonString;
  serializeJson(jsonInfoHttp, getInfoJsonString);
  Serial.println(getInfoJsonString);
}


void changeBroadcastMode(bool inputMode, String inputMac) {
  ctrlByBroadcast = inputMode;

  jsonInfoHttp.clear();
  jsonInfoHttp["mode"]  = inputMode;

  uint8_t macArray[6];
  macStringToByteArray(inputMac, macArray);
  for (int i = 0; i < 6; i++) {
    mac_whitelist_broadcast[i] = macArray[i];
  }

  if (InfoPrint == 1) {
    if (ctrlByBroadcast) {
      Serial.println("it can be ctrl by esp-now broadcast cmd.");
      jsonInfoHttp["info"] = "it can be ctrl by esp-now broadcast cmd.";
      jsonInfoHttp["leader mac"] = inputMac;
    } else {
      Serial.println("it won't be ctrl by esp-now broadcast cmd.");
      jsonInfoHttp["info"] = "it won't be ctrl by esp-now broadcast cmd, leader mac: "+inputMac;
    }
  }
}