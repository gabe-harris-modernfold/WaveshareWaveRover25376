# Raspberry Pi Zero 2 W setup (superseded)

> **Superseded 2026-12-26: the on-robot host is now an [Orange Pi Zero 2W](orange-pi-setup.md).** Kept for reference in case a
> Raspberry Pi is used again. **Do not follow this page for the Orange Pi**: the pins, I²C bus numbers and commands differ.

The on-robot host was to be a **Raspberry Pi Zero 2 W**. It handles I/O, safety and streaming only, and all deep processing
runs on a server ([architecture](../project/architecture.md), [decision](../project/decisions.md)).
Sources: `hardware/schematics/General_Driver_for_Robots.md` (40-pin header, power tree), Raspberry Pi product
documentation, the [community field review](../references/community-field-review.md).

## 1. Zero 2 W at a glance

| Item | Value | Consequence on the rover |
|---|---|---|
| SoC / RAM | RP3A0 (BCM2710A1), 4 × Cortex-A53 @ 1 GHz / **512 MB** | Thin node only: no SLAM, no ROS build, no desktop |
| Power | ≈ 0.6 W idle, ≈ 1.5 W typical, ≈ 3 W max (published figures; ⚠️ unmeasured here) | Host-on idle runtime ≈ 15 h vs ≈ 6 h for a Pi 4/5 |
| Wi-Fi / BT | **2.4 GHz 802.11 b/g/n only**, BT 4.2. PCB antenna, no external antenna connector | Plan ~10–20 Mbit/s. See §6 for antenna placement |
| USB | **1 × micro-USB OTG** (data) + 1 × micro-USB power-in | One USB device without a hub: use it for the LiDAR |
| Camera | CSI-2 **22-pin mini** connector, hardware H.264 encoder (1080p30) | Needs a Zero camera cable (22 → 15 pin). Video encoding costs little CPU |
| GPIO header | 40-pin footprint, **unpopulated** | Buy the **Zero 2 WH** (header fitted) or solder a 2 × 20 male header |
| Size / holes | 65 × 30 mm, 4 × M2.5 on 58 × 23 mm | Different from the Pi 4/5's 58 × 49 pattern (see §2) |
| UARTs on the header | One PL011 + one mini-UART, both on GPIO14/15 only | ESP32 takes the header UART. The LiDAR must use USB |

## 2. Mechanical

- The Zero plugs **upside down** onto the driver board's 40-pin header, like the larger Pis. Header pins point down into the driver board.
- The driver board's standoffs are on the Pi 4/5 pattern (58 × 49). The Zero's two holes along the header edge should line up with the two header-side standoffs (both 58 mm apart along the header). ⚠️ Verify on hardware. The far side is held by the header itself. Use 2 × M2.5 standoffs at header height (measure, ~11–12 mm) and consider a small adhesive pad under the far edge.
- No heatsink needed at thin-node loads; a small stick-on one is cheap insurance.

## 3. Power

| Point | Detail |
|---|---|
| Source | Driver board MP8759 buck (~5.1 V, 5 A) → 40-pin pins 2/4. The Zero needs < 0.6 A, so there's plenty of margin for LiDAR (~0.3 A) and camera (~0.25 A) |
| Planned change (⚠️ untested) | The Pi is to run from its own DFRobot DFR0969 battery module, with header pins 2 and 4 isolated first. See [power](../subsystems/power/README.md#dfrobot-dfr0969-2-way-18650-holder-with-5-v-and-33-v-outputs-owned-not-yet-mounted). Until then, this table is correct |
| Don't double-feed | Never plug a supply into the Zero's PWR IN while the rover powers it through the header |
| Power switch | The rover's slide switch also cuts the Zero. Shut it down first (`sudo poweroff`), or use a read-only root / overlay filesystem (`raspi-config` → Performance → Overlay FS) so hard power-off is safe |
| USB back-feed | With the board off, a laptop on the ESP32 USB-C will back-feed the 5 V rail and the Zero. Avoid |
| Low battery | The UPS cuts out at ~9 V with no warning. The rover node shuts down when `T:1001.v` < ~10.2 V |

Runtime estimate (≈ 25 Wh usable, 1 W board, 4 W average motors when driving): **≈ 3.8 h driving, ≈ 15 h parked with the host on.**

## 4. OS

```bash
# Raspberry Pi Imager: "Raspberry Pi OS Lite (64-bit)" (Bookworm), set hostname, user, Wi-Fi, enable SSH
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y python3-venv python3-serial git chrony
# more swap headroom for 512 MB (zram)
sudo apt install -y zram-tools && echo -e "ALGO=zstd\nPERCENT=50" | sudo tee /etc/default/zramswap
```

Install this repo's core library in a venv: `python3 -m venv ~/rover && ~/rover/bin/pip install -e core`.

## 5. Serial link to the ESP32 (40-pin UART)

Header pin 8 (TXD, GPIO14) → ESP32 RX; pin 10 (RXD, GPIO15) ← ESP32 TX. 115200 baud.
By default Bluetooth owns the PL011, so free it (BT isn't needed):

```bash
sudo raspi-config nonint do_serial_cons 1      # no login console on serial
sudo raspi-config nonint do_serial_hw 0        # enable UART
echo -e "enable_uart=1\ndtoverlay=disable-bt" | sudo tee -a /boot/firmware/config.txt
sudo systemctl disable --now hciuart
sudo usermod -aG dialout $USER && sudo reboot
# then /dev/serial0 → /dev/ttyAMA0 (PL011, stable baud)
~/rover/bin/python local/cli.py --serial /dev/serial0 '{"T":143,"cmd":0}' '{"T":130}'   # expect a T:1001 line
```

Don't connect USB-C #1 (ESP32 USB) to anything while the Zero uses the header UART: both drive the ESP32's RX.

**Faster line (project firmware from 2026-12-23).** The board boots at 115200 baud, where one IMU frame takes 17 ms.
The bridge asks for 921600 after opening the port, and has the board push every IMU sample instead of polling:

```bash
~/rover/bin/python firmware/tools/serial_probe.py --port /dev/ttyAMA0 --baud 921600   # times both speeds, reads only
```

```python
link = SerialTransport("/dev/ttyAMA0")
link.fast_link(921600)                    # echo off, 921600 at both ends; returns the speed in force
link.send(commands.imu_stream(10))        # a T:1002 frame per IMU sample, with its sample time
```

This needs the PL011 (`dtoverlay=disable-bt` above): the mini-UART's speed follows the core clock. If the port or the
wire cannot do the speed, the board returns to 115200 by itself after 3 s. After the ESP32 restarts it is at 115200
again, so the bridge calls `fast_link()` again. Not yet run on a Pi ⚠️; details in
[serial link](../subsystems/communication/serial-link.md).

## 6. Wi-Fi

- 2.4 GHz only: put the robot's network on a 2.4 GHz SSID (or a dual-band AP with a 2.4 GHz band).
- Disable power saving (big latency win): `sudo iw wlan0 set power_save off`, made permanent with a NetworkManager setting `wifi.powersave = 2`.
- **Antenna:** the PCB antenna is at the Zero's end opposite the USB ports. Mounted upside down over the driver board and inside an aluminium chassis, range may suffer. ⚠️ Check signal (`iw wlan0 link`) at the far end of the work area. If weak, orient the antenna end toward the open side of the plate.
- Use a static DHCP lease or mDNS (`<hostname>.local`) so the server finds the robot.
- Don't use the ESP32's own `UGV` AP for the server link: put the Zero and server on the same LAN.

## 7. LiDAR (LD19) via USB OTG

LD19 → driver-board LiDAR port (PH2.0 4P) → CP2102N #2 → driver **USB-C "LiDAR"** → **micro-USB OTG (USB-B) to USB-C cable** → Zero's "USB" port.
It appears as `/dev/ttyUSB0` at 230400 baud. With the ESP32 on the header UART, it's the only CP2102N on USB, so a simple udev rule works:

```
# /etc/udev/rules.d/99-wave-rover.rules
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", SYMLINK+="lidar", MODE="0660", GROUP="dialout"
```

The rover node forwards raw LD19 packets to the server; the server decodes them into `LaserScan`.

## 8. Camera (optional)

Camera Module 3 (or v2) with a **Zero camera cable**. Hardware H.264 stream to the server:

```bash
rpicam-vid -t 0 --width 640 --height 480 --framerate 20 --codec h264 --inline --listen -o tcp://0.0.0.0:8554
```

MediaMTX (RTSP/WebRTC) also runs comfortably on the Zero.

## 9. I²C: important bus conflict

The schematic wires the Pi's **GPIO2/3 (SDA1/SCL1)** directly onto the ESP32's I²C bus (INA219 0x42, OLED 0x3C,
IMU). **Never enable `i2c-1` (`dtparam=i2c_arm=on`).** Two masters corrupt the bus. Read sensors through the ESP32.
To read the UPS INA219 (0x41, true battery current), use a separate software bus on GPIO4/5 (pins 7/29):
`dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=4,i2c_gpio_scl=5`, with the UPS level jumper at 3.3 V.

## 10. Time sync

The server is the time source: `chrony` on the Zero with `server <server-ip> iburst prefer`. Sensor messages are
timestamped on the Zero.

## 11. Checklist

- [ ] Zero 2 WH (or header soldered); fits on the header-side standoffs
- [ ] Rover switch ON → Zero boots from the header 5 V (nothing on PWR IN)
- [ ] `enable_uart=1`, `dtoverlay=disable-bt`, console off; `{"T":130}` returns `T:1001` on `/dev/serial0`
- [ ] `serial_probe.py --port /dev/ttyAMA0 --baud 921600` reaches 921600 and counts about 89 pushed IMU frames a second
- [ ] `i2c-1` left disabled
- [ ] LiDAR on OTG → `/dev/lidar`
- [ ] Wi-Fi power save off; signal checked across the work area; static IP / mDNS
- [ ] chrony synced to the server
- [ ] Rover node watchdog stops motors within 0.5 s of server loss; low-battery shutdown works
- [ ] Overlay FS (or disciplined shutdown) to protect the SD card

---

## Appendix: Pi 4B / Pi 5 (not selected)

Kept for reference in case on-robot compute is needed later.

| Item | Pi 4B | Pi 5 |
|---|---|---|
| Header UART | `/dev/serial0` (`ttyS0`, or `ttyAMA0` with `disable-bt`) | `/dev/ttyAMA0` (`dtparam=uart0=on`) |
| Power | ~3 W idle / ~7 W max | ~3 W idle / ~8–9 W max (12 W with USB) |
| Pi 5 header-power quirk | n/a | USB capped at 600 mA unless `usb_max_current_enable=1` / `PSU_MAX_CURRENT=5000` |
| Cooling (inverted mount) | Heatsink | Check Active Cooler clearance; throttles at 85 °C |
| OS for on-robot ROS 2 | Ubuntu 22.04/24.04 | Ubuntu 24.04 + Jazzy |
| USB | 4 × USB-A (ESP32 + LiDAR by USB, udev by port path: `tools/99-wave-rover.rules`) | same |
