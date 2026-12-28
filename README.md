# WAVE ROVER

**A small robot that notices people, senses the room around it, and shows you how it feels.**

<p align="center">
  <img src="cad/docs/render_current_iso.png" alt="3D render of the rover from the front, with its orange sensor hood" width="640">
</p>

We start with an off-the-shelf metal rover, the [Waveshare WAVE ROVER](https://www.waveshare.com/wiki/WAVE_ROVER), and
add our own sensors, 3D-printed hood, software and personality.

## What it's for

- **Find and check on people.** Heat, radar and distance sensors help it notice when someone is there.
- **Be a roaming sensor.** It takes its readings to where they are needed, instead of being fixed to a wall.
- **Lend a hand.** The goal is to tow light loads on a small wheeled trailer.

You drive it from a Steam Deck, with live views of what the rover senses. More autonomy is the next step.

## A look inside

| Everything in its place | Screen and speaker |
|:---:|:---:|
| <img src="cad/docs/render_current_exploded_iso.png" alt="Exploded 3D render showing the hood, electronics, body, motors and wheels" width="400"> | <img src="cad/docs/render_current_iso_rear.png" alt="3D render of the rover from the rear, showing the status screen and speaker grille" width="400"> |

The hood keeps the electronics covered and holds the sensors, glowing eyes, status screen and speaker.

*Images are 3D renders of the current design.*

## How it thinks

A small onboard computer, the ESP32, runs one simple loop, **hundreds of times every second**:

```mermaid
flowchart LR
    A["👂 Listen<br/>for commands"] --> B["👀 Sense<br/>motion and surroundings"]
    B --> C["😊 React<br/>update its eyes"]
    C --> D["🛡️ Stay safe<br/>check link and battery"]
    D --> A
```

- **Responsive:** each job is kept short, so a new command never waits long.
- **Safe by default:** if commands stop arriving, the wheels stop within about three seconds. A separate backup check
  can cut the motors even if the main loop freezes.
- **Always improving:** updates arrive over Wi-Fi. If a new version doesn't start properly, the rover goes back to the
  last one that worked.

## A robot with personality

The rover's eyes are 18 colored lights, and its **emote engine** brings them to life with **22 expressions**. It
chooses the mood itself, based on what is happening:

| | | |
|:---:|:---:|:---:|
| ![Happy eyes](docs/images/emotes/happy.gif) | ![Love eyes](docs/images/emotes/love.gif) | ![Curious eyes](docs/images/emotes/curious.gif) |
| **Happy**<br/>out for a drive | **Love**<br/>someone just appeared | **Curious**<br/>something's nearby |
| ![Dizzy eyes](docs/images/emotes/dizzy.gif) | ![Alarmed eyes](docs/images/emotes/alarmed.gif) | ![Sleeping eyes](docs/images/emotes/asleep.gif) |
| **Dizzy**<br/>too much spinning | **Alarmed**<br/>hey, put me down! | **Asleep**<br/>left alone for a while |

Moods melt into one another, and the eyes blink, glance around and breathe at their own pace, so they feel alive rather
than like a looping animation. You can tell at a glance how the rover is doing, with no app or manual.

*Animations come from our simulator, which runs the same emote code as the rover.*

## At a glance

| | |
|---|---|
| **Base** | Metal body, four-wheel drive, about 19 × 17 cm |
| **Senses** | Distance, body heat, radar presence, light and color, motion |
| **Expression** | Animated eyes, speech, status screen |
| **Control** | Steam Deck or computer, over Wi-Fi |
| **Power** | Rechargeable battery pack |

## For developers

Start with [CLAUDE.md](CLAUDE.md) for the code map, then
[running the robot](docs/modes/local-mode.md), [firmware](firmware/README.md),
[main loop](docs/subsystems/firmware/diagnostics.md#the-main-loop),
[emote engine](docs/subsystems/payloads/jd-rgb-eyes.md#emote-engine-animated-emotes-2026-12-20),
[Steam Deck app](docs/guides/rover-deck.md), [ROS mode](docs/modes/ros-mode.md), [CAD](cad/README.md) and
[full specs](docs/ai-context/robot-spec.md). Clone with Git LFS installed (`git lfs install`).

## License

This is a non-commercial, educational project for learning robotics and agentic coding. It is not affiliated with or
endorsed by Waveshare or the other companies named here.

The project's own code, documentation and CAD are under the [MIT license](LICENSE), with two main exceptions:

- **The rover's firmware** (`firmware/wave_rover/`) is built on Waveshare's, so it is under
  [GPL-3.0](firmware/wave_rover/LICENSE).
- **Vendor files** (datasheets, schematics, product photos, vendor CAD and `reference/`) belong to their makers and are
  not licensed for reuse.

The full list is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
