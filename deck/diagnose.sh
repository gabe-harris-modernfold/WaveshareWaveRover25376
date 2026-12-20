#!/usr/bin/env bash
# Rover Deck diagnostics, from the "Rover Deck Diagnostics" icon on the Deck's desktop (or over SSH with --no-wait).
# 1. Makes sure the PC can get in: restarts the key-only SSH on port 2222 (deck/setup_ssh.sh) if it is down.
# 2. Writes a report: install, network, the rover's reply, USB serial, controllers, settings, the app's session logs
#    (deck/session_log.py) and recent system warnings, to ~/rover-deck-diag/report-<time>.txt (latest.txt = newest).
# It only reads: the one thing it sends the rover is the feedback request {"T":130}. It never needs sudo.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
py="$here/.venv/bin/python"
cfg="$HOME/.config/wave-rover/deck.json"
logs="${XDG_STATE_HOME:-$HOME/.local/state}/rover-deck/logs"
out="$HOME/rover-deck-diag"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
mkdir -p "$out"
report="$out/report-$(date +%Y%m%d-%H%M%S).txt"
section() { printf '\n===== %s =====\n' "$1"; }
setting() { python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2],''))" "$cfg" "$1" 2>/dev/null; }

ssh_state="$(systemctl --user is-active sshd-user.service 2>/dev/null || true)"
if [ "$ssh_state" != "active" ] && systemctl --user cat sshd-user.service >/dev/null 2>&1; then
  systemctl --user restart sshd-user.service 2>/dev/null
  sleep 1
  ssh_state="restarted, now $(systemctl --user is-active sshd-user.service 2>/dev/null)"
fi
host="$(setting host)"; port="$(setting serial_port)"

{
  section "When and what"
  date; uname -n
  grep -E '^(PRETTY_NAME|VERSION_ID|BUILD_ID)=' /etc/os-release
  uptime
  echo "Deck battery: $(cat /sys/class/power_supply/BAT1/capacity 2>/dev/null)% $(cat /sys/class/power_supply/BAT1/status 2>/dev/null)"

  section "Install"
  echo "folder: $here"
  echo "deployed: $(cat "$here/.deployed" 2>/dev/null || echo unknown)"
  grep -H -m1 '^Exec=' "$HOME/.local/share/applications/rover-deck.desktop" "$HOME/Desktop/rover-deck.desktop" 2>&1
  "$py" -c "import sys, pygame, serial, numpy; print('python', sys.version.split()[0], '| pygame', pygame.version.ver, '| pyserial', serial.__version__, '| numpy', numpy.__version__)" 2>&1
  "$py" -m py_compile "$here"/deck/*.py 2>&1 && echo "app files compile: ok"
  echo "running: $(pgrep -af 'deck/rover_deck.py' | grep -v pgrep || echo 'not running')"

  section "Remote access (PC -> Deck SSH, port 2222)"
  echo "sshd-user: $ssh_state, $(systemctl --user is-enabled sshd-user.service 2>/dev/null || echo 'not set up')"
  ss -ltn 2>/dev/null | grep -E ':2222\b' || echo "nothing listening on 2222"

  section "Network"
  ip -brief addr 2>&1
  ip route 2>&1 | head -5
  nmcli -t -f ACTIVE,SSID,SIGNAL,FREQ dev wifi 2>/dev/null | grep '^yes' || echo "Wi-Fi: not connected (or nmcli missing)"

  section "Rover (deck.json host=${host:-none} serial_port=${port:-none})"
  if [ -n "$host" ]; then
    ping -c 3 -W 1 "$host" 2>&1 | tail -3
    echo "HTTP feedback request:"
    curl -sS -m 4 -G --data-urlencode 'json={"T":130}' "http://$host/js" 2>&1 | head -c 1500; echo
  fi

  section "USB serial"
  ls -l /dev/ttyUSB* /dev/ttyACM* 2>&1
  echo "groups: $(id -nG)"
  command -v lsusb >/dev/null && lsusb

  section "Controllers seen by pygame"
  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$py" -c "
import pygame; pygame.init(); pygame.joystick.init()
n = pygame.joystick.get_count(); print(n, 'controller(s)')
for i in range(n):
    j = pygame.joystick.Joystick(i); print(' ', i, j.get_name(), j.get_guid(), 'axes', j.get_numaxes(), 'buttons', j.get_numbuttons())
" 2>&1 | grep -v '^pygame-ce'

  section "Settings ($cfg)"
  cat "$cfg" 2>&1

  section "App session logs ($logs)"
  ls -lt "$logs" 2>&1 | head -12
  for f in $(ls -t "$logs"/rover-deck-*.log 2>/dev/null | head -3); do
    printf '\n--- %s (crashes and errors) ---\n' "$(basename "$f")"
    grep -nE 'CRASH|Traceback|Fatal Python|err |Error' "$f" | head -40
  done
  newest="$(ls -t "$logs"/rover-deck-*.log 2>/dev/null | head -1)"
  [ -n "$newest" ] && { printf '\n--- newest log, last 120 lines ---\n'; tail -120 "$newest"; }

  section "System errors (last 2 hours)"
  journalctl --user --since -2h -p err --no-pager 2>&1 | grep -v plasma-discover | tail -30
  journalctl -k --since -2h -p err --no-pager 2>&1 | tail -20
} > "$report" 2>&1

ln -sf "$(basename "$report")" "$out/latest.txt"
ls -t "$out"/report-*.txt 2>/dev/null | tail -n +21 | xargs -r rm -f    # keep 20 reports

echo "Rover Deck diagnostics"
echo "  report: $report"
echo "  SSH for the PC (port 2222): $ssh_state"
echo "  rover at ${host:-?}: $(grep -q ' 0% packet loss' "$report" && echo answers ping || echo 'no ping reply')"
echo "  crash lines in recent logs: $(grep -cE 'CRASH|Fatal Python' "$report")"
echo
echo "Tell Claude: \"diagnostics are on the Deck\". It reads ~/rover-deck-diag/latest.txt over SSH."
if [ "${1:-}" != "--no-wait" ]; then
  read -rp "Press Enter to close. " _ || true
fi
