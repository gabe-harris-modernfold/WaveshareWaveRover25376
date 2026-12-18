"""Gamepad teleop (built for the Steam Deck; any SDL gamepad works).

  python local/teleop_gamepad.py --probe                  # list pads and print raw axes/buttons
  python local/teleop_gamepad.py --http 192.168.1.50      # drive over WiFi
  python local/teleop_gamepad.py --serial /dev/ttyUSB0    # drive over USB-C

Controls (Xbox layout):
  hold RB        deadman: the rover only moves while RB is held
  left stick Y   forward / back
  right stick X  turn (right stick right = turn right)
  RT             speed: 35 % at rest, 100 % fully pressed
  X              toggle the IO4/IO5 lights
  Y              show "Deck connected" on the OLED
  Start          stop and quit

Safety: releasing RB, losing the pad or pressing Start sends a stop. The firmware heartbeat is shortened
(--failsafe-ms) so the motors also stop if WiFi or this script dies. Speed is open loop (no encoders).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# A gamepad is read from a background process; the "dummy" video driver means no window is needed.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")

from gamepad_map import LAYOUTS, deadzone, layout_from_sdl, sticks_to_twist, trigger01  # noqa: E402,F401


def probe() -> None:
    import pygame
    pygame.init()
    pygame.joystick.init()
    n = pygame.joystick.get_count()
    print(f"{n} controller(s) found")
    if n == 0:
        print("None. On a Steam Deck in Desktop Mode, Steam grabs the controls as keyboard/mouse unless the app is\n"
              "launched as a non-Steam game with a gamepad layout. See docs/guides/steam-deck-teleop.md.")
        return
    pads = [pygame.joystick.Joystick(i) for i in range(n)]
    for p in pads:
        print(f"  {p.get_instance_id()}: {p.get_name()}  axes={p.get_numaxes()} buttons={p.get_numbuttons()} hats={p.get_numhats()}")
    print("Move sticks and press buttons. Ctrl+C to quit.")
    try:
        while True:
            pygame.event.pump()
            for p in pads:
                axes = " ".join(f"{p.get_axis(i):+.2f}" for i in range(p.get_numaxes()))
                btns = "".join(str(p.get_button(i)) for i in range(p.get_numbuttons()))
                print(f"\r{p.get_name()[:20]:20} axes[{axes}] buttons[{btns}]", end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        print()


def main() -> None:
    if "--probe" in sys.argv:
        probe()
        return

    from _common import add_transport_args, make_transport
    from wave_rover import Rover
    from wave_rover import commands as c

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_transport_args(p)
    p.add_argument("--layout", choices=sorted(LAYOUTS), default="linux",
                   help="fallback numbering, used only when SDL has no mapping for the pad")
    p.add_argument("--linear", type=float, default=0.3, help="max m/s at full stick and full trigger")
    p.add_argument("--angular", type=float, default=1.5, help="max rad/s")
    p.add_argument("--failsafe-ms", type=int, default=1000, help="firmware heartbeat, 200..3000")
    p.add_argument("--pad", type=int, default=0, help="controller index")
    args = p.parse_args()

    import pygame
    pygame.init()
    pygame.joystick.init()
    m = LAYOUTS[args.layout]

    def open_pad():
        nonlocal m
        if pygame.joystick.get_count() > args.pad:
            pad = pygame.joystick.Joystick(args.pad)
            sdl = None
            try:  # SDL's controller database names the inputs (the Steam Deck's own numbering differs from xpad)
                from pygame._sdl2 import controller
                controller.init()
                if controller.is_controller(args.pad):
                    sdl = layout_from_sdl(controller.Controller(args.pad).get_mapping())
            except Exception:  # noqa: BLE001
                pass
            m = sdl or LAYOUTS[args.layout]
            print(f"Controller: {pad.get_name()} ({'SDL mapping' if sdl else args.layout + ' table'})")
            return pad
        return None

    pad = open_pad()
    if pad is None:
        print("No controller found. Run with --probe. Waiting for one to connect...")

    last_err = 0.0
    with Rover(make_transport(args)) as rover:
        try:
            rover.send(c.heartbeat(args.failsafe_ms))
        except Exception as e:  # noqa: BLE001
            print(f"Could not set the firmware heartbeat ({e}). Check the connection.")
        sent = (None, None)
        lights = False
        while True:
            tick = time.monotonic()
            quit_now = False
            for e in pygame.event.get():
                if e.type == pygame.JOYDEVICEREMOVED:
                    print("Controller lost: stopping.")
                    pad = None
                elif e.type == pygame.JOYDEVICEADDED and pad is None:
                    pad = open_pad()
                elif e.type == pygame.JOYBUTTONDOWN and pad is not None:
                    try:
                        if e.button == m["start"]:
                            quit_now = True
                        elif e.button == m["x"]:
                            lights = not lights
                            rover.send(c.io_pwm(255 if lights else 0, 255 if lights else 0))
                        elif e.button == m["y"]:
                            rover.send(c.oled_text(0, "Deck connected"))
                    except Exception as ex:  # noqa: BLE001
                        print(f"Send failed: {ex}")
            if quit_now:
                break

            v = w = 0.0
            if pad is not None and pad.get_button(m["rb"]):
                v, w = sticks_to_twist(pad.get_axis(m["ly"]), pad.get_axis(m["rx"]),
                                       trigger01(pad.get_axis(m["rt"])), args.linear, args.angular)
            cmd = (round(v, 2), round(w, 2))
            if cmd != sent:
                try:
                    rover.drive(*cmd)
                    sent = cmd
                except Exception as ex:  # noqa: BLE001
                    if time.monotonic() - last_err > 1.0:
                        print(f"Send failed: {ex}")
                        last_err = time.monotonic()
            time.sleep(max(0.0, 0.05 - (time.monotonic() - tick)))
    print("Stopped.")


if __name__ == "__main__":
    main()
