# Waveshare WAVE ROVER — Technical Report and Community Field Review

Prepared December 14, 2026. Primary source: [Waveshare WAVE ROVER wiki](https://www.waveshare.com/wiki/WAVE_ROVER#Motor_Specifications). Owner reports come from Reddit, the RobotShop community forum, GitHub build logs and ROS repositories, Amazon/AliExpress reviews, YouTube reviews, and independent blogs. Each claim is cited inline. Anything marked **Analysis** is my own calculation from the published numbers, not a vendor or community claim.

---

## 1. Executive summary

The WAVE ROVER is a small (194 × 168 × 100 mm, 860 g), pre-assembled, skid-steer 4WD chassis. It has a 2 mm 5052 aluminium body, four N20 gear motors with no encoders, an ESP32 "General Driver for Robots" board, and a 3S 18650 UPS power module. It sells for about $90–$130 ([Waveshare product page](https://www.waveshare.com/wave-rover.htm), [RobotShop](https://www.robotshop.com/products/waveshare-wave-rover-flexible-expandable-4wd-mobile-robot-chassis-full-metal-body-esp32-module-us), [Amazon BE](https://www.amazon.com.be/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).

Owners mostly agree on these points:

- **Strengths:** the metal build feels solid ("some heft," "very nicely built") ([Reddit r/robotics](https://www.reddit.com/r/robotics/comments/178uy1o/does_anyone_have_feedback_to_share_about_the/)). You can drive it straight out of the box from a browser with no app ([Code Tech Toys review](https://www.youtube.com/watch?v=2faRUwIWVSA)). The firmware is genuinely open source, and the JSON command API is simple and works over USB, UART, HTTP, and ESP-NOW ([Waveshare wiki](https://www.waveshare.com/wiki/WAVE_ROVER)). The ESP32 board is good value ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)).
- **Weaknesses:**
  - There are no wheel encoders, so there is no wheel odometry. One Amazon reviewer called it "practically unusable for ROS" ([Amazon ZA](https://www.amazon.co.za/Waveshare-WAVE-ROVER-Flexible-Expandable/dp/B0CF55LM6Q)).
  - The N20 motors are weak under load. Owners report it struggling on carpet, stalling below full throttle with a Jetson on board ([ArshamFN build log](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/0000-test-logs.md)), and refusing to turn with extra sensors mounted ([Amazon ZA](https://www.amazon.co.za/Waveshare-WAVE-ROVER-Flexible-Expandable/dp/B0CF55LM6Q)).
  - The fused yaw from the IMU is "close to useless" ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)).
  - Documentation is scattered and sometimes wrong (see §3 and §10).
- **Ratings:** Amazon shows about 3.4–3.6/5 from roughly 60 ratings worldwide. Comments on build quality are about 10:1 positive, while comments on functionality are about 1:6 negative ([Amazon AU](https://www.amazon.com.au/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).

**Bottom line:** it is an excellent light-payload teaching, teleop, and ESP32 platform. It is a poor fit for ROS 2 Nav2/SLAM with a Jetson-class payload unless you add odometry and keep the weight low. At least one serious builder switched to the encoder-equipped UGV02 for exactly that reason ([ArshamFN](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover)).

---

## 2. Official specifications (consolidated)

| Parameter | Value | Source |
|---|---|---|
| Dimensions | 194 × 168 × 100 mm; chassis height 33.70 mm | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Upper mounting surface | 17,551 mm² | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Weight | 860 g (Amazon lists 2.6 lb / 1.18 kg, which likely includes packaging) | [Waveshare](https://www.waveshare.com/wave-rover.htm), [Amazon AU](https://www.amazon.com.au/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q) |
| Body | 2 mm 5052 aluminium alloy | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Wheels | 80 mm dia × 42.5 mm wide; nylon hubs, rubber tyres | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Drive | 4 × N20 12 V "200 RPM" gear motors, "1.5 W × 4"; skid steer, 0 m turning radius | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Max speed (claimed) | 1.25 m/s (4.5 km/h) | [Waveshare](https://www.waveshare.com/wave-rover.htm), [Amazon ES](https://www.amazon.es/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q) |
| Payload | 0.8 kg | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Obstacle / climb | 40 mm vertical step / 22° slope | [Waveshare](https://www.waveshare.com/wave-rover.htm) |
| Power | 3S 18650 UPS (cells not included), 12.6 V 2 A charger included | [Waveshare wiki](https://www.waveshare.com/wiki/WAVE_ROVER), [Robot Central](https://robotcentral.store/product/wave-rover-4wd-robot-chassis-esp32/) |
| Controller | ESP32 General Driver for Robots (Wi-Fi AP/STA, BT, ESP-NOW) | [Waveshare wiki](https://www.waveshare.com/wiki/WAVE_ROVER) |
| Display | 0.91" 128×32 OLED (SSD1306) | [Open Hardware Directory](https://openhardware.directory/devices/waveshare-wave-rover) |
| Interfaces | UART, I²C, serial-bus-servo (ST3215), TF card, PWM, 40-pin host header, LiDAR UART-to-USB | [Waveshare](https://www.waveshare.com/wave-rover.htm), [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/) |
| Mounting | Plate for Pi 4B/5, Pi Zero, Jetson Nano/Orin Nano, LD19/STL-27L LiDAR, pan-tilt | [Waveshare wiki](https://www.waveshare.com/wiki/WAVE_ROVER) |
| Part no. / warranty | 25376; 12-month warranty, 15-day return (Waveshare store) | [PiShop](https://www.pishop.us/product/wave-rover-4wd-mobile-robot-chassis-full-metal-body-onboard-esp32-module/), [Waveshare](https://www.waveshare.com/wave-rover.htm) |

Street prices: $89.99 from Waveshare direct (shipping extra), $99–$103 in the US from Amazon, PiShop, and RobotShop, €128.99 on Amazon BE, and about $118 on AliExpress ([whatro.bot](https://whatro.bot/robot/waveshare-wave-rover/), [RobotShop](https://www.robotshop.com/products/waveshare-wave-rover-flexible-expandable-4wd-mobile-robot-chassis-full-metal-body-esp32-module-us), [AliExpress](https://www.aliexpress.com/item/1005006337972367.html)).

---

## 3. Motor specifications — deep dive

### 3.1 What the wiki says

From the [Motor Specifications section](https://www.waveshare.com/wiki/WAVE_ROVER#Motor_Specifications):

| Item | Value |
|---|---|
| Model | GF12-N20 Motor 12V200rpm Gearbox |
| Rated voltage | 12 V |
| Rated current | 0.055 A |
| Locked-rotor (stall) current | 0.45 A |
| Rated torque | 0.09 kg·cm |
| Locked-rotor torque | 0.7 kg·cm |
| Rated output power | 1.5 W |
| No-load speed | 66 ± 10% RPM |
| Motor size | 34 × 12 mm |
| Output shaft | 4 × 10 mm (D-shaft) |

### 3.2 Internal inconsistencies (Analysis)

The published numbers do not agree with each other:

1. **Speed.** The model name says 200 RPM, but the table says 66 RPM no-load. With 80 mm wheels (circumference 0.2513 m):
   - 200 RPM gives 0.84 m/s.
   - 66 RPM gives 0.28 m/s.
   - The advertised 1.25 m/s would need about 298 RPM at the wheel. Neither motor figure supports it.

   One owner's Nav2 configuration notes call 1.25 m/s "optimistic" and estimate the real top speed at about 0.85 m/s ([amurshid/autonomous-rover SYSTEM_NOTES](https://github.com/amurshid/autonomous-rover/blob/main/SYSTEM_NOTES.md)), which matches the 200 RPM case almost exactly. A DPRG presenter tentatively remembered about 7 ft/s (≈2.1 m/s) in fast mode, but said he wasn't sure ([Iron Reign / DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4)). Treat about 0.8 m/s on a fresh pack as realistic.
2. **Power.** "Rated output power 1.5 W" cannot be right:
   - At rated current, electrical input is only 12 V × 0.055 A = 0.66 W.
   - The maximum mechanical output of a DC motor is about ¼ × stall torque × no-load speed = ¼ × 0.0687 N·m × 20.9 rad/s ≈ 0.36 W at 200 RPM (≈0.12 W at 66 RPM).
   - The 1.5 W figure is probably a catalogue number for the N20 motor family, not this gearing. A Purdue student team using this chassis did the same check and got 0.66 W rated and 5.4 W at stall per motor ([Purdue ECE 477 Group 3 spec](https://engineering.purdue.edu/477grp3/Files/docs/A2%20-%20Functional%20Specification.docx)).
3. **Gear ratio.** Waveshare does not publish it. The DPRG presenter described the motors as 12 V, 200:1 gear motors ([DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4)). Waveshare's own encoder-equipped N20 at 12 V/200 RPM is geared 1:150 ([DCGM-N20-12V-EN-200RPM wiki](https://www.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM)).

### 3.3 What the torque means for real driving (Analysis)

Assumptions: wheel radius 0.04 m, 1 kg·cm = 0.0981 N·m, empty mass 0.86 kg, and maximum payload 0.8 kg (1.66 kg total).

| Quantity | Per wheel | All four wheels |
|---|---|---|
| Stall tractive force (0.7 kg·cm) | 1.72 N | 6.87 N |
| Rated tractive force (0.09 kg·cm) | 0.22 N | 0.88 N |

- **22° slope:** the downhill force is m·g·sin22° = 3.2 N empty and 6.1 N at full payload. Fully loaded, that is about 89% of combined stall torque. The rover would barely creep, at near-stall current. The 22° rating is realistic only when lightly loaded.
- **Skid-steer point turns:** these are the main problem. With the wheelbase roughly equal to the track (about 0.15 m, per [amurshid notes](https://github.com/amurshid/autonomous-rover/blob/main/SYSTEM_NOTES.md)) and rubber-on-floor lateral friction μ ≈ 0.6–0.8, each wheel needs about μ·W·L/(4B) ≈ μ·W/4 of drive force to scrub around:
  - Empty: ≈1.3–1.7 N per wheel, already 75–100% of stall.
  - With 0.8 kg payload: ≈2.4–3.3 N per wheel, above stall.

  This explains the Amazon reports that it "would not turn with additional sensors attached" ([Amazon AU](https://www.amazon.com.au/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)), the carpet stalls in [ArshamFN's log](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/0000-test-logs.md), and the large spin deadband measured by amurshid (see 3.4).
- **Continuous duty:** the rated torque gives under 1 N of total tractive force, which is roughly the rolling resistance of a loaded rover on carpet. Sustained heavy-payload driving will run the motors well above their rated point.

### 3.4 Community measurements of motor behaviour

- **Deadband:** the minimum command needed to move is about 0.05 (out of 0.5) going straight and about 0.18 when spinning, on a bare floor. Carpet needs more (not measured). At low angular commands the rover does not rotate at all. This locked up Nav2's Regulated Pure Pursuit (RPP) controller until the builder set `max_angular_accel: 200.0`, `rotate_to_heading_angular_vel: 10.0`, and `max_rotational_vel: 10.0` ([amurshid SYSTEM_NOTES](https://github.com/amurshid/autonomous-rover/blob/main/SYSTEM_NOTES.md)).
- **Low-PWM behaviour:** Waveshare itself warns that "the motor may not rotate when the absolute value of the PWM is too small" ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).
- **Power draw:** one builder budgeted the four N20s at 2.6 W idle, 6.5 W typical, and 17 W peak ([ArshamFN session 004](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/2026-02-24-session-004-power-architecture-LiDAR-integration-ROS2-motor-control.md)).
- **Durability:**
  - "Gears lack robustness a bit" ([Reddit](https://www.reddit.com/r/robotics/comments/178uy1o/does_anyone_have_feedback_to_share_about_the/)).
  - Wheels press directly onto the gearbox output shaft, with a warning not to step on it ([DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4)). *Note: on this project's unit the wheel sits on a brass hex coupler grub-screwed to the shaft, not a press fit ([robot-spec](../ai-context/robot-spec.md#mechanical)).*
  - One motor was dead on arrival, and loose wheels were reported more than once ([Amazon ZA](https://www.amazon.co.za/Waveshare-WAVE-ROVER-Flexible-Expandable/dp/B0CF55LM6Q), [Amazon ES](https://www.amazon.es/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).
- **Subjective feel:** the motors seem "underpowered for their size," yet the light rover still "zipped around" ([DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4)).
- **Carrying capacity (speculation):** a YouTube creator speculated the rover could carry **1 kg or less**. This was a guess, not a test ⚠️. Creator and video not yet recorded (source TODO). It is a carried load, not a pull. It sits in line with the vendor payload figure of 0.8 kg and above the derived pull limit of about 0.7 kgf ([robot-spec](../ai-context/robot-spec.md#drivetrain)), so a 1 kg payload would be near the ceiling.

### 3.5 Encoder upgrade path

Waveshare sells an encoder version of the same motor size, the DCGM-N20-12V-EN-200RPM ([wiki](https://www.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM)):

- 12 V, 200 RPM, 1:150 metal gearbox
- Stall torque ≥1.2 kg·cm (about 70% more than the stock 0.7 kg·cm)
- Stall current ≤1.1 A
- Hall encoder at 7 PPR × 150 = 1050 pulses per output revolution

Waveshare's demo pins for it are motor A PWM 25 / AIN 17, 21; motor B PWM 26 / BIN 22, 23; encoders A on GPIO 35/34 and B on GPIO 16/27. The demo runs a 100 ms PID loop at Kp = Ki = 0.05 ([same wiki](https://www.waveshare.com/wiki/DCGM-N20-12V-EN-200RPM)).

Caveats (Analysis):

- The General Driver has only **two** encoder ports ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)), so you would encode one wheel per side.
- Two upgraded motors per TB6612FNG channel could draw 2.2 A at stall. That is above the chip's 1.2 A average rating, though under its 3.2 A peak ([Toshiba TB6612FNG datasheet](https://cdn.sparkfun.com/datasheets/Robotics/TB6612FNG.pdf)). Use current limiting or soft ramps.
- The stock WAVE ROVER firmware treats `{"T":1}` speed as open-loop PWM. Closed-loop speed control (`T:13`, PID `T:2`) is documented as UGV01-only ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)), so expect to modify the firmware.

---

## 4. Driver board: General Driver for Robots

| Subsystem | Detail | Source |
|---|---|---|
| MCU | ESP32-WROOM-32 (some sources say -32UE with antenna connector), dual-core LX6 at 240 MHz, 520 KB SRAM, 4 MB flash | [Open Hardware Directory](https://openhardware.directory/devices/waveshare-wave-rover), [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/) |
| Motor driver | Toshiba TB6612FNG (VM 15 V max, 1.2 A avg / 3.2 A peak per channel) | [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/), [datasheet](https://cdn.sparkfun.com/datasheets/Robotics/TB6612FNG.pdf) |
| Motor pins | PWMA 25, AIN2 17, AIN1 21; PWMB 26, BIN1 22, BIN2 23 | [See Hiong blog](https://seehiong.github.io/posts/2024/09/wave-rover-setup-guide-and-troubleshooting-tips/) |
| Ports | 4 non-encoder motor ports (PH2.0 2-pin) + 2 encoder ports (PH2.0 6-pin) | [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/), [DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4) |
| IMU | QMI8658 6-axis + AK09918 magnetometer (9-axis); BMP280 barometer on some boards | [linorobot2 reference design](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |
| Power monitor | INA219, about 0.65 V below pack voltage because of an input diode | [linorobot2 reference design](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |
| I²C | SDA 32, SCL 33 | [linorobot2 reference design](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |
| Servo bus | UART on GPIO 18 (RX) / 19 (TX), for ST3215 servos | [Open Hardware Directory](https://openhardware.directory/devices/waveshare-wave-rover) |
| Host UART | ESP32 U0TX (GPIO 1) / U0RX (GPIO 3) to 40-pin header; the Pi is mounted upside down, Pi RX pin 10 and TX pin 8 | [vexown/wave_rover_driver](https://github.com/vexown/wave_rover_driver), [Reddit](https://www.reddit.com/r/robotics/comments/1o7ki1t/waveshare_rover_serial_control/) |
| USB | CP2102/CP2102N USB-UART on USB-C; a second USB-C bridges the LiDAR to the host | [Reddit](https://www.reddit.com/r/robotics/comments/1o7ki1t/waveshare_rover_serial_control/), [linorobot2](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |
| LiDAR | LD19 at 230400 baud. TX reaches ESP32 GPIO 4 only if you add a jumper (LIDAR pin to IO4) | [linorobot2](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |
| Input | DC 7–13 V on XH2.54 (9–12.6 V on 3S); on-board 5 V DC-DC for the host | [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/) |
| Standalone price | About $20–28 | [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/), [DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4) |

Notes on conflicting details:

- The linorobot2 changelog calls the USB bridge a CH340G running at 1.5 Mbaud ([changelog](https://github.com/hippo5329/linorobot2-cockpit/wiki/Change-Log)), while Waveshare support and other owners say CP2102. This may differ between board revisions, so check `lsusb`. This project's unit has the CP2102N (Windows reported VID 10C4 / PID EA60, "CP2102N USB to UART Bridge Controller", 2026-12-17).
- Waveshare's firmware lists libraries for both ICM-20948 and QMI8658-class IMUs ([ugv_base_general](https://github.com/waveshareteam/ugv_base_general)). My inference is that IMU chips have changed across production runs.
- linorobot2 found that a generic pin order drove both wheels backward on this board. Their fix is motor 1 = 17/21 and motor 2 = 23/22, with IN A as the forward input ([changelog](https://github.com/hippo5329/linorobot2-cockpit/wiki/Change-Log)).

---

## 5. Power system (3S UPS)

**Official description** ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)):

- 3 × 18650 cells in series, with an INA219 monitor and protection against overcharge, over-discharge, overcurrent, and short circuit.
- 5 V and 3.3 V outputs; you can drive while charging from the 12.6 V 2 A adapter.
- If the LED lights up when you insert the cells, the polarity is reversed. Do not charge in that state; Waveshare warns of an explosion risk.

**The "7800 mAh" claim (Analysis).** Cells in series add voltage, not capacity. Three 2600 mAh cells in 3S give a 2600 mAh pack at 11.1 V (≈29 Wh). One builder correctly rated his 3 × 3500 mAh pack at 38.85 Wh, with about 9 V UPS cutoff and 12.6 V full ([ArshamFN session 004](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/2026-02-24-session-004-power-architecture-LiDAR-integration-ROS2-motor-control.md)).

**Components found by owners.** The UPS uses an SY8286 5 V/5 A buck converter and an S-8254AA protection IC ([ArshamFN session 004](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/2026-02-24-session-004-power-architecture-LiDAR-integration-ROS2-motor-control.md)).

**Community-documented failure modes:**

- **5 V rail overload latch:** a Jetson Orin Nano drawing standby current from Type-C pushed the 5 V buck past its limit. The UPS made an "oscillating/squelching noise," and the only reset was physically pulling the batteries. The fix was to power the Jetson and the driver board from the BAT rail and reserve 5 V for the LiDAR and small peripherals. The builder notes the driver board alone sits near the 5 V rail's threshold ([ArshamFN session 004](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/2026-02-24-session-004-power-architecture-LiDAR-integration-ROS2-motor-control.md)).
- **Jetson 12 V feed:** only one UPS connector provides 12 V. jfjensen built a JST Y-splitter to share it between the Jetson and the driver board ([jfjensen/wave-rover](https://github.com/jfjensen/wave-rover)).
- **Cell choice:**
  - Use flat-top, high-current, unprotected cells such as the Panasonic NCR18650GA ([jfjensen](https://github.com/jfjensen/wave-rover)). Waveshare also recommends high-discharge cells ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).
  - Longer protected cells may not fit the bay ([DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4)).
- **Charging-only fault:** one owner's rover would "only power on now while plugged in," and Waveshare support was "not very helpful" ([RobotShop forum](https://community.robotshop.com/forum/t/waveshare-wave-rover-yeah-i-really-have-no-idea-what-im-doing-challenge-was-accepted-but-not-understood/106641)). My guess is that this points to a tripped protection IC or a dead cell.

**Runtime data points:**

- Waveshare's FAQ gives no runtime figure ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).
- About 30–40 minutes with a Pi Zero 2 W line follower (cells not stated) ([bartekp-i project report](https://github.com/bartekp-i/Waveshare_WaveRover_Line_Follower/blob/main/README.md)).
- About 56 minutes estimated for a Jetson Orin Nano in 15 W mode running SLAM, with a 25% derating ([ArshamFN](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/2026-02-24-session-004-power-architecture-LiDAR-integration-ROS2-motor-control.md)).
- Analysis: runtime in hours ≈ (pack Wh × 0.75) ÷ (≈1 W board + 2.6–6.5 W motors + host W).

---

## 6. Firmware and JSON control protocol

**Firmware.**

- The stock firmware is `ugv_base_general` (Arduino, GPL-3.0), shared with UGV01 and the old UGV02 ([GitHub](https://github.com/waveshareteam/ugv_base_general)). Current builds show "Version: 0.9" on the OLED at boot ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).
- To flash factory firmware, use Espressif `flash_download_tool_3.9.5.exe` with Chip = ESP32, WorkMode = Factory, up to 921600 baud. It can flash up to 8 units at once. You have to disassemble the rover to reach the USB-C port ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).
- An ESP-IDF port of the firmware exists at [vexown/wave_rover_driver](https://github.com/vexown/wave_rover_driver).

**Transports.**

- Wi-Fi AP "UGV" with password `12345678`; the web UI is at `192.168.4.1`.
- HTTP `GET /js?json=<cmd>`.
- USB or 40-pin UART at 115200 baud, newline-terminated.
- ESP-NOW unicast, multicast, and broadcast ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).

**Key commands** ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)):

| Command | JSON | Notes |
|---|---|---|
| Speed (recommended) | `{"T":1,"L":0.5,"R":0.5}` | −0.5…+0.5; on WAVE ROVER 0.5 = 100% PWM (open loop) |
| Raw PWM | `{"T":11,"L":164,"R":164}` | −255…+255, for debugging |
| ROS velocity | `{"T":13,"X":0.1,"Z":0.3}` | UGV01 only (needs encoders) |
| PID | `{"T":2,"P":200,"I":2500,"D":0,"L":255}` | UGV01 only |
| OLED text / restore | `{"T":3,"lineNum":0,"Text":"..."}` / `{"T":-3}` | 4 lines |
| IMU | `{"T":126}` | Heading, magnetometer, accelerometer, attitude, temperature |
| Base feedback | `{"T":130}`; continuous `{"T":131,"cmd":1}` | Continuous mode is the one suited to ROS |
| Echo | `{"T":143,"cmd":1}` | |
| IO4/IO5 PWM | `{"T":132,"IO4":255,"IO5":255}` | |
| Module type | `{"T":4,"cmd":0/1/3}` | None / RoArm-M2 / Gimbal |
| Pan-tilt | `{"T":133,"X":45,"Y":45,"SPD":0,"ACC":0}` | |
| Wi-Fi AP+STA | `{"T":404,"ap_ssid":"UGV","ap_password":"12345678","sta_ssid":"…","sta_password":"…"}` | Saved to flash |
| ESP-NOW off / on | `{"T":301,"mode":0}` / `{"T":301,"mode":3}` | Persist via `boot.mission` |

**Heartbeat.** The rover stops if it receives no motion command for 3 seconds, so hosts must resend commands continuously ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER)).

**Community protocol notes:**

- The wiki lists commands but not their response formats, so you have to discover the responses empirically ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)).
- The WAVE ROVER command set is a subset of the ROS Driver firmware's set ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)).
- Older firmware hard-coded the home Wi-Fi credentials. One reviewer also hit a source bug that rebooted the board while it connected to a router, and afterwards could not reach the IMU ([Amazon BE, 2★](https://www.amazon.com.be/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).
- One driver's README uses 1,000,000 baud ([antlassagne/ros2-wave-rover](https://github.com/antlassagne/ros2-wave-rover)). Everyone else uses 115200; check which firmware you are running.

---

## 7. Host integration — what owners learned

**Raspberry Pi**

- The Pi mounts upside down on the 40-pin socket and uses `/dev/ttyS0` / `serial0` ([waver_ros](https://github.com/livekit-examples/waver_ros)).
- Disable the serial login console: mask `serial-getty@ttyS0` and remove `console=serial0,115200` from `cmdline.txt`. Also add your user to the `dialout` group ([amurshid notes](https://github.com/amurshid/autonomous-rover/blob/main/SYSTEM_NOTES.md)).
- Waveshare's `ugv_rpi` repo provides a Pi 4B/5 host app with JupyterLab, plus an AccessPopup hotspot fallback ([wiki](https://www.waveshare.com/wiki/WAVE_ROVER), [ugv_rpi](https://github.com/waveshareteam/ugv_rpi)).
- On a Pi 4, Fast DDS starved the slam_toolbox and rf2o TF publishers. Use Cyclone DDS with `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` ([waver_ros](https://github.com/livekit-examples/waver_ros)).
- Standoffs for a Pi 4B are missing or insufficient, and there are no mounting instructions ([Amazon ES, luma 4★](https://www.amazon.es/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).

**Jetson Orin Nano** ([ArshamFN log](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/0000-test-logs.md)):

- An upside-down Jetson Nano Adapter (C) held the ESP32 boot pin at the wrong voltage.
- `ttyTHS1` produced corrupted data until RTS/CTS was enabled in `jetson-io` and pins 11–36 were jumpered. The builder eventually standardised on USB serial with a udev symlink at `/dev/rover`, at 115200 baud.
- One reviewer called the Jetson Nano support claim "basically false advertising" ([Amazon AU](https://www.amazon.com.au/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).

**The 40-pin UART header in general**

- One owner received a garbled stream from the chassis header (for example `:0500. -> {"1001L":,"R,...`) and could not get commands accepted through it. The same commands worked over the CP2102 USB port. Waveshare support did not clarify the header wiring ([Reddit r/robotics](https://www.reddit.com/r/robotics/comments/1o7ki1t/waveshare_rover_serial_control/)).
- My interpretation of the garbling is a baud or framing mismatch, or the console still running on the host UART.
- Consensus: when in doubt, use USB serial.

---

## 8. Open-source ecosystem (community projects)

| Project | What it does | Notes |
|---|---|---|
| [livekit-examples/waver_ros](https://github.com/livekit-examples/waver_ros) | ROS 2 stack: serial JSON bridge, IMU, RPLidar C1, IMX219, slam_toolbox + rf2o | Developer preview; tested on Pi 4 with Debian 13; includes gyro-bias calibration |
| [GGomezMorales/waver](https://github.com/GGomezMorales/waver) | ROS 2 Humble: URDF, Gazebo, mapping, Nav2, Docker | Pi 4 + LD19; under $300 build target |
| [antlassagne/ros2-wave-rover](https://github.com/antlassagne/ros2-wave-rover) | `cmd_vel` to UART driver in Docker (amd64/arm64) | Joypad support |
| [ArshamFN/WaveShare-Jetson-ROS2-Rover](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover) | Jetson Orin Nano Super + ROS 2 Humble SLAM; very detailed session logs | Migrated to UGV02 for encoders |
| [amurshid/autonomous-rover](https://github.com/amurshid/autonomous-rover) | Pi 4 (2 GB), LD19, Cartographer + Nav2, voice errands, visual relocalisation | Documented the deadband fix |
| [KD5VMF/Waveshare-Rover](https://github.com/KD5VMF/Waveshare-Rover) | Pi 4 + LD19 Python obstacle avoidance, multithreaded | "needs love" but works ([Reddit](https://www.reddit.com/r/robotics/comments/178uy1o/does_anyone_have_feedback_to_share_about_the/kwdf0k5/)) |
| [msanterre/wave_rover_serial](https://github.com/msanterre/wave_rover_serial) | `pip install wave_rover_serial` Python wrapper | Motors, servos, IMU, Wi-Fi |
| [vexown/wave_rover_driver](https://github.com/vexown/wave_rover_driver) | ESP-IDF rewrite of the lower-level firmware | GPL-3.0 |
| [jfjensen/wave-rover](https://github.com/jfjensen/wave-rover) | Jetson Orin Nano 8 GB hardware and power guide | Linked by Waveshare |
| [bartekp-i Line Follower](https://github.com/bartekp-i/Waveshare_WaveRover_Line_Follower/blob/main/README.md) | Pi Zero 2 W, IR + RGB sensor, Flask UI | IR worked well; RGB sensor had I²C problems |
| [linorobot2-cockpit General Driver design](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) | Replaces stock firmware with micro-ROS (Jazzy/Lyrical) at 1.5 Mbaud or Wi-Fi UDP | Measured /odom 46 Hz, IMU 40 Hz, LD19 10 Hz |

---

## 9. Community experiences by theme

**Unboxing and first use**

- There are no instructions in the box. One owner needed about an hour to find the wiki and the Wi-Fi password, after which it "looked and felt great" ([Reddit](https://www.reddit.com/r/robotics/comments/178uy1o/does_anyone_have_feedback_to_share_about_the/)).
- The browser control is praised: "that's such a great idea. It's so simple." The reviewer's earlier cloud-dependent robot was bricked when its maker shut down ([Code Tech Toys](https://www.youtube.com/watch?v=2faRUwIWVSA)).

**Build quality**

- Praise: "solid metal body is impressive" ([Amazon ES](https://www.amazon.es/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)) and "one of the best dev kits to date" ([Amazon AU](https://www.amazon.com.au/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).
- Complaints: the clear top cover broke, wheels arrived loose, and one motor was dead on arrival ([Amazon ZA](https://www.amazon.co.za/Waveshare-WAVE-ROVER-Flexible-Expandable/dp/B0CF55LM6Q)).

**Mobility**

- One owner chose it as a sturdy robot for a 4-year-old ([RobotShop forum](https://community.robotshop.com/forum/t/waveshare-wave-rover-yeah-i-really-have-no-idea-what-im-doing-challenge-was-accepted-but-not-understood/106641)).
- A Vine reviewer found it "stable and agile on challenging terrain" ([Amazon BE](https://www.amazon.com.be/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).
- Heavier builds go the other way: it was "chronically underpowered under the Jetson's payload," struggled on carpet, and stalled below full throttle ([ArshamFN](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/0000-test-logs.md)).
- A tall RoArm-M2-S arm makes it top-heavy; it toppled under fast or jerky motion ([See Hiong](https://seehiong.github.io/posts/2024/09/wave-rover-setup-guide-and-troubleshooting-tips/)).

**ROS and autonomy**

- Several Nav2/SLAM builds work using LiDAR odometry (rf2o or Cartographer) instead of wheel odometry ([waver_ros](https://github.com/livekit-examples/waver_ros), [amurshid](https://github.com/amurshid/autonomous-rover)).
- Critics cite the missing encoders ([Amazon ZA](https://www.amazon.co.za/Waveshare-WAVE-ROVER-Flexible-Expandable/dp/B0CF55LM6Q)). AliExpress buyers tag "missing encoder" most often: "It's just a pity that there are no encoders" ([AliExpress](https://www.aliexpress.com/item/1005006337972367.html)).

**IMU**

- Roll and pitch are a few degrees off on level ground but stable. Roll is usable to 90° and pitch to about 80°. Fused yaw "swings wildly" ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)).
- waver_ros publishes raw IMU and ships a gyro-bias calibration tool ([waver_ros](https://github.com/livekit-examples/waver_ros)).

**Programming**

- Uploading Waveshare's own `nospeedget.ino` demo needed `ledcSetup/ledcAttachPin` commented out to compile, which suggests an ESP32 Arduino core 3.x API change (my inference).
- After that upload the rover stopped responding to the web UI, and the motors didn't move. Reflashing the factory image fixed it ([See Hiong](https://seehiong.github.io/posts/2024/09/wave-rover-setup-guide-and-troubleshooting-tips/)).

**Ecosystem lock-in**

- Waveshare's LiDAR and serial-servo connectors and protocols don't match other brands ([DPRG talk](https://www.youtube.com/watch?v=V7W_0DC2Zw4)).
- The ecosystem "feels a little bit closed" ([Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/)).
- A MicroPython build out of the box was wished for ([Amazon BE, taro 5★](https://www.amazon.com.be/-/en/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q)).

---

## 10. Known issues and fixes

| Issue | Fix or workaround | Source |
|---|---|---|
| Can't find Wi-Fi password | SSID `UGV`, password `12345678`, `192.168.4.1` | [wiki](https://www.waveshare.com/wiki/WAVE_ROVER) |
| Motion stops after 3 s | Resend `T:1` commands at a few Hz or faster (heartbeat) | [wiki](https://www.waveshare.com/wiki/WAVE_ROVER) |
| Won't rotate at small commands (Nav2 stuck) | Spin deadband about 0.18; raise `max_angular_accel` to 200 | [amurshid](https://github.com/amurshid/autonomous-rover/blob/main/SYSTEM_NOTES.md) |
| Won't turn when loaded | Physics limit (§3.3): cut weight, lower the centre of gravity, use encoder N20s with higher torque | [Amazon AU](https://www.amazon.com.au/Waveshare-Flexible-Expandable-Chassis-Multiple/dp/B0CF55LM6Q), Analysis |
| 40-pin UART garbled or one-way | Use USB serial (CP2102); disable the Pi serial console; RTS/CTS on Jetson | [Reddit](https://www.reddit.com/r/robotics/comments/1o7ki1t/waveshare_rover_serial_control/), [ArshamFN](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/0000-test-logs.md) |
| UPS squeal / latch-off with Jetson | Feed the Jetson from the BAT rail; pull the cells to reset | [ArshamFN 004](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/2026-02-24-session-004-power-architecture-LiDAR-integration-ROS2-motor-control.md) |
| No CP210x port on Windows | Install the Silicon Labs VCP driver | [See Hiong](https://seehiong.github.io/posts/2024/09/wave-rover-setup-guide-and-troubleshooting-tips/) |
| Bricked web UI after a custom upload | Flash the factory image with flash_download_tool (Factory mode) | [See Hiong](https://seehiong.github.io/posts/2024/09/wave-rover-setup-guide-and-troubleshooting-tips/) |
| INA219 reads low | Subtract about 0.65 V (input diode) from low-battery thresholds | [linorobot2](https://github.com/hippo5329/linorobot2-cockpit/wiki/Reference-Design-Waveshare-General-Driver) |
| Yaw drift | Calibrate gyro bias; fuse raw IMU externally (robot_localization) or use LiDAR odometry | [Ponderbotics](https://www.ponderbotics.com/posts/waveshare-rovers/), [waver_ros](https://github.com/livekit-examples/waver_ros) |
| Wheels pointing the wrong way in linorobot2 | Pins 17/21 and 23/22 with IN A forward | [changelog](https://github.com/hippo5329/linorobot2-cockpit/wiki/Change-Log) |
| Cells won't fit | Use flat-top cells about 65 mm long, not longer protected cells | [DPRG](https://www.youtube.com/watch?v=V7W_0DC2Zw4), [jfjensen](https://github.com/jfjensen/wave-rover) |
| Wiki errors | The serial demo run line repeats the HTTP command; "WAVGO" typo; FAQ runtime blank; motor table contradicts itself | [wiki](https://www.waveshare.com/wiki/WAVE_ROVER) |

---

## 11. Fit assessment

| Use case | Fit | Reason |
|---|---|---|
| Browser teleop / FPV / education | Excellent | Works out of the box, robust, cheap |
| ESP32 firmware learning, ESP-NOW swarms | Excellent | Open firmware, many peripherals, MAC-addressed multicast |
| Pi + LD19 LiDAR SLAM (light build) | Good with care | Proven by several projects using LiDAR odometry; tune the deadband |
| Jetson + depth camera + Nav2 | Marginal | Weight and torque limits, 5 V rail limits, no wheel odometry |
| Outdoor rough terrain with payload | Poor | Small hollow tyres, about 0.7 kg·cm stall torque, gearbox wear |
| Sensor-logging rover for a factory floor | Good indoors | Smooth concrete is ideal; carry ≤0.5 kg; heartbeat stop is a useful safety feature |

If you need encoders and torque, the community's main move is up to the UGV02 or UGV Rover family. Those use 12 V DCGM-370 encoder motors and a ROS Driver board with continuous feedback ([ArshamFN](https://github.com/ArshamFN/WaveShare-Jetson-ROS2-Rover/blob/main/docs/testing/0000-test-logs.md)). The UGV02 costs about $251 versus $90 for the WAVE ROVER ([whatro.bot](https://whatro.bot/robot/waveshare-wave-rover/)).
