#!/usr/bin/env python3
"""L'interface du bureau dans Chrome, reliée à un BlinkerCode isolé : parcours d'association, captures de chaque écran, erreurs JavaScript.

    python3 tools/ecrans.py [dossier des captures]"""
import base64
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import DESKTOP, desktop, isolated  # noqa: E402
import screens  # noqa: E402

TRAP = '<img src=x onerror="window.__piege=1"><script>window.__piege=1</script>'
LOOKS = {  # nom -> largeur, hauteur, thème, langue
    "clair": (1280, 800, "light", "fr"), "sombre": (1280, 800, "dark", "fr"), "noir": (1280, 800, "oled", "fr"),
    "anglais": (1600, 1000, "light", "en"), "petit": (820, 600, "dark", "fr"),
}


def talk(home, folder, sid, title, days, answer):
    """Conversation passée, telle que Claude l'écrit."""
    d = home / ".claude/projects" / "".join(c if c.isalnum() else "-" for c in str(folder))
    d.mkdir(parents=True, exist_ok=True)
    at = time.time() - days * 86400
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))
    base = {"sessionId": sid, "cwd": str(folder), "timestamp": stamp, "isSidechain": False, "version": "2.1.0"}
    rows = [{**base, "type": "user", "uuid": "u1", "origin": {"kind": "human"}, "message": {"role": "user", "content": title}},
            {**base, "type": "assistant", "uuid": "a1", "message": {"id": f"m-{sid}", "usage": {"input_tokens": 900 + 400 * days, "cache_creation_input_tokens": 5000, "cache_read_input_tokens": 60000, "output_tokens": 1200}, "role": "assistant", "model": "claude-opus-5-6", "content": [{"type": "text", "text": answer}]}}]
    f = d / f"{sid}.jsonl"
    f.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n")
    __import__("os").utime(f, (at, at))


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    bad = []

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated() as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for name in ("Atlas", "Boutique en ligne", "Météo", f"Piège {TRAP}"[:60]):
            s.web.call("POST", "/api/projects", {"name": name, "git": True})
        slugs = [p["slug"] for p in s.web.call("GET", "/api/projects")]
        for i, (title, days, answer) in enumerate([
            ("Ajoute un export CSV des commandes", 0, "C'est fait.\n\n- `export.py` écrit le fichier\n- un test couvre les accents\n\n```python\nprint('été')\n```\n\n| Fichier | Lignes |\n|---|---|\n| export.py | 42 |"),
            ("Pourquoi la page d'accueil est lente ?", 1, "Deux requêtes se répètent pour chaque produit. [Voir](https://example.com/a)"),
            (f"Titre piégé {TRAP}", 3, f"Réponse {TRAP} [lien](javascript:window.__piege=1)"),
            ("Prépare la migration de la base de données vers la nouvelle version, avec un retour en arrière possible à chaque étape", 20, "Voici le plan."),
        ]):
            talk(s.tmp / "home", s.tmp / "projets" / slugs[i % len(slugs)], f"0000000{i}-0000-4000-8000-000000000000", title, days, answer)
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS.update({k: (w, h, False, "dark" if th == "oled" else th, lang) for k, (w, h, th, lang) in LOOKS.items()})
        try:
            tab = None

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 250))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def look(name):
                nonlocal tab
                _w, _h, theme, lang = LOOKS[name]
                tab = screens.Tab(chrome, name)
                tab("Page.addScriptToEvaluateOnNewDocument", source=f"""if (!localStorage.getItem('blinkercode.lang')) {{ localStorage.setItem('blinkercode.lang', '{lang}');
                    localStorage.setItem('blinkercode.theme', '{'dark' if theme == 'oled' else theme}'); {"localStorage.setItem('blinkercode.oled', '1');" if theme == 'oled' else ''} }}""")
                tab("Page.navigate", url=d + "/")

            # --- association, une fois
            look("clair")
            expect(tab.until("!!document.querySelector('#pair')"), "page d'association")
            shot("1-association")
            tab.js("(() => { const f = document.querySelector('#pair'); f.link.value = 'coucou'; f.link.dispatchEvent(new Event('input')); })()")
            expect(tab.until("document.querySelector('#pair-err').textContent.length > 10"), "lien invalide expliqué")
            tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {json.dumps(s.link())}; f.link.dispatchEvent(new Event('input')); f.name.value = 'Bureau d’Alex'; }})()")
            expect(tab.until("!document.querySelector('#pair-to').hidden && !document.querySelector('#pair-err').textContent"), "serveur annoncé avant d'associer")
            shot("2-lien")
            tab.js("document.querySelector('#pair button').click()")
            expect(tab.until("!!document.querySelector('.pair-code')"), "code affiché")
            shot("3-code")
            dev = s.devices()[0]
            expect(tab.js("document.querySelector('.pair-code').textContent.replace(/\\s/g, '')") == dev["code"], "même code que dans BlinkerCode")
            s.web.call("POST", f"/api/devices/{dev['id']}/approve", {})
            expect(tab.until("!!document.querySelector('.side .nav a')", 10), "accueil ouvert après validation")
            s.web.call("POST", f"/api/projects/{slugs[0]}/claude/repo/open", {"mode": "default"})
            expect(tab.until("document.querySelectorAll('#side-agents .ag-row').length === 1", 12), "agent ouvert ailleurs : apparu tout seul")

            # --- chaque écran, dans chaque apparence
            for name in LOOKS:
                if name != "clair":
                    look(name)
                expect(tab.until("document.querySelectorAll('.side .nav a:not([hidden])').length === 5 && !!document.querySelector('.home #rec a') && document.documentElement.dataset.link === 'up' && !document.querySelector('#desk-link').textContent", 10), f"{name} : accueil complet, connecté")
                shot(f"{name}-accueil")
                for page, ready in (("#/parametres", ".desk-set"), ("#/agents", "#hist .asbtn"), (None, "#past-form"), ("#/rien", ".empty")):
                    if page:
                        tab.js(f"location.hash = {json.dumps(page)}")
                    else:
                        tab.js("document.querySelector('#hist .asbtn').click()")
                    expect(tab.until(f"!!document.querySelector({json.dumps(ready)})"), f"{name} : {page or 'conversation'}")
                    shot(f"{name}-{(page or 'conversation').strip('#/')}")
                wide = tab.js("[...document.querySelectorAll('body *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && r.right > innerWidth + 1 && !e.closest('pre, .ellipsis, .sr'); }).map((e) => e.className || e.tagName).slice(0, 5)")
                expect(not wide, f"{name} : rien ne déborde {wide or ''}")
                en = tab.js("[document.documentElement.lang, document.documentElement.dataset.theme]")
                expect(en == [LOOKS[name][3], "light" if LOOKS[name][2] == "light" else "dark"], f"{name} : langue et thème {en}")
            # --- texte piégé, liens
            past = lambda text: (tab.js("location.hash = '#/agents'"), tab.until("document.querySelectorAll('#hist .asbtn').length === 4"), tab.js(f"[...document.querySelectorAll('#hist .asbtn')].find((a) => a.textContent.includes('{text}')).click()"))  # noqa: E731
            past("piégé")
            tab.until("document.querySelector('.desk-talk')?.textContent.includes('Réponse')")
            time.sleep(0.3)
            expect(tab.js("window.__piege === undefined"), "texte piégé sans effet")
            past("lente")
            tab.until("!!document.querySelector('.desk-talk a[href^=\"https://example\"]')")
            tab.js("document.querySelector('.desk-talk a[href^=\"https://example\"]').click()")
            time.sleep(0.3)
            expect([x for x in (s.tmp / "pc/host.log").read_text().splitlines() if x.startswith("browse")] == ["browse https://example.com/a"] and tab.js("location.origin") == d, "lien ouvert dans le navigateur, pas dans la fenêtre")
            # --- filtre
            tab.js("location.hash = '#/agents'")
            tab.until("document.querySelectorAll('#hist .asbtn').length === 4")
            tab.js("(() => { const q = document.querySelector('#hq'); q.value = 'csv'; q.dispatchEvent(new Event('input')); })()")
            expect(tab.js("document.querySelectorAll('#hist .asbtn').length") == 1, "filtre des conversations")
            errors = [e for e in tab.errors if "404" not in e]
            expect(not errors, f"aucune erreur JavaScript {errors or ''}")
            # --- coupure, puis retrait
            s.gw.terminate()
            s.gw.wait()
            expect(tab.until("!!document.querySelector('#desk-link .dot.err')", 15), "coupure annoncée")
            tab.js("document.querySelector('.mobar [data-side=open]').click()")
            time.sleep(0.3)
            shot("petit-hors-ligne")
            expect(tab.js("document.querySelector('.side').getBoundingClientRect().left") == 0, "fenêtre étroite : la liste s'ouvre")
            s.start_gateway()
            expect(tab.until("document.documentElement.dataset.link === 'up'", 40), "reconnecté tout seul")
            s.web.call("DELETE", f"/api/devices/{s.devices()[0]['id']}")
            expect(tab.until("!!document.querySelector('#pair')", 30), "PC retiré dans BlinkerCode : retour à l'association")
            expect(tab.js("!!document.querySelector('.pair-box .notice.warn')") and not (s.tmp / "pc/shared.key").exists(), "raison affichée, clé effacée")
            shot("petit-retire")
        finally:
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
