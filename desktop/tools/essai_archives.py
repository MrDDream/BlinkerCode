#!/usr/bin/env python3
"""Archives communes au web et au PC, et dernière permission choisie retenue : les deux interfaces, sur le même serveur jetable.

    python3 tools/essai_archives.py [dossier des captures]"""
import base64
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import talk  # noqa: E402
from isole import desktop, isolated  # noqa: E402
from smoke import PASSWORD  # noqa: E402
import screens  # noqa: E402

TITLES = "[...document.querySelectorAll('#hist .asbtn .ellipsis:first-child')].map((x) => x.textContent)"
SIDE = "[...document.querySelectorAll('#side-past .ag-row .two > :first-child')].map((x) => x.textContent)"


def main():
    shots, bad, j = Path(sys.argv[1]) if len(sys.argv) > 1 else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated() as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True})
        for i in range(6):
            talk(s.tmp / "home", s.tmp / "projets/atlas", f"00000000-0000-4000-8000-0000000000{i:02}", f"Question {i} ?", i, "Réponse.")
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS["bureau"] = (1280, 900, False, "light", "fr")
        try:
            def page(url):
                t = screens.Tab(chrome, "bureau")
                t("Page.addScriptToEvaluateOnNewDocument", source="localStorage.setItem('blinkercode.lang', 'fr');")
                t("Page.navigate", url=url)
                return t

            def shot(t, name):
                if shots:
                    t.js("new Promise((r) => setTimeout(r, 400)).then(() => 1)")
                    (shots / f"{name}.png").write_bytes(base64.b64decode(t("Page.captureScreenshot")["data"]))

            def click(t, sel, text=""):
                expect(t.until(f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", 8), f"clic {sel} {text}")

            def kept():
                return [x["id"][-1] for x in s.web.call("GET", "/api/personal")["archived"]]

            web = page(f"http://127.0.0.1:{s.port}/")
            web.until("!!document.querySelector('input[type=password]')")
            web.js(f"(() => {{ const i = document.querySelector('input[type=password]'); i.value = {j(PASSWORD)}; i.dispatchEvent(new Event('input', {{ bubbles: true }})); i.form.requestSubmit(); }})()")
            web.until("!!document.querySelector('.side')", 15)
            pc = page(d + "/")
            pc.until("!!document.querySelector('#pair')")
            pc.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); f.name.value = 'PC'; }})()")
            pc.until("!document.querySelector('#pair-to').hidden")
            click(pc, "#pair button")
            pc.until("!!document.querySelector('.pair-code')")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            expect(pc.until(f"{SIDE}.length === 6", 12), "barre du PC : les 6 conversations")

            # Du web vers le PC
            web.js("location.hash = '#/agents'")
            expect(web.until(f"{TITLES}.length === 6", 10), "page Agents du web : les 6 conversations")
            shot(web, "web-avant")
            web.js("[...document.querySelectorAll('#hist .list-row')].find((x) => x.textContent.includes('Question 2')).querySelector('[data-arch]').click()")
            expect(web.until(f"{TITLES}.length === 5 && !{TITLES}.includes('Question 2 ?')"), "archivée sur le web : retirée de la liste")
            expect(kept() == ["2"], f"gardée par le serveur {kept()}")
            pc.js("document.dispatchEvent(new Event('visibilitychange'))")
            expect(pc.until(f"{SIDE}.length === 5 && !{SIDE}.includes('Question 2 ?')", 10), "retirée aussi de la barre du PC")
            click(web, "#hist-a", "Voir les archives")
            expect(web.until(f"{TITLES}.join() === 'Question 2 ?' && document.querySelector('#hist-t').textContent === 'Archives'"), "archives du web")
            shot(web, "web-archives")
            web.js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }))")
            web.until("document.activeElement.id === 'pal-q'")
            web.js("(() => { const q = document.querySelector('#pal-q'); q.value = 'question 2'; q.dispatchEvent(new Event('input')); })()")
            expect(web.until("[...document.querySelectorAll('#pal-list li')].some((x) => x.textContent.includes('Question 2 ?'))"), "la recherche la trouve toujours")
            web.js("document.querySelector('dialog[open]').close()")

            # Du PC vers le web
            pc.js("[...document.querySelectorAll('#side-past .ag-row')].find((x) => x.textContent.includes('Question 4')).click()")
            pc.until("!!document.querySelector('#past-form')")
            click(pc, "[data-act=desk-more]")
            click(pc, ".menu button", "Archiver la conversation")
            expect(pc.until(f"{SIDE}.length === 4", 8) and kept() == ["2", "4"], f"archivée sur le PC {kept()}")
            pc.js("document.querySelector('#side-past [data-past]').click()")
            click(pc, ".pastpop button", "Archives")
            expect(pc.until(f"{SIDE}.length === 2"), "archives dans la barre du PC")
            shot(pc, "pc-archives")
            pc.js("document.querySelector('.pastpop [data-arc=\"0\"]').click()")
            expect(pc.until(f"{SIDE}.length === 4"), "et retour aux conversations")
            web("Page.reload")
            expect(web.until(f"{TITLES}.length === 4", 12), "le web montre les conversations, sans les deux archivées")
            click(web, "#hist-a", "Voir les archives")
            web.until(f"{TITLES}.length === 2")
            click(web, "#hist [data-arch]")
            expect(web.until(f"{TITLES}.length === 1"), "sortie des archives")
            click(web, ".toast button", "Annuler")
            expect(web.until(f"{TITLES}.length === 2") and len(kept()) == 2, "annulée : remise dans les archives")

            # Dernière permission choisie
            for t, hash_, chip, item in ((web, "#/", "#hc-m", "[data-act=hc-mode]"), (pc, "#/", "#new-m", "[data-act=new-mode]")):
                who = "web" if t is web else "PC"
                t.js(f"location.hash = {j(hash_)}")
                t.until(f"document.querySelector({j(chip)})?.textContent.trim().length > 1")
                time.sleep(0.5)
                first = t.js(f"document.querySelector({j(chip)}).textContent.trim()")
                click(t, item)
                other = t.js("[...document.querySelectorAll('.menu button')].find((b) => b.getAttribute('aria-checked') === 'false').textContent.trim()")
                click(t, ".menu button", other)
                t("Page.reload")
                t.until("!!document.querySelector('.side')", 12)
                t.js(f"location.hash = {j(hash_)}")  # un serveur neuf envoie d'abord à l'accueil de bienvenue
                expect(other != first and t.until(f"document.querySelector({j(chip)})?.textContent.trim() === {j(other)}", 12), f"{who} : « {other} » retenu au lieu de « {first} » (affiché : {t.js(f'document.querySelector({j(chip)})?.textContent')}, gardé : {t.js("localStorage.getItem('blinkercode.mode.claude')")})")
            click(web, "[data-act=home-agent]") if web.js("!!document.querySelector('[data-act=home-agent]')") else None
            expect(web.until("document.querySelector('.startdlg input[name=mode]:checked')?.closest('label').innerText.includes(document.querySelector('#hc-m').textContent.trim())"), "web : même permission dans la fenêtre de lancement")
            for t, who in ((web, "web"), (pc, "PC")):
                errors = [e for e in t.errors if not any(x in e for x in ("404", "401", "/app/prefs"))]  # pas encore connecté ; raccourci du PC déjà pris par un autre essai
                expect(not errors, f"{who} : aucune erreur JavaScript {errors or ''}")
        finally:
            chrome.close()
    print("\nTout est OK" if not bad else f"\n{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
