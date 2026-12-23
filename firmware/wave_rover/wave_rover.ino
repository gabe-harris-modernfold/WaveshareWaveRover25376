#include <ArduinoJson.h>
StaticJsonDocument<256> jsonCmdReceive;
StaticJsonDocument<256> jsonInfoSend;
StaticJsonDocument<512> jsonInfoHttp;

// TaskHandle_t Pid_ctrl;

#include <SCServo.h>
#include <nvs_flash.h>
#include <esp_system.h>
#include <LittleFS.h>
#include <WiFi.h>
#include <WebServer.h>
#include <esp_now.h>
#include <nvs_flash.h>
#include <Adafruit_SSD1306.h>
#include <INA219_WE.h>
#include <ESP32Encoder.h>
#include <PID_v2.h>
#include <SimpleKalmanFilter.h>
#include <math.h>
#include <Adafruit_ICM20X.h>
#include <Adafruit_ICM20948.h>
#include <Adafruit_Sensor.h>


// functions for barrery info.
#include "battery_ctrl.h"

// functions for oled.
#include "oled_ctrl.h"

// config for ugv.
#include "ugv_config.h"

// functions for the leds of UGV.
#include "ugv_led_ctrl.h"

// functions for RoArm-M2 ctrl.
#include "RoArm-M2_module.h"

// functions for gimbal ctrl.
#include "gimbal_module.h"

// define json cmd.
#include "json_cmd.h"

// Replies of the commands: serial line and HTTP body, serialised once (project addition).
#include "proj_reply.h"

// Event log in RTC memory, kept over a reset, {"T":161} (project addition).
#include "rover_log.h"

// The serial line's speed, {"T":163}: a faster line for a host on the UART (project addition).
#include "serial_link.h"

// I2C bus scan, {"T":145} (project addition).
#include "i2c_scan.h"

// The on-board IMU chips at 400 kHz, the rest of the bus at 100 kHz (project addition).
#include "i2c_fast.h"

// functions for IMU ctrl.
#include "IMU_ctrl.h"

// functions for movtion ctrl. 
#include "movtion_module.h"

// functions for editing the files in flash.
#include "files_ctrl.h"

// Black box and crash records, {"T":162} (project addition).
#include "crash_box.h"

// Motor guard: the motion failsafe when loop() is not running (project addition).
#include "guard.h"

// loop() as a table of timed tasks (project addition).
#include "sched.h"

// advance functions for ugv ctrl.
#include "ugv_advance.h"

// functions for wifi ctrl.
#include "wifi_ctrl.h"

// functions for esp-now.
#include "esp_now_ctrl.h"

// SEN0628 ToF frame and JD RGB Eyes, {"T":146..148} (project addition).
#include "tof_eyes.h"

// AS7341 spectral sensor, {"T":149} (project addition).
#include "as7341.h"

// C4001 mmWave radar, {"T":150} (project addition).
#include "c4001.h"

// AMG8833 thermal array, {"T":151} (project addition).
#include "amg8833.h"

// background reads of the P1 sensors into T:1001, {"T":152} (project addition).
#include "sensor_poll.h"

// JD eyes emote engine: 20 animated emotes and auto emote, {"T":154} (project addition).
#include "eyes_emote_ctrl.h"

// wall-clock time: SNTP over the STA link, or set by the host, {"T":155} (project addition).
#include "ntp_time.h"

// sensors on or off, each in its own low-power mode, {"T":156} (project addition).
#include "sensor_sleep.h"

// firmware update over Wi-Fi, {"T":157} and POST /update (project addition).
#include "ota_update.h"

// 30 s history of each sensor in ring buffers, {"T":158} (project addition).
#include "sensor_hist.h"

// DFR0760 speech synthesis module on P1, {"T":159} (project addition).
#include "speech.h"

// Board health, event log and crash record commands, {"T":160..162} (project addition).
#include "diag.h"

// functions for uart json ctrl.
#include "uart_ctrl.h"

// functions for http & web server.
#include "http_server.h"


void moduleType_RoArmM2() {
  unsigned long curr_time = millis();
  if (curr_time - prev_time >= 10){
    constantHandle();
    prev_time = curr_time;
  }

  RoArmM2_getPosByServoFeedback();
  
  // esp-now flow ctrl as a flow-leader.
  switch(espNowMode) {
  case 1: espNowGroupDevsFlowCtrl();break;
  case 2: espNowSingleDevFlowCtrl();break;
  }

  if (InfoPrint == 2) {
    RoArmM2_infoFeedback();
  }
}


void moduleType_Gimbal() {
  getGimbalFeedback();
  gimbalSteady(steadyGoalY);
}


// ---- loop() (project: was one flat function; see sched.h)

void moduleLoop() {
  // read and compute the info of joints.
  switch (moduleType) {
  case 1: moduleType_RoArmM2();break;
  case 2: moduleType_Gimbal();break;
  }
}

void wheelsLoop() {
  getLeftSpeed();

  LeftPidControllerCompute();
  
  getRightSpeed();
  
  RightPidControllerCompute();
}

void eyesLoop() {
  eyesAnimTick();
  eyesEmoteLoop();
  sensorSleepLoop();      // the eyes' wind-down before sleep, {"T":156} (sensor_sleep.h)
}

void feedbackLoop() {
  if (imuStreamMs) {
    imuStream();          // project: pushed IMU frames first, they are the ones that age (ugv_advance.h)
  }
  if (baseFeedbackFlow) {
    baseInfoStream();
  }
}

// What loop() does, in order: name (for {"T":160} and crash records), function, period in ms (0 = every pass).
// Most functions pace themselves; the periods here are for the ones that used to run on every pass and need not.
LoopTask loopTasks[] = {
  {"serial",  serialCtrl,     0},
  {"http",    httpLoop,       0},
  {"module",  moduleLoop,     0},
  {"espnow",  espNowLoop,     0},     // commands received over ESP-NOW (esp_now_ctrl.h)
  {"wheels",  wheelsLoop,     10},
  {"guard",   guardLoop,      0},     // finishes a stop the motor guard made (guard.h)
  {"oled",    oledInfoUpdate, 500},
  {"imu",     updateIMUData,  IMU_PERIOD_MS},
  {"hist",    histImuTick,    0},     // IMU into the 30 s history every 100 ms (sensor_hist.h)
  {"sensors", sensorPoll,     0},     // background P1 sensor reads (sensor_poll.h)
  {"eyes",    eyesLoop,       0},
  {"time",    ntpTick,        250},   // starts SNTP once the STA link is up (ntp_time.h)
  {"ota",     otaLoop,        100},   // accepts a build on trial, or rolls it back (ota_update.h)
  {"speech",  speechLoop,     0},     // feeds queued text to the speech module (speech.h)
  {"feedbk",  feedbackLoop,   0},     // the {"T":131} streams: T:1001 frames, pushed IMU frames
  {"hbeat",   heartBeatCtrl,  0},
  {"power",   powerLoop,      1000},  // battery and temperature (diag.h)
  {"diag",    diagTick,       1000},  // black box, low heap / low battery warnings (diag.h)
  {"logecho", logEchoLoop,    0},     // event log lines to serial (rover_log.h)
};
const uint8_t LOOP_TASK_N = sizeof(loopTasks) / sizeof(loopTasks[0]);


void setup() {
  // project: big serial buffers, so printing does not block loop() (1 kB takes 87 ms at 115200 baud) and a burst
  // of commands is not lost while loop() is busy. Must be set before begin().
  Serial.setRxBufferSize(2048);
  Serial.setTxBufferSize(4096);
  Serial.begin(115200);
  Wire.begin(S_SDA, S_SCL);
  while(!Serial) {}
  serIdleRoom = Serial.availableForWrite();

  logSetup();             // project: event log, kept from before the reset (rover_log.h)
  bbSetup();              // project: why we booted; the last run's black box (crash_box.h)
  espTempC = temperatureRead();

  ina219_init();
  inaDataUpdate();

  // set mainType & moduleType.
  // mainType: 1.WAVE ROVER, 2.UGV02, 3.UGV01
  // moduleType: 0.Null, 1.RoArm, 2.PT
  mm_settings(mainType, moduleType);

  init_oled();
  if (mainType == 1) {
    screenLine_0 = "WAVE ROVER";
  } else if (mainType == 2) {
    screenLine_0 = "UGV";
  } else if (mainType == 3) {
    screenLine_0 = "UGV";
  } 
  
  screenLine_1 = "version: 0.90";
  screenLine_2 = "starting...";
  screenLine_3 = "";
  oled_update();

  delay(1200);

  // functions for IMU.
  imu_init();

  // functions for the leds on ugv.
  led_pin_init();

  // init the littleFS funcs in files_ctrl.h
  screenLine_2 = screenLine_3;
  screenLine_3 = "Initialize LittleFS";
  oled_update();
  if(InfoPrint == 1){Serial.println("Initialize LittleFS for Flash files ctrl.");}
  initFS();
  crashBootRecord();      // project: /crash/<n>.json if the last run ended in a crash (crash_box.h)

  // init the funcs in switch_module.h
  screenLine_2 = screenLine_3;
  screenLine_3 = "Initialize 12V-switch ctrl";
  oled_update();
  if(InfoPrint == 1){Serial.println("Initialize the pins used for 12V-switch ctrl.");}
  movtionPinInit();

  // servos power up
  screenLine_2 = screenLine_3;
  screenLine_3 = "Power up the servos";
  oled_update();
  if(InfoPrint == 1){Serial.println("Power up the servos.");}
  delay(500);
  
  // init servo ctrl functions.
  screenLine_2 = screenLine_3;
  screenLine_3 = "ServoCtrl init UART2TTL...";
  oled_update();
  if(InfoPrint == 1){Serial.println("ServoCtrl init UART2TTL...");}
  RoArmM2_servoInit();

  // project: with no arm or gimbal fitted (moduleType 0, the WAVE ROVER as built) the servo check, the move to the
  // init position and the torque reset are skipped. They found no servo, waited for each one anyway and made every
  // boot about 10 s longer (firmware defect F16).
  if (moduleType != 0) {
  // check the status of the servos.
  screenLine_2 = screenLine_3;
  screenLine_3 = "Bus servos status check...";
  oled_update();
  if(InfoPrint == 1){Serial.println("Bus servos status check...");}
  RoArmM2_initCheck(false);

  if(InfoPrint == 1 && RoArmM2_initCheckSucceed){
    Serial.println("All bus servos status checked.");
  }
  if(RoArmM2_initCheckSucceed) {
    screenLine_2 = "Bus servos: succeed";
  } else {
    screenLine_2 = "Bus servos: " + 
    servoFeedback[BASE_SERVO_ID - 11].status +
    servoFeedback[SHOULDER_DRIVING_SERVO_ID - 11].status +
    servoFeedback[SHOULDER_DRIVEN_SERVO_ID - 11].status +
    servoFeedback[ELBOW_SERVO_ID - 11].status +
    servoFeedback[GRIPPER_SERVO_ID - 11].status;
  }
  screenLine_3 = ">>> Moving to init pos...";
  oled_update();
  RoArmM2_resetPID();
  RoArmM2_moveInit();

  screenLine_3 = "Reset joint torque to ST_TORQUE_MAX";
  oled_update();
  if(InfoPrint == 1){Serial.println("Reset joint torque to ST_TORQUE_MAX.");}
  RoArmM2_dynamicAdaptation(0, ST_TORQUE_MAX, ST_TORQUE_MAX, ST_TORQUE_MAX, ST_TORQUE_MAX);
  } else {
    rlog(LOG_I, "no arm or gimbal set (module 0): servo start-up skipped");
  }

  screenLine_3 = "WiFi init";
  oled_update();
  if(InfoPrint == 1){Serial.println("WiFi init.");}
  otaSetup();             // project: update key from NVS; is this build on trial after an update (ota_update.h)
  ntpSetup();             // project: time server and time zone from NVS (ntp_time.h); SNTP starts in loop()
  initWifi();

  screenLine_3 = "http & web init";
  oled_update();
  if(InfoPrint == 1){Serial.println("http & web init.");}
  initHttpWebServer();

  screenLine_3 = "ESP-NOW init";
  oled_update();
  if(InfoPrint == 1){Serial.println("ESP-NOW init.");}
  initEspNow();

  screenLine_3 = "UGV started";
  oled_update();
  if(InfoPrint == 1){Serial.println("UGV started.");}

  getThisDevMacAddress();

  updateOledWifiInfo();

  initEncoders();

  pidControllerInit();

  screenLine_2 = String("MAC:") + macToString(thisDevMac);
  oled_update();

  led_pwm_ctrl(0, 0);

  // project: quick I2C scan for the presence map (i2c_scan.h); late in setup so the P1 modules have booted.
  i2cScanBoot();
  sensorPollWarmBoot();   // project: ToF into 8x8 mode in the background (sensor_poll.h)
  eyesEmoteSetup();       // project: eyes emote engine, auto emote on (eyes_emote_ctrl.h)

  if(InfoPrint == 1){Serial.println("Application initialization settings.");}
  createMission("boot", "these cmds run automatically at boot.");
  missionPlay("boot", 1);

  guardStart();           // project: motor guard, from here on (guard.h)
  diagSetup();            // project: "ready" line in the event log (diag.h)
}


void loop() {
  schedRun();             // project: one pass over loopTasks[] above (sched.h)
}
