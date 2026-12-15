"""Tessellation and a dependency-light preview renderer (numpy + Pillow, per-pixel z-buffer)."""

from __future__ import annotations

import math

import numpy as np
import trimesh
from PIL import Image


def to_mesh(shape, tol: float = 0.05, ang: float = 0.2) -> trimesh.Trimesh:
    verts, tris = shape.tessellate(tol, ang)
    v = np.array([(p.x, p.y, p.z) for p in verts], dtype=float)
    f = np.array(tris, dtype=np.int64).reshape(-1, 3)
    return trimesh.Trimesh(v, f, process=False)


VIEWS = {
    "iso": (35.0, 30.0),    # (azimuth from +x toward +y, elevation), camera looks at the origin
    "iso_rear": (215.0, 30.0),
    "front": (0.0, 0.0),
    "side": (90.0, 0.0),
    "top": (0.0, 90.0),
}


def _camera(az: float, el: float) -> np.ndarray:
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])  # toward the camera
    up = np.array([0.0, 0.0, 1.0]) if abs(el) < 89 else np.array([-1.0, 0.0, 0.0])
    right = np.cross(up, d)
    right /= np.linalg.norm(right)
    up2 = np.cross(d, right)
    return np.stack([right, up2, d])  # rows: screen x, screen y, depth (toward camera)


def _rasterize(T: np.ndarray, W: int, H: int, chunk: int = 20000):
    """Scanline z-buffer. T: (n, 3, 3) screen-space triangles (x, y in pixels, z = depth toward the camera).

    Each triangle is expanded into the pixel rows it spans and, per row, into the pixels between its edges (so long
    thin triangles cost only what they cover). Depth comes from the triangle's plane. Returns (depth, face index)
    per pixel; face -1 = background.
    """
    zbuf = np.full(H * W, -np.inf)
    fbuf = np.full(H * W, -1, dtype=np.int64)
    A, B, C = T[:, 0], T[:, 1], T[:, 2]
    den = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
    good = np.abs(den) > 1e-12
    # depth plane z = A.z + gx (x - A.x) + gy (y - A.y)
    with np.errstate(divide="ignore", invalid="ignore"):
        gx = ((B[:, 2] - A[:, 2]) * (C[:, 1] - A[:, 1]) - (C[:, 2] - A[:, 2]) * (B[:, 1] - A[:, 1])) / den
        gy = ((C[:, 2] - A[:, 2]) * (B[:, 0] - A[:, 0]) - (B[:, 2] - A[:, 2]) * (C[:, 0] - A[:, 0])) / den
    y_lo = np.maximum(np.ceil(T[:, :, 1].min(1) - 0.5), 0).astype(np.int64)
    y_hi = np.minimum(np.floor(T[:, :, 1].max(1) - 0.5), H - 1).astype(np.int64)
    idx_all = np.where(good & (y_hi >= y_lo))[0]
    edges = ((A, B), (B, C), (C, A))
    for i in range(0, len(idx_all), chunk):
        idx = idx_all[i:i + chunk]
        nrow = y_hi[idx] - y_lo[idx] + 1
        tri = np.repeat(idx, nrow)
        start = np.repeat(np.cumsum(nrow) - nrow, nrow)
        row = y_lo[tri] + (np.arange(len(tri)) - start)
        cy = row + 0.5
        xl = np.full(len(tri), np.inf)
        xr = np.full(len(tri), -np.inf)
        for P, Q in edges:
            py, qy, px, qx = P[tri, 1], Q[tri, 1], P[tri, 0], Q[tri, 0]
            hit = ((py - cy) * (qy - cy) <= 0) & (py != qy)
            with np.errstate(divide="ignore", invalid="ignore"):
                x = px + (cy - py) * (qx - px) / (qy - py)
            xl = np.where(hit, np.minimum(xl, x), xl)
            xr = np.where(hit, np.maximum(xr, x), xr)
        x0 = np.maximum(np.ceil(xl - 0.5), 0)
        x1 = np.minimum(np.floor(xr - 0.5), W - 1)
        ok = np.isfinite(x0) & np.isfinite(x1) & (x1 >= x0)
        tri, row, x0, x1, cy = tri[ok], row[ok], x0[ok].astype(np.int64), x1[ok].astype(np.int64), cy[ok]
        npx = x1 - x0 + 1
        t2 = np.repeat(tri, npx)
        st = np.repeat(np.cumsum(npx) - npx, npx)
        px = np.repeat(x0, npx) + (np.arange(len(t2)) - st)
        prow = np.repeat(row, npx)
        z = A[t2, 2] + gx[t2] * (px + 0.5 - A[t2, 0]) + gy[t2] * (prow + 0.5 - A[t2, 1])
        pix = prow * W + px
        order = np.lexsort((-z, pix))                   # per pixel, nearest first
        pix, z, t2 = pix[order], z[order], t2[order]
        first = np.r_[True, pix[1:] != pix[:-1]]
        pix, z, t2 = pix[first], z[first], t2[first]
        better = z > zbuf[pix]
        zbuf[pix[better]] = z[better]
        fbuf[pix[better]] = t2[better]
    return zbuf.reshape(H, W), fbuf.reshape(H, W)


def render(meshes: list[tuple[trimesh.Trimesh, tuple]], path, view: str = "iso", width: int = 1400,
           edges: bool = True, ss: int = 2) -> None:
    """Shaded preview with a real depth buffer, outlines at part and depth edges, 2x supersampled.

    Parts whose colour has alpha < 1 (the acrylic window) are drawn afterwards as one tinted layer over what is behind."""
    R = _camera(*VIEWS[view])
    tris, cols, pid, alpha = [], [], [], []
    for i, (m, c) in enumerate(meshes):
        tris.append(m.vertices[m.faces] @ R.T)
        cols.append(np.repeat(np.array(c[:3])[None, :], len(m.faces), axis=0))
        pid.append(np.full(len(m.faces), i))
        alpha.append(np.full(len(m.faces), c[3] if len(c) > 3 else 1.0))
    T = np.concatenate(tris)
    C = np.concatenate(cols)
    P = np.concatenate(pid)
    A = np.concatenate(alpha)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    light = np.array([0.35, 0.55, 0.75])
    light /= np.linalg.norm(light)
    shade = 0.30 + 0.55 * np.abs(n @ light) + 0.15 * np.abs(n[:, 2])
    lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    pad = 30 * ss
    Wp = width * ss
    s = (Wp - 2 * pad) / max(hi[0] - lo[0], 1e-9)
    Hp = int((hi[1] - lo[1]) * s) + 2 * pad
    S = T.copy()
    S[..., 0] = (T[..., 0] - lo[0]) * s + pad
    S[..., 1] = Hp - ((T[..., 1] - lo[1]) * s + pad)
    opaque = np.where(A >= 1.0)[0]
    clear = np.where(A < 1.0)[0]
    zb, fb = _rasterize(S[opaque], Wp, Hp)
    fb = np.where(fb >= 0, opaque[np.maximum(fb, 0)], -1)
    img = np.full((Hp, Wp, 3), 255.0)
    hit = fb >= 0
    img[hit] = np.clip(C[fb[hit]] * shade[fb[hit], None] * 255, 0, 255)
    if len(clear):
        zt, ft = _rasterize(S[clear], Wp, Hp)
        front = (ft >= 0) & (zt > zb)
        f = clear[ft[front]]
        a = A[f][:, None]
        glass = np.clip(C[f] * (0.6 + 0.8 * shade[f, None]) * 255, 0, 255)
        img[front] = a * glass + (1 - a) * img[front]
        hit_t = front
    if edges:
        part = np.where(hit, P[np.maximum(fb, 0)], -1)
        z = np.where(hit, zb, lo[2] - 1e3)
        if len(clear):                        # outline the window over whatever is behind it
            part = np.where(hit_t, -2 - P[clear[np.maximum(ft, 0)]], part)
            z = np.where(hit_t, zt, z)
        e = np.zeros_like(hit)
        for dy, dx in ((0, 1), (1, 0)):
            pa, pb = part[: Hp - dy, : Wp - dx], part[dy:, dx:]
            za, zz = z[: Hp - dy, : Wp - dx], z[dy:, dx:]
            d = (pa != pb) | (np.abs(za - zz) > 1.5)
            e[: Hp - dy, : Wp - dx] |= d
            e[dy:, dx:] |= d
        img[e] = img[e] * 0.25
    im = Image.fromarray(img.astype(np.uint8))
    im = im.resize((width, Hp // ss), Image.LANCZOS)
    im.save(path)
