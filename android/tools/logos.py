#!/usr/bin/env python3
"""Logos des modèles locaux pour Android : static/logos/model/*.svg dessinés en PNG dans res/drawable-nodpi (model_*.png).

    CHROME=/chemin/vers/chrome python3 android/tools/logos.py

Leurs dégradés se traduisent mal dans le format vectoriel d'Android : une image nette à la plus grande taille affichée suffit."""
import base64
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))
import screens  # noqa: E402

OUT, SIDE = REPO / "android/app/src/main/res/drawable-nodpi", 96
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
    chrome = screens.Chrome(screens.find_chrome(None), profile)
    try:
        tab = screens.Tab(chrome, "ordinateur")
        for f in sorted((REPO / "static/logos/model").glob("*.svg")):
            svg = f.read_text().replace("<svg ", f'<svg width="{SIDE}" height="{SIDE}" ', 1)
            got = tab.js(f"""(async () => {{ const i = new Image(); i.src = 'data:image/svg+xml,' + encodeURIComponent({json.dumps(svg)}); await i.decode();
              const c = document.createElement('canvas'); c.width = c.height = {SIDE}; c.getContext('2d').drawImage(i, 0, 0, {SIDE}, {SIDE}); return c.toDataURL('image/png'); }})()""")
            (OUT / f"model_{f.stem}.png").write_bytes(base64.b64decode(got.split(",")[1]))
            print(f.stem)
    finally:
        chrome.close()
