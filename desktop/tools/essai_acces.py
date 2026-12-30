#!/usr/bin/env python3
"""Accessibilité (axe-core, à récupérer : npm pack axe-core), clavier, et français resté dans la version anglaise, sur toutes les pages.

    AXE=…/axe.min.js python3 tools/essai_acces.py clair|sombre|noir"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import talk  # noqa: E402
from isole import ALL, DESKTOP, PASSWORD, REPO, desktop, isolated  # noqa: E402
import screens  # noqa: E402

LOOKS = {"clair": ("light", "en"), "sombre": ("dark", "en"), "noir": ("oled", "en")}
PAGES = ["#/", "#/projets", "#/projets/atlas", "#/projets/atlas/fichiers", "#/projets/atlas/git", "#/projets/atlas/site", "#/projets/atlas/versions", "#/projets/atlas/reglages", "#/nouveau", "#/planifiees",
         "#/skills", "#/agents", "#/deploiements", "#/utilisation", "#/comparaisons", "#/resume", "#/serveur", "#/terminal", "#/parametres", "#/parametres/serveur", "#/compte/securite", "#/compte/appareils",
         "#/bienvenue", "#/rien", "#/conversation/atlas/00000000-0000-4000-8000-000000000000?agent=claude", "#/projets/atlas/claude"]
# Boîtes et menus : ce qui les ouvre, puis ce qui prouve qu'ils sont là
BOXES = [("recherche", "#/", "document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }))", "#palette, .palette, dialog[open]"),
         ("filtre", "#/agents", "document.querySelector('#hist-f [data-past]').click()", ".pastpop"),
         ("ssh", "#/parametres", "document.querySelector('[data-act=ssh-set]').click()", "dialog[open] [name=ssh]"),
         ("barre", "#/parametres", "document.querySelector('[data-act=side]').click()", "dialog[open]"),
         ("licences", "#/parametres", "document.querySelector('[data-act=licences]').click()", "dialog[open] .licences"),
         ("accueil", "#/parametres", "document.querySelector('[data-act=home]').click()", "dialog[open]")]
TEXTS = """(() => { const o = new Set(), skip = 'pre, code, .mono, .xterm, .cm, script, style, .lgc';
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const e = w.currentNode.parentElement; if (!e.closest(skip) && e.getClientRects().length) o.add(w.currentNode.data.trim()); }
  for (const e of document.querySelectorAll('[title], [aria-label], [placeholder]')) for (const a of ['title', 'aria-label', 'placeholder']) if (e.getAttribute(a) && !e.closest('pre')) o.add(e.getAttribute(a).trim());
  o.add(document.title); return [...o].filter(Boolean); })()"""
FRENCH = re.compile(r"[éèêàçùîôœ«»]|\b(le|la|les|une|des|du|pour|avec|est|sont|sur|dans|ton|tes|aucun|aucune|et|ou|pas|ce|cette)\b", re.I)


def main():
    name, bad, j = sys.argv[1], [], json.dumps
    theme, lang = LOOKS[name]
    axe = Path(os.environ["AXE"]).read_text()
    keys = {}
    for f in (REPO / "static/locales/en.json", DESKTOP / "ui/en.json", REPO / "blinkercode/locales/en.json"):
        keys.update(json.loads(f.read_text()))
    french = {k for k, v in keys.items() if k != v}

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated(lang="en") as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for n in ("Atlas", "Shop"):
            s.web.call("POST", "/api/projects", {"name": n, "opts": {"git": True}})
        s.web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
        (s.tmp / "projets/atlas/index.html").write_text("<!doctype html><title>Atlas</title><h1>Atlas</h1>\n")
        for i in range(3):
            talk(s.tmp / "home", s.tmp / "projets/atlas", f"0000000{i}-0000-4000-8000-000000000000", f"Question {i}", i, "Done.\n\n- one\n- two\n\n```python\nprint(1)\n```\n\n| File | Lines |\n|---|---|\n| a.py | 42 |")
        s.web.call("POST", "/api/projects/atlas/claude/repo/open", {"mode": "default"})
        s.admin()
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS[name] = (1280, 860, False, "light" if theme == "light" else "dark", lang)
        try:
            tab = screens.Tab(chrome, name)
            tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', {j(lang)}); localStorage.setItem('blinkercode.theme', '{'light' if theme == 'light' else 'dark'}');" + ("localStorage.setItem('blinkercode.oled', '1');" if theme == "oled" else ""))
            tab("Page.navigate", url=d + "/")
            seen = {}

            def check(where):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 350))]).then(() => 1)")
                r = tab.js(f"""axe.run(document, {{ iframes: false, resultTypes: ['violations'], runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] }}).then((r) => r.violations.map((v) => [v.id, v.impact, v.nodes.slice(0, 4).map((n) => [n.target.join(' '), n.html.slice(0, 150), (n.any[0]?.message || n.all[0]?.message || '').slice(0, 170)])]))""")
                for rule, impact, nodes in r:
                    for target, html, why in nodes:
                        seen.setdefault((rule, impact, re.sub(r"nth-child\(\d+\)", "n", target)), (where, html, why))
                left = [t for t in tab.js(TEXTS) if t in french or FRENCH.search(t)]
                left = [t for t in left if t not in ("Français", "Atlas", "Alex Martin")]
                if left:
                    words.setdefault(where, left)
                return len(r)
            words = {}
            tab.until("!!document.querySelector('#pair')")
            tab.js(axe + ";1")
            check("association")
            tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.desk_link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
            tab.until("document.querySelector('#pair-ssh').open")
            check("association par SSH")
            r = tab.js(f"fetch('/app/pair', {{ method: 'POST', headers: {{ 'X-BlinkerCode': '1' }}, body: {j(j({'link': s.desk_link(*ALL), 'name': 'PC'}))} }}).then((r) => r.json())")
            tab("Page.reload")
            tab.until("!!document.querySelector('.pair-code')")
            tab.js(axe + ";1")
            check("code")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            expect(tab.until("document.querySelectorAll('.side .nav a:not([hidden])').length >= 7 && document.documentElement.dataset.link === 'up'", 20), "relié, tous les droits")
            for p in PAGES:
                tab.js(f"location.hash = {j(p)}")
                tab.until("!document.querySelector('.main .skeleton') && document.querySelector('.main')?.textContent.trim().length > 10", 6)
                check(p)
            tab.js("location.hash = '#/parametres/serveur'")
            tab.until("!!document.querySelector('#settings .stabs')")
            for i in range(1, tab.js("document.querySelectorAll('#settings .stabs [data-act=stab]').length")):
                tab.js(f"document.querySelectorAll('#settings .stabs [data-act=stab]')[{i}].click()")
                check(f"réglages, onglet {i}")
            for n, p, js, sel in BOXES:
                tab.js(f"location.hash = {j(p)}")
                tab.until(f"(() => {{ try {{ {js}; return true; }} catch (_) {{ return false; }} }})()", 6)
                ok = tab.until(f"!!document.querySelector({j(sel)})", 5)
                expect(ok, f"ouvert : {n}")
                check(n)
                inside = tab.js(f"!!document.activeElement?.closest({j(sel)}) || !!document.querySelector({j(sel)})?.contains(document.activeElement)")
                expect(inside or n == "filtre", f"{n} : le clavier est dedans")
                tab("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
                tab("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
                expect(tab.until(f"!document.querySelector({j(sel)})", 3), f"{n} : Échap ferme")
            # Tout l'accueil au clavier : repère visible, jamais hors de l'écran ni bloqué
            tab.js("location.hash = '#/'")
            tab.until("!!document.querySelector('.home')")
            time.sleep(.5)
            blind, order = [], []
            for _i in range(45):
                for t in ("keyDown", "keyUp"):
                    tab("Input.dispatchKeyEvent", type=t, key="Tab", code="Tab", windowsVirtualKeyCode=9)
                x = tab.js("""(() => { const e = document.activeElement; if (!e || e === document.body) return null; const seen = (n) => { const c = getComputedStyle(n); return (c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0) || c.boxShadow !== 'none'; };
                  const r = e.getBoundingClientRect(); return [(e.id || e.className || e.tagName) + ' ' + (e.ariaLabel || e.textContent || '').trim().slice(0, 25), seen(e) || (e.parentElement && seen(e.parentElement)) || !!e.closest(':focus-within') && [...function* () { for (let n = e; n && n !== document.body; n = n.parentElement) yield n; }()].slice(0, 4).some((n) => seen(n) || getComputedStyle(n).borderColor !== getComputedStyle(n.parentElement).borderColor), r.width > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth]; })()""")
                if x:
                    order.append(x[0])
                    if not x[1] or not x[2]:
                        blind.append(x)
            expect(len(set(order)) > 15 and not blind, f"accueil au clavier : {len(set(order))} arrêts {blind[:5] or ''}")
            # Zoom à 200 % : la même fenêtre, deux fois moins de place
            tab("Emulation.setDeviceMetricsOverride", width=640, height=430, deviceScaleFactor=2, mobile=False)
            wide = {}
            for p in PAGES:
                tab.js(f"location.hash = {j(p)}")
                tab.until("!document.querySelector('.main .skeleton') && document.querySelector('.main')?.textContent.trim().length > 10", 6)
                time.sleep(.15)
                w = tab.js("[document.documentElement.scrollWidth > innerWidth ? 'page' : '', ...[...document.querySelectorAll('.main, #desk-sub')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => `${e.id || e.className} ${e.scrollWidth}/${e.clientWidth}`)].filter(Boolean)")
                if w:
                    wide[p] = w
            expect(not wide, f"zoom à 200 % : rien ne déborde {wide or ''}")
            # Petite fenêtre du raccourci
            tab("Emulation.setDeviceMetricsOverride", width=700, height=500, deviceScaleFactor=1, mobile=False)
            tab("Page.navigate", url=d + "/quick.html")
            expect(tab.until("!!document.querySelector('#quick textarea')", 10), "petite fenêtre")
            tab.js(axe + ";1")
            check("petite fenêtre")
            expect(not seen, f"axe : {len(seen)} défaut(s)")
            for (rule, impact, target), (where, html, why) in sorted(seen.items()):
                print(f"     {rule} [{impact}] {where} · {target}\n         {html}\n         {why}")
            expect(not words, "aucun texte français dans la version anglaise")
            for w, l in words.items():
                print("    ", w, l[:8])
        finally:
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
