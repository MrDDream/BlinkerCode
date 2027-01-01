"""Version de l'application Android proposée aux téléphones : le fichier APK le plus récent du dossier « app » des données.

Quand l'accès mobile est activé, BlinkerCode y met lui-même l'application de sa propre version, prise dans la release GitHub
et contrôlée avec la clé officielle, puis retire les précédentes. Un APK signé par une autre clé (application compilée par la
personne) arrête cet automatisme. Android vérifie aussi que la mise à jour est signée par la clé de l'application installée."""
import hashlib
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import __version__, apk_signature, config, updates

DOWNLOADS = "https://github.com/MrDDream/BlinkerCode/releases/download"
CERTIFICATE = "0e08b07abef0bf0ca22522672682f1abc35a10763a3433a4aa064200b2c04534"  # clé officielle, voir les notes de version
MAX_SIZE = 100 * 1024 * 1024
RETRY = 3600
_lock = threading.Lock()
_retry = {"after": 0.0}
NAME_RE = re.compile(r"(?:BlinkerCode|Helmshell)-Android-v(\d+)\.(\d+)\.(\d+)[\w-]*\.apk")
_sum = {}


def _files():
    """[(version, fichier)] du dossier « app »."""
    found = []
    try:
        for f in (config.DATA_DIR / "app").iterdir():
            m = NAME_RE.fullmatch(f.name)
            if m and f.is_file():
                found.append((tuple(int(x) for x in m.groups()), f))
    except OSError:
        pass
    return found


def latest():
    """(version, fichier) ou ("", None)."""
    found = _files()
    if not found:
        return "", None
    v, f = max(found)
    return ".".join(map(str, v)), f


def info():
    version, f = latest()
    if not f:
        return {"version": "", "size": 0, "sha256": ""}
    st = f.stat()
    key = (f.name, st.st_mtime_ns, st.st_size)
    if key not in _sum:
        with open(f, "rb") as fh:
            h = hashlib.sha256()  # par morceaux : hashlib.file_digest n'existe qu'à partir de Python 3.11
            while part := fh.read(1024 * 1024):
                h.update(part)
        _sum.clear()
        _sum[key] = h.hexdigest()
    return {"version": version, "size": st.st_size, "sha256": _sum[key]}


# --- Application de la version installée, prise dans la release --------------------------

class _Redirect(urllib.request.HTTPRedirectHandler):
    """GitHub renvoie vers son stockage : seulement en HTTPS, et seulement chez lui."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlsplit(newurl)
        if u.scheme != "https" or not (u.hostname or "").endswith((".githubusercontent.com", ".github.com")):
            raise urllib.error.HTTPError(newurl, code, "redirect", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": f"BlinkerCode/{__version__}"})
    total = 0
    with urllib.request.build_opener(_Redirect).open(req, timeout=30) as r, open(dest, "wb") as out:
        while part := r.read(256 * 1024):
            total += len(part)
            if total > MAX_SIZE:
                raise ValueError("too big")
            out.write(part)


def fetch():
    """Récupère l'application de cette version si elle manque, puis retire les précédentes. Vrai si le dossier a changé."""
    want = updates.parse_version(__version__)[0]
    with _lock:
        have = _files()
        if any(CERTIFICATE not in apk_signature.signers(f) for _v, f in have):
            return False  # application compilée par la personne : la nôtre ne s'installerait pas par-dessus
        changed = False
        if not any(v >= want for v, _f in have):
            folder = config.DATA_DIR / "app"
            folder.mkdir(parents=True, exist_ok=True)
            name = f"BlinkerCode-Android-v{'.'.join(map(str, want))}.apk"
            tmp = folder / (name + ".tmp")
            try:
                _download(f"{DOWNLOADS}/v{__version__}/{name}", tmp)
                if not apk_signature.verify(tmp, CERTIFICATE):
                    raise ValueError("signature")
                os.replace(tmp, folder / name)
            finally:
                tmp.unlink(missing_ok=True)
            changed = True
            have = _files()
        newest = max(v for v, _f in have)
        for v, f in have:  # l'ancienne ne part qu'une fois la nouvelle en place
            if v < newest:
                f.unlink(missing_ok=True)
                changed = True
        return changed


def refresh():
    """En arrière-plan : au démarrage, à l'activation de l'accès mobile, puis à chaque question d'un téléphone si elle manque."""
    if not config.get("mobile_enabled") or not updates.enabled() or time.time() < _retry["after"]:
        return
    _retry["after"] = time.time() + RETRY

    def go():
        try:
            fetch()
        except Exception as e:  # noqa: BLE001 — réseau, release sans application : l'ancienne reste proposée
            print(f"[application Android] {e}", file=sys.stderr, flush=True)
    threading.Thread(target=go, daemon=True).start()
