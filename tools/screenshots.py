#!/usr/bin/env python3
"""Captures d'écran du site, prises dans la démo avec Chrome sans affichage.

Utilisé par le workflow GitHub Pages après tools/build_site.py : sert _site/ sous /BlinkerCode/,
photographie chaque vue en clair et en sombre, et écrit les images dans _site/screens/.

    python3 tools/screenshots.py [--chrome /chemin/vers/chrome] [--lang en]
"""
import argparse
import base64
import functools
import http.server
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import build_site  # noqa: E402
import screens  # noqa: E402

OUT = ROOT / "_site" / "screens"
DESKTOP, PHONE = (1440, 900), (390, 844)
# nom : (page de la démo, taille)
SHOTS = {
    "home": ("#/", DESKTOP),
    "chat": ("#/projets/atlas-web/claude", DESKTOP),
    "git": ("#/projets/atlas-web/git", DESKTOP),
    "deploy": ("#/deploiements", DESKTOP),
    "mobile-home": ("#/", PHONE),
    "mobile-chat": ("#/projets/atlas-web/claude", PHONE),
    "mobile-git": ("#/projets/atlas-web/git", PHONE),
    "mobile-deploy": ("#/deploiements", PHONE),
}


def shoot(chrome, base, lang, theme, size, names):
    """Captures d'une même taille et d'un même thème, dans un seul onglet."""
    w, h = size
    screen = f"{w}-{theme}"
    screens.SCREENS[screen] = (w, h, size == PHONE, theme, lang)
    tab = screens.Tab(chrome, screen)
    tab("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2, mobile=size == PHONE)
    tab("Page.navigate", url=f"{base}?lang={lang}&theme={theme}&shot=1")
    if not tab.until(screens.READY, 20):
        sys.exit("screenshots : la démo ne s'affiche pas")
    for name in names:
        tab.js(f"location.hash = {json.dumps(SHOTS[name][0])}; new Promise((r) => setTimeout(r, 100))")
        if not tab.until(screens.READY, 15):
            sys.exit(f"screenshots : {name} reste vide")
        time.sleep(1.2)  # conversation et terminal : le temps d'arriver en bas
        tab.js("document.fonts.ready.then(() => 1)")
        img = base64.b64decode(tab("Page.captureScreenshot", format="webp", quality=86)["data"])
        (OUT / f"{name}-{theme}.webp").write_bytes(img)
        print("ok", f"{name}-{theme}.webp", f"{len(img) // 1024} Ko")
        if name == "home" and theme == "light":  # aperçu des liens partagés (les réseaux ne lisent pas tous le WebP)
            tab("Emulation.setDeviceMetricsOverride", width=1200, height=630, deviceScaleFactor=1, mobile=False)
            time.sleep(0.5)
            (OUT / "social.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))
            tab("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2, mobile=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome")
    ap.add_argument("--lang", default="en")
    args = ap.parse_args()
    if not (ROOT / "_site" / "demo" / "index.html").exists():
        sys.exit("screenshots : lance d'abord tools/build_site.py")
    OUT.mkdir(parents=True, exist_ok=True)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(build_site.PagesHandler, directory=str(build_site.OUT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}{build_site.PREFIX}/demo/"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chrome = screens.Chrome(screens.find_chrome(args.chrome), profile)
        try:
            for size in (DESKTOP, PHONE):
                for theme in ("light", "dark"):
                    shoot(chrome, base, args.lang, theme, size, [n for n, s in SHOTS.items() if s[1] == size])
        finally:
            chrome.close()


if __name__ == "__main__":
    main()
