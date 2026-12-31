"""Version de l'application Windows proposée aux PC : l'installeur le plus récent du dossier « app » des données.

BlinkerCode y met celui de sa propre version, pris dans la release GitHub quand un PC le demande. Sa fiche (« .sig ») donne le
numéro, l'empreinte et la signature. Seule l'application contrôle la signature, avec la clé publique qu'elle contient : un serveur
piraté ne peut donc rien lui faire installer. Ici, seule l'empreinte est vérifiée (téléchargement complet)."""
import hashlib
import json
import os
import re
import sys
import threading
import time

from . import __version__, config, mobile_app, updates

NAME_RE = re.compile(r"BlinkerCode-Windows-v(\d+)\.(\d+)\.(\d+)\.exe")
_lock = threading.Lock()
_state = {"after": 0.0, "busy": False}


def _card(f):
    """Fiche d'un installeur, ou None si elle manque, est abîmée ou parle d'un autre fichier."""
    try:
        d = json.loads(f.with_name(f.name + ".sig").read_text()[:2000])
        ok = f"BlinkerCode-Windows-v{d['version']}.exe" == f.name and re.fullmatch(r"[0-9a-f]{64}", d["sha256"]) and re.fullmatch(r"[A-Za-z0-9+/]{86}==", d["signature"])
        return {k: d[k] for k in ("version", "sha256", "signature")} if ok else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _files():
    """[(version, fichier, fiche)] du dossier « app »."""
    try:
        found = [(m, f) for f in (config.DATA_DIR / "app").iterdir() for m in [NAME_RE.fullmatch(f.name)] if m and f.is_file()]
    except OSError:
        return []
    return [(tuple(int(x) for x in m.groups()), f, c) for m, f in found for c in [_card(f)] if c]


def latest():
    """(fiche, fichier) ou (None, None)."""
    found = _files()
    if not found:
        return None, None
    _v, f, card = max(found, key=lambda x: x[0])
    return card, f


def info():
    card, f = latest()
    out = {"version": "", "size": 0, "sha256": "", "signature": "", "pending": _state["busy"]}
    return {**out, **card, "size": f.stat().st_size} if card else out


def fetch():
    """Récupère l'installeur de cette version s'il manque, puis retire les précédents. Vrai si le dossier a changé."""
    want = updates.parse_version(__version__)[0]
    with _lock:
        if any(v >= want for v, _f, _c in _files()):
            return False
        folder = config.DATA_DIR / "app"
        folder.mkdir(parents=True, exist_ok=True)
        name = f"BlinkerCode-Windows-v{'.'.join(map(str, want))}.exe"
        tmp, sig = folder / (name + ".tmp"), folder / (name + ".sig")
        try:
            mobile_app._download(f"{mobile_app.DOWNLOADS}/v{__version__}/{name}.sig", sig)
            card = _card(folder / name)
            if not card:
                raise ValueError("signature")
            mobile_app._download(f"{mobile_app.DOWNLOADS}/v{__version__}/{name}", tmp)
            h = hashlib.sha256()
            with open(tmp, "rb") as fh:
                while part := fh.read(1024 * 1024):
                    h.update(part)
            if h.hexdigest() != card["sha256"]:
                raise ValueError("sha256")
            os.replace(tmp, folder / name)
        finally:
            tmp.unlink(missing_ok=True)
            if not (folder / name).exists():
                sig.unlink(missing_ok=True)
        for v, f, _c in _files():
            if v < want:
                f.unlink(missing_ok=True)
                f.with_name(f.name + ".sig").unlink(missing_ok=True)
        return True


def refresh():
    """En arrière-plan, quand un PC demande s'il y a une nouvelle version et qu'elle n'est pas encore là."""
    if not updates.enabled() or time.time() < _state["after"] or any(v >= updates.parse_version(__version__)[0] for v, _f, _c in _files()):
        return
    _state.update(after=time.time() + mobile_app.RETRY, busy=True)

    def go():
        try:
            fetch()
        except Exception as e:  # noqa: BLE001 — réseau, release sans installeur : rien n'est proposé
            print(f"[application Windows] {e}", file=sys.stderr, flush=True)
        finally:
            _state["busy"] = False
    threading.Thread(target=go, daemon=True).start()
