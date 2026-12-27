# WAVE ROVER: master specification

Single source of truth for numbers. Every row cites its source:

- **PP**: [product page](https://www.waveshare.com/wave-rover.htm)
- **WK**: [wiki](https://www.waveshare.com/wiki/WAVE_ROVER)
- **FW**: vendor firmware v0.9 source (`reference/vendor-code/WAVE_ROVER_V0.9_firmware`)
- **GD**: [General Driver wiki](https://www.waveshare.com/wiki/General_Driver_for_Robots)
- **UPS**: [UPS Module 3S wiki](https://www.waveshare.com/wiki/UPS_Module_3S)
- **SCH**: schematics in `hardware/schematics/`
- **CR**: [community field review](../references/community-field-review.md)
- **A**: analysis (calculated)

**Status values:** ✅ vendor-stated or verified in source · ⚠️ conflicting or estimated · ❓ unknown

## Identity

| Item | Value | Src | Status |
|---|---|---|---|
| Product | WAVE ROVER, flexible and expandable 4WD mobile robot chassis | PP | ✅ |
| Vendor part no. | 25376 | PP, CR | ✅ |
| Price | $89.99 direct; $99–130 retail | PP, CR | ✅ |
| Warranty | 12 months; 15-day return | CR | ✅ |
| Firmware ID | `mainType = 1` (1 WAVE ROVER, 2 UGV02, 3 UGV01) | FW | ✅ |
| Shipped firmware vs v0.9 source | Same boot text, and 11 of 13 safe probes give identical replies. The shipped app adds `temp` (ESP32 die temperature) to `T:1001`/`T:1002` and prints floats with 9 significant digits. Its bootloader runs flash at 40 MHz. The unit now runs the project build; the stock image is backed up | Bench, [parity](../subsystems/firmware/README.md#api-parity-project-build-vs-shipped-firmware-2026-12-17) 2026-12-17 | ✅ |
| Siblings | UGV01 (tracked), UGV02 (6x4), RaspRover (this chassis with a Pi and encoder motors) | PP | ✅ |

## Mechanical

| Item | Value | Src | Status |
|---|---|---|---|
| Outline L × W × H | 194 × 168 × 100 mm | PP | ✅ |
| Ground clearance (ground → tub underside) | 33.70 mm (vendor drawing), 33.8 mm (vendor STL). The product page calls this "chassis height". On this unit's measured 80.0 mm tyres (the STL's are 81.2) it works out at **≈ 33.0 mm**, if the motors sit on the bottom plate: axle 40.0 − 5 (motor half height) − 2 (plate). The CAD uses 33.0 | DWG, STL; derived from calipers 2026-12-18 | ✅ drawing; ⚠️ 33.0 not measured |
| Deck height (ground → deck top) | 88.5 mm (drawing 88.50, STL 88.54). **≈ 87.7 mm** on the measured 80.0 mm tyres, by the same reasoning as the ground clearance. The CAD uses 87.74 | DWG, STL; derived | ✅ drawing; ⚠️ 87.7 not measured |
| Upper surface area | 17 551 mm² | PP | ✅ |
| Mass | 860 g (without cells) | PP | ✅ |
| Body | 2 mm 5052 aluminium alloy | PP | ✅ |
| Tyres | 80 mm dia × 42.5 mm wide, nylon hub, rubber tyre. **Measured: outside diameter 80.0 mm over the lugs, width 43.3 mm** at the widest point of the sidewalls, rim outside diameter 51.17 mm, rim edge to lugs 12.8 mm. 51.17 + 2 × 12.8 = 76.8 mm, about 3 mm less than 80.0, so the 12.8 was probably taken to the tread between the lugs (lugs ≈ 1.6 mm tall ⚠️; CAD has 2.0). The rim's 51.17 matches the DXF hub circle (Ø51.1). The CAD wheel uses these measurements, with the tread read from a photo: 10 repeats round the tyre, each a Π lug in the middle with a notched block on each shoulder, then a winged bar with an edge nub on each side (shapes approximate ⚠️). **Weight 46 g** per wheel (tyre on rim; the 1 g M3 screw weighed separately; whether the coupler was on the scale is unconfirmed ⚠️), so the four wheels are about 184 g, about 21 % of the 860 g rover | PP; calipers on this unit, 2026-12-18 | ✅ |
| Wheel mount | **Not press-fit.** A brass hex coupler is grub-screwed to the motor's D-shaft, and the rim's hex socket slides onto the coupler and is held by a cap screw into the coupler's end (RC-car style). Measured on the part: **hex 11.98 mm across the flats, i.e. the 12 mm 1/10 RC standard** (the vendor STL's 7 mm hex on the outboard face of the hub is not the drive hex), coupler hex end 5.4 mm long, rim hex pocket 4.27 mm deep, so about 1.1 mm of hex stays outside the pocket on the motor side. **Position:** the coupler's end face (the wheel's mounting face) is 22.43 mm out from the outer face of the side wall, and the tyre's inner sidewall is 3.69 mm from the wall, so the tyre middle is 25.34 mm out from the wall and **2.91 mm outboard of the mounting face** (the wheel's offset). The hub screw is an **M3 cap screw, 1 g** (length not yet measured), and the coupler's grub screw is **M3**. A replacement keeps the stock track if its tyre middle sits 2.91 mm outboard of its pocket floor; with the same middle, a tyre wider than about 46 mm would reach the wall (calipers, 2026-12-18). Both screws are very tight from the factory (thread-locker likely ⚠️): pliers were needed to hold the wheel while undoing them | Disassembly and calipers on this unit, photos, 2026-12-18; STL | ✅ mount type, hex, depths, offset, M3 hub screw, M3 grub screw; ⚠️ hub-screw length |
| Track width (wheel centres) | 0.125 m (firmware `TRACK_WIDTH`, mainType 1) | FW | ✅ |
| Track width measured (wheel centres) | **126.7 mm** = 2 × (38.0 + 25.34): the tyre middle is 25.34 mm out from the side wall's outer face (calipers), and that face is 38.0 mm from the centre line (vendor STL). **About 170.0 mm over the tyres** (76 + 2 × (3.69 + 43.3)); the product page says 168. The CAD uses 126.68. This is the wheels' geometric spacing; the effective skid-steer track is [open question 3](open-questions.md) | Calipers 2026-12-18; STL | ✅ wheel offset; ⚠️ wall position from the STL |
| Track width in vendor CAD | 129.9 mm (STL wheel centres ±64.95; 172.4 over the tyres, RaspRover drawing 172.4). 3.2 mm wider than measured on this unit | STL | ✅ superseded by the measurement |
| Wheelbase (axle centres) | 97.0 mm (hub centres in chassis DXF, drawing 1:1) | DXF | ✅ verify on unit |
| Payload | 0.8 kg | PP | ✅ (marginal for turning, see drivetrain). A YouTube creator speculated "1 kg or less" ([field review](../references/community-field-review.md)): a guess, not tested ⚠️ |
| Climb / step | 22° slope / 40 mm vertical | PP | ⚠️ lightly loaded only (A). Statics estimate for 80 mm wheels at 860 g: about 10 mm should cross, 15 mm marginal, 20 mm and up unlikely ([goals](../project/goals.md#floors-and-obstacles-owner-2026-12-16)); [open question 23](open-questions.md) |
| Turning radius | 0 m (in-place rotation, skid steer) | PP | ✅ |
| Suspension | shock-absorbing (type not specified) | PP | ❓ |
| Mounting | plate for Pi 4B/5/Zero, Jetson Nano/Orin Nano, LD19/STL-27L LiDAR, pan-tilt | PP, WK | ✅ |
| LiDAR (planned) | D500 kit = LDROBOT STL-19P: 0.03–12 m, 5000 Hz, 10 Hz scan, 230400 UART, 5 V 290 mA, 45 g, 54 × 46.29 × 35.0 mm. Scan plane 27.2 above the mounting face. **Chosen layout: payload stack** (plate → printed carrier + DFR0969 → printed LiDAR deck on its own printed legs): scan plane **188.9 mm**, axis over the rotation centre, 0° forward. Alternatives: roof 120.9 (0° backward), plate alone 152.9 (30 mm plate standoffs ⚠️) | [STL-19P DS](https://files.waveshare.com/wiki/D500-LiDAR-Kit/LDROBOT_STL-19P_Datasheet_EN_v1.0(1).pdf), `cad/` ([d500-lidar](../subsystems/sensors/d500-lidar.md)) | ✅ datasheet / ⚠️ heights not measured |
| Body construction | Upper shell (deck with an opening for the 2 mm tinted acrylic top window, 45° end caps, nose legs), two side skirts, two side walls joined by a top web under the deck, flat bottom plate with ears (81.6 wide) and 45° flanges screwed to the nose legs | photos, STL | ✅ |
| Case holes | Deck: 4 × Ø3.2, 4 × Ø2.05. Top window: 6 × Ø2.6 countersunk to Ø4.6 (driver board 49 × 58) and the header slot. Full table: [`geometry/dimensions.md`](../../geometry/dimensions.md#aluminium-case-holes) | STL, DXF | ✅ |
| Motor window and tab slot (each motor) | Side-wall motor window **≈ 14.0 × 11.5 mm**: about 1.0 mm each side of the 12 mm gearbox and 1.5 mm above it (vendor STL 14.6 × 11.82). Bottom-plate slot under it **22.15 × 2.28 mm** (STL 22.2 × 2.4); the wall tabs fill its ends, the middle is open under the gearbox. Stock clamp screws: outer hole row, centred on the shaft. See [motor shroud](../subsystems/drivetrain/motor-shroud.md) | calipers 2026-12-18 (window from gaps, gearbox width nominal ⚠️) | ✅ |
| Parametric CAD model | CadQuery, every dimension sourced: [`cad/`](../../cad/README.md). Holes within 0.03 mm of the vendor STL | STL, DXF, DWG | ✅ |

## Drivetrain

| Item | Value | Src | Status |
|---|---|---|---|
| Layout | 4WD skid steer, left pair on channel A, right pair on channel B | FW, GD | ✅ |
| Motors | 4 × GF12-N20 12 V gear motor ("12V200rpm") | WK | ✅ |
| No-load speed | 66 ±10 % rpm (table) vs 200 rpm (model name) | WK | ⚠️ |
| Rated / stall current | 0.055 A / 0.45 A | WK | ✅ |
| Rated / stall torque | 0.09 / 0.7 kg·cm | WK | ✅ |
| Rated power | 1.5 W (implausible; ≈0.36 W max mechanical at 200 rpm) | WK, A | ⚠️ |
| Gear ratio | ~1:150–1:200 | CR | ⚠️ |
| **Pulling (drawbar) limit, derived** | **Motor limit:** stall 0.7 kg·cm ÷ 4 cm wheel radius = 0.175 kgf per wheel, **about 0.7 kgf (7 N) for all four**. At the rated 0.09 kg·cm that is only about 0.09 kgf (0.9 N) continuous. **Traction limit:** 0.86 kgf × μ (assumed 0.8–1.0 on rubber) = **about 0.7–0.86 kgf**. So the rover cannot pull or push more than roughly 0.7 kgf, and only briefly at stall. Gearbox losses and wheel slip not included. A second H-bridge does not change this ([rear-h-bridge.md](../subsystems/drivetrain/rear-h-bridge.md)); it only adds current headroom for stronger motors | A (derived from WK stall torque, 860 g, 80 mm wheel) | ⚠️ estimate, not measured |
| Encoders | none | WK | ✅ |
| Add-on sensor (owned) | AMG8833 8×8 thermal IR breakout (generic, 18 × 17.5 mm, two Ø 3 mm holes on the corners opposite the header, 1 mm from the side and top edges, centres 13 mm apart: owner measurement 2026-12-19), 60° FoV, 0–80 °C ±2.5 °C, 10 fps, I²C 0x69. **On the ESP32 I²C bus via the P1 header**, answers at 0x69 (owner wiring, 2026-12-19); project `{"T":151}` reads the frame in °C, noise about 0.2 °C per pixel; needs 300 ms after reset for a full first frame | Panasonic spec, Adafruit ref.; unit 2026-12-19 | ✅ part / ✅ reading (not yet mounted; orientation and accuracy not checked) |
| Add-on sensor (owned) | AS7341 11-ch spectral breakout (generic, 15 × 20 mm, one Ø 3 mm hole: owner measurement 2026-12-19), 1.8 V sensor, I²C 0x39. **On the ESP32 I²C bus via the P1 header**, answers at 0x39 (owner wiring + bus scan, 2026-12-19); stock firmware does not read it; project `{"T":149}` reads all 10 channels (128× indoors ≈ 1.4k–7.3k counts, 512× saturates) | ams-OSRAM DS, Adafruit ref.; unit 2026-12-19 | ✅ part / ✅ reading (not yet mounted) |
| Add-on sensor (available) | DFRobot SEN0609 C4001 24 GHz radar, 25 m, 100° × 40°, UART + OUT | DFRobot product/datasheet | ✅ (not yet mounted) |
| Add-on sensor (available) | DFRobot SEN0610 C4001 24 GHz radar, 12 m, 100° × 80°, I²C 0x2A/0x2B + UART. **On the ESP32 I²C bus via the P1 header**, answers at 0x2A (owner wiring + bus scan, 2026-12-19); stock firmware does not read it; project `{"T":150}` reads presence or range/speed (found in speed mode; negative speed = approaching). Settings as found (`{"T":150,"cfg":1}`, 2026-12-20): threshold 10 raw (1.0), window 0–1200 cm, micro-motion on; unsaved writes have no effect, the module runs on its saved settings. Mounted in the hood, speed did not agree with range changes (correlation ≤ 0.3), so speed is not trustworthy yet. **Saved since 2026-12-20: threshold 40 (4.0), micro-motion off**: sees a walking person in 75 % of readings at 1–4 m with walking-pace speeds (median 0.6 m/s); range still jumps 1–2 m between readings, so smooth on the server. Threshold 100 was deaf to a walker | DFRobot product/wiki; unit 2026-12-19/20 ([sensors](../subsystems/sensors/README.md#sen0610-settings-and-the-noisy-speed-2026-12-20-mounted-in-the-hood)) | ✅ speed mode reading, settings / ⚠️ speed reliability, presence mode and range accuracy not checked |
| Add-on sensor (owned, part of the robot) | DFRobot HUSKYLENS 2 (SEN0638): K230 6 TOPS, GC2093 2 MP, 640 × 480 touch screen, I²C 0x50 / UART 115200, 3.3–5 V 1.5–3 W, 70 × 58 × 19 mm, 90 g | DFRobot product page, DFRobot_HuskylensV2 library | ✅ (not yet mounted) |
| Add-on computer (owned) | DFRobot UNIHIKER K10 (ESP32-S3 N16R8, 2.8" ILI9341 LCD, GC2145 2 MP camera, mics, speaker), 51.6 × 83 × 11 mm | DFRobot / UNIHIKER wiki, schematic V1.0 | ✅ (role undecided, not mounted) |
| Add-on expansion (owned) | DFRobot DFR1216 for K10: APM32F103 at I²C 0x33, 4 × DC motor (YX-75V18, about 5 V rail ⚠️), 6 × servo, 1 × 18650, TP4056 charger, TPS61023 5 V/1.5 A boost; 88 × 65 mm | DFR1216 schematic V1.0 | ✅ (role undecided) |
| Add-on sensor (owned) | DFRobot SEN0628 8×8 ToF (VL53L7CX), 60° FoV, 20–3500 mm, 15–60 Hz, I²C 0x30; front safety role. **On the ESP32 I²C bus via the P1 header** (owner, 2026-12-19); 8×8 frames read with project `{"T":146}`, 4000 = no target ⚠️; stock firmware does not read it. **Measured on the rover 2026-12-23** (`local/tof_cal.py`, wall at 0.800 m): units are mm, scale right to about 1 % plus a fixed 12 mm (walls at 0.500, 0.800 and 1.200 m read 0.508, 0.817, 1.209 m), a reading is the distance along the sensor's axis (not the line of sight), noise 0.7 to 0.85 % of range (1 σ) on a matt wall and 11 to 19 mm on the floor row, zone-to-zone error about 0.8 % of range, one fresh frame every 200 ms. As mounted in the leaned hood it looks 11 to 13.5° above level ⚠️ (the CAD says 15°), turned `"hv"` (left-right checked). Past a real edge 0.2 m ahead the bottom row reads "no target" (87 to 100 % of frames), not a long distance (the Deck counts that as a drop since 2026-12-23) | DFRobot product page; unit 2026-12-19; [sensors § calibration](../subsystems/sensors/README.md#calibration-tooling-2026-12-23) | ✅ (mounted, three wall distances) |
| Add-on display (owned) | EZ-Robot JD RGB Eyes: 2 × 3 × 3 RGB, 3.3 V, ≤ 15 mA, write-only I²C **0x50 on the ESP32 bus via the P1 header** (owner, 2026-12-19); emotes with project `{"T":147}` (writes ACKed); stock firmware does not drive it | Synthiam/EZ-Robot docs; unit 2026-12-19 | ✅ happy emote shows ^ ^ (rows confirmed) / ⚠️ eye order and in-eye mirroring not checked |
| Host computer (on order, decided 2026-12-26) | Orange Pi Zero 2W: Allwinner H618, 4 × Cortex-A53 up to 1.5 GHz, **1 GB** LPDDR4 (owner, 2026-12-26; also sold with 1.5 / 2 / 4 GB), Wi-Fi 2.4 + 5 GHz ac, BT 5.0, 2 × USB-C 2.0, 40-pin 3.3 V header (unsoldered), 65 × 30 × 1.2 mm, 12.5 g, 5 V 2 A or 3 A supply. No CSI listed. Draw and hole spacing unknown ⚠️ | [Orange Pi product page and wiki](../guides/orange-pi-setup.md) | ✅ published / ⚠️ not tested |
| Add-on power (owned, planned host/sensor supply) | DFRobot DFR0969 2-way 18650 holder: 2 cells (not included), 5 V 2 A (max 3 A) and 3.3 V 1 A outputs, micro-USB and USB-C charging, HOLD/NORMAL switch; 103.5 × 48 mm, holes 95.5 × 33 mm, two cells in parallel ⚠️; height and weight unpublished | DFRobot product page (2578) and its dimension drawing | ✅ (not yet mounted) |
| Shaft | N20 Ø3 mm D-cut (2.5 flat) × 10 mm; Ø4 boss (the wiki's "4×10") | N20 DXF | ✅ |
| Encoder upgrade | DCGM-N20-12V-EN-200RPM: 1:150, ≥1.2 kg·cm, 1050 PPR, ZH1.5-6P, $6.99 | N20 wiki | ✅ |
| Motor driver | TB6612FNG (VM ≤ 15 V, 1.2 A avg / 3.2 A peak per channel) | GD | ✅ |
| PWM | 100 kHz, 8-bit, LEDC channels 5/6 | FW | ✅ |
| Speed claimed / realistic | 1.25 m/s claimed; ~0.8–0.85 m/s realistic | PP, CR | ⚠️ |
| T:1 scaling | PWM = value × 512 × spd_rate, so 0.5 → 255 (full) | FW | ✅ |
| Deadband | ~0.05 straight, ~0.18 spinning (T:1 units) on the floor. **Starting threshold in the air** (`T:11`, raw duty): front left, back left, front right start at 20/255 (7.8 %), back right at 23/255 (9.0 %); none at 19. So **`T:1` ≥ 0.045 starts all four** wheels up (bench 2026-12-17, ±1 step, starting is marginal at the threshold). **Once turning**, all four keep going down to 17/255 (6.7 %, `T:1` ≈ 0.033): back left 15, front left and front right 16, back right 17. Floor values still unmeasured | CR, bench | ⚠️ floor |
| Heartbeat stop | 3000 ms default, settable with `T:136`. Unvalidated: values ≤ 0 break it (see firmware defects F1). **Bench**: one `T:1` 0.1, then silence: motors stopped after about 3 s; after `T:136` 1000, about 1 s (timed by eye, project build, 2026-12-17) | FW, bench | ✅ |
| Drive direction and mapping | `+L`/`+R` = forward; `L` = left pair, `R` = right pair; `T:13` `+Z` = counter-clockwise from above (ROS convention); `T:11` raw duty drives all four forward | Bench, wheels up, 2026-12-17 | ✅ |

## Power

| Item | Value | Src | Status |
|---|---|---|---|
| Battery | 3 × 18650 Li-ion in series (3S), not included. Fitted since 2026-12-22: the owner's cells labelled "9900mAh" (label false, real capacity unknown ⚠️) | WK, UPS; owner | ✅ |
| Pack voltage | 9.0 V cutoff, 11.1 V nominal, 12.6 V full | A, CR | ✅ |
| "7800 mAh" | marketing sum of 3 × 2600 mAh; real pack = 1 cell's mAh at 11.1 V | WK, A | ⚠️ |
| Charger | 12.6 V 2 A **CC/CV adapter** (the UPS has no charger IC; input → 3 A PTC fuse → SMAJ13A TVS → ideal diode → battery) | UPS, SCH | ✅ |
| UPS board | Waveshare UPS Module 3S, 60 × 93 mm | UPS | ✅ |
| UPS 5 V rail | 5 V 5 A (SY8286 buck) | UPS, CR | ✅ |
| UPS 3.3 V rail | 300 mA | UPS | ✅ |
| Protection | S-8254AA 3S protector + back-to-back AO4407A; HY2213 balancer per cell (62 Ω bleed); reverse-cell LEDs | UPS, SCH | ✅ |
| UPS monitor | INA219 @ **0x41**, bidirectional battery current, on the UPS I²C header (3.3/5 V jumper). Shunt 0.01 Ω (product photo `R010`, V2 demo) or 0.1 Ω (schematic) ⚠️ ([details](../subsystems/power/README.md#ups-monitor-shunt-001-or-01-ω)) | SCH | ✅ address, ⚠️ shunt |
| Driver-board input | DC 7–13 V, XH2.54 | GD | ✅ |
| Driver-board 5 V | MP8759 buck, 5 V 5 A, for host computer | SCH | ✅ |
| Monitor | INA219 @ 0x42, 0.01 Ω shunt, PG_320, 16 V range. Shunt sits only in the 5 V-buck branch, so voltage = pack, **current excludes motors/servos** | FW, SCH | ✅ |
| INA219 offset | reads ~0.65 V below pack (input diode / FET drop) | CR | ⚠️ |

## Controller (General Driver for Robots)

| Item | Value | Src | Status |
|---|---|---|---|
| MCU | ESP32-WROOM-32UE (IPEX1 antenna), 240 MHz dual-core, 4 MB flash | GD, CR | ✅ |
| Board size | 65 × 65 mm, holes 49 × 58 mm, Ø3 mm | GD | ✅ |
| IMU | QMI8658C 6-axis + AK09918C magnetometer. This unit confirmed QMI8658 (boot log WhoAmI 0x05, 2026-12-17), not the ICM-20948 variant | GD, FW, boot log | ✅ |
| IMU axes on the rover | `ax` points **backwards**, `ay` to the **right**, `az` up: yaw π from `base_link` (REP-103 x forward, y left). Nose down gave `ax` +1005 mg, left side down gave `ay` +1011 mg. Rotations follow the same axes (gx/gy signs and scale checked on six face changes, best scale 0.99), so `gz` is unchanged (counter-clockwise positive) and `gx`/`gy` change sign in `base_link`. **Magnetometer axes match the accelerometer's** (dip 67.2° steady within 2.5° across 17 still poses; 3D hard-iron centre (−3.5, −26.2, −0.6) µT, \|B\| 54.7 µT). Firmware `r`/`p` are about the IMU axes, so both have the opposite sign to REP-103 roll/pitch in `base_link`. URDF `imu_joint` has `rpy="0 0 pi"` | Bench 2026-12-18 | ✅ |
| IMU sampling (stock FW) | QMI8658C 6DOF, ODR code "1000 Hz" = **896.8 Hz** gyro-locked, ±16 g / ±2048 dps, extra LPF off → 246.6 Hz BW; accel mg, gyro dps (`QMI8658.cpp:5,380-394`, DS Table 11); read once per `loop()`. Project build 2026-12-22: one sample-locked 20-byte read every 10 ms; `loop()` runs 600–840 passes/s (`T:160`, [diagnostics](../subsystems/firmware/diagnostics.md)). Project build 2026-12-23: that read runs at 400 kHz (1.04 ms, was 2.92 ms at 100 kHz; 0 bus errors in 14,545 samples); `loop()` about 7,350 passes/s idle (930 with `{"T":160,"nap":1}`, the web server's 1 ms sleep per pass, off at boot after a 15-minute soak) | FW, DS, bench 2026-12-22 and 2026-12-23 | ✅ source; ✅ loop rate, project build |
| Barometer | BMP280 footprint on the 1.8 V IMU sub-bus @ 0x77: **not fitted on this unit** (no ACK in the `T:145` bus scan, 2026-12-19) | SCH; bus scan | ✅ |
| ESP32 I²C bus scan | `0x0C, 0x2A, 0x30, 0x39, 0x3C, 0x40, 0x42, 0x50, 0x69, 0x6B` (AK09918C, SEN0610 radar, SEN0628, AS7341, OLED, DFR0760 speech, INA219, JD eyes, AMG8833, QMI8658C), `{"T":145}` on the project firmware, 2026-12-19, USB power only (AS7341, SEN0610 and AMG8833 added later the same day); 0x40 added 2026-12-21 when the DFR0760 joined (four identical full scans, 16.0–16.1 ms). Full scan 15.9 ms of bus time, quick scan of the known addresses (`"q":1`) 1.6 ms | Bus scan | ✅ |
| USB-UART | 2 × CP2102N: ESP32 UART0 and LiDAR (receive-only) passthrough. USB VBUS back-feeds the 5 V rail via MBR230. The ESP32 USB-C is the one **nearest the TF slot**; both enumerate as VID 10C4 / PID EA60. Windows 11 needed the CP210x driver installed by hand (Code 28) | GD, SCH, bench test 2026-12-17 | ✅ |
| OLED | 0.91" SSD1306 128 × 32 @ 0x3C | GD | ✅ |
| OLED module size | PCB 46.28 × 14 mm, glass 30 × 12 mm, two Ø3 mounting holes on the long axis, 1.7 mm from the board edge to the hole edge (centres 39.88 apart). CAD `cad/oled.py` | Owner calipers 2026-12-19 | ✅ |
| Driver breakouts (this unit) | Board jumper pins on a **1 × 6 + 1 × 3 female Dupont** pair; LiDAR port H7 on **female Dupont** (a LiDAR needs ZH1.5 ↔ male Dupont, not PH2.0 ↔ ZH1.5). 1 × 3 = **GND, 5 V, 3V3**; 1 × 6 = the six signals by elimination (IO4, IO5, IO16, IO27, LiDAR TX, U0RX), order not recorded | Owner, 2026-12-19 | ✅ housings, 1 × 3 power / ⚠️ 1 × 6 contents and order |
| Storage | microSD (HSPI 14/12/13/15) + LittleFS in flash | GD, FW | ✅ |
| Arduino core | ESP32 Arduino 2.0.11, board "ESP32 Dev Module" | GD | ✅ |
| Flash partitions | Stock default: nvs 0x9000, otadata 0xE000, **two app slots** app0 0x10000 / app1 0x150000 (1,310,720 bytes each), spiffs (LittleFS) 0x290000 1.375 MB, coredump 0x3F0000. Project build 1,101,152 bytes = 84 % of a slot (2026-12-21) | Flash dump 2026-12-17; `ota.py status` | ✅ |
| Bootloader rollback | Enabled in the core 2.0.11 bootloader (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`): a build still pending at a reset is dropped for the previous slot | sdkconfig; reset test 2026-12-21 | ✅ |

## Communication

| Item | Value | Src | Status |
|---|---|---|---|
| Serial | 115200 8N1, newline JSON (USB-C CP2102 or 40-pin GPIO1/3) | FW | ✅ |
| Serial line speed (project build) | 115200 at every boot; a host asks for 230400 to 2000000 baud with `T:163` (trial of 3 s, back to the old speed if no command comes; back to 115200 on bytes that are not text). Command, trial and fallback checked on the unit over Wi-Fi 2026-12-23; reception above 115200 not verified ⚠️ | [serial link](../subsystems/communication/serial-link.md), `serial_link.h` | ✅ command / ⚠️ reception |
| Pushed IMU frames (project build) | `{"T":131,"imu":10}`: one `T:1002` per new sample with its `ms`. Frames queued a second, measured on the unit 2026-12-23 with nobody reading the line: 34 at 115200 baud, 75 at 230400, 89 at 921600 (every sample; the IMU task runs about 90 to 96 times a second) | [serial link](../subsystems/communication/serial-link.md) | ✅ |
| WiFi default | AP SSID `UGV`, password `12345678`, 192.168.4.1. New unit boots mode 1 (AP only); switches to mode 3 (AP+STA) after the first successful STA join (`wifi_ctrl.h:19,26`; boot log 2026-12-17) | WK, FW, boot log | ✅ |
| HTTP | `GET /js?json=<cmd>` | WK | ✅ |
| HTTP round trip over home Wi-Fi | One command = one TCP connection (`Connection: close`). From a PC, `T:126`/`T:130` alternating, three runs of 80, 60 and 80, **the Deck app polling the rover at the same time** (so a lone client would do better ⚠️): best 31 / 36 / 30 ms, median 141 / 188 / 70 ms, p95 328 / 405 / 180 ms, worst 500 / 443 / 242 ms; 1 connection in 220 needed a second attempt, none failed. Ping alongside the first run: 4 ms best, 22 ms average, 73 ms worst, 1 of 12 lost. The modem-sleep-off build was flashed the same day; only the third run is known to be after it ⚠️ | `core/wave_rover/transport.py` timing, 2026-12-22 | ✅ (one day, one spot) |
| Wi-Fi signal, first readings | Rover (ESP32, 2.4 GHz, `T:405` `rssi`): −47, −51, −48 dBm. Steam Deck (`iw dev wlan0 link`, `/proc/net/wireless`): −71 to −74 dBm on **6 GHz** (6615 MHz). Both indoors on the home network; positions not recorded ⚠️. The Deck's hop was the weaker one. Rover Deck now graphs and logs both ([guide](../guides/rover-deck.md)) | Unit and Deck, 2026-12-22 | ✅ (not a range survey) |
| Firmware update over Wi-Fi | Project build: signed `POST /update` (`ota_update.h`, `firmware/tools/ota.py`), home-network address only. 1.1 MB written in 3.6–6.2 s; 16–25 s from push to the new build accepted. USB still needed for the first build with it and for partition changes | Unit 2026-12-21 | ✅ |
| ESP-NOW | follower mode 3 by default, broadcast accepted | FW | ✅ |
| Feedback | `T:1001` base, `T:1002` IMU, `T:1003/1004` ESP-NOW, `T:1005` servo error | FW | ✅ |
| `T:131` stream rate | ≈ 79 Hz stock, ≈ 108 Hz project build of 2026-12-17 (ArduinoJson 7 prints shorter floats), limited by the 115200-baud link. Since 2026-12-23 at most one frame per 10 ms (the IMU's read period): 51 frames/s queued at 115200 baud, 85 at 921600, nobody reading the line | Bench 2026-12-17; unit over Wi-Fi 2026-12-23 | ✅ |
| Temperature | `temp` = ESP32 die sensor, ≈ 70 °C at idle, 0.56 °C steps, uncalibrated (trend only). Project build adds `T:1002` `imu_temp` = QMI8658, ≈ 31 °C on the bench, 1/256 °C. No ambient sensor | Bench 2026-12-17, QMI8658C datasheet Table 18 | ✅ (accuracy ⚠️) |
| `T:1002` units | Accel **mg** (`az` reads 980 flat: the boot calibration forces 980, not 1000). Gyro **°/s**, 0.0625 °/s steps; **counter-clockwise (seen from above) is +`gz`**, as REP-103 (180° hand turns integrated to −188° clockwise and +194.5° counter-clockwise; a clean full circle gave −380.2° gyro vs −377.2° calibrated magnetometer, so the scale is within about 1 % of nominal). Mag **µT**, whole numbers only (driver scales ×0.15 with integer maths), \|B\| ≈ 56 µT on the desk | Bench 2026-12-17, `AK09918.cpp:80-82` | ✅ |
| `T:1002` noise, flat and still | Accel 1.6–4.5 mg std; gyro 0.2 °/s std on x and z; `gy`/`gz` have rare ±256-count (±16 °/s) spikes (firmware F21; gone in the project build of 2026-12-22: 0 in 400 parked reads, was 16 on `gy` and 10 on `gz`); mag 0.9 µT | Bench 2026-12-17, 2026-12-22 | ✅ |
| IMU calibration | Done once at boot and assumes the board is **level and still**: a tilted boot gave roll 21°/pitch 11° and \|a\| 1187 mg when flat. Gyro bias after a boot on the stand was 1–3 °/s; after a flat, still boot it was gx 0.0 / gy −0.33 / **gz −0.31 °/s** (the 50 ms boot average misses it), then drifted with temperature by −0.034 / −0.003 / +0.005 °/s per °C (USB warm-up 18 → 25.5 °C). gz bias held within 0.02 °/s over 1-min windows, so a server estimate taken while still is good for about 1° of heading per minute. Accel drifts +1.0 / +0.3 / −0.2 mg per °C (x / y / z). Six-face test (2026-12-18): accel scale within 0.3 % on all axes (1 g = 997.2 / 1002.6 / 1000.1 mg); after a flat boot the offsets are +7 / +8 / **−22 mg**, the −22 mg on z being the firmware's 980 mg assumption. Mag hard-iron offsets are hard-coded and wrong for this unit (fitted centre (−4.7, −24.8) µT vs 19.6 µT horizontal field), so fused `y` reported +64° for a 180° turn. Use raw gyro and server-side calibration | Bench 2026-12-17, firmware F20/F22 | ✅ |
| `T:126` poll rate | Request/response: **38.5 replies/s**, latency p50 26 ms, max 35 ms. Fixed-rate polling: 25 and 50 Hz all fresh; 100 Hz gives 61/s, 39 % lost, all stale. Use 25 Hz with the `T:131` stream off | Bench 2026-12-17 | ✅ |
| `T:142` (stream extra delay) | 0 / 10 / 20 / 50 ms → 110 / 71 / 47 / 18 `T:1001` frames/s (project build) | Bench 2026-12-17 | ✅ |
| Serial overload | Polling `T:126` at 100 Hz with the stream on stalls `loop()` (stream 110 → 0.3 frames/s, IMU stale, heartbeat check stalls too): firmware F19. Keep total output well under 11.5 kB/s. Project build 2026-12-22 queues serial output and reads one command per pass (F19 fixed in source); the overload test is not re-run ⚠️ | Bench 2026-12-17 | ✅ |
| `T:1001` `L`/`R` on WAVE ROVER | **Always 0**, also while driving: overwritten each loop from the unattached encoders, so not the commanded PWM. Seen in every `T:1001` during `T:1` ±0.2, `T:13`, `T:11` (project build, wheels up) | FW, bench 2026-12-17 | ✅ |
| `T:1001` `v` refresh | The INA219 is read only every **10 s** (`oledInfoUpdate`, `oled_ctrl.h:56`), so `v` cannot show load sag. Current is read but never reported | FW | ✅ |
| Servo bus | UART1 1 Mbaud on GPIO 18/19 | FW | ✅ |
