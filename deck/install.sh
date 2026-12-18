#!/usr/bin/env bash
# Install Rover Deck on a Steam Deck (SteamOS) or any Linux PC.
# Creates a virtual environment (SteamOS system folders are read-only), installs pygame-ce and pyserial, and writes a
# launcher so "Rover Deck" appears in Steam's "Add a Non-Steam Game" list.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$here"

echo "Creating the virtual environment in $here/.venv"
python3 -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet --only-binary=:all: -r local/requirements-gamepad.txt

apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$apps"
cat > "$apps/rover-deck.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Rover Deck
Comment=Drive the WAVE ROVER with the Steam Deck controls
Exec="$here/.venv/bin/python" "$here/deck/rover_deck.py"
Path=$here
Icon=$here/deck/rover-deck.svg
Terminal=false
Categories=Game;
EOF

echo
echo "Installed. Next, once, in Desktop Mode:"
echo "  1. Open Steam, Games menu, 'Add a Non-Steam Game to My Library'."
echo "  2. Tick 'Rover Deck' and press 'Add Selected Programs'."
echo "  3. Right-click it in the library, Properties, Controller: choose the 'Gamepad' layout."
echo "  4. Switch back to Gaming Mode. Rover Deck is under Non-Steam in your library."
echo
echo "Set the rover address inside the app: press View (the Back button), then the D-pad."
