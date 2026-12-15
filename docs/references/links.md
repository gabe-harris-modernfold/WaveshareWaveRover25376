# References and downloads

Every vendor file listed here is also stored in the repo (column **In repo**), except the large factory tools.

## Vendor pages

| Page | URL |
|---|---|
| WAVE ROVER wiki | https://www.waveshare.com/wiki/WAVE_ROVER |
| WAVE ROVER product page (SKU 25376) | https://www.waveshare.com/wave-rover.htm |
| General Driver for Robots wiki | https://www.waveshare.com/wiki/General_Driver_for_Robots |
| General Driver product page | https://www.waveshare.com/general-driver-for-robots.htm |
| UPS Module 3S wiki | https://www.waveshare.com/wiki/UPS_Module_3S |
| UPS Module 3S product page | https://www.waveshare.com/ups-module-3s.htm |
| RaspRover wiki | https://www.waveshare.com/wiki/RaspRover |
| RaspRover JSON command set | https://www.waveshare.com/wiki/08_Sub-controller_JSON_Command_Set |
| Arduino IDE setup | https://www.waveshare.com/wiki/How_To_Install_Arduino_IDE |
| Encoder N20 motor (upgrade) wiki / product | https://www.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM · https://www.waveshare.com/dcgm-n20-12v-en-200rpm.htm |
| Stock N20 (no encoder) | no Waveshare page (404) |
| LD19 LiDAR | https://www.waveshare.com/dtof-lidar-ld19.htm |
| ST3215 servo | https://www.waveshare.com/st3215-servo.htm |
| Support | https://service.waveshare.com (9:00–18:00 GMT+8, Mon–Fri) |

## Downloads

| File | URL | In repo |
|---|---|---|
| General Driver schematic | https://files.waveshare.com/upload/3/37/General_Driver_for_Robots.pdf | `hardware/schematics/` |
| General Driver DXF / PDF / STEP | https://files.waveshare.com/upload/5/50/GENERAL-DRIVER-FOR-ROBOTS-STR-DXF.zip · https://files.waveshare.com/upload/0/0a/GENERAL-DRIVER-FOR-ROBOTS-STR-PDF.zip · https://files.waveshare.com/upload/8/8e/General_Driver_for_Robots_STEP.zip | `geometry/driver-board/` |
| UPS 3S schematic | https://files.waveshare.com/wiki/UPS%20Module%203S/Ups01.pdf | `hardware/schematics/` |
| UPS 3S DXF / STEP | https://files.waveshare.com/upload/f/f6/UPS_Module_3Sdxf.zip · https://files.waveshare.com/upload/3/38/UPS_Module_3Sstep.zip | `geometry/ups-module/` |
| UPS 3S demo code | https://files.waveshare.com/upload/e/ea/UPS_Module_3S_Code.zip | `reference/vendor-code/UPS_Module_3S_demos/` (Arduino + Pi; STM32 omitted) |
| Chassis DXF / PDF | https://files.waveshare.com/upload/5/51/WAVE_ROVER_DXF.rar · https://files.waveshare.com/upload/b/b4/WAVE_ROVER_PDF.rar | `geometry/chassis/` |
| Mounting plate DXF / PDF | https://files.waveshare.com/upload/e/ef/WAVE_ROVER-EP_DXF.rar · https://files.waveshare.com/upload/a/ab/WAVE_ROVER-EP_PDF.rar | `geometry/mounting-plate/` |
| 3D model STL | https://files.waveshare.com/upload/e/ec/WAVE_ROVER_MODEL_STL.rar | `geometry/chassis/` |
| RaspRover 3D / STEP / schematic | see [RaspRover](../related-products/rasprover.md) | `geometry/rasprover-reference/`, `hardware/schematics/` |
| WAVE ROVER firmware v0.9 source + bin | https://files.waveshare.com/upload/e/e6/WAVE_ROVER_demo.zip | `reference/vendor-code/WAVE_ROVER_V0.9_firmware/` |
| Factory flash tool | https://files.waveshare.com/wiki/common/WAVE_ROVER_FACTORY-25.zip | no (download when needed) |
| Python HTTP / serial demos | https://files.waveshare.com/upload/5/51/Http_simple_ctrl.zip · https://files.waveshare.com/upload/5/51/Serial_simple_ctrl.zip | `reference/vendor-code/python_demos/` |
| IMU demo | https://files.waveshare.com/wiki/common/9DOF_Demo.zip | `reference/vendor-code/9DOF_IMU_demo/` |
| INA219 demo | https://files.waveshare.com/upload/d/df/INA219.zip | `reference/vendor-code/INA219_demo/` |
| Tutorial demos (motor, servo, SD, OLED) | listed in [controller §8](../subsystems/controller/README.md#8-vendor-tutorial-constants) | no |
| General Arduino libraries | https://files.waveshare.com/wiki/common/General-Libraries.zip | no |
| CP210x driver | https://files.waveshare.com/wiki/common/CP210x_USB_TO_UART.zip | no |
| LD desktop (LiDAR test) | https://files.waveshare.com/upload/a/a5/Ld_desktop_V2.3.12.zip | no |
| N20 encoder motor 3D / DXF / PDF / demo | https://files.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM/DCGM-N20-12V-EN-200RPM-3D.zip · https://files.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM/DCGM-N20-DXF-2D.zip · https://files.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM/DCGM-N20-PDF-2D.zip · https://files.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM/SpeedLoopCtrl.rar | `geometry/motor-n20/`, `reference/vendor-code/DCGM-N20_SpeedLoopCtrl/` |
| TB6612FNG datasheet | https://cdn.sparkfun.com/datasheets/Robotics/TB6612FNG.pdf | no |

## Source code repositories

| Repo | What |
|---|---|
| [waveshareteam/ugv_base_general](https://github.com/waveshareteam/ugv_base_general) | Upstream ESP32 firmware (GPL-3.0) |
| [waveshareteam/ugv_rpi](https://github.com/waveshareteam/ugv_rpi) | Raspberry Pi host app |
| [ldrobotSensorTeam/ldlidar_stl_ros2](https://github.com/ldrobotSensorTeam/ldlidar_stl_ros2) | LD19 ROS 2 driver |

## Community projects

| Project | Notes |
|---|---|
| [livekit-examples/waver_ros](https://github.com/livekit-examples/waver_ros) | ROS 2 stack, rf2o + slam_toolbox, gyro-bias calibration |
| [GGomezMorales/waver](https://github.com/GGomezMorales/waver) | ROS 2 Humble URDF, Gazebo, Nav2, Docker |
| [antlassagne/ros2-wave-rover](https://github.com/antlassagne/ros2-wave-rover) | cmd_vel → UART in Docker |
| [ArshamFN/WaveShare-Jetson-ROS2-Rover](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover) | Detailed Jetson session logs (power, UART) |
| [amurshid/autonomous-rover](https://github.com/amurshid/autonomous-rover) | Pi 4 + LD19, Cartographer, Nav2 deadband fix |
| [KD5VMF/Waveshare-Rover](https://github.com/KD5VMF/Waveshare-Rover) | Python obstacle avoidance |
| [msanterre/wave_rover_serial](https://github.com/msanterre/wave_rover_serial) | pip Python wrapper |
| [vexown/wave_rover_driver](https://github.com/vexown/wave_rover_driver) | ESP-IDF firmware rewrite |
| [jfjensen/wave-rover](https://github.com/jfjensen/wave-rover) | Jetson Orin Nano hardware / power guide |
| [hippo5329/linorobot2-cockpit wiki](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) | micro-ROS firmware for the General Driver |
| [bartekp-i line follower](https://github.com/bartekp-i/Waveshare_WaveRover_Line_Follower) | Pi Zero 2 W |
| [Ponderbotics review](https://www.ponderbotics.com/posts/waveshare-rovers/) | IMU and board analysis |
| [See Hiong setup guide](https://seehiong.github.io/posts/2024/09/wave-rover-setup-guide-and-troubleshooting-tips/) | Flashing / troubleshooting |
