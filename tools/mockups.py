#!/usr/bin/env python3
"""Maquettes du README et du site : les vraies captures, posées dans un ordinateur, un écran et un téléphone.

Après tools/screenshots.py (captures du web dans _site/screens/). Celles des applications viennent de site/assets/
(android/tools/captures.py et desktop/tools/vitrine.py). Écrit _site/mockups/*.webp, et l'aperçu des liens partagés.

    python3 tools/mockups.py [--chrome /chemin/vers/chrome]
"""
import argparse
import base64
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import screens  # noqa: E402

SITE = ROOT / "_site"
OUT = SITE / "mockups"
MARK = '<path fill-rule="evenodd" d="M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"/>'
SPOT = '<path class="spot" d="M74 68h18v18H74z"/>'

CSS = """
@font-face { font-family: Archivo; src: url(demo/fonts/Archivo-700.woff2); font-weight: 700; }
@font-face { font-family: Noto; src: url(demo/fonts/NotoSerif-6.0.1-latin-400.woff2); }
:root { --panel: #E9E8E2; --mark: #DEDCD4; --edge: #C9C7BE; --shade: rgb(40 36 24 / .22); --text: #1A1A18; --muted: #5C5C57; }
:root.dark { --panel: #1E1E1C; --mark: #292927; --edge: #45453F; --shade: rgb(0 0 0 / .55); --text: #EDEDE8; --muted: #A9A9A2; }
* { box-sizing: border-box; margin: 0; }
html, body { background: transparent; }
.scene { position: relative; overflow: hidden; background: var(--panel); border-radius: 36px; }
.mark { position: absolute; fill: var(--mark); } .spot { fill: #F0562B; }
.scene > div { position: absolute; }
img { display: block; width: 100%; }
/* Ordinateur portable */
.laptop .lid { padding: 14px 14px 18px; background: #161615; border-radius: 22px 22px 0 0; box-shadow: 0 0 0 1.5px var(--edge), 0 40px 80px var(--shade); }
.laptop .lid img { border-radius: 6px; }
.laptop .base { position: relative; height: 20px; margin: 0 -7%; background: linear-gradient(#D6D5CF, #A9A8A1); border-radius: 3px 3px 18px 18px; box-shadow: 0 24px 40px var(--shade); }
.dark .laptop .base { background: linear-gradient(#5A5A55, #34342F); }
.laptop .base::after { content: ""; position: absolute; left: 43%; width: 14%; height: 8px; background: rgb(0 0 0 / .18); border-radius: 0 0 8px 8px; }
/* Écran de bureau */
.monitor .lid { padding: 12px; background: #161615; border-radius: 18px; box-shadow: 0 0 0 1.5px var(--edge), 0 40px 80px var(--shade); }
.monitor .lid img { border-radius: 8px; }
.monitor .neck { width: 15%; height: 74px; margin: 0 auto; background: linear-gradient(#8F8E87, #C4C3BC); }
.monitor .foot { width: 34%; height: 12px; margin: 0 auto; background: #C4C3BC; border-radius: 8px 8px 2px 2px; box-shadow: 0 16px 30px var(--shade); }
.dark .monitor .neck { background: linear-gradient(#2A2A27, #45453F); } .dark .monitor .foot { background: #45453F; }
/* Fenêtre */
.window { border-radius: 14px; overflow: hidden; box-shadow: 0 0 0 1.5px var(--edge), 0 40px 80px var(--shade); }
/* Téléphone */
.phone { padding: 10px; background: #161615; border-radius: 46px; box-shadow: 0 0 0 2px var(--edge), 0 36px 70px var(--shade); }
.phone img { border-radius: 36px; }
.phone::after { content: ""; position: absolute; top: 24px; left: 50%; width: 15px; height: 15px; margin-left: -7px; background: #161615; border-radius: 50%; }
/* Nom */
.name { color: var(--text); } .name svg { fill: currentColor; } .name b { font: 700 76px/1 Archivo; letter-spacing: -.03em; } .name p { margin-top: 26px; font: 34px/1.35 Noto; color: var(--muted); }
"""


def box(kind, image, x, y, w, extra=""):
    inner = {"laptop": '<div class="lid"><img src="{}"></div><div class="base"></div>', "monitor": '<div class="lid"><img src="{}"></div><div class="neck"></div><div class="foot"></div>'}.get(kind, '<img src="{}">')
    return f'<div class="{kind}" style="left:{x}px;top:{y}px;width:{w}px;{extra}">{inner.format(image)}</div>'


def mark(x, y, w):
    return f'<svg class="mark" style="left:{x}px;top:{y}px;width:{w}px" viewBox="12 14 80 72">{MARK}{SPOT}</svg>'


def scenes(t):
    web, win, tel = (lambda n: f"screens/{n}-{t}.webp"), (lambda n: f"assets/windows-{n}-{t}.webp"), (lambda n: f"assets/android-{n}-{t}.webp")
    return {
        "everywhere": (1600, 930, mark(610, -240, 1180) + box("monitor", win("chat"), 720, 76, 800) + box("laptop", web("home"), 110, 238, 880) + box("phone", tel("question"), 1130, 262, 290)),
        "web": (1600, 930, mark(-420, 60, 1180) + box("window", web("projects"), 560, 70, 960) + box("window", web("git"), 80, 250, 980)),
        "windows": (1600, 930, mark(560, 40, 1180) + box("monitor", win("chat"), 90, 64, 1130) + box("window", win("slash"), 860, 430, 660)),
        "android": (1600, 930, mark(-300, -230, 1300) + "".join(box("phone", tel(n), 86 + i * 366, 78 if i % 2 else 132, 330) for i, n in enumerate(("sessions", "chat", "question", "usage")))),
    }


SOCIAL = (1200, 630, mark(560, -250, 900) + '<div class="name" style="left:64px;top:170px;width:560px"><svg width="104" viewBox="12 14 80 72">' + MARK + SPOT + '</svg><b style="display:block;margin-top:30px">BlinkerCode</b>'
          '<p>Your coding agents,<br>on your own server</p></div>' + box("laptop", "screens/home-light.webp", 640, 120, 760) + box("phone", "assets/android-question-light.webp", 590, 214, 196))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome")
    args = ap.parse_args()
    if not (SITE / "screens/home-light.webp").exists():
        sys.exit("mockups : lance d'abord tools/screenshots.py")
    OUT.mkdir(exist_ok=True)
    page = SITE / "mockup.tmp.html"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chrome = screens.Chrome(screens.find_chrome(args.chrome), profile)
        try:
            screens.SCREENS["mockup"] = (1600, 930, False, "light", "en")
            tab = screens.Tab(chrome, "mockup")
            tab("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})  # coins transparents
            todo = [(f"{n}-{t}.webp", t, s) for t in ("light", "dark") for n, s in scenes(t).items()] + [("social.png", "light", SOCIAL)]
            for name, theme, (w, h, inside) in todo:
                social = name.endswith(".png")
                page.write_text(f'<!doctype html><html class="{theme}"><meta charset="utf-8"><style>{CSS}</style><div class="scene" style="width:{w}px;height:{h}px{";border-radius:0" if social else ""}">{inside}</div></html>', encoding="utf-8")
                tab("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1 if social else 1.5, mobile=False)
                tab("Page.navigate", url=page.as_uri())
                if not tab.until("document.readyState === 'complete' && [...document.images].every((i) => i.complete)", 20):
                    sys.exit(f"mockups : {name} reste incomplète")
                broken = tab.js("Promise.all([document.fonts.ready, ...[...document.images].map((i) => i.decode().catch(() => 0))]).then(() => [...document.images].filter((i) => !i.naturalWidth).map((i) => i.getAttribute('src')))")
                if broken:
                    sys.exit(f"mockups : image absente : {', '.join(broken)}")
                time.sleep(0.2)
                img = base64.b64decode(tab("Page.captureScreenshot", **({} if social else {"format": "webp", "quality": 88}))["data"])
                (OUT / name).write_bytes(img)
                print("ok", name, len(img) // 1024, "Ko")
        finally:
            chrome.close()
            page.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
