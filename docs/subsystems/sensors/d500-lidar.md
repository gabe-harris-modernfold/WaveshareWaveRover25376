# D500 LiDAR kit (LDROBOT STL-19P): specs, wiring and mounting

🛒 **Planned purchase** (2026-12-16): the "Dxtvate D500 LiDAR Kit" on Amazon, ASIN
[B0FZ8TZHV2](https://www.amazon.com/dp/B0FZ8TZHV2). This is the 360° LiDAR the [sensor inventory](README.md) lists
as the next purchase. It replaces the LD19 that earlier docs assumed.

> **What it is.** The D500 is LDROBOT's developer kit: the **STL-19P** dTOF sensor plus a **CP2102 USB adapter**. The
> STL-19P succeeds the LD19. It has the same footprint, holes, connector and serial frame, but it is 0.2 mm taller,
> samples faster (5000 vs 4500 Hz) and copes with more ambient light (60 vs 30 klux). Waveshare sells the same kit as
> SKU 25978. The Amazon listing could not be read (Amazon returned HTTP 503 to the research fetch), so the seller's box
> contents are ⚠️ unverified.

**Sources** (read 2026-12-16):
- **[DS]** [LDROBOT STL-19P datasheet EN v1.0](https://files.waveshare.com/wiki/D500-LiDAR-Kit/LDROBOT_STL-19P_Datasheet_EN_v1.0(1).pdf) (2023-09-28): specs and the dimensioned drawing (±0.2 mm).
- **[WW]** [Waveshare wiki: D500 LiDAR Kit](https://www.waveshare.com/wiki/D500_LiDAR_Kit) · **[WP]** [Waveshare product page](https://www.waveshare.com/d500-lidar-kit.htm).
- **[LD19M]** [LD19 development manual V2.3](https://elecrow.com/download/product/SLD06360F/LD19_Development%20Manual_V2.3.pdf): the serial frame and CRC. There is no public STL-19P protocol manual.
- **[LD19]** [LD19 datasheet](../../../hardware/datasheets/LD19_LDROBOT.pdf) (in the repo): same footprint and holes.
- Waveshare's downloadable [STEP](https://files.waveshare.com/upload/d/d2/DTOF-LIDAR-LD19-STEP.zip) and [STL](https://files.waveshare.com/upload/1/1d/DTOF-LIDAR-LD19-STL_%281%29.zip) are of the **LD19**, not the STL-19P. The parametric model in [`cad/`](../../../cad/README.md) follows the STL-19P drawing.

## 1. Specifications

| Item | Value | Source |
|---|---|---|
| Ranging | dTOF, **5000 samples/s** (fixed) | DS |
| Range | 0.03–12 m on a white target (80 %); 0.03–8 m on a black target (4 %) | DS |
| Accuracy | ±10 mm (σ 2) at 0.03–0.5 m; ±20 mm (σ 4) at 0.5–2 m; ±30 mm (σ 15) at 2–12 m | DS |
| Scan rate | 6 / **10** / 13 Hz (min / typ / max). Set with the PWM pin; internal 10 Hz otherwise | DS |
| Angular resolution | 0.72° at 10 Hz (≈ 500 points per turn) | DS |
| Field of view | 360° | DS |
| Beam pitch error | 0.5–2° (the scan is a shallow cone, not a perfect plane) | DS |
| Laser | 905 nm (895–915), IEC 60825-1 **Class 1**, 21 CFR 1040.10/.11 | DS |
| Ambient light | up to 60 klux | DS |
| Glass | multi-echo, detects glass within ±5° of normal incidence | DS |
| Supply | 4.5 / **5** / 5.5 V, **290 mA** working (1.45 W). Start-up current is "TBD" in DS ⚠️ (LD19: 300 mA) | DS, WW |
| Motor | brushless (BLDC); noise ≤ 45 dB at 30 cm | DS |
| Interface | UART **230400 8N1**, output only, 3.3 V logic (high 3.0–3.6 V). Streams on its own once the rotation is stable | DS |
| Connector | **ZH1.5T-4P**: 1 Tx, 2 PWM, 3 GND, 4 P5V | DS |
| Size | 54.00 × 46.29 × 35.0 mm over the ears; body 38.59 × 38.59 | DS |
| Weight | 45 g without cable | DS, WP |
| Environment | −10 to 45 °C operating, −30 to 70 °C storage, **IP5X**, ≥ 10 000 h life | DS |
| Kit contents (Waveshare) | Sensor, CP2102 USB adapter, USB-A ↔ micro-USB cable (~20 cm), 4-pin cable (~100 mm) | WP |

**Source conflicts:**
- **The PWM pin when unused.** DS and LD19M say "must be grounded". WW says a floating or high-impedance pin selects internal 10 Hz. The General Driver leaves it floating (below). The LD19 works that way on this board, and the D500 is expected to as well ⚠️.
- **Tx high level.** DS gives a 3.6 V maximum; WW gives 3.5 V.
- **Size.** WW quotes "38.59 × 38.59 × 33.50", which is the bare body with the LD06 height. Use DS.

## 2. Data

There are no commands: start, stop and speed are set only through the PWM pin. The frame below is the LD19's [LD19M §3].
The STL-19P is read as an LD19 by LDROBOT's own `ld_desktop` ("LDS19") and by third-party libraries, so the frame is
assumed to be the same ⚠️.

| Field | Bytes | Meaning |
|---|---|---|
| Header | 1 | `0x54` |
| VerLen | 1 | `0x2C`: type 1, 12 points |
| Speed | 2 | deg/s (3600 = 10 Hz) |
| Start angle | 2 | 0.01° |
| Points | 12 × 3 | distance u16 in mm, intensity u8 (≈ 200 for white within 6 m) |
| End angle | 2 | 0.01° |
| Timestamp | 2 | ms, wraps at 30000 |
| CRC8 | 1 | table lookup over all the preceding bytes, init 0 (table in LD19M pp. 8–9) |

47 bytes per frame, little-endian. Point *i* has angle `start + i × (end − start) / 11` (handle the wrap through 360°).
At 5000 points/s that is ≈ 417 frames/s and ≈ 19.6 kB/s, about 85 % of the 230400-baud line. The rover node forwards
the raw bytes ([architecture](../../project/architecture.md): about 0.2 Mbit/s).

**Angle convention.** 0° is the triangle mark on the head ("This forward"). Angles increase **clockwise seen from
above**: a left-handed frame [DS §5.5]. The ROS driver flips this (`laser_scan_dir: True`). In the sensor's own
right-handed frame (x = 0°, z up), the connector faces **−y**, the single ear is at **+y**, and the two-ear pair sits
front and back, 8.53 mm toward −y. This was read from three drawing views and the triangle, not tested ⚠️
([open question 36](../../ai-context/open-questions.md)).

## 3. Wiring on the WAVE ROVER

```
STL-19P ZH1.5T-4P ── PH2.0-4P ↔ ZH1.5-4P cable ──► driver H7 "LiDAR" ─► CP2102N U3 ─► driver USB-C #2 ─► Zero 2 W USB OTG
   1 Tx  ─────────────────────────────────────────►  1 CP_RX (LiDAR TX in)
   2 PWM ─────────────────────────────────────────►  2 not connected (internal 10 Hz)
   3 GND ─────────────────────────────────────────►  3 GND
   4 P5V ◄─────────────────────────────────────────  4 5 V (MP8759 rail)
```

- The pin order of the driver's H7 port ([schematic](../../../hardware/schematics/General_Driver_for_Robots.md)) matches the sensor's, so the cable is **straight through**.
- **The kit has no PH2.0 ↔ ZH1.5 cable.** That cable comes with Waveshare's LD19, not with the D500. Buy or crimp a PH2.0-4P ↔ ZH1.5-4P cable, about 150 mm. Check pin 1 at both ends before powering up.
- **Alternative, without the driver board:** plug the sensor into the kit's own CP2102 adapter, and the adapter's micro-USB into the Zero's OTG port. This uses the same single USB port.
- **Power.** 290 mA at 5 V fits the MP8759's 5 A easily ([Zero setup](../../guides/raspberry-pi-setup.md)).
- **udev.** The driver's U3 and the kit adapter are both CP210x (`10c4:ea60`), the same as the ESP32 bridge. Use `ATTRS{serial}` or the port path ([host-computer](../host-computer/README.md)).
- **Speed control.** Not wired on this board (H7-2 is NC). To use it, run a wire from sensor pin 2 to a free 3.3 V PWM pin (20–50 kHz, 40 % duty ≈ 10 Hz).

## 4. Mounting and CAD

`cad/` has a parametric STL-19P and a printed PETG adapter, in two placements. Enable it with `payload.d500=true`.
`python cad/lidar.py` builds the rover with the sensor, exports the adapter (`cad/out/lidar/<mount>/d500_adapter.stl`)
and writes `report.json`. The report gives the scan-plane height, the URDF origin, bolt clearances, interference, and
which parts cut the scan plane and at which bearings.

```powershell
python cad/lidar.py --render
```

```powershell
python cad/lidar.py --set payload.expansion_plate=true --render
```

| | **Roof** (default without the plate) | **Plate** (default with the expansion plate) |
|---|---|---|
| Where | Flat aluminium at the front of the deck, ahead of the top window. Axis at x 38, y 0 | Front of the expansion plate, axis at x 26, y 0, over the plate's Ø11 cross cut-out |
| Adapter fixing | 2 × M3 through the deck's front Ø3.2 holes (x 61.725, y ±28), nuts under the deck ⚠️ access | 2 × M3 through the plate's Ø3.2 pair (x 49.8, y ±18.06) |
| Sensor fixing | 3 × M2 screws into M2 heat-set inserts in the adapter (the ears are Ø2.5 with Ø4.46 × 2 counterbores) | same |
| Scan plane | **121.6 mm** above the ground (27.2 above the 6 mm adapter) | **153.6 mm** (with the 30 mm ⚠️ standoffs) |
| URDF `laser` in `base_link` | x 0.038, y 0, z 0.0809, yaw 0 | x 0.026, y 0, z 0.1129, yaw 0 |
| Shadows | None from the stock rover: the Pi Zero (top 99.9) and the antenna tip (≈ 100) are below the beam | None from the stock rover |

**Orientation.** `payload.d500_yaw` = −90 puts the sensor's 0° forward (laser yaw 0), the connector on the right (−y)
side and the single ear on the left. Any other yaw works: the URDF yaw follows from `d500_yaw + Lidar.zero_deg`.

**Conflicts with other payloads:**
- **DFR0969 holder on the roof.** It stands 135.3 mm high, above the roof scan plane, so it shadows a wide rear sector. `cad/lidar.py --set payload.dfr0969=true` reports the sector.
- **Expansion plate.** With the plate fitted, the DFR0969 moves onto the plate and takes the plate's whole length. The LiDAR and the holder cannot both sit on the plate; the interference check flags this. Choose one: the holder somewhere else, or the LiDAR on a mast above the holder (`lidar.riser_h`).
- **Keep the window clear.** Keep the band from 23.2 to 33.2 mm above the ears uncovered, all the way round. Nothing taller than the scan plane should be within the rover's outline.

**Numbers to measure once the sensor arrives** (all ⚠️ in `params.Lidar`): ear thickness (3.5 scaled), connector
height, body corner radius, real mass, and the 0° direction.

## 5. Software

| Layer | What | Notes |
|---|---|---|
| Rover (Zero 2 W) | Forward the raw 230400 stream to the server | [architecture](../../project/architecture.md), option A. `/dev/lidar` udev symlink |
| Server, ROS 2 | [`ldlidar_stl_ros2`](https://github.com/ldrobotSensorTeam/ldlidar_stl_ros2), `ld19.launch.py`, `product_name: LDLiDAR_LD19` | **There is no STL-19P entry.** The driver accepts only LD06/LD19/STL27L; LD19 is the match ⚠️ untested. Defaults: topic `scan`, frame `base_laser`, `/dev/ttyUSB0`, 230400, `laser_scan_dir: True`, and a static TF at z 0.18 that must be replaced with the URDF `laser` frame |
| Alternatives | [Myzhar/ldrobot-lidar-ros2](https://github.com/Myzhar/ldrobot-lidar-ros2) (LD06/LD19), Waveshare `ugv_ws` (`LDLIDAR_MODEL=ld19`), [pschatzmann/ldrobot-lidar-stl](https://github.com/pschatzmann/ldrobot-lidar-stl) (Arduino; lists the D500) | |
| Bench test | LDROBOT `ld_desktop` (Windows), device "LDS19", through the kit's CP2102 adapter | [WW] |
| Odometry / SLAM | rf2o_laser_odometry + slam_toolbox on the server | No wheel encoders, so LiDAR odometry is the main motion estimate |

## Open questions

See [open-questions.md](../../ai-context/open-questions.md) #36–#38: the 0° direction and the protocol on real hardware,
the box contents and cable, and whether the floating PWM pin really gives 10 Hz.
