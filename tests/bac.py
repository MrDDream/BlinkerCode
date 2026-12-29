"""Bac à sable des tests, à importer avant tout module de BlinkerCode : le dossier personnel et les réglages deviennent un
dossier jetable. Sans lui, un test qui appelle config.update() réécrirait les vrais réglages de la machine."""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

if any(m.split(".")[0] == "blinkercode" for m in sys.modules):
    raise SystemExit("tests/bac.py doit être importé avant blinkercode")

DIR = Path(tempfile.mkdtemp(prefix="blinkercode-essais-"))
atexit.register(shutil.rmtree, DIR, ignore_errors=True)
(DIR / ".zshrc").touch()  # sans lui, zsh pose ses questions de première ouverture
(DIR / "reglages").mkdir(mode=0o700)
os.environ.update(HOME=str(DIR), BLINKERCODE_DATA=str(DIR / "reglages"), PROJECTS_ROOT=str(DIR / "projets"))
for _k in ("HELMSHELL_DATA", "XDG_CONFIG_HOME", "COOLIFY_URL", "COOLIFY_TOKEN", "DOKPLOY_TOKEN"):
    os.environ.pop(_k, None)
