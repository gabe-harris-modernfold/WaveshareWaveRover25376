// stock_boot: the stock v0.9 boot screens, drawn with the firmware's own oled_ctrl.h.
//
// The text sequence is transcribed from wave_rover.ino setup(). The pauses between steps
// are guesses (⚠️): on the board each pause is however long that init step takes; only
// the 1200 ms and 500 ms delays are in the source. After boot, loop() calls
// oledInfoUpdate() as the firmware loop does (voltage on line 3, every 10 s).
//
// Two things the replay shows about the stock firmware:
// - "Reset joint torque to ST_TORQUE_MAX" is 36 characters; a line holds 21, so it wraps
//   and the 4th text line falls off the 32-pixel panel.
// - "Bus servos: " + servoFeedback[..].status + ... adds bools to a const char*, which is
//   pointer arithmetic, not concatenation. With no arm (all false) it shows "Bus servos: ".
#ifdef OLED_SIM

static void stockBootStep(const char *line3, unsigned long pauseMs) {
  screenLine_2 = screenLine_3;
  screenLine_3 = line3;
  oled_update();
  delay(pauseMs);
}

static void stockBootSetup() {
  // init_oled() already ran: the simulator calls it where setup() does.
  screenLine_0 = "WAVE ROVER"; // mainType 1
  screenLine_1 = "version: 0.90";
  screenLine_2 = "starting...";
  screenLine_3 = "";
  oled_update();
  delay(1200);                                       // in the source
  delay(150);                                        // imu_init(), led_pin_init() (guess)
  stockBootStep("Initialize LittleFS", 300);         // initFS() (guess)
  stockBootStep("Initialize 12V-switch ctrl", 50);   // movtionPinInit() (guess)
  stockBootStep("Power up the servos", 500);         // delay(500) in the source
  stockBootStep("ServoCtrl init UART2TTL...", 100);  // (guess)
  stockBootStep("Bus servos status check...", 1000); // servo pings time out without an arm (guess)

  screenLine_2 = "Bus servos: "; // what the pointer arithmetic yields with every status false
  screenLine_3 = ">>> Moving to init pos...";
  oled_update();
  delay(800); // (guess)

  screenLine_3 = "Reset joint torque to ST_TORQUE_MAX";
  oled_update();
  delay(200);
  screenLine_3 = "WiFi init";
  oled_update();
  delay(1500); // (guess)
  screenLine_3 = "http & web init";
  oled_update();
  delay(100);
  screenLine_3 = "ESP-NOW init";
  oled_update();
  delay(100);
  screenLine_3 = "UGV started";
  oled_update();
  delay(50);

  // updateOledWifiInfo(): depends on the stored WiFi config; AP mode with the default
  // ap_ssid "UGV" shown here as an example.
  screenLine_0 = "AP:UGV";
  screenLine_1 = "ST: OFF";
  oled_update();
  screenLine_2 = String("MAC:") + "24:0A:C4:12:34:56"; // example address
  oled_update();
  lastTimeMillis = millis() - 10001; // so the first oledInfoUpdate() shows the voltage
}

static void stockBootLoop() { oledInfoUpdate(); }

OLED_SIM_SCENE(stock_boot, "Stock v0.9 boot screens, then the idle voltage line (firmware oled_ctrl.h)",
               stockBootSetup, stockBootLoop);
#endif
