"""Update Rover Deck on the Steam Deck from this PC, in one command, over SSH.

    python deck/deploy.py                        # committed files (HEAD) to deck@steamdeck, port 2222
    python deck/deploy.py --working-tree         # also send uncommitted edits to tracked files
    python deck/deploy.py --host 192.168.4.121 --shot scope.png   # and bring back a picture of the SCOPE page
    python deck/deploy.py --make-bootstrap setup.sh               # one-time: setup_ssh.sh with this PC's key in it

It only connects outward (the PC needs no firewall rule) and the Deck needs no sudo: it uses the key-only SSH that
deck/setup_ssh.sh starts on the Deck once. It copies the files the app needs over the folder the Deck's launchers run,
reruns deck/install.sh, fixes the Desktop launcher, and proves the update with a headless frame of the SCOPE page.
The Deck's settings (~/.config/wave-rover/deck.json) are never touched. See docs/guides/rover-deck.md.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Everything rover_deck.py imports (core/wave_rover, local/{gamepad_map,compass,_common}) and installs.
FILES = ["deck", "core/wave_rover", "core/pyproject.toml", "local/_common.py", "local/compass.py",
         "local/gamepad_map.py", "local/requirements-gamepad.txt"]
TAR = "/tmp/rover-deck-deploy.tar"


def git(*args: str, data: bool = False):
    out = subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True)
    return out.stdout if data else out.stdout.decode().strip()


def remote_script(path: str, rev: str) -> str:
    """The bash run on the Deck. `path` empty = the folder the launchers already run (else ~/rover-deck)."""
    return f"""set -euo pipefail
target={path!r}
if [ -z "$target" ]; then
  for f in "$HOME/Desktop/rover-deck.desktop" "$HOME/.local/share/applications/rover-deck.desktop"; do
    p="$(grep -m1 '^Path=' "$f" 2>/dev/null | cut -d= -f2- || true)"
    if [ -n "$p" ] && [ -d "$p/deck" ]; then target="$p"; break; fi
  done
fi
[ -n "$target" ] || target="$HOME/rover-deck"
echo "Deck folder: $target"
mkdir -p "$target"
tar -xf {TAR} -C "$target"
rm -f {TAR}
echo {rev!r} > "$target/.deployed"

if ! bash "$target/deck/install.sh" > /tmp/rover-deck-install.log 2>&1; then
  tail -20 /tmp/rover-deck-install.log; echo "INSTALL FAILED (log: /tmp/rover-deck-install.log)"; exit 1
fi
echo "Installer: ok"
if [ -d "$HOME/Desktop" ]; then
  cp "$HOME/.local/share/applications/rover-deck.desktop" "$HOME/Desktop/rover-deck.desktop"
  chmod +x "$HOME/Desktop/rover-deck.desktop"
  echo "Desktop launcher: points at $target"
fi

cd "$target"
.venv/bin/python -m py_compile deck/*.py
running="$(pgrep -f 'deck/rover_deck.py' || true)"
# A headless frame of the SCOPE page from the demo rover, with a throwaway HOME so the real settings stay untouched.
scratch="$(mktemp -d)"
HOME="$scratch" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout 120 \\
  .venv/bin/python deck/rover_deck.py --demo --shot /tmp/rover-deck-check.png --scenario scope | tail -1
rm -rf "$scratch"
[ -n "$running" ] && echo "NOTE: Rover Deck is open on the Deck. Close it and start it again to load the update."
echo "DEPLOYED {rev}"
"""


def make_bootstrap(out: Path) -> None:
    pub = Path.home() / ".ssh" / "id_ed25519.pub"
    if not pub.exists():
        sys.exit(f"No {pub}. Make a key first: ssh-keygen -t ed25519")
    key = " ".join(pub.read_text().split()[:2]) + " rover-deck-deploy"   # no comment: it may name the user
    text = (ROOT / "deck" / "setup_ssh.sh").read_text().replace('KEY="${1:-}"', f'KEY="${{1:-{key}}}"')
    out.write_bytes(text.replace("\r\n", "\n").encode())
    print(f"Wrote {out}. Get it onto the Deck (LocalSend or a USB stick) and run it there once: bash {out.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Update Rover Deck on the Steam Deck over SSH.")
    ap.add_argument("--host", default=os.environ.get("ROVER_DECK_HOST", "steamdeck"),
                    help="the Deck's name or IP (default: $ROVER_DECK_HOST or steamdeck)")
    ap.add_argument("--port", type=int, default=2222)
    ap.add_argument("--user", default="deck")
    ap.add_argument("--path", default="", help="folder on the Deck (default: the one its launchers run)")
    ap.add_argument("--working-tree", action="store_true", help="include uncommitted edits to tracked files")
    ap.add_argument("--shot", metavar="PNG", help="save the Deck's headless SCOPE frame here")
    ap.add_argument("--make-bootstrap", metavar="SH", help="write the one-time SSH setup script with this PC's key")
    ap.add_argument("--diag", action="store_true", help="no update: run deck/diagnose.sh on the Deck, print the report")
    args = ap.parse_args()

    if args.make_bootstrap:
        make_bootstrap(Path(args.make_bootstrap))
        return
    ssh = ["ssh", "-p", str(args.port), "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
           "-o", "StrictHostKeyChecking=accept-new", f"{args.user}@{args.host}"]
    if args.diag:
        find = remote_script(args.path, "").split("echo \"Deck folder")[0].replace("set -euo pipefail\n", "")
        cmd = find + 'bash "$target/deck/diagnose.sh" --no-wait >/dev/null; cat ~/rover-deck-diag/latest.txt\n'
        sys.exit(subprocess.run(ssh + ["bash -s"], input=cmd.encode()).returncode)

    dirty = git("status", "--porcelain", "--", *FILES).splitlines()
    untracked = [ln for ln in dirty if ln.startswith("??")]
    tree = "HEAD"
    if args.working_tree:
        tree = git("stash", "create") or "HEAD"    # a commit object of the working tree; touches nothing
        if untracked:
            print("New files are NOT sent until you git add them:\n" + "\n".join(untracked), flush=True)
    elif dirty:
        print("Uncommitted changes are NOT sent (add --working-tree to send them):\n" + "\n".join(dirty), flush=True)
    rev = git("rev-parse", "--short", "HEAD") + ("+working-tree" if tree != "HEAD" else "")
    tar = git("archive", "--format=tar", tree, "--", *FILES, data=True)
    print(f"Sending {rev} ({len(tar) // 1024} KB) to {args.user}@{args.host}:{args.port}", flush=True)
    try:
        subprocess.run(ssh + [f"cat > {TAR}"], input=tar, check=True)
        subprocess.run(ssh + ["bash -s"], input=remote_script(args.path, rev).encode(), check=True)
        if args.shot:
            png = subprocess.run(ssh + ["cat /tmp/rover-deck-check.png"], check=True, capture_output=True).stdout
            Path(args.shot).write_bytes(png)
            print(f"Saved the Deck's SCOPE frame to {args.shot}")
    except subprocess.CalledProcessError as e:
        sys.exit(f"Failed ({e.returncode}). If SSH was refused, the Deck needs deck/setup_ssh.sh once "
                 "(python deck/deploy.py --make-bootstrap setup.sh), or check --host.")


if __name__ == "__main__":
    main()
