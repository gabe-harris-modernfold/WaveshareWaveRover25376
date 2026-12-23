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
    tyre_od: float = 80.0          # over the lugs. Calipers on this unit 2026-12-18 (= PP 80; the vendor STL's 81.1-81.2 is too big).
    #                                Sets the axle height, so the body sits 0.7 lower than the vendor model (see ground_clearance)
    tyre_width: float = 43.3       # widest point of the sidewalls, calipers 2026-12-18 (PP, DWG, STL say 42.5)
    tread_depth: float = 2.0       # lug height. STL; ⚠️ the caliper rim-to-tread reading suggests ≈1.6
    shoulder_radius: float = 9.0   # tyre cross-section corner, STL section
    # Tread, read from a photo of the stock tyre (owner, 2026-12-18) ⚠️ shapes and sizes approximate, not measured.
    # Mirror-symmetric about the centre line; the pattern repeats lug_pitches times round the tyre (25.1 mm at the
    # lug tips). Each pitch: a Π lug in the middle with a notched block on each shoulder, then half a pitch on a
    # winged bar with a small nub on each edge. Outlines are (y axial, s circumferential) in mm, at the lug tips.
    lug_pitches: int = 10
    lug_centre: tuple[Pt, ...] = ((-10.0, -4.5), (-10.0, 4.5), (10.0, 4.5), (10.0, -4.5), (6.0, -4.5), (6.0, 1.0),
                                  (-6.0, 1.0), (-6.0, -4.5))          # Π: 20 wide, 9 long, bar leading, legs 4 wide
    lug_wing: tuple[Pt, ...] = ((-11.0, -1.5), (11.0, -1.5), (11.0, 1.5), (4.0, 1.5), (0.0, 4.5), (-4.0, 1.5),
                                (-11.0, 1.5))                         # winged bar with a pointed middle, half a pitch on
    lug_shoulder: tuple[Pt, ...] = ((12.5, -3.5), (99.0, -3.5), (99.0, 3.5), (12.5, 3.5), (12.5, 1.0), (15.0, 1.0),
                                    (15.0, -1.0), (12.5, -1.0))       # +y side, mirrored; 99 = out to the sidewall
    lug_nub: tuple[Pt, ...] = ((19.0, -2.0), (99.0, -2.0), (99.0, 2.0), (19.0, 2.0))  # with the winged bar, mirrored
    rim_od: float = 51.17          # calipers 2026-12-18 (vendor STL 53.7)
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
    boss_d: float = 18.0           # ⚠️ hub boss round the hex pocket (must be > the pocket's 13.8 across the corners)
    web_thickness: float = 1.5     # ⚠️ back wall of the rim dish, just behind the spokes. The dish is open on the inboard
    #                                side: the gearbox and the coupler sit inside it
    # Drive interface, measured with calipers 2026-12-18: brass coupler grub-screwed (M3) to the D-shaft, rim pocket
    # clamped to the coupler's end by an M3 cap screw. 12 mm across flats = 1/10 RC standard.
    coupler_hex_af: float = 11.98
    coupler_hex_len: float = 5.4   # hex end of the coupler
    coupler_shank_d: float = 7.0   # ⚠️ round part round the D-shaft (carries the grub screw); not measured
    hex_pocket_depth: float = 4.27 # rim's hex pocket; a replacement pocket must be <= coupler_hex_len
    hub_floor_t: float = 2.0       # ⚠️ pocket floor between the coupler end and the screw head
    hub_screw_head: Pt = (5.5, 3.0)  # M3 socket cap head Ø × height (ISO 4762); length not measured
    coupler_end_from_wall: float = 22.43  # outer face of the side wall -> coupler end face (= the wheel's mounting face)
    tyre_gap_to_wall: float = 3.69        # outer face of the side wall -> tyre inner sidewall, wheel fitted
    # => tyre middle 3.69 + 43.3/2 = 25.34 out from the wall, 2.91 outboard of the mounting face (the wheel's offset)
    offset: float = 2.91           # tyre middle -> mounting face (coupler end, pocket floor), outboard positive. Calipers
    wheelbase: float = 97.0        # DXF hub centres; DWG 97.00
    track: float = 126.68          # wheel centres = 2 × (38.0 wall + 25.34): calipers 2026-12-18. The vendor STL has 129.9
    #                                (its tyres reach 1.6 further out); firmware TRACK_WIDTH = 125 (FW)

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
    deck_height: float = 87.74     # ground -> deck top. STL 88.54, DWG 88.50, drawn on the vendor's 81.2 tyre. ⚠️ Derived:
    #                                the body sits on the measured 80.0 tyre, 0.8 lower than the STL (see ground_clearance)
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
    ground_clearance: float = 33.0  # ground -> bottom-plate underside. DWG 33.70; STL 33.8. The vendor STL has the motors
    #                                 0.2 mm into the bottom plate (axle 40.6 - 5 = 35.6 < 35.8). Here the motor sits on the plate:
    #                                 clearance = axle - 5 - t = 40.0 - 7 = 33.0 with the measured 80.0 tyre. ⚠️ Derived, not
    #                                 measured on the unit. A new wheels.tyre_od moves the body with the axle (load_params)
    tub_width: float = 76.0         # outside of the side walls. STL ±38.0
    wall_gap: float = 0.42          # wall lower edge above the bottom-plate top. STL
    wall_tab: tuple[float, float, float] = (7.0, 10.9, 1.58)  # tabs either side of each motor window: from/to |x - x_wheel|,
    #                                       depth below the plate top (they sit in the bottom-plate slots). STL 7.3 / 10.9 /
    #                                       1.58. Inner edge 7.0 from the window measured on the rover (2026-12-18): about
    #                                       1.0 per side between the 12 wide gearbox and the window edges, so the window is
    #                                       about 14.0 wide (STL 14.6). ⚠️ gearbox width nominal; tab edge = window edge as in the STL
    wall_motor_window_h: float = 11.5  # motor window height above the plate top (width = tab inner edges). Measured on the
    #                                    rover (2026-12-18): 1.5 from the gearbox's top flat (10 above the plate) to the
    #                                    window edge (STL 11.82)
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
    #   Checked on the rover (calipers, 2026-12-18): centred on the shaft, shaft side -> clamp-screw centre 8.0 on both
    #   sides (model 9.3 - 1.5 = 7.8); stock clamp screws in the outer row (28.9), the other two rows empty
    plate_holes: tuple[tuple[float, float, float], ...] = tuple(
        (dx, y, 2.29) for dx in (-9.3, 9.3) for y in (20.1, 24.5, 28.9))
    plate_slot: tuple[float, float, float] = (22.15, 2.28, 37.14)  # slots for the wall tabs: length, width, |y|.
    #   Length and width measured with calipers 2026-12-18 (STL 22.2 × 2.4). Only the ends hold the wall tabs (|dx|
    #   7.0-10.9); the middle 14.0 is open under the gearbox (seen in a photo), closed by Shroud's slot plug.
    #   |y| ⚠️: inboard edge kept flush with the wall's inside face (36.0) as in the STL; the 0.28 play is outboard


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
    sleeve_wall: float = 0.6       # side walls of the sleeve through the wall window. The window is only ≈1.0 wider than
    #                                the gearbox per side (measured), so clr 0.2 + 0.6 leaves 0.2 to each window edge
    sleeve_roof: float = 0.8       # roof of the sleeve: 1.5 above the gearbox (measured), so 0.1 + 0.8 leaves 0.6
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
    # SLOT PLUG: closes the open middle of the bottom-plate tab slot (chassis.plate_slot) under each gearbox, where
    # floor dust reaches the gear train. Pushed in from below; a stem between the wall tabs, crush ribs on its long
    # faces, a thin lip under the plate. Needs no screws, so it also works with the stock clamp
    plug: bool = False             # show the plugs with the stock clamp too (they are always shown with the shroud)
    plug_end_clr: float = 0.15     # stem end -> wall tab (tabs at |dx| 7.3, STL ⚠️), per side
    plug_side_clr: float = 0.1     # stem face -> slot side (slot 2.28 measured), per side; the ribs take it up
    plug_rib: float = 0.15         # crush rib height: 0.05 interference per side
    plug_rib_w: float = 0.8
    plug_ribs_x: tuple[float, ...] = (-4.5, 4.5)  # rib positions along the stem, both long faces
    plug_top_gap: float = 0.1      # stem top below the plate top (the motor rests on the plate)
    plug_lead: float = 0.3         # chamfer round the stem top (lead-in)
    plug_lip_t: float = 0.6        # lip under the plate (costs 0.6 mm of ground clearance)
    plug_lip_margin: float = 1.0   # lip beyond the slot, all round (covers the slot ends beside the tabs too)
    plug_lip_r: float = 1.0        # lip plan corner radius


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
    # UPS Module 3S + 3 × 18650. Position is ⚠️ ESTIMATED: the vendor STL does not include it. A photo of the open
    # compartment confirms cells down, cell axes along x, holder roughly centred, module fixed to the tub (not the plate):
    # docs/subsystems/power/README.md#mounting-in-the-chassis. Standoff height and exact x are still unmeasured
    ups_size: Pt = (93.0, 60.0)        # board. Holder 77.8 × 60, full rectangle, centred (STEP; product images agree)
    ups_cell_drop: float = 21.5        # PCB underside -> bottom of the cell holder. vendor STEP
    ups_holder: Pt = (60.0, 77.8)      # cell holder across × along the cells (STEP; product images agree)
    ups_insulator: float = 1.0         # acrylic sheet under the module (power/README)
    ups_floor_gap: float = 15.0        # bottom-plate top -> underside of the cell holder. The module hangs from the mounting
    #                                    structure above it, not on the plate: "at least 15 mm" (owner, 2026-12-21) ⚠️ estimate.
    #                                    Until then the model had the holder on the insulator sheet (1.0)
    ups_x: float = 0.0                 # ⚠️
    # rear panel parts, in the chassis.rear_holes (shape and size come from the hole): (y, protrusion ⚠️, name).
    # Order from the vendor top view (WAVE-ROVER-details-size-1) and the labelled render (details-19), from -y:
    # antenna, DC5521 charging jack (Ø7.98 hole: M8 panel jack), power ON/OFF latching metal button (Ø11.98 hole:
    # 12 mm), then two "reserved interfaces" for host Wi-Fi antennas (spare SMA D-holes, capped)
    rear_items: tuple[tuple[float, float, str], ...] = (
        (-15.24, 4.0, "dc_jack"), (0.0, 3.0, "power_switch"), (15.24, 2.5, "sma_cap_a"), (28.2, 2.5, "sma_cap_b"))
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
class Stack:
    """Printed payload stack on the expansion plate (payload.d500_mount = "stack"):

        deck (aluminium)      Pi Zero 2 W, upside down on the 40-pin header
        expansion plate       vendor aluminium plate on its standoffs
          carrier (PETG)      bolts through the plate's existing Ø3.2 holes and slots (no drilling) and carries the DFR0969
                              on printed posts with M3 heat-set inserts (replaces the holder's brass posts and acrylic base)
          DFR0969 + 2 × 18650
        LiDAR deck (PETG)     the D500 on top, over the rotation centre, nothing above its scan plane. Its four legs are
                              printed with it and stand on the plate's own standoff holes (u ±29, v ±43), outside the
                              holder (|y| 24); an M2.5 × 10 down each leg's bore clamps leg + plate to the lower standoff.
                              `legs = "standoffs"` swaps the legs for 4 × M2.5 brass standoffs. With `wrap`, a printed
                              wall round the tower is printed with the deck: one hood that closes over the holder, with
                              windows for the USB-A output, the switches and the charge inputs, and rear vents.
        sealed hood (`seal`)  the wrap runs down to the roof on a foam gasket, held by four captive M3s in the roof's
                              corner holes; no legs. `split` cuts it at x 0 into a front piece (keeps the LiDAR) and a
                              rear piece that lifts off alone. Optional TPU covers (`covers`, off) close the windows, cable slot
                              and key holes

    ⚠️ = design choice or estimate; nothing here is measured yet.
    """

    # LiDAR deck
    legs: str = "printed"           # "printed": four legs printed with the deck (one part, any height). "standoffs": 4 × M2.5 brass
    standoff: float = 37.0          # plate top -> deck underside. Printed legs: 4 mm above the cells (⚠️ holder height). With
    #                                 brass standoffs use a stock length (40, leaving 7)
    standoff_af: float = 5.0        # brass standoff hex across flats
    leg_d: float = 10.0             # printed leg outside Ø (the plate ear under it is 7 wide: the foot overhangs it by 1.5 a side)
    leg_bore: float = 5.6           # screwdriver / M2.5 head bore down the leg, from the deck top to the foot floor
    leg_floor: float = 3.0          # foot floor the M2.5 × 10 screw clamps through (into the plate's lower standoff)
    leg_flare: tuple[float, float] = (8.0, 4.0)   # leg-to-deck flare: height, extra radius (26.6° from vertical: prints
    #                                               without support with the deck face-down)
    deck_t: float = 5.0             # holds the M2 heat-set inserts (4 deep) for the LiDAR
    deck_margin: float = 3.0        # outline margin around the LiDAR ears and the standoff bosses
    boss_r: float = 5.0             # deck outline radius round each standoff
    screw_d: float = 2.8            # M2.5 clearance
    screw_head_d: float = 5.0       # M2.5 head counterbore, 2 deep
    lidar_x: float = 0.0            # sensor axis over the skid-steer rotation centre (between the axles)
    lidar_y: float = 0.0
    lidar_yaw: float = -90.0        # module +u (connector) to the right: sensor 0° FORWARD (laser yaw 0)
    cable_slot: tuple[float, float] = (14.0, 7.0)   # slot for the ZH1.5 cable beside the connector face (length, width)
    window: tuple[float, float, float, float] = (-47.0, -31.0, -30.0, 30.0)   # lightening window in the deck: x0, x1, y0, y1
    #                                 (left out when the wrap is on: the deck is then the enclosure's lid)
    # wrap: a printed wall round the whole tower, printed with the deck (the deck becomes a hood). The legs are fused into
    # its sides; it hangs just clear of the plate and closes round the carrier and holder
    wrap: bool = True
    wrap_t: float = 1.2             # wall thickness: 3 perimeters of 0.4 mm lines (0.4 nozzle). Scale to your slicer's line width
    wrap_gap: float = 0.8           # wall inner face to the carrier / holder outline
    wrap_floor_gap: float = 0.5     # wall bottom above the plate top (the legs bear, not the wall)
    wrap_windows: tuple[str, ...] = ()   # wall windows to cut, each with a TPU plug: "front" (USB-A, switches), "charge"
    #                                 (USB-C, micro-USB). None by default (owner, 2026-12-16): solid walls; reach the ports by
    #                                 lifting a hood piece off
    wrap_front: tuple[float, float, float] = (50.0, 6.0, 14.0)   # front window for the USB-A output and the two slide
    #                                 switches: width, below / above the holder PCB top ⚠️ (switches 13 mm behind the wall)
    wrap_charge: tuple[float, float, float, float] = (5.0, 8.0, 7.0, 5.0)  # left window for the USB-C and micro-USB charge
    #                                 inputs: margin behind USB-C, ahead of micro-USB, below the PCB underside, above the PCB top
    wrap_vents: tuple[int, float, float, float] = (4, 40.0, 3.0, 6.0)      # rear vent slots: count, width, height, pitch
    #                                 (left out when sealed)
    # seal: the wrap runs down to the rover's roof and seals on a foam gasket. Four captive M3 screws go through bosses
    # in its corners into the roof's Ø3.19 corner holes (vendor STL; they hold the deck to the tub web, so the M3s
    # replace the stock screws). The legs are dropped: the walls carry the lid. Optional TPU covers (`covers`) close the
    # windows, the cable slot and the hex-key holes
    seal: bool = True
    seal_box: tuple[float, float, float, float] = (-66.5, 66.5, 53.0, 6.0)  # outer outline: x0, x1, half width, corner r.
    #                                 Inside the deck's flat 136 × 136; clears the plate (x −58.7..56, y ±46.5)
    seal_foot: tuple[float, float] = (4.8, 2.0)   # inward foot at the bottom: width, thickness. Gasket land = wall + foot = 6
    gasket: tuple[float, float] = (3.0, 1.5)       # ⚠️ closed-cell foam tape (EPDM / neoprene): free, compressed thickness
    seal_screws: tuple[tuple[float, float], ...] = ((61.725, 28.0), (61.725, -28.0), (-61.725, 28.0), (-61.725, -28.0))
    seal_boss: tuple[float, float, float] = (9.0, 14.0, 6.0)  # boss Ø, height above the roof, spigot Ø (the spigot
    #                                 stands on the roof through the foam and sets its compression)
    flat_bottom: bool = True        # nothing hangs below the gasket face, so each piece prints flat on it (owner, 2026-12-21:
    #                                 the first print stood on the two spigots, 1.5 below the face, and the drip lip, 1.2
    #                                 below: 45 mm² on the bed, the gasket land in the air on supports, and it warped). No
    #                                 spigots (a printed spacer ring, seal_boss[2] × 1.5, sits in each gasket hole instead)
    #                                 and the drip lip stops level with the face, gasket[1] above the roof
    screws_from: str = "above"      # "above": captive M3s dropped in through holes in the lid, threading down into the
    #                                 tub web's Ø2.39 holes. "below" (owner, 2026-12-21: no screws from above): each M3
    #                                 goes up from inside the shell through the tub web (drilled out to Ø3.4 so the head
    #                                 clamps it), the roof's Ø3.2 hole and the spacer ring into a pilot in the boss; no lid
    #                                 holes, no head bores, no driver paths through the hood
    below_pilot: tuple[float, float] = (2.5, 9.0)   # below: self-tapping M3 pilot Ø in PETG, depth up from the gasket face
    #                                 (M3 × 12: 2 tub web + 2 deck + 1.5 spacer, about 6.5 into the boss ⚠️)
    boss_plate_clr: float = 0.5     # below, with the driver plate: bosses under it stop this far short of its underside
    seal_seat: float = 6.0          # screw head seat above the roof (M3 × 10: 6 boss + 2 deck + 2 tub web ⚠️)
    seal_cbore: float = 6.2         # head bore, seat -> boss top (M3 socket / pan head Ø5.5)
    # Rear piece with the driver plate (owner 2026-12-20: "use the standoffs"). The plate runs back to x −67.0, the driver
    # board to −66.0 and the Pi to −65.7, through the rear wall at −66.5 and into the two rear roof-screw bosses. So the
    # rear wall moves back and, instead of those two bosses, the rear piece is screwed down through its lid into a brass
    # standoff on each of the plate's rear ears (x −51.635, y ±43), which replaces that ear's M3 × 6
    rear_fix: str = "auto"          # "screws" (two roof screws), "posts" (the standoffs), "auto": posts with the driver plate
    #                                 and screws_from "above"; screws when screws_from is "below" (owner, 2026-12-21: the
    #                                 standoffs are dropped, the rear piece takes the two rear roof screws from below);
    #                                 "slide": no rear screws at all, the rear piece slides forward under the front
    #                                 piece's rim (rear_slide; owner 2026-12-21)
    rear_slide: tuple[float, float] = (12.0, 0.0)   # rear_fix "slide": the front piece's 45° rim runs this far back past
    #                                 the seam over the rear piece's rim, which is set in under it; and the gap between
    #                                 the two skirts, normal to them: 0 = line to line, a press fit as FDM prints come out
    #                                 a little fat ⚠️ untested (go to 0.1 if it will not slide, -0.05 if it is loose)
    rear_wall_x0: float = -68.6     # with the driver plate: the rear wall's outer face (0.4 behind the plate's rear end;
    #                                 the roof's flat ends at about −68.4, so the wall's outer 0.2 and the gasket's back
    #                                 edge overhang it ⚠️)
    rear_post_len: float = 50.0     # brass M3 male-female standoffs from the plate top up to the boss, e.g. 25 + 25 or
    #                                 40 + 10 (the male thread through the 3 mm ear into the deck standoff: 3 of thread, as
    #                                 the M3 × 6 it replaces). ⚠️ The deck standoffs' top thread may be M2.5 (driver plate)
    rear_post_af: float = 5.5       # standoff hex across flats (M3 brass)
    rear_boss: tuple[float, float, float] = (8.0, 3.4, 12.0)   # boss Ø under the lid, M3 clearance through boss and lid,
    #                                 screw length: M3 × 12 pan head on the lid, 1.2 lid + boss, about 4 into the standoff
    seal_pilot: float = 2.7         # tight M3 hole in the boss: the screw threads in a few turns and stays captive
    seal_access: float = 6.5        # screwdriver hole in the lid above each screw: wider than the head bore, so the M3
    #                                 drops in from above and a driver up to Ø6 reaches it; the edge stays 0.3 inside the
    #                                 wall (owner, 2026-12-18: bigger; was 4.0 for a 2.5 mm hex key)
    lid_t: float = 1.2              # ceiling away from the LiDAR pad, = wrap_t: the whole hood is one 3-line skin (owner,
    #                                 2026-12-16; was 2.0). The pad under the sensor stays deck_t for the 4 mm M2 inserts
    split: bool = True              # sealed hood in two pieces, front and rear, each with two roof screws (the rear with
    #                                 rear_fix "posts": two lid screws into standoffs on the driver plate instead)
    split_x: float = 0.0            # vertical seam through the walls
    split_keep: tuple[float, float, float] = (-32.0, -31.0, 32.0)   # ceiling around the LiDAR pad and cable slot stays
    #                                 with the front piece: x0, y0, y1 (the seam steps round it), so the rear lifts off
    #                                 without touching the sensor
    seam_lap: tuple[float, float, float] = (6.0, 2.0, 0.2)   # front piece's lap flange inside the seam: width,
    #                                 thickness, fit clearance to the rear piece ⚠️ (owner, 2026-12-21: at 1.2 thick on a
    #                                 3 mm root it snapped off while the supports came out; now 5 lines)
    seam_root: tuple[float, float] = (6.0, 10.0)   # how far ahead of the seam the lap is fused into the front piece's
    #                                 walls and lid (was 3 for both). The walls' stops at 6: the I²C hub's input plug lies
    #                                 against the right wall from x 6.6
    lidar_mount: str = "centre"     # sealed hood: "centre" = the LiDAR stands on its own printed mount (pad on four legs to
    #                                 the plate's standoff holes, arms over the cells) and both hood halves wrap round it
    #                                 with a straight seam, so either half lifts off without touching the sensor (owner,
    #                                 2026-12-16); "hood" = the pad is part of the front piece (seam steps round it)
    lidar_hole: bool = True         # centre mount: cut its hole (about 61 × 61, on the seam) and flange pocket through the
    #                                 lid. False: the lid stays closed and no mount or lid plug is built (owner,
    #                                 2026-12-21: closed until the LiDAR is bought; set True again to bring the opening back)
    mount_clearance: float = 0.4    # gap between the mount pad and the hole in the lid
    mount_flange: tuple[float, float, float] = (3.0, 1.5, 0.3)   # drip flange round the pad, under the lid: width past
    #                                 the hole, thickness, gap under the lid (a labyrinth: nothing above the lid to lift past)
    mount_arm: tuple[float, float] = (10.0, 3.0)   # arms from the pad to the legs: width, thickness (under the pad)
    rim: bool = True                # flared rim round the hood's bottom out to the roof's edges (x ±68.4, y ±68), so it
    #                                 covers the whole top (owner, 2026-12-16)
    rim_edge: tuple[float, float] = (68.4, 68.0)   # roof edges: x where the front/rear bends start, y of the side edges
    #                                 (upper_shell sliced 0.3 below the roof)
    rim_t: float = 1.2              # rim thickness (3 lines), at 45° so it prints with the hood lid-down
    rim_lip: float = 0.3            # outer drip lip stops this far above the roof (flat_bottom: gasket[1], level with the face)
    rim_foot: tuple[float, float] = (4.9, 1.2)    # flat foot on the bed under the rim's outer edge: width in from the
    #                                 edge, thickness. The skirt and lip alone put 1.7 mm on the bed and the side skirts
    #                                 lifted (owner, 2026-12-21: "2.5 the amount"). Hidden under the skirt, 1.5 over the
    #                                 roof; (0, 0) = no foot
    # pod body: TRACED from the owner's concept render (cad/concept/pod_concept.webp) by cad/tools/trace_concept.py into
    # cad/concept/pod_trace.json; wave_rover_cad/pod_trace.py lofts it (owner, 2026-12-16: "trace it, don't approximate").
    # One scale for every view (0.502 mm/px: ground -> hood top 162.44). One skin of wrap_t everywhere, top included.
    # What is NOT in the trace is set here.
    style: str = "box"              # "box" = the straight-walled hood with the sloped nose (the chosen
    #                                 prototype, owner 2026-12-17); "pod" = the traced concept shell (the pod_* params below)
    pod_corner: float = 10.0        # rear plan corner r (no top view in the render: chosen)
    pod_nose_n: tuple[tuple[float, float], ...] = ((95.0, 8.0), (101.0, 3.0), (120.0, 3.6), (170.0, 3.6))   # (z, n): the
    #                                 front half's plan is the superellipse (x/xf)^n + (y/w)^n = 1. n 3.0 at z 105 and 3.6 at
    #                                 z 120 put both corner vents, as traced in the front AND the side view, on the surface;
    #                                 8 = the boxy skirt under the flare (front view: width 70 -> 56 over z 96..104)
    pod_skirt_clear: tuple[float, float] = (31.0, 85.5)   # between the wheels the side skirt's edge stays above z 85.5 for
    #                                 |x| ≤ 31: the rover's own aluminium side skirt (chassis.side_skirt: y 66..82, z 62..88)
    #                                 is there. It is the dip between the wheels in the concept
    pod_shelf: float = 4.0          # seal wall height above its bottom; from its top a 45° shelf runs out to the skin
    pod_rear_holes: tuple[float, ...] = (0.0, 14.0, 18.0, 0.0, 0.0)   # ⚠️ rear-skirt openings, one per
    #                                 chassis.rear_holes along the cap normal (antenna: its own slot; DC jack; power button
    #                                 with finger room; the SMA caps stay covered). 0 = none
    pod_antenna_clear: float = 1.5  # the SMA antenna's slot: clearance round its base nut, open down to the skirt's edge
    pod_recess: float = 3.0         # depth of the camera-face, vent, side-panel and rear-panel recesses (the skin folds
    #                                 in and stays 1.2). 3 so they read like the concept's shadows (owner's choice 2026-12-17)
    pod_chin: str = "side"          # front bottom edge: "side" = the side view's chin height (z 69.9, owner's choice
    #                                 2026-12-17) with the front view's corners; "front" = the front view's chin (z 57.9)
    pod_rear_apron: bool = True     # rear view's lower panel: the rear skirt carries on down to z 31 between the wheels
    #                                 (traced "rear_low"; owner's choice 2026-12-17). False = the rear edge stops at z ≈ 68
    pod_lamp: str = "fit"           # round light under the face: "fit" = scaled to sit between the chin and the camera
    #                                 face (needed with pod_chin "side"); "traced" = the traced Ø21.6 bezel at z 71; "none"
    pod_turret: tuple[float, float, float] = (60.0, 56.0, 184.0)   # collar round the D500 on its mount: inner Ø at the
    #                                 base (clears the ears r 28.5 and the cable grommet), inner Ø at the top, top z
    #                                 (D500 body top 184.0; the head and its window band 185.6..195.6 stay clear)
    nose: tuple[float, float] = (123.0, 32.0)   # sloped front: height above the ground where the vertical front wall
    #                                 turns back, and x where the slope meets the lid top (ahead of the LiDAR pad, x ≤ 30)
    covers: bool = False            # TPU covers (window plugs, cable grommet, hex-key caps). Off (owner, 2026-12-18): the
    #                                 key holes and the mount's cable slot stay open
    plug: tuple[float, float, float] = (0.05, 3.0, 1.5)   # TPU covers: fit clearance ⚠️ (friction fit), flange, flange t
    # DFR0969 carrier
    carrier: bool = True            # print the carrier (otherwise the holder stands on its stock posts, drilled into the plate)
    carrier_t: float = 3.0          # frame thickness on the plate
    carrier_post_h: float = 8.0     # carrier top -> holder PCB underside (stock posts are 8). The USB-C socket under the PCB is 3.3
    carrier_post_d: float = 8.0     # printed posts under the holder's four Ø3 holes
    carrier_insert_d: float = 4.0   # ⚠️ M3 heat-set insert pilot (M3 × 5 insert)
    carrier_insert_depth: float = 5.5
    carrier_outer: tuple[float, float] = (-56.0, 51.0)    # frame x extent (world); y extent is ±carrier_half_w
    carrier_half_w: float = 29.5     # the slot bolts at |y| 24.5 need 3.25 for their counterbores; plate body edge is 30.2
    carrier_inner: tuple[float, float, float, float] = (-43.0, 38.0, -10.0, 10.0)  # centre window: x0, x1, y0, y1
    carrier_bolt_d: float = 3.4     # M3 clearance
    carrier_bolt_head_d: float = 6.0
    carrier_bolt_head_depth: float = 2.0
    # plate-local (u, v) of the carrier bolts: the Ø3.2 pair at u 13.25 and the middle of the two front slots (EPDXF)
    carrier_bolts_uv: tuple[tuple[float, float], ...] = ((13.25, 17.0), (13.25, -17.0), (-19.465, 24.5), (-19.465, -24.5))
    # point masses (g) of parts the model draws without a density, for the centre-of-mass estimate ⚠️. The UPS module
    # with its cells is put at the cells' centre (most of its mass), not at its PCB
    masses: tuple[tuple[str, float], ...] = (("driver_board", 25.0), ("ups_module_cells", 160.0), ("pi_zero_2w", 11.0),
                                             ("gpio_header", 3.0), ("antenna", 10.0), ("ep_standoffs", 4.0),
                                             ("stack_standoffs", 6.0), ("d500_body", 30.0), ("d500_head", 15.0))


@dataclass
class Payload:
    expansion_plate: bool = False      # WAVE ROVER EP mounting plate
    ep_t: float = 2.0                  # EPDXF side view
    ep_standoff: float = 30.0          # ⚠️ deck top -> plate underside, not in any drawing (must be ≥ 20 to clear the flange)
    ep_flange_drop: float = 21.6       # EPDXF side view
    ep_flange_width: float = 42.2      # EPDXF, across the bend (the flange tapers below it: expansion_plate._FLANGE)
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
    #                                    holes), "stack" (printed deck on standoffs above the DFR0969 on the plate, see Stack) or
    #                                    "auto": stack when the plate and the holder on it are both fitted, else plate, else roof
    d500_x: float = 45.5               # roof: rotation axis, base_footprint. Body rear face (x 26.2) is 2.2 clear of the upside-down Pi
    #                                    Zero (front edge x 23.95); the rear ear (y +8.5) passes beside the Pi (y <= 1.9). The front
    #                                    ear (x 68.9, outer 72.5) and the adapter overhang the deck bend (x 68) by a few mm
    d500_y: float = 0.0
    d500_yaw: float = 90.0             # roof: yaw of the module +u axis (connector face), deg. 90 = connector to the LEFT (+y, plug
    #                                    clear of the Pi), single ear right, side ears front/back: sensor 0° points BACKWARD
    #                                    (laser yaw = 90 + Lidar.zero_deg = 180°). The only orientation that fits ahead of the Pi
    d500_plate_x: float = 26.0         # plate: rotation axis x (y = 0). Front ear inside the plate edge (x 54.0); body 1.5 clear
    #                                    of the M3 heads; over the plate's Ø11 cross cut-out (x 29.1)
    d500_plate_yaw: float = -90.0      # plate: -90 = connector to the right (-y), single ear left, sensor 0° forward (laser yaw 0)


@dataclass
class AS7341Board:
    """Generic AS7341 11-channel spectral breakout (Amazon), the owned board. Not placed on the rover yet (mount not
    chosen, docs/subsystems/sensors/README.md); `cad/as7341.py` builds it on its own.

    Board frame: origin at the mounting hole's centre on the SENSOR face, +z out of the sensor face (the way it looks),
    +y towards the sensor edge, header edge at -y. Looking at the sensor face: SDA on the left (-x), GND on the right.
    Owner photos: docs/images/as7341/owned-board-front.webp (sensor face), owned-board-back.jpg (component side).
    ⚠️ = read off those photos (≈ 31 px/mm on the front photo) or a standard part size, not measured.
    """

    size: tuple[float, float] = (15.0, 20.0)   # x, y. Owner calipers 2026-12-19 (listing drawing: 15 × 19.7)
    pcb_t: float = 1.6              # ⚠️ standard FR-4
    corner_r: float = 1.0           # ⚠️ photo
    hole_d: float = 3.0             # owner calipers 2026-12-19 (M2.5 passes; M3 needs Ø3.2)
    hole_from_header_edge: float = 11.2   # listing drawing; matches the front photo (11.0 ± 0.3)
    hole_x: float = 0.0             # centred left-right (listing drawing)
    # sensor face (+z)
    chip: tuple[float, float, float] = (2.0, 3.1, 1.0)   # AS7341 OLGA-8, x, y, h: datasheet 3.1 × 2 × 1 mm. Long
    #                                 side along y ⚠️ (photo)
    chip_from_top: float = 2.4      # ⚠️ chip centre from the sensor edge (photo: chip top ≈ 0.8 from the edge)
    led: tuple[float, float, float] = (1.25, 2.0, 0.8)   # ⚠️ white SMD LED, 0805 size from the photo, long side along y
    led_dx: float = 2.7             # ⚠️ LED centres either side of the chip (photo ±2.6..2.8)
    # headers: 2.54 mm pitch, short ends soldered on the sensor face, plastic body and long pins on the back (photos)
    pitch: float = 2.54
    row_from_header_edge: float = 1.9   # ⚠️ 4-pin row (SDA SCL VCC GND) centre line from the header edge (photo)
    row_x: float = 0.0              # ⚠️ 4-pin row centred left-right (photo: within 0.4)
    side_x: float = -6.0            # ⚠️ 2-pin (GPIO, INT) column, left of SDA seen from the sensor face (photo)
    side_from_header_edge: float = 4.44  # ⚠️ lower pin of the 2-pin column from the header edge: one pitch above the
    #                                 4-pin row (front photo: pads 2.7 and 5.3 above the row)
    header_body_h: float = 2.5      # standard pin-header plastic body
    pin: tuple[float, float, float] = (0.64, 6.0, 1.0)   # square pin side, length past the body (back), stub past the
    #                                 sensor face incl. solder ⚠️ (photo: clipped, small solder cones)
    solder_d: float = 1.7           # ⚠️ solder cone base Ø on the sensor face
    plug: bool = True               # draw the Dupont housing on the 4 pins (it is on there in the back photo)
    plug_h: float = 14.0            # standard 1-row Dupont housing length; the wires leave its end straight
    # back face (-z): (name, x, y, lx, ly, h) with x, y from the BOARD CENTRE as seen from the sensor face (the back
    # photo mirrored). All ⚠️: read off the back photo, which is taken at a steep angle, and nudged clear of the headers
    back_parts: tuple[tuple[str, float, float, float, float, float], ...] = (
        ("rn_103_a", 5.6, 6.9, 1.6, 3.2, 0.5),    # 4 × 10 k resistor array, marked 103 (I²C pull-ups)
        ("rn_103_b", 5.6, 2.8, 1.6, 3.2, 0.5),
        ("cap_big", 5.6, -2.2, 3.2, 1.6, 1.6),    # 1206-size part, likely the input capacitor
        ("sot23_a", 5.3, -5.0, 2.9, 2.4, 1.1),    # regulator (AP7312-type in the Adafruit ref.)
        ("sot23_b", 2.4, -5.0, 2.9, 2.8, 1.1),    # 6-lead: dual MOSFET level shifter (BSS138-type in the Adafruit ref.)
        ("sot23_c", -1.4, -5.0, 2.9, 2.8, 1.1),
        ("c_0402", -5.1, 5.7, 1.0, 0.5, 0.5),
        ("c_0805_a", -4.6, 3.3, 2.0, 1.25, 0.9),
        ("c_0805_b", -4.6, 1.4, 2.0, 1.25, 0.9),
        ("c_1206", -4.4, -0.6, 3.2, 1.6, 1.2),
        ("c_0805_c", -3.3, -2.9, 2.0, 1.25, 0.9),
    )


@dataclass
class LidPlug:
    """Plug for the hood lid's LiDAR opening, carrying the OLED flat, display up (owner 2026-12-20: keep the opening, no
    LiDAR, "make a plug for it that will hold the oled screen"; facing up; the rear-wall OLED mount stays as it is).
    Built by wave_rover_cad/lid_plug.py, exported by cad/tools/hood_print.py."""

    enabled: bool = True
    lip: tuple[float, float] = (3.0, 1.2)      # rim on the lid's top round the opening: width past the hole, thickness.
    #                                            It stops the plug falling in; the body below it fills the hole flush
    hook: tuple[float, float, float, float] = (8.0, 1.2, 9.0, 1.0)   # snap hooks from the body's edge, down past the lid:
    #                                            width, arm thickness, arm length below the lid, barb. The barb stands 1.0
    #                                            proud of the arm, which sits 0.4 inside the hole's edge, so 0.6 catches
    #                                            under the lid ⚠️; 9 long keeps a 1.0 flex near 2 % strain for PETG
    hook_min_edge: float = 24.0                # a hook at the middle of each straight edge of the opening at least this
    #                                            long, square to it. The opening is the hull of the LiDAR's yawed ears and
    #                                            corners, an irregular octagon: its four long edges are 25.7..27.3. The two
    #                                            19.2 edges by the OLED's left end are left out: a hook there would flex into
    #                                            the board
    barb_gap: float = 0.15                     # barb's top under the lid's underside
    bump_clr: float = 0.5                      # the lip's front edge stops this far (along x) behind the eye bump's
    #                                            sloped back face: 0.35 normal to its 45 deg
    oled_xy: tuple[float, float] = (2.0, 0.0)  # board centre (world x, y), long side across the rover. The board (14 ×
    #                                            46.3) has to pass through the opening, which at its ends (y ±23.1) is only
    #                                            x −12.6..12.6 wide, so the plug drops in from the top with the screen on.
    #                                            Its socket, plug and wire stub hang 19 under it: kept at x > −0.7, ahead of
    #                                            the Pi Zero below (top 143.9)
    oled_gap: float = 4.1                      # PCB display face below the plug's underside: the M2.5 × 6's standoff, as
    #                                            on the rear wall


@dataclass
class HoodSensors:
    """Sensor mounts in the sealed box hood's front piece (wave_rover_cad/hood_sensors.py). Placed and fit-checked against
    this model on 2026-12-19 around the expansion plate as mounted (owner: "work around the plate"). Board frames: a
    across the board, b up its face from the bottom edge, origin on the board's outer face."""

    enabled: bool = True
    clr: float = 0.3                # fit clearance round boards in rails, pockets and the eye cover ⚠️
    bed_fill: float = 5.0           # a mount whose bottom stops within this of the gasket face (the print bed) is filled
    #                                 down to it: the AMG8833 rails ended 0.5 above it and the AS7341 shelf 1.8 (owner,
    #                                 2026-12-21: no supports at the bottom)
    win_margin: float = 0.5         # every sensor window's edge past its field of view, for the ⚠️ part positions on the
    #                                 boards (lens, probe, chip): grow it if a reading shows the shell's edge
    win_bezel: tuple[float, float] = (1.6, 0.6)   # raised frame round every sensor window and the speaker grille (owner
    #                                 2026-12-21: "a slight rim round the holes"): width on the wall, height proud of it; its
    #                                 outer edge chamfered 45° so it prints on the walls. (0, 0) = none
    rail: tuple[float, float, float] = (2.0, 1.2, 1.9)   # card rails: wall, grip over the PCB edge, slot width (PCB 1.6)
    # Board screws: pan heads, self-tapping into printed pilots (owner 2026-12-19: more purchase). Length under the head;
    # thread = length − 1.6 board: × 8 gives 6.4 (over 2 × the diameter), × 6 gives 4.4. Each pilot runs 0.3 past the tip
    # and leaves screw_skin of the wall, so a board on wall bosses sits length − 1.9 behind the wall (the *_gap values)
    screw_len: tuple[tuple[str, float], ...] = (
        ("tof", 6.0),        # M3. × 8 would put the two upper heads into the plate flange behind (0.15 at a 5.4 gap)
        ("amg8833", 8.0),    # M2.5
        ("as7341", 6.0),     # M2.5. The standoff is 5 deep (owner 2026-12-20), so × 6 leaves 1.2 of pilot past the tip
        ("c4001", 8.0),      # M3, past the board's top edge
        ("eyes_top", 9.0),   # M3, the two upper holes (owner 2026-12-20: bosses 1 taller; M3 × 8 still fits, 6.4 thread)
        ("eyes_low", 5.0),   # M3, the two lower holes: eye_s 22 keeps their pilots off the front roof-screw driver paths
        ("oled", 6.0),       # M2.5. × 8 puts the board 6.1 back and its 45° window then reaches the screw pilots
        ("speech", 6.0),     # M3, from inside: 4.4 of thread in the 6.24 boss
    )
    screw_skin: float = 0.6         # wall left past every pilot
    # SEN0628 8×8 ToF (DFRobot dimension drawing). UPSIDE DOWN (probe edge at the bottom): its J1 (PH2.0, 6.4 tall, 14.3..19.8
    # from the probe edge) and plug then sit in the plate flange's camera opening and the cable goes straight back through it
    tof: bool = True
    tof_z: float = 94.0             # probe edge height. J1 at z 108.3..113.8 (flange neck/window half-width ≥ 7.4 there);
    #                                 the tab top (121.5) stays under the knee (123)
    tof_gap: float = 4.1            # PCB outer face behind the wall's inner face: the M3 × 6's boss length (the USB-C on
    #                                 the tab stands 3.2, so it needs no relief in the wall); the upper heads clear the
    #                                 plate flange by 1.45
    tof_board: tuple[float, float, float, float] = (42.0, 22.0, 22.0, 5.5)   # body width, height, USB tab width, height
    tof_holes: tuple[tuple[float, float], ...] = ((17.5, 3.5), (-17.5, 3.5), (17.5, 18.5), (-17.5, 18.5))   # Ø3.1 corner and
    #                                 side holes, (a, b from the probe edge); drawing: 35 apart, 3.5 from the edge, 15 lower
    tof_boss: tuple[float, float, float] = (7.0, 2.7, 4.7)   # boss Ø (flush with the board edge at the 3.5 holes), M3
    #                                 self-tapping pilot Ø, depth from the PCB face (screw_skin of the wall left)
    tof_probe_b: float = 2.3        # ⚠️ VL53L7CX (6.4 × 3.0 × 1.75) centre from the probe edge: drawing puts it at the edge
    tof_tilt: float = 15.0          # the board leans back at the top so it looks this far above horizontal (owner 2026-12-20:
    #                                 level, its four lower rows (-30..0°) all read floor, 0.2 m out to the horizon). It
    #                                 turns about the bottom hole row, so the lower bosses and the chip stay where they were
    #                                 and the top (J1, the USB-C tab) moves back. 15° leaves two rows on the floor, past 0.36 m
    tof_fov: float = 35.0           # probe window's half-angle: VL53L7CX 90° diagonal field of view (35.3° per axis for a
    #                                 square view). The window starts at the module's 6.4 × 3.0 top and flares out at it
    tof_usb: str = "pocket"         # USB-C on the tab: "pocket" (0.6 relief in the wall, only cut if tof_gap is under the
    #                                 plug's 3.2 + clr) or "open" (plug from outside)
    # AMG8833 (owned GY-AMG8833 board, Params.amg8833: 18 × 17.5): rover's left of the ToF, on two screw posts, header
    # edge at the bottom. The lens position comes from Params.amg8833 (wave_rover_cad/amg8833.lens_centre)
    amg: bool = True
    amg_rails: bool = False         # card rails the board slid down into (owner 2026-12-21: removed; the two M2.5 screws
    #                                 into the posts hold it alone). True brings back the rails and their head counterbores
    amg_pos: tuple[float, float] = (41.0, 92.6)     # board centre y, header edge z (92.0 level; 0.6 up so the bare AD0 pin
    #                                 tip, which dips 2.6 as the board leans back 15°, clears the hood sill). Boxed in: inboard edge 0.28 off the
    #                                 hood's front leg, and the outer post's pilot keeps 0.4 of skin where the front
    #                                 corner rounds off (r 6.0 outside; 0.6 everywhere else)
    amg_tilt: float = 15.0          # looks this far above horizontal (owner 2026-12-20: level, half its rows are floor).
    #                                 It turns about the board's bottom edge, which stays where it was: turned about the
    #                                 lens, the bottom came 3.3 forward into the hood's front leg (0.28 off it level). The
    #                                 top, lens and holes go back (lens 3.3, holes 3.9); the window is longer to match
    amg_gap: float = 6.1            # PCB face behind the wall's inner face: the M2.5 × 8's post length (the Grid-EYE package
    #                                 stands 4.3); the side wall's front corner (r 4.8 inside) no longer narrows the space
    amg_fov: float = 30.0           # round window's half-angle: Grid-EYE 60° × 60°. It starts round the lens (Ø3.9 over its
    #                                 2.9 × 2.6 window) at the can's top and flares out at it
    amg_boss: tuple[float, float] = (6.0, 2.1)   # posts from the wall to the board's two Ø3 holes: Ø, M2.5 self-tapping
    #                                 pilot Ø. Each post is cut flat clr off the Grid-EYE can (1.15 of wall left on that
    #                                 side, 1.95 elsewhere). The screws hold (and with amg_rails the rails locate)
    # AS7341: rover's right (mirror of the AMG), facing forward, board from Params.as7341 (header edge at the bottom)
    as7341: bool = True
    as_pos: tuple[float, float] = (-42.5, 93.0)     # board centre y, header edge z
    as_gap: float = 5.0             # sensor face behind the wall's inner face: the standoff's length (owner 2026-12-20:
    #                                 5 deep; was 6.1 for an M2.5 × 8, and at 1.6 the screw had 1.9 of thread).
    #                                 The hole is only 6.4 under the chip, so the window's lower side is cut to clear the
    #                                 standoff: the view reaches as_fov sideways and up but about 20° down
    as_fov: float = 35.0            # window's half-angle over the chip and its two LEDs (design choice: 70° of view)
    as_boss: tuple[float, float] = (5.0, 2.1)       # standoff from the wall to the Ø3 hole: Ø (2 × the screw: any wider
    #                                 and the window's lower side must come up further), M2.5 self-tapping pilot.
    #                                 Not card rails: the 2-pin header and back parts reach within 0.3 of the side edges.
    #                                 M2.5 screw from behind: its Ø4.5 head clears the back parts (nearest at x −2.8, +4.8)
    # C4001 SEN0610 mmWave radar: over the driver plate (it clips the old EP plate and carrier), rover's left, behind the
    # slope, leaning back. Sees through the PETG.
    radar: bool = True
    radar_board: tuple[float, float, float] = (22.0, 30.0, 1.6)   # product page; PCB t ⚠️
    radar_pos: tuple[float, float, float] = (38.5, 40.0, 115.7)   # front face, bottom-edge centre (owner 2026-12-20: 9 lower
    #                                 than the first 124.7, which sat 0.5 above the carrier).
    #                                 3.5 further back than first placed so the 7.3 boss stays inside the slope
    radar_tilt: float = 20.0        # beam above horizontal (the board leans back by as much)
    radar_ledge: bool = False       # ledge under the board's bottom edge, the L's foot (owner 2026-12-21: removed). The
    #                                 side channel's closed bottom end still carries the outer corner, the M3 head clamps
    #                                 the top edge. True brings the ledge back
    radar_back: float = 8.0         # ⚠️ ASSUMED depth behind the PCB (Gravity PH2.0 + plug): measure it
    radar_screw: tuple[float, float] = (4.3, 1.7)   # retaining M3: inboard of the outer edge (its head then clears
    #                                 the side rail by 0.3), its centre above the top
    #                                 edge (shank 0.2 clear of the edge; the pan head clamps 1.0 of the board). The SEN0610's
    #                                 own holes are not known ⚠️: measure them and the screw can go through one instead
    radar_boss: tuple[float, float, float] = (7.0, 2.7, 7.3)   # boss Ø, M3 self-tapping pilot Ø, boss length (M3 × 8
    #                                 across the 1.6 board edge, 6.4 of thread, pilot 0.3 past it, screw_skin left)
    # JD RGB eyes (EZ-Robot "Revolution Eyes" board), on a plinth proud of the nose slope, upright (connector edge down)
    eyes: bool = True
    eye_board: tuple[float, float, float, float] = (66.0, 33.0, 1.6, 1.9)   # owner calipers 2026-12-19: width, height;
    #                                 PCB t ⚠️, 3528 LED height ⚠️. The back is flat except the connector
    eye_s: float = 22.0             # board bottom edge, mm up the slope from the knee (owner 2026-12-20: up 1 from 21 so the
    #                                 lower bosses can go 1 deeper; at 21 their M3 × 5 pilots reach the front roof-screw
    #                                 driver paths, x ≥ 58.5 at y ±28). Higher and the bump eats more of the LiDAR mount's
    #                                 clearance on the lid
    eye_proud: float = 4.0          # board back above the slope's outer face: the 6 deep connector then clears the holder's
    #                                 USB-A (1.6 under the slope skin) by about 0.9
    eye_holes: tuple[float, float, float] = (29.7, 13.2, 5.0)   # ±a, ±b of the four holes from the board centre ⚠️ photo
    #                                 (≈ 3.3 in from each edge); Ø owner calipers
    eye_leds: tuple[float, float, float] = (19.5, 7.7, 7.7)     # ⚠️ photo: eye centres ±a, LED pitch across and up
    eye_led_b: float = 16.9         # ⚠️ photo: middle LED row above the connector edge
    eye_skin: float = 0.6           # PETG left in front of each eye: one smooth sheet, the LEDs glow through it (light
    #                                 filament reads best ⚠️ untested)
    eye_pocket: tuple[float, float] = (20.0, 2.0)   # the one open chamber behind each eye's skin: side, corner radius.
    #                                 The 3 × 3 LEDs span 19.9 × 19.5 with 0.5 round each. It replaced a light tunnel per
    #                                 LED (owner 2026-12-23: the 3 × 3 pit grid has to go), so neighbours now blend
    eye_shade: tuple[float, float, float, float, float] = (12.0, 5.0, 10.5, 1.6, 5.0)   # sun hood round each eye, shaped
    #                                 like a monitor hood (owner's photo 2026-12-23): flat top, a cheek each side, open
    #                                 below. Depth out from the face, the cheeks' depth at their lower end, how far down
    #                                 from the opening's top the front edge runs before it cuts back to that, wall,
    #                                 outer radius of the two top corners (owner 2026-12-23: rounder; the inside follows
    #                                 at radius − wall, and over 5 it starts to cover the corner LEDs). It stands square to the face, which looks 41.7°
    #                                 up: 12 shades about 65 % of the eye from straight above (18, the first try, all of
    #                                 it; owner 2026-12-23: shallower), and any depth hides none of it from a viewer lower
    #                                 than 41.7° above it. Depth 0 = no hoods
    eye_shade_clr: float = 0.5      # the hood's inside stands this far outside the pocket
    eye_conn: tuple[float, float, float, float] = (14.0, 7.0, 6.0, 0.7)   # back connector + side-entry plug envelope:
    #                                 width, height from the bottom edge, depth, centre a. ⚠️ owner: allow 18 for the cable
    eye_wall: float = 1.2           # the bump's walls
    eye_taper: float = 45.0         # the bump's sides slope down to the shell at this angle (owner 2026-12-19: no square
    #                                 edges); hollow inside, so the radar behind the left side looks through 1.2 of PETG
    eye_cover_t: float = 1.2        # the bump's front skin (part of the hood, owner 2026-12-19: no separate cover). It sits
    #                                 9 + 0.3 + screw_skin = 9.9 out from the board's back, so the upper M3 × 9 get 7.4 of
    #                                 thread in their bosses. Between the LEDs' tops and the skin each eye has its own
    #                                 chamber (eye_pocket) with solid PETG round it, so no light crosses to the other eye
    eye_boss: tuple[float, float, float] = (7.0, 2.7, 5.0)   # boss Ø (from the skin onto the board), M3 pilot Ø, unused
    # stock 0.91" OLED (Params.oled, 46.28 × 14): centre of the REAR wall (the rear piece), landscape, display facing back,
    # its +x end (driver end ⚠️) to the rover's right. The front wall has no 14 mm strip left (ToF up to z 116, knee 123)
    oled: bool = True
    oled_z: float = 145.0           # board centre height. Its back (socket, plug, 8 wire stub: 19 deep, to x −43) then
    #                                 passes 3.6 over the holder's cell clips (z 141.3 at x −49.6); its ends (y ±23.1) clear
    #                                 the rear roof-screw driver paths by 1.3
    oled_z_posts: float = 151.5     # board centre with the driver plate (rear_fix "posts"): at 145 it stands in the Pi Zero
    #                                 (top 143.9, back to x −65.7); its bottom edge is now 0.6 over the Pi, its top 2.0 under
    #                                 the lid
    oled_gap: float = 4.1           # PCB display face behind the wall's inner face: the M2.5 × 6's standoff length (the
    #                                 glass stands 1.5)
    oled_boss: tuple[float, float] = (6.0, 2.1)     # standoff Ø, M2.5 self-tapping pilot Ø (the holes are Ø3.0)
    oled_view: float = 45.0         # window's half-angle round the active area (pixels), so the glass border stays hidden.
    #                                 Centred on Params.oled.active_dx, which depends on the driver end ⚠️
    # DFRobot DFR0760 speech synthesis module (Params.speech): front piece's RIGHT side wall (-y), just above the I²C
    # hub's right-angle input plug (owner 2026-12-21), speaker facing out through a grille in the wall, Gravity socket
    # and cable pointing BACK, away from the front (owner 2026-12-21). Long side (37) along x, I2C/UART switch at the top
    # (set it before fitting: it faces the wall), AOP/AON pads at the bottom
    speech: bool = True
    speech_pos: tuple[float, float] = (3.0, 118.0)   # board rear (socket) edge x, bottom edge z. Bottom edge 5.0 over the
    #                                 hub's input plug (top 113.0, x 6.6..16.6); top front corner 1.0 under the nose
    #                                 slope's inner face. The rear edge crosses the seam root (x 0..6): the plug then
    #                                 reaches back to x -1.9 and its wire stubs to -9.9, inside the rear piece, 1.1 clear
    #                                 of the seam lap
    speech_gap: float = 6.24        # board top (speaker) face to the wall's inner face: the boss length (owner
    #                                 2026-12-21). The speaker (4.5 ⚠️) then stands 1.7 off the wall, the socket 1.4
    speech_boss: tuple[float, float] = (6.0, 2.7)   # boss Ø (on the Ø6 pad rings; 0.3 off the speaker), M3 self-
    #                                 tapping pilot Ø
    speech_grille: tuple[float, float, float] = (2.0, 3.2, 17.0)   # grille in the wall over the speaker cone: hole Ø,
    #                                 hex pitch, field Ø (the cone is about Ø16.7) ⚠️ design choice


@dataclass
class AMG8833Board:
    """Generic GY-AMG8833 8×8 thermal IR breakout (Teyleten Robot, Amazon), the owned board. Not placed on the rover yet
    (mount not chosen, docs/subsystems/sensors/README.md); `cad/amg8833.py` builds it on its own.

    Board frame: origin midway between the two mounting holes, on the SENSOR face, +z out of the sensor face (the way
    it looks), +y towards the hole edge, header edge at -y. Looking at the sensor face: VIN on the left (-x), AD0 on
    the right. Owner photos: docs/images/amg8833/owned-board-front.jpg (sensor face), owned-board-back.png (component
    side). ⚠️ = read off those photos and the listing photo, or a standard part size, not measured.
    """

    size: tuple[float, float] = (18.0, 17.5)   # x (header edge), y. Owner calipers 2026-12-19
    pcb_t: float = 1.6              # ⚠️ standard FR-4
    corner_r: float = 1.0           # ⚠️ photo
    hole_d: float = 3.0             # owner calipers 2026-12-19 (M2.5 passes; M3 needs Ø3.2)
    hole_from_side: float = 2.5     # hole centres from the side edges: owner 2026-12-19, 1 mm of board between the
    #                                 edge and the Ø3 hole. Both holes on the corners away from the header (back photo)
    hole_from_top: float = 2.5      # hole centres from the edge opposite the header: owner 2026-12-19, 1 mm edge to hole
    # sensor face (+z): Panasonic Grid-EYE package (hardware/datasheets/AMG8833_GridEYE_Panasonic.pdf p. 5 drawing)
    can: tuple[float, float, float] = (8.0, 11.6, 4.3)   # x, y, h: package 8.0 × 11.6 × 4.3 mm, long side along y
    #                                 (photos: can upright, header at the bottom)
    can_base_h: float = 1.2         # ⚠️ base flange height (drawing side view)
    can_cap: tuple[float, float] = (5.7, 9.5)   # ⚠️ raised cap x, y (drawing, scaled from the 8.0 width)
    can_x: float = 0.0              # ⚠️ centred: it has to be, to fit between the holes
    can_from_top: float = 1.0       # ⚠️ can's top end from the hole edge (front photo ≈ 0.9)
    lens: tuple[float, float] = (2.9, 2.6)   # ⚠️ lens window x, y (drawing)
    lens_from_can_end: float = 3.66  # ⚠️ lens centre from the can's top end (drawing: lens is off-centre)
    # headers: 2.54 mm pitch, short ends soldered on the sensor face, plastic body and long pins on the back (photos)
    pins_order: tuple[str, ...] = ("VIN", "GND", "SCL", "SDA", "INT", "AD0")   # left to right from the sensor face
    #                                 (listing photo silkscreen; front photo shows AD0 at the right)
    pitch: float = 2.54
    row_from_header_edge: float = 1.8   # ⚠️ row centre line from the header edge (front photo)
    header_body_h: float = 2.5      # standard pin-header plastic body
    pin: tuple[float, float, float] = (0.64, 6.0, 1.0)   # square pin side, length past the body (back), stub past the
    #                                 sensor face incl. solder ⚠️
    solder_d: float = 1.7           # ⚠️ solder cone base Ø on the sensor face
    plug: bool = True               # draw the single Dupont housings on the plugged pins (on there in the back photo)
    plugged: tuple[str, ...] = ("VIN", "GND", "SCL", "SDA", "INT")   # ⚠️ back photo: five wires, the pin at the AD0
    #                                 end looks bare. The sensors doc says AD0 is tied to 3.3 V: check which pin is free
    plug_h: float = 14.0            # standard Dupont housing length; the wires leave its end straight
    # back face (-z): (name, x, y, lx, ly, h) with x, y from the BOARD CENTRE as seen from the sensor face (the back
    # photo mirrored). All ⚠️: read off the back photo, which is taken at a steep angle, and kept clear of the headers
    back_parts: tuple[tuple[str, float, float, float, float, float], ...] = (
        ("r_a", 1.5, 2.5, 1.6, 0.8, 0.5),         # 0603 column (pull-ups / dividers)
        ("r_b", 1.5, 0.8, 1.6, 0.8, 0.5),
        ("r_c", 1.5, -0.9, 1.6, 0.8, 0.5),
        ("u_reg", 1.2, -2.7, 2.9, 2.8, 1.1),      # SOT-23-5 3.3 V regulator
        ("c_a", 4.2, -3.0, 2.0, 1.25, 0.9),       # 0805 caps
        ("c_b", 4.2, -4.5, 2.0, 1.25, 0.9),
        ("q_mos", -1.8, -3.5, 2.9, 2.8, 1.1),     # SOT-23-6 dual MOSFET (I²C level shifter)
        ("r_d", -5.3, 1.2, 1.6, 0.8, 0.5),        # 0603 column
        ("r_e", -5.3, -0.3, 1.6, 0.8, 0.5),
        ("r_f", -5.3, -1.8, 1.6, 0.8, 0.5),
        ("r_g", -5.8, -3.6, 1.6, 0.8, 0.5),
    )


@dataclass
class OLEDBoard:
    """Waveshare 0.91" SSD1306 128 × 32 OLED module (the one that comes with the rover, BOM #9), the owned board.
    `cad/oled.py` builds it on its own.

    Board frame: origin midway between the two mounting holes, on the DISPLAY face of the PCB, +z out of the display,
    +x along the long side, +y across it. Looking at the display: the glass's FPC/driver end and the connector are at
    +x ⚠️ (which end is which is not confirmed). Owner photos: docs/images/oled/owned-board-back.webp (component side,
    PH2.0 plug), owned-board-front.jpg (display). ⚠️ = read off those photos (steep angles) or a standard part size.
    """

    size: tuple[float, float] = (46.28, 14.0)   # x, y. Owner calipers 2026-12-19
    pcb_t: float = 1.6              # ⚠️ standard FR-4
    corner_r: float = 1.0           # ⚠️ photo
    hole_d: float = 3.0             # owner calipers 2026-12-19 (M2.5 passes; M3 needs Ø3.2)
    hole_from_end: float = 3.2      # hole centres from the short edges: owner 2026-12-19, 1.7 mm from the board edge to
    #                                 the hole edge (+ radius 1.5). Centred across the board ⚠️ (photos)
    # display face (+z): the glass sits on the PCB, the frame around it reads as a raised black border in the photos
    glass: tuple[float, float, float] = (30.0, 12.0, 1.2)   # x, y owner calipers 2026-12-19; thickness ⚠️ (typical
    #                                 0.91" 128 × 32 panel: 30.0 × 11.5 × 1.2)
    glass_x: float = 0.0            # ⚠️ centred between the holes (front photo)
    tape_t: float = 0.3             # ⚠️ foam tape under the glass
    active: tuple[float, float] = (22.38, 5.58)   # ⚠️ active area of the typical 0.91" 128 × 32 panel
    active_dx: float = -1.8         # ⚠️ active-area centre from the glass centre, away from the driver end
    driver_strip: float = 4.0       # ⚠️ dark band at the glass's +x end (driver IC under the FPC, front photo)
    fpc: tuple[float, float] = (8.0, 0.15)   # ⚠️ flex tail width (y) and thickness, bent from the glass end to the PCB
    # back face (-z): 4-pin PH2.0 socket, pins along x (3V3 at one end, GND at the other: silkscreen in the back photo)
    conn_x: float = 3.5             # ⚠️ socket centre from the origin, seen from the display (back photo: left of
    #                                 centre seen from the back)
    conn_y: float = 0.5             # ⚠️
    conn: tuple[float, float, float] = (9.9, 4.5, 6.0)   # PH2.0 4P top-entry socket (JST B4B-PH-K) body x, y, h ⚠️
    #                                 (top or side entry not confirmed; the wires leave away from the board)
    plug: bool = True               # draw the PHR-4 plug and the wire stubs (it is plugged in on the photos)
    plug_above: float = 3.5         # ⚠️ how far the mated plug stands above the socket
    wire_stub: float = 8.0          # ⚠️ straight wire before the bend; a mount needs this much clear behind the board
    wire_d: float = 1.1             # ⚠️ 26 AWG-ish insulation
    # back face parts: (name, x, y, lx, ly, h), x, y from the BOARD CENTRE as seen from the display (the back photo
    # mirrored). All ⚠️ from the back photo, which is taken at a steep angle
    back_parts: tuple[tuple[str, float, float, float, float, float], ...] = (
        ("u_sot23", 4.0, -4.9, 2.9, 2.4, 1.1),    # 3-lead part below the socket
        ("c_end", 15.0, -2.5, 2.0, 1.25, 0.9),    # 0805 by the logo end
        ("r_col", -11.0, 1.0, 1.6, 8.0, 0.5),     # column of small parts (5 × 0603 or an array)
        ("c_pair_a", -5.0, -4.2, 1.25, 2.0, 0.9), # two 0805s side by side
        ("c_pair_b", -7.2, -4.2, 1.25, 2.0, 0.9),
    )


@dataclass
class I2CHubBoard:
    """Generic blue "I2C Expansion Board" (passive 1-in, 10-out I²C splitter), the owned board. Not placed on the rover
    yet; `cad/i2c_hub.py` builds it on its own.

    Board frame: origin at the board centre on the HEADER face (silkscreen side), +z out of it, +y away from the input
    header, so the right-angle input header is at -y. Looking at the header face with the input header at the bottom:
    GND, VCC, SCL, SDA from left to right (-x to +x) on every row (owner 2026-12-19, silkscreen). The back has only
    solder joints. Owner photos (2026-12-19, in the conversation): header face with Dupont housings on, and the back.
    ⚠️ = read off those photos or a standard part size, not measured.
    """

    size: tuple[float, float] = (21.21, 40.0)   # x, y. Owner calipers 2026-12-19
    pcb_t: float = 1.6              # ⚠️ standard FR-4
    corner_r: float = 0.5           # ⚠️ photo
    hole_d: float = 3.0             # owner 2026-12-19 (M2.5 passes; M3 needs Ø3.2)
    hole_edge: float = 1.5          # owner 2026-12-19: 1.5 mm from the top and side edges, taken as board edge to hole
    #                                 EDGE (centres 3.0 in; the back photo gives ≈ 3.0). Four holes, one per corner (photos)
    ring_d: float = 4.7             # ⚠️ plated ring round each hole, both faces (back photo)
    pins_order: tuple[str, ...] = ("GND", "VCC", "SCL", "SDA")   # -x to +x, input header at the bottom. Owner 2026-12-19
    pitch: float = 2.54
    ports: int = 10                 # rows of 4 straight pins (back photo: 10 × 4 joints)
    # rows are centred on the board along y: 10 port rows, one empty pitch, the input row (back photo: 2 pitches from
    # the last port row to the input row, 11 pitches row 1 to input, margins about equal at both ends)
    input_gap: int = 2              # input row this many pitches below the nearest port row
    header_body_h: float = 2.5      # standard pin-header plastic body
    pin: tuple[float, float, float] = (0.64, 6.0, 1.0)   # square pin side, length above the body, tail past the back
    #                                 incl. solder ⚠️ (back photo: trimmed joints)
    solder_d: float = 1.7           # ⚠️ solder cone base Ø on the back
    # input: 1 × 4 right-angle male header on the header face, pins pointing out past the -y edge (both photos: the tips
    # show past the edge in the back photo)
    ra_body: tuple[float, float] = (1.0, 2.5)    # ⚠️ body's inner face from the input row (outward, -y), body depth
    ra_pin_z: float = 1.27          # ⚠️ horizontal pin centre line above the header face (standard 2.54 body on its side)
    ra_pin_out: float = 6.0         # ⚠️ pin length past the body's outer face
    plug: bool = True               # draw 1 × 4 Dupont housings on the ports in `plugged` (and on the input)
    plugged: tuple[int, ...] = (1, 2, 3, 4, 5, 6)   # ports counted from the input end. Owner 2026-12-19: the six device
    #                                 plugs sit together at the input end, the four empty ports at the far end
    port_devices: tuple[str, ...] = ("AMG8833", "JD RGB Eyes", "C4001 radar", "SEN0628 ToF", "AS7341", "OLED")
    #                                 device on each port in `plugged`, same order. Owner 2026-12-19
    input_plug: bool = True         # 1 × 4 housing on the right-angle input: the P1 lead. Owner 2026-12-19
    plug_h: float = 14.0            # standard Dupont housing length; the wires leave its end straight


@dataclass
class SpeechSynthBoard:
    """DFRobot Gravity: Text to Speech Voice Synthesizer Module (DFR0760), the owned board. Wired to the ESP32 I²C
    bus at 0x40 (owner 2026-12-21). Mounted on the hood front piece's right wall, over the I²C hub's input plug
    (HoodSensors.speech*, wave_rover_cad/hood_sensors.py); `cad/speech_synth.py` builds it on its own.

    Board frame: origin at the board centre on the TOP face (silkscreen side), +z out of it, +y away from the Gravity
    socket (socket edge at -y). Looking at the top face with the socket at the bottom: D/T, C/R, GND, VCC from left to
    right (-x to +x), the I2C/UART slide switch at the left, the AOP/AON pads at the right.

    Source: DFRobot dimension drawing DFR0760_gravity-speech-synthesis-module_dimension_V2.0.pdf (linked from the V2.0
    wiki, but its title block and silkscreen say V1.0, dated 2021-01-05). Outline, holes and PCB thickness are
    dimensioned there. Everything else was measured off the PDF's vector paths, scaled by the dimensioned 25.0 × 30.0
    hole spacing (13.18 pt/mm), so x/y positions are good to about ±0.05 mm. Heights are not in the drawing: ⚠️.
    The owner's board is called v2.2 ⚠️: check the outline against it.
    """

    size: tuple[float, float] = (32.0, 37.0)   # x, y. Drawing (DFRobot's product page says 42 × 32: the drawing wins)
    pcb_t: float = 1.6              # drawing title block
    corner_r: float = 1.75          # drawing vectors (corner arcs Ø3.5)
    hole_d: float = 3.1             # drawing vectors (M3 clearance)
    hole_spacing: tuple[float, float] = (25.0, 30.0)   # x, y, centred. Drawing (dimensioned)
    ring_d: float = 6.0             # drawing vectors: pad ring round each hole (both faces ⚠️)
    # speaker: round, centred in x, Ø23.0 outline on the top silkscreen, 7 × Ø1.0 holes in a hex cluster under its
    # centre, + and − wire pads (Ø2.2) at x ±4.9 on the same line (+ at -x)
    # The can touches the top (+y) board edge (owner 2026-12-21), so it is drawn a little over the Ø23.0 silkscreen
    # outline: 2 × (37/2 − 6.87) = Ø23.26, kept centred over the vent cluster. ⚠️ it may be Ø23 set 0.13 mm higher
    speaker_d: float = 23.26        # owner 2026-12-21: reaches the top edge (silkscreen outline Ø23.0)
    speaker_y: float = 6.87         # drawing vectors (vent cluster centre)
    speaker_h: float = 4.5          # ⚠️ typical 23 mm micro speaker; not in the drawing
    speaker_face: str = "top"       # owner 2026-12-20: on the top face, with the socket and switch
    vent_d: float = 1.0             # drawing vectors
    vent_pitch: float = 1.4         # drawing vectors (hex cluster: centre + 6 round it)
    spk_pad_x: float = 4.9          # drawing vectors, ± from the centre line
    spk_pad_d: float = 2.2          # drawing vectors
    # AOP/AON: two Ø1.5 pads at the right edge (AON above AOP)
    aout_x: float = 14.28           # drawing vectors
    aout_y: tuple[float, float] = (5.15, 7.68)   # AOP, AON. Drawing vectors
    aout_d: float = 1.5             # drawing vectors
    # Gravity socket: 4-pin 2.0 mm side-entry, opening at the -y edge. Outline x ±6.0, y -18.37 .. -10.77 (12.0 × 7.6)
    conn_pins: tuple[str, ...] = ("D/T", "C/R", "GND", "VCC")   # -x to +x, drawing silkscreen
    conn_pitch: float = 2.0         # drawing vectors (pins at x -3, -1, 1, 3)
    conn_x: tuple[float, float] = (-6.0, 6.0)     # drawing vectors
    conn_y: tuple[float, float] = (-18.37, -10.77)   # drawing vectors (open face 0.12 inside the board edge)
    conn_h: float = 4.8             # ⚠️ PH2.0-style side-entry body height; not in the drawing
    plug: bool = True               # draw the Gravity plug in the socket and its wire stubs
    plug_out: float = 5.0           # ⚠️ how far the mated plug stands out past the board edge
    wire_stub: float = 8.0          # ⚠️ straight wire before the bend; a mount needs this much clear past the edge
    wire_d: float = 1.1             # ⚠️
    # I2C/UART slide switch (I2C at -x, UART at +x on the silkscreen): body outline, 3 pads above and 3 below
    switch_x: tuple[float, float] = (-14.38, -7.18)   # drawing vectors
    switch_y: tuple[float, float] = (-8.25, -4.75)    # drawing vectors
    switch_h: float = 1.5           # ⚠️ typical SMD slide switch body
    knob: tuple[float, float, float] = (1.4, 1.15, 1.0)   # x, y from the drawing's filled knob; height above the body ⚠️
    knob_x: tuple[float, float] = (-13.0, -11.5)   # knob centre x at the I2C and UART ends ⚠️ (drawing shows one)
    mode: str = "I2C"               # which way the knob is drawn: "I2C" or "UART"
    # back face (-z): the synthesis chip, amplifier and passives. Not in the drawing: one keep-out slab ⚠️ until the
    # owner's board is looked at
    back_keepout: tuple[float, float, float] = (19.0, 24.0, 2.0)   # x, y, h, centred, clear of the Ø6 hole rings
    #                                 so standoffs can land on them ⚠️


@dataclass
class C4002Board:
    """DFRobot Fermion C4002 24 GHz mmWave presence sensor (SEN0691), the owned board. Not placed on the rover yet
    (role and bus not decided, docs/bom.md); `cad/c4002.py` builds it on its own.

    Board frame: origin at the board centre on the ANTENNA face (the face the radar looks out of), +z out of it, +y
    away from the header edge (header at -y). Looking at the antenna face with the header at the bottom: VIN, GND, RX,
    TX, OUT from -x to +x, the TX patch top right, the RX patch bottom left, the RUN/OUT LEDs right of centre.

    Source: DFRobot publishes no dimension drawing. Everything in x/y was measured off the wiki's pinout render
    (https://wiki.dfrobot.com/SKU_SEN0691_C4002_mmWave_Motion_and_Static_Presence_Module, the 552 × 635 PNG), which is
    a straight top view: the 22 × 26 mm outline (product page) and the 2.54 mm header pitch give the same 27.8 px/mm
    to 0.2 %, so positions are good to about ±0.1 mm. ⚠️ all the same: check against the board. Heights, PCB thickness
    and everything on the back are not published: ⚠️.
    """

    size: tuple[float, float] = (22.0, 26.0)   # x, y. Product page; matches the render
    pcb_t: float = 1.0              # ⚠️ not published (thin radar boards are often 0.8–1.0; the SEN0610 model uses 1.6)
    corner_r: float = 2.0           # render (arc fitted to the outline), concentric with the two holes
    # two mounting holes in the corners at the header edge (none at the top edge)
    hole_d: float = 2.0             # render: 1.8–2.05 between the ring's inner edges, so M2 ⚠️ (an M2 screw passes
    #                                 Ø2.2; drill or ream to Ø2.2 if it binds)
    hole_x: float = 9.0             # ± from the centre line: 2.0 from each side edge (render)
    hole_from_header_edge: float = 2.0   # render
    ring_d: float = 3.6             # render: plated ring, both faces ⚠️ (back not shown)
    # 5-pin header: 2.54 mm pitch, centred (RX on the centre line), between the holes, 1.5 from the edge
    pins: tuple[str, ...] = ("VIN", "GND", "RX", "TX", "OUT")   # -x to +x seen from the antenna face (silkscreen)
    pitch: float = 2.54
    row_from_header_edge: float = 1.5   # render
    pad_d: float = 1.55             # render
    pin_hole_d: float = 1.0         # ⚠️ standard for 0.64 mm square pins (render shows ≈0.6 lit, the rest shaded)
    # header strip: supplied loose. "back" = body on the back, long pins pointing back (the antenna face stays flat for
    # a window); "front" = body on the antenna face; "none" = bare pads
    header: str = "back"
    header_body_h: float = 2.5      # standard pin-header plastic body
    pin: tuple[float, float, float] = (0.64, 6.0, 1.0)   # square pin side, length past the body, stub past the far face
    solder_d: float = 1.5           # solder cone base Ø on the far face
    plug: bool = True               # draw a 1 × 5 Dupont housing on the pins (what a mount must leave room for)
    plug_h: float = 14.0            # standard 1-row Dupont housing length; the wires leave its end straight
    # antenna face (+z): two patch antennas, each on a light keep-out panel in the solder mask. Keep metal and
    # conductive or carbon-filled plastic off them; plain PETG over them is fine (the C4001 sits behind the hood wall)
    tx_panel: tuple[float, float, float, float] = (2.59, 9.51, 3.10, 11.16)    # x0, x1, y0, y1 (render, upper right)
    rx_panel: tuple[float, float, float, float] = (-9.36, -2.63, -7.35, 0.47)  # render, lower left
    tx_patch: tuple[float, float, float, float] = (3.75, 8.57, 4.32, 9.47)     # render: gold patch + feed bar
    rx_patch: tuple[float, float, float, float] = (-8.53, -3.67, -5.98, -0.83)
    # small parts on the antenna face: (name, x, y, lx, ly, h) from the board centre. x/y render; heights ⚠️
    front_parts: tuple[tuple[str, float, float, float, float, float], ...] = (
        ("led_run", 4.43, -3.93, 1.6, 0.8, 0.6),     # red RUN LED (0603)
        ("led_out", 4.42, -6.09, 1.6, 0.8, 0.6),     # red OUT LED (0603)
        ("part_grey", 4.47, -1.52, 2.1, 1.5, 0.9),   # grey body (inductor or crystal ⚠️)
        ("r_run", 1.86, -3.97, 1.4, 0.7, 0.45),      # 0402 pairs left of the LEDs
        ("r_out", 1.86, -6.10, 1.4, 0.7, 0.45),
        ("c_a", 1.86, -0.97, 1.4, 0.7, 0.45),
        ("c_b", 1.86, -2.31, 1.4, 0.7, 0.45),
    )
    # back face (-z): radar SoC, MCU, regulator and passives. Not shown anywhere: one keep-out slab ⚠️ until the owner's
    # board is looked at. Kept inside the holes and clear of the header pads
    back_keepout: tuple[float, float, float, float, float] = (-8.5, 8.5, -8.6, 11.0, 1.5)   # x0, x1, y0, y1, h ⚠️


@dataclass
class DriverPlate:
    """Printed PETG plate on the four brass standoffs in the deck's 86 × 58 expansion-plate holes (Ø2.05, M2.5 tapped).
    It carries the General Driver for Robots, mounted as stock but higher (components DOWN, the 2 × 20 headers' pins UP,
    host header on the right), with the I²C expansion board in front of it. Replaces the stock expansion plate
    (`payload.expansion_plate` is ignored while this is on). Built by wave_rover_cad/driver_plate.py, exported and
    checked by cad/driver_plate.py. Docs: docs/subsystems/controller/driver-plate.md.

    Components-down with the header on the right puts the two USB-C ports on the board's front edge, under it, so the
    I²C board sits just ahead of them (hub_x): a USB-C plug no longer fits straight in (owner 2026-12-20).
    """

    enabled: bool = False
    standoff_h: float = 13.21       # deck top -> plate underside: two brass standoffs stacked, 13.21 total. Owner 2026-12-19
    standoff_af: float = 5.0        # ⚠️ hex across flats (usual for M2.5 brass standoffs: the deck holes are M2.5 tapped)
    # every screw on the plate is M3 × 6 (owner 2026-12-20): ears into the standoffs, board and hub into the posts
    screw_clear: float = 3.4        # M3 clearance through the ears (M3 × 6 down into the standoff's female top: 3 of
    #                                 thread). ⚠️ The deck holes are M2.5 tapped, so the standoff tops may be M2.5 too:
    #                                 an M2.5 screw also passes Ø3.4
    screw_head_d: float = 5.6       # M3 pan head, ISO 7045 (drawn on the ears, the board and the hub)
    screw_head_h: float = 2.4
    t: float = 3.0                  # plate thickness
    body_rear: float = -67.0        # plate body rear end x (world). The front end follows the I²C board: hub_front_margin
    hub_front_margin: float = 4.0   # past the I²C board's front edge
    hub_pad: float = 1.5            # plate margin round the I²C board's outline (where it passes the body's ±body_half_w)
    body_half_w: float = 38.0       # plate body |y|
    ear_r: float = 4.5              # round ear round each standoff (centres at x 6.365 / -51.635, y ±43: deck_holes)
    ear_neck: float = 12.0          # ear width where it joins the body (x)
    corner_r: float = 2.0           # outline and opening corner radius
    # driver board: components down, host header on the rover's right (-y), USB-C ports on the front edge (owner 2026-12-19)
    board_x: float = -33.5          # board centre x: rear edge at -66, just inside the deck's rear bend (-68)
    board_y: float = 0.0
    board_post_h: float = 16.0      # plate top -> component face. Owner 2026-12-20: 10 left the wiring under the board
    #                                 strained, raise 6. (Stock: 10 from the deck underside to the PCB.) Every
    #                                 underside part (up to 12.9) now clears the plate top
    post_d: float = 6.4             # printed posts under the board and hub holes. The board's right USB-C shell is 0.54 off
    #                                 the front-right post at 6.4 (0.24 at 7.0); the pilot leaves a 1.95 wall
    pilot_d: float = 2.5            # ⚠️ M3 screw threads straight into the PETG post (no insert: an M3 insert's Ø4.0-4.2
    #                                 pilot would leave 1.1 of wall in a Ø6.4 post). Open to 2.6-2.7 if it is too stiff
    pilot_depth: float = 6.0        # M3 × 6 through a 1.6 PCB reaches 4.4 into the post: 1.6 spare below the tip
    header_height: float = 14.0     # female 2 × 20 on the host header, from the PCB's top face (stock model's header_height)
    female_header: bool = True      # draw it (payload.pi_zero puts the Pi Zero 2 W upside down on it, as stock)
    # cable opening under the board (x0, x1, y0, y1), minus a pad round each board post: the board's plugs face down
    # into it and their cables drop through to the deck window
    board_opening: tuple[float, float, float, float] = (-60.0, -6.5, -34.0, 33.0)
    post_pad: float = 4.5           # plate kept round each post (radius) where an opening passes it
    # I²C expansion board in front of the driver board, header face up, long side across the rover. Owner 2026-12-20:
    # flipped (hub_turn 0, was 180) so the right-angle input points RIGHT (-y), and slid right until its whole header
    # strip (the six plugs AND the four empty ports' bare pins, 8.5 tall) clears a plug in the ESP32 USB-C (the port
    # beside the TF slot, y -2.1 … 7.4). It now sits in front of the second USB-C (y -16.5 … -6.9: the LiDAR port, no
    # LiDAR fitted)
    # Owner 2026-12-20: I²C board moved back against the driver board and the plate shortened. That gives up the
    # 22 mm of USB-C plug room the first layout left (the ports point straight at the I²C board's rear edge)
    hub_x: float = 11.6             # hub centre: rear edge at x 1.0, 1.1 ahead of the USB-C socket fronts (x -0.1); its
    #                                 headers rise past the driver board's underside, so it cannot tuck under it. Rear
    #                                 posts at x 4.0, 8.5 ahead of the board's front posts (x -4.5)
    hub_turn: float = 0.0           # board turned about z (deg): 0 = input header at -y (board frame), 180 = at +y
    hub_y: float = -19.0            # PCB y -39 … 1: header strip 1.26 clear of an ESP32 USB-C plug overmold (12.2 wide
    #                                 ⚠️, centred on the socket at y 2.65). Input plug end at y -50.5 (deck edge -68),
    #                                 above the right front ear. The plate grows a pad under the board (hub_pad)
    hub_post_h: float = 5.0         # plate top -> hub PCB underside (solder tails ≈ 1.0 below the PCB)
    # window inside the I²C board's four posts, from the hub centre (dx0, dx1, y0, y1). The cable band that was in front
    # of the driver board is gone (owner 2026-12-20)
    hub_window: tuple[float, float, float, float] = (-2.5, 2.5, -12.0, 12.0)   # (dx0, dx1, dy0, dy1) from the hub centre
    esp32_plug: tuple[float, float, float] = (25.0, 12.2, 6.5)   # ⚠️ USB-C plug keep-out in front of the ESP32 port
    #                                 (length, width, height of a typical overmold), centred on the socket


@dataclass
class MotorCard:
    """Printed PETG snap box for the motor card: 4 × CJMCU INA219 (one per motor lead) and the rear TB6612FNG module,
    side by side in ONE flat layer. It lies on the bottom plate under the UPS pack, which hangs 15 mm above the plate
    (electronics.ups_floor_gap), centred between the front and rear motors (owner, 2026-12-21: chosen over a two-layer
    box in the nose). Ears reach the inner hole column of all four motors (x ±39.2, |y| 20.1) and M2 × 8 screws come up
    through the plate into bosses, as the motor shrouds. The box comes off with the bottom plate.
    Built by wave_rover_cad/motor_card.py, exported and checked by cad/motor_card.py.
    Docs: docs/subsystems/drivetrain/motor-card.md. Board sizes: owner calipers 2026-12-21 (bom.md).

    Two printed parts, both flat on the bed without support: tray (floor, walls, ears and bosses, board seats) and lid
    (snaps in, pins hold the boards down). The acrylic insulator sheet comes out: the tray takes its place (on_sheet).
    """

    enabled: bool = False
    on_sheet: bool = False          # True: leave the 1 mm acrylic sheet on the plate and stand the tray on it
    # mounting: bottom-plate holes (chassis.plate_holes), inner column (wheel x - 9.3), row |y| 20.1, all four motors
    post_row_y: float = 20.1
    boss_d: float = 4.4             # round each hole. The motor can is 3.3 from the hole centre: 1.1 clear
    boss_h: float = 7.5             # above the plate (screw side): M2 × 8 through the 2 mm plate reaches 6
    pilot_d: float = 1.7            # M2 self-tapping into PETG, blind from below (as the shroud)
    pilot_depth: float = 6.5
    ear_w: float = 5.0              # floor ear from the box to each boss
    # box
    wall: float = 1.2               # 3 perimeters at 0.4
    floor_t: float = 1.2
    lid_t: float = 1.2
    corner_r: float = 1.0
    board_gap: float = 0.4          # between boards across the rover (y), and to the end walls
    row_gap: float = 4.0            # between the two rows of boards (x): the wire channel across the box
    x_gap: float = 0.5              # boards to the front and rear walls
    # boards (owner calipers 2026-12-21)
    ina: Pt = (25.0, 22.0)          # x (along the header) × y
    ina_holes: Pt = (20.4, 17.4)    # hole centres: Ø2.6, 1 mm of board to the edges ⚠️ reading assumed
    ina_hole_d: float = 2.6
    ina_part_h: float = 3.2         # tallest part above the PCB
    tb: Pt = (20.0, 20.0)
    tb_part_h: float = 3.45
    pcb_t: float = 1.6
    tail: float = 3.0               # pedestals: each board stands this far off the floor, room for the solder joints
    #                                 and for wires to run under it to the channel (owner, 2026-12-21)
    clear: float = 0.5              # tallest part -> lid
    peg_d: float = 2.3              # printed pegs through the Ø2.6 INA219 holes
    pad_d: float = 4.4              # seat pads under the INA219 corners
    # lid: a plug lip inside the front and rear walls, with snap bumps into windows in those walls
    lip_h: float = 2.5
    lip_t: float = 1.0
    lip_clear: float = 0.15
    snap: Pt = (6.0, 0.4)           # bump length × height
    snap_y: float = 29.0            # |y| of the snaps (clear of the exits)
    # wire exits: notches in the top of the front and rear walls, closed by the lid: (wall +1 front / -1 rear, y, width)
    #   side exits at |y| 20 leave a 9 mm wall either side of the rear-centre exit (at 14 the fingers were 3 mm)
    exits: tuple[tuple[int, float, float], ...] = ((1, 20.0, 8.0), (1, -20.0, 8.0), (-1, 20.0, 8.0), (-1, -20.0, 8.0),
                                                   (-1, 0.0, 14.0))
    exit_floor: float = 1.0         # wire exits run down to this height above the floor (wires leave at board-underside level)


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
    stack: Stack = field(default_factory=Stack)
    as7341: AS7341Board = field(default_factory=AS7341Board)
    amg8833: AMG8833Board = field(default_factory=AMG8833Board)
    oled: OLEDBoard = field(default_factory=OLEDBoard)
    i2c_hub: I2CHubBoard = field(default_factory=I2CHubBoard)
    speech: SpeechSynthBoard = field(default_factory=SpeechSynthBoard)
    c4002: C4002Board = field(default_factory=C4002Board)
    sensors: HoodSensors = field(default_factory=HoodSensors)
    lid_plug: LidPlug = field(default_factory=LidPlug)
    driver_plate: DriverPlate = field(default_factory=DriverPlate)
    motor_card: MotorCard = field(default_factory=MotorCard)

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
    # The wheel sits on the motor shaft, so a new track moves the motors with the wheels (gearbox face 18.74 inboard
    # of the wheel centre), unless the gearbox position is given as well.
    if "wheels.track" in keys and "drivetrain.gearbox_outer_y" not in keys:
        p.drivetrain.gearbox_outer_y = p.wheels.track / 2 - GEARBOX_TO_WHEEL
    # The motors sit on the bottom plate at axle height, so a new tyre size raises or lowers the whole body with the
    # axle, unless the body heights are given as well.
    if "wheels.tyre_od" in keys:
        dz = p.wheels.tyre_od / 2 - Wheels.tyre_od / 2
        for k in ("ground_clearance", "deck_height"):
            if f"chassis.{k}" not in keys:
                setattr(p.chassis, k, getattr(p.chassis, k) + dz)
    return p


GEARBOX_TO_WHEEL = 63.34 - 44.6   # wheel centre to the gearbox's outboard face, |y|. Calipers (wheel), STL (gearbox)


def yaml_value(text: str) -> Any:
    import yaml

    return yaml.safe_load(text)


def as_dict(p: Params) -> dict[str, Any]:
    return dataclasses.asdict(p)
