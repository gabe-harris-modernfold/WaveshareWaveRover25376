#include"IMU.h"

// define GPIOs for IIC.
EulerAngles stAngles;
IMU_ST_SENSOR_DATA_FLOAT stGyroRawData;
IMU_ST_SENSOR_DATA_FLOAT stAccelRawData;
IMU_ST_SENSOR_DATA stMagnRawData;
float temp;


float espTempC = 0;   // project: ESP32 die temperature, sampled once a second (diag.h)

void imu_init() {
	imuInit();
	// project: say which way the IMU is read (QMI8658.cpp)
	ImuDiag d = imuDiagGet();
	if (!d.found) { rlog(LOG_E, "imu: QMI8658 not found"); }
	else if (!d.sync) { rlog(LOG_W, "imu: sample locking not available, plain reads"); }
	else { rlog(LOG_I, "imu: sample locking on"); }
}


// project: switched off with {"T":156,"imu":0} (sensor_sleep.h). While off, and for IMU_WAKE_MS after it is switched
// back on (the gyro needs tens of ms to start), the chips are not read: every IMU value stays at its last reading.
bool imuOff = false;
uint32_t imuWakeAt = 0;
#define IMU_WAKE_MS 100

// project: runs every IMU_PERIOD_MS from the loop table (wave_rover.ino), no longer every pass: one sample is one
// I2C transaction (about 2.4 ms at 100 kHz; it now runs at 400 kHz, i2c_fast.h), the magnetometer is read every
// second time, and the filter gets the measured time between samples. A chip that stops answering is tried once a
// second and logged.
#define IMU_PERIOD_MS 10
#define IMU_FAIL_SLOW 20
uint16_t imuFailStreak = 0;
uint32_t imuRetryAt = 0;
uint32_t imuLastUs = 0;
bool imuLastValid = false;
bool imuMagnTurn = false;
uint32_t imuSeq = 0;             // good samples so far; the pushed IMU frames send each one once (ugv_advance.h)
uint32_t imuSampleMs = 0;        // millis() of the newest sample

void updateIMUData() {
	if (imuOff || (int32_t)(millis() - imuWakeAt) < 0) { imuLastValid = false; return; }
	if (imuFailStreak >= IMU_FAIL_SLOW) {
		if ((int32_t)(millis() - imuRetryAt) < 0) { return; }
		imuRetryAt = millis() + 1000;
	}
	uint32_t nowUs = micros();
	float dt = imuLastValid ? (uint32_t)(nowUs - imuLastUs) * 1e-6f : IMU_PERIOD_MS * 0.001f;
	if (dt < 0.002f) { dt = 0.002f; }
	if (dt > 0.1f) { dt = 0.1f; }
	imuMagnTurn = !imuMagnTurn;
	// project: this one read at 400 kHz (i2c_fast.h); the bus is back at 100 kHz when the braces close.
	bool fast = i2cFastOn;
	int got;
	{
		I2cFast clk;
		got = imuDataGet( &stAngles, &stGyroRawData, &stAccelRawData, &stMagnRawData, dt, imuMagnTurn);
	}
	if (got >= 0) {
		i2cFastFails = 0;
	} else if (fast && ++i2cFastFails >= I2C_FAST_FAILS) {
		i2cFastOn = false;
		i2cFastFell = true;
		i2cFastFails = 0;
		rlog(LOG_W, "i2c: IMU failed %d reads in a row at 400 kHz, back to 100 kHz", I2C_FAST_FAILS);
	}
	if (got < 0) {
		if (imuFailStreak < 0xFFFF) { imuFailStreak++; }
		if (imuFailStreak == IMU_FAIL_SLOW) {
			rlog(LOG_E, "imu: no answer on I2C, values frozen, trying once a second");
			imuRetryAt = millis() + 1000;
		}
		imuLastValid = false;
		return;
	}
	if (imuFailStreak >= IMU_FAIL_SLOW) { rlog(LOG_I, "imu: answering again"); }
	imuFailStreak = 0;
	if (got == 0) { return; }
	imuLastUs = nowUs;
	imuLastValid = true;
	imuSeq++;
	imuSampleMs = millis();

	ax = stAccelRawData.X;
	ay = stAccelRawData.Y;
	az = stAccelRawData.Z;

	mx = stMagnRawData.s16X;
	my = stMagnRawData.s16Y;
	mz = stMagnRawData.s16Z;

	gx = stGyroRawData.X;
	gy = stGyroRawData.Y;
	gz = stGyroRawData.Z;

	icm_roll = stAngles.roll;
	icm_pitch = stAngles.pitch;
	icm_yaw = stAngles.yaw;
}


void imuCalibration() {
	// jsonInfoHttp.clear();
	// switch (inputStep) {
	// case 0:
	// 	if (InfoPrint == 1){
	// 		jsonInfoHttp["info"] = "keep 10dof-imu device horizontal and then calibrate next step.";
	// 	}
	// 	break;
	// case 1:
	// 	calibrateStepA();
	// 	if (InfoPrint == 1){
	// 		jsonInfoHttp["info"] = "rotate z axis 180 degrees and then calibrate next step.";
	// 	}
	// 	break;
	// case 2:
	// 	calibrateStepB();
	// 	if (InfoPrint == 1){
	// 		jsonInfoHttp["info"] = "flip 10dof-imu device and keep it horizontal and then calibrate next step.";
	// 	}
	// 	break;
	// case 3:
	// 	calibrateStepC();
	// 	if (InfoPrint == 1){
	// 		jsonInfoHttp["info"] = "calibration done.";
	// 	}
	// 	break;
	// }
	// String getInfoJsonString;
	// serializeJson(jsonInfoHttp, getInfoJsonString);
	// Serial.println(getInfoJsonString);
}


// project: split in two. imuInfoBuild() fills the T:1002 frame; getIMUData() is the {"T":126} command. The pushed
// frames of {"T":131,"imu":...} use the same builder (ugv_advance.h).
void imuInfoBuild() {
	jsonInfoHttp.clear();
	jsonInfoHttp["T"] = FEEDBACK_IMU_DATA;

	jsonInfoHttp["r"] = icm_roll;
	jsonInfoHttp["p"] = icm_pitch;
	jsonInfoHttp["y"] = icm_yaw;

	jsonInfoHttp["ax"] = ax;
	jsonInfoHttp["ay"] = ay;
	jsonInfoHttp["az"] = az;

	jsonInfoHttp["gx"] = gx;
	jsonInfoHttp["gy"] = gy;
	jsonInfoHttp["gz"] = gz;

	jsonInfoHttp["mx"] = mx;
	jsonInfoHttp["my"] = my;
	jsonInfoHttp["mz"] = mz;

	// project: v0.9 sent the never-assigned global `temp` (always 0). The shipped firmware sends the ESP32 die
	// temperature, so match that, and add the QMI8658 chip temperature as imu_temp.
	jsonInfoHttp["temp"] = espTempC;
	jsonInfoHttp["imu_temp"] = imuTempGet();
}

void getIMUData() {
	imuInfoBuild();
	projReply(jsonInfoHttp);   // project: serialised once, for serial and the HTTP body (proj_reply.h)
}

void getIMUOffset() {
	// getIMUOffsetData(&offsetData);
	// jsonInfoHttp.clear();
	// jsonInfoHttp["T"] = 101;

	// jsonInfoHttp["x"] = offsetData.X;
	// jsonInfoHttp["y"] = offsetData.Y;
	// jsonInfoHttp["z"] = offsetData.Z;

	// String getInfoJsonString;
	// serializeJson(jsonInfoHttp, getInfoJsonString);
	// Serial.println(getInfoJsonString);
}

void setIMUOffset(int16_t inputX, int16_t inputY, int16_t inputZ) {
	// setOffset(inputX, inputY, inputZ);
}