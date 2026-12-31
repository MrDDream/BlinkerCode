#!/usr/bin/env python3
"""Signe les fichiers d'une version pour que l'application accepte de les installer (core/src/update.rs) : écrit « <fichier>.sig » à côté.

    python3 tools/signer.py BlinkerCode-Windows-v1.2.3.exe BlinkerCode-Linux-v1.2.3.deb BlinkerCode-Linux-v1.2.3.rpm

Clé privée : ~/.config/blinkercode-windows/signature.pem, ou BLINKERCODE_WINDOWS_KEY. La perdre empêche toute mise à jour des
applications déjà installées : il faudrait réinstaller à la main une version qui contient une nouvelle clé."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Première ligne signée : une fiche ne vaut que pour son système (Kind::mark)
MARKS = {"Windows.exe": "BlinkerCode-Windows", "Linux.deb": "BlinkerCode-Linux-deb", "Linux.rpm": "BlinkerCode-Linux-rpm"}
SOURCE = Path(__file__).resolve().parent.parent / "core/src/update.rs"


def sign(exe, key):
    """Fiche signée d'un fichier, et clé publique qui la vérifie."""
    name = re.fullmatch(r"BlinkerCode-(\w+)-v(\d+\.\d+\.\d+)\.(\w+)", exe.name)
    mark = name and MARKS.get(f"{name[1]}.{name[3]}")
    if not mark:
        sys.exit("Nom attendu : BlinkerCode-Windows-v<version>.exe, BlinkerCode-Linux-v<version>.deb ou .rpm")
    sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    with tempfile.NamedTemporaryFile() as f:
        f.write(f"{mark}\n{name[2]}\n{sha}\n".encode())
        f.flush()
        sig = subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(key), "-in", f.name], capture_output=True, check=True).stdout
    public = subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER"], capture_output=True, check=True).stdout[-32:].hex()
    return {"version": name[2], "sha256": sha, "signature": base64.b64encode(sig).decode()}, public


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for exe in map(Path, sys.argv[1:]):
        card, public = sign(exe, Path(os.environ.get("BLINKERCODE_WINDOWS_KEY") or Path.home() / ".config/blinkercode-windows/signature.pem"))
        if f'"{public}"' not in SOURCE.read_text():
            sys.exit("Cette clé n'est pas celle que l'application connaît (core/src/update.rs)")
        exe.with_name(exe.name + ".sig").write_text(json.dumps(card) + "\n")
        print(f"{exe.name}.sig écrit")
