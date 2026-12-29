"""Le projet s'appelait « Helmshell » jusqu'à la version 0.3 : ce qui a été créé sous ce nom continue de marcher.

Les nouvelles installations n'utilisent que « blinkercode ». Une installation existante garde son dossier de données et ses
services systemd ; ses sessions tmux sont renommées au démarrage."""
import os
from pathlib import Path

OLD = "helmshell"
NEW = "blinkercode"


def adopt_env():
    """HELMSHELL_X (compose.yml, fichier .env, unité systemd déjà en place) → BLINKERCODE_X, qui l'emporte s'il existe."""
    for k in [k for k in os.environ if k.startswith("HELMSHELL_")]:
        os.environ.setdefault("BLINKERCODE_" + k[10:], os.environ.pop(k))


def data_dir():
    """~/.config/blinkercode, ou l'ancien dossier tant que c'est lui qui contient les réglages.
    Même règle dans statusline.py, agy_statusline.py et form_hook.py, qui tournent seuls."""
    base = Path.home() / ".config"
    return base / (OLD if (base / OLD / "config.json").exists() and not (base / NEW / "config.json").exists() else NEW)


def installed_name():
    """Nom des services systemd de cette installation : l'ancien si ses données sont dans l'ancien dossier."""
    from . import config
    return OLD if config.DATA_DIR.name == OLD else NEW


def old_key(key):
    return key.replace("BLINKERCODE_", "HELMSHELL_", 1)


def rename_sessions():
    """Terminaux et sites ouverts avant le changement de nom."""
    from .util import run, tmux_cmd
    try:
        code, out = run(tmux_cmd("list-sessions", "-F", "#{session_name}"), timeout=10)
        for n in out.splitlines() if code == 0 else []:
            if n.startswith(OLD + "-"):
                run(tmux_cmd("rename-session", "-t", "=" + n, NEW + n[len(OLD):]), timeout=10)
    except Exception as e:  # noqa: BLE001 — jamais bloquant au démarrage
        print(f"[tmux] {e}", flush=True)
