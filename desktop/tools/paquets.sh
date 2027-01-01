#!/usr/bin/env bash
# Fabrique les paquets Linux (.deb et .rpm) dans out/ : tools/paquets.sh
# Pour essayer une mise à jour : « tools/paquets.sh essai » les fait dans target/essai, avec une clé d'essai et une version 9.0.0 signée par elle.
# Une fois avant : docker build -t blinkercode-linux-build -f tools/Dockerfile.linux tools
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B tools/licences.py --verifie
python3 -B tools/assemble.py
rm -rf target/linux/release/bundle
if [ "${1:-}" = essai ]; then
  o=target/essai; rm -rf $o; mkdir -p $o/neuf
  openssl genpkey -algorithm ed25519 -out $o/cle.pem 2>/dev/null
  key=$(openssl pkey -in $o/cle.pem -pubout -outform DER | tail -c 32 | od -An -tx1 | tr -d ' \n')
  DK_IMAGE=blinkercode-linux-build DK_ARGS="-e CARGO_TARGET_DIR=/work/target/linux -e BLINKERCODE_ESSAI_KEY=$key" tools/dk sh -c "cd app && tauri build && tauri bundle --config '{\"version\":\"9.0.0\"}'"
  for k in deb rpm; do
    for f in target/linux/release/bundle/$k/*.$k; do case $f in *9.0.0*) cp "$f" $o/neuf/BlinkerCode-Linux-v9.0.0.$k;; *) cp "$f" $o/ancien.$k;; esac; done
  done
  python3 -B - $o <<'P'
import json, sys
from pathlib import Path
sys.path.insert(0, "tools")
import signer
o = Path(sys.argv[1])
for f in sorted((o / "neuf").glob("*.[dr][ep][bm]")):
    f.with_name(f.name + ".sig").write_text(json.dumps(signer.sign(f, o / "cle.pem")[0]))
P
  touch core/src/update.rs  # la vraie clé revient à la prochaine compilation
  ls $o $o/neuf; exit
fi
DK_IMAGE=blinkercode-linux-build DK_ARGS="-e CARGO_TARGET_DIR=/work/target/linux" tools/dk sh -c 'cd app && tauri build'
version=$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -1)
mkdir -p out
cp target/linux/release/bundle/deb/*.deb "out/BlinkerCode-Linux-v$version.deb"
cp target/linux/release/bundle/rpm/*.rpm "out/BlinkerCode-Linux-v$version.rpm"
bin=target/linux/release/BlinkerCode
# Compilé avec la vraie clé des mises à jour, pas celle d'un essai
key=$(sed -n 's/^pub const KEY.*None => "\([0-9a-f]\{64\}\)".*/\1/p' core/src/update.rs)
[ ${#key} = 64 ] && LC_ALL=C grep -aq "$key" "$bin" || { echo "ATTENTION : clé des mises à jour absente de $bin"; exit 1; }
# Rien de ce poste ne doit partir dans le programme
for word in "$USER" "$(hostname)" "$HOME"; do
  if LC_ALL=C grep -aqi -e "$word" "$bin"; then echo "ATTENTION : « $word » dans $bin"; exit 1; fi
done
glibc=$(LC_ALL=C grep -aoE 'GLIBC_2\.[0-9]+' "$bin" | sort -uV | tail -1)
[ "$(printf '%s\nGLIBC_2.35\n' "$glibc" | sort -V | tail -1)" = GLIBC_2.35 ] || { echo "ATTENTION : demande $glibc, trop récent pour Ubuntu 22.04"; exit 1; }
sha256sum out/BlinkerCode-Linux-v"$version".*
