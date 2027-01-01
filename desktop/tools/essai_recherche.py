#!/usr/bin/env python3
"""Recherche (Ctrl K) : filtres rapides, agents en cours, conversations passées, réglages mis en évidence ; barres de défilement toutes pareilles.

    python3 tools/essai_recherche.py [dossier des captures]"""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import talk  # noqa: E402
from isole import ALL, PASSWORD, desktop, isolated  # noqa: E402
import screens  # noqa: E402

ROWS = "[...document.querySelectorAll('#pal-list [data-i]')].map((x) => x.textContent.trim())"
HEADS = "[...document.querySelectorAll('#pal-list .pal-h')].map((x) => x.textContent.trim())"
# Largeur et style propres d'une barre : le style de Windows reviendrait avec « scrollbar-width »
NATIVE = "[...document.querySelectorAll('body *')].filter((e) => /auto|scroll/.test(getComputedStyle(e).overflowY) && getComputedStyle(e).scrollbarWidth === 'thin').map((e) => e.className)"


def main():
    shots, bad, j, popen = Path(sys.argv[1]) if len(sys.argv) > 1 else None, [], json.dumps, subprocess.Popen
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    screens.subprocess.Popen = lambda a, *r, **k: popen([x for x in a if x != "--hide-scrollbars"] if isinstance(a, list) else a, *r, **k)
    with isolated() as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for n in ("Atlas", "Boussole", "Vide"):
            s.web.call("POST", "/api/projects", {"name": n, "opts": {"git": True}})
        for i in range(20):
            talk(s.tmp / "home", s.tmp / "projets/atlas", f"00000000-0000-4000-8000-0000000000{i:02}", f"Question {i} ?", i, "Une réponse avec le mot tournesol dedans." if i == 17 else "Réponse.")
        for i in (40, 41):  # plus anciennes que toutes les autres
            talk(s.tmp / "home", s.tmp / "projets/boussole", f"00000000-0000-4000-8000-0000000000{i}", f"Cap {i} ?", i, "Réponse.")
        s.web.call("POST", "/api/projects/boussole/claude/repo/open", {"mode": "default"})
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        for n, w, h, th, la in (("clair", 1280, 820, "light", "fr"), ("sombre", 1280, 820, "dark", "en"), ("etroit", 520, 640, "light", "fr")):
            screens.SCREENS[n] = (w, h, False, th, la)
        try:
            tab = None

            def look(name):
                nonlocal tab
                tab = screens.Tab(chrome, name)
                tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', {j(screens.SCREENS[name][4])}); addEventListener('unhandledrejection', (e) => (window.__bad ??= []).push(String(e.reason?.stack || e.reason))); addEventListener('error', (e) => (window.__bad ??= []).push(e.message));")
                tab("Page.navigate", url=d + "/")

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def until(js, what, wait=8):
                expect(tab.until(js, wait), what)

            def search(text="", kind=None):
                tab.js("document.querySelector('#palette')?.close()")
                tab.until("!document.querySelector('#palette')")
                tab.js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }))")
                tab.until("document.activeElement.id === 'pal-q'")
                if kind is not None:
                    tab.js(f"document.querySelector('.pal-kinds [data-k={j(kind)}]').click()")
                if text:
                    tab.js(f"(() => {{ const q = document.querySelector('#pal-q'); q.value = {j(text)}; q.dispatchEvent(new Event('input')); }})()")

            look("clair")
            tab.until("!!document.querySelector('#pair')")
            tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); f.name.value = 'PC-Essai'; }})()")
            tab.until("!document.querySelector('#pair-to').hidden")
            tab.js("document.querySelector('#pair button').click()")
            tab.until("!!document.querySelector('.pair-code')")
            ident = s.devices()[0]["id"]
            s.web.call("POST", f"/api/devices/{ident}/approve", {})
            until("document.querySelectorAll('#side-agents .ag-row').length === 1 && document.querySelectorAll('#side-past .ag-row').length > 15", "barre : un agent, des conversations", 15)
            expect(tab.js(NATIVE) == [], "aucune barre de défilement au style de Windows")
            expect(tab.js("(() => { const m = document.querySelector('.side-mid'); return m.scrollHeight > m.clientHeight && m.offsetWidth - m.clientWidth === 10; })()"), "barre des agents : la même que les autres (10 px)")
            shot("barre")
            # Conversations passées : combien, et de quel projet
            past = "[...document.querySelectorAll('#side-past .ag-row')].map((x) => x.textContent)"
            tab.js("document.querySelector('#side-past [data-past]').click()")
            until("!!document.querySelector('.pastpop')", "filtre des conversations passées ouvert")
            shot("filtre")
            for n, want in ((5, 5), (10, 10), (100, 22)):
                tab.js(f"document.querySelector('.pastpop [data-n=\"{n}\"]').click()")
                until(f"{past}.length === {want}", f"{n} au plus : {want} affichées")
            tab.js("document.querySelector('.pastpop [data-slug=boussole]').click()")
            until(f"{past}.length === 2 && {past}.every((x) => x.includes('Boussole')) && document.querySelector('#side-past h2').textContent.includes('Boussole')", "filtre par projet, son nom en titre")
            shot("filtre-projet")
            tab.js("document.querySelector('.pastpop [data-slug=vide]').click()")
            until("!!document.querySelector('#side-past .side-none') && !!document.querySelector('#side-past [data-past]')", "projet sans conversation : dit, et le filtre reste là")
            tab.js("document.querySelector('.pastpop [data-slug=boussole]').click()")
            tab.js("location.hash = '#/agents'")
            tab.js("setTimeout(() => location.reload(), 50); window.__old = 1")
            time.sleep(1)  # sinon la question part vers la page qui se ferme
            tab.until("!!document.querySelector('#hist-f [data-past]')", 12)
            shot("agents")
            until(f"{past}.length === 2 && document.querySelectorAll('#hist .list-row').length === 2", "choix gardé après redémarrage, le même sur la page Agents", 12)
            tab.js("document.querySelector('#hist-f [data-past]').click()")
            shot("filtre-agents")
            tab.js("document.querySelector('.pastpop [data-slug=\"\"]').click()")
            until(f"{past}.length === 22 && document.querySelectorAll('#hist .list-row').length === 22", "tous les projets de nouveau")
            tab.js("location.hash = '#/'")
            search()
            until(f"{HEADS}.join() === 'En cours,Conversations,Projets,Pages et actions'", "sans rien taper : agents, conversations, projets, pages")
            names = tab.js("[...document.querySelectorAll('.pal-kinds button')].map((b) => b.textContent.trim())")
            expect(names == ["Tout", "En cours", "Conversations", "Projets", "Paramètres"], f"cinq filtres {names}")
            shot("tout")
            search(kind="live")
            until(f"{ROWS}.length === 1 && {ROWS}[0].includes('Boussole')", "filtre « En cours » : l'agent ouvert")
            search(kind="past")
            until(f"{ROWS}.length === 22", "filtre « Conversations » : toutes les passées")
            shot("conversations")
            search("tournesol", "past")
            until(f"{ROWS}.length === 1 && {ROWS}[0].includes('Question 17')", "mot dit dans une conversation retrouvé")
            search("quota")
            until(f"{ROWS}.length === 0", "téléphone : pas les réglages du serveur")
            search("demarrer")
            until(f"{ROWS}[0]?.includes('Démarrer avec Windows')", "réglage de l'application, sans accent")
            tab.js("document.querySelector('#pal-q').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))")
            until("document.querySelector('.found')?.textContent.includes('Démarrer avec Windows')", "ouvert et mis en évidence")
            shot("trouve")
            s.admin()
            s.web.call("PUT", f"/api/devices/{ident}/rights", {"rights": list(ALL), "password": PASSWORD})
            until("document.querySelectorAll('.side .nav a').length >= 7", "droits reçus", 25)
            for text, want, place in (("quota", "Prévenir pour les quotas", "#/parametres/serveur"), ("2fa", "Double authentification", "#/compte/securite"), ("codex", "Codex", "#/parametres/serveur"), ("netbird", "Accès réseau", "#/parametres/serveur"), ("un pc", "Appareils", "#/compte/appareils")):
                search(text, "set")
                until(f"{ROWS}[0]?.startsWith({j(want)})", f"« {text} » trouve {want}")
                tab.js("document.querySelector('#pal-list [data-i]').click()")
                until(f"location.hash === {j(place)} && document.querySelector('.found')?.textContent.includes({j(want)})", f"{want} : montré")
            shot("reglage")
            search("par")
            until(f"{HEADS}.includes('Paramètres')", "tout mélangé : groupes")
            shot("melange")
            for want in ("live", "past", "proj", "set", ""):
                tab.js("document.querySelector('#pal-q').dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', cancelable: true }))")
                expect(tab.js("document.querySelector('.pal-kinds [aria-pressed=true]').dataset.k") == want, f"Tab : {want or 'tout'}")
            expect(not tab.js("window.__bad || []"), f"aucune erreur {tab.js('window.__bad || []') or ''}")
            for n in ("sombre", "etroit"):
                look(n)
                tab.until("document.querySelectorAll('.side .nav a').length >= 7", 12)
                search(kind="set")
                until(f"{ROWS}.length > 25", f"{n} : tous les réglages")
                shot(f"{n}-reglages")
                search()
                until(f"{HEADS}.length >= 4", f"{n} : groupes")
                shot(f"{n}-tout")
                expect(tab.js("document.querySelector('#palette').scrollWidth <= document.querySelector('#palette').clientWidth"), f"{n} : rien ne dépasse")
        finally:
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
