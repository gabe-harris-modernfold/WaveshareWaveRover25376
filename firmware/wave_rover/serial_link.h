// The serial line's speed, {"T":163} -> T:1022. Project addition, see CHANGES.md and baud_trial.h (the rules).
//
// For a host on the UART (the Pi Zero 2 W on the 40-pin header, or USB). At 115200 baud the line carries 11.5 kB/s:
// a T:1002 IMU frame (about 195 bytes) takes 17 ms and a T:1001 frame with a thermal picture (about 460 bytes)
// 40 ms, which is what sets the round trip and the stream rate. At 921600 baud they take 2.1 ms and 5 ms.
//
//   {"T":163}                              report
//   {"T":163,"baud":921600}                answer at the present speed, then switch; trial of 3 s
//   {"T":163,"baud":921600,"trial":1000}   trial time in ms (300..30000)
//   {"T":163,"baud":115200}                back to the boot speed, no trial
//
// Reply: {"T":1022,"baud":921600,"was":115200,"trial":3000,"boot":115200,"rates":[...]}. "baud" is the speed in
// force once the reply has gone out, "trial" the ms left in which a JSON line must arrive at that speed (0: none),
// "err" names a speed that is not on the list. The speed is not stored: every boot starts at 115200.
// The command also works over HTTP, which is how a line left at a speed nobody talks is looked at and put back.

#include "driver/uart.h"
#include "baud_trial.h"

void guardBeat();                  // guard.h, included later

BaudTrial serBaud = {BAUD_DEFAULT, BAUD_DEFAULT, 0, 0, 0, false};
#define SER_SWITCH_WAIT_MS 200     // how long a change of speed waits for queued bytes to leave at the old speed

// Bytes already queued go out at the old speed first (the answer to {"T":163} is among them). Bounded, so a full
// buffer at a slow speed cannot hold loop() long enough for the motor guard to cut in (guard.h, 300 ms).
void serBaudApply() {
  guardBeat();
  uart_wait_tx_done(UART_NUM_0, pdMS_TO_TICKS(SER_SWITCH_WAIT_MS));
  Serial.flush();
  Serial.updateBaudRate(serBaud.baud);
  guardBeat();
}

// Called from serialCtrl() on every pass, before it reads.
void serBaudTick() {
  uint32_t tried = serBaud.baud;
  if (!baudTrialExpired(serBaud, millis())) { return; }
  serBaudApply();
  rlog(LOG_W, "serial: no command came at %lu baud, back to %lu", (unsigned long)tried, (unsigned long)serBaud.baud);
}

// Called from serialCtrl() for every byte it reads.
void serBaudByte(uint8_t c) {
  uint32_t was = serBaud.baud;
  if (!baudTrialByte(serBaud, c, millis())) { return; }
  serBaudApply();
  rlog(LOG_W, "serial: bytes that are not text at %lu baud and no command, back to %lu",
       (unsigned long)was, (unsigned long)serBaud.baud);
}

void serBaudCmd(JsonDocument& cmd) {
  uint32_t now = millis();
  uint32_t was = serBaud.baud;
  bool change = false;
  JsonDocument doc;
  doc["T"] = FEEDBACK_SERIAL_LINK;
  if (cmd["baud"].is<long>()) {
    long want = cmd["baud"].as<long>();
    if (want <= 0 || !baudAllowed((uint32_t)want)) {
      doc["err"] = "baud not on the list";
    } else {
      change = baudTrialRequest(serBaud, (uint32_t)want, now, baudTrialClampMs(cmd["trial"] | 0L));
    }
  }
  doc["baud"] = serBaud.baud;
  doc["was"] = was;
  doc["trial"] = baudTrialLeft(serBaud, now);
  doc["boot"] = BAUD_DEFAULT;
  JsonArray rates = doc["rates"].to<JsonArray>();
  for (uint8_t i = 0; i < BAUD_RATE_N; i++) { rates.add(BAUD_RATES[i]); }
  projReply(doc);
  if (!change) { return; }
  serBaudApply();
  rlog(LOG_I, "serial: %lu baud (was %lu)%s", (unsigned long)serBaud.baud, (unsigned long)was,
       serBaud.trial ? ", on trial" : "");
}
