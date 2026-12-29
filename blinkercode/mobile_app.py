"""Version de l'application Android proposée aux téléphones : le fichier APK le plus récent du dossier « app » des données.

Android vérifie lui-même que la mise à jour est signée par la même clé que l'application installée."""
import hashlib
import re

from . import config

NAME_RE = re.compile(r"(?:BlinkerCode|Helmshell)-Android-v(\d+)\.(\d+)\.(\d+)[\w-]*\.apk")
_sum = {}


def latest():
    """(version, fichier) ou ("", None)."""
    found = []
    try:
        for f in (config.DATA_DIR / "app").iterdir():
            m = NAME_RE.fullmatch(f.name)
            if m and f.is_file():
                found.append((tuple(int(x) for x in m.groups()), f))
    except OSError:
        pass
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
