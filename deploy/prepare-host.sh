#!/usr/bin/env bash
# Prépare l'hôte pour BlinkerCode en conteneur (Docker Compose, Coolify, Dokploy) :
# installe et démarre le serveur tmux partagé avec le conteneur (service utilisateur blinkercode-tmux).
# Les sessions Claude et les terminaux tournent ainsi sur l'hôte et survivent aux redémarrages du conteneur.
set -euo pipefail
cd "$(dirname "$0")"

command -v tmux >/dev/null || { echo "tmux est requis : sudo apt install tmux"; exit 1; }

# Installation faite avant le changement de nom (Helmshell) : son service et son dossier restent en place
if [ -f ~/.config/helmshell/config.json ] && [ ! -f ~/.config/blinkercode/config.json ] && systemctl --user is-active --quiet helmshell-tmux 2>/dev/null; then
  mkdir -p ~/.config/helmshell/mobile
  chmod 700 ~/.config/helmshell ~/.config/helmshell/mobile
  echo "OK : installation existante gardée (service helmshell-tmux, dossier ~/.config/helmshell)"
  echo "Dans deploy/.env : BLINKERCODE_CONFIG=.config/helmshell"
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
  echo "OK : serveur tmux de l'hôte prêt ($sock)"
else
  echo "Échec : $sock introuvable. Voir : journalctl --user -u blinkercode-tmux"
  exit 1
fi

if systemctl --user is-active --quiet blinkercode 2>/dev/null; then
  echo "Le service systemd « blinkercode » tourne déjà sur le port 8787 : arrête-le avant de lancer le conteneur :"
  echo "  systemctl --user disable --now blinkercode"
fi

if ! loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q yes; then
  echo
  echo "Important : pour que le serveur tmux démarre au boot sans session ouverte :"
  echo "  sudo loginctl enable-linger $USER"
fi
echo
echo "Tes valeurs pour deploy/.env : BLINKERCODE_HOME=$HOME HOST_USER=$USER HOST_UID=$(id -u) HOST_GID=$(id -g)"
