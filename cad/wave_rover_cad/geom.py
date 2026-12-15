"""Small CadQuery helpers shared by the part builders."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

import cadquery as cq

BIG = 2000.0
SQ2 = math.sqrt(2.0)


def halfspace(point: Sequence[float], normal: Sequence[float], size: float = BIG) -> cq.Solid:
    """Solid filling {q : (q - point) · normal >= 0} (within a large box)."""
    n = cq.Vector(*normal).normalized()
    plane = cq.Plane(origin=cq.Vector(*point), xDir=_perp(n), normal=n)
    return cq.Workplane(plane).rect(size, size).extrude(size).val()


def _perp(n: cq.Vector) -> cq.Vector:
    a = cq.Vector(1, 0, 0) if abs(n.x) < 0.9 else cq.Vector(0, 1, 0)
    return a.cross(n).normalized()


def convex(planes: Iterable[tuple[Sequence[float], Sequence[float]]], size: float = 600.0) -> cq.Solid:
    """Convex polyhedron bounded by planes given as (point, outward normal)."""
    s = cq.Solid.makeBox(size, size, size, cq.Vector(-size / 2, -size / 2, -size / 2))
    for p, n in planes:
        s = s.cut(halfspace(p, n))
    return _solid(s)


def _solid(shape: cq.Shape) -> cq.Shape:
    solids = shape.Solids()
    return solids[0] if len(solids) == 1 else shape


def prism_xz(points: Sequence[tuple[float, float]], y0: float, y1: float) -> cq.Solid:
    """Polygon drawn in the x-z plane, extruded along y from y0 to y1."""
    wp = cq.Workplane("XZ", origin=(0, y1, 0)).polyline(list(points)).close()
    # The XZ workplane normal is -y, so extruding by (y1 - y0) goes from y1 down to y0.
    return wp.extrude(y1 - y0).val()


def prism_xy(points: Sequence[tuple[float, float]], z0: float, z1: float) -> cq.Solid:
    return cq.Workplane("XY", origin=(0, 0, z0)).polyline(list(points)).close().extrude(z1 - z0).val()


def cyl(d: float, h: float, base: Sequence[float], axis: Sequence[float]) -> cq.Solid:
    return cq.Solid.makeCylinder(d / 2, h, cq.Vector(*base), cq.Vector(*axis))


def box(cx: float, cy: float, cz: float, lx: float, ly: float, lz: float) -> cq.Solid:
    return cq.Solid.makeBox(lx, ly, lz, cq.Vector(cx - lx / 2, cy - ly / 2, cz - lz / 2))


def union_all(shapes: Iterable[cq.Shape]) -> cq.Shape:
    shapes = list(shapes)
    out = shapes[0]
    if len(shapes) > 1:
        out = out.fuse(*shapes[1:]).clean()
    return out


def mirror_x(shape: cq.Shape) -> cq.Shape:
    return shape.mirror("YZ")


def mirror_y(shape: cq.Shape) -> cq.Shape:
    return shape.mirror("XZ")


def plane_prism(points: Sequence[tuple[float, float]], origin: Sequence[float], u: Sequence[float],
                v: Sequence[float], d0: float = -5.0, d1: float = 5.0) -> cq.Solid:
    """Polygon drawn in the plane (origin, u, v), extruded along u × v from d0 to d1.

    Used to cut sheet-metal edges square to a sloped panel (a vertical cut on a 45° panel is off by up to t).
    """
    o, uu, vv = cq.Vector(*origin), cq.Vector(*u).normalized(), cq.Vector(*v).normalized()
    n = uu.cross(vv)
    plane = cq.Plane(origin=o + n * d0, xDir=uu, normal=n)
    return cq.Workplane(plane).polyline(list(points)).close().extrude(d1 - d0).val()


def plane_hole(d: float, origin: Sequence[float], u: Sequence[float], v: Sequence[float], flat: float = 0.0,
               depth: float = 5.0) -> cq.Solid:
    """Round hole of diameter d (or a D hole with its flat at v = -flat) square to the plane (origin, u, v)."""
    o, uu, vv = cq.Vector(*origin), cq.Vector(*u).normalized(), cq.Vector(*v).normalized()
    n = uu.cross(vv)
    wp = cq.Workplane(cq.Plane(origin=o - n * depth, xDir=uu, normal=n))
    r = d / 2
    if flat and flat < r:
        a = math.sqrt(r * r - flat * flat)
        wp = wp.moveTo(-a, -flat).threePointArc((0, r), (a, -flat)).close()
    else:
        wp = wp.circle(r)
    return wp.extrude(2 * depth).val()


def countersink(x: float, y: float, z_top: float, d: float, d_sink: float, t: float) -> cq.Shape:
    """Vertical through hole Ø d with a 90° countersink Ø d_sink at the top face z_top."""
    h = (d_sink - d) / 2
    hole = cyl(d, t + 2, (x, y, z_top - t - 1), (0, 0, 1))
    cone = cq.Solid.makeCone(d / 2, d_sink / 2 + 0.1, h + 0.1, cq.Vector(x, y, z_top - h), cq.Vector(0, 0, 1))
    return hole.fuse(cone)
