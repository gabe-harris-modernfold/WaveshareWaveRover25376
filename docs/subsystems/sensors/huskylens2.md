# HUSKYLENS 2 (DFRobot SEN0638): complete capability reference

Owned and part of the robot. The wiring plan for this robot (the Zero's add-on I²C bus, pins 27/28, at 0x50, 5 V power) is in
[sensors/README.md](README.md#dfrobot-huskylens-2-ai-vision-sensor-owned-part-of-the-robot). This page lists
**everything the device can do**, and how each capability behaves on the WAVE ROVER.

**Sources:**
- [Product page](https://www.dfrobot.com/product-2995.html) and the [wiki](https://wiki.dfrobot.com/sen0638/): function guide pages 22613–23760, settings 22600, streaming 24966, camera 24965, MCP 22605, Xiaozhi 25003, custom models 22604, multi-model 25188, Model Hub 25015, firmware 22673, controllers 22635, power board 22601. Read 2026-12-15.
- [Protocol V0.4](../../../hardware/datasheets/HUSKYLENS2_Protocol_V0.4.md).
- [DFRobot_HuskylensV2](https://github.com/DFRobot/DFRobot_HuskylensV2) `python/smbus2/dfrobot_huskylensv2.py` (the Raspberry Pi library).

The wiki gives almost **no ranges, distances or maximum ID counts**. Where this page states a range, it is an estimate
and marked ⚠️.

## 1. Hardware

| Item | Value |
|---|---|
| SoC | Kendryte K230: dual-core RISC-V at 1.6 GHz, **6 TOPS** NPU |
| Memory / storage | 1 GB LPDDR4, 8 GB eMMC (SEN0638). SEN0638-TF uses an SD card as system storage. microSD slot |
| Camera | GC2093, 2 MP, 1/2.9", 60 fps. FOV not published ⚠️ |
| Swappable camera modules | SEN0683 microscope 30× ($11.90); SEN0728 adjustable focus, 2 MP, 1–150 cm ($11.90); SEN0729 IR night vision 850 nm ($11.90). The KIT0222 Plus kit ($104.90) adds a wide-angle camera and the Wi-Fi module |
| Screen | 2.4" IPS, 640 × 480, capacitive touch, fully laminated |
| Controls | Button A (top right): learn, photo, record, screenshot (double press), update mode (hold at power-on). Touch: swipe left/right between apps, swipe up/down on number pickers |
| Lights | 2 × white fill LEDs (default off; 80 % when first enabled). 1 × RGB status LED |
| Audio | MEMS microphone, 1 W speaker |
| Wireless | None built in. **TEL0191** slot-in module ($7.90): Wi-Fi 6, 2.4 GHz, 20/40 MHz, up to 286.8 Mbit/s, WEP/WPA/WPA2/WPA3, USB internally. Enables streaming, online model download, OTA updates, MCP and Xiaozhi |
| Ports | USB-C (power, USB storage, RNDIS network, firmware), Gravity PH2.0-4P (I²C or UART), microSD |
| Gravity pinout | **+, −, SCL/RX, SDA/TX** (silkscreen). Interface LED: blue = I²C, green = UART |
| Supply | 3.3–5 V, 1.5–3 W |
| Size / weight | 70 × 58 × 19 mm, 90 g |
| Power adapter board (in the box) | **PWR IN** (USB-C), **I2C/UART** (to the HUSKYLENS), **Gravity** (to the controller). Recommended for stable power |
| In the box | Adapter board, Gravity-4P 30 cm cable, dual PH2.0-4P 20 cm cable, straight and U-shaped brackets, M3 screws and nuts × 6 |
| Certifications | CE, FCC, RoHS, KC |

## 2. Built-in algorithms

The algorithm IDs come from the protocol. "Learn" means press Button A with the target under the "+" cursor;
"multi-angle" means long-press A and rotate the object. Every app can export and import its learned data: 5 slots,
`.json` + `.bin` files over USB.

| ID | Algorithm | What it does | Learning | Result data (protocol) | Tunable parameters | Rover use at 20 cm |
|---|---|---|---|---|---|---|
| 1 | **Face recognition** | Detects faces and recognises learned ones | A per face, multiple IDs | Box (x, y, w, h centre-based), ID, confidence, name + **5 landmarks** (eyes, nose, mouth corners) | Detection / recognition / NMS thresholds, multi-face acceleration (3+ faces, less accurate), face features, name | ❌ Poor at this height: faces are in view only beyond ~3.4 m and tiny ⚠️ |
| 2 | **Object recognition** | 80 COCO classes (person, chair, cup, dog …) | A on any detected class gives it an ID | Box, ID, class name, confidence | Detection, NMS | ✅ Floor-level objects; people as "person" at > 3–4 m |
| 3 | **Object tracking** | Follows **one** learned object | **Drag a box on the touch screen**, or `learnBlock(x, y, w, h)` over I²C | Box, ID, confidence | Threshold, name | ✅ Follow a target (a toy, a box, a person's legs) |
| 4 | **Colour recognition** | Finds blocks of a learned colour | A under the crosshair, multiple IDs | Box, ID | Block-area threshold, colour tolerance, name | ✅ Coloured markers or targets on the floor |
| 5 | **Object classification** | Whole-frame classification, **1000 ImageNet classes**. No box | A saves the current label | Label, ID, confidence (top-5 on screen) | Threshold (default 0.3), display count 0–6 (default 5) | ⚠️ Scene/object labelling, low value |
| 6 | **Self-learning classifier** | Learns any custom object without training | A, multi-angle long press | Label, ID, confidence | Threshold, name | ✅ Recognise specific objects ("my charger", "the door") |
| 7 | **Instance segmentation** | Pixel masks for the 80 COCO classes | A per object | Box, ID, name, confidence (mask on screen only) | Detection, mask, NMS thresholds | ⚠️ Mask isn't sent over I²C. Use 2 instead |
| 8 | **Hand recognition** | Palms, **21 keypoints**, learnable gestures | A, multi-angle | Box, ID, name + 21 × (x, y) | Detection / recognition / NMS | ⚠️ Gesture commands work if the hand is low or the camera tilts up |
| 9 | **Pose recognition** | Multi-person, **17 COCO keypoints**, learnable poses | A | Box, ID + 17 × (x, y) | Detection / recognition / NMS | ⚠️ Needs the whole person in frame (> 3.6 m when level) |
| 10 | **Licence plate** | Detects plates and reads the text | A | Box, ID, plate text as name/content | Detection | ❌ Not relevant indoors |
| 11 | **OCR** | Chinese and English text. Reads the block nearest the "+" cursor | A | Box, ID, text (content) | Detection, recognition thresholds | ✅ Read room/door labels and signs at camera height |
| 12 | **Line tracking** | Lines with strong colour contrast. Returns **vector arrows** including branches at junctions | A learns line colours (ID 0 = unlearned) | **RETURN_ARROWS**: start (320, 480), target x/y, angle −90…+90° (0 = straight ahead), length. Level-2 vectors for branches (`getCurrentBranch`, `getUpcomingBranchCount`, `getBranch`) | n/a | ✅ **Tilt 25–35° down**. Line-following track |
| 13 | **Emotion** | 7 fixed: anger 1, disgust 2, fear 3, happiness 4, neutral 5, sadness 6, surprise 7 | None | Box, ID (emotion), confidence | NMS | ❌ Faces too high, as for 1 |
| 14 | **Eye gaze** | Gaze direction and where it lands | A per direction | Projected angle (0–360°) and normalised length, ID | Detection / recognition / NMS | ❌ As 1 |
| 15 | **Face orientation** | Head pose: roll, yaw, pitch (°) | A per pose | Angles, ID | Detection / recognition / NMS | ❌ As 1 |
| 16 | **Tag recognition (AprilTag)** | Families **16h5, 25h9, 36h10, 36h11** (default 36h11, set with *Dict*) | A per tag | Box, ID, tag content | Dict | ✅ **Docking, relocalisation, waypoints.** Mount tags at ~20 cm. A 10 cm tag reads to ~2 m ⚠️ |
| 17 | **Barcode** | 1-D barcodes (symbologies not listed ⚠️) | A | Box, ID, content | n/a | ⚠️ Close range only |
| 18 | **QR code** | Decodes and tracks QR codes | A | Box, ID, content | n/a | ✅ Location or command cards at camera height |
| 19 | **Fall detection** | People lying on the floor (all boxes are ID 1) | None | Box, ID 1, confidence | Detection, NMS | ✅ **Best of the person functions at low height** |
| 20 | Depth detection | In the protocol only, undocumented ⚠️ | n/a | n/a | n/a | Test: monocular depth would help obstacle avoidance |
| 21 | Auto-drive 1 ("smart traffic") | Returns **steering and throttle** | n/a | Steering, throttle | n/a | ⚠️ For DFRobot's road mats. Interesting but unverified |
| 22 | Auto-drive 2 ("city roads") | Same | n/a | Steering, throttle | n/a | ⚠️ Same |
| 128–255 | **Installed custom models** | YOLO detection, classification or segmentation | Per model | As 2, 5 or 7 | Confidence threshold | ✅ Train on this house's objects |

Every result carries: ID, algorithm ID, xCenter, yCenter, width, height, confidence, name (≤ 32 bytes, UTF-8) and
content, plus per-algorithm private data (keypoints). `RETURN_INFO` adds maxID, the total result count, the learned
result count, and the block counts. The Pi library knocks with `boardType = 1` (large RAM), so **the Pi gets the
keypoint data**.

## 3. Running algorithms together

- `SET_MULTI_ALGORITHM` (0x0C): one combination of **2–3 algorithms** running in parallel.
- `SET_MULTI_ALGORITHM_RATIO` (0x0D): share of NPU time for each, e.g. 1:2.
- Example: AprilTag (16) + object recognition (2) + fall detection (19) for a patrol mode.

## 4. Host-controllable actions (protocol / Pi library)

| Action | CMD | Library call |
|---|---|---|
| Handshake | 0x00 | `knock()` / `begin()` |
| Get results | 0x01 | `getResult(algo)`, `available()`, `getCachedCenterResult()`, `getCachedResultByID()`, `getCachedResultNum()` … |
| Switch algorithm | 0x0A | `switchAlgorithm(algo)` |
| Name a learned ID | 0x0B | `setNameByID(algo, id, name)` |
| Get/set/apply algorithm parameters | 0x02 / 0x0E / 0x0F | `getAlgorithmParams()`, `setAlgorithmParams()`, `updateAlgoParams()` |
| Learn / forget | 0x22 / 0x23 | `learn(algo)`, `forget(algo)` |
| Learn a box (tracking) | 0x2C | `learnBlock(algo, x, y, w, h)` |
| Save / load learned "knowledge" (slots 0–4) | 0x24 / 0x25 | `saveKnowledges()`, `loadKnowledges()` |
| Photo (640 × 480 / 1280 × 720 / 1920 × 1080) / screenshot | 0x20 / 0x21 | `takePhoto(res)`, `takeScreenshot()` |
| Record audio, video or both (resolution, duration) | 0x2E / 0x2F | `startRecording()`, `stopRecording()` |
| End-to-end dataset recording with annotations | 0x30–0x32 (library only, not in the protocol doc) | `e2eStartRecording()`, `e2eStopRecording()`, `e2eSendAnnotation(text)` |
| Draw a rectangle / single rectangle / text on its screen; clear | 0x26 / 0x2D / 0x28; 0x27 / 0x29 | `drawRect()`, `drawUniqueRect()`, `drawText()` (font sizes 20–48), `clearRect()`, `clearText()` |
| Play a sound file at a volume | 0x2A | `playMusic(name, volume)` |
| Exit the current app | 0x2B | n/a |
| LLM agent: prompt / response / status / ready | 0x34 / 0x33 / 0x35 / 0x36 | Arduino library (UTF-8, fragmented) |

**Rover use:** the server can annotate the HUSKYLENS screen (`drawText` "DOCKING", "LOW BATT") and play alert sounds,
so it doubles as a small status display and speaker on the robot.

## 5. Settings (System Settings app)

| Setting | Options / default |
|---|---|
| Protocol type | **I²C (default, 0x50)**, UART 9600, UART 115200 |
| Screen brightness | 25–100 %, default 70 % |
| Menu auto-hide | 1–30 s, default 5 s |
| Fill LED brightness | Off by default; 80 % when first enabled |
| RGB LED brightness | Green, 0 % by default |
| Wi-Fi | Needs TEL0191. Scan, connect, saved passwords. Turning it off locks it off for 30 s |
| SD card tool | Repair system files, format |
| Device info | System and hardware version, memory, storage, device code, **CPU temperature** |
| Language | English (default), Español, Français, 한국어, Português (BR), 日本語, 简体中文, 繁體中文 |
| Factory reset | Restores everything |

Volume has no settings item. Set it through MCP/Xiaozhi (0–100 in steps of 10) or per `playMusic` call.

## 6. Video, photos and recording

- **Camera app:** photos, video recorder and album. Button A takes a photo or starts/stops recording; double-press A
  takes a screenshot.
- **Files over USB:** `Huskylens\storage\photo`, `…\screenshot`, `…\installation_package`.
- **Streaming:**
  - **RTSP**: `rtsp://<ip>:8554/live`.
  - **WebRTC**: open the device IP in a browser.
  - Both work **wired** (USB-C RNDIS, device at 192.168.88.1) or **wireless** (TEL0191).
- **Rover use:** RTSP over Wi-Fi straight to the server gives a second video source for server-side vision, without
  touching the Zero. ⚠️ 2.4 GHz airtime is shared with the Zero's link.

## 7. LLM features

| Feature | Details | Rover note |
|---|---|---|
| **MCP server** (protocol 2024-11-05) | Needs TEL0191 + network. Endpoint `http://<ip>:3000/sse`. **29 tools**: list/switch/multi-run models, get results, learn ("learn the leftmost object"), name, forget, photo, screenshot, music, audio recording, automated tasks, draw text/boxes, export/import models, view/set model parameters, screen brightness, volume, fill light | **Useful on the server**: an LLM agent on the server can query and drive the camera directly. LAN only, no cloud needed |
| **Xiaozhi voice agent** | Wake word "Hi Husky". 20 MCP tools by voice (switch models, learn and name objects, describe the scene, settings). One-time binding at xiaozhi.me (SMS login); model and voice chosen in its console | ⚠️ **Cloud dependency** (third-party service). Keep it off unless wanted |
| Agent API over I²C/UART | Send a prompt, poll status (0 idle, 1 processing, 2 speaking, 3 disabled), read a fragmented UTF-8 response | Lets the robot ask the agent questions; same cloud caveat |

## 8. Custom models and Model Hub

- **Train:** Ultralytics **YOLOv8n / YOLO11n** in detection, classification (`-cls`) or segmentation (`-seg`) form.
  Input **224, 320 or 640 px square** (training `imgsz` must match). Export to ONNX. At least 10 images per class.
- **Package:** HUSKYLENS2_Package_Generator (Windows 10+, .NET 7). App name, 60 × 60 icon, default confidence.
- **Install:** copy the ZIP to `Huskylens\storage\installation_package`, then Model Installation → Local. Or Online
  with TEL0191. The model gets algorithm ID 128–255.
- **Model Hub, ready to install (all YOLO11, 640 px unless noted):**
  - **Home objects** (bed, sofa, chair, table, lamp, TV, laptop, wardrobe, window, **door**, potted plant, photo frame): ✅ **useful for indoor navigation semantics**.
  - Construction PPE.
  - African wildlife.
  - Soccer player/ball.
  - Game "enemy" (head/person).
  - F1 car segmentation.
  - Flower segmentation.
  - Dog breeds (10 classes, 224 px classification).
- **Rover use:** collect images with the HUSKYLENS itself (photos or e2e recording), train on the server's GPU, and
  install. Examples: this robot's dock, chair legs, and cables on the floor.

## 9. Firmware

- Current **1.4.2**. The library requires ≥ 1.4.2.
- Flash with K230BurningTool (Windows; macOS/Linux builds exist) plus the Zadig driver for "K230".
- To enter update mode: power off, **hold A**, power on, release after ~2 s. Connect directly, not through a hub.
- ⚠️ Flashing **erases the USB storage**: export learned models and photos first.
- Online OTA needs TEL0191.

## 10. Controllers and libraries

- Arduino (C++, library "DFRobot_HuskylensV2"), micro:bit (MakeCode), Mind+, UNIHIKER K10/M10, **Raspberry Pi Python**.
- The Pi library is `python/smbus2/dfrobot_huskylensv2.py` (`pip install smbus2 pyserial`).
  - Classes: `HuskylensV2_I2C(bus_num=1)` and `HuskylensV2_UART(tty_name="/dev/ttyS0", baudrate=115200)`.
  - **On this robot, use `HuskylensV2_I2C(bus_num=3)`**: never bus 1.
- The owned **UNIHIKER K10** is also a supported controller. It could drive the HUSKYLENS on a bench without the robot.

## 11. Mounting at 20 cm: summary

Assumes FOV ≈ 60° × 45° (not published ⚠️).

| Tilt | Floor visible | Best for |
|---|---|---|
| 0° | ~0.5 m to the horizon | AprilTag/QR at 1–4 m, objects, whole people beyond ~3.6 m |
| 15° down | ~0.27–2.7 m | Mixed: floor objects, tags at camera height |
| 30° down | ~0.15–1.5 m | Line tracking, floor objects, drop-offs |

- **Works well at 20 cm:** line tracking, AprilTag, QR, OCR on low signs, colour, object recognition, object tracking,
  self-learning classifier, fall detection, custom models.
- **Weak at 20 cm:** face recognition, emotion, gaze, face orientation, pose and hands at close range. The view tilts
  away from head height.
- **For both:** put it on a tilt servo (the ST3215 bus port supports pan-tilt) and set the tilt for each task.
- **Mounting cautions:**
  - A 20 cm post may shadow the LiDAR plane: keep it thin, at the front, and mask that angle.
  - Use a stiff bracket against wobble in skid-steer turns.
  - Mount at the front edge so the chassis stays out of a downward view.

## Open questions

- FOV of the stock lens.
- Real I²C poll rate on the Orange Pi's `pi-i2c2` bus, and whether the Raspberry Pi library runs there with the right bus number.
- What depth detection (ID 20) and auto-drive (21/22) output.
- Barcode symbologies.
- SDA/SCL voltage when powered at 5 V.
- Detection ranges for AprilTag, QR and people.

All ⚠️; see [open-questions.md](../../ai-context/open-questions.md) rows 15–17.
