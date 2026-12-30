#!/usr/bin/env bash
# Fabrique l'installeur Windows dans out/ : tools/installeur.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B tools/licences.py --verifie
python3 -B tools/assemble.py
DK_ARGS="-e CARGO_TARGET_DIR=/work/target/win" tools/dk sh -c 'cd app && tauri build --runner cargo-xwin --target x86_64-pc-windows-msvc --bundles nsis'
mkdir -p out
cp target/win/x86_64-pc-windows-msvc/release/bundle/nsis/*-setup.exe out/
# Rien de ce poste ne doit partir dans le programme
for f in out/*-setup.exe target/win/x86_64-pc-windows-msvc/release/BlinkerCode.exe; do
  for word in "$USER" "$(hostname)" "$HOME"; do
    if LC_ALL=C grep -aqi -e "$word" "$f" || LC_ALL=C grep -aqi -e "$(printf '%s' "$word" | sed 's/./&\\x00/g')" "$f" 2>/dev/null; then echo "ATTENTION : « $word » dans $f"; exit 1; fi
  done
done
sha256sum out/*-setup.exe
