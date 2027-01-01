#!/usr/bin/env python3
"""Passer un PC relié comme un téléphone à l'administration directe, depuis les paramètres ; textes commencés gardés d'une ouverture à l'autre.

    python3 tools/essai_lien.py [dossier des captures]"""
import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import desktop, free_port, isolated  # noqa: E402
import screens  # noqa: E402

j = json.dumps


def main():
    shots, bad = Path(sys.argv[1]) if len(sys.argv) > 1 else None, []
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, label):
        print(f"  {'ok  ' if ok else 'ÉCHEC'} {label}", flush=True)
        if not ok:
            bad.append(label)
    screens.SCREENS.update({"bureau": (1280, 860, False, "light", "fr"), "nuit": (1280, 860, False, "dark", "en"), "petit": (820, 640, False, "dark", "fr")})
    port = free_port()
    with isolated() as s, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
        slug = s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True})["slug"]
        s.admin()
        chrome = screens.Chrome(screens.find_chrome(None), Path(prof))
        try:
            tab = screens.Tab(chrome, "bureau")

            def click(sel, text=""):
                ok = tab.until(f"[...document.querySelectorAll({j(sel)})].some((x) => x.textContent.includes({j(text)}))")
                expect(ok, f"bouton {sel} {text}") if not ok else tab.js(f"[...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)})).click()")

            def write(sel, text):
                tab.js(f"(() => {{ const x = document.querySelector({j(sel)}); x.value = {j(text)}; x.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")

            def go(page, ready):
                tab.js(f"location.hash = {j(page)}")
                expect(tab.until(f"!!document.querySelector({j(ready)})", 10), f"page {page}")

            def shot(name):
                tab.js("new Promise((r) => setTimeout(r, 350))")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))
            with desktop(s.tmp / "pc", port=port) as d:
                tab("Page.addScriptToEvaluateOnNewDocument", source="localStorage.setItem('blinkercode.lang', localStorage.getItem('blinkercode.lang') || 'fr');")
                tab("Page.navigate", url=d + "/")
                tab.until("!!document.querySelector('#pair')")
                write("#pair [name=link]", s.desk_link())
                expect(tab.until("document.querySelector('#pair-to').textContent.includes('que par SSH')"), "serveur joignable seulement par lui-même : SSH proposé")
                write("#pair [name=link]", s.desk_link().replace("url=", "url=https%3A%2F%2F192.168.1.9%3A8787&url=", 1))
                expect(tab.until("document.querySelector('#pair-to').textContent.includes('Administration directe')"), "lien de PC reconnu")
                shot("1-lien")
                write("#pair [name=link]", s.link())
                tab.until("document.querySelector('#pair-to').textContent.includes('sans chiffrement')")
                click("#pair button")
                tab.until("!!document.querySelector('.pair-code')")
                s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
                expect(tab.until("!!document.querySelector('#new-text')", 10), "relié comme un téléphone")
                go("#/parametres", "[data-act=desk-link]")
                expect(tab.js("document.querySelector('#main').textContent.includes('Passerelle mobile')"), "passerelle annoncée")
                shot("2-passerelle")
                click("[data-act=desk-link]")
                tab.until("!!document.querySelector('dialog [name=link]')")
                write("dialog [name=link]", s.link())
                click("dialog .btn.primary")
                expect(tab.until("document.body.textContent.includes('celui d’un téléphone')"), "lien de téléphone refusé ici")
                old = s.devices()[0]["id"]
                write("dialog [name=link]", s.desk_link())
                shot("3-dialogue")
                click("dialog .btn.primary")
                expect(tab.until("!!document.querySelector('.pair-code')", 10), "code à comparer")
                dev = s.devices()
                expect(len(dev) == 1 and dev[0]["desk"] and dev[0]["id"] != old, "un seul appareil, avec droits de PC")
                expect(tab.js("document.querySelector('.pair-code').textContent.replace(/\\s/g, '')") == dev[0]["code"], "même code des deux côtés")
                s.web.call("POST", f"/api/devices/{dev[0]['id']}/approve", {})
                tab.until("!!document.querySelector('.side')", 10)
                go("#/", "#new-text")
                write("#new-text", "demande commencée")
                go("#/parametres", ".desk-rights")
                expect(tab.js("document.querySelectorAll('.desk-rights svg').length") == 6 and not tab.js("!!document.querySelector('[data-act=desk-link]')"), "droits affichés")
                shot("4-administration")
                go("#/", "#new-text")
                expect(tab.js("document.querySelector('#new-text').value") == "demande commencée", "demande gardée en changeant de page")
                s.web.call("POST", f"/api/projects/{slug}/claude/repo/open", {"mode": "default"})
                go(f"#/projets/{slug}/claude?agent=claude", "#chat-text")
                tab.until("!document.querySelector('#chat-foot').hidden", 10)
                write("#chat-text", "message commencé")
                for name in ("nuit", "petit"):
                    w, h, _t, theme, lang = screens.SCREENS[name]
                    tab("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
                    tab.js(f"localStorage.setItem('blinkercode.lang', {j(lang)}); localStorage.setItem('blinkercode.theme', {j(theme)})")
                    tab.js("location.hash = '#/parametres'")
                    tab("Page.reload")
                    tab.until("!!document.querySelector('.desk-rights')", 10)
                    shot(f"5-{name}")
            # Application fermée puis rouverte
            with desktop(s.tmp / "pc", port=port) as d:
                tab("Page.navigate", url=d + "/?encore")
                tab.until("location.search === '?encore' && !!document.querySelector('.side')", 10)
                go(f"#/projets/{slug}/claude?agent=claude", "#chat-text")
                expect(tab.until("document.querySelector('#chat-text')?.value === 'message commencé'", 12), "message retrouvé après réouverture")
                go("#/", "#new-text")
                expect(tab.js("document.querySelector('#new-text').value") == "demande commencée", "demande retrouvée après réouverture")
                go(f"#/projets/{slug}/claude?agent=claude", "#chat-text")
                tab.until("!document.querySelector('#chat-foot').hidden", 10)
                tab.js("document.querySelector('#chat-form').requestSubmit()")
                expect(tab.until("document.querySelector('#chat-text').value === ''"), "envoi : zone vidée")
                go("#/", "#new-text")
                go(f"#/projets/{slug}/claude?agent=claude", "#chat-text")
                expect(tab.js("document.querySelector('#chat-text').value") == "", "message envoyé : plus de brouillon")
                errors = [e for e in tab.errors if "Failed to load" not in e]
                expect(not errors, f"aucune erreur JavaScript {errors[:3]}")
        finally:
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
