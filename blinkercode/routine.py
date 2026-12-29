"""Ce que BlinkerCode fait seul, à heure fixe : la sauvegarde chiffrée de la semaine et le résumé du jour."""
import json
import threading
import time
import traceback

from . import config

EVERY = 30
_lock = threading.RLock()
_started = False


def _file():
    return config.DATA_DIR / "routine.json"


def state():
    try:
        d = json.loads(_file().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def note(**values):
    """Retient quand chaque chose a été faite : un redémarrage ne la refait pas."""
    with _lock:
        d = {**state(), **values}
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = _file().with_suffix(".tmp")
        tmp.write_text(json.dumps(d))
        tmp.replace(_file())


def tick(now=None):
    from . import autobackup, digest
    now = now or time.time()
    for part in (autobackup, digest):
        try:
            part.tick(now)
        except Exception:  # noqa: BLE001 — l'une en panne n'empêche pas l'autre
            traceback.print_exc()


def _loop():
    time.sleep(45)
    while True:
        tick()
        time.sleep(EVERY)


def start():
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="blinkercode-routine").start()
