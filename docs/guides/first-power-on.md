# First power-on checklist

Use this the first time the rover is powered on, and again after any rewiring. Work top to bottom and tick each box.
Sources: [UPS schematic transcription](../../hardware/schematics/UPS_Module_3S.md), [power](../subsystems/power/README.md),
[JSON command set](../subsystems/communication/json-command-set.md), [known issues](../known-issues.md),
[firmware tools](../../firmware/README.md).

**Legend:** ✅ confirmed · ⚠️ inferred or unverified, check on your unit.

## 0. Unbox and inspect (power off)

- [ ] All parts are in the box: chassis, 4 wheels, antenna, charger (12.6 V 2 A, DC5521), insulating board, screws ([BOM §1](../bom.md#1-stock-assemblies-in-the-box)).
- [ ] The charger label reads **12.6 V** output. Never use any other supply on the charge jack (the input TVS is rated for 13 V standoff).
- [ ] The acrylic insulating board is fitted under the UPS module (vendor: required).
- [ ] The Wi-Fi antenna is screwed on. The ESP32-WROOM-32UE has no PCB antenna, so Wi-Fi is weak or absent without it.
- [ ] Nothing is loose inside: no stray screws, no pinched wires, all PH2.0 motor plugs and the XH2.54 battery-to-driver lead seated.
- [ ] Wheels are pushed fully onto the D-shafts (they can loosen, see [BOM upgrade #12](../bom.md)).
- [ ] The slide switch is **off**.

## 1. Choose a power source

| Source | Runs | Use it for |
|---|---|---|
| **ESP32 USB-C only** (laptop) | ESP32, OLED, Wi-Fi, IMU. **No motors** (no VM) | Firmware check, backup, IMU, serial JSON. Safest first step |
| **Charger in the DC jack, no cells** ⚠️ | Everything, but motor current is limited to about 2 A | Bench tests with the wheels off the ground |
| **12 V bench supply (≥ 3 A) in the DC jack, no cells** ⚠️ | Everything, steadier under motor load | Longer bench sessions. Max 12.6 V |
| **3 × 18650 cells** | Everything | Real driving |

**Running without cells** ⚠️ unverified on hardware: per the schematic, the charge input feeds the output directly
(input → 3 A fuse → ideal diode → pack bus → output), and the cells sit on their own branch behind the protection FETs.
The supplied charger is a 2 A CC/CV charger, not a stiff supply. Four N20s starting or stalling can pull up to about
1.8 A, so the voltage may sag and reset the ESP32. Some chargers also pulse or shut off with no battery attached.

## 2. Inserting cells (skip if running without cells)

- [ ] 3 matched, flat-top, unprotected, high-drain cells about 65 mm long (under 67 mm). Same brand, same age, similar voltage. Samsung 30Q preferred ([choosing cells](../subsystems/power/README.md#choosing-cells-samsung-30q-vs-molicel-p28a)).
- [ ] Measure each cell first. All should be within about 0.1 V of each other ⚠️ (rule of thumb, not a vendor figure).
- [ ] Insert them watching the **cell LEDs. A lit cell LED means that cell is reversed.** Remove it at once and do not charge.
- [ ] No output after inserting? Press **BOOT** on the UPS to wake the protection IC.
- [ ] Charge fully before the first drive. Red LED = charging, green = full. Off while on the charger = possible short: unplug.

## 3. First power-on (wheels off the ground)

- [ ] **Prop the rover up** on a box so all four wheels spin freely. It can't drive off the bench, and motor load stays low.
- [ ] Switch on.
- [ ] OLED shows the boot screens. **Write down the firmware version** shown (closes [open question 11](../ai-context/open-questions.md)). The v0.9 boot screen shows `Bus servos: ` with nothing after it; that is a cosmetic firmware bug (F9), not a fault.
- [ ] The idle OLED line shows the voltage. With cells: 9.0–12.6 V. On the charger with no cells: about 12–12.6 V ⚠️.
- [ ] Nothing gets hot. Touch the driver board, UPS module and motors after 1 minute. Smell for burning. If in doubt, switch off.

## 4. Back up the stock firmware (USB-C, before any experiment)

Do this before flashing anything. It is the fastest way back to stock.

- [ ] Connect a laptop to the ESP32's middle USB-C (CP2102N). It shows as a CP210x COM port.
- [ ] Run `firmware\tools\setup.ps1` once, then `firmware\tools\backup.ps1` (optionally `-Port COM5`). The 4 MB dump lands in `firmware\backups\` ⚠️ (scripts not yet tested on hardware).
- [ ] Copy the backup somewhere safe outside the repo as well (`backups/` is git-ignored).

## 5. Talk to it

Wi-Fi (default AP mode):

- [ ] Join SSID `UGV`, password `12345678`. Open `http://192.168.4.1` and check that the web UI loads.

USB serial (115200 baud):

- [ ] `python local/cli.py --serial COM5 '{"T":130}'` returns one `T:1001` frame. `v` is the pack voltage. **Ignore `L`/`R`**: they are not usable on the WAVE ROVER.
- [ ] `python local/cli.py --serial COM5 '{"T":126}'` returns a `T:1002` IMU frame.
- [ ] Tilt the rover by hand: `r` and `p` (degrees) follow. **Don't trust `y` (yaw)**: the stock filter is known to drift.
- [ ] Over Wi-Fi the same commands work with `--http 192.168.4.1`.

## 6. Motor test (still wheels off the ground)

`T:1` values are PWM fractions, **not m/s**: ±0.5 = ±100 %. The motors stop by themselves 3 s after the last motion command (heartbeat).

- [ ] `{"T":1,"L":0.2,"R":0.2}`: all 4 wheels turn forward slowly. Note any wheel that doesn't move. Start at 0.2 (40 % PWM): commands below about 0.18 sit in the dead band ([known issues](../known-issues.md)).
- [ ] `{"T":1,"L":-0.2,"R":-0.2}`: all 4 turn backward.
- [ ] `{"T":1,"L":0.2,"R":0}`: only the **left** pair turns. Then `{"T":1,"L":0,"R":0.2}`: only the right pair. If they are swapped or a pair runs backward, the motor plugs are swapped or reversed.
- [ ] Step up to 0.35 and then 0.5. On the charger with no cells, watch for the OLED blanking or the board rebooting (current limit, see §1).
- [ ] `{"T":1,"L":0,"R":0}` stops everything. Also confirm the wheels stop by themselves about 3 s after the last command.
- [ ] Listen: grinding or clicking from one gearbox = debris or a damaged gear train ([motor shrouds](../subsystems/drivetrain/motor-shroud.md)).
- [ ] **Never send `T:136` with 0 or a negative value**: it disables the motion failsafe.

## 7. First drive on the floor (cells only)

- [ ] Clear floor space, no stairs nearby.
- [ ] Use the web UI joystick or `python local/teleop_keyboard.py --http 192.168.4.1` at low speed.
- [ ] Drive forward, back and turn in place. Expect a slight pull to one side (open-loop PWM, no encoders). Trim it with `{"T":138,"L":0.98,"R":1}` and save with `{"T":140}`.
- [ ] After 5–10 minutes, check that motors and the UPS are only warm, and wheels are still tight on their shafts.
- [ ] Note the voltage after the drive (`T:130` → `v`) to start a runtime log. The UPS cuts out at about 9 V with no warning.

## 8. Before adding the Orange Pi Zero 2W

- [ ] Everything above passes.
- [ ] Follow [orange-pi-setup.md](orange-pi-setup.md). Never feed either of the Zero's USB-C ports while the rover powers it through the header.

## If something goes wrong

| Symptom | Likely cause | Fix |
|---|---|---|
| No output after inserting cells | Protection IC asleep | Press BOOT on the UPS |
| Cell LED lit at insertion | That cell is reversed | Remove it now. Do not charge |
| Rover only runs while charging | Protection tripped or a dead cell | Measure the cells, press BOOT, replace the bad cell |
| Reboots when the motors start (no cells) | Charger current limit | Lower speed, use a 12 V ≥ 3 A supply, or fit cells |
| No `UGV` Wi-Fi network | Antenna loose, or Wi-Fi settings corrupted | Check the antenna; send `{"T":604}` then `{"T":600}` over USB |
| No COM port on the laptop | Charge-only USB cable or missing CP210x driver | Use a data cable; install the Silicon Labs CP210x driver |
| A wheel doesn't turn | Plug unseated, or motor/gearbox fault | Reseat the PH2.0 plug; swap sides to isolate |

More in [known-issues.md](../known-issues.md).
