// project: {"T":111}, the mission delay. In slices, so the motor guard knows the wait is wanted (guard.h): a
// mission may start the wheels, wait here and stop them in a later step.
void cmdDelayMillis(int inputTime) {
	uint32_t t0 = millis();
	while (true) {
		int32_t left = (int32_t)inputTime - (int32_t)(millis() - t0);
		if (left <= 0) { break; }
		guardBeat();
		delay(left > 20 ? 20 : left);
	}
	guardBeat();
}


// project: a motion command ({"T":1}, {"T":11}, {"T":13}) can carry one read, so a host that drives and reads
// needs one round trip where it needed two: "fb":130 (or 1) answers with the T:1001 frame, as {"T":130} does;
// "fb":126 with the IMU frame, as {"T":126} does. Without "fb" a motion command answers nothing, as before.
// The reply is the reading, not a receipt: a {"T":1} whose L or R is not a number is ignored and still answers.
void motionFeedback() {
	int fb = jsonCmdReceive["fb"] | 0;
	if (fb == 1 || fb == CMD_BASE_FEEDBACK) { baseInfoFeedback(); }
	else if (fb == CMD_GET_IMU_DATA) { getIMUData(); }
}


// The command in jsonCmdReceive, by its T. Called through jsonCmdReceiveHandler() below.
void jsonCmdDispatch(){
	bool viaSerial = otaFromSerial;   // project: only a line typed on USB serial may set the update key (ota_update.h)
	otaFromSerial = false;
	int cmdType = jsonCmdReceive["T"].as<int>();
	switch(cmdType){
	case CMD_SPEED_CTRL:	if (jsonCmdReceive.containsKey("T") &&
														jsonCmdReceive.containsKey("L") &&
														jsonCmdReceive.containsKey("R")){
													if (jsonCmdReceive["L"].is<float>() &&
															jsonCmdReceive["R"].is<float>()){
														heartbeatStopFlag = false;
														lastCmdRecvTime = millis();
														setGoalSpeed(
														jsonCmdReceive["L"],
														jsonCmdReceive["R"]);
													}
												}
												motionFeedback();
												break;
	case CMD_PWM_INPUT:		usePIDCompute = false;
												heartbeatStopFlag = false;
												lastCmdRecvTime = millis();
												leftCtrl(jsonCmdReceive["L"]);
												rightCtrl(jsonCmdReceive["R"]);
												motionFeedback();
												break;
	case CMD_ROS_CTRL:		rosCtrl(
												jsonCmdReceive["X"],
												jsonCmdReceive["Z"]);
												heartbeatStopFlag = false;
												lastCmdRecvTime = millis();
												motionFeedback();
												break;
	case CMD_SET_MOTOR_PID:
												setPID(
												jsonCmdReceive["P"],
												jsonCmdReceive["I"],
												jsonCmdReceive["D"],
												jsonCmdReceive["L"]);break;
	case CMD_OLED_CTRL:		oledCtrl(
												jsonCmdReceive["lineNum"],
												jsonCmdReceive["Text"]);break;
	case CMD_OLED_DEFAULT:setOledDefault();break;
	case CMD_MODULE_TYPE:	changeModuleType(
												jsonCmdReceive["cmd"]);break;



	case CMD_GET_IMU_DATA:
												getIMUData();break;
	case CMD_CALI_IMU_STEP:
												imuCalibration();break;
	case CMD_GET_IMU_OFFSET:
												getIMUOffset();
												break;
	case CMD_SET_IMU_OFFSET:
												setIMUOffset(
												jsonCmdReceive["x"],
												jsonCmdReceive["y"],
												jsonCmdReceive["z"]);break;
	case CMD_BASE_FEEDBACK:
												baseInfoFeedback();break;
	case CMD_BASE_FEEDBACK_FLOW:
												// project: "imu" sets the pushed IMU frames (ugv_advance.h); a command with
												// "imu" and no "cmd" leaves the T:1001 stream as it is.
												if (jsonCmdReceive.containsKey("imu")) {
													imuStreamSet(jsonCmdReceive["imu"] | 0L);
													if (!jsonCmdReceive.containsKey("cmd")) { break; }
												}
												setBaseInfoFeedbackMode(
												jsonCmdReceive["cmd"]);break;
	case CMD_FEEDBACK_FLOW_INTERVAL:
												setFeedbackFlowInterval(
												jsonCmdReceive["cmd"]);break;
	case CMD_UART_ECHO_MODE:
												setCmdEcho(
												jsonCmdReceive["cmd"]);break;
	case CMD_ARM_CTRL_UI: RoArmM2_uiCtrl(
												jsonCmdReceive["E"],
												jsonCmdReceive["Z"],
												jsonCmdReceive["R"]
												);break;
	case CMD_I2C_SCAN:
												i2cScanFeedback((jsonCmdReceive["q"] | 0) != 0);break;
	case CMD_SENSOR_STREAM:
												sensorStreamConfig(jsonCmdReceive);break;
	case CMD_EYES_CUSTOM:
												eyesCustom(jsonCmdReceive);break;
	case CMD_EYES_ENGINE:
												eyesEmoteCmd(jsonCmdReceive);break;
	case CMD_NTP_TIME:
												ntpCmd(jsonCmdReceive);break;
	case CMD_SENSOR_POWER:
												sensorPowerCmd(jsonCmdReceive);break;
	case CMD_OTA:
												otaCmd(jsonCmdReceive, viaSerial);break;
	case CMD_SENSOR_HIST:
												histCmd(jsonCmdReceive);break;
	case CMD_SPEECH:
												speechCmd(jsonCmdReceive);break;
	case CMD_DIAG:
												diagCmd(jsonCmdReceive);break;
	case CMD_LOG:
												logCmd(jsonCmdReceive);break;
	case CMD_CRASH:
												crashCmd(jsonCmdReceive);break;
	case CMD_SERIAL_LINK:
												serBaudCmd(jsonCmdReceive);break;
	case CMD_TOF_FRAME:
												tofFrameFeedback();break;
	case CMD_EYES_EMOTE:
												eyesEmote(jsonCmdReceive["e"] | -1);break;
	case CMD_AMG8833_READ:
												amg8833Feedback(jsonCmdReceive["ave"] | -1);break;
	case CMD_C4001_READ:
												c4001Feedback(jsonCmdReceive);break;
	case CMD_AS7341_READ:
												as7341Feedback(jsonCmdReceive["g"] | -1, jsonCmdReceive["led"] | 0);break;
	case CMD_EYES_LED:
												eyesSingleLed(jsonCmdReceive["i"] | -1,
												jsonCmdReceive["r"] | 0, jsonCmdReceive["g"] | 0, jsonCmdReceive["b"] | 0);break;
                        


	case CMD_LED_CTRL:		led_pwm_ctrl(
												jsonCmdReceive["IO4"],
												jsonCmdReceive["IO5"]);break;
	case CMD_GIMBAL_CTRL_SIMPLE:
												gimbalCtrlSimple(
												jsonCmdReceive["X"],
												jsonCmdReceive["Y"],
												jsonCmdReceive["SPD"],
												jsonCmdReceive["ACC"]);break;
	case CMD_GIMBAL_CTRL_MOVE:
												gimbalCtrlMove(
												jsonCmdReceive["X"],
												jsonCmdReceive["Y"],
												jsonCmdReceive["SX"],
												jsonCmdReceive["SY"]);break;
	case CMD_GIMBAL_CTRL_STOP:
												gimbalCtrlStop();break;
	case CMD_HEART_BEAT_SET:
												changeHeartBeatDelay(
												jsonCmdReceive["cmd"]);break;
	case CMD_GIMBAL_STEADY:
												gimbalSteadySet(
												jsonCmdReceive["s"],
												jsonCmdReceive["y"]);break;
	case CMD_SET_SPD_RATE:
												setSpdRate(
												jsonCmdReceive["L"],
												jsonCmdReceive["R"]);break;
	case CMD_GET_SPD_RATE:
												getSpdRate();break;
	case CMD_SAVE_SPD_RATE:
												saveSpdRate();break;
	case CMD_GIMBAL_USER_CTRL:
												gimbalUserCtrl(
												jsonCmdReceive["X"],
												jsonCmdReceive["Y"],
												jsonCmdReceive["SPD"]);break;




	// EoAT type settings.
	case CMD_EOAT_TYPE:		configEEmodeType(
												jsonCmdReceive["mode"]);break;
	case CMD_CONFIG_EOAT: configEoAT(
												jsonCmdReceive["pos"],
												jsonCmdReceive["ea"],
												jsonCmdReceive["eb"]
												);break;



	// it moves to goal position directly
	// with interpolation.
	case CMD_MOVE_INIT:		RoArmM2_moveInit();break;
	case CMD_SINGLE_JOINT_CTRL: 
												RoArmM2_singleJointAbsCtrl(
												jsonCmdReceive["joint"],
												jsonCmdReceive["rad"],
												jsonCmdReceive["spd"],
												jsonCmdReceive["acc"]
												);break;
	case CMD_JOINTS_RAD_CTRL: 
												RoArmM2_allJointAbsCtrl(
												jsonCmdReceive["base"],
												jsonCmdReceive["shoulder"],
												jsonCmdReceive["elbow"],
												jsonCmdReceive["hand"],
												jsonCmdReceive["spd"],
												jsonCmdReceive["acc"]
												);break;
	case CMD_SINGLE_AXIS_CTRL: 
												RoArmM2_singlePosAbsBesselCtrl(
												jsonCmdReceive["axis"],
												jsonCmdReceive["pos"],
												jsonCmdReceive["spd"]
												);break;
	case CMD_XYZT_GOAL_CTRL: 
												RoArmM2_allPosAbsBesselCtrl(
												jsonCmdReceive["x"],
											  jsonCmdReceive["y"],
											  jsonCmdReceive["z"],
											  jsonCmdReceive["t"],
											  jsonCmdReceive["spd"]
											  );break;
	case CMD_XYZT_DIRECT_CTRL:
												RoArmM2_baseCoordinateCtrl(
												jsonCmdReceive["x"],
												jsonCmdReceive["y"],
												jsonCmdReceive["z"],
												jsonCmdReceive["t"]);
												RoArmM2_goalPosMove();
												break;
	case CMD_SERVO_RAD_FEEDBACK:
												RoArmM2_getPosByServoFeedback();
												RoArmM2_infoFeedback();
												break;

	case CMD_EOAT_HAND_CTRL: 
												RoArmM2_handJointCtrlRad(1,
												jsonCmdReceive["cmd"],
												jsonCmdReceive["spd"],
												jsonCmdReceive["acc"]
												);break;
	case CMD_EOAT_GRAB_TORQUE:
												RoArmM2_handTorqueCtrl(
												jsonCmdReceive["tor"]
												);break;

	case CMD_SET_JOINT_PID:
												RoArmM2_setJointPID(
												jsonCmdReceive["joint"],
												jsonCmdReceive["p"],
												jsonCmdReceive["i"]
												);break;
	case CMD_RESET_PID:		RoArmM2_resetPID();break;

	// set a new x-axis.
	case CMD_SET_NEW_X: 	setNewAxisX(
												jsonCmdReceive["xAxisAngle"]
												);break;
	case CMD_DELAY_MILLIS:
												cmdDelayMillis(
												jsonCmdReceive["cmd"]
												);break;
	case CMD_DYNAMIC_ADAPTATION: 
												RoArmM2_dynamicAdaptation(
												jsonCmdReceive["mode"],
												jsonCmdReceive["b"],
												jsonCmdReceive["s"],
												jsonCmdReceive["e"],
												jsonCmdReceive["h"]
												);break;
	// this two funcs are NOT for UGV.
	// case CMD_SWITCH_CTRL: switchCtrl(
	// 											jsonCmdReceive["pwm_a"],
	// 											jsonCmdReceive["pwm_b"]
	// 											);break;
	// case CMD_LIGHT_CTRL:	lightCtrl(
	// 											jsonCmdReceive["led"]
	// 											);break;
	case CMD_SWITCH_OFF:  switchEmergencyStop();break;
	case CMD_SINGLE_JOINT_ANGLE:
												RoArmM2_singleJointAngleCtrl(
												jsonCmdReceive["joint"],
												jsonCmdReceive["angle"],
												jsonCmdReceive["spd"],
												jsonCmdReceive["acc"]
												);break;
	case CMD_JOINTS_ANGLE_CTRL:
												RoArmM2_allJointsAngleCtrl(
												jsonCmdReceive["b"],
												jsonCmdReceive["s"],
												jsonCmdReceive["e"],
												jsonCmdReceive["h"],
												jsonCmdReceive["spd"],
												jsonCmdReceive["acc"]
												);break;
// constant ctrl
// m: 0 - angle
//    1 - xyzt
// cmd: 0 - stop
// 		  1 - increase
// 		  2 - decrease
// {"T":123,"m":0,"axis":0,"cmd":0,"spd":0}
	case CMD_CONSTANT_CTRL:
												constantCtrl(
												jsonCmdReceive["m"],
												jsonCmdReceive["axis"],
												jsonCmdReceive["cmd"],
												jsonCmdReceive["spd"]
												);break;




	// mission & steps edit & file edit.
	case CMD_SCAN_FILES:  scanFlashContents();
												break;
	case CMD_CREATE_FILE: createFile(
												jsonCmdReceive["name"],
												jsonCmdReceive["content"]
												);break;
	case CMD_READ_FILE:		readFile(
												jsonCmdReceive["name"]
												);break;
	case CMD_DELETE_FILE: deleteFile(
												jsonCmdReceive["name"]
												);break;
	case CMD_APPEND_LINE:	appendLine(
												jsonCmdReceive["name"],
												jsonCmdReceive["content"]
												);break;
	case CMD_INSERT_LINE: insertLine(
												jsonCmdReceive["name"],
												jsonCmdReceive["lineNum"],
												jsonCmdReceive["content"]
												);break;
	case CMD_REPLACE_LINE:
												replaceLine(
												jsonCmdReceive["name"],
												jsonCmdReceive["lineNum"],
												jsonCmdReceive["content"]
												);break;
	case CMD_READ_LINE:   readSingleLine(
												jsonCmdReceive["name"],
												jsonCmdReceive["lineNum"]
												);break;
	case CMD_DELETE_LINE: deleteSingleLine(
												jsonCmdReceive["name"],
												jsonCmdReceive["lineNum"]
												);break;


	case CMD_TORQUE_CTRL: servoTorqueCtrl(254,
												jsonCmdReceive["cmd"]);
												break;


	case CMD_CREATE_MISSION:
												createMission(
												jsonCmdReceive["name"],
												jsonCmdReceive["intro"]
												);break;
	case CMD_MISSION_CONTENT:
												missionContent(
												jsonCmdReceive["name"]
												);break;
	case CMD_APPEND_STEP_JSON: 
												appendStepJson(
												jsonCmdReceive["name"],
												jsonCmdReceive["step"]
												);break;
	case CMD_APPEND_STEP_FB:
												appendStepFB(
												jsonCmdReceive["name"],
												jsonCmdReceive["spd"]
												);break;
	case CMD_APPEND_DELAY:
												appendDelayCmd(
												jsonCmdReceive["name"],
												jsonCmdReceive["delay"]
												);break;
	case CMD_INSERT_STEP_JSON:
												insertStepJson(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"],
												jsonCmdReceive["step"]
												);break;
	case CMD_INSERT_STEP_FB:
												insertStepFB(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"],
												jsonCmdReceive["spd"]
												);break;
	case CMD_INSERT_DELAY:
												insertDelayCmd(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"],
												jsonCmdReceive["spd"]
												);break;
	case CMD_REPLACE_STEP_JSON:
												replaceStepJson(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"],
												jsonCmdReceive["step"]
												);break;
	case CMD_REPLACE_STEP_FB:
												replaceStepFB(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"],
												jsonCmdReceive["spd"]
												);break;
	case CMD_REPLACE_DELAY:
												replaceDelayCmd(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"],
												jsonCmdReceive["delay"]
												);break;
	case CMD_DELETE_STEP: deleteStep(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"]
												);break;

	case CMD_MOVE_TO_STEP:
												moveToStep(
												jsonCmdReceive["name"],
												jsonCmdReceive["stepNum"]
												);break;
	case CMD_MISSION_PLAY:
												missionPlay(
												jsonCmdReceive["name"],
												jsonCmdReceive["times"]
												);break;



	// esp-now settings.
  case CMD_BROADCAST_FOLLOWER:
  											changeBroadcastMode(
  											jsonCmdReceive["mode"],
  											jsonCmdReceive["mac"]
  											);break;
  case CMD_ESP_NOW_CONFIG:
  											changeEspNowMode(
  											jsonCmdReceive["mode"]
  											);break;
  case CMD_GET_MAC_ADDRESS: 
  											getThisDevMacAddress();
  											break;
  case CMD_ESP_NOW_ADD_FOLLOWER:
  											registerNewFollowerToPeer(
  											jsonCmdReceive["mac"]);break;
  case CMD_ESP_NOW_REMOVE_FOLLOWER:
  											deleteFollower(
  											jsonCmdReceive["mac"]);break;
  case CMD_ESP_NOW_GROUP_CTRL:
  											espNowGroupSend(
  											jsonCmdReceive["dev"],
  											jsonCmdReceive["b"],
  											jsonCmdReceive["s"],
  											jsonCmdReceive["e"],
  											jsonCmdReceive["h"],
  											jsonCmdReceive["cmd"],
  											jsonCmdReceive["megs"]
  											);break;
  case CMD_ESP_NOW_SINGLE:
  											espNowSingleDevSend(
  											jsonCmdReceive["mac"],
  											jsonCmdReceive["dev"],
  											jsonCmdReceive["b"],
  											jsonCmdReceive["s"],
  											jsonCmdReceive["e"],
  											jsonCmdReceive["h"],
  											jsonCmdReceive["cmd"],
  											jsonCmdReceive["megs"]
  											);break;



	// wifi settings.
	case CMD_WIFI_ON_BOOT: 
												configWifiModeOnBoot(
												jsonCmdReceive["cmd"]
												);break;
	case CMD_SET_AP: 			wifiModeAP(
									 			jsonCmdReceive["ssid"],
									 			jsonCmdReceive["password"]
									 			);break;
	case CMD_SET_STA: 		wifiModeSTA(
												jsonCmdReceive["ssid"],
												jsonCmdReceive["password"]
												);break;
	case CMD_WIFI_APSTA: 	wifiModeAPSTA(
										 	 	jsonCmdReceive["ap_ssid"],
											 	jsonCmdReceive["ap_password"],
											 	jsonCmdReceive["sta_ssid"],
											 	jsonCmdReceive["sta_password"]
											 	);break;
	case CMD_WIFI_INFO: 	wifiStatusFeedback();break;
	case CMD_WIFI_CONFIG_CREATE_BY_STATUS: 
												createWifiConfigFileByStatus();break;
	case CMD_WIFI_CONFIG_CREATE_BY_INPUT: 
												createWifiConfigFileByInput(
												jsonCmdReceive["mode"],
												jsonCmdReceive["ap_ssid"],
												jsonCmdReceive["ap_password"],
												jsonCmdReceive["sta_ssid"],
												jsonCmdReceive["sta_password"]
												);break;
	case CMD_WIFI_STOP: 	wifiStop();break;



	// servo settings.
	case CMD_SET_SERVO_ID:
												changeID(
												jsonCmdReceive["raw"],
												jsonCmdReceive["new"]
												);break;
	case CMD_SET_MIDDLE:  setMiddlePos(
												jsonCmdReceive["id"]
												);break;
	case CMD_SET_SERVO_PID: 
												setServosPID(
												jsonCmdReceive["id"],
												jsonCmdReceive["p"]
												);break;

	// esp-32 dev ctrl.
	case CMD_REBOOT: 			rlog(LOG_I, "restart by command T:600");
												bbMarkRestart(BB_WHY_CMD);
												esp_restart();break;
	case CMD_FREE_FLASH_SPACE:
												freeFlashSpace();break;
	case CMD_BOOT_MISSION_INFO:
												missionContent("boot");break;
	case CMD_RESET_BOOT_MISSION:
												deleteFile("boot.mission");
												createFile("boot", "these cmds run automatically at boot.");
												break;
	case CMD_NVS_CLEAR:		nvs_flash_erase();
												delay(1000);
												nvs_flash_init();
												break;
	case CMD_INFO_PRINT:	configInfoPrint(
												jsonCmdReceive["cmd"]
												);break;
	// case CMD_PID_RESET_A: PID_v2 pidA(__kp, __ki, __kd, PID::Direct);
	// 											PID_v2 pidB(__kp, __ki, __kd, PID::Direct);
	// 											pidControllerInit();break;

	// mainType & moduleType settings.
	case CMD_MM_TYPE_SET: mm_settings(
												jsonCmdReceive["main"],
												jsonCmdReceive["module"]
												);
												break;
	}
}


// project: every command goes through here, whoever sends it (serial, HTTP, ESP-NOW, a mission step). The black box
// (crash_box.h) is told which command is running and from where, so a crash record can name it.
void jsonCmdReceiveHandler() {
  uint8_t src = cmdSrcNext;
  cmdSrcNext = SRC_MISSION;
  int16_t outerT = bb.cmdT;         // a mission step runs inside the command that plays the mission
  uint8_t outerSrc = bb.cmdSrc;
  bbCmdBegin(jsonCmdReceive["T"] | 0, src);
  cmdCount[src]++;
  jsonCmdDispatch();
  bbCmdEnd();
  if (outerT) { bb.cmdT = outerT; bb.cmdSrc = outerSrc; }
}


// project: serial input, rewritten. The vendor code grew a String a byte at a time, without limit, for as long as
// no line end came (firmware defect F3), and said nothing about a line it could not parse (F19). Now: a fixed line
// buffer, at most SER_BUDGET bytes and one command per loop() pass (so a flood on serial cannot keep loop() from
// the motion failsafe), and lines that are too long or not JSON are counted ({"T":160}) and logged.
#define SER_LINE_MAX 1536
#define SER_BUDGET 512
char* serLine = nullptr;           // SER_LINE_MAX bytes, from the heap (the static data segment is full)
uint16_t serLen = 0;
bool serSkip = false;              // the rest of an over-long line is being thrown away
uint32_t serBadLogAt = 0, serOvfLogAt = 0;

void serialCtrl() {
  if (!serLine) {
    serLine = (char*)malloc(SER_LINE_MAX);
    if (!serLine) { return; }
  }
  serBaudTick();              // project: a trial speed nobody answered at ends here (serial_link.h)
  uint16_t budget = SER_BUDGET;
  while (budget-- && Serial.available() > 0) {
    char receivedChar = Serial.read();
    serBaudByte((uint8_t)receivedChar);
    if (receivedChar != '\n') {
      if (serSkip) { continue; }
      if (serLen >= SER_LINE_MAX - 1) {
        serSkip = true;
        serLen = 0;
        serOvf++;
        if (logEvery(serOvfLogAt, 5000)) { rlog(LOG_W, "serial: line over %d bytes thrown away", SER_LINE_MAX - 1); }
        continue;
      }
      serLine[serLen++] = receivedChar;
      continue;
    }
    if (serSkip) { serSkip = false; serLen = 0; continue; }
    uint16_t n = serLen;
    serLine[n] = 0;
    serLen = 0;
    bool blank = true;
    for (uint16_t i = 0; i < n; i++) { if (!isspace((unsigned char)serLine[i])) { blank = false; break; } }
    if (blank) { continue; }

    DeserializationError err = deserializeJson(jsonCmdReceive, (const char*)serLine, (size_t)n);
    if (err == DeserializationError::Ok) {
      baudTrialGood(serBaud, millis());   // project: the line's speed works (baud_trial.h)
      if (InfoPrint == 1 && uartCmdEcho) {
        Serial.write((const uint8_t*)serLine, n);
        Serial.write('\n');
      }
      otaFromSerial = true;   // project: see ota_update.h
      cmdSrcNext = SRC_SERIAL;
      jsonCmdReceiveHandler();
      otaFromSerial = false;
      return;                 // one command per pass
    }
    serBad++;
    if (logEvery(serBadLogAt, 5000)) { rlog(LOG_W, "serial: line of %u bytes is not JSON (%s)", (unsigned)n, err.c_str()); }
  }
}
