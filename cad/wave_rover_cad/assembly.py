"""Builds every part, places it in base_footprint, and returns them as named parts and a cq.Assembly."""

from __future__ import annotations

from dataclasses import dataclass

import cadquery as cq

from . import (battery_holder, chassis, drivetrain, driver_plate, electronics, expansion_plate, hood_sensors, lidar, shroud,
               stack, wheel)
from .geom import mirror_x, mirror_y
from .params import Params

ALU = (0.22, 0.23, 0.25, 1.0)      # dark anodised aluminium
ALU_LIGHT = (0.55, 0.56, 0.58, 1.0)
RUBBER = (0.08, 0.08, 0.08, 1.0)
RIM = (0.30, 0.30, 0.32, 1.0)
STEEL = (0.75, 0.75, 0.78, 1.0)
PCB = (0.10, 0.35, 0.18, 1.0)
PCB_BLUE = (0.12, 0.25, 0.55, 1.0)
PLASTIC = (0.12, 0.12, 0.12, 1.0)
BRASS = (0.78, 0.62, 0.25, 1.0)
ACRYLIC = (0.85, 0.85, 0.90, 0.6)
SMOKED_ACRYLIC = (0.10, 0.11, 0.13, 0.55)   # tinted top window (product photos)


@dataclass
class Part:
    name: str
    shape: cq.Shape
    color: tuple[float, float, float, float]
    group: str            # chassis | wheel | drivetrain | electronics | payload
    density: float = 0.0  # g/cm³, for the rough mass estimate (0 = skip)


WHEEL_NAMES = {(1, 1): "front_left", (1, -1): "front_right", (-1, 1): "rear_left", (-1, -1): "rear_right"}


def wheel_centre(p: Params, sx: int, sy: int) -> tuple[float, float, float]:
    return (sx * p.wheels.wheelbase / 2, sy * p.wheels.track / 2, p.wheels.axle_height)


def wheel_parts(p: Params) -> dict[str, cq.Shape]:
    """Wheel parts at the origin (axle along y, outboard +y)."""
    return {"tyre": wheel.tyre(p), "rim": wheel.rim(p), "screw": wheel.hub_screw(p), "coupler": wheel.coupler(p)}


def build_parts(p: Params) -> tuple[list[Part], dict[str, bool]]:
    parts: list[Part] = []
    info: dict[str, bool] = {}
    al = 2.68  # 5052

    parts.append(Part("upper_shell", chassis.upper_shell(p), ALU, "chassis", al))
    parts.append(Part("top_window", chassis.top_window(p), SMOKED_ACRYLIC, "chassis", 1.19))
    parts.append(Part("tub_web", chassis.tub_web(p), ALU, "chassis", al))
    for s, n in ((1, "left"), (-1, "right")):
        parts.append(Part(f"skirt_{n}", chassis.side_skirt(p, s), ALU, "chassis", al))
        parts.append(Part(f"wall_{n}", chassis.side_wall(p, s), ALU, "chassis", al))
    parts.append(Part("bottom_plate", chassis.bottom_plate(p), ALU, "chassis", al))

    w = wheel_parts(p)
    mot, clamp = drivetrain.motor_parts(p), drivetrain.motor_clamp(p)
    if p.shroud.enabled:  # printed shroud + belly clip replace the stock clamp
        hood, clip = shroud.hood(p), shroud.belly_clip(p)
    if p.shroud.enabled or p.shroud.plug:  # tab-slot plug under each gearbox
        plug = shroud.slot_plug(p)
    for (sx, sy), name in WHEEL_NAMES.items():
        c = wheel_centre(p, sx, sy)
        for key, color, dens in (("tyre", RUBBER, 0.45), ("rim", RIM, 1.2), ("screw", STEEL, 7.8),
                                  ("coupler", BRASS, 8.5)):
            s = w[key] if sy > 0 else mirror_y(w[key])
            parts.append(Part(f"{name}_{key}", s.translate(c), color, "wheel", dens))
        for sub, shape in mot.items():
            m = shape if sy > 0 else mirror_y(shape)
            dens = 1.2 if sub in ("end_cap", "encoder_pcb", "encoder_connector") else 7.8
            parts.append(Part(f"{name}_motor_{sub}", m.translate((c[0], 0, 0)), drivetrain.MOTOR_COLORS[sub], "drivetrain", dens))
        if p.shroud.enabled:
            for key, s, col in (("shroud", hood, shroud.SHROUD_COLOR), ("shroud_clip", clip, shroud.CLIP_COLOR)):
                k = s if sy > 0 else mirror_y(s)
                parts.append(Part(f"{name}_{key}", k.translate((c[0], 0, 0)), col, "drivetrain", shroud.PETG_DENSITY))
        else:
            k = clamp if sy > 0 else mirror_y(clamp)
            parts.append(Part(f"{name}_clamp", k.translate((c[0], 0, 0)), PLASTIC, "drivetrain", 1.2))
        if p.shroud.enabled or p.shroud.plug:
            k = plug if sy > 0 else mirror_y(plug)
            parts.append(Part(f"{name}_slot_plug", k.translate((c[0], 0, 0)), shroud.SHROUD_COLOR, "drivetrain",
                              shroud.PETG_DENSITY))

    on_plate = driver_plate.active(p)   # driver board moved up onto the printed driver plate (components down, as stock)
    if on_plate:
        board, info["driver_board_vendor_step"] = driver_plate.board_parts(p)
    else:
        board, info["driver_board_vendor_step"] = electronics.driver_board_parts(p)
    for name, (shape, color) in board.items():
        parts.append(Part(name, shape, color, "electronics"))
    if on_plate:
        if p.driver_plate.female_header:
            parts.append(Part("gpio_header", driver_plate.female_header(p), PLASTIC, "electronics"))
        parts.append(Part("driver_plate", driver_plate.plate(p), driver_plate.PLATE_C, "payload", driver_plate.PETG_DENSITY))
        parts.append(Part("driver_plate_standoffs", driver_plate.standoffs(p), BRASS, "payload", 8.5))
        parts.append(Part("driver_plate_screws", driver_plate.screws(p), STEEL, "payload"))
        for name, (shape, color) in driver_plate.hub_parts(p).items():
            parts.append(Part(name, shape, color, "payload"))
    else:
        parts.append(Part("gpio_header", electronics.gpio_header(p), PLASTIC, "electronics"))
    ups, info["ups_vendor_step"] = electronics.ups_parts(p)
    for name, (shape, color) in ups.items():
        parts.append(Part(name, shape, color, "electronics"))
    parts.append(Part("ups_insulator", electronics.insulator(p), ACRYLIC, "electronics"))
    parts.append(Part("antenna", electronics.antenna(p), PLASTIC, "electronics"))
    for name, s in electronics.rear_items(p).items():
        parts.append(Part(name, s, PLASTIC if name != "dc_jack" else STEEL, "electronics"))

    if p.payload.expansion_plate and not on_plate:   # the driver plate takes the expansion plate's standoff holes
        parts.append(Part("expansion_plate", expansion_plate.expansion_plate(p), ALU_LIGHT, "payload", al))
        parts.append(Part("ep_standoffs", expansion_plate.ep_standoffs(p), BRASS, "payload"))
    if p.payload.pi_zero:   # upside down on the host header, wherever the board is
        pi = driver_plate.pi_zero(p) if on_plate else electronics.pi_zero(p)
        parts.append(Part("pi_zero_2w", pi, PCB, "payload"))
    if p.payload.dfr0969:
        carrier = stack.carrier_active(p)   # printed carrier: its posts replace the brass ones, no acrylic base
        for name, (shape, color, dens) in battery_holder.holder_parts(p).items():
            if carrier and name in ("dfr0969_posts", "dfr0969_acrylic_base"):
                continue
            parts.append(Part(name, shape, color, "payload", dens))
        if carrier:
            parts.append(Part("dfr0969_carrier", stack.carrier(p), stack.CARRIER_C, "payload", stack.PETG_DENSITY))
    if p.payload.d500:
        for name, (shape, color, dens) in lidar.lidar_parts(p).items():
            parts.append(Part(name, shape, color, "payload", dens))
        if hood_sensors.active(p):   # the boards in the hood's front piece (the mounts are part of the hood)
            for name, (shape, color) in hood_sensors.boards(p).items():
                parts.append(Part(name, shape, color, "payload"))
    return parts, info


def to_assembly(parts: list[Part], name: str = "wave_rover") -> cq.Assembly:
    asm = cq.Assembly(name=name)
    for part in parts:
        asm.add(part.shape, name=part.name, color=cq.Color(*part.color))
    return asm


def mass_estimate(parts: list[Part]) -> dict[str, float]:
    """Grams per group from solid volume × density (sheet metal is accurate; tyres/motors are rough)."""
    out: dict[str, float] = {}
    for part in parts:
        if part.density:
            out[part.group] = out.get(part.group, 0.0) + part.shape.Volume() / 1000.0 * part.density
    return {k: round(v, 1) for k, v in out.items()}
