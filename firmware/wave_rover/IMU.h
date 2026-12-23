#ifndef _IMU_H_
#define _IMU_H_

#include "AK09918.h"
#include "QMI8658.h"
#include <stdio.h>
#include <math.h>

typedef struct imu_st_angles_data_tag
{
  float fYaw;
  float fPitch;
  float fRoll;
}IMU_ST_ANGLES_DATA;

typedef struct imu_st_sensor_data_float
{
  float X;
  float Y;
  float Z;
}IMU_ST_SENSOR_DATA_FLOAT;

// project: read counters and mode, for {"T":160}.
typedef struct imu_diag
{
  bool found;         // the QMI8658 answered at boot
  bool sync;          // the QMI8658's sample locking is in use
  uint32_t reads;     // samples taken
  uint32_t errs;      // reads that failed on the bus
  uint32_t skips;     // reads with no new sample
  uint32_t magErrs;   // magnetometer reads that failed
}ImuDiag;
ImuDiag imuDiagGet();

void imuInit();
// project: returns 1 = new sample, 0 = no new sample (outputs untouched), -1 = bus error (outputs untouched).
// dtSec is the time since the last sample; readMagn false reuses the last magnetometer reading.
int imuDataGet(EulerAngles *pstAngles, 
                IMU_ST_SENSOR_DATA_FLOAT *pstGyroRawData,
                IMU_ST_SENSOR_DATA_FLOAT *pstAccelRawData,
                IMU_ST_SENSOR_DATA *pstMagnRawData,
                float dtSec, bool readMagn); 
void imuAHRSupdate(float gx, float gy, float gz, float ax, float ay, float az, float mx, float my, float mz, float halfT);
float invSqrt(float x);
float imuTempGet();  // project: QMI8658 chip temperature, deg C
bool imuPowerSet(bool on);  // project: accel/gyro/magnetometer on or off (sensor_sleep.h)

#endif
