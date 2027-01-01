#!/usr/bin/env bash
# Mise à jour du paquet .rpm sur Fedora, partie de l'administrateur : ce qu'elle refuse, puis ce qu'elle installe. Après « tools/paquets.sh essai ».
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm -v "$PWD/target/essai:/e:ro" "${FEDORA:-fedora:43}" bash -ec '
  dnf -y -q install /e/ancien.rpm >/dev/null 2>&1
  n=/e/neuf/BlinkerCode-Linux-v9.0.0.rpm; bad=0
  sig=$(sed "s/.*\"signature\": \"\([^\"]*\)\".*/\1/" $n.sig); deb=$(sed "s/.*\"signature\": \"\([^\"]*\)\".*/\1/" ${n%.rpm}.deb.sig)
  v() { rpm -q --qf "%{VERSION}" blinkercode-desktop; }
  was=$(v); (cat $n; echo x) > /tmp/piege.rpm
  no() { what=$1; shift; if "$@" >/tmp/o 2>&1 || [ "$(v)" != "$was" ]; then echo "  ÉCHEC $what : accepté"; bad=1; else echo "  ok   $what : refusé ($(tail -1 /tmp/o))"; fi; }
  no "sans être administrateur" setpriv --reuid=1000 --clear-groups BlinkerCode --install $n 9.0.0 "$sig"
  no "fichier modifié" BlinkerCode --install /tmp/piege.rpm 9.0.0 "$sig"
  no "autre numéro" BlinkerCode --install $n 9.0.1 "$sig"
  no "signature du .deb" BlinkerCode --install ${n%.rpm}.deb 9.0.0 "$deb"
  no "il manque un mot" BlinkerCode --install $n
  if BlinkerCode --install $n 9.0.0 "$sig" && [ "$(v)" = 9.0.0 ]; then echo "  ok   $was → $(v)"; else echo "  ÉCHEC installation"; bad=1; fi
  [ -z "$(ls -d /run/blinkercode-* 2>/dev/null)" ] && echo "  ok   aucun fichier laissé" || { echo "  ÉCHEC fichiers laissés"; bad=1; }
  exit $bad'
