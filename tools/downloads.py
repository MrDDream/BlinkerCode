"""Fichiers de la dernière release, pour les liens de téléchargement du site (tools/build_site.py --latest).

Chaque système garde la release la plus récente qui a son fichier : si l'un manque, son bouton donne le précédent au lieu d'une erreur.
"""
import json
import os
import re
import urllib.request

REPO = "https://github.com/MrDDream/BlinkerCode"
API = "https://api.github.com/repos/MrDDream/BlinkerCode/releases?per_page=30"
FILES = {"android": r"BlinkerCode-Android-v(\d+\.\d+\.\d+)\.apk", "windows": r"BlinkerCode-Windows-v(\d+\.\d+\.\d+)\.exe",
         "deb": r"BlinkerCode-Linux-v(\d+\.\d+\.\d+)\.deb", "rpm": r"BlinkerCode-Linux-v(\d+\.\d+\.\d+)\.rpm"}
NAMES = {"android": "Android", "windows": "Windows", "deb": "Linux", "rpm": "Linux"}
NEW = {"deb", "rpm"}  # depuis la 0.5.2 : tant qu'aucune release ne les a, leurs boutons mènent à la page des releases


def releases():
    head = {"Accept": "application/vnd.github+json", "User-Agent": "blinkercode-site"}
    if os.environ.get("GITHUB_TOKEN"):
        head["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(API, headers=head), timeout=30) as r:
        return json.load(r)


def pick(found):
    """{système: (version, adresse, taille)}, d'après la réponse de GitHub."""
    out = {}
    ready = [r for r in found if not r["draft"] and not r["prerelease"]]
    for system, name in FILES.items():
        all_ = [(tuple(map(int, m[1].split("."))), m[1], a["browser_download_url"], a["size"])
                for r in ready for a in r["assets"] if (m := re.fullmatch(name, a["name"]))]
        if not all_ and system in NEW:
            continue
        if not all_:
            raise ValueError(f"aucune release avec {name}")
        _, version, url, size = max(all_)
        if not url.startswith(f"{REPO}/releases/download/"):
            raise ValueError(f"adresse inattendue : {url}")
        out[system] = (version, url, size)
    return out


def fill(html, files):
    """Boutons « data-file » → le fichier lui-même ; <!--file:système:langue--> → version et taille."""
    for system, (version, url, size) in files.items():
        html, n = re.subn(rf'(data-file="{system}" href=")[^"]*"', lambda m: f'{m[1]}{url}"', html)
        if not n:
            raise ValueError(f"aucun bouton pour {system}")
        mb = f"{size / 1e6:.1f}"
        html = html.replace(f"<!--file:{system}:en-->", f"Version {version}, {mb} MB. ")
        html = html.replace(f"<!--file:{system}:fr-->", f"Version {version}, {mb.replace('.', ',')} Mo. ")
    return re.sub(r"<!--file:\w+:(?:en|fr)-->", "", html)  # fichier pas encore publié


def page(system, url):
    """Adresse fixe pour le README et les guides : /download/<système>/ lance le téléchargement de la dernière version."""
    name = NAMES[system]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={url}">
<title>BlinkerCode for {name}</title><link rel="icon" href="../../demo/logo.svg">
<style>:root{{color-scheme:light dark}}body{{font:17px/1.6 system-ui,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center}}
main{{padding:24px;text-align:center}}a{{color:inherit}}</style></head>
<body><main><h1>BlinkerCode for {name}</h1>
<p>Your download is starting. <a href="{url}">Start it again</a> · <a href="../../">Website</a></p>
<p lang="fr">Le téléchargement commence. <a href="{url}">Relancer</a> · <a href="../../?lang=fr">Site</a></p></main></body></html>
"""
