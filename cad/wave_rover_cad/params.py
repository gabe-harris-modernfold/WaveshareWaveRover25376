"""Every dimension of the WAVE ROVER model, in one place.

Units: millimetres and degrees.

Frame: ``base_footprint`` (REP-103): x forward, y left, z up, origin on the ground under the
chassis centre. The antenna end of the robot is the REAR (−x). ``base_link`` is the same frame
raised to axle height (``Wheels.axle_height``).

Sources used in the comments:
  STL  = geometry/chassis/WAVE_ROVER_model.stl (vendor 3D model), sectioned with trimesh.
         Conversion STL -> base_footprint: x = -y_stl, y = x_stl, z = z_stl + 35.8.
  DWG  = docs/images/wave-rover/WAVE-ROVER-details-size-1.jpg (vendor dimension drawing).
  DXF  = geometry/chassis/WAVE_ROVER_chassis.dxf (top-view hole pattern, wheel hub).
  EPDXF= geometry/mounting-plate/WAVE_ROVER-EP_mounting_plate.dxf.
  FW   = firmware constant (reference/vendor-code/WAVE_ROVER_V0.9_firmware/).
  PP   = vendor product page.
  ⚠️   = estimate or unverified.

Change values by editing the defaults here, or at build time:
    python cad/build.py --set wheels.track=125 --set chassis.deck_height=90
    python cad/build.py --config my_overrides.yaml
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

Pt = tuple[float, float]


@dataclass
class Wheels:
    tyre_od: float = 81.4          # lug tips. STL 81.1-81.2 (+0.2 so the motors rest on the bottom plate, see ground_clearance); PP 80
    tyre_width: float = 42.5       # PP, DWG, STL
    tread_depth: float = 2.0       # STL (carcass ≈ 77 mm)
    shoulder_radius: float = 9.0   # tyre cross-section corner, STL section
    lug_rows: int = 2              # staggered rows across the tread
    lugs_per_row: int = 16
    lug_length: float = 9.0        # circumferential
    lug_width: float = 13.0        # axial
    rim_od: float = 53.7           # STL hub component
    rim_width: float = 38.6        # STL hub component
    rim_inset: float = 0.95        # rim inboard face sits this far outboard of the tyre inboard face (STL)
    beadlock_id: float = 41.0
    beadlock_thickness: float = 2.0
    bolt_count: int = 10           # DXF hub: 10 holes
    bolt_pcd: float = 45.0         # DXF hub: holes on r = 22.5
    bolt_d: float = 3.3            # DXF hub
    spokes: int = 5                # STL, photos
    spoke_width: float = 6.5
    spoke_depth: float = 5.0
    spoke_recess: float = 3.0      # spokes sit this far in from the outboard face
    boss_d: float = 14.0
    web_thickness: float = 1.5     # ⚠️ back wall of the rim dish (the STL rim is closed behind the spokes)
    hex_af: float = 7.0            # hex coupler on the hub (STL)
    wheelbase: float = 97.0        # DXF hub centres; DWG 97.00
    track: float = 129.9           # STL wheel centres (±64.95). Firmware TRACK_WIDTH = 125 (FW)

    @property
    def axle_height(self) -> float:
        return self.tyre_od / 2


@dataclass
class Chassis:
    """Sheet-metal body: 2 mm aluminium, every bend has a sharp inside corner and an outside radius of t.

    Measured by sectioning each panel of the vendor STL at mid-thickness (cad/tools/measure_vendor.py), so holes
    come out as closed loops that are fitted to ±0.01 mm. Hole positions are where the vendor model has them.
    """

    t: float = 2.0                 # sheet thickness. PP: 2 mm 5052 aluminium; STL 2.0
    # --- upper shell: deck + front/rear end caps + nose legs (one sheet) ---
    deck_height: float = 88.44     # ground -> deck top. STL 88.54, DWG 88.50 (body 0.1 lower than the STL, see ground_clearance)
    deck_length: float = 136.0     # x between the deck/end-cap bends (outside sharp corners). STL ±68.0
    deck_width: float = 136.0      # y, free edge of the deck. STL ±68.0
    deck_relief: tuple[float, float, float] = (35.8, 37.8, 66.0)  # beside each skirt the deck edge steps in to |y| = 66.0
    #                                         for |x| < 35.8, 45° back out to 68 at |x| = 37.8. STL
    deck_relief_notch: tuple[float, float, float] = (29.7, 65.9, 1.8)  # bend-relief notch at the skirt ends: |x|, |y|, Ø. STL
    # body length (nose to nose over the bend radii) is derived: Params.body_length = 183.08 (STL 183.1, DWG 183.00)
    # end-cap slope outline in its mid-plane: (|y|, distance down the slope from the deck bend). STL
    cap_outline: tuple[Pt, ...] = ((68.0, 10.43), (59.03, 20.05), (48.0, 20.05), (37.0, 31.06), (35.0, 31.06))
    # nose leg (the 45° flap folded back under the nose), in its mid-plane, measured from the nose bend. STL
    leg_width: float = 72.0        # fits between the side walls. STL ±36.0
    leg_length: float = 29.6       # nose bend -> free edge (mid-plane); free edge at x = 70.74 on the outside. STL
    leg_chamfer: float = 5.85      # 45° corner chamfers at the free edge. STL
    leg_holes: tuple[tuple[float, float, float], ...] = ((24.5, 23.42, 2.39), (-24.5, 23.42, 2.39))  # (y, s, Ø): screws into
    #                                         the bottom-plate flange. STL
    # --- deck holes (x, y, Ø) ---
    deck_holes: tuple[tuple[float, float, float], ...] = (
        *((sx * 61.725, sy * 28.0, 3.2) for sx in (1, -1) for sy in (1, -1)),        # 56 × 123.45, M3 clearance. DXF, STL 3.19
        *((x, sy * 43.0, 2.05) for x in (6.365, -51.635) for sy in (1, -1)),        # 86 × 58, expansion plate. DXF, STL 2.04
    )
    # --- top window: tinted acrylic, flush in an opening in the deck over the driver board (outline: outlines.DECK_WINDOW).
    # The countersunk holes and the header slot below are in the acrylic, not in the aluminium. Photos, DWG, STL
    window_t: float = 2.0          # acrylic thickness: the opening's walls run the full 2 mm deck thickness. STL
    window_clearance: float = 0.1  # acrylic outline inset from the opening, per side. ⚠️ design: the STL has none
    # countersunk (90°) holes in the window: (x, y, Ø hole, Ø countersink). DXF has 2.6 + 4.6 circles; STL 2.59, sink 1.0 deep
    deck_csk_holes: tuple[tuple[float, float, float, float], ...] = (
        *((x, sy * 24.5, 2.6, 4.6) for x in (20.385, -37.615) for sy in (1, -1)),   # 49 × 58 driver-board pattern
        *((-51.055, sy * 20.0, 2.6, 4.6) for sy in (1, -1)),                        # pair, 40 apart
    )
    header_slot: tuple[float, float, float, float] = (-8.55, -24.6, 51.41, 5.44)  # 40-pin header slot in the window: x, y, length, width. STL
    # rear panel (rear end-cap slope): holes square to the slope, centred on the mid-plane s from the deck bend. STL
    rear_panel_s: float = 15.92
    rear_holes: tuple[tuple[float, float, float], ...] = (  # (y, Ø, D-flat offset from the centre; 0 = round)
        (-28.2, 6.6, 2.58), (-15.24, 7.98, 0.0), (0.0, 11.98, 0.0), (15.24, 6.6, 2.58), (28.2, 6.6, 2.58))
    # --- side skirts (the 45° flaps between the wheels), profile in y-z. STL section x = 0 ---
    skirt_bend_y: float = 66.0     # inside corner of the deck -> skirt bend (at the deck underside)
    skirt_fold_y: float = 79.87    # inside corner of the fold
    skirt_end_y: float = 73.78     # outer corner of the lower leg's free edge (edge square to the leg)
    # skirt ends are cut square to the sheet: plane (a, b, c)·(|x|, y, z - deck_height) <= d for each leg. STL leg outlines
    skirt_end_upper: tuple[float, float, float, float] = (2.0, 1.0, -1.0, 126.61)
    skirt_end_lower: tuple[float, float, float, float] = (2.0, -1.0, -1.0, -35.06)
    # --- lower tub: two side walls joined by a top web under the deck (one sheet) ---
    ground_clearance: float = 33.7  # ground -> bottom-plate underside. DWG 33.70; STL 33.8. The vendor STL has the motors
    #                                 0.2 mm into the bottom plate (axle 40.6 - 5 = 35.6 < 35.8). Here the motor sits on the plate:
    #                                 axle = clearance + t + 5 = 40.7, so the body is 0.1 lower and the tyre 0.2 larger than the STL.
    tub_width: float = 76.0         # outside of the side walls. STL ±38.0
    wall_gap: float = 0.42          # wall lower edge above the bottom-plate top. STL
    wall_tab: tuple[float, float, float] = (7.3, 10.9, 1.58)  # tabs either side of each motor window: from/to |x - x_wheel|,
    #                                       depth below the plate top (they sit in the bottom-plate slots). STL
    wall_motor_window_h: float = 11.82  # motor window height above the plate top (width = tab inner edges). STL
    # lower edge in front of the motor (x, height above plate top); mirrored to the rear. STL x=37 section
    wall_chin: tuple[Pt, ...] = ((66.76, 0.42), (73.72, 7.35), (82.94, 7.35), (91.46, 15.87))
    wall_window: tuple[float, float, float, float] = (-37.41, 20.16, 30.12, 1.6)  # x from, x to, bottom above plate, corner r
    # dog-bone slots: (x centre, overall length, wide-part length); 3.2 wide, 7.2 in the middle, 45° steps. STL
    wall_slots: tuple[tuple[float, float, float], ...] = ((54.92, 40.5, 17.92), (-59.375, 31.6, 9.02))
    wall_slot_z: float = 33.72      # above the plate top
    wall_slot_w: Pt = (3.2, 7.2)
    # 45° slot near each nose: parallelogram (x, height above plate top), mirrored to the rear. STL
    wall_nose_slot: tuple[Pt, ...] = ((77.38, 10.98), (81.48, 10.98), (87.85, 17.35), (87.85, 21.45))
    wall_nose_slot_r: float = 0.6   # its corner radius. STL
    wall_relief: tuple[float, float, float] = (64.8, 2.1, 1.79)  # bend relief at the web ends: |x|, width, depth below the deck
    #                                       underside. STL
    # web: measured outlines in outlines.py; holes (x, y, Ø). M3 tapped under the deck corner holes (Ø2.4 = tap drill)
    web_holes: tuple[tuple[float, float, float], ...] = (
        *((sx * 61.725, sy * 28.0, 2.4) for sx in (1, -1) for sy in (1, -1)),
        *((x, sy * 24.5, 2.6) for x in (20.385, -37.615) for sy in (1, -1)),
        *((-51.055, sy * 20.0, 2.6) for sy in (1, -1)),
    )
    # --- bottom plate: flat (plan in outlines.py, ears to ±40.8 at the motors) + 45° end flanges ---
    bottom_flat_length: float = 128.0  # between the inside bend corners. STL ±64. The flanges are screwed flat onto the
    #                                    nose legs, so this also places the nose (Params.nose_apex, body_length).
    # flange outline in its mid-plane (|y|, distance up the flange from the bend). STL
    flange_outline: tuple[Pt, ...] = ((36.0, 16.71), (32.4, 20.31))
    flange_tab: tuple[float, float, float, float] = (24.5, 4.0, 2.0, 2.0)  # tab on the free edge: |y|, half-width at base,
    #                                       half-width at top, height. STL
    flange_slots: tuple[tuple[float, float, float, float], ...] = ((24.5, 14.31, 8.4, 3.2), (-24.5, 14.31, 8.4, 3.2))
    #                                       (y, s, length along s, width): screws to the nose legs. STL
    # holes (dx from the wheel x, y, Ø) at each motor, mirrored front/rear and left/right: 3 rows. STL 2.29
    plate_holes: tuple[tuple[float, float, float], ...] = tuple(
        (dx, y, 2.29) for dx in (-9.3, 9.3) for y in (20.1, 24.5, 28.9))
    plate_slot: tuple[float, float, float] = (22.2, 2.4, 37.2)  # slots for the wall tabs: length, width, |y|. STL


@dataclass
class Drivetrain:
    # N20 gear motor (stock: GF12-N20 12V 200 rpm), axis along y at axle height, gearbox outboard.
    # STL = vendor rover STL bodies; N20 = geometry/motor-n20/DCGM-N20-12V-EN-200RPM.pdf; see drivetrain/motors.md
    body_w: float = 12.0          # across the round sides (along x). N20, STL
    body_h: float = 10.0          # across the flats (along z). N20, STL
    gearbox_outer_y: float = 44.6  # outboard face of the front gear plate, |y|. STL
    gearbox_len: float = 11.1     # front plate to rear plate, outer faces. STL (the encoder variant's drawing says 9.03)
    front_plate_t: float = 2.0    # STL
    rear_plate_t: float = 4.0     # STL
    post_d: float = 3.8           # the two posts between the plates. STL
    mount_hole_d: float = 1.6     # 2 × M1.6 in the gearbox face. N20
    mount_hole_offset: Pt = (3.4, 3.0)  # (x, z) from the axis, diagonal, 9.07 apart (N20: 9 ± 0.1). STL posts
    spindle_p: Pt = (-3.36, 2.36)  # gear spindle positions (x, z) from the axis, on the other diagonal from the posts. STL
    spindle_q: Pt = (3.21, -2.21)  # STL
    can_len: float = 15.0         # STL can + end cap = 17.8
    endcap_len: float = 2.8
    endcap_d: float = 4.0         # rear bearing boss
    terminal_x: float = 3.8       # solder tabs, ± x from the axis
    terminal_w: float = 1.6
    terminal_len: float = 3.0
    boss_d: float = 4.0           # front bearing boss Ø4 × 0.8. N20 (the wiki's "4 × 10 shaft" is boss + shaft)
    boss_len: float = 0.8
    shaft_d: float = 3.0          # D-shaft Ø3. N20
    shaft_flat: float = 2.5       # across the flat. N20
    shaft_len: float = 10.0       # beyond the gearbox face. N20 (10.17 incl. boss)
    encoder: bool = False         # add the Hall encoder of the DCGM-N20-12V-EN-200RPM upgrade
    encoder_gap: float = 0.5      # ⚠️ end cap -> magnet disc
    encoder_disc_d: float = 9.2   # N20
    encoder_width: float = 18.5   # N20 (board length across the flats)
    encoder_side: int = 1         # +1: board overhang and ZH1.5 connector point up (down would hit the bottom plate)
    clamp_len: float = 24.6       # motor clamp (U strap), along x. STL
    clamp_w: float = 11.8         # along y. STL
    clamp_h: float = 11.4         # STL
    clamp_inner_y: float = 24.7   # inboard face, |y|. STL


@dataclass
class Shroud:
    """Printed PETG motor shroud that is also the motor bracket (replaces the stock U-strap clamp).

    Two parts per motor: the HOOD (screwed to the bottom plate from below, covers the end cap, can and gearbox
    and passes through the side-wall motor window as a thin sleeve) and the BELLY CLIP (snaps onto the sleeve
    outboard of the wall and closes the underside of the gear train, where the bottom plate ear stops).
    See docs/subsystems/drivetrain/motor-shroud.md. Fit values are design choices, not measurements.
    """

    enabled: bool = False          # show the shroud instead of the stock clamp in the assembly
    clr: float = 0.2               # motor -> channel side clearance (x), per side
    top_clr: float = 0.1           # motor top flat -> channel ceiling
    crush_rib: float = 0.3         # two ribs on the ceiling over the can; with top_clr 0.1 they pinch the can by 0.2
    crush_rib_w: float = 1.0
    wall: float = 1.6              # hood walls and roof inside the tub
    sleeve_wall: float = 0.8       # walls and roof of the sleeve through the wall window (window is 14.6 × 11.82)
    sleeve_setback: float = 1.0    # sleeve end -> gearbox face; leaves ≈1 mm to the rim web (rim at 44.65)
    flange_len: float = 24.6       # along x, same footprint as the stock clamp (chassis.plate_holes at ±9.3)
    flange_h: float = 7.0          # flange height; screws from below give ≈6 mm thread engagement with M2 × 8
    flange_y0: float = 17.4        # inboard end of the flange, |y|
    wall_gap: float = 0.2          # flange / hood end -> inside face of the side wall
    screw_rows: tuple[float, ...] = (20.1, 28.9)  # |y| of the plate holes used (rows of chassis.plate_holes)
    pilot_d: float = 1.7           # M2 self-tapping pilot (blind, from below)
    pilot_depth: float = 6.5
    rear_gap: float = 2.0          # terminals (or encoder connector) -> inboard end wall, room for solder joints
    wire_slot: Pt = (5.0, 3.5)     # wire exit notch in the inboard end wall, at the plate: width, height
    enc_wire_slot: Pt = (11.0, 3.0)  # encoder variant: cable notch at the top of the end wall: width, height
    # air vents on the in-tub part: louvre slots through the side walls and the end wall of the rear chamber
    # (behind the motor, round the brushes and terminals), slanted so the outside opening is LOWER than the
    # inside one: drips and falling dust cannot run in, and there is no straight line of sight into the motor
    vents: bool = True
    vent_h: float = 1.0            # slot width, square to the slant (keeps fibres out)
    vent_angle: float = 45.0       # slant from horizontal; 45° prints without support
    vent_pitch: float = 2.8        # vertical spacing; leaves ≈0.8 mm louvre blades
    vent_z0: float = 2.5           # lowest slot centre above the plate
    vent_top_margin: float = 1.8   # highest slot centre below the chamber ceiling
    vent_end_x: Pt = (3.2, 5.4)    # end-wall slots span |x| from-to (either side of the wire notch)
    clip_t: float = 1.0            # belly clip bottom and legs
    clip_clr: float = 0.15         # clip leg -> sleeve side
    clip_hook: float = 0.7         # hook over the sleeve roof edge
    clip_y0_gap: float = 0.3       # clip inboard end -> outside face of the side wall
    clip_plate_gap: float = 0.2    # clip bottom panel -> end of the bottom-plate ear (|y| 40.8)
    chamfer: float = 0.4           # outer bottom edges (elephant foot) and roof edges (clip lead-in)


@dataclass
class Electronics:
    use_vendor_step: bool = True       # load the vendor STEP boards when present, else draw simple boxes
    driver_board_step: str = "geometry/driver-board/General_Driver_for_Robots.step"
    ups_step: str = "geometry/ups-module/UPS_Module_3S.step"
    # General Driver for Robots: 65 × 65, mounted components-down under the deck on the tub web. STL
    board_size: float = 65.0
    board_t: float = 1.6
    board_standoff: float = 10.0       # deck underside -> PCB top. STL
    board_hole_margin: float = 3.5     # holes 3.5 from three edges, 12.5 from the header edge. vendor STEP
    header_height: float = 14.0        # 2×20 header, pokes 2 mm through the deck. STL
    # UPS Module 3S + 3 × 18650. Position is ⚠️ ESTIMATED: the vendor STL does not include it
    ups_size: Pt = (93.0, 60.0)
    ups_cell_drop: float = 21.5        # board top -> bottom of the cell holder. vendor STEP
    ups_insulator: float = 1.0         # acrylic sheet under the module (power/README)
    ups_x: float = 0.0                 # ⚠️
    # rear panel parts, in the chassis.rear_holes (shape and size come from the hole): (y, protrusion, name). STL / photos
    rear_items: tuple[tuple[float, float, str], ...] = (
        (-15.24, 6.0, "power_switch"), (0.0, 4.0, "dc_jack"), (15.24, 2.5, "led_a"), (28.2, 2.5, "led_b"))
    antenna_y: float = -28.2           # in the D hole at y = -28.2 (SMA bulkhead). STL; vertex fit of the rod gave -28.4
    antenna_tilt: float = 46.8         # from vertical, leaning back. STL
    antenna_len: float = 22.0          # rod beyond the base nut; tip lands at z ≈ 100 (DWG 100.00), x ≈ -102.5 (DWG 194 overall)
    antenna_d: float = 8.6
    antenna_base_d: float = 10.8
    antenna_base_h: float = 4.6


@dataclass
class BatteryHolder:
    """DFRobot DFR0969 2-Way 18650 Battery Holder ("18650 Lithium Battery Shield"), shown on the roof with payload.dfr0969.

    No STEP or datasheet is published. Numbers come from the dimension drawing and the two board renders on
    https://www.dfrobot.com/product-2578.html (saved in geometry/dfr0969/). DWG = printed on the drawing, DRW = read off
    the drawing or a render with a ruler (±0.5 mm), ⚠️ = assumed. Module frame: u along the 103.5 mm length, v across the 48 mm.
    """

    length: float = 103.5          # DWG
    width: float = 48.0            # DWG
    hole_dx: float = 95.5          # DWG: mounting hole spacing along u (holes 4.0 from each short edge)
    hole_dy: float = 33.0          # DWG: across v (7.5 from each long edge)
    hole_d: float = 3.2            # ⚠️ the drawing shows a Ø4.7 outline (pad); the render shows a Ø3 bore in a Ø5.9 pad. M3 nut posts
    corner_r: float = 4.5          # ⚠️ read off the drawing
    pcb_t: float = 1.6             # ⚠️
    post_h: float = 8.0            # ⚠️ "nut post" length between the PCB and the acrylic base. Measure
    post_af: float = 5.5           # ⚠️ hex across flats
    post_bore: float = 3.0         # ⚠️
    acrylic_t: float = 2.0         # ⚠️ "acrylic bottom board" (product page, new version)
    # 2 × 5 pairs of 2.54 mm pads: 5 V row on the v = 48 side, 3V3 row on v = 0. "-" round pad, then "+" square pad
    n_headers: int = 5             # DFR0969 page: 5 × 5 V ports, 5 × 3.3 V ports
    header_row: float = 1.8        # DWG: row centre to the board edge (both rows, the 5 V row assumed symmetric)
    header_u0: float = 34.23       # DWG: first "-" pad, 30.23 from the left mounting hole centre (u = 4.0)
    header_pitch: float = 11.13    # DWG
    header_pin_pitch: float = 2.54 # DWG
    header_hole_d: float = 1.0     # ⚠️ unpopulated plated holes; no header is supplied
    tray_pin_u: tuple[float, ...] = (17.9, 73.6)   # DRW: two Ø3.6 holes on the centreline (tray locating pins)
    tray_pin_d: float = 3.6        # ⚠️
    # cells: both with "+" toward u = 0 and "-" toward u = 103.5, so the two cells are in PARALLEL (silkscreen ⊕/⊖, DRW)
    cell_d: float = 18.6           # 18650 maximum, incl. wrap
    cell_len: float = 65.2         # 18650 maximum (flat top 65.0; a button top adds about 0.8 mm) ⚠️
    cell_pitch: float = 19.4       # ⚠️ drawing shows about 19.2; widened so the tray keeps a rib between the channels
    cell_u0: float = 14.4          # ⚠️ cell "+" end, at the positive clip face (DRW)
    cell_gap: float = 0.2          # cell above the tray floor
    tray_floor: float = 1.5        # ⚠️
    channel_d: float = 18.9        # ⚠️
    tray_u: tuple[float, float] = (14.4, 79.6)     # ⚠️ plastic cradle between the clips; walls rise to the cell axis
    tray_w: float = 40.4           # ⚠️
    clip_pos_u: tuple[float, float] = (4.5, 14.4)  # DRW: positive clips (two) and negative springs (two)
    clip_neg_u: tuple[float, float] = (79.6, 88.2) # ⚠️
    clip_h: float = 9.0            # ⚠️
    clip_w: float = 7.0            # ⚠️
    # connectors. USB-A output on the +u edge (centred on v = 24 DWG), flush with the edge ⚠️
    usba_len: float = 13.15        # standard USB-A receptacle
    usba_w: float = 14.5
    usba_h: float = 5.6
    switches: tuple[tuple[float, float], ...] = ((90.5, 42.9), (91.4, 4.8))   # HOLD/NORMAL (DWG 9.00 from the right holes), ON/OFF (DWG 12.09 from the edge)
    switch_l: float = 8.5          # ⚠️ slide switch bodies
    switch_w: float = 3.6
    switch_h: float = 3.5
    # charge inputs on the BACK (component) side at the v = 48 edge: USB-C, micro-USB (DWG 10.50 + 12.30 from the left hole)
    usbc_u: float = 14.3
    micro_u: float = 26.8
    usbc_w: float = 8.94           # ⚠️ standard receptacle sizes
    usbc_l: float = 7.35
    usbc_h: float = 3.26
    micro_w: float = 7.5
    micro_l: float = 5.9
    micro_h: float = 2.6
    port_overhang: float = 0.0     # ⚠️ how far the connector shells stand past the board edge
    # back side power chips (u, v, size u, size v, height): inductor, QFN-type IC, regulator. Positions from the back render
    back_chips: tuple[tuple[float, float, float, float, float], ...] = (
        (30.7, 27.3, 6.0, 6.0, 3.0), (40.0, 24.2, 4.0, 4.0, 0.9), (60.9, 23.4, 6.5, 3.5, 1.6))
    led_u0: float = 14.9           # four level LEDs on the back near the v = 0 edge (back render, "Power indicator light")
    led_pitch: float = 3.3
    led_v: float = 3.1


@dataclass
class Lidar:
    """LDROBOT D500 LiDAR kit = STL-19P dTOF sensor + CP2102 USB adapter, shown with payload.d500.

    Sources: STL-19P datasheet v1.0 drawing (docs/subsystems/sensors/d500-lidar.md has the link, ±0.2 mm) = DS; the LD19 drawing
    (hardware/datasheets/LD19_LDROBOT.pdf p. 6–7), same footprint and holes but 0.2 lower = LD19. DS/LD19 = printed on
    the drawing, DRW = scaled off it (±0.3 mm), ⚠️ = assumed. Module frame: origin on the rotation axis at the underside
    of the ears (the mounting face), +u toward the connector face, +v to the left of +u, w up. The single ear is at -u;
    the two side ears are at ±v, offset toward +u. In the sensor's own (ROS-style) frame: connector = -y, single ear = +y,
    side ears front and back, so its 0° direction is +v (`zero_deg` 90).
    """

    body: float = 38.59            # DS: square body
    body_r: float = 3.0            # ⚠️ body corner radius (DRW ≈ 3)
    height: float = 35.00          # DS: ear underside -> top of the rotating head (LD19: 34.80)
    head_d: float = 35.29          # DS: head diameter at the TOP (91.5° side; DRW ≈ Ø36.0 at its base)
    head_h: float = 12.80          # DS (LD19: 12.60)
    draft: float = 2.0             # DS: 92° body sides
    head_draft: float = 1.5        # DS: 91.5° head side
    head_gap: float = 0.6          # ⚠️ ring gap between the fixed body and the rotating head
    head_fillet: float = 1.5       # ⚠️ top edge of the head
    window_below_top: float = 7.80  # DS: beam centre (scan plane) below the head top -> scan plane 27.2 above the ears
    window_above: float = 6.0      # DS: clear window band, 6.0 above the beam centre ...
    window_below: float = 4.0      # DS: ... and 4.0 below it (10.0 tall). Keep it uncovered
    ear_span: float = 46.80        # DS: side-ear hole spacing (overall 54.00 over the ears)
    ear_r: float = 3.6             # DS: (54.00 - 46.80) / 2
    ear_to_single: float = 31.92   # DS: side-ear hole row -> single-ear hole, along u
    overall_v: float = 46.29       # DS: body edge (+u) -> outside of the single ear (-u)
    ear_t: float = 3.5             # ⚠️ DRW: ear thickness
    hole_d: float = 2.5            # DS: 3 × Ø2.50 through (M2 clearance)
    cbore_d: float = 4.46          # DS: 3 × Ø4.46, 2 deep (M2 head counterbore from the top)
    cbore_depth: float = 2.0       # DS
    connector_w: float = 7.0       # ⚠️ ZH1.5T-4P socket opening (4 × 1.5 pitch), centred on the +u face
    connector_h: float = 3.5       # ⚠️
    connector_z: float = 5.0       # ⚠️ DRW: socket centre above the ear underside
    zero_deg: float = 90.0         # DS (derived from three views + the "This forward" triangle): sensor 0° = +v. Angles increase
    #                                CLOCKWISE seen from above. ⚠️ confirm on hardware (open-questions.md)
    mass: float = 45.0             # g, DS (without cable)
    # printed adapter (PETG) between the LiDAR and the deck or the expansion plate
    adapter_t: float = 6.0         # base thickness: M2 heat-set inserts under the three ears, M3 bolt counterbores
    adapter_margin: float = 3.0    # outline around the ears and the bolt bosses
    insert_d: float = 3.2          # ⚠️ M2 heat-set insert pilot hole (M2 × 3 insert, OD ≈ 3.6 knurl)
    insert_depth: float = 4.0
    bolt_d: float = 3.4            # M3 clearance through the adapter
    bolt_head_d: float = 6.0       # M3 pan/cap head (counterbore in the adapter)
    bolt_head_depth: float = 3.0
    riser_h: float = 0.0           # extra height of a solid pad under the sensor, above the adapter base (raises the scan plane)


@dataclass
class Payload:
    expansion_plate: bool = False      # WAVE ROVER EP mounting plate
    ep_t: float = 2.0                  # EPDXF side view
    ep_standoff: float = 30.0          # ⚠️ deck top -> plate underside, not in any drawing (must be ≥ 20 to clear the flange)
    ep_flange_drop: float = 21.6       # EPDXF side view
    ep_flange_width: float = 42.2      # EPDXF
    ep_notch_width: float = 26.9       # EPDXF: the front window runs on through the bend, leaving a notch in the top of the flange
    ep_notch_depth: float = 8.25       # ⚠️ plate top -> notch bottom. The drawing has no front view; 8.25 is where the side view's
                                       # flange edges are split (3.5 = bend end is the least the top view allows)
    pi_zero: bool = False              # Raspberry Pi Zero 2 W, upside down on the 40-pin header (docs/guides/raspberry-pi-setup.md)
    pi_zero_gap: float = 8.5           # ⚠️ header top -> Pi PCB, depends on the header used
    dfr0969: bool = False              # DFRobot DFR0969 2-way 18650 holder on the roof (see BatteryHolder)
    dfr0969_x: float = 0.0             # board centre on the roof, base_footprint
    dfr0969_y: float = 0.0
    dfr0969_yaw: float = 90.0          # 0 = long side along x. 90 puts the cell axes across the rover and the holes on deck metal
    dfr0969_standoff: float = 15.0     # ⚠️ deck top -> underside of the acrylic base. Pi Zero top is 11.5 above the deck: keep >= 13
    dfr0969_cells: bool = True         # draw the two 18650 cells (not supplied with the holder)
    dfr0969_on_plate: bool = True      # with the expansion plate fitted too, the holder sits on the plate (yaw 0, centred on it) instead of the roof
    dfr0969_plate_acrylic: bool = False  # on the plate: keep the holder's acrylic base? Off = the PCB stands on its posts straight off the plate
    dfr0969_plate_post_h: float = 12.0   # ⚠️ on the plate: post height, plate top (or acrylic top) -> PCB underside. Stock post 8; the tallest
                                         # part under the PCB is the 3.3 mm USB-C socket
    d500: bool = False                 # LDROBOT D500 LiDAR (STL-19P) on a printed adapter (see Lidar)
    d500_mount: str = "auto"           # "roof" (deck front, two Ø3.2 deck holes), "plate" (expansion plate front, two Ø3.2 plate
    #                                    holes) or "auto" (plate when the expansion plate is fitted, else roof)
    d500_x: float = 38.0               # roof: rotation axis, base_footprint. Front ear hole at x 61.4 (deck bend at 68)
    d500_y: float = 0.0
    d500_plate_x: float = 26.0         # plate: rotation axis x (y = 0). Front ear inside the plate edge (x 54.0); body 1.5 clear
    #                                    of the M3 heads; over the plate's Ø11 cross cut-out (x 29.1)
    d500_yaw: float = -90.0            # yaw of the module +u axis (connector face) in base_footprint, deg. -90 = connector to the
    #                                    right (-y), single ear left, sensor 0° forward. Laser frame yaw = d500_yaw + Lidar.zero_deg


@dataclass
class Params:
    wheels: Wheels = field(default_factory=Wheels)
    chassis: Chassis = field(default_factory=Chassis)
    drivetrain: Drivetrain = field(default_factory=Drivetrain)
    shroud: Shroud = field(default_factory=Shroud)
    electronics: Electronics = field(default_factory=Electronics)
    payload: Payload = field(default_factory=Payload)
    holder: BatteryHolder = field(default_factory=BatteryHolder)
    lidar: Lidar = field(default_factory=Lidar)

    # ---- derived datums (base_footprint z) ----
    @property
    def plate_top(self) -> float:
        return self.chassis.ground_clearance + self.chassis.t

    @property
    def deck_underside(self) -> float:
        return self.chassis.deck_height - self.chassis.t

    @property
    def bottom_flat_half(self) -> float:
        return self.chassis.bottom_flat_length / 2

    @property
    def nose_apex(self) -> tuple[float, float]:
        """(x, z) of the sharp outside corner of the nose; the real tip is rounded with radius t.

        The nose leg's outer face lies on the bottom-plate flange: leg z = |x| - k with k = flat_half - plate_top,
        and the end-cap slope z = deck_height + deck_length/2 - |x|. The apex is where they meet.
        """
        c = self.chassis
        k = self.bottom_flat_half - self.plate_top
        x = (k + c.deck_height + c.deck_length / 2) / 2
        return x, x - k

    @property
    def body_length(self) -> float:
        """Nose to nose over the outside bend radii (DWG 183.00, STL 183.1)."""
        return 2 * (self.nose_apex[0] - self.chassis.t * (2 ** 0.5 - 1))

    def summary(self) -> dict[str, float]:
        w, c = self.wheels, self.chassis
        return {
            "wheelbase": w.wheelbase,
            "track": w.track,
            "axle_height": w.axle_height,
            "ground_clearance": c.ground_clearance,
            "deck_height": c.deck_height,
            "overall_width_wheels": w.track + w.tyre_width,
            "body_length": round(self.body_length, 2),
        }


# ---------------------------------------------------------------- overrides
def _coerce(old: Any, value: Any) -> Any:
    if isinstance(old, bool):
        return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
    if isinstance(old, int) and not isinstance(old, bool):
        return int(value)
    if isinstance(old, float):
        return float(value)
    if isinstance(old, tuple) and isinstance(value, (list, tuple)):
        return tuple(tuple(v) if isinstance(v, list) else v for v in value)
    return value


def apply_override(p: Params, dotted: str, value: Any) -> None:
    group, _, name = dotted.partition(".")
    obj = getattr(p, group, None)
    if obj is None or not dataclasses.is_dataclass(obj) or not hasattr(obj, name):
        raise KeyError(f"unknown parameter '{dotted}'")
    setattr(obj, name, _coerce(getattr(obj, name), value))


def load_params(config: str | Path | None = None, sets: list[str] | None = None) -> Params:
    p = Params()
    keys = set()
    if config:
        import yaml  # runtime config read by code

        data = yaml.safe_load(Path(config).read_text()) or {}
        for group, values in data.items():
            for name, value in (values or {}).items():
                apply_override(p, f"{group}.{name}", value)
                keys.add(f"{group}.{name}")
    for s in sets or []:
        key, _, value = s.partition("=")
        apply_override(p, key.strip(), yaml_value(value.strip()))
        keys.add(key.strip())
    # The wheel sits on the motor shaft, so a new track moves the motors with the wheels (gearbox face 20.35 inboard
    # of the wheel centre, STL), unless the gearbox position is given as well.
    if "wheels.track" in keys and "drivetrain.gearbox_outer_y" not in keys:
        p.drivetrain.gearbox_outer_y = p.wheels.track / 2 - GEARBOX_TO_WHEEL
    return p


GEARBOX_TO_WHEEL = 64.95 - 44.6   # wheel centre to the gearbox's outboard face, |y|. STL


def yaml_value(text: str) -> Any:
    import yaml

    return yaml.safe_load(text)


def as_dict(p: Params) -> dict[str, Any]:
    return dataclasses.asdict(p)
