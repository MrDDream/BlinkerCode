#!/usr/bin/env bash
# Prepares the host for BlinkerCode in a container (Docker Compose, Coolify, Dokploy): installs and starts the tmux
# server shared with the container (user service blinkercode-tmux). Agent sessions and terminals run on the host this
# way, and survive a restart of the container.
set -euo pipefail
cd "$(dirname "$0")"

command -v tmux >/dev/null || { echo "tmux is required: sudo apt install tmux"; exit 1; }

# Installed before the project was renamed (Helmshell): its service and its folder stay in place
if [ -f ~/.config/helmshell/config.json ] && [ ! -f ~/.config/blinkercode/config.json ] && systemctl --user is-active --quiet helmshell-tmux 2>/dev/null; then
  mkdir -p ~/.config/helmshell/mobile
  chmod 700 ~/.config/helmshell ~/.config/helmshell/mobile
  echo "OK: existing installation kept (service helmshell-tmux, folder ~/.config/helmshell)"
  echo "In deploy/.env: BLINKERCODE_CONFIG=.config/helmshell"
  exit 0
fi

mkdir -p ~/.config/systemd/user ~/.config/blinkercode/mobile
chmod 700 ~/.config/blinkercode ~/.config/blinkercode/mobile
cp blinkercode-tmux.service ~/.config/systemd/user/blinkercode-tmux.service
systemctl --user daemon-reload
systemctl --user enable --now blinkercode-tmux
sleep 1

sock="$HOME/.config/blinkercode/tmux.sock"
if [ -S "$sock" ]; then
  echo "OK: the tmux server of the host is ready ($sock)"
else
  echo "Failed: $sock not found. See: journalctl --user -u blinkercode-tmux"
  exit 1
fi

if systemctl --user is-active --quiet blinkercode 2>/dev/null; then
  echo "The systemd service \"blinkercode\" is already running on port 8787. Stop it before starting the container:"
  echo "  systemctl --user disable --now blinkercode"
fi

if ! loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q yes; then
  echo
  echo "Important: to start the tmux server with the machine, without an open session:"
  echo "  sudo loginctl enable-linger $USER"
fi
echo
echo "Your values for deploy/.env: BLINKERCODE_HOME=$HOME HOST_USER=$USER HOST_UID=$(id -u) HOST_GID=$(id -g)"
