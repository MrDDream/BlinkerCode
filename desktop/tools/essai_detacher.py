#!/usr/bin/env python3
"""Conversation : bascule vers le terminal, puis détachée dans sa propre fenêtre et ramenée. Deux onglets de Chrome tiennent lieu de fenêtres.

    python3 tools/essai_detacher.py [dossier des captures]"""
import base64
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import ALL, PASSWORD, TALKS, desktop, isolated  # noqa: E402
import screens  # noqa: E402


def main():
    shots, bad, j = Path(sys.argv[1]) if len(sys.argv) > 1 else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
            if len(bad) == 3:
                sys.exit("trop d'échecs")
    with isolated(fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("POST", "/api/projects", {"name": "Atlas", "opts": {"git": True}})
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS["grande"], screens.SCREENS["talk"], screens.SCREENS["fine"] = (1280, 820, False, "light", "fr"), (760, 820, False, "light", "fr"), (440, 700, False, "dark", "fr")
        log = lambda: (s.tmp / "pc/host.log").read_text() if (s.tmp / "pc/host.log").exists() else ""  # noqa: E731

        def look(size, path="/", label="", beside=None):
            tab = screens.Tab(chrome, size, beside)
            tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', 'fr'); localStorage.setItem('blinkercode.theme', {j(screens.SCREENS[size][3])}); addEventListener('unhandledrejection', (e) => (window.__bad ??= []).push(String(e.reason)));")
            if label:
                tab("Network.enable")
                tab("Network.setExtraHTTPHeaders", headers={"X-Essai-Fenetre": label})
            tab("Page.navigate", url=d + path)
            return tab

        def logged(text, what, times=1):
            for _ in range(40):
                if log().count(text) >= times:
                    break
                time.sleep(0.1)
            expect(log().count(text) == times, what)

        def shot(tab, name):
            tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 350))]).then(() => 1)")
            if shots:
                (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

        def until(tab, js, what, wait=10):
            ok = tab.until(js, wait)
            expect(ok, what)
            if not ok:
                print("       ", tab.js("location.hash + ' ' + document.body.innerText.slice(-300)"), tab.errors[-2:])
                shot(tab, f"echec-{len(bad)}")

        def click(tab, sel, text=""):
            until(tab, f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", f"clic {sel} {text}")

        def write(tab, sel, text):
            tab.js(f"(() => {{ const e = document.querySelector({j(sel)}); e.value = {j(text)}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")

        def says(text):
            return f"(document.querySelector('#chat-list')?.textContent || '').includes({j(text)})"
        try:
            big = look("grande")
            until(big, "!!document.querySelector('#pair')", "page d'association")
            s.admin()
            write(big, "#pair [name=link]", s.desk_link())
            until(big, "!document.querySelector('#pair-to').hidden", "lien lu")
            click(big, "#pair button")
            until(big, "!!document.querySelector('.pair-code')", "code affiché")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            until(big, "!!document.querySelector('#new-p .ellipsis')", "accueil")
            write(big, "#new-text", "Bonjour")
            click(big, "#new .csend")
            until(big, says("Reçu : Bonjour"), "conversation ouverte", 20)

            # --- terminal
            until(big, "document.querySelectorAll('.desk-head .vsw button').length === 2 && document.querySelector('.desk-head .vsw').getClientRects().length > 0", "bascule affichée")
            shot(big, "1-conversation")
            click(big, ".vsw button", "Terminal")
            until(big, "!!document.querySelector('#desk-term .xterm-screen') && document.querySelector('#chat').hidden", "terminal de l'IA affiché")
            big.js("document.querySelector('#desk-term .xterm-helper-textarea').focus()")
            time.sleep(1)
            big("Input.insertText", text="depuis le terminal")
            until(big, "document.querySelector('#desk-term').textContent.includes('depuis le terminal')", "frappe affichée")
            for k in ("keyDown", "keyUp"):
                big("Input.dispatchKeyEvent", type=k, key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r" if k == "keyDown" else "")
            box = big.js("(() => { const a = document.querySelector('#desk-term .xterm-screen').getBoundingClientRect(); return [a.width, a.height, a.bottom, innerHeight]; })()")
            expect(box[0] > 700 and box[1] > 500 and box[2] <= box[3], f"il remplit la place, sans déborder {box}")
            shot(big, "2-terminal")
            big.js("location.hash = '#/projets'")
            time.sleep(0.5)
            big.js("history.back()")
            until(big, "!!document.querySelector('#desk-term .xterm-screen')", "le choix du terminal est retenu")
            click(big, ".vsw button", "Conversation")
            until(big, says("Reçu : depuis le terminal"), "retour à la conversation, avec ce qui a été tapé dans le terminal", 15)

            # --- droit retiré
            s.rights("files", "preview", "edit")
            until(big, "import('/ui/rights.js').then((m) => m.loadRights()).then(() => !document.querySelector('.vsw').getClientRects().length)", "sans le droit : pas de bascule")
            s.web.call("PUT", f"/api/devices/{s.devices()[0]['id']}/rights", {"rights": list(ALL), "password": PASSWORD})
            until(big, "import('/ui/rights.js').then((m) => m.loadRights()).then(() => document.querySelector('.vsw').getClientRects().length > 0)", "droit rendu")

            # --- détachée
            write(big, "#chat-text", "pas encore envoyé")
            click(big, "[data-act=talk-out]")
            until(big, "!!document.querySelector('.desk-away') && !document.querySelector('#chat')", "la grande fenêtre laisse la place")
            want = "detach talk-1 #/projets/atlas/claude"
            expect(want in log().splitlines(), "fenêtre demandée")
            shot(big, "3-detachee")
            small = look("talk", "/talk.html#/projets/atlas/claude", "talk-1", big)
            until(small, says("Reçu : Bonjour"), "la conversation est dans la nouvelle fenêtre", 15)
            expect(small.js("!document.querySelector('.side') && document.querySelector('#chat-text').value") == "pas encore envoyé", "sans barre latérale, avec le texte commencé")
            until(small, "document.querySelector('#dh-t').textContent === 'Bonjour' && document.querySelector('#dh-s').textContent.startsWith('Atlas')", "titre de la conversation, pas seulement le projet")
            shot(small, "4-fenetre")
            write(small, "#chat-text", "écrit à côté")
            click(small, "#chat-send")
            until(small, says("Reçu : écrit à côté"), "on y écrit", 15)
            until(big, "location.hash = '#/projets', !!document.querySelector('.pgrid, .main .card, .main a[href*=atlas]')", "la grande fait autre chose pendant ce temps")
            expect("title talk-1 Bonjour · BlinkerCode" in log().splitlines(), "nom dans la barre des tâches")
            click(small, "[data-w=maximize]")
            logged("window talk-1 ", "ses boutons agissent sur elle")
            click(small, ".vsw button", "Terminal")
            until(small, "!!document.querySelector('#desk-term .xterm-screen')", "terminal dans la fenêtre détachée")
            shot(small, "5-fenetre-terminal")
            click(small, ".vsw button", "Conversation")

            # --- verrou : les deux fenêtres sont couvertes, puis se retrouvent telles quelles
            big.js("location.hash = '#/projets/atlas/claude'")
            until(big, "!!document.querySelector('.desk-away')", "la grande sait toujours où elle est")
            big.js("window.__away = document.querySelector('.desk-away')")
            r = big.js("fetch('/app/prefs', { method: 'POST', headers: { 'X-BlinkerCode': '1' }, body: '{\"lock\":true}' }).then((r) => r.status)")
            expect(r == 200, f"verrou mis {r}")
            (s.tmp / "pc/refuse").touch()  # Windows ne reconnaît personne, pour l'instant
            big.js("fetch('/essai/verrou', { method: 'POST', body: '{}' }).then(() => 1)")
            for t in (big, small):
                until(t, "!!document.querySelector('.desk-locked[open]')", "couverte par le verrou")
            r = small.js("fetch('/app/detach', { method: 'POST', headers: { 'X-BlinkerCode': '1' }, body: JSON.stringify({ slug: 'atlas', branch: '', agent: 'codex' }) }).then((r) => r.status)")
            expect(r == 423 and "codex" not in log(), f"verrouillée : rien ne se détache {r}")
            time.sleep(0.5)
            (s.tmp / "pc/refuse").unlink()
            click(small, ".desk-locked [data-l=ask]")
            for t in (big, small):
                until(t, "!document.querySelector('.desk-locked')", "déverrouillée")
            expect(big.js("window.__away.isConnected") and small.js("!!document.querySelector('#chat')"), "chacune comme avant")

            # --- une autre page demandée d'ici s'ouvre dans la grande
            small.js("location.hash = '#/projets/atlas'")
            until(big, "location.hash === '#/projets/atlas'", "autre page : dans la grande fenêtre")
            expect(small.js("location.hash") == "#/projets/atlas/claude" and small.js("!!document.querySelector('#chat')"), "la fenêtre détachée ne bouge pas")

            # --- clic sur une notification : la fenêtre détachée, pas la grande
            (s.tmp / "pc/devant").write_text("main")
            write(small, "#chat-text", "lance la commande")
            click(small, "#chat-send")
            until(small, "document.querySelectorAll('#chat-list .ask-opts .btn').length === 3", "question posée", 15)
            for _ in range(40):
                notes = [json.loads(x[7:]) for x in log().splitlines() if x.startswith("notify ")]
                if notes:
                    break
                time.sleep(0.25)
            expect(bool(notes), "notification : cette fenêtre n'est pas devant")
            r = big.js(f"fetch('/essai/clic', {{ method: 'POST', body: {j(json.dumps({'tag': notes[-1]['tag'], 'arg': 'open', 'text': ''}))} }}).then((r) => r.json())")
            expect(r["shown"] is False and "raise talk-1" in log(), "clic : la fenêtre détachée passe devant")
            click(small, "#chat-list .ask-opts .btn", "Non")

            # --- ramenée, puis fermée par sa croix
            write(small, "#chat-text", "à finir")
            click(small, "[data-act=talk-in]")
            until(big, "location.hash === '#/projets/atlas/claude' && document.querySelector('#chat-text')?.value === 'à finir'", "ramenée ici, avec le texte commencé")
            logged("close talk-1", "sa fenêtre se ferme")
            logged("window main", "la grande se montre", 2)
            shut = lambda n: big.js(f"fetch('/essai/fermee', {{ method: 'POST', body: '{{\"label\":\"talk-{n}\"}}' }}).then(() => 1)")  # noqa: E731
            shut(1)
            click(big, "[data-act=talk-out]")
            until(big, "!!document.querySelector('.desk-away')", "détachée de nouveau")
            click(big, "[data-act=talk-show]")
            logged("raise talk-1", "déjà détachée : montrée", 2)
            logged(want, "pas ouverte deux fois", 2)
            shut(1)
            until(big, "!!document.querySelector('#chat-text')", "fermée par sa croix : la conversation revient ici")
            slim = look("fine", "/talk.html#/projets/atlas/claude", "talk-2")
            until(slim, says("Reçu : Bonjour"), "fenêtre étroite", 15)
            expect(slim.js("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.desk-head button')].filter((b) => b.getClientRects().length).every((b) => { const r = b.getBoundingClientRect(), w = document.querySelector('.winbtns').getBoundingClientRect(); return r.right <= innerWidth && (r.top >= w.bottom || r.right <= w.left); })"), "rien ne dépasse ni ne passe sous les boutons de la fenêtre")
            shot(slim, "6-etroite")
            r = small.js("fetch('/app/detach', { method: 'POST', headers: { 'X-BlinkerCode': '1' }, body: JSON.stringify({ slug: '../x', branch: '', agent: 'claude' }) }).then((r) => r.status)")
            expect(r == 404, "projet inventé refusé")
            for t in (big, small, slim):
                errors = [e for e in t.errors if not any(x in e for x in ("404", "409", "423"))] + (t.js("window.__bad || []") or [])
                expect(not errors, f"aucune erreur {errors[:2] or ''}")
        finally:
            chrome.close() if hasattr(chrome, "close") else None
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
