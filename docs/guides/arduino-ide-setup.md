# Arduino IDE setup for the General Driver for Robots

> **Preferred for this repo:** the scripted `arduino-cli` toolchain in [`firmware/`](../../firmware/README.md)
> (`setup.ps1`, `build.ps1`, `flash.ps1`). It pins core 2.0.11 locally and needs no IDE. This page is the manual IDE route.

Source: [How To Install Arduino IDE](https://www.waveshare.com/wiki/How_To_Install_Arduino_IDE) (Waveshare), plus
the `ugv_base_general` README and community notes.

## 1. Install the IDE

1. Download Arduino IDE from https://www.arduino.cc/en/software and install it, accepting the driver prompts.
2. If you are reinstalling, first delete the hidden folder `C:\Users\<you>\AppData\Local\Arduino15`.

## 2. Add the ESP32 board package (core 2.0.11)

The WAVE ROVER, UGV01 and UGV02 demos are written for **ESP32 Arduino core 2.0.11**.
Core 3.x renamed the LEDC API (`ledcSetup` / `ledcAttachPin`) and the firmware will not compile.

**Option A, Board Manager:**

1. File → Preferences → *Additional boards manager URLs*: `https://dl.espressif.com/dl/package_esp32_index.json`
   (comma-separate multiple URLs; Espressif's current URL `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json` also works).
2. Tools → Board → Boards Manager → search "esp32" → install **2.0.11**.

**Option B, offline package (Waveshare):**

1. Download the package from Waveshare's Google Drive link on the wiki page.
2. Unzip it into `C:\Users\<you>\AppData\Local\Arduino15\packages`.

## 3. Libraries

| Library | How |
|---|---|
| Waveshare "General-Libraries" bundle | https://files.waveshare.com/wiki/common/General-Libraries.zip → `Documents\Arduino\libraries` |
| SCServo (bus servos) | Copy the `SCServo` folder from the firmware repo, or https://files.waveshare.com/upload/7/78/SCServo.rar |
| ArduinoJson, LittleFS, Adafruit_SSD1306, INA219_WE, ESP32Encoder, PID_v2, SimpleKalmanFilter, Adafruit_ICM20X, Adafruit_ICM20948, Adafruit_Sensor | Library Manager |
| ESP32Servo (PWM servo demo) | https://files.waveshare.com/upload/b/b9/ESP32Servo-master.zip |

The library folder is shown in File → Preferences → *Sketchbook location* (`\libraries`).

## 4. Board settings

| Setting | Value |
|---|---|
| Board | **ESP32 Dev Module** (Tools → Board → ESP32 Arduino) |
| Port | CP2102 COM port (install the [CP210x driver](https://files.waveshare.com/wiki/common/CP210x_USB_TO_UART.zip) if missing) |
| Upload speed | 921600 (drop to 115200 if uploads fail) |
| Flash size / partition | Defaults (4 MB). Check the partitions in the vendor `build/` folder |

## 5. Open and upload the rover firmware

1. Open `reference/vendor-code/WAVE_ROVER_V0.9_firmware/WAVE_ROVER_V0.9.ino` (or the upstream `General_Driver.ino`).
2. Edit `data/wifiConfig.json` to your own WiFi.
3. Upload. The auto-download circuit handles BOOT / EN.
4. Open Serial Monitor at **115200** and send `{"T":130}` to test.

## 6. SD card demo caveat

The vendor SD demo says to delete the `SD` folder from the Arduino15 libraries before building, and to upload
before inserting the card.

## Troubleshooting

| Symptom | Fix |
|---|---|
| No COM port / "unidentified device CP2102" / Code 28 | Install the CP210x VCP driver: the `CP210x_WIN10…/silabser.inf` in Waveshare's zip, via right-click → Install or `pnputil /add-driver silabser.inf /install` (admin). See [controller gotchas](../subsystems/controller/README.md#10-gotchas) |
| Port opens but the board is silent | You're on the LiDAR USB-C. Use the one nearest the TF slot |
| `ledcSetup was not declared` | You are on core 3.x. Install 2.0.11 |
| Web UI gone after uploading a demo | Re-flash the factory image ([firmware](../subsystems/firmware/README.md)) |
