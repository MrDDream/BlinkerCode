#!/usr/bin/env python3
"""Notifications et réponses, verrou, réglages de ce PC, petite fenêtre du raccourci, conversations passées : dans Chrome, avec le vrai noyau.
Des fichiers posés à côté des réglages tiennent lieu de Windows (« devant », « refuse », « sans-hello » : core/examples/dev.rs).

    python3 tools/essai_bureau.py 1|2 [dossier des captures]      # 1 : notifications ; 2 : réglages, petite fenêtre, verrou"""
import base64
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import talk  # noqa: E402
from essai_projets import PNG  # noqa: E402
from essai_noyau import call  # noqa: E402
from isole import TALKS, desktop, isolated  # noqa: E402
import screens  # noqa: E402

THREE = "['alerts','autostart','tray'].map((k) => document.querySelector(`[data-k=${k}]`).checked).join()"


def main():
    part, shots, bad = sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None, []
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated(fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        pc = s.tmp / "pc"
        pc.mkdir(exist_ok=True)
        for n in ("Atlas", "Météo"):
            s.web.call("POST", "/api/projects", {"name": n, "git": True})
        for i in range(14):
            talk(s.tmp / "home", s.tmp / "projets/atlas", f"00000000-0000-4000-8000-0000000000{i:02}", f"Question {i} ?", i, "Réponse.")
        (pc / "ecran.png").write_bytes(PNG)
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        for n, w, h, theme, lang in (("bureau", 1280, 820, "light", "fr"), ("petite", 700, 500, "light", "fr"), ("petite-nuit", 700, 500, "dark", "en"), ("nuit", 1280, 820, "dark", "en")):
            screens.SCREENS[n] = (w, h, False, theme, lang)
        try:
            tab, j, tabs = None, json.dumps, []

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def click(sel, text=""):
                expect(tab.until(f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", 8), f"clic {sel} {text}")

            def look(name, page="/"):
                t = screens.Tab(chrome, name)
                tabs.append(t)
                _w, _h, _m, theme, lang = screens.SCREENS[name]
                t("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', {j(lang)}); localStorage.setItem('blinkercode.theme', {j(theme)});")
                t("Page.navigate", url=d + page)
                return t

            def log(kind):
                f = pc / "host.log"
                return [x.removeprefix(kind + " ") for x in f.read_text().splitlines() if x.startswith(kind)] if f.exists() else []

            def note(n, wait=30):
                """La n-ième notification montrée."""
                end = time.time() + wait
                while time.time() < end and len(log("notify")) <= n:
                    time.sleep(0.15)
                got = log("notify")
                return json.loads(got[n]) if len(got) > n else {}

            def act(what, **k):
                q = urllib.request.Request(f"{d}/essai/{what}", json.dumps(k).encode())
                return json.loads(urllib.request.urlopen(q, timeout=20).read())

            def said():
                return "".join(f.read_text() for f in (s.tmp / "home/.claude/projects").rglob("*.jsonl"))

            def later(fn, wait=10):
                end = time.time() + wait
                while time.time() < end:
                    if fn():
                        return True
                    time.sleep(0.15)
                return False
            tab = look("bureau")
            tab.until("!!document.querySelector('#pair')")
            tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); f.name.value = 'PC-Essai'; }})()")
            tab.until("!document.querySelector('#pair-to').hidden")
            click("#pair button")
            tab.until("!!document.querySelector('.pair-code')")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            main_tab = tab

            base = "/api/projects/atlas"
            tab.until("!!document.querySelector('.side')", 10)
            call(d, "POST", f"{base}/claude/repo/open", {"mode": "default", "continue": False})
            later(lambda: (call(d, "GET", f"{base}/chat") or {}).get("status") == "idle")
            if part == "1":
                # Conversations passées dans la barre
                expect(tab.until("document.querySelectorAll('#side-past .ag-row').length === 14", 10), "conversations passées dans la barre")
                shot("barre")
                tab.js("[...document.querySelectorAll('#side-past .ag-row')].find((x) => x.textContent.includes('Question 3 ?')).click()")
                expect(tab.until("!!document.querySelector('#past-form') && document.querySelector('#side-past [aria-current=page]')?.textContent.includes('Question 3 ?')"), "ouverte d'un clic, marquée dans la barre")

                # Une question arrive : notification avec deux réponses, jamais « toujours autoriser »
                call(d, "POST", f"{base}/chat/send", {"text": "lance la commande <b>", "files": [], "key": "k1"})
                a = note(0)
                expect(a.get("title") == "Claude attend ta réponse" and [b[1] for b in a["buttons"]] == ["o0", "o2"] and [b[0] for b in a["buttons"]] == ["Oui", "Non"], f"notification d'une question {a}")
                expect(act("rien")["waiting"] == 1, "une demande comptée pour l'icône")
                r = act("clic", tag=a["tag"], arg="o0")
                expect(r["shown"] is False and later(lambda: call(d, "GET", f"{base}/chat").get("status") != "waiting"), "réponse donnée depuis la notification, sans ouvrir la fenêtre")
                later(lambda: call(d, "GET", f"{base}/chat").get("status") == "idle")
                # Réponse trop tardive : la question n'est plus là
                call(d, "POST", f"{base}/chat/send", {"text": "encore une commande", "files": [], "key": "k2"})
                b = note(1)
                call(d, "POST", f"{base}/chat/answer", {"menu": call(d, "GET", f"{base}/chat")["menu"]["id"], "option": 2})
                expect(later(lambda: f"dismiss {b['tag']}" in (pc / "host.log").read_text()), "réponse donnée ailleurs : la notification s'efface")
                later(lambda: call(d, "GET", f"{base}/chat").get("status") == "idle")
                # Une longue réponse se termine : on répond en écrivant
                call(d, "POST", f"{base}/chat/send", {"text": "prends longtemps", "files": [], "key": "k3"})
                c = note(2, 25)
                expect(c.get("title") == "Claude a terminé" and c["reply"] and "longtemps" in c["text"], f"notification de fin {c}")
                act("clic", tag=c["tag"], arg="reply", text="merci & à demain")
                expect(later(lambda: said().count('"content":"merci & à demain"') == 1), "réponse écrite reçue une fois par l'IA")
                later(lambda: call(d, "GET", f"{base}/chat").get("status") == "idle")
                # Conversation à l'écran, fenêtre devant : rien à annoncer
                (pc / "devant").touch()
                tab.js("location.hash = '#/projets/atlas/claude'")
                tab.until("!!document.querySelector('.desk-head')")
                time.sleep(0.4)
                n = len(log("notify"))
                call(d, "POST", f"{base}/chat/send", {"text": "commande vue", "files": [], "key": "k4"})
                later(lambda: call(d, "GET", f"{base}/chat").get("status") == "waiting")
                time.sleep(4)
                expect(len(log("notify")) == n, "conversation déjà à l'écran : pas de notification")
                (pc / "devant").unlink()

            else:
                call(d, "POST", f"{base}/chat/send", {"text": "lance la commande", "files": [], "key": "k0"})
                later(lambda: call(d, "GET", f"{base}/chat").get("status") == "waiting")

                # Réglages de ce PC
                tab.js("location.hash = '#/parametres'")
                tab.until("!!document.querySelector('#set-pc [data-k=tray]')")
                expect(tab.js(THREE) == "true,false,true" and tab.js("document.querySelector('[data-act=pc-keys]').textContent") == "Ctrl + Alt + B", "réglages de départ")
                shot("reglages")
                tab.js("document.querySelector('#set-pc').scrollIntoView()")
                shot("reglages-bas")
                click("[data-k=autostart]")
                expect(later(lambda: log("apply")[-1:] == ["true true Ctrl+Alt+B"]), "démarrage avec Windows")

                def keys(**k):
                    tab.js(f"dispatchEvent(new KeyboardEvent('keydown', {{ bubbles: true, cancelable: true, ...{j(k)} }}))")
                for k, why in (({"key": "c", "ctrlKey": True}, "au moins deux touches"), ({"key": "€", "code": "KeyE", "ctrlKey": True, "altKey": True}, "écrire « € »")):
                    click("[data-act=pc-keys]")
                    keys(**k)
                    expect(tab.until(f"document.querySelector('#set-pc [role=alert]')?.textContent.includes({j(why)})"), f"raccourci refusé : {why}")
                    keys(key="Escape")
                click("[data-act=pc-keys]")
                keys(key="x", ctrlKey=True, altKey=True)
                expect(tab.until("document.querySelector('#set-pc [role=alert]')?.textContent.includes('Un autre programme')") and tab.js("document.querySelector('[data-act=pc-keys]').textContent") == "Ctrl + Alt + B", "raccourci déjà pris : l'ancien reste")
                click("[data-act=pc-keys]")
                keys(key="j", ctrlKey=True, shiftKey=True)
                expect(tab.until("document.querySelector('[data-act=pc-keys]').textContent === 'Ctrl + Maj + J'"), "raccourci changé")
                for k in ("Ctrl+C", "Alt+Ctrl+B", "Ctrl+Alt+<b>"):
                    call(d, "POST", "/app/prefs", {"shortcut": k}, expect=400)

                # Petite fenêtre
                tab = look("petite", "/quick.html")
                expect(tab.until("!!document.querySelector('#new-text') && document.querySelectorAll('#q-live .ag-row').length === 1", 10), "petite fenêtre prête, conversation ouverte proposée")
                shot("petite")
                expect(tab.js("document.documentElement.scrollHeight <= innerHeight && document.querySelector('.composer').getBoundingClientRect().right <= innerWidth"), "tout tient dedans")
                click("#new-p")
                tab.until("!!document.querySelector('.menu, .popover')")
                shot("petite-projets")
                tab.js("[...document.querySelectorAll('.menu button, .popover button')].find((x) => x.textContent.includes('Météo')).click()")
                click("[data-act=q-shot]")
                expect(tab.until("document.querySelector('#new-files .fchip.pic img')?.naturalWidth === 64"), "capture de l'écran jointe")
                tab.js("(() => { const t = document.querySelector('#new-text'); t.value = 'Regarde cette image'; t.dispatchEvent(new Event('input')); })()")
                shot("petite-ecrite")
                click("#new .csend")
                expect(later(lambda: "window quick-hide" in (pc / "host.log").read_text(), 15), "fenêtre cachée une fois la demande partie")
                expect(later(lambda: "Regarde cette image" in said() and "capture.png" in said(), 25), "demande et capture reçues par l'IA")
                expect(tab.js("document.querySelector('#new-text').value === '' && !document.querySelector('.fchip')"), "zone de saisie vidée")
                tab.js("document.querySelector('#new-text').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
                expect(later(lambda: log("window")[-1:] == ["quick-hide"] and log("window").count("quick-hide") == 2), "Échap la ferme")
                small = tab
                tab = look("petite-nuit", "/quick.html")
                tab.until("document.querySelectorAll('#q-live .ag-row').length === 2", 10)
                shot("petite-nuit")

                # Verrou : demandé avant d'être mis, puis rien ne sort de l'application
                tab = main_tab
                (pc / "refuse").touch()
                click("[data-k=lock]")
                expect(later(lambda: len(log("verify")) == 1) and tab.until("document.querySelector('[data-k=lock]').checked === false"), "verrou refusé si Windows ne reconnaît pas la personne")
                (pc / "refuse").unlink()
                click("[data-k=lock]")
                expect(later(lambda: call(d, "GET", "/app/prefs")["lock"]), "verrou mis")
                (pc / "refuse").touch()
                expect(act("verrou")["shown"] is True, "verrouillée")
                expect(tab.until("!!document.querySelector('.desk-locked[open]')") and small.until("!!document.querySelector('.desk-locked[open]')"), "les deux fenêtres sont couvertes")
                shot("verrou")
                for m, p in (("GET", "/api/projects"), ("GET", "/api/personal"), ("GET", "/app/prefs"), ("GET", "/app/diagnostic"), ("POST", "/app/shot"), ("POST", "/app/prefs"), ("POST", "/app/unpair"), ("POST", "/app/save")):
                    call(d, m, p, {} if m == "POST" else None, expect=423)
                st = call(d, "GET", "/app/state")
                expect(st == {"paired": True, "locked": True} and set(call(d, "GET", "/app/live?after=0")) == {"v", "link", "why", "locked"}, f"rien ne sort {st}")
                n = len(log("notify"))
                s.web.call("POST", f"{base}/chat/answer", {"menu": s.web.call("GET", f"{base}/chat")["menu"]["id"], "option": 2})
                later(lambda: s.web.call("GET", f"{base}/chat").get("status") == "idle")
                s.web.call("POST", f"{base}/chat/send", {"text": "commande cachée", "files": [], "key": "k5"})
                q = note(n)
                expect(q.get("title") == "Claude attend ta réponse" and not q["text"] and not q["name"] and not q["buttons"], f"verrouillée : le titre seulement {q}")
                r = act("clic", tag=q["tag"], arg="o0")
                expect(r["shown"] is True and s.web.call("GET", f"{base}/chat")["status"] == "waiting", "verrouillée : une réponse forgée n'est pas envoyée")
                click("[data-l=ask]")
                expect(tab.until("document.querySelector('.desk-locked .hint')?.textContent.includes('reconnu')") and call(d, "GET", "/api/projects", expect=423)["code"] == "locked", "mauvaise personne : reste verrouillée")
                (pc / "refuse").unlink()
                click("[data-l=ask]")
                expect(tab.until("!document.querySelector('.desk-locked')") and small.until("!document.querySelector('.desk-locked')"), "déverrouillée partout")
                expect(tab.until("location.hash.startsWith('#/projets/atlas/claude')"), "la conversation de la notification s'ouvre")
                tab.js("location.hash = '#/projets'")
                time.sleep(0.5)
                tab("Page.reload")
                time.sleep(2)
                expect(tab.js("location.hash") == "#/projets", "recharger n'y ramène pas")
                # Fermée puis rouverte : verrouillée d'entrée
                act("verrou")
                (pc / "refuse").touch()
                tab("Page.reload")
                expect(tab.until("!!document.querySelector('.desk-locked[open]') && !document.querySelector('.side')"), "à l'ouverture : l'écran de verrouillage seul")
                # La question posée d'elle-même doit être refusée avant : sinon elle ouvre, et il n'y a plus de bouton
                expect(tab.until("!document.hasFocus() || !!document.querySelector('.desk-locked .hint')?.textContent"), "sa première question est refusée")
                (pc / "refuse").unlink()
                (pc / "sans-hello").touch()
                click("[data-l=ask]")
                expect(tab.until("!!document.querySelector('.side')", 8), "Windows Hello retiré du PC : on n'est pas enfermé dehors")
                (pc / "sans-hello").unlink()
                # Alertes coupées, puis PC retiré : plus de verrou, plus d'écoute
                call(d, "POST", "/app/prefs", {"alerts": False})
                n = len(log("notify"))
                s.web.call("POST", f"{base}/chat/answer", {"menu": s.web.call("GET", f"{base}/chat")["menu"]["id"], "option": 2})
                later(lambda: s.web.call("GET", f"{base}/chat").get("status") == "idle")
                s.web.call("POST", f"{base}/chat/send", {"text": "commande sans bruit", "files": [], "key": "k6"})
                time.sleep(5)
                expect(len(log("notify")) == n, "notifications coupées")
                tab = look("nuit")
                tab.until("!!document.querySelector('#new')", 10)
                tab.js("location.hash = '#/parametres'")
                tab.until("!!document.querySelector('#set-pc [data-k=tray]')")
                shot("reglages-nuit")
                call(d, "POST", "/app/unpair", {})
                expect(call(d, "GET", "/app/prefs")["lock"] is False, "serveur retiré : le verrou part avec lui")
            for t in tabs:
                errors = [e for e in t.errors if not e.startswith("journal")]  # les refus attendus y sont aussi
                expect(not errors, f"aucune erreur de script {errors[:3]}")
        finally:
            chrome.close()
    print("\n" + (f"{len(bad)} échec(s)" if bad else "Tout est bon."))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
