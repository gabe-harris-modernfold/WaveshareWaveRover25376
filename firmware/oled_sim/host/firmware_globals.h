// Firmware globals that OLED code reads, with the same names and types as the v0.9
// sketch, so scene code compiles unchanged on the board. Global knobs drive them.
// Only for the simulator: on the board these come from battery_ctrl.h and ugv_config.h.
#pragma once
#include "sim_api.h"

// battery_ctrl.h (INA219 on the driver board)
float shuntVoltage_mV = 0.0;
float loadVoltage_V = 0.0;
float busVoltage_V = 0.0;
float current_mA = 0.0;
float power_mW = 0.0;

// The firmware reads the INA219 here. In the simulator the knobs already set the values.
void inaDataUpdate() {
  busVoltage_V = loadVoltage_V;
  power_mW = loadVoltage_V * current_mA;
}

// ugv_config.h (IMU attitude in degrees; yaw is unreliable on the real robot)
double icm_pitch = 0, icm_roll = 0, icm_yaw = 0, icm_temp = 0;

// 3S pack: 12.6 V full, 11.1 V nominal, about 9.0 V UPS cutoff (docs/subsystems/power/README.md).
OLED_SIM_GLOBAL_KNOB(voltage, loadVoltage_V, 8.0f, 13.0f, 11.1f, "V");
OLED_SIM_GLOBAL_KNOB(current, current_mA, 0.0f, 3000.0f, 0.0f, "mA");
OLED_SIM_GLOBAL_KNOB(roll, icm_roll, -180.0f, 180.0f, 0.0f, "deg");
OLED_SIM_GLOBAL_KNOB(pitch, icm_pitch, -90.0f, 90.0f, 0.0f, "deg");
OLED_SIM_GLOBAL_KNOB(yaw, icm_yaw, -180.0f, 180.0f, 0.0f, "deg");
OLED_SIM_GLOBAL_KNOB(temp, icm_temp, -10.0f, 60.0f, 25.0f, "C");
