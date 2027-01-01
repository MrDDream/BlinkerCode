#!/usr/bin/env python3
"""Écrire, joindre, répondre à une commande, à un formulaire et à un plan, reprendre une conversation : dans Chrome, face à un BlinkerCode
isolé et un faux Claude.

    python3 tools/essai_conversation.py 1|2 [dossier des captures] [thème] [largeur]      # deux moitiés, à lancer ensemble"""
import base64
import contextlib
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import TRAP, talk  # noqa: E402
from isole import TALKS, desktop, isolated  # noqa: E402
import screens  # noqa: E402

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def main():
    part = sys.argv[1]
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    bad = []

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
            with contextlib.suppress(Exception):
                print("       ", tab.js("[...document.querySelectorAll('.toast, .notice')].map((x) => x.textContent).join(' | ') + ' ' + location.hash"), tab.errors[-2:])
                shot(f"echec-{part}-{len(bad)}")
            if len(bad) == 3:
                sys.exit("trop d'échecs")
    tab = None
    with isolated(fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        for name in ("Atlas", "Boutique en ligne"):
            s.web.call("POST", "/api/projects", {"name": name, "git": True})
        s.web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
        (s.tmp / "data/photo-profil").write_bytes(PNG)
        old = "00000000-0000-4000-8000-000000000001"
        talk(s.tmp / "home", s.tmp / "projets/atlas", old, "Pourquoi la page d'accueil est lente ?", 1, "Deux requêtes se répètent pour chaque produit.")
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        theme, wide = (sys.argv[3:4] or ["light"])[0], int((sys.argv[4:5] or [1280])[0])
        screens.SCREENS["bureau"] = (wide, 820, False, "dark" if theme == "oled" else theme, "fr")
        try:
            tab = screens.Tab(chrome, "bureau")
            tab("Page.addScriptToEvaluateOnNewDocument", source="localStorage.setItem('blinkercode.lang', localStorage.getItem('blinkercode.lang') || 'fr'); localStorage.setItem('blinkercode.lastp', localStorage.getItem('blinkercode.lastp') || 'atlas'); "
                + f"localStorage.setItem('blinkercode.theme', '{'dark' if theme == 'oled' else theme}');" + ("localStorage.setItem('blinkercode.oled', '1');" if theme == "oled" else ""))
            tab("Page.navigate", url=d + "/")
            j = json.dumps

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def click(sel, text=""):
                ok = tab.until(f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && (x.getClientRects().length || x.closest('.side')) && !x.disabled); if (e) e.click(); return !!e; }})()", 8)
                if not ok:
                    expect(False, f"bouton {sel} {text}")

            def write(sel, text):
                tab.js(f"(() => {{ const e = document.querySelector({j(sel)}); e.value = {j(text)}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")

            def enter(sel):
                tab.js(f"document.querySelector({j(sel)}).dispatchEvent(new KeyboardEvent('keydown', {{ key: 'Enter', bubbles: true, cancelable: true }}))")

            def drop(sel, name, size, kind="text/plain"):
                tab.js(f"(() => {{ const t = new DataTransfer(); t.items.add(new File([new Uint8Array({size}).fill(65)], {j(name)}, {{ type: {j(kind)} }})); document.querySelector({j(sel)}).dispatchEvent(new DragEvent('drop', {{ dataTransfer: t, bubbles: true, cancelable: true }})); }})()")

            def says(text, sec=15):
                return tab.until(f"(document.querySelector('#chat-list')?.textContent || '').includes({j(text)})", sec)

            def sent():
                f = max((s.tmp / "home/.claude/projects").rglob("*.jsonl"), key=lambda p: p.stat().st_mtime)
                return [r["message"]["content"] for r in map(json.loads, f.read_text().splitlines()) if r["type"] == "user"]
            tab.until("!!document.querySelector('#pair')")
            write("#pair [name=link]", s.link())
            tab.until("!document.querySelector('#pair-to').hidden")
            click("#pair button")
            tab.until("!!document.querySelector('.pair-code')")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            expect(tab.until("!!document.querySelector('#new-p .ellipsis')", 10), "accueil : zone de saisie")
            expect(tab.until("document.querySelector('#side-name').textContent === 'Alex Martin' && document.querySelector('#side-av img')?.naturalWidth === 1"), "nom et photo du compte")
            shot("01-accueil")

            if part == "1":
                # --- nouvelle conversation, avec un fichier
                write("#new-text", f"Bonjour, ajoute un export {TRAP}")
                drop("#new", "données été.csv", 1_000_000)
                expect(tab.until("document.querySelectorAll('#new-files .fchip').length === 1"), "fichier ajouté à la demande")
                shot("02-demande")
                enter("#new-text")
                expect(tab.until("!!document.querySelector('#desk-queue .bub')", 12), "message en attente pendant le démarrage")
                shot("03-attente")
                expect(says("Reçu : Bonjour, ajoute un export"), "message reçu et réponse affichée")
                expect(not tab.js("document.querySelector('#desk-queue').textContent"), "plus rien en attente")
                got = sent()
                expect(len(got) == 1 and TRAP in got[0] and "données été.csv" in got[0], f"envoyé une seule fois, avec le fichier {len(got)}")
                expect(tab.js("window.__piege === undefined"), "texte piégé sans effet")
                shot("04-conversation")

                # --- réponse avec un fichier, puis téléchargement
                drop("#chat", "note.txt", 12)
                tab.until("document.querySelectorAll('#chat-files .fchip').length === 1 && !document.querySelector('#chat-files .spin')")
                write("#chat-text", "Voilà la note")
                enter("#chat-text")
                expect(says("Reçu : Voilà la note"), "suite de la conversation, avec un fichier")
                click("#chat-list .bub .fchip", "note.txt")
                expect(tab.until("[...document.querySelectorAll('.toast')].some((x) => x.textContent.includes('Téléchargements'))"), "fichier enregistré")
                saved = list((s.tmp / "pc/Telechargements").iterdir())
                expect([f.name for f in saved] == ["note.txt"] and saved[0].read_bytes() == b"A" * 12 and tab.js("location.pathname") == "/", f"contenu exact {saved}")
                click(".toast button", "Ouvrir le dossier")
                time.sleep(0.4)
                expect("reveal note.txt" in (s.tmp / "pc/host.log").read_text(), "dossier montré")

                # --- commande à approuver
                write("#chat-text", "lance la commande")
                enter("#chat-text")
                expect(tab.until("document.querySelectorAll('#chat-list .ask-opts .btn').length === 3", 12), "commande à approuver")
                expect(tab.js("[...document.querySelectorAll('[data-act=aview]')].every((x) => !x.getClientRects().length)"), "aucun bouton vers un terminal")
                shot("05-commande")
                write("#chat-text", "écrit pendant la question")
                enter("#chat-text")
                expect(tab.until("!!document.querySelector('#desk-queue .bub')") and len(sent()) == 3, "écrit pendant une question : gardé, pas tapé à sa place")
                tab.js("location.hash = '#/'")
                expect(tab.until("document.querySelectorAll('#todo .ask-opts .btn').length === 3", 10), "la question est aussi sur l'accueil")
                shot("06-accueil-question")
                click("#todo .ask-opts .btn", "Non")
                expect(tab.until("!document.querySelector('#todo .ask')", 12), "répondu depuis l'accueil")
                time.sleep(3)
                expect(sent()[-1] == "écrit pendant la question", f"le message en attente est parti ensuite {sent()[-1]}")
                expect(tab.js("!!document.querySelector('#new-open .switch')"), "accueil : conversation déjà ouverte annoncée")
                click("#side-agents .ag-row")
                expect(says("Choix : No"), "choix reçu par l'IA")

                # --- formulaire
                write("#chat-text", "pose tes questions")
                enter("#chat-text")
                expect(tab.until("!!document.querySelector('#chat-list .aform')", 12), "formulaire affiché")
                tab.js("document.querySelector('.aform input[value=\"0\"]').click()")
                shot("07-formulaire")
                click(".aform [type=submit]")
                tab.js("[...document.querySelectorAll('.aform fieldset:not([hidden]) input[type=checkbox]')].filter((x) => ['0', '2'].includes(x.value)).forEach((x) => x.click())")
                shot("08-formulaire-fin")
                click(".aform [type=submit]")
                expect(says("Réponses : CSV ; Date, Total", 25), "réponses reçues par l'IA")

                # --- plan : changer, puis approuver
                write("#chat-text", "prépare un plan")
                enter("#chat-text")
                expect(tab.until("!!document.querySelector('#chat-list .aplan h1')", 12), "plan affiché en entier")
                shot("09-plan")
                click(".aplan [data-act=plan-edit]")
                write(".aplan textarea", "ajoute un second plan")
                click(".aplan-f .btn")
                expect(tab.until("document.querySelectorAll('#chat-list .bub').length > 0 && [...document.querySelectorAll('#chat-list .bub')].some((x) => x.textContent.includes('second plan')) && !!document.querySelector('.aplan')", 20), "remarque envoyée, nouveau plan")
                time.sleep(2)  # le serveur refuse deux réponses de suite au même plan, celui-ci est identique
                click(".aplan .btn.primary[data-act=menu-answer]")
                expect(says("Choix : Yes, and use auto mode", 12), "plan approuvé")
            else:
                write("#new-text", "Première demande")
                enter("#new-text")
                expect(says("Reçu : Première demande", 20), "conversation ouverte")

                # --- question au clavier
                write("#chat-text", "demande au clavier")
                enter("#chat-text")
                expect(tab.until("!document.querySelector('#desk-keys').hidden", 12), "touches proposées")
                shot("10-clavier")
                click("#desk-keys [data-key=Down]")
                time.sleep(0.8)
                click("#desk-keys [data-key=Enter]")
                expect(says("Choix : bleu"), "touches reçues")
                expect(tab.until("document.querySelector('#desk-keys').hidden"), "touches retirées ensuite")

                # --- brouillon gardé, renommer, épingler
                write("#chat-text", "brouillon commencé")
                tab.js("location.hash = '#/parametres'")
                tab.until("!!document.querySelector('.desk-set')")
                click("#side-agents .ag-row")
                expect(tab.until("document.querySelector('#chat-text')?.value === 'brouillon commencé'"), "brouillon retrouvé")
                write("#chat-text", "")
                tab.until("!!document.querySelector('#dh-pin button')")
                click("[data-act=desk-more]")
                shot("11-menu")
                click(".menu button", "Renommer")
                write("dialog input", "Export des commandes")
                click("dialog .btn.primary")
                expect(tab.until("document.querySelector('#dh-t').textContent === 'Export des commandes'", 8), "renommée")
                click("#dh-pin button")
                expect(tab.until("!!document.querySelector('#side-pins .pinrow')"), "épinglée")

                # --- reprise d'une conversation passée
                tab.js("location.hash = '#/agents'")
                click("#hist .asbtn", "lente")
                expect(tab.until("!!document.querySelector('#past-form')"), "conversation passée")
                shot("12-passee")
                write("#past-text", "Et maintenant ?")
                enter("#past-text")
                expect(tab.until("!!document.querySelector('dialog[open]')"), "accord demandé avant de fermer l'autre")
                shot("13-fermer")
                click("dialog .btn.danger")
                expect(says("Reçu : Et maintenant ?", 20) and says("Deux requêtes se répètent"), "reprise avec son contenu, message envoyé")
                click("#side-pins .ag-row")
                expect(tab.until("document.querySelector('#past-text') && document.querySelector('#dh-t').textContent.includes('Export des commandes')", 8), "épingle ouverte dans la fenêtre")

                # --- nouvelle conversation à la place de l'ancienne, puis fermeture
                click("#side-agents [data-side=free]")
                tab.until("!!document.querySelector('#new-open .switch')")
                click("#new-open .switch")
                expect(tab.until("!document.querySelector('#new-m').hidden"), "nouvelle conversation : mode au choix")
                shot("14-nouvelle")
                write("#new-text", "Tout neuf")
                enter("#new-text")
                expect(says("Reçu : Tout neuf", 20) and tab.js("document.querySelectorAll('#chat-list .bub').length") == 1, "conversation neuve")
                click("[data-act=desk-more]")
                click(".menu button", "Fermer la session")
                click("dialog .btn.danger")
                expect(tab.until("(document.querySelector('.chat-empty')?.textContent || '').includes('pas ouvert')", 10), "session fermée")
                shot("15-fermee")
            errors = [e for e in tab.errors if "404" not in e and "409" not in e]
            expect(not errors, f"aucune erreur JavaScript {errors or ''}")
        finally:
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
