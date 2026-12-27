# IMU vibration sensing: tyre-tread signature and floor/carpet detection

> **Status: concept, nothing tested on hardware.** ⚠️ The numbers taken from the datasheet and firmware source are
> cited. Every expected signature, threshold and feature below is a hypothesis to confirm by logging.

The question: the tyres have a tread texture. Can the IMU pick that up, and more generally, can vibration tell
carpet from hard floor? Short answers:

- **The chip can see it.** The stock firmware runs the QMI8658C at about 900 Hz with roughly 250 Hz of bandwidth.
- **The host can't, with stock firmware.** The host only gets about 20 Hz snapshots, so a 30–130 Hz tread or texture
  signal folds down (aliases) into noise.
- **Floor detection is still partly possible without reflashing.** Overall vibration *energy* survives aliased point
  sampling (see [§5](#5-why-20-hz-snapshots-lose-the-spectrum-but-keep-the-energy)). So does turning efficiency
  (gyro yaw rate against the commanded turn rate).
- **Spectral features need a firmware change:** tread lines, grout impacts, speed from tread frequency. The ESP32
  must drain the IMU's FIFO at full rate and compute features on the board, which fits the thin-robot rule.

Related: [sensors README](README.md#9-axis-imu-qmi8658c--ak09918c) ·
[current-sensing](../drivetrain/current-sensing.md) (motor load, the other main terrain signal) ·
[QMI8658C datasheet](../../../hardware/datasheets/QMI8658C_QST.pdf) ·
[architecture](../../project/architecture.md).

---

## 1. What the IMU hardware can do

QMI8658C, I²C 0x6B on the ESP32 bus ([chips.md](../../../hardware/chips.md)). The datasheet is Rev A, 2022.

| Item | Value | Source |
|---|---|---|
| Accel ranges | ±2 / ±4 / ±8 / ±16 g → 16384 / 8192 / 4096 / 2048 LSB/g | DS CTRL2; `QMI8658.cpp:243-266` |
| Gyro ranges | ±16 … ±2048 dps (8 steps) | DS CTRL3; `QMI8658reg.h` |
| Accel noise density | **150 µg/√Hz** (high-res modes); low-power modes 125–700 µg/√Hz | DS Table 9 |
| Gyro noise density | 15 mdps/√Hz. Noise rises sharply above 1 kHz ODR, so QST advises against it | DS Table 12, note 11 |
| ODR, accel only | 1000, 500, 250, 125, 62.5, 31.25 Hz (from the internal oscillator); 8000/4000/2000 codes exist | DS Table 9/10 |
| **ODR, accel + gyro (6DOF)** | All rates lock to the gyro's natural frequency. The "1000 Hz" code becomes **896.8 Hz**, "500" → **448.4**, "250" → **224.2**, "125" → **112.1**, "62.5" → **56.05**, "31.25" → **28.025**, "2000" → 1793.6 | DS Table 9 / 11 |
| Default bandwidth (LPF off) | **27.5 % of ODR**, so at 896.8 Hz it is **246.6 Hz**. There is always a built-in filter; "LPF off" only means the extra filter is off | DS Table 11 |
| Extra low-pass filter (CTRL5) | Accel and gyro separately: mode 00 = 2.66 %, 01 = 3.63 %, 10 = 5.39 %, 11 = 13.37 % of ODR. At 896.8 Hz: 23.9 / 32.6 / 48.3 / **119.9 Hz**. At 448.4 Hz: 11.9 / 16.3 / 24.2 / **60.0 Hz** | DS Table 11, CTRL5 |
| FIFO | **1536 bytes**: 16 / 32 / 64 / **128** samples (one sample = 6 bytes per sensor, 12 bytes for accel + gyro). Modes Bypass / FIFO (stops when full) / **Stream** (overwrites the oldest). Watermark in samples (FIFO_WTM_TH 0x13); count in FIFO_SMPL_CNT 0x15 + FIFO_STATUS[1:0]; burst-read FIFO_DATA 0x17 | DS §5.4, §8 |
| Motion engines | Any-motion, no-motion, significant-motion (slope over or under a threshold for N samples), tap, pedometer, wake-on-motion. Flags in STATUS1 (0x2F) | DS §9–12 |
| Interrupt pins | INT1/INT2 exist but **are not wired to the ESP32**, so FIFO watermark and motion events must be polled | [chips.md](../../../hardware/chips.md) |
| Timestamp | 24-bit sample counter at 0x30–0x32 | DS register map |

Noise floor for comparison: 150 µg/√Hz × √246.6 Hz ≈ **2.4 mg RMS** with the stock settings. At ±16 g one LSB is
0.49 mg, so **resolution is not the bottleneck**: the stock ±16 g range already resolves below the noise floor.

## 2. What the stock v0.9 firmware does with it

| Item | Stock behaviour | Source |
|---|---|---|
| Sensors | Accel + gyro both on (6DOF), so rates are gyro-locked | `QMI8658.cpp:380-386` (`config_reg(0)` from `begin()`, line 467) |
| Accel | Code `1000Hz` → **896.8 Hz**, **±16 g**, extra LPF **off** → bandwidth **≈ 246.6 Hz** | same, `config_acc(..., Qmi8658Lpf_Disable, ...)` |
| Gyro | Code `1000Hz` → 896.8 Hz, **±2048 dps**, LPF off | same |
| FIFO | `QMI8658_USE_FIFO` is `#define`d but only changes the CTRL7 write. **FIFO_CTRL is never written**, so the FIFO stays in Bypass (reset default) ⚠️ verify by reading 0x14 | `QMI8658reg.h:8`, `QMI8658.cpp:357` |
| Units | `QMI8658_UINT_MG_DPS` is defined, so accel is in **mg** and gyro in **dps**, minus the boot offsets (`autoOffsets()`, az referenced to 980 mg) | `QMI8658.cpp:5, 56-95, 495-515` (consistent with [open question 5](../../ai-context/open-questions.md); confirm on hardware) |
| Sampling | **One** latest-value read per `loop()` (`updateIMUData()`), as six separate 2-byte register reads plus the magnetometer. The loop also runs the web server, OLED and serial, so the rate is **unknown and uneven** ⚠️ | `WAVE_ROVER_V0.9.ino:236-265`, `IMU_ctrl.h:16` |
| I²C clock | `Wire.begin(S_SDA, S_SCL)` with no `setClock`, so the core default (100 kHz) ⚠️ | `WAVE_ROVER_V0.9.ino:102` |
| Fusion | Mahony with a hard-coded `halfT = 0.024` s (assumes ≈ 20.8 Hz calls) and Kp 4.5. Raw accel goes straight in, so vibration leaks into roll and pitch | `IMU.cpp:122-131` |
| To the host | `T:1002` only on request (`T:126`). The ROS driver polls at `imu_poll_hz` = 20. `T:1001` carries only r/p/y | [ros-mode](../../modes/ros-mode.md), [json-command-set](../communication/json-command-set.md) |

So the chip measures up to ~250 Hz, but the host sees a ~20 Hz, unevenly timed, point-sampled snapshot of it.

> Don't try to bypass this by reading the QMI8658 from the host: its header pins 3/5 are wired onto this same ESP32 bus,
> and using it is forbidden (see `CLAUDE.md`). Vibration capture has to happen in the ESP32 firmware.

## 3. Where the vibration comes from

The wheel is Ø 80 mm, so one turn covers π × 0.080 = **0.2513 m**.

| Source | Frequency | Notes |
|---|---|---|
| Wheel turn (tyre runout, out-of-round, hub wobble) | f_wheel = v / 0.2513 → **3.98 Hz per m/s** | Shows up even on glass-smooth floors |
| **Tread blocks** | f_tread = **N × f_wheel**, where N = blocks around the circumference (**unknown**, [open question 19](../../ai-context/open-questions.md)) | Strong on hard floors; **expected to be damped by carpet pile** ⚠️ |
| Motor shaft / gear mesh | ratio × f_wheel, and multiples of the tooth count | The stock gear ratio isn't published ([open question 1](../../ai-context/open-questions.md)); probably well above the tread band |
| Floor joints (tile grout, board seams, door thresholds) | v / joint spacing; **each joint gives a front-axle hit, then a rear-axle hit 0.097 / v seconds later** | The front-to-rear pair is a speed measurement (see [§7.4](#74-ground-speed-from-front-rear-impact-pairs)) |
| Floor texture (carpet pile, concrete grit, asphalt) | Broadband; the level depends on the surface and on speed | The main carpet signal |
| Motor PWM | 100 kHz (LEDC ch 5) | Far above any IMU bandwidth; irrelevant |
| Chassis / plate resonances | Unknown; depend on payload mass and mounting | Excited by all of the above. **Retrain when the payload changes** |

Worked tread frequencies, using **illustrative** block counts (count the real N on the tyre):

| v (m/s) | f_wheel (Hz) | f_tread, N = 24 | N = 32 | N = 40 |
|---|---|---|---|---|
| 0.10 | 0.40 | 9.5 | 12.7 | 15.9 |
| 0.30 | 1.19 | 28.6 | 38.2 | 47.7 |
| 0.50 | 1.99 | 47.7 | 63.7 | 79.6 |
| 0.85 (≈ top) | 3.38 | 81.2 | 108 | 135 |

All of these sit **inside the stock ~247 Hz bandwidth** and below the 448 Hz Nyquist limit of 896.8 Hz sampling.
They are all **far above** the 10 Hz Nyquist limit of 20 Hz host polling.

In a turn, the left and right sides run at different speeds, so straight-line driving shows one tread line and
turning shows two (f_L and f_R). There is no way to separate front and rear wheels on the same side; they share a
motor channel and run at nominally equal speed.

## 4. Can the tread itself be detected?

**Probably yes on hard floors with full-rate data. Don't count on it on carpet.** ⚠️

- **For:** a rubber block hitting a hard floor gives a periodic impulse train, which shows up as a clean spectral
  line at f_tread plus harmonics. Its frequency moves in exact proportion to wheel speed, which makes it easy to
  pick out from fixed chassis resonances.
- **Against:** the tyres are **soft and hollow**, so they absorb much of the impact before it reaches the
  chassis. The IMU sits on the driver board, several mechanical joints away from the contact patch. Motor and
  gear noise may be stronger.
- **On carpet** the pile should smear the impacts, and the tread line should weaken or vanish. That makes
  **tread-line prominence a carpet feature in its own right** (strong line = hard floor, no line = soft floor).
- **Payoff:** with N known, the tread frequency gives **wheel speed** (v = f_tread × 0.2513 / N), a stand-in for
  the encoders this robot lacks. It measures *wheel* speed, not ground speed, so it can't see slip.

## 5. Why 20 Hz snapshots lose the spectrum but keep the energy

- **Spectrum is lost.** At ~20 Hz with no anti-alias filter, a 60 Hz line folds to |60 − 3×20| = 0 Hz, a 47 Hz
  line to 7 Hz, and so on. Because the stock loop timing is uneven, those folded lines smear into broadband noise.
  No frequency feature can be recovered.
- **Energy survives.** For a steady vibration, the variance of point samples taken at *any* rate (as long as
  they aren't locked to the vibration's period) estimates the signal's **total** variance. Aliasing moves power
  around in frequency; it doesn't remove it. So **the RMS of `az` (and `gx`/`gy`) over a window of 20 Hz
  snapshots still measures how rough the ride is.** Uneven sample timing actually helps here, because it prevents
  phase-locking.
- **So don't add a low-pass filter in stock-sampling mode.** An LPF would remove exactly the energy the RMS
  measures. The stock "LPF off, ~247 Hz bandwidth" setting is the right one for this approach.
- **Cost:** you need more samples for a stable estimate (a 2–3 s window at 20 Hz is about 50 samples), and you
  get one number per axis, not a spectrum.

## 6. Tier 0: stock firmware, host-side features (no reflashing)

All of this runs on data the Zero already forwards. Classification runs on the **server** (thin robot).

| Feature | How | Expected on carpet ⚠️ | Notes |
|---|---|---|---|
| **Vertical vibration RMS** | std(`az`) over 2–3 s of `T:126` at 20–50 Hz, straight driving only | **Lower** than tile/concrete at the same command (the pile damps it); higher than polished wood is possible | Normalise by speed bin (below). Subtract the at-rest RMS (motors off) |
| **Roll/pitch-rate vibration RMS** | std(`gx`), std(`gy`) | Lower on carpet; higher on gravel/grass | Gyro is less affected by gravity and tilt than accel |
| **Turn efficiency** | achieved yaw rate `gz` ÷ commanded ω, in steady spins | **Lower** (skid-steer scrubbing resistance rises a lot on pile); bigger spin deadband | Probably the **strongest stock-firmware carpet cue**. Owners already report a larger deadband on carpet ([community review](../../references/community-field-review.md)). Gyro bias must be calibrated first |
| **Turn judder** | std(`gz`) around its mean while spinning | **Higher** (stick-slip of the tyres scrubbing on pile) | Hypothesis; may depend on pile height |
| **Start-up response** | `ax` peak and rise after a step in `T:1` | Lower acceleration (more rolling resistance) | Needs logging faster than 20 Hz to be clean; noisy at stock rates |
| **Pitch at speed** | mean pitch while driving vs at rest | Small nose-up change from rolling resistance? | Weak; included for completeness |

The host can poll `T:126` faster than 20 Hz. A `T:1002` frame is about 180 characters, so 115200 baud tops out
around **60 frames/s**, and the loop's uneven timing still applies. More samples per window just steady the RMS
estimate.

**Speed normalisation (needed for every feature).** There are no encoders, so bin by **commanded duty** (`T:1`
L/R) × **pack voltage** (`T:1001.v`): the same PWM gives less speed on a sagging battery. Compare features only
within the same bin. Better still, use a fixed **probe manoeuvre** (for example 1 s straight at 0.25, then 1 s
spinning at 0.3) whenever floor type is wanted.

## 7. Tier 1: firmware change for full-rate capture

### 7.1 Data path (thin-robot compatible)

```text
QMI8658 FIFO (Stream, 128 samples)
   │  burst read on a watermark poll, I²C at 400 kHz
   ▼
ESP32: dedicated FreeRTOS task, not loop()
   ├─► decimated, averaged accel/gyro ──► Mahony (with real dt) ──► T:1001 / T:1002 as now
   └─► windowed FFT / band energies ──► small feature frame (proposed T:1006, 2–5 Hz) ──► Zero ──► server
                                     └► optional raw burst to RAM, dumped on request (proposed T:151) for training
```

- **Why a task:** at 896.8 Hz in 6DOF, a 128-sample FIFO fills in **143 ms** (accel-only at 1000 Hz: 128 ms). The
  stock `loop()` runs the web server and OLED and has no timing guarantee. A pinned task with a ~50 ms poll (drain
  at a watermark of 64) is safe.
- **I²C budget:** 6DOF at 896.8 Hz is 10.8 kB/s of FIFO data, about the whole of a 100 kHz bus. **Set
  `Wire.setClock(400000)`** first. Check that every device on the bus (INA219, AK09918, SSD1306, and the Pi's
  pull-ups on the shared bus) works at 400 kHz ⚠️. Otherwise use 448.4 Hz (5.4 kB/s).
- **Serial budget:** raw 6DOF at full rate is about 10.8 kB/s binary, roughly equal to 115200 baud and impossible
  as JSON. So send **features continuously** and **raw data only in bursts** (capture 2 s ≈ 21.5 kB to RAM, then
  send it slowly, base64-encoded).
- **Command numbers:** `T:150` / `T:151` / `T:1006` are **proposals**. They're unused in v0.9 (`json_cmd.h`) but
  not reserved anywhere. Check upstream before adopting them.

### 7.2 Fixing the fusion at the same time

Feed Mahony the **mean of the FIFO samples since the last update** (a free anti-alias filter) and the **measured
dt** from the sample count or the 0x30 timestamp instead of `halfT = 0.024`. That stops vibration leaking into roll
and pitch, which is a side benefit of this work. (The integral-term and magnetometer defects in the
[sensors README](README.md#9-axis-imu-qmi8658c--ak09918c) still need their own fixes.)

### 7.3 Spectral features (per window, per axis; az first)

| Feature | Definition | Floor meaning ⚠️ |
|---|---|---|
| Band energies | RMS in 2–10, 10–40, 40–120, 120–250 Hz | Carpet: low across the board, especially high bands. Concrete/asphalt: high in high bands. Gravel/grass: high in low bands |
| Spectral centroid | Σ f·P(f) / Σ P(f) | Lower on carpet (high frequencies are damped) |
| Spectral flatness | geometric mean ÷ arithmetic mean of P(f) | Broadband texture (concrete, carpet) vs peaky (motor tones on smooth floor) |
| **Tread-line prominence** | Peak power within ±5 % of the expected f_tread (from commanded speed, or a search) ÷ local median | High on hard floors, low on carpet. **Also gives wheel speed** |
| Wheel-order lines | Power at 1×, 2× f_wheel | Runout; present everywhere; useful to lock onto speed |
| Crest factor / kurtosis | peak ÷ RMS; 4th moment | **Impulsive** surfaces (tile grout, seams, thresholds) → high. Carpet → low |
| Impact rate | Count of \|az\| spikes above k × RMS per metre | Tile/boards: regular. Carpet: almost none |
| Gyro equivalents | Same on gx, gy (and gz while turning) | Rocking vs bouncing |

### 7.4 Ground speed from front-rear impact pairs

Each discrete bump (grout line, seam, rug edge) is hit first by the front axle, then by the rear axle
**wheelbase / v** later (wheelbase 0.097 m, [dimensions](../../../geometry/dimensions.md)). Cross-correlating the
impulse train with itself shows a peak at Δt = 0.097 / v, which gives **ground speed** without knowing the joint
spacing. Compared with tread-derived **wheel speed**, the difference is **slip**. This only works on floors with
joints and needs millisecond-resolution data (full-rate FIFO). It's speculative ⚠️ and probably blurred by the
soft tyres.

## 8. IMU settings for carpet / floor detection (every option)

Registers are QMI8658C CTRL2 (accel), CTRL3 (gyro), CTRL5 (LPF), FIFO_CTRL / FIFO_WTM_TH. Values come from the
datasheet. **Every row except A is untested** ⚠️.

| Profile | Use | Sensors | ODR (code → actual) | Accel range | Accel LPF → bandwidth | Gyro | FIFO | Host / ESP32 work |
|---|---|---|---|---|---|---|---|---|
| **A. Stock** | Baseline; Tier 0 RMS features | 6DOF | 1000 → **896.8 Hz** | ±16 g | off → **246.6 Hz** | ±2048 dps, LPF off | Bypass | One read per loop; host polls `T:126` 20–60 Hz; RMS on the server. **Keep the LPF off** ([§5](#5-why-20-hz-snapshots-lose-the-spectrum-but-keep-the-energy)) |
| **B. Raw capture (training data)** | Find real tread/texture frequencies; label floors | 6DOF | 1000 → 896.8 Hz | **±4 g** (headroom for thresholds; 0.12 mg LSB) | off → 246.6 Hz (widest view) | ±512 dps | **Stream, 128**, WTM 64 | 2 s bursts to RAM, dump on request. I²C 400 kHz |
| **C. Continuous classifier** (recommended default after B) | Live floor type at 2–5 Hz | 6DOF | **500 → 448.4 Hz** | ±4 g | **default → 123.3 Hz** (27.5 %, already anti-aliased for 224 Hz Nyquist), or **mode 11 → 60.0 Hz** if motor tones above 60 Hz get in the way | ±512 dps, LPF mode 11 → 60 Hz | Stream, 128, WTM 64 (drain ≤ 140 ms) | 256-point FFT (0.57 s, Hann, 50 % overlap) → band energies, centroid, flatness, crest → `T:1006`. Half the I²C load of B; fine at 100 kHz in a pinch |
| **D. Tread line / wheel speed** | Speed from f_tread (needs N) | 6DOF (or accel-only at 1000 Hz for less I²C) | 1000 → 896.8 Hz | ±4 g | off, or mode 11 → 119.9 Hz if N × f_wheel max < ~110 Hz | ±512 dps | Stream, 128 | 1024-point FFT (1.14 s → **0.88 Hz** bins ≈ 2 % of a 40 Hz line) or a zoom/Goertzel search near the expected line |
| **E. Impacts / front-rear pairs** | Grout, seams, thresholds; ground speed ([§7.4](#74-ground-speed-from-front-rear-impact-pairs)) | 6DOF | 1000 → 896.8 Hz (1.1 ms resolution) | **±8 g** (impacts can be sharp) | off (an LPF smears impulses) | ±512 dps | Stream, 128 | Spike detection + autocorrelation at lags 0.097 / v_max … 0.097 / v_min (114 ms … ~1 s) |
| **F. Low-power "rough ride" flag** | Cheap boolean, no FFT | 6DOF | any | any | default | n/a | Bypass | QMI8658 **any-motion engine** with a slope threshold, polled via STATUS1 (no INT wired). Coarse: flags bumps, not carpet. Lowest value; listed for completeness |
| **G. Parked baseline** | Noise floor and resonance survey | 6DOF | 896.8 Hz | ±2 g (finest LSB, 0.06 mg) | off | ±16–64 dps | Stream | Motors off, then each motor alone on stands: maps motor and gear lines so they can be masked out of B–E |

Rules that apply to every profile:

- **Keep 6DOF** so the gyro feeds the fusion. With both sensors on, they must share one ODR (DS §8.2), and the
  rates are the gyro-locked values (896.8 / 448.4 / 224.2 …), not the round numbers in the enum names.
- **Anti-aliasing:** whenever you decimate on the ESP32, either keep the chip bandwidth below the new Nyquist
  limit or average blocks of FIFO samples before decimating. The exception is profile A on the host
  ([§5](#5-why-20-hz-snapshots-lose-the-spectrum-but-keep-the-energy)).
- **Range trade-off:** ±16 g → ±4 g gains nothing in noise (the floor is ~2.4 mg either way). Change range only
  for finer impact shape, and keep headroom for curbs and door thresholds.
- **Gyro above 1 kHz ODR** is noisy (DS note 11). There's no reason to go there.
- **Measure, don't assume:** after changing a register, read it back (CTRL2/3/5, FIFO_CTRL), and log the 0x30
  timestamp to get the real sample rate.

## 9. Floor classes and expected signatures

All hypotheses ⚠️, to be replaced with measured values from profile B logs.

| Floor | Vibration RMS | Spectrum | Tread line | Impacts | Turn efficiency |
|---|---|---|---|---|---|
| Polished wood / laminate / vinyl | Low | Motor and wheel-order lines dominate | **Clear** | Board seams (regular if the boards run crosswise) | High |
| Ceramic tile | Medium | Lines + grout impulses | Clear | **Regular grout hits** (front/rear pairs) | High |
| Low-pile / commercial carpet | Low–medium | Broadband, damped high end, low centroid | Weak | None | **Lower**; larger spin deadband |
| High-pile / shag rug | Low | Very damped | Gone | None | **Much lower**; may stall (N20 torque limits, [community review](../../references/community-field-review.md)) |
| Rug edge / transition | A short spike, then a level change | n/a | Changes | One big front/rear pair | Changes |
| Concrete / asphalt (outdoor) | **High** | Broadband, high centroid | Buried | Cracks | High |
| Grass / gravel | High, low-frequency | Broadband low end, rocking on gx/gy | Gone | Random | Variable |

## 10. Classifier and where it runs

- **Feature extraction:** on the ESP32 (Tier 1) or the server (Tier 0). The Zero only forwards. That fits the
  "thin robot, heavy server" rule ([architecture](../../project/architecture.md)).
- **Labels:** drive the probe manoeuvre on each floor in the house, several battery levels, with and without
  payload. Store `T:1006` frames (or raw bursts) with the label.
- **Model:** start with per-speed-bin thresholds on 2–3 features (RMS, centroid, turn efficiency). Then try a small
  decision tree or logistic regression on the server. Re-check whenever payload, motor shrouds
  ([motor-shroud](../drivetrain/motor-shroud.md)) or tyres change, because they shift the resonances and damping.
- **Smoothing:** require the same class over 2–3 windows; rug edges cause single-window flips.

## 11. Fusing with other sensors

| Sensor | Adds | Doc |
|---|---|---|
| Per-motor INA219 (planned) | Load current rises on carpet and in scrubbing turns. Independent of the vibration path, so **the best partner** | [current-sensing](../drivetrain/current-sensing.md) |
| AS7341 pointed down, LEDs on | Floor colour/reflectance spectrum (carpet vs wood vs tile look different) | [sensors README](README.md#as7341-11-channel-spectral-sensor-owned) |
| LiDAR scan matching (server) | Real yaw rate and ground speed, so true slip, and a check on the IMU turn efficiency | [ros-mode](../../modes/ros-mode.md) |
| HUSKYLENS 2 / camera (server) | Visual floor classification for labelling training data | [huskylens2](huskylens2.md) |

## 12. What a floor label is good for

- **Per-floor kinematics parameters:** deadband, `max_wheel_speed`, and the **effective skid-steer track width**
  all change with floor friction ([open questions 2–3](../../ai-context/open-questions.md)). Switch parameter sets
  by floor class.
- **Nav2:** a costmap layer that marks rugs as higher cost, and speed limits on rough or soft floors.
- **Health:** a rising vibration level on a known floor points to gearbox wear or a damaged tyre.

## 13. Experiment plan

1. **Count N**, the tread blocks around one tyre ([open question 19](../../ai-context/open-questions.md)).
2. **No-code check:** tape a phone flat to the deck and record acceleration with a sensor-logging app (phyphox or
   similar, ~200–500 Hz). Drive straight at `T:1` 0.15 / 0.25 / 0.4 on wood, tile and carpet. Look at the
   spectrogram for a line that moves with speed at about N × f_wheel. This tells you whether the tread is visible
   before any firmware work.
3. **Tier 0:** log `T:126` at ~50 Hz plus commanded L/R and `T:1001.v` on the same floors. Compute std(`az`),
   std(`gx`/`gy`) and turn efficiency per speed bin. Check whether carpet separates.
4. **Profile G** (parked, motors on stands) to map the motor and gear lines.
5. **Tier 1 profile B** firmware: raw bursts per floor, then pick bands and features, then move to profile C.
6. Write the measured values into this doc and [robot-spec.md](../../ai-context/robot-spec.md), and close the open
   questions.
