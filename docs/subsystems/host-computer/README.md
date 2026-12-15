# Host computer

> **Project decision (2026-12-15): Raspberry Pi only.** Full setup in [Raspberry Pi setup](../../guides/raspberry-pi-setup.md). Jetson rows below are reference only.

| Host | Status | Notes |
|---|---|---|
| Raspberry Pi 4B | Vendor-tested | Mounts upside down on the 40-pin header. `/dev/serial0` |
| Raspberry Pi 5 | Vendor-tested | `/dev/ttyAMA0` |
| Raspberry Pi Zero (2 W) | Vendor connection diagram | Light projects (line follower) |
| Jetson Nano / Orin Nano | Vendor "supported" | Community: needs an adapter, boot-pin issues, UPS 5 V overload. Use USB serial and power from the battery rail |

## Raspberry Pi serial setup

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
