"""Table des routes : chaque fichier de ce dossier y inscrit les siennes avec @route."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent.parent / "static"
MAX_UPLOAD = 512 * 1024 * 1024
SAFE_INLINE = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "image/x-icon", "image/svg+xml"}
PDF = "application/pdf"
ROUTES = []


def route(method, pattern):
    rx = re.compile("^" + pattern + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn))
        return fn
    return deco


S = r"(?P<slug>[A-Za-z0-9][A-Za-z0-9._-]*)"
