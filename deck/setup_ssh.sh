#!/usr/bin/env bash
# One-time, on the Steam Deck: key-only SSH for the deck user on port 2222, without sudo, so deck/deploy.py on the PC
# can update Rover Deck. It runs as a systemd *user* service, so it starts again at every login (the Deck logs in on boot).
#
#   bash setup_ssh.sh 'ssh-ed25519 AAAA... pc'      # the PC's public key (deck/deploy.py --make-bootstrap embeds it)
#
# Passwords are off: only the listed keys get in. Undo: systemctl --user disable --now sshd-user.service
set -euo pipefail
KEY="${1:-}"
PORT=2222

case "$KEY" in
  ssh-*) ;;
  *) echo "Give the PC's public key (one line starting with ssh-) as the first argument." >&2; exit 1 ;;
esac

mkdir -p ~/.ssh ~/.sshd-user ~/.config/systemd/user
chmod 700 ~/.ssh
body="$(echo "$KEY" | awk '{print $2}')"
grep -qF "$body" ~/.ssh/authorized_keys 2>/dev/null || echo "$KEY" >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
[ -f ~/.sshd-user/host_key ] || ssh-keygen -q -t ed25519 -N '' -f ~/.sshd-user/host_key

cat > ~/.sshd-user/config <<CFG
Port $PORT
HostKey $HOME/.sshd-user/host_key
PidFile $HOME/.sshd-user/sshd.pid
AuthorizedKeysFile $HOME/.ssh/authorized_keys
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
CFG

cat > ~/.config/systemd/user/sshd-user.service <<UNIT
[Unit]
Description=Key-only SSH for the deck user on port $PORT
[Service]
ExecStart=/usr/bin/sshd -D -e -f $HOME/.sshd-user/config
Restart=on-failure
[Install]
WantedBy=default.target
UNIT

systemctl --user daemon-reload
systemctl --user enable --now sshd-user.service
sleep 1
echo "SSH on port $PORT: $(systemctl --user is-active sshd-user.service)"
echo "Address for deck/deploy.py: $(uname -n) / $(ip -4 -o addr 2>/dev/null | awk '$2 != "lo" {sub(/\/.*/, "", $4); print $4; exit}')"
