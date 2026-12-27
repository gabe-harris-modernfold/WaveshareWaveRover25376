"""Build and run the PC checks of plain-C++ firmware files (no board needed).

    python firmware/host_tests/run.py

Uses g++/clang++ when on PATH, else MSVC found through vswhere, like the eyes and OLED simulators.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
TESTS = ["test_log_ring", "test_baud_trial", "test_oled_blank", "test_pickup"]


def _find_vcvars() -> Path | None:
    vswhere = (Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
               / "Microsoft Visual Studio" / "Installer" / "vswhere.exe")
    if not vswhere.exists():
        return None
    out = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                          "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                         capture_output=True, text=True).stdout.strip()
    bat = Path(out) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat" if out else None
    return bat if bat and bat.exists() else None


def build(name: str) -> Path:
    src = HERE / f"{name}.cpp"
    exe = BUILD / (name + (".exe" if os.name == "nt" else ""))
    BUILD.mkdir(exist_ok=True)
    cxx = shutil.which("g++") or shutil.which("clang++")
    vcvars = None if shutil.which("cl") else _find_vcvars()
    if cxx:
        result = subprocess.run([cxx, "-std=c++17", "-O1", "-Wall", "-Wextra", str(src), "-o", str(exe)],
                                capture_output=True, text=True)
    elif os.name == "nt" and (shutil.which("cl") or vcvars):
        bat = BUILD / f"build_{name}.bat"
        prefix = f'@call "{vcvars}" >nul\r\n' if vcvars else ""
        bat.write_text(f'@echo off\r\n{prefix}cl /nologo /std:c++17 /EHsc /O1 /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS '
                       f'"{src}" /Fe:"{exe}" /Fo:"{BUILD}\\\\"\r\n', encoding="utf-8")
        result = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, cwd=BUILD)
    else:
        sys.exit("No C++ compiler found. Install Visual Studio Build Tools (C++ workload) or g++/clang++.")
    if result.returncode != 0:
        sys.stderr.write(result.stdout + result.stderr)
        sys.exit(f"{name}: build failed.")
    return exe


def main() -> int:
    bad = 0
    for name in TESTS:
        out = subprocess.run([str(build(name))], capture_output=True, text=True)
        sys.stdout.write(out.stdout)
        sys.stderr.write(out.stderr)
        bad += out.returncode != 0
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
