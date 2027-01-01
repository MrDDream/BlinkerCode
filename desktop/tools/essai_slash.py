#!/usr/bin/env python3
"""« / » dans une zone de saisie : la liste des skills et commandes, au clavier et à la souris, sur l'accueil et dans une conversation.

    python3 tools/essai_slash.py web|client|tel [dossier des captures]

Les trois parties ne dépendent pas l'une de l'autre : à lancer en même temps."""
import base64
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import PASSWORD, TALKS, desktop, isolated  # noqa: E402
import screens  # noqa: E402

KEYS = {"Enter": 13, "Escape": 27, "ArrowDown": 40, "ArrowUp": 38, "Tab": 9}


def main():
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    if part not in ("web", "client", "tel"):
        sys.exit(__doc__)
    shots, bad, j = Path(sys.argv[2]) if len(sys.argv) > 2 else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated(fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("POST", "/api/projects", {"name": "Atlas", "opts": {"git": True}})
        for n, desc in (("relire", "Quand on demande de relire du code"), ("publier", "Quand on met le site en ligne"), ("resume-hebdo", "Quand on fait le point de la semaine")):
            s.web.call("POST", "/api/skills", {"name": n, "description": desc, "body": "x", "all": True})
        P = "/api/projects/atlas"
        s.web.call("POST", f"{P}/claude/repo/open", {"trust": True})
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS["large"], screens.SCREENS["tel"] = (1360, 820, False, "light", "fr"), (412, 860, True, "dark", "fr")
        size = "tel" if part == "tel" else "large"
        try:
            tab = screens.Tab(chrome, size)
            tab("Network.enable")
            tab("Network.setBypassServiceWorker", bypass=True)
            # Sans écran, Chrome se croit sans souris : Entrée irait à la ligne
            tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', 'fr'); localStorage.setItem('blinkercode.lastp', 'atlas'); localStorage.setItem('blinkercode.theme', {j(screens.SCREENS[size][3])}); {'' if part == 'tel' else "const mm = window.matchMedia.bind(window); window.matchMedia = (q) => (q === '(pointer: fine)' ? { matches: true } : mm(q));"} addEventListener('unhandledrejection', (e) => (window.__bad ??= []).push(String(e.reason)));")
            root = d if part == "client" else f"http://127.0.0.1:{s.port}"
            tab("Page.navigate", url=root)
            if part != "client":
                tab.until("document.readyState === 'complete' && !!document.querySelector('input[type=password]')", 15)
                r = tab.js(f"fetch('/api/login', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json', 'X-BlinkerCode': '1' }}, body: {j(j({'password': PASSWORD}))} }}).then((r) => r.status)")
                expect(r == 200, f"connexion {r}")
                tab("Page.navigate", url=root + "/?v=1#/")

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{part}-{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def until(js, what, wait=10):
                ok = tab.until(js, wait)
                expect(ok, what)
                if not ok:
                    print("       ", tab.js("location.hash + ' ' + document.body.innerText.slice(-300)"), tab.errors[-2:])
                    shot(f"echec-{len(bad)}")

            def key(k):
                for kind in ("keyDown", "keyUp"):
                    tab("Input.dispatchKeyEvent", type=kind, key=k, code=k, windowsVirtualKeyCode=KEYS[k], text="\r" if k == "Enter" and kind == "keyDown" else "")

            def put(sel, text):
                tab.js(f"(() => {{ const e = document.querySelector({j(sel)}); e.focus(); e.value = ''; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
                tab("Input.insertText", text=text)

            names = "[...document.querySelectorAll('.slash:not([hidden]) .sl-n b')].map((e) => e.textContent).join()"
            value = lambda sel: tab.js(f"document.querySelector({j(sel)}).value")  # noqa: E731
            shut = "!document.querySelector('.slash:not([hidden])')"
            home = "#new-text" if part == "client" else "#hc-text"

            if part == "client":
                until("!!document.querySelector('#pair')", "page d'association")
                s.admin()
                tab.js(f"(() => {{ const e = document.querySelector('#pair [name=link]'); e.value = {j(s.desk_link())}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
                until("!document.querySelector('#pair-to').hidden", "lien lu")
                tab.js("document.querySelector('#pair button.primary, #pair button').click()")
                until("!!document.querySelector('.pair-code')", "code affiché")
                s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})

            else:
                until("location.hash.startsWith('#/bienvenue')", "assistant de bienvenue, passé")
                tab.js("location.hash = '#/'")

            # Accueil : premier message, donc ni /compact ni /context
            until(f"!!document.querySelector('{home}')?.getClientRects().length && /Atlas/.test(document.querySelector('.composer').textContent)", "accueil prêt", 20)
            tab.errors.clear()  # avant l'association, l'application refuse exprès certaines demandes
            put(home, "/")
            until(f"{names} === '/init,/code-review,/security-review,/publier,/relire,/resume-hebdo'", "accueil : les commandes puis les skills")
            until("(() => { const b = document.querySelector('.slash:not([hidden])').getBoundingClientRect(); return b.height > 100 && b.top >= 0 && b.bottom <= innerHeight + 1 && b.left >= 0 && b.right <= innerWidth && document.documentElement.scrollWidth <= innerWidth; })()", "accueil : la liste tient dans l'écran")
            shot("accueil")
            put(home, "lis /etc/hosts")
            until(shut, "un « / » au milieu d'un message n'ouvre rien")
            put(home, "")

            # Conversation
            tab.js("location.hash = '#/projets/atlas/claude'")
            box = "#chat-text"
            until(f"!!document.querySelector('{box}')?.getClientRects().length", "conversation prête", 20)
            put(box, "/")
            until(f"{names} === '/compact,/context,/init,/code-review,/security-review,/publier,/relire,/resume-hebdo'", "conversation : tout ce que Claude comprend")
            until("(() => { const b = document.querySelector('.slash:not([hidden])').getBoundingClientRect(), f = document.querySelector('#chat-form').getBoundingClientRect(); return b.top >= 0 && b.bottom <= f.top && b.right <= innerWidth; })()", "conversation : au-dessus de la zone de saisie")
            until("[...document.querySelectorAll('.slash .sl-h')].map((e) => e.textContent).join() === 'Commandes de Claude,Skills'", "deux groupes titrés")
            shot("conversation")
            key("ArrowUp")
            until("document.querySelector('.slash [aria-selected=true] b').textContent === '/resume-hebdo'", "flèche haut : revient par la fin")
            key("Escape")
            until(shut, "Échap ferme la liste")
            expect(value(box) == "/", "Échap garde ce qui est écrit")
            put(box, "/re")
            until(f"{names}.endsWith('/relire,/resume-hebdo')", "filtre : le début du nom d'abord")
            key("ArrowDown")
            key("Enter")
            until(f"document.querySelector('{box}').value === '/resume-hebdo '", "Entrée écrit la commande choisie, sans l'envoyer")
            until(shut, "liste fermée après le choix")
            put(box, "/rel")
            until(f"{names} === '/code-review,/security-review,/relire' || {names} === '/code-review,/relire'", "filtre : les deux groupes restent")
            until("document.querySelector('.slash [aria-selected=true] b').textContent === '/relire'", "le nom le plus proche est choisi d'avance, même dans le second groupe")
            put(box, "/semaine")
            until(f"{names} === '/resume-hebdo'", "filtre : par la description")
            put(box, "/pub")
            until(f"{names} === '/publier'", "filtre : un seul reste")
            tab.js("window.__old = 1")
            r = tab.js("(() => { const b = document.querySelector('.slash [data-i=\"0\"]').getBoundingClientRect(); return [b.left + 40, b.top + 12]; })()")
            for kind in ("mousePressed", "mouseReleased"):
                tab("Input.dispatchMouseEvent", type=kind, x=r[0], y=r[1], button="left", clickCount=1)
            until(f"document.querySelector('{box}').value === '/publier ' && document.activeElement.id === 'chat-text'", "clic : écrit, et le curseur reste dans le message")
            if part != "tel":
                put(box, "/relire")
                until(f"{names} === '/relire'", "nom écrit en entier")
                key("Enter")
                until(f"document.querySelector('{box}').value === ''", "Entrée l'envoie")
                until("[...document.querySelectorAll('#chat-list .bub')].some((b) => b.textContent.includes('/relire'))", "la commande est partie", 15)
            put(box, "/rien-de-tel")
            time.sleep(0.4)
            expect(tab.js(shut), "commande inconnue : pas de liste vide")
            expect(not tab.js("window.__bad || []") and not tab.errors, f"aucune erreur {tab.js('window.__bad || []')} {tab.errors[-2:]}")
        finally:
            chrome.close()
    print(f"\n{len(bad)} échec(s)" if bad else "\nTout est bon")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
