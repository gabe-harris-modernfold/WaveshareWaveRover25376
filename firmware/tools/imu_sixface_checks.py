"""Offline checks on a six-face log from imu_stream_test.py sixface. No serial port needed.

    python firmware/tools/imu_sixface_checks.py firmware/backups/imu-sixface.jsonl

1. Gyro sign and scale on x and y: between still faces, rotate the first face's gravity vector with the integrated gyro
   (dg/dt = -w x g in the body frame) and compare with the next face's measured gravity, for each sign choice and a
   scale grid. Spikes of about 256 counts (firmware F21) are removed first.
2. Magnetometer axis alignment: fit a hard-iron centre over the still segments, then check that the angle between the
   field and gravity (the dip) is the same on every face, for all 24 proper signed axis permutations.
3. Firmware fused r/p/y printed per still segment.
"""
import itertools
import json
import math
import sys

import numpy as np

rows = [json.loads(l) for l in open(sys.argv[1])]
t = np.array([r["t"] for r in rows])
A = np.array([[r["ax"], r["ay"], r["az"]] for r in rows], float)
G = np.array([[r["gx"], r["gy"], r["gz"]] for r in rows], float)
M = np.array([[r["mx"], r["my"], r["mz"]] for r in rows], float)
RP = np.array([[r["r"], r["p"], r["y"]] for r in rows], float)

# Remove the +/-256-count gyro spikes (F21): replace isolated jumps of about 16 deg/s with the neighbours' mean.
for k in range(3):
    g = G[:, k]
    for i in range(1, len(g) - 1):
        if abs(g[i] - g[i - 1]) > 12 and abs(g[i] - g[i + 1]) > 12 and abs(g[i - 1] - g[i + 1]) < 8:
            g[i] = (g[i - 1] + g[i + 1]) / 2

# Still segments: 1 s windows with low accel spread and gyro near zero, merged when consecutive with the same gravity.
win = 25
still = np.zeros(len(rows), bool)
for i in range(0, len(rows) - win):
    w = slice(i, i + win)
    if A[w].std(axis=0).max() < 8 and np.abs(np.median(G[w], axis=0)).max() < 1.5:
        still[w] = True
segs, i = [], 0
while i < len(rows):
    if still[i]:
        j = i
        while j < len(rows) and still[j]:
            j += 1
        if t[j - 1] - t[i] >= 1.0:
            segs.append((i, j))
        i = j
    else:
        i += 1
gyro_bias = np.median(G[still], axis=0)
print(f"{len(segs)} still segments; gyro bias {np.round(gyro_bias, 3)} deg/s")

def unit(v):
    return v / np.linalg.norm(v)

def label(g):
    k = int(np.argmax(np.abs(g)))
    return "xyz"[k] + ("+" if g[k] > 0 else "-")

seg_g = [unit(np.median(A[a:b], axis=0)) for a, b in segs]
seg_m = [np.median(M[a:b], axis=0) for a, b in segs]
seg_rp = [np.median(RP[a:b], axis=0) for a, b in segs]
for (a, b), g, rp in zip(segs, seg_g, seg_rp):
    print(f"  {t[a]:6.1f}-{t[b-1]:6.1f} s  up={label(g)}  g={np.round(g, 3)}  r={rp[0]:7.1f} p={rp[1]:6.1f} y={rp[2]:7.1f}")

# ---- 1. Gyro scale and sign per axis from transitions between still segments ----
# Gravity is fixed in the world, so in the body frame dg/dt = -w x g. Integrate that with scaled gyro and compare.
trans = []
for (a0, b0), (a1, b1) in zip(segs, segs[1:]):
    g0 = unit(np.median(A[a0:b0], axis=0))
    g1 = unit(np.median(A[a1:b1], axis=0))
    angle = math.degrees(math.acos(np.clip(np.dot(g0, g1), -1, 1)))
    if angle > 20:
        trans.append((b0 - 1, a1, g0, g1, angle))
print(f"\n1. Gyro check over {len(trans)} face changes (gravity turned by more than 20 deg)")

def err(k):
    e = []
    for i0, i1, g0, g1, ang in trans:
        gp = g0.copy()
        for i in range(i0, i1):
            w = np.radians(((G[i] + G[i + 1]) / 2 - gyro_bias) * k)
            dt = t[i + 1] - t[i]
            a = np.linalg.norm(w) * dt
            if a > 0:
                u = w / np.linalg.norm(w)
                c, s = math.cos(-a), math.sin(-a)
                gp = gp * c + np.cross(u, gp) * s + u * np.dot(u, gp) * (1 - c)
        e.append(math.degrees(math.acos(np.clip(np.dot(unit(gp), g1), -1, 1))))
    return np.array(e)

for signs in itertools.product((1, -1), repeat=2):
    k = np.array([signs[0], signs[1], 1.0])
    e = err(k)
    print(f"  signs gx {signs[0]:+d} gy {signs[1]:+d}: error per change {np.round(e, 1)}  mean {e.mean():.1f} deg")
# Fit scale on x and y (z barely matters: rotations about gravity do not move g)
best = None
for kx in np.arange(0.85, 1.151, 0.01):
    for ky in np.arange(0.85, 1.151, 0.01):
        e = err(np.array([kx, ky, 1.0]))
        s = float((e ** 2).mean())
        if best is None or s < best[0]:
            best = (s, kx, ky, e)
print(f"  best scale gx {best[1]:.2f}, gy {best[2]:.2f}: rms error {math.sqrt(best[0]):.1f} deg, per change {np.round(best[3], 1)}")
for i0, i1, g0, g1, ang in trans:
    print(f"    {t[i0]:6.1f}->{t[i1]:6.1f} s  {label(g0)} -> {label(g1)}  gravity turned {ang:5.1f} deg")

# ---- 2. Magnetometer axis alignment ----
# Fit hard iron b and radius r over the still segments, then check that the angle between gravity and the field is the
# same on every face. Try all 48 signed axis permutations of the magnetometer and keep the steadiest.
Ms = np.array(seg_m)
Gs = np.array(seg_g)
print(f"\n2. Magnetometer alignment over {len(Ms)} still segments")
def sphere_fit(P):
    Aa = np.c_[2 * P, np.ones(len(P))]
    bb = (P ** 2).sum(1)
    sol = np.linalg.lstsq(Aa, bb, rcond=None)[0]
    c = sol[:3]
    return c, math.sqrt(sol[3] + c @ c)
c, r = sphere_fit(Ms)
print(f"  hard-iron centre {np.round(c, 1)} uT, |B| {r:.1f} uT (no battery fitted: not valid for driving)")
results = []
for perm in itertools.permutations(range(3)):
    for sg in itertools.product((1, -1), repeat=3):
        P = np.array([[sg[j] * (1 if perm[j] == i else 0) for i in range(3)] for j in range(3)])
        if round(np.linalg.det(P)) != 1:
            continue
        Mm = (Ms - c) @ P.T
        dips = [math.degrees(math.asin(np.clip(np.dot(unit(m), -g), -1, 1))) for m, g in zip(Mm, Gs)]
        results.append((np.std(dips), np.mean(dips), perm, sg, dips))
results.sort(key=lambda x: x[0])
for sd, mean, perm, sg, dips in results[:4]:
    names = ["".join(("+" if sg[j] > 0 else "-") + "xyz"[perm[j]]) for j in range(3)]
    print(f"  mag axes as ({', '.join(names)}): dip {mean:5.1f} deg, spread (std) {sd:5.1f} deg  per face {np.round(dips, 1)}")
ident = [x for x in results if x[2] == (0, 1, 2) and x[3] == (1, 1, 1)][0]
print(f"  as-is (+x,+y,+z): dip {ident[1]:5.1f}, spread {ident[0]:5.1f} deg")

# ---- 3. Fused roll/pitch on each face ----
print("\n3. Firmware fused r/p per still segment: see the table above (up=axis pointing up)")
