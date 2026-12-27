# Orange Pi Zero 2W setup (on-robot thin node)

The on-robot host is an **Orange Pi Zero 2W** (owner, 2026-12-26). It replaces the planned Raspberry Pi Zero 2 W, which
was never fitted. The job is unchanged: I/O, safety and streaming, with deep processing on a server
([architecture](../project/architecture.md), [decision](../project/decisions.md)).

> ⚠️ **Written before the board arrived.** Everything here comes from the sources below or is marked as inference.
> Nothing has been run on the owner's board. "The Zero" in this repo's docs now means this board.

Sources, read 2026-12-26: [product page](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-Zero-2W.html) (P),
[official wiki](http://www.orangepi.org/orangepiwiki/index.php/Orange_Pi_Zero_2W) (W),
[mainline device tree](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h618-orangepi-zero2w.dts) (DT),
[CNX Software](https://www.cnx-software.com/2023/09/09/orange-pi-zero-2w-raspberry-pi-zero-2w-alternative-4gb-ram/) (CNX);
driver-board header from [General_Driver_for_Robots.md](../../hardware/schematics/General_Driver_for_Robots.md).

## 0. Four traps when coming from a Raspberry Pi

1. **Header pins 8/10 are the Linux debug console**, on by default. The ESP32 sits on those pins (§5).
2. **`/dev/i2c-3` may be the ESP32's bus.** The wiki's example shows header pins 3/5 (TWI1) as `/dev/i2c-3`. The older
   plan in this repo called the *safe* add-on bus "bus 3". Never open a bus by number without checking it (§9).
3. **The add-on I²C bus moves** from pins 7/29 to **pins 27 (SDA) / 28 (SCL)**. GPIO4/5 do not exist here.
4. **No CSI camera connector is listed, and no hardware video encoder works on Linux** (W: "Video codec: NO") (§8).

`raspi-config`, `config.txt`, `dtoverlay=…`, `rpicam-vid`, RPi.GPIO and pigpio do not apply to this board.

## 1. At a glance

| Item | Value | Consequence on the rover |
|---|---|---|
| SoC / RAM | Allwinner H618, 4 × Cortex-A53 up to 1.5 GHz / **1 GB** LPDDR4 (owner, 2026-12-26; also sold with 1.5, 2 or 4 GB: P, W) | Twice the 512 MB of the Pi, but still small: server image, no desktop. Still a thin node by project decision |
| Power | 5 V 2 A or 3 A supply recommended (P, W). Draw not published ⚠️ | Budget 2 A until measured |
| Wi-Fi / BT | **2.4 and 5 GHz** 802.11 a/b/g/n/ac, BT 5.0 (P, W); external antenna (CNX) | Place the antenna outside the aluminium chassis (§6) |
| USB | 2 × USB-C, USB 2.0. USB0 is device or host, USB1 is host only (W) | LiDAR on **USB1** |
| 24-pin FPC | Expansion board with 2 × USB, 100M Ethernet, audio, IR, buttons (P, W) | Not planned |
| Camera | No CSI connector listed | USB camera or the HUSKYLENS 2 |
| GPIO header | 40-pin, 3.3 V logic, **supplied unsoldered** (W) | Solder a 2 × 20 male header |
| Size / weight | 65 × 30 × 1.2 mm, 12.5 g (P, W). Four Ø3.0 mm holes, **spacing not found** ⚠️ | Same outline as the Pi Zero; measure the holes before relying on them (§2) |
| Storage | microSD + 16 MB SPI flash (P, W) | microSD |

## 2. Mechanical

- The plan is the same: plug it **upside down** onto the driver board's 40-pin header. ⚠️ Before powering, check that
  **pin 1 meets pin 1** and that nothing on the board's face touches the driver board. Its connectors and chips are not
  where the Pi Zero's are.
- Hole spacing is not confirmed as the Pi Zero's 58 × 23 mm. Measure it. The far edge is held by the header itself.
- The CAD model still draws a Pi Zero 2 W (`payload.pi_zero`). The outline matches; connector positions and heights do not ⚠️.

### Header pins that matter here

| Pin | Orange Pi | On the rover |
|---|---|---|
| 2, 4 | 5 V, accepts input (W) | Fed by the driver board |
| 3, 5 | TWI1 SDA (PI8) / SCL (PI7) | **The ESP32's I²C bus. Never enable** |
| 8, 10 | UART0 TX (PH0) / RX (PH1) | ESP32 RX / TX |
| 11, 13 | PH2 / PH3, or UART5 TX / RX | Pin 11: SEN0609 presence bit, if fitted. Together, a spare UART |
| 27, 28 | TWI2 SDA (PI10) / SCL (PI9) | **Add-on I²C bus** (HUSKYLENS 2, UPS INA219) |
| 1, 17 | 3.3 V | Not connected to the driver board's 3.3 V |

The driver board uses only pins 2, 4, 3, 5, 8, 10 and the grounds; the rest pass through to its second header.

## 3. Power

| Point | Detail |
|---|---|
| Source | Driver board MP8759 buck (~5.1 V, 5 A) → header pins 2/4. The wiki documents powering this way but recommends USB-C, and says to switch to USB-C if the board is unstable |
| Planned change (⚠️ untested) | Run it from its own DFRobot DFR0969 module, header pins 2 and 4 isolated first. See [power](../subsystems/power/README.md#dfrobot-dfr0969-2-way-18650-holder-with-5-v-and-33-v-outputs-owned-not-yet-mounted) |
| Don't double-feed | **Never plug a supply into either USB-C while the rover powers it through the header.** Both ports accept power, and no back-feed protection is documented ⚠️ |
| Power switch | The rover's switch also cuts the Zero. Run `sudo poweroff` first |
| USB back-feed | A laptop on the ESP32 USB-C back-feeds the 5 V rail and the Zero. Avoid |
| Low battery | The UPS cuts out at ~9 V with no warning. The rover node shuts down when `T:1001.v` < ~10.2 V |

Runtime with the host on is not estimated: neither its draw nor the motors' has been measured. The rover alone reads
about 2.4 W at rest ([power](../subsystems/power/README.md)).

## 4. OS

Official images (W): Debian 12, Debian 11 or Ubuntu 22.04 on kernel 6.1. Use the **Debian 12 server** image. Armbian
lists the board as community-supported, and its overlay names differ (`i2c2-pi`, not `pi-i2c2`).

Headless Wi-Fi, before the first boot (W): on a Linux machine, mount the card and, in `/boot`, copy
`orangepi_first_run.txt.template` to `orangepi_first_run.txt`. Set `FR_net_change_defaults=1`, `FR_net_wifi_enabled=1`,
`FR_net_wifi_ssid` and `FR_net_wifi_key`. It is read on the first boot only; later use `nmtui`. Windows does not
normally mount the card's Linux partition: use WSL, or a screen on the mini HDMI port.

**Change both default passwords at once** (`orangepi` and `root`, both with password `orangepi`):

```bash
passwd && sudo passwd root
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y python3-venv python3-serial git chrony i2c-tools gpiod
python3 -m venv ~/rover && ~/rover/bin/pip install -e core     # from this repo's folder
```

## 5. Serial link to the ESP32 (header pins 8/10)

Pin 8 (UART0 TX) → ESP32 RX; pin 10 (UART0 RX) ← ESP32 TX. 115200 baud. Expected device: **`/dev/ttyS0`** on kernel 6.1,
`/dev/ttyAS0` on 5.4 ⚠️.

UART0 is the debug console, so it must be freed. The wiki advises against using it as a normal port and gives no steps;
these are the usual ones ⚠️ untested:

```bash
cat /proc/cmdline                                   # look for console=ttyS0
grep -n console /boot/orangepiEnv.txt               # console=serial or both: change it to console=display
sudo systemctl mask --now serial-getty@ttyS0.service
sudo usermod -aG dialout $USER && sudo reboot
~/rover/bin/python local/cli.py --serial /dev/ttyS0 '{"T":143,"cmd":0}' '{"T":130}'   # expect a T:1001 line
```

Do **not** apply the `disable-uart0` overlay: it turns the port off altogether.

⚠️ **Boot risk (inference).** The bootloader uses UART0 whatever Linux is set to:

- Its text reaches the ESP32 at every boot. It is not JSON, so it should be ignored.
- Bytes from the ESP32 could look like a key press and **stop the Zero's automatic boot**. The ESP32 prints its own boot
  text when the rover is switched on, at the same moment. Test 10 cold starts on the header before trusting it.
- If it hangs, use **UART5** (overlay `ph-uart5`, pin 11 TX / 13 RX, probably `/dev/ttyS5`), jumpered to the driver
  board's pins 8/10 with the Zero's own 8/10 disconnected. That needs an adapter or jumpers, not a straight plug-in, and
  pin 11 is then not free for the SEN0609. Or use USB-C to the ESP32's CP2102N (`/dev/ttyUSB0`).

Don't connect USB-C #1 (ESP32 USB) to anything while the Zero uses the header UART: both drive the ESP32's RX.

**Faster line** (project firmware from 2026-12-23). The repo's default of 921600 baud may not work here ⚠️. If this UART
runs from the usual 24 MHz Allwinner clock (inference), it can only divide down from 1 500 000, so 921600 and 460800 miss
by a wide margin while **1 500 000 and 500 000 are exact**. The firmware accepts both. Let the probe decide; it only reads:

```bash
~/rover/bin/python firmware/tools/serial_probe.py --port /dev/ttyS0 --baud 1500000
~/rover/bin/python firmware/tools/serial_probe.py --port /dev/ttyS0 --baud 500000
```

If neither end can do a speed, the board returns to 115200 by itself after 3 s. Details in
[serial link](../subsystems/communication/serial-link.md).

## 6. Wi-Fi

- Dual-band. 5 GHz avoids the ESP32's 2.4 GHz traffic but carries less far through walls. Test both.
- Disable power saving: `sudo iw wlan0 set power_save off`, made permanent with NetworkManager `wifi.powersave = 2`.
- **Antenna:** external, on a lead. Fix it under the printed hood, away from the aluminium deck. ⚠️ Check signal
  (`iw wlan0 link`) at the far end of the work area.
- The radio (UWE5622) uses a vendor driver. Reliability is not known ⚠️: log dropouts during the first tests.
- Use a static DHCP lease or mDNS. Don't use the ESP32's own `UGV` AP for the server link.

## 7. LiDAR (LD19) over USB

LD19 → driver-board LiDAR port → CP2102N #2 → driver **USB-C "LiDAR"** → Zero **USB1** (host only). It should appear as
`/dev/ttyUSB0` at 230400 baud.

⚠️ Cable: a plain USB-C to USB-C cable may not work, because small boards often lack the USB-C signalling it needs. The
safe choice is a USB-C (male) to USB-A (female) OTG adapter plus a USB-A to USB-C data cable.

```
# /etc/udev/rules.d/99-wave-rover.rules
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", SYMLINK+="lidar", MODE="0660", GROUP="dialout"
```

USB0 starts in device mode. The `usb0-host` overlay makes it a second host port, but only while the board is powered
through the header (DT).

## 8. Camera (optional)

- **First choice:** the HUSKYLENS 2, with its TEL0191 Wi-Fi module streaming video straight to the server.
- **Or a USB camera** that outputs MJPEG or H.264 itself, passed through without re-encoding. MJPEG needs several times
  the airtime of H.264. Software H.264 on the four A53 cores is untested ⚠️. A USB camera also needs USB0 as a host, or a hub.

## 9. I²C: important bus conflict

The driver board wires header **pins 3/5** onto the ESP32's I²C bus (INA219 0x42, OLED 0x3C, IMU, all P1 sensors).
**Never enable the `pi-i2c1` overlay.** Two masters corrupt the bus. It is off by default. Read those sensors through the ESP32.

For the HUSKYLENS 2 (0x50) and the UPS INA219 (0x41), enable **`pi-i2c2`** (pins 27 SDA / 28 SCL):
`sudo orangepi-config` → System → Hardware → `pi-i2c2` → Save → Back → Reboot.

**The number in `/dev/i2c-N` does not match the bus name** (W). The wiki's example has pins 27/28 as `/dev/i2c-4` and pins
3/5 as `/dev/i2c-3`. Look it up by hardware address before opening anything:

```bash
ls /sys/devices/platform/soc*/*/i2c-* | grep "i2c-[0-9]"
# 5002800 = TWI2, pins 27/28: the add-on bus
# 5002400 = TWI1, pins 3/5:   the ESP32's bus, must NOT be listed
```

This is a hardware bus, unlike the bit-banged one planned on the Raspberry Pi. Pull-ups on pins 27/28 are not
documented ⚠️. The wiki's `pi-uart3` uses the same pins, so leave it off.

## 10. Time sync

`chrony` on the Zero with `server <server-ip> iburst prefer`. Sensor messages are timestamped on the Zero.

## 11. Checklist

- [ ] 1 GB confirmed with `free -h`; hole spacing and connector positions recorded in this file
- [ ] On the bench, from USB-C, off the rover: boots, default passwords changed, Wi-Fi works
- [ ] Power draw measured at idle and under load
- [ ] Header soldered; pin 1 checked against the driver board; nothing touches when plugged in
- [ ] Rover switch ON → boots from header 5 V, nothing in either USB-C port; 10 cold starts out of 10
- [ ] Console off UART0; `{"T":130}` returns `T:1001` on `/dev/ttyS0`
- [ ] `serial_probe.py` run at 1500000 and 500000; the best speed written here
- [ ] `pi-i2c1` left off (5002400 not listed); `pi-i2c2` on and its `/dev` number written here
- [ ] LiDAR on USB1 → `/dev/lidar`
- [ ] Wi-Fi power save off; signal checked on both bands across the work area
- [ ] chrony synced to the server
- [ ] Watchdog stops the motors within 0.5 s of server loss; low-battery shutdown works
