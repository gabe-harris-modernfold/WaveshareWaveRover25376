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

**On this unit (2026-12-19):** the board is moved out of the chassis onto a printed [driver plate](driver-plate.md) on the
deck's brass standoffs, still components down, with the I²C expansion board in front of it.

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
| Display | External 0.91" SSD1306 OLED on the I²C expansion port. Module 46.28 × 14 mm, glass 30 × 12 mm, two Ø3 holes (owner calipers 2026-12-19); CAD: `python cad/oled.py`. Box hood: centre of the rear wall, facing back, glass in a window, two M2.5 screws (`HoodSensors.oled*`) |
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
| 4 | IO4: PWM servo signal / `T:132` IO4 PWM / optional LiDAR RX jumper | out | LEDC ch 7, 200 Hz in UGV firmware. Project firmware from 2026-12-22: held low for the [motor card](../drivetrain/motor-card.md) (BIN2), `T:132` ignored |
| 5 | IO5: `T:132` IO5 PWM | out | LEDC ch 8, on 7-pin expansion header P3. Project firmware from 2026-12-22: held low for the motor card (AIN2) |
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
| BMP280 | 0x77 (printed 0xEE 8-bit) | **Not fitted on this unit**: no ACK at 0x77 in the `T:145` bus scan (2026-12-19). Footprint only |
| DFRobot SEN0628 8×8 ToF | 0x30 | **Added by the owner (2026-12-19)** on the P1 header. Power VIN from P1's 3.3 V: its 10 k pull-ups go to VIN. Stock firmware never reads it |
| DFRobot SEN0610 C4001 radar | 0x2A | **Added by the owner (2026-12-19)** on the P1 header; answers in the bus scan (I²C mode). Stock firmware never reads it. Supply current not published ⚠️ |
| AMG8833 Grid-EYE thermal array | 0x69 | **Added by the owner (2026-12-19)** on the P1 header (AD0 high); answers in the bus scan. Project firmware reads it (`T:151`, or in the background with `T:152`). About 4.5 mA |
| AS7341 spectral sensor | 0x39 | **Added by the owner (2026-12-19)** on the P1 header; answers in the bus scan. Stock firmware never reads it. Keep its LED current low on this rail (see [sensors](../sensors/README.md#integration-of-both-both-on-the-esp32-bus-since-2026-12-19)) |
| EZ-Robot JD RGB Eyes | 0x50 | **Added by the owner (2026-12-19)** on the P1 header. Write-only. Stock firmware never drives it |
| DFRobot DFR0760 speech synthesis module | 0x40 | **Added by the owner (2026-12-21)** on P1, mode switch on I²C (knocked to UART it silences the whole bus, see [known issues](../../known-issues.md)); answers in the bus scan. Address not settable ⚠️, so the motor card's FL INA219 uses 0x48. Project firmware speaks through it: `{"T":159,"say":…}` (`speech.h`). Up to 160 mA while speaking ⚠️ |
| Host (Orange Pi Zero 2W) | n/a | The bus is wired to header pins 3/5 (Orange Pi TWI1, overlay `pi-i2c1`, off by default), so the host shares it. Don't run a second I²C master carelessly |

### P1 expansion header: what is plugged in (owner, 2026-12-19)

The 4-pin P1 header (1 = 3V3, 2 = GND, 3 = SDA 32, 4 = SCL 33, from the schematic) is broken out with a Dupont I²C
splitter (a passive blue "I2C Expansion Board": 21.21 × 40 mm, four Ø3 corner holes, ten 2.54 mm rows of GND VCC SCL
SDA plus a right-angle 1 × 4 input, owner 2026-12-19; CAD: `python cad/i2c_hub.py`). Ports from the input end, owner
2026-12-19: 1 AMG8833, 2 JD RGB Eyes, 3 C4001 radar, 4 SEN0628 ToF, 5 AS7341, 6 OLED, 7–10 empty; the P1 lead plugs
into the right-angle input header. It started with three devices: the **stock SSD1306 OLED (0x3C)**, the **SEN0628 8×8 ToF (0x30)** and the **JD RGB Eyes
(0x50)**. **Confirmed by the `{"T":145}` bus scan on 2026-12-19** (project firmware, USB power, three identical scans):
`0x0C, 0x30, 0x3C, 0x42, 0x50, 0x6B`. Every expected device ACKs and nothing unexpected answers. 0x77 is absent, so the
BMP280 is not fitted. The board ran from USB only (`v` read 0.63 V, battery off). Later the same day the owner added an
**AS7341 spectral sensor** to the splitter; the scan then read `0x0C, 0x30, 0x39, 0x3C, 0x42, 0x50, 0x6B` (three
identical scans). After that the owner added the **SEN0610 C4001 mmWave radar**; the scan then read
`0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x42, 0x50, 0x6B` (three identical scans). Then the **AMG8833** thermal array: the
first scan after wiring did not find it; after the owner rechecked the wiring the scan read
`0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x42, 0x50, 0x69, 0x6B` (three identical scans). On 2026-12-21 the owner added the
**DFR0760 speech synthesis module** (I²C mode; splitter port not recorded ⚠️): four identical full scans read
`0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x40, 0x42, 0x50, 0x69, 0x6B`, 16.0–16.1 ms of bus time, every earlier device still there.

**Scan speed and the presence map (project firmware, 2026-12-19).** A full scan (112 addresses) takes 15.9 ms on the
bus; `{"T":145,"q":1}` probes only the known addresses in 1.6 ms (measured with ten; eleven since 0x40 was named). Round trip over USB is about 40 ms and 25 ms:
the rest is the serial link and the reply. During a scan the `Wire` timeout drops to 5 ms, so a stuck bus costs at most
about 0.6 s instead of 5.6 s. The reply names each address, and lists any that appeared or vanished since the last
scan. A quick scan at the end of `setup()` fills a presence map, and the sensor poller (`T:152`) keeps it current:
a sensor that stops answering is marked absent, and present again when it answers.

- **Addresses:** the bus holds 0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x40, 0x42, 0x50, 0x69 and 0x6B. No clashes (0x69 AMG8833 vs 0x6B QMI8658C are distinct). The planned motor-card INA219s must keep off 0x40 (speech) and 0x42: FL 0x48, FR 0x41, RL 0x44, RR 0x45.
- **Only the ESP32 can use them.** The host must never enable `pi-i2c1`, header pins 3/5 (project rule), so the earlier plan of reading the
  SEN0628 on the Zero's bus 3 no longer applies. Both new devices need custom firmware: a ToF read for the reflex safety
  layer (and forwarding in a feedback frame), and an eyes driver for the emotes.
- **Supply:** P1's 3.3 V comes from the board's AMS1117-3.3 that also feeds the ESP32. Added load is about 80 mA (SEN0628)
  plus 15 mA at most (eyes), plus the AS7341 board (a few mA, more if its white LEDs run from this rail ⚠️: up to 20 mA more for under 2 s during an emote light flash or a lit `T:149` reading), plus the SEN0610 radar (not published ⚠️), plus the AMG8833 (about 4.5 mA), well inside the LDO's rating, but it all becomes LDO heat from the 5 V rail.
  The DFR0760 speech module (2026-12-21) changes that: DFRobot gives up to 160 mA while it speaks (resellers say
  under 50 mA ⚠️), so P1 can draw about 0.3 A in bursts on top of the ESP32's Wi-Fi peaks, roughly 1 W in the
  AMS1117 ⚠️. If the ESP32 browns out or resets while it talks, feed the module's VCC from 5 V instead (it takes
  3.3–5 V), but only after checking it has no I²C pull-ups to its own VCC ⚠️, which would put 5 V on GPIO32/33.
- **Pull-ups:** board 4.7 k (R39/R40) in parallel with SEN0628 10 k, the AS7341 board's (likely 10 k ⚠️), the SEN0610's (if any ⚠️), the AMG8833 board's 10 k, the DFR0760's (if any ⚠️), the OLED module's and the eyes' own (values
  unknown ⚠️), and the host's own on header pins 3/5 (1.8 k on a Raspberry Pi; not documented for the Orange Pi Zero 2W ⚠️). With 1.8 k: roughly 0.78 k in total with the AS7341 and AMG8833 (more if the radar has its own), about 4.2 mA sink at 3.3 V. That is a
  little above the I²C 3 mA figure. Most parts cope, but if the bus is flaky, remove the OLED's pull-ups first ⚠️.
- **Bus time:** stock firmware runs `Wire` at the default 100 kHz. A full 128 × 32 OLED refresh is about 50 ms of bus time,
  and an 8×8 ToF frame (64 × 2 bytes plus framing) is roughly 15 ms. Reading the ToF at 15 Hz in `loop()` beside the
  IMU and OLED will stretch the loop, and the vendor IMU fusion assumes a fixed dt of 0.048 s (the project build of 2026-12-22 measures it). Measure the loop rate before and
  after (open question 20), and consider 400 kHz (open question 21). **Measured 2026-12-19:** with the poller reading
ToF and AMG8833 every 200 ms, AS7341 every 1 s and the radar every 100 ms, `T:1001` still streamed at 55 frames/s
(124/s with the poller off, with no extra delay) and no read failed in 15 s. The drop is the 115200-baud link
filling up (the longest frame was 457 bytes); the loop itself kept up.
- **SEN0628 clock stretching:** its RP2040 answers commands after a short processing delay. Keep the ESP32 `Wire` timeout
  short so a stuck ToF cannot hang the motor loop ⚠️ not yet tested.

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
- USB-C alone back-powers the 5 V rail and the 40-pin header, so a connected host may try to run from the laptop's USB port.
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

### Dupont breakouts on this unit (owner, 2026-12-19)

- **Jumper / expansion pins:** all of the board's jumper pins are brought out on two female Dupont housings, a
  **1 × 6** and a **1 × 3** (2.54 mm). The schematic's jumper-capable headers are P3 (7 pins: IO5, 3V3, GND, IO16,
  IO27, LiDAR TX `CP_RX`, U0RX) and H2 (3 pins: IO4, 5 V, GND).
  - **1 × 3 = power: GND, 5 V, 3V3** (owner, 2026-12-19: GND at one end, 3V3 at the other, owner says "likely right"; which end is pin 1 not recorded ⚠️).
    The two GNDs (P3-3, H2-3) share one pin.
  - **1 × 6 = the six signals**, by elimination: IO4, IO5, IO16, IO27, LiDAR TX (`CP_RX`) and U0RX (GPIO3). Inferred,
    not confirmed ⚠️, and the order is not recorded ([open question 40](../../ai-context/open-questions.md)). Meter
    each pin before using it. Mind that U0RX is the ESP32's serial RX (shared with USB and the Pi header), and IO16/IO27
    are encoder B's lines.
- **LiDAR port (H7):** also on a **female Dupont** housing, instead of the stock PH2.0 4P socket. A LiDAR now needs a
  cable ending in **male** Dupont pins (or loose male jumpers), not the PH2.0 ↔ ZH1.5 cable. Keep H7's order:
  1 LiDAR TX, 2 NC, 3 GND, 4 5 V.
- **Consequence:** the LiDAR → ESP32 jumper (P3-6 to IO4 or another input) is now a male–male jumper wire between two
  housings, with no soldering. Before using it, confirm on the meter that the pin you take as `CP_RX` reads the LiDAR's
  TX, and remember IO4 also drives the PWM servo and `T:132`.

## 10. Gotchas

- No COM port: install the CP210x driver (`https://files.waveshare.com/wiki/common/CP210x_USB_TO_UART.zip`). On Windows 11 the CP2102N enumerated as "CP2102N USB to UART Bridge Controller" with error Code 28 (no driver) and Windows did not fetch one. The zip's `CP210x_WIN10…/silabser.inf` (v10.1.10.103, WHQL-signed) fixed it: `pnputil /add-driver silabser.inf /install` from an elevated prompt. It then shows as "Silicon Labs CP210x USB to UART Bridge (COMx)" (verified on this unit, 2026-12-17).
- Reaching the USB-C port on a WAVE ROVER means removing the top. With the clear top panel off you look at the board's **underside**, so the silkscreen labels can't be read. Two USB-C ports sit next to the TF slot: the one **nearest the TF slot is the ESP32 port** (verified on this unit, 2026-12-17: boot log on connect and a `T:1001` reply to `{"T":130}`). The other is the receive-only LiDAR port.
- Both ports enumerate identically (CP2102N, VID 10C4 / PID EA60, same driver name), so the COM name doesn't say which one you're on. Plug in one at a time: `Find-RoverPort` (`firmware/tools/env.ps1`, used by the build, flash and monitor scripts) takes the first CP210x it finds.
- The 40-pin UART shares UART0 with the USB CP2102. Do not drive both at once. Garbled 40-pin links are common: disable the host's serial console (the Orange Pi has it on by default), or just use USB.
- An upside-down Jetson adapter can hold the ESP32 boot pin wrong (community).
- Uploading the bare tutorial sketches overwrites the rover firmware. Re-flash the factory image to restore the web UI.
- `uartCmdEcho` defaults on: every command is echoed. Turn it off with `{"T":143,"cmd":0}`.

## 11. Spare capacity and upgrade paths

With stock firmware the board only does open-loop PWM, IMU, battery voltage and OLED. Much of the hardware is wired
but unused. Ranked by value for the [thin-robot / server architecture](../../project/architecture.md).

| # | Capability | State today | What it unlocks | Cost / effort |
|---|---|---|---|---|
| 1 | **Wheel encoders** | Inputs wired (A: GPIO 34/35, B: GPIO 16/27 via PH2.0 6P). Firmware has ESP32Encoder + PID + `T:2`, but `initEncoders()` is commented out and `mainType 1` forces open loop | Closed-loop speed (`T:13` in real m/s), wheel odometry for server SLAM, usable `T:1001` `L`/`R` | 2–4 × DCGM-N20 encoder motors (~$7 each, straight 1:1 cable, see [motors.md](../drivetrain/motors.md)) + firmware change |
| 2 | **Reflex safety layer** (custom firmware) | ESP32 dual-core 240 MHz, mostly idle | Link-independent: ToF obstacle stop, IMU tilt/stuck stop, low-battery motor cut, validated heartbeat (fixes `T:136` ≤ 0 defect). SEN0628 (0x30) could move to the ESP32 I²C bus (no clash with 0x0C/0x3C/0x42/0x6B/0x77) so the stop never leaves the board | Firmware work only |
| 3 | **ST3215 bus-servo port** | Unused. 1 Mbaud, up to 253 IDs, switched 5 A supply | Pan-tilt sensor/camera head (`T:133`–`T:141`, IMU-stabilised `T:137`) or RoArm-M2-S arm (`T:101`–`T:144`), supported in stock firmware | Servos + bracket |
| 4 | **IO4 / IO5 PWM** (`T:132`) | Usable from the host on stock firmware; off in the project firmware from 2026-12-22 (`REAR_BRIDGE_PINS`), the motor card uses the pins | Headlights / IR illuminator, status LEDs, buzzer, one small PWM servo on GPIO 4 (switch loads through a MOSFET) | Trivial |
| 5 | **TF card slot** (HSPI) | Unused by WAVE ROVER firmware | Black-box log (commands, IMU, battery, faults) that survives link loss and the Zero's read-only root | Firmware work |
| 6 | **Missions / `boot.mission`** (`T:220`–`T:242`, `T:602`) | Available | Persistent boot defaults (heartbeat, feedback stream), scripted self-tests | None |
| 7 | **ESP-NOW** (`T:300`–`T:305`) | Available | Independent handheld e-stop / remote that works with Wi-Fi or server down | Spare ESP32 board (~$5) |
| 8 | **Second CP2102N (LiDAR port)** | Receive-only LiDAR → USB-C #2; LiDAR TX also on P3 pin 6 | LiDAR into the Orange Pi Zero 2W's USB1 port; optional jumper to an ESP32 input for close-range stops (vendor warns of CPU load) | Cable / jumper |
| 9 | **Power headroom** | MP8759 5 V / 5 A buck | Orange Pi Zero 2W (allow 2 A until measured ⚠️) + LiDAR + camera + sensors fit with margin | n/a |
| 10 | **Per-motor current** (added hardware) | TB6612 has no current sense; driver INA219 (0x42) excludes the motors | Stall/jam and slip detection, a load signal for the reflex layer | 4 × INA219 in the motor leads, see [current-sensing.md](../drivetrain/current-sensing.md) |

### Limits

- **Unclaimed GPIO is almost zero, but some can be reclaimed.** Flash (6–11), motors, SD, servo bus, I²C, UART0 and the
  encoder inputs take nearly every pin, and 34–39 are input-only. On the WAVE ROVER, which has no encoders, four
  output-capable pins are free without losing a stock feature you use: **16 and 27** (encoder B, also on P3-4/P3-5) and
  **4 and 5** (H2 servo header and P3-1, given up from `T:132` and the PWM servo). Giving up the SD card frees 12–15
  (12 and 15 are strapping pins), and giving up the bus servos frees 18/19. Enough for a
  [second H-bridge](../drivetrain/rear-h-bridge.md#control-path) in two-pin mode. Otherwise expand via I²C, the servo
  bus, or the Zero's add-on I²C bus (pins 27/28).
- **Shared buses:** the 40-pin UART shares UART0 with USB; the host's header pins 3/5 are the ESP32's I²C bus.
- **TB6612FNG:** 1.2 A average / 3.2 A peak per channel, each channel driving two N20s. Fine for stock motors; the ceiling
  for bigger ones.
- **No heavy compute** on the ESP32. Vision and SLAM stay on the server.

### Recommended path

1. Encoder motors (odometry the server needs).
2. Custom firmware: reflex safety layer + closed-loop speed.
3. ESP-NOW handheld e-stop.
4. Pan-tilt head on the servo bus.

Steps 1 + 2 turn the board from a motor driver into a real-time controller.
