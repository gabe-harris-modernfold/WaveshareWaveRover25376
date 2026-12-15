# Controller: Waveshare General Driver for Robots (ESP32)

The WAVE ROVER's lower computer: an ESP32 board that drives the motors, reads the IMU and battery
monitor, runs the OLED, web UI, WiFi and ESP-NOW, and takes JSON commands from a host or browser.
The same board is used on UGV01 and the older UGV02.

**Sources:**

- [General Driver wiki](https://www.waveshare.com/wiki/General_Driver_for_Robots) and its tutorials I–XI
- [product page](https://www.waveshare.com/general-driver-for-robots.htm)
- schematic `hardware/schematics/General_Driver_for_Robots_schematic.pdf`, transcribed in [General_Driver_for_Robots.md](../../../hardware/schematics/General_Driver_for_Robots.md)
- firmware source in `reference/vendor-code/WAVE_ROVER_V0.9_firmware`
- [community field review](../../references/community-field-review.md) §4

**Images:** `docs/images/general-driver-for-robots/`. **Mechanical:** `geometry/driver-board/` (DXF, PDF, STEP).

## 1. Specifications

| Item | Value |
|---|---|
| Main controller | ESP32-WROOM-32UE (dual-core Xtensa LX6, 240 MHz, 520 KB SRAM, 4 MB flash) |
| Wireless | WiFi 2.4 GHz, Bluetooth, ESP-NOW; external antenna via IPEX1 |
| Power input | DC 7–13 V on XH2.54 (2S or 3S Li-ion directly) |
| Host supply | Onboard DC-DC 5 V (MP8759, up to 5 A) to the 40-pin header |
| Motor driver | TB6612FNG: 2 channels. 2 encoder motors, or 4 non-encoder motors in two groups |
| Bus servo | ST3215 TTL serial bus, up to 253 IDs. Switched supply, 5 A max continuous. Up to ~5 ST3215 if not all stalled |
| PWM servo | 1 output (GPIO 4). Small servos only (WP90). MG996R / MG90S not supported |
| IMU | QMI8658C (6-axis) + AK09918C (3-axis compass) = 9-axis |
| Power monitor | INA219, 0x42, 0.01 Ω shunt |
| Display | External 0.91" SSD1306 OLED on the I²C expansion port |
| Storage | TF / microSD slot (FAT32) |
| USB | 2 × Type-C, each with a CP2102: ESP32 UART (flash / JSON) and LiDAR UART-to-USB |
| Host header | 40-pin (Raspberry Pi layout), UART + I²C + 5 V |
| Download | Auto-download circuit (no BOOT/EN pressing needed) |
| Size | 65 × 65 mm. Mounting holes 49 × 58 mm, Ø 3 mm |

## 2. Onboard resources (vendor numbering)

| # | Resource | # | Resource |
|---|---|---|---|
| 1 | ESP32-WROOM-32UE | 15 | Motor PH2.0 6P, group A (encoder) |
| 2 | IPEX1 WiFi antenna connector | 16 | Motor PH2.0 2P, group A (no encoder) |
| 3 | LiDAR interface | 17 | Motor PH2.0 2P, group B (no encoder) |
| 4 | I²C peripheral expansion (OLED etc.) | 18 | AK09918C 3-axis magnetometer |
| 5 | Reset button | 19 | QMI8658C 6-axis IMU |
| 6 | Download button (GPIO 0 at power-up) | 20 | TB6612FNG motor driver |
| 7 | DC-DC 5 V regulator (powers Pi / Jetson) | 21 | Serial bus servo control circuit |
| 8 | Type-C (LiDAR) | 22 | TF card slot |
| 9 | Type-C (USB, ESP32 UART / upload) | 23 | 40-pin header (Pi / Horizon Sunrise X3) |
| 10 | XH2.54 power input, 7–13 V | 24 | 40-pin header (host pins) |
| 11 | INA219 | 25 | CP2102 for LiDAR data |
| 12 | Power ON/OFF switch | 26 | CP2102 for ESP32 |
| 13 | ST3215 serial bus servo interface | 27 | Automatic download circuit |
| 14 | Motor PH2.0 6P, group B (encoder) | | |

## 3. ESP32 GPIO map

From firmware `ugv_config.h`, the vendor tutorials, and the community.

| GPIO | Function | Direction | Notes |
|---|---|---|---|
| 0 | BOOT / download | in | Auto-download circuit |
| 1 / 3 | UART0 TX / RX | | CP2102N (USB-C) **and** the 40-pin host header (Pi pins 10 / 8). Both TX sources drive GPIO3; the bridge goes through 1 kΩ, so the host wins if both talk. Serial @ 115200 |
| 4 | IO4: PWM servo signal / `T:132` IO4 PWM / optional LiDAR RX jumper | out | LEDC ch 7, 200 Hz in UGV firmware |
| 5 | IO5: `T:132` IO5 PWM | out | LEDC ch 8, on 7-pin expansion header P3 |
| 12 / 13 / 14 / 15 | SD MISO / MOSI / SCK / CS | | HSPI, 80 MHz. GPIO12 pull-up deliberately not fitted (boot strap) |
| 16 / 27 | Encoder B: B_C2 / B_C1 | in | Pull-up, PH2.0 6P group B |
| 17 | AIN2 (motor A dir) | out | TB6612 |
| 18 / 19 | Servo bus RX / TX (UART1) | | 1 000 000 baud 8N1 |
| 21 | AIN1 (motor A dir) | out | TB6612 |
| 22 / 23 | BIN1 / BIN2 (motor B dir) | out | TB6612 |
| 25 | PWMA | out | LEDC ch 5, 100 kHz, 8-bit |
| 26 | PWMB | out | LEDC ch 6, 100 kHz, 8-bit |
| 32 / 33 | I²C SDA / SCL | | INA219, OLED, IMU (via level shifter) |
| 34 / 35 | Encoder A: A_C1 / A_C2 | in | Input-only pins |

Direction logic (firmware, `SET_MOTOR_DIR = false`): forward means IN1 HIGH and IN2 LOW. linorobot2 found
motor 1 = 17/21 and motor 2 = 23/22 with IN-A as forward. Group A = left, group B = right.

## 4. I²C bus (SDA 32 / SCL 33)

| Device | Address | Notes |
|---|---|---|
| INA219 | 0x42 | Battery voltage / current |
| SSD1306 OLED | 0x3C | 128 × 32 |
| QMI8658C | 0x6B (from address-pin wiring) | Behind an LSF0204 3.3 ↔ 1.8 V shifter. INT1/INT2 not connected to the ESP32 |
| AK09918C | 0x0C | Same 1.8 V domain |
| BMP280 | 0x77 (printed 0xEE 8-bit) | On the 1.8 V sub-bus; fitted status unknown |
| Raspberry Pi host | n/a | The bus is wired to the Pi's SDA1/SCL1 on the 40-pin header, so the host shares it. Don't run a second I²C master carelessly |

## 5. Power tree

```
Battery 3S (9–12.6 V) ─H1 XH2.54─► AO4407 (reverse protection) ─► SW1 slide switch ─► DC_IN ─┬─► TB6612 VM (motors)
                                                                                             ├─► servo headers H5/H6 V+
                                                                                             └─► INA219 shunt 0.01 Ω ─► VIN ─► MP8759 buck (~5.1 V)
                                                                                                    ─► AO4407 ideal diode ─► 5V rail ─┬─► 40-pin host 5 V, LiDAR
USB-C #1 VBUS ─MBR230─┐                                                                                                              ├─► 3.3 V LDO ─► ESP32, CP2102N
USB-C #2 VBUS ─MBR230─┴──────────────────────────────────────────────────────────────────────────────► 5V rail                    └─► RT9193-1.8 ─► IMU 1.8 V domain
```

Consequences (from the schematic):

- The INA219 measures the 5 V-buck branch only. Its voltage is the pack voltage, but motor and servo current are **not** in its current reading.
- USB-C alone back-powers the 5 V rail and the 40-pin header, so a connected Pi may try to run from the laptop's USB port.
- The community reports the INA219 reading about 0.65 V below the true pack voltage (input drop). Allow for this in low-battery thresholds.

## 6. Firmware architecture (v0.9, Arduino)

| File | Role |
|---|---|
| `WAVE_ROVER_V0.9.ino` | `setup()`: Serial 115200, I²C, OLED, INA219, IMU, LittleFS, WiFi, HTTP, ESP-NOW, `mm_settings(mainType)`, boot mission. `loop()`: serial JSON parse, heartbeat, IMU / INA updates, feedback flow |
| `json_cmd.h` | All `T` codes (see [json-command-set.md](../communication/json-command-set.md)) |
| `uart_ctrl.h` | `jsonCmdReceiveHandler()`: the `switch(T)` dispatcher |
| `movtion_module.h` | TB6612 LEDC control, `setGoalSpeed` (×512 open loop for mainType ≠ 3), PID (mainType 3), `rosCtrl`, heartbeat, speed-rate trims |
| `ugv_config.h` | Pins, constants, defaults (`mainType=1`, `HEART_BEAT_DELAY=3000`, `THRESHOLD_PWM=23`) |
| `ugv_advance.h` | `baseInfoFeedback()` (T:1001), missions, speed-rate |
| `IMU.cpp`, `QMI8658.*`, `AK09918.*`, `IMU_ctrl.h` | Sensor drivers, Mahony AHRS (Kp 4.5, Ki 1.0), `T:1002` |
| `battery_ctrl.h` | INA219_WE config |
| `oled_ctrl.h` | SSD1306 status screen |
| `wifi_ctrl.h`, `http_server.h`, `web_page.h` | WiFi AP/STA, `/js?json=` handler, web UI HTML (customise here) |
| `esp_now_ctrl.h` | ESP-NOW leader / follower |
| `files_ctrl.h` | LittleFS file and mission commands |
| `gimbal_module.h`, `RoArm-M2_module.h` | Pan-tilt and arm (bus servos) |
| `build/esp32.esp32.esp32/*.bin` | Prebuilt image (flash with esptool or the Waveshare download tool) |

Upstream `ugv_base_general` is newer. It adds ICM-20948 support (`Adafruit_ICM20X`) alongside QMI8658, so IMU chips may differ by production run.

## 7. Development setup

See [docs/guides/arduino-ide-setup.md](../../guides/arduino-ide-setup.md). Summary:

- ESP32 Arduino core **2.0.11**. Core 3.x breaks `ledcSetup` / `ledcAttachPin`.
- Board **ESP32 Dev Module**.
- Libraries: ArduinoJson, LittleFS, Adafruit_SSD1306, INA219_WE, ESP32Encoder, PID_v2, SimpleKalmanFilter, Adafruit_ICM20X, Adafruit_ICM20948, Adafruit_Sensor, plus SCServo (copy).
- Flash the factory image with `flash_download_tool_3.9.5.exe`: ESP32, Factory mode, up to 921600 baud. See [firmware](../firmware/README.md).

## 8. Vendor tutorial constants

| Tutorial | Demo | Key constants |
|---|---|---|
| Motor with encoder: RPM | `speedget.ino` | Encoders A 35/34, B 16/27; 100 ms window; example motor 1:42 × 11 PPR = 462 |
| Motor direction | `motorCtrl.ino` | PWMA 25, AIN1 21, AIN2 17, PWMB 26, BIN1 22, BIN2 23; 100 kHz; MIN_PWM 51 |
| PID speed loop | `speedLoopCtrl` | Kp 0.05, Ki 0.05, Kd 0; target 100 rpm |
| Motor without encoder | `nospeedget.ino` | LEDC ch 0 / 1 (needs core 2.x) |
| ST3215 servo | `Servo.ino` | Serial1 1 Mbaud, RX 18, TX 19; `WritePosEx(id,pos,spd,acc)`; 4096 steps/rev |
| PWM servo | `pwmServo.ino` | GPIO 4, ESP32Servo |
| IMU | `9DOF_Demo.ino` | Prints R / P / Y / T at 115200 |
| SD card | `SDCard.ino` | SCK 14, MISO 12, MOSI 13, CS 15, HSPI 80 MHz |
| INA219 | `INA219.ino` | 0x42, BIT_MODE_9, PG_320, BRNG_16, 0.01 Ω |
| OLED | `SSD1306.ino` | 128 × 32 @ 0x3C, SDA 32 / SCL 33 |
| LiDAR / ROS 2 | ldlidar_stl_ros2 | LD19 @ 230400, `/dev/ttyUSB0`, `ld19.launch.py` |

## 9. LiDAR passthrough

Per the schematic, the LiDAR port is **receive-only**: LiDAR TX goes to the second CP2102N (U3) and out on USB-C #2, and the LiDAR's RX pin is unconnected. The host reads the LiDAR at 230400. The LiDAR TX also appears on expansion header P3 pin 6, so you can jumper it to an ESP32 input (the vendor says "RX"; the community used IO4). The vendor warns this loads the ESP32.

## 10. Gotchas

- No COM port: install the CP210x driver (`https://files.waveshare.com/wiki/common/CP210x_USB_TO_UART.zip`).
- Reaching the USB-C port on a WAVE ROVER means removing the top. The middle Type-C is the ESP32 one.
- The 40-pin UART shares UART0 with the USB CP2102. Do not drive both at once. Garbled 40-pin links are common: disable the Pi serial console, or just use USB.
- An upside-down Jetson adapter can hold the ESP32 boot pin wrong (community).
- Uploading the bare tutorial sketches overwrites the rover firmware. Re-flash the factory image to restore the web UI.
- `uartCmdEcho` defaults on: every command is echoed. Turn it off with `{"T":143,"cmd":0}`.
