"""PC simulator for the JD RGB Eyes emote engine (firmware/wave_rover/eyes_emote.h, compiled unchanged).

  python firmware/eyes_sim/eyes_sim.py sheet                 contact sheet of all 22 emotes -> out/emotes.png
  python firmware/eyes_sim/eyes_sim.py gif happy             one emote, 12 s -> out/happy.gif  (--seconds, --seed)
  python firmware/eyes_sim/eyes_sim.py gif cycle             all 22 in turn, 4 s each, to see the blends
  python firmware/eyes_sim/eyes_sim.py gif tour              auto emote through a scripted day (long)
  python firmware/eyes_sim/eyes_sim.py timeline              which emote auto picks in the scripted day, and why,
                                                             and the light flashes it fires
  python firmware/eyes_sim/eyes_sim.py flashes               the eight light-flash patterns, level by 40 ms step
  python firmware/eyes_sim/eyes_sim.py stats                 I2C load and how often frames repeat, per emote

What it shows is the LED levels after the firmware's own rounding and write budget. Colours and brightness on a
screen are only a guide to the real LEDs behind the hood: the level-to-brightness curve of the unit is not measured.
See docs/guides/eyes-simulator.md.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "wave_rover" / "eyes_emote.h"
BUILD = HERE / "build"
EXE = BUILD / ("eyes_sim.exe" if os.name == "nt" else "eyes_sim")
OUT = HERE / "out"
TICK_MS = 40
NAMES = ("none calm happy excited love curious thinking scanning focused surprised startled wary frustrated angry "
         "sad sleepy asleep dizzy tired confused determined alarmed sparkle").split()
FLASHES = "pop heartbeat triple swell flicker fade landing twinkle".split()   # light flashes on the AS7341 board's white LEDs
FLASH_MAX_MA = 20


def _find_vcvars() -> Path | None:
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        return None
    out = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                          "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                         capture_output=True, text=True).stdout.strip()
    bat = Path(out) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat" if out else None
    return bat if bat and bat.exists() else None


def build(force: bool = False) -> Path:
    src = HERE / "eyes_sim.cpp"
    if EXE.exists() and not force and EXE.stat().st_mtime >= max(src.stat().st_mtime, ENGINE.stat().st_mtime):
        return EXE
    BUILD.mkdir(exist_ok=True)
    cxx = shutil.which("g++") or shutil.which("clang++")
    vcvars = None if shutil.which("cl") else _find_vcvars()
    if os.name == "nt" and (shutil.which("cl") or vcvars):
        bat = BUILD / "build_msvc.bat"
        prefix = f'@call "{vcvars}" >nul\r\n' if vcvars else ""
        bat.write_text(f'@echo off\r\n{prefix}cl /nologo /std:c++17 /EHsc /O2 /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS '
                       f'"{src}" /Fe:"{EXE}" /Fo:"{BUILD}\\\\"\r\n', encoding="utf-8")
        result = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, cwd=BUILD)
    elif cxx:
        result = subprocess.run([cxx, "-std=c++17", "-O2", "-Wall", str(src), "-o", str(EXE)], capture_output=True, text=True)
    else:
        sys.exit("No C++ compiler found. Install Visual Studio Build Tools (C++ workload) or g++/clang++.")
    if result.returncode != 0:
        sys.stderr.write(result.stdout + result.stderr)
        sys.exit("eyes simulator build failed.")
    return EXE


def run(*args) -> list:
    """Run the harness: a list of (ms, emote id, [18 x (r, g, b) levels 0-7], LEDs written, why, light mA, flash).

    light mA is the current wanted on the AS7341 board's white LEDs (0 = off); flash is the pattern playing or "-"."""
    out = subprocess.run([str(build()), *map(str, args)], capture_output=True, text=True, check=True).stdout
    rows = []
    for line in out.splitlines():
        ms, e, digits, n, ma, flash, why = line.split(None, 6)
        px = [tuple(int(d) for d in digits[3 * i:3 * i + 3]) for i in range(18)]
        rows.append((int(ms), int(e), px, int(n), why, int(ma), flash))
    return rows


def flash_plays(rows: list) -> list:
    """The light flashes in a run: (start s, name, [mA per step]) for each pattern played."""
    plays, cur = [], None
    for r in rows:
        if r[6] == "-":
            cur = None
        elif cur is None or cur[1] != r[6]:
            cur = (r[0] / 1000, r[6], [])
            plays.append(cur)
        if cur is not None:
            cur[2].append(r[5])
    return plays


def emote_id(name: str) -> int:
    if name.isdigit() and 1 <= int(name) < len(NAMES):
        return int(name)
    if name in NAMES[1:]:
        return NAMES.index(name)
    sys.exit(f"emote: 1-{len(NAMES) - 1} or one of {', '.join(NAMES[1:])}")


# ------------------------------------------------------------------ drawing
LED = 22          # LED square, px
PITCH = 28        # LED to LED; EYE_GAP is between the eyes, PAD round a face
EYE_GAP = 22
PAD = 26
FACE_W = 2 * PAD + 6 * PITCH - (PITCH - LED) + EYE_GAP
FACE_H = 2 * PAD + 3 * PITCH - (PITCH - LED)


def level_rgb(c: tuple) -> tuple:
    """Screen colour for LED levels 0-7: a square-root curve, so level 1 is clearly lit, as it is on an LED."""
    return tuple(int(round(255 * (v / 7.0) ** 0.55)) if v else 0 for v in c)


def draw_face(img, px: list, ox: int = 0, oy: int = 0, ma: int = 0) -> None:
    """The two eyes, and between them a white dot for the AS7341 board's LEDs when a light flash is on."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    if ma:
        v = int(round(255 * (ma / FLASH_MAX_MA) ** 0.55))
        cx, cy = ox + FACE_W // 2, oy + FACE_H - PAD // 2
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(v, v, v))
    for i, c in enumerate(px):
        eye, row, col = i // 9, (i % 9) // 3, i % 3
        x = ox + PAD + col * PITCH + eye * (3 * PITCH + EYE_GAP - (PITCH - LED))
        y = oy + PAD + row * PITCH
        d.rectangle([x, y, x + LED - 1, y + LED - 1], fill=(14, 14, 16))
        if any(c):
            d.rounded_rectangle([x, y, x + LED - 1, y + LED - 1], radius=4, fill=level_rgb(c))


def cmd_sheet(args) -> None:
    """One row per emote: frames 0.32 s apart from second 2 on, so each row is a few seconds of that emote."""
    from PIL import Image, ImageDraw, ImageFont
    cols, step, label_w = args.frames, 8, 150
    img = Image.new("RGB", (label_w + cols * FACE_W, (len(NAMES) - 1) * FACE_H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for e in range(1, len(NAMES)):
        rows = run("emote", e, 2 + cols * step * TICK_MS / 1000 + 1, args.seed + e)
        y = (e - 1) * FACE_H
        d.text((8, y + FACE_H // 2 - 10), f"{e} {NAMES[e]}", fill=(200, 200, 200), font=font)
        for k in range(cols):
            draw_face(img, rows[50 + k * step][2], label_w + k * FACE_W, y)
    OUT.mkdir(exist_ok=True)
    path = OUT / "emotes.png"
    img.save(path)
    print(path)


def cmd_gif(args) -> None:
    from PIL import Image
    if args.what == "cycle":
        rows, name = run("cycle", args.each, args.seed), "cycle"
    elif args.what == "tour":
        rows, name = run("tour", args.seed), "tour"
    elif args.what == "idle":
        rows, name = run("idle", args.seconds, args.seed), "idle"
    else:
        e = emote_id(args.what)
        rows, name = run("emote", e, args.seconds, args.seed), NAMES[e]
    frames = []
    for r in rows:
        img = Image.new("RGB", (FACE_W, FACE_H), (0, 0, 0))
        draw_face(img, r[2], ma=r[5])
        frames.append(img)
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{name}.gif"
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=TICK_MS, loop=0, optimize=False)
    print(path)


def cmd_timeline(args) -> None:
    prev, flash = None, "-"
    for ms, e, _, _, why, _, fl in run("tour", args.seed):
        if (e, why) != prev:
            print(f"{ms / 1000:7.1f} s  {NAMES[e]:11s} {why}")
            prev = (e, why)
        if fl != flash and fl != "-":
            print(f"{ms / 1000:7.1f} s      light flash: {fl}")
        flash = fl


def cmd_flashes(args) -> None:
    """One play of each pattern from the stress run: the LED current at each 40 ms step."""
    seen = {}
    for _, name, mas in flash_plays(run("flash", 60, args.seed)):
        seen.setdefault(name, mas)
    for name in FLASHES:
        mas = seen.get(name, [])
        print(f"{name:10s} {len(mas) * TICK_MS / 1000:4.2f} s  mA: {' '.join(f'{m:2d}' for m in mas)}")


def stats(e: int, seconds: float = 300, seed: int = 1) -> dict:
    """I2C load and repetition for one emote held for a while (the first 2 s, the blend in, left out)."""
    rows = run("emote", e, seconds, seed)[50:]
    frames = [tuple(r[2]) for r in rows]
    writes = [r[3] for r in rows]
    win = 50                                         # 2 s windows, 1 s apart
    windows = [tuple(frames[i:i + win]) for i in range(0, len(frames) - win, 25)]
    lit = [sum(max(c) for c in f) for f in frames]
    return {"emote": NAMES[e], "writes_per_s": sum(writes) / (len(rows) * TICK_MS / 1000), "max_writes": max(writes),
            "distinct_frames": len(set(frames)), "frames": len(frames),
            "repeated_2s_windows": len(windows) - len(set(windows)), "windows": len(windows),
            "brightness_levels_used": len({max(c) for f in frames for c in f}), "min_lit": min(lit), "max_lit": max(lit)}


def cmd_stats(args) -> None:
    print(f"{'emote':11s} {'LED writes/s':>12s} {'bus %':>6s} {'distinct frames':>16s} {'2 s windows repeated':>21s} {'levels':>7s}")
    for e in range(1, len(NAMES)):
        s = stats(e, args.seconds, args.seed)
        bus = s["writes_per_s"] * 0.3 / 10           # about 0.3 ms of bus per LED write at 100 kHz
        print(f"{s['emote']:11s} {s['writes_per_s']:12.1f} {bus:6.1f} {s['distinct_frames']:8d} of {s['frames']:5d} "
              f"{s['repeated_2s_windows']:10d} of {s['windows']:4d} {s['brightness_levels_used']:7d}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet"); s.add_argument("--frames", type=int, default=12); s.add_argument("--seed", type=int, default=1)
    s.set_defaults(fn=cmd_sheet)
    g = sub.add_parser("gif"); g.add_argument("what"); g.add_argument("--seconds", type=float, default=12)
    g.add_argument("--each", type=float, default=4); g.add_argument("--seed", type=int, default=1); g.set_defaults(fn=cmd_gif)
    t = sub.add_parser("timeline"); t.add_argument("--seed", type=int, default=1); t.set_defaults(fn=cmd_timeline)
    st = sub.add_parser("stats"); st.add_argument("--seconds", type=float, default=300); st.add_argument("--seed", type=int, default=1)
    st.set_defaults(fn=cmd_stats)
    fl = sub.add_parser("flashes"); fl.add_argument("--seed", type=int, default=1); fl.set_defaults(fn=cmd_flashes)
    sub.add_parser("build").set_defaults(fn=lambda a: print(build(force=True)))
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
