# Host computer

> **Key project decision (2026-12-15, board changed 2026-12-26): Orange Pi Zero 2W as a thin on-robot node; all deep processing on an off-robot server.** See [architecture](../../project/architecture.md) and [Orange Pi setup](../../guides/orange-pi-setup.md). The other rows are reference only.

| Host | Status | Notes |
|---|---|---|
| **Orange Pi Zero 2W** | **Selected** (on order). Not vendor-tested ⚠️ | Thin node: header UART0, expected `/dev/ttyS0` (free the console first), LiDAR on USB1, add-on I²C on pins 27/28. Power draw not measured |
| Raspberry Pi 4B | Vendor-tested | Mounts upside down on the 40-pin header. `/dev/serial0` |
| Raspberry Pi 5 | Vendor-tested | `/dev/ttyAMA0` |
| Raspberry Pi Zero 2 W | Superseded 2026-12-26, never fitted. Vendor connection diagram | [Old guide](../../guides/raspberry-pi-setup.md). Header UART `/dev/serial0`, LiDAR via USB OTG, ~0.6 W idle |
| Jetson Nano / Orin Nano | Vendor "supported" | Community: needs an adapter, boot-pin issues, UPS 5 V overload. Use USB serial and power from the battery rail |

## Raspberry Pi serial setup (not for the Orange Pi)

```bash
sudo raspi-config                                  # Interface → Serial: login shell NO, hardware YES
sudo systemctl mask serial-getty@ttyS0.service     # make sure the console is gone
sudo sed -i 's/console=serial0,115200 //' /boot/firmware/cmdline.txt
sudo usermod -aG dialout $USER
```

Or skip the 40-pin UART and use USB-C to the CP2102 (`/dev/ttyUSB0`) with a udev rule:

```
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", SYMLINK+="rover"
```

(The LiDAR CP2102 has the same VID/PID. Distinguish them by `ATTRS{serial}` or the USB port path.)

## Power for the host

- Pi 4B/5 can take 5 V from the driver board's MP8759 (5 V 5 A) through the 40-pin header.
- Jetson-class hosts: feed them from the battery rail through a dedicated regulator, not the UPS 5 V Type-C (overload latch).

## Vendor host software (optional)

[waveshareteam/ugv_rpi](https://github.com/waveshareteam/ugv_rpi): Flask web app (port 5000), JupyterLab (8888),
OpenCV / MediaPipe demos, AccessPopup hotspot fallback. See [RaspRover](../../related-products/rasprover.md).
This repo's local and ROS modes replace it.

## Community DDS tip

On a Pi 4, Fast DDS starved TF publishers. Use Cyclone DDS with `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`.
