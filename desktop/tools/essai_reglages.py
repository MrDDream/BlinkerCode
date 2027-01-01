#!/usr/bin/env python3
"""Administration depuis le client : droits reçus sans nouveau lien, réglages, connexion, appareils, serveur, terminal, projet modifiable, assistant.

    python3 tools/essai_reglages.py 1|2 [dossier des captures]"""
import base64
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import ALL, PASSWORD, desktop, isolated  # noqa: E402
import screens  # noqa: E402

# Ce qui dépasse en largeur, hors zones faites pour défiler
WIDE = """(() => { const o = []; if (document.documentElement.scrollWidth > innerWidth) o.push('page');
  for (const e of document.querySelectorAll('.main, #desk-sub, .spanes, #pane')) if (e.scrollWidth > e.clientWidth + 1) o.push(`${e.id || e.className} ${e.scrollWidth}/${e.clientWidth}`); return o; })()"""


def main():
    part, shots, bad, j = sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated(stored=part == "1") as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("POST", "/api/projects", {"name": "Atlas", "opts": {"git": True}})
        s.web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
        (s.tmp / "projets/atlas/index.html").write_text("<h1>Atlas</h1>\n")
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        for n, w, h, th, la in (("clair", 1280, 820, "light", "fr"), ("sombre", 1280, 820, "dark", "en"), ("etroit", 820, 640, "light", "fr")):
            screens.SCREENS[n] = (w, h, False, th, la)
        try:
            tab = None

            def look(name):
                nonlocal tab
                tab = screens.Tab(chrome, name)
                tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', {j(screens.SCREENS[name][4])}); addEventListener('unhandledrejection', (e) => (window.__bad ??= []).push(String(e.reason?.stack || e.reason))); addEventListener('error', (e) => (window.__bad ??= []).push(e.message));")
                tab("Page.navigate", url=d + "/")

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 350))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def until(js, what, wait=8):
                expect(tab.until(js, wait), what)

            def click(sel, text=""):
                until(f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", f"clic {sel} {text}")

            def page(hash_, sel, name):
                tab.js(f"location.hash = {j(hash_)}")
                until(f"location.hash.startsWith({j(hash_)}) && [...document.querySelectorAll({j(sel)})].some((x) => x.getClientRects().length)", f"{name} : {hash_}")
                shot(name)
                errs = tab.js("window.__bad || []")
                wide = tab.js(WIDE)
                expect(not errs and not wide, f"{name} sans erreur ni débordement {errs or ''}{wide or ''}")

            look("clair")
            tab.until("!!document.querySelector('#pair')")
            tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); f.name.value = 'PC-Essai'; }})()")
            tab.until("!document.querySelector('#pair-to').hidden")
            click("#pair button")
            tab.until("!!document.querySelector('.pair-code')")
            ident = s.devices()[0]["id"]
            s.web.call("POST", f"/api/devices/{ident}/approve", {})
            until("document.querySelectorAll('.side .nav a:not([hidden])').length === 5", "relié comme un téléphone : 5 menus", 12)
            tab.js("location.hash = '#/parametres/serveur'")
            until("document.querySelector('.main .empty')?.textContent.includes('pas ce droit')", "réglages du serveur refusés avec une explication")
            page("#/parametres", ".desk-set", f"{part}-avant")
            s.admin()
            s.web.call("PUT", f"/api/devices/{ident}/rights", {"rights": list(ALL), "password": PASSWORD})
            until("document.querySelectorAll('.side .nav a:not([hidden])').length === 7 && document.querySelectorAll('.desk-tabs a').length === 4", "droits reçus seuls : 7 menus et 4 onglets", 25)
            shot(f"{part}-apres")
            if part == "1":
                page("#/parametres/serveur", "#settings .stabs", "1-serveur")
                n = tab.js("document.querySelectorAll('#settings .stabs [data-act=stab]').length")
                for i in range(n):
                    tab.js(f"document.querySelectorAll('#settings .stabs [data-act=stab]')[{i}].click()")
                    shot(f"1-serveur-{i}")
                    e, w = tab.js("window.__bad || []"), tab.js(WIDE)
                    expect(not e and not w, f"rubrique {i} {e or ''}{w or ''}")
                expect(tab.js("!document.querySelector('#oidc') && !document.querySelector('#browser-notif')"), "rien de propre au navigateur")
                page("#/compte/appareils", ".dev-row", "1-appareils")
                page("#/compte/securite", "#pwd-form", "1-connexion")
                expect(tab.js("!document.querySelector('#pkeys')"), "clés d'accès du navigateur absentes")
                click("[data-act=tfa-setup]")
                until(f"(() => {{ const f = document.querySelector('dialog[open] form'); if (!f?.password) return false; f.password.value = {j(PASSWORD)}; f.requestSubmit(); return true; }})()", "mot de passe donné")
                until("!!document.querySelector('#tfa-qr svg, #tfa-qr canvas, #tfa-qr img')", "QR code de la double authentification")
                shot("1-2fa")
                click("[data-act=tfa-cancel]")
                tab.js(f"(() => {{ const f = document.querySelector('#pwd-form'); f.current_password.value = {j(PASSWORD)}; f.new_password.value = 'nouveau-mot-de-passe-1'; f.requestSubmit(); }})()")
                time.sleep(1.5)
                expect(bool(type(s.web)(f"http://127.0.0.1:{s.port}").call("POST", "/api/login", {"password": "nouveau-mot-de-passe-1"})), "mot de passe changé depuis le PC")
                page("#/parametres/serveur", "#settings", "1-toujours-relie")
                page("#/bienvenue/ia", ".wl", "1-assistant")
            else:
                page("#/serveur", ".main .card, .main section", "2-serveur")
                page("#/terminal", ".xterm", "2-terminal")
                tab.js("document.querySelector('.xterm-helper-textarea').focus()")
                time.sleep(1)
                tab("Input.insertText", text="echo a$((40+2))b")
                for k in ("keyDown", "keyUp"):
                    tab("Input.dispatchKeyEvent", type=k, key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r" if k == "keyDown" else "")
                until("document.querySelector('.xterm-rows')?.textContent.includes('a42b') || document.querySelector('.xterm')?.textContent.includes('a42b')", "le terminal répond")
                shot("2-terminal-ecrit")
                page("#/projets/atlas", ".dpj-home", "2-projet")
                for t, sel in (("fichiers", ".files"), ("git", ".git-left"), ("site", ".dpj-part"), ("versions", ".dpj-part.pversions"), ("reglages", "#pane form, #pane .card")):
                    page(f"#/projets/atlas/{t}", sel, f"2-projet-{t}")
                tab.js("location.hash = '#/projets/atlas/fichiers'")
                click(".tree [data-act], .tree button, .tree a", "index.html")
                until("!!document.querySelector('.cm-editor, #pane textarea, .files.reading')", "fichier ouvert")
                click("#pane [data-act=edit]", "Modifier")
                until("!!document.querySelector('.cm-content[contenteditable=true], #pane textarea')", "éditeur ouvert")
                tab.js("document.querySelector('.cm-content[contenteditable=true], #pane textarea').focus()")
                tab("Input.insertText", text="<!-- du PC -->")
                click("#pane [data-act=save]")
                t = time.time()
                while "du PC" not in (s.tmp / "projets/atlas/index.html").read_text() and time.time() - t < 8:
                    time.sleep(.2)
                expect("du PC" in (s.tmp / "projets/atlas/index.html").read_text(), "fichier modifié et enregistré depuis le PC")
                shot("2-editeur")
                page("#/planifiees", ".main", "2-planifiees")
            for n in ("sombre", "etroit"):
                look(n)
                until("document.querySelectorAll('.side .nav a:not([hidden])').length === 7", f"{n} : menus", 12)
                for h, sel, m in ((("#/parametres/serveur", "#settings", "serveur"), ("#/compte/appareils", ".dev-row", "appareils"), ("#/parametres", ".desk-set", "application")) if part == "1" else
                                  (("#/serveur", ".main .card, .main section", "serveur"), ("#/terminal", ".xterm", "terminal"), ("#/projets/atlas/fichiers", ".files", "fichiers"))):
                    page(h, sel, f"{part}-{n}-{m}")
                    expect(tab.js("(() => { const b = document.querySelector('.winbtns .close').getBoundingClientRect(), e = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!e?.closest('.winbtns .close') || (e && e.outerHTML.slice(0, 120)); })()") is True, f"{n} {m} : boutons de fenêtre accessibles")
        finally:
            chrome.close() if hasattr(chrome, "close") else None
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
