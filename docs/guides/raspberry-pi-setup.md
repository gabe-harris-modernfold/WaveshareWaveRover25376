# Raspberry Pi host setup

The chosen host is a **Raspberry Pi 5** ([decision](../project/decisions.md)). Pi 4B notes are kept for reference. This guide covers mechanical fit, power,
serial, I²C, LiDAR, OS / ROS choice, and the schematic-level gotchas specific to the General Driver for Robots.
Sources: `hardware/schematics/General_Driver_for_Robots.md` (40-pin header, power tree), vendor wikis,
the [community field review](../references/community-field-review.md).

## 1. Pi 4B vs Pi 5

| Item | Pi 4B | Pi 5 |
|---|---|---|
| Vendor-tested on the WAVE ROVER | ✅ | ✅ |
| 40-pin UART device (GPIO 14/15) | `/dev/serial0` → `ttyS0` (mini-UART) or `ttyAMA0` (PL011 with `disable-bt`) | `/dev/ttyAMA0` (`dtparam=uart0=on`) |
| OS for ROS 2 | Ubuntu 22.04 + Humble, or 24.04 + Jazzy | **Ubuntu 24.04 + Jazzy** (22.04 does not support Pi 5) |
| SLAM / Nav2 headroom | Tight: use Cyclone DDS, low-rate maps | Comfortable |
| Power draw (typ / peak) | ~3–6 W / ~7 W | ~4–8 W / ~12 W |
| Power from the GPIO header | Fine | Fine, but USB ports are limited to 600 mA unless `usb_max_current_enable=1` (see §3) |
| Mass | ~46 g | ~46 g (+ cooler) |

**Chosen: Pi 5 (4 GB+).** A Pi 4B (4 GB) would only be adequate for teleop and local mode.

## 2. Mechanical

- The Pi plugs **upside down** onto the driver board's 40-pin header (component side facing the driver board). The schematic header is mirrored to suit.
- Standoffs: M2.5. Pi 4B standoffs are reported missing from the box, so buy a set (M2.5 × 11–12 mm brass is typical; **measure** the header stack height on your unit).
- **Cooling clearance:** inverted, the SoC faces the driver board. Check the gap before fitting the Pi 5 Active Cooler; a low-profile heatsink may be needed. ⚠️ Not yet measured.
- Pins 11–40 pass through the driver board to a second header (P2), so free Pi GPIO is still reachable.

## 3. Power

From the schematic: battery → reverse FET → switch → INA219 shunt → **MP8759 buck (~5.1 V, 5 A)** → ideal-diode FET → `5V` rail → Pi pins 2 and 4. Both USB-C ports also feed this rail through Schottky diodes.

| Point | Detail |
|---|---|
| Budget | 5 A shared by the Pi, LiDAR (~0.2–0.3 A for LD19), PWM servo header and logic. A Pi 5 + LD19 + USB camera fits |
| No Pi input protection | Header power bypasses the Pi's USB-C input path. Don't also plug a USB-C PSU into the Pi |
| Pi 5 USB limit | Powered via the header there is no USB-PD negotiation, so the Pi 5 assumes a 3 A supply, caps USB at 600 mA total and warns at boot. The driver board's 5 A buck can supply more, so add `usb_max_current_enable=1` to `/boot/firmware/config.txt` (and optionally `PSU_MAX_CURRENT=5000` via `sudo rpi-eeprom-config --edit`). Keep total 5 V load (Pi + USB devices + LiDAR + servos) under 5 A |
| Pi 5 undervoltage | The buck is ≈5.1 V at the board; header pins and connector add drop. Check `vcgencmd get_throttled` (want `0x0`) under load; ⚠️ unmeasured |
| Pi 5 cooling | Inverted mount with the SoC facing the driver board: the Pi 5 throttles at 85 °C without cooling. Use the Active Cooler only if it clears (⚠️ measure), else a low-profile heatsink + `vcgencmd measure_temp` monitoring |
| Power switch | The board's slide switch cuts the Pi too. **Shut the Pi down before switching off** (SD card corruption) |
| USB back-feed | With the board switched off, a laptop on the ESP32 USB-C will try to power the Pi through the diode. Avoid |
| Low battery | The pack drops out at ~9 V (UPS protection) with no warning to the Pi. Add a watchdog that runs `shutdown` when `T:1001.v` < ~10.2 V (pack ≈ 10.8 V after the ~0.65 V offset) |
| Runtime | Pi 5 (~6 W) + motors (2.6–6.5 W) + board (~1 W) on a 3 × 3000 mAh pack (~33 Wh × 0.75): **≈ 1.8–2.6 h** idle-to-moderate driving (estimate) |

## 4. Serial link to the ESP32

Two options. Both reach ESP32 UART0 at **115200**:

On the Pi 5 the 40-pin UART is **`/dev/ttyAMA0`** (enable with `dtparam=uart0=on`); `/dev/ttyAMA10` is the separate debug connector.

| Option | Device | Pros / cons |
|---|---|---|
| **A. 40-pin UART** (Pi pin 8 TXD → ESP32 RX, pin 10 RXD ← ESP32 TX) | Pi 4 `/dev/serial0`, Pi 5 `/dev/ttyAMA0` | No cable. Needs the console disabled. Reported garbling on some setups |
| **B. USB** (Pi USB-A → driver USB-C #1, CP2102N) | `/dev/ttyUSB*` → udev `/dev/rover` | Most reliable per the community. Uses a USB port and a short cable |

If both are connected, the Pi's TX wins over the CP2102's (1 kΩ series). Use one at a time.

### Option A: enable the GPIO UART

```bash
# Pi 4 / Pi 5 on Raspberry Pi OS or Ubuntu
sudo raspi-config nonint do_serial_cons 1   # disable the login console on serial
sudo raspi-config nonint do_serial_hw 0     # enable the UART hardware
# Pi 4, optional: give the PL011 to GPIO14/15 (stable baud): add to /boot/firmware/config.txt
#   dtoverlay=disable-bt
# Pi 5: ensure /boot/firmware/config.txt has
#   dtparam=uart0=on
sudo systemctl mask serial-getty@ttyS0.service serial-getty@ttyAMA0.service
sudo usermod -aG dialout $USER && sudo reboot
```

On Ubuntu, also remove `console=serial0,115200` from `/boot/firmware/cmdline.txt`.

### Option B: udev names for USB serial

Both CP2102N bridges (ESP32 and LiDAR) share VID:PID `10c4:ea60`, so tell them apart by physical USB port.
Install `tools/99-wave-rover.rules`, then edit the `KERNELS` paths to match yours
(`udevadm info -a /dev/ttyUSB0 | grep KERNELS`).

### Test

```bash
python local/cli.py --serial /dev/ttyAMA0 '{"T":143,"cmd":0}' '{"T":130}'   # Pi 5 GPIO UART
```

You should get a `{"T":1001,...}` line back.

## 5. I²C: important bus conflict

The schematic wires the **Pi's GPIO2 / GPIO3 (SDA1 / SCL1, pins 3 / 5) directly onto the ESP32's I²C bus**
(INA219 0x42, OLED 0x3C, and the IMU via the level shifter). The ESP32 firmware is always a master on that bus.

- **Do not enable or use `i2c-1` (`dtparam=i2c_arm=on`) to talk to devices on it.** Two masters cause collisions and corrupt OLED/IMU/INA traffic. Leaving the Pi pins idle is fine (the Pi's onboard 1.8 kΩ pull-ups just parallel the board's 4.7 kΩ).
- Get the robot's sensor data through the ESP32 (`T:1001`, `T:1002`) instead.
- **To read the UPS Module 3S INA219 (0x41, true battery current)**, wire the UPS I²C header to a *separate* Pi I²C bus on pass-through pins:
  - Pi 4: `dtoverlay=i2c3,pins_4_5` → SDA GPIO4 (pin 7) / SCL GPIO5 (pin 29), `/dev/i2c-3`.
  - Pi 5 / any Pi: `dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=4,i2c_gpio_scl=5`.
  - Set the UPS header level jumper to **3.3 V**. Vendor script: `reference/vendor-code/UPS_Module_3S_demos/RaspberryPi/` (change its bus number and address to 0x41).

## 6. LiDAR (LD19)

LD19 → driver-board LiDAR port (PH2.0 4P) → second CP2102N → **"LiDAR" USB-C** → Pi USB, at 230400 baud.
The ESP32 never sees this data.

```bash
mkdir -p ~/ros2_ws/src && cd ~/ros2_ws/src
git clone https://github.com/ldrobotSensorTeam/ldlidar_stl_ros2.git
cd .. && colcon build && source install/setup.bash
ros2 launch ldlidar_stl_ros2 ld19.launch.py     # set port_name to /dev/lidar (udev)
```

## 7. OS and ROS 2

Pi 5 is the target; the Pi 4B column is reference only.

| Step | Pi 5 | Pi 4B |
|---|---|---|
| OS | Ubuntu Server 24.04 (64-bit) | Ubuntu Server 22.04 or 24.04 |
| ROS 2 | Jazzy (`ros-jazzy-ros-base`) | Humble or Jazzy |
| DDS | `sudo apt install ros-$ROS_DISTRO-rmw-cyclonedds-cpp`, then `export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` and `export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` (Jazzy) / `ROS_LOCALHOST_ONLY=1` (Humble) for on-robot only | same |
| This repo | `pip install -e core`, `cd ros && colcon build`, `ros2 launch wave_rover_bringup bringup.launch.py port:=/dev/rover` | same |

Local mode (no ROS) works on Raspberry Pi OS too: `pip install -e core && python local/teleop_keyboard.py --serial /dev/ttyAMA0`.

## 8. Checklist

- [ ] Standoffs fitted, header fully seated, cooler clearance checked
- [ ] Rover switch ON → Pi boots from the driver-board 5 V (no separate PSU)
- [ ] Serial console disabled; `dialout` group; `{"T":130}` returns `T:1001`
- [ ] `i2c-1` left unused; UPS INA219 on a separate bus (optional)
- [ ] udev `/dev/rover` and `/dev/lidar`
- [ ] Low-battery shutdown watchdog installed
- [ ] `usb_max_current_enable=1` set (+ optional `PSU_MAX_CURRENT=5000`)
- [ ] `vcgencmd get_throttled` = `0x0` while driving; SoC temp < 80 °C
- [ ] Cyclone DDS configured
