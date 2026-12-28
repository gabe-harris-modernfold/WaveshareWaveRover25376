# Project goals (owner's stated use)

Stated by the owner on 2026-12-16. Numbers marked ⚠️ are estimates, not measurements.

## What the rover is for

1. **Locate a user and monitor them.**
2. **Act as a sensor node in a larger system.** The robot senses and forwards; the server does the thinking
   ([architecture](architecture.md)).
3. **Haul things:**
   - pull a battery pack,
   - pull a new sensor rig (move a sensing payload to a new place),
   - grab trash and move it to an area.

4. **Some autonomy:** roam and collect (trash), and decide on "emotes" (expressive behaviour; meaning and hardware TBD, see open items).

## Constraints chosen by the owner

- **Keep this chassis.** The aim is to work within the stock WAVE ROVER and document it deeply, not to replace it.
- **Publish publicly.** The goal is to give the community deep, verified information about this chassis. The repo's
  differentiator is the **measured-facts dataset** ([contribution plan](../plans/open-source-contribution-plan.md)), so
  measuring open questions matters as much as building features.
- **Mostly indoor, low speed (owner, 2026-12-18).** The rover works mainly indoors on laminate and low-pile carpet, and
  slow driving is preferred over top speed. The **patio is still a goal**, so the rover must still cross the sliding-door
  track. Wheel and gearing choices should trade speed for tyre force and easy turning (for example smaller wheels on the
  stock 12 mm RC hex, or slower N20 gearing), **as long as they still cross the door track**.

## Publishing implications (to resolve before going public)

The repo went public on 2026-12-28. The rows not marked done are still open.

| Issue | Today | Needed |
|---|---|---|
| Vendor firmware is GPL-3.0 | `firmware/wave_rover/` is a GPL-derived copy inside this repo | **Done 2026-12-28:** that folder has its own GPL-3.0 `LICENSE`; the rest of the project's own work is MIT |
| Waveshare images, schematics, CAD, datasheets | [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) says they are not licensed for reuse. The repo holds about 15 MB of images and 72 MB of datasheets, tracked partly in LFS | Remove them from the public tree, or replace with links, your own photos and your own measurements. `tools/fetch_vendor_assets.ps1` can fetch them locally |
| No `CONTRIBUTING.md` or CI | `LICENSE` (MIT) added 2026-12-28 | Add them (plan item: ruff, pytest) |
| Vendor Wi-Fi credentials | In `reference/vendor-code/.../data/wifiConfig.json` | Remove or blank before publishing |
| Personal details | Not audited | Check docs, git history and photos for names, addresses, serial numbers |
| Monitoring people | The use case involves a person | State the consent and privacy design in the docs |

## What follows from the goals

| Goal | Fits / needs |
|---|---|
| Locate and monitor a user | **Owner's choice (2026-12-16): DFRobot human-sensing sensors** (the C4001 mmWave radars are the ones documented here ⚠️ confirm). They report presence, range and speed but no bearing, so following a person also needs a bearing source such as the AMG8833 thermal array or HUSKYLENS 2 ([open question 31](../ai-context/open-questions.md)). Person-detection sensors already owned: HUSKYLENS 2 (person/face), AMG8833 thermal, C4001 mmWave radar, camera, LiDAR. Fits the thin-robot / server split. **Monitoring a person needs their knowledge and consent; decide what is recorded and where it is stored before the camera is used** |
| Sensor node | The ESP32 only reports IMU and battery over JSON; the project firmware also reads the P1 add-on sensors; the HUSKYLENS 2 is to be read by the Orange Pi Zero 2W on its own I²C bus, which forwards everything ([sensors](../subsystems/sensors/README.md)) |
| Pulling loads | Limited by the motors and traction: about **0.7 kgf (7 N) peak**, **0.09–0.3 kgf sustained** ⚠️ ([robot-spec](../ai-context/robot-spec.md#drivetrain)). See the table below |
| Grabbing trash | **Owner's choice (2026-12-16): a simple printed hook** that the rover uses to drag items. The pull limits above apply, so only light items. Hook shape, target items and how the rover lines up with a handle or loop are open ([open question 32](../ai-context/open-questions.md)); lining up without a gripper or good vision is the hard part ⚠️. The RoArm-M2-S arm (`T:101`–`T:144`) stays an alternative. The `cad/` tooling can model the hook |

## Pulling budget (estimate ⚠️)

Pull needed = resistance × weight. Resistance coefficients are typical values, not measured on this rover.

| Load | Resistance | Pull budget 0.1 kgf (sustained, conservative) | Pull budget 0.3 kgf (assumed upper sustained) |
|---|---|---|---|
| Wheeled cart, hard floor | about 0.03 | about 3 kg | about 10 kg |
| Wheeled cart, carpet | about 0.08 | about 1 kg | about 4 kg |
| Dragged object, friction 0.3–0.6 | 0.3–0.6 | about 0.2–0.3 kg | about 0.5–1 kg |

So a **wheeled** trailer for the battery pack or sensor rig is realistic. **Dragging** trash is not, beyond very light items.
Pushing trash is limited the same way as dragging. Hitch height and skid-steer turning (trailer scrub) will cut these figures ⚠️.

## Emotes (owner confirmed 2026-12-16)

"Emotes" means the rover expressing its state through a face, light, motion and sound. Channels available:

| Channel | What exists | Limits |
|---|---|---|
| OLED | External 0.91" SSD1306, 128 × 32, I²C 0x3C. Stock firmware only shows text: `T:3` sets lines 0–3, `T:-3` restores the status screen | Small. A drawn eyes-only face needs a firmware change |
| LEDs | `T:132` sets PWM on IO4 and IO5 (single-colour outputs, 200 Hz, 12 V switching on boards that have them) | Not RGB. Brightness patterns only |
| Motion | Wiggle, spin, nod by accelerating and braking, using `T:1` | Open-loop, no encoders. Must obey the safety layer, especially near people |
| K10 screen, speaker, LEDs (owned, not mounted) | 2.8" LCD, 2 W speaker, 3 × WS2812 RGB, face detection, microphones ([K10](../subsystems/payloads/unihiker-k10.md)) | Needs 5 V, a mount, and adds weight to the load. Role is already listed as an option: "robot face / HMI" |
| JD RGB Eyes (owned, wired 2026-12-19) | Two 3 × 3 RGB matrices, 18 LEDs, 8 g, 3.3 V I²C ([JD RGB Eyes](../subsystems/payloads/jd-rgb-eyes.md)) | On the ESP32 bus at 0x50 via the P1 header (owner, 2026-12-19), which avoids the HUSKYLENS 2 clash on the Zero's add-on bus. Needs a firmware change. Coloured pixels only, no sound |

**First version built and flashed (2026-12-20; commands checked on the unit, and the owner says the eyes look good):** the ESP32 firmware has an emote engine for the JD eyes with
20 animated emotes and an auto emote that works with no link, from the wheels, IMU, battery and heartbeat (two more
that day, also flashed: flashing red crosses while it is picked up, and a golden "sparkle" attention moment that is the
only thing that lights the spectral board's LEDs by itself); a server or
the Deck can set an emote or switch auto off with `T:154`
([emote engine](../subsystems/payloads/jd-rgb-eyes.md#emote-engine-animated-emotes-2026-12-20)).

Design idea (not decided): the **server decides the emotional state** from what the rover is doing; the **robot renders it
locally** (a small state code, so idle animations still run if Wi-Fi drops). States worth expressing: roaming, found the
user, found trash, carrying, blocked (door track), low battery, link lost.

## Floors and obstacles (owner, 2026-12-16)

Hardwood, vinyl, some area rugs, and a **sliding-door track** to cross to get onto the patio.

**Update (owner, 2026-12-18):** the floors are **laminate and low-pile carpet**, and the rover is for indoor use at low
speed. The patio and the door track **are still goals** (owner, 2026-12-18).

| Surface / obstacle | Effect on the rover ⚠️ (estimates, not measured) |
|---|---|
| Hardwood, vinyl | Low rolling resistance, so good for trailers. Rubber grip is lower than on carpet and falls further if the floor is dusty or wet, so the traction limit (about 0.7–0.86 kgf) may be optimistic |
| Area rugs | High rolling resistance (it cuts the trailer budget to the carpet row above). Rug edges and fringe can catch wheels. Skid-steer scrub is worse. A rug can also shift under the wheels. IMU vibration may detect rugs ([imu-vibration-sensing](../subsystems/sensors/imu-vibration-sensing.md)) |
| Sliding-door track | The big risk. See below |
| Patio | Grit, damp and weather. The chassis and board are not sealed. **⚠️ Wi-Fi range from inside the house is UNKNOWN** (see the callout below). Surface not yet described |

> **⚠️ UNKNOWN: Wi-Fi range.** Nobody has measured the 2.4 GHz link between the rover and the server from inside the
> house, or out on the patio through the sliding door. The Orange Pi Zero 2W has dual-band Wi-Fi and an external antenna
> (position not chosen), and the server does the thinking, so a weak link stops the rover (the watchdog halts it). Measure signal and
> dropouts along the planned route before relying on autonomy ([open question 24](../ai-context/open-questions.md)).

**Crossing a door track.** The vendor claims a 40 mm step, but only "lightly loaded", and that number is unsupported. A simple
statics estimate for an 80 mm wheel (radius 40 mm), taking about 0.43 kgf on the front axle for the 860 g rover:

| Step height | Horizontal force needed at the front axle | Verdict at 860 g |
|---|---|---|
| 10 mm | about 0.4 kgf | should cross |
| 15 mm | about 0.5 kgf | marginal |
| 20 mm | about 0.75 kgf | at or above the whole drivetrain's 0.7 kgf stall thrust, so likely not |
| 30 mm | about 1.7 kgf | no |

Rounded rails are easier than sharp edges. The 33.7 mm ground clearance is enough to clear most rails underneath.
A trailer is harder: its small wheels hit the same step while the rover pulls. Plan on **a printed threshold ramp**, large trailer
wheels (diameter at least 4 × the step), or a trailer that is carried across. Crossing back inward is easier (the same step
from the other side, mostly gravity-assisted). Measure the track before choosing.

## Open items

- Sliding-door track: height, width, profile (sharp or rounded), and whether the door opens by itself. Who opens the door for the rover?
- Patio surface and whether the rover goes out in wet weather.
- Area rugs: pile height, fringe, and whether they are loose or taped.

- Emotes: which channels to use (see below) and the first set of states to express.
- Mass, voltage and connector of the battery pack. Is it a spare for the rover or a charger/base for the system?
- Mass of the sensor rig and whether it is on wheels.
- Trash: what kind and weight (it has to be hookable). The pickup method is a printed hook; its design is open.
- **Emergency stop:** there is no power switch or e-stop on the rover ([open question 25](../ai-context/open-questions.md)).
- Floors: answered 2026-12-18: mainly indoor on laminate and low-pile carpet; the patio and the door track are still goals.
- Measure real drawbar pull ([open question 22](../ai-context/open-questions.md)).
- Consent and data handling for monitoring people.
