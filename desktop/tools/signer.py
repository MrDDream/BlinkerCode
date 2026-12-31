#!/usr/bin/env python3
"""Signe un installeur pour que l'application Windows accepte de l'installer (core/src/update.rs) : écrit « <fichier>.sig » à côté.

    python3 tools/signer.py BlinkerCode-Windows-v1.2.3.exe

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

SOURCE = Path(__file__).resolve().parent.parent / "core/src/update.rs"


def sign(exe, key):
    """Fiche signée d'un installeur, et clé publique qui la vérifie."""
    version = re.fullmatch(r"BlinkerCode-Windows-v(\d+\.\d+\.\d+)\.exe", exe.name)
    if not version:
        sys.exit("Nom attendu : BlinkerCode-Windows-v<version>.exe")
    sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    with tempfile.NamedTemporaryFile() as f:
        f.write(f"BlinkerCode-Windows\n{version[1]}\n{sha}\n".encode())
        f.flush()
        sig = subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(key), "-in", f.name], capture_output=True, check=True).stdout
    public = subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER"], capture_output=True, check=True).stdout[-32:].hex()
    return {"version": version[1], "sha256": sha, "signature": base64.b64encode(sig).decode()}, public


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    exe = Path(sys.argv[1])
    card, public = sign(exe, Path(os.environ.get("BLINKERCODE_WINDOWS_KEY") or Path.home() / ".config/blinkercode-windows/signature.pem"))
    if f'"{public}"' not in SOURCE.read_text():
        sys.exit("Cette clé n'est pas celle que l'application connaît (core/src/update.rs)")
    exe.with_name(exe.name + ".sig").write_text(json.dumps(card) + "\n")
    print(f"{exe.name}.sig écrit")
