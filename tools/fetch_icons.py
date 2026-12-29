#!/usr/bin/env python3
"""Icônes de l'interface → static/icons.js (à relancer seulement pour changer d'icônes).

Chaque nom d'icône de BlinkerCode (ICONS dans app.js) est cherché dans Lucide (licence ISC),
téléchargé depuis npm via cdn.jsdelivr.net, puis rangé dans le dépôt.

    python3 tools/fetch_icons.py
"""
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "icons.js"
# Version épinglée : un nouveau téléchargement donne les mêmes icônes
CDN = "https://cdn.jsdelivr.net/npm/lucide-static@1.76.0/icons/"
# Seuls ces éléments et attributs SVG sont acceptés (icons.js est inséré tel quel dans la page)
SAFE_TAGS = {"path", "circle", "rect", "ellipse", "line", "polyline", "polygon", "g"}
SAFE_ATTRS = {"d", "cx", "cy", "r", "rx", "ry", "x", "y", "x1", "y1", "x2", "y2", "width", "height", "points",
              "opacity", "fill-rule", "clip-rule", "transform", "fill", "stroke"}

# nom BlinkerCode : nom Lucide ; « a|b » = essayer a puis b
MAP = {
    "logo": "terminal",
    "grid": "layout-grid",
    "folder": "folder",
    "folderOpen": "folder-open",
    "folderPlus": "folder-plus",
    "file": "file-text",
    "filePlus": "file-plus",
    "broom": "brush-cleaning|paintbrush",
    "spark": "sparkles",
    "skill": "book-marked",
    "calendar": "calendar-clock",
    "archive": "archive",
    "chart": "chart-column",
    "key": "key-round",
    "pin": "pin",
    "columns": "columns-2",
    "aim": "square-mouse-pointer|mouse-pointer-click",
    "tablet": "tablet",
    "desktop": "monitor",
    "upload": "upload",
    "download": "download",
    "globe": "globe",
    "sliders": "sliders-horizontal",
    "panelClose": "panel-left-close",
    "panelOpen": "panel-left-open",
    "grip": "grip-vertical",
    "eyeOff": "eye-off",
    "server": "server",
    "search": "search",
    "plus": "plus",
    "external": "external-link|square-arrow-out-up-right",
    "stop": "square",
    "play": "play",
    "branch": "git-branch",
    "chevron": "chevron-right",
    "chevronDown": "chevron-down",
    "chevronUp": "chevron-up",
    "copy": "copy",
    "refresh": "refresh-cw",
    "trash": "trash-2",
    "edit": "pencil",
    "term": "square-terminal",
    "logout": "log-out",
    "check": "check",
    "x": "x",
    "dotsV": "ellipsis-vertical",
    "dots": "ellipsis",
    "list": "list",
    "home": "house",
    "code": "code",
    "db": "database",
    "shield": "shield",
    "palette": "palette",
    "bell": "bell",
    "eye": "eye",
    "task": "list-checks",
    "undo": "undo-2",
    "clock": "clock",
    "keyboard": "keyboard",
    "image": "image",
    "phone": "smartphone",
    "lock": "lock",
    "send": "send",
    "qr": "qr-code",
    "widen": "maximize-2",
    "narrow": "minimize-2",
    "modeAsk": "hand",
    "modeEdit": "code-xml|code-2",
    "modePlan": "clipboard-list",
    "modeAuto": "zap",
    "modeDeny": "ban",
    "modeRead": "eye",
    "modeFull": "shield-off",
}


def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "blinkercode-icons"}), timeout=30) as r:
            return r.read().decode()
    except Exception:  # noqa: BLE001
        return None


def clean(svg):
    vb = re.search(r'viewBox="([^"]+)"', svg).group(1)
    body = re.sub(r"^.*?<svg[^>]*>|</svg>\s*$", "", svg.strip(), flags=re.S)
    body = re.sub(r"<!--.*?-->|<title>.*?</title>", "", body, flags=re.S)
    body = re.sub(r'\s(class|fill|stroke|stroke-width|stroke-linecap|stroke-linejoin)="(?!none)[^"]*"', "", body)
    body = re.sub(r"\s+", " ", body).strip()
    for tag in re.findall(r"<\s*/?\s*([A-Za-z][\w:-]*)", body):
        if tag.lower() not in SAFE_TAGS:
            raise ValueError(f"élément SVG refusé : {tag}")
    for attr in re.findall(r"\s([A-Za-z][\w:-]*)\s*=", body):
        if attr.lower() not in SAFE_ATTRS:
            raise ValueError(f"attribut SVG refusé : {attr}")
    return vb, body


def fetch(key):
    for n in MAP[key].split("|"):
        svg = get(f"{CDN}{n}.svg")
        if svg and "<svg" in svg:
            return key, clean(svg)
    return key, None


def main():
    icons, missing = {}, []
    with ThreadPoolExecutor(16) as ex:
        for key, res in ex.map(fetch, MAP):
            if res:
                icons[key] = {"v": res[0], "d": res[1]}
            else:
                missing.append(key)
    if missing:  # fichier laissé tel quel : une icône absente se verrait dans l'interface
        print("manquantes :", ", ".join(sorted(missing)))
        return 1
    head = "// Généré par tools/fetch_icons.py : ne pas modifier à la main.\n// Lucide (ISC)\n"
    OUT.write_text(head + "export const ICONSET = " + json.dumps(icons, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print("ok", OUT.name, f"{OUT.stat().st_size // 1024} Ko", len(icons))
    return 0


if __name__ == "__main__":
    sys.exit(main())
