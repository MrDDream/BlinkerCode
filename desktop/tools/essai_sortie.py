#!/usr/bin/env python3
"""L'IA se ferme (/exit, Ctrl+C, exit) : sa conversation reste à l'écran avec « Reprendre la conversation », jamais le shell.

    python3 tools/essai_sortie.py web|client|tel [dossier des captures]

Les trois parties ne dépendent pas l'une de l'autre : à lancer en même temps."""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import PASSWORD, TALKS, desktop, isolated  # noqa: E402
import screens  # noqa: E402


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
            if len(bad) == 3:
                sys.exit("trop d'échecs")
    with isolated(fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("POST", "/api/projects", {"name": "Atlas", "opts": {"git": True}})
        P = "/api/projects/atlas"
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS["large"], screens.SCREENS["tel"] = (1360, 820, False, "light", "fr"), (412, 860, True, "dark", "fr")

        def look(size, url):
            tab = screens.Tab(chrome, size)
            tab("Network.enable")
            tab("Network.setBypassServiceWorker", bypass=True)
            tab("Page.addScriptToEvaluateOnNewDocument", source=f"localStorage.setItem('blinkercode.lang', 'fr'); localStorage.setItem('blinkercode.theme', {j(screens.SCREENS[size][3])}); addEventListener('unhandledrejection', (e) => (window.__bad ??= []).push(String(e.reason)));")
            tab("Page.navigate", url=url)
            return tab

        def again(tab, url):
            """Page chargée de nouveau, pas seulement son adresse après le « # »."""
            tab.js(f"(() => {{ history.replaceState(null, '', {j(url)}); setTimeout(() => location.reload(), 50); window.__old = 1; }})()")
            until(tab, "!window.__old && document.readyState === 'complete'", "page rechargée")

        def shot(tab, name):
            tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 350))]).then(() => 1)")
            if shots:
                (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

        def until(tab, js, what, wait=10):
            ok = tab.until(js, wait)
            expect(ok, what)
            if not ok:
                print("       ", tab.js("location.hash + ' ' + document.body.innerText.slice(-400)"), tab.errors[-2:])
                shot(tab, f"echec-{len(bad)}")

        def click(tab, sel, text=""):
            until(tab, f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", f"clic {sel} {text}")

        def press(tab, key, code, text, ctrl=False):
            for k in ("keyDown", "keyUp"):
                tab("Input.dispatchKeyEvent", type=k, key=key, code=code, windowsVirtualKeyCode={"Enter": 13, "KeyC": 67}[code], modifiers=2 if ctrl else 0, text=text if k == "keyDown" else "")

        def typed(tab, text):
            tab.js("document.querySelector('.xterm-helper-textarea').focus()")
            tab("Input.insertText", text=text)
            until(tab, f"document.querySelector('.xterm').textContent.includes({j(text)})", f"« {text} » tapé dans le terminal")
            press(tab, "Enter", "Enter", "\r")

        shown = "(() => { const v = (q) => !!document.querySelector(q)?.getClientRects().length; return %s; })()"
        END = shown % "v('#chat-end [data-act=chat-resume]') && v('#chat-list .bub') && !v('.xterm') && !v('#chat-form') && !v('.vsw') && !document.querySelector('[data-act=chat-resume]').disabled"
        TERM = shown % "v('.xterm-screen') && !v('#chat-list') && v('.vsw')"
        TALK = shown % "v('#chat-form') && !v('#chat-end') && v('#chat-list .bub') && !v('.xterm')"

        def wait_idle():
            for _ in range(60):
                st = s.web.call("GET", f"{P}/chat")
                if st["alive"] and st["status"] == "idle":
                    return st
                time.sleep(0.2)
            raise RuntimeError("l'agent ne démarre pas")

        def tour(tab, who, page):
            """Le même parcours dans les deux interfaces, l'IA ouverte avec un message déjà échangé."""
            sid = wait_idle()["id"]
            click(tab, ".vsw button", "Terminal")
            until(tab, TERM, f"{who} : terminal affiché")
            time.sleep(1.5)
            typed(tab, "/exit")
            t0 = time.time()
            until(tab, END, f"{who} : /exit montre la conversation et « Reprendre »")
            print(f"        en {time.time() - t0:.1f} s")
            shot(tab, f"{who}-1-terminee")
            st = s.web.call("GET", f"{P}/chat")
            expect(not st["alive"] and st["id"] == sid and st["messages"], f"{who} : le serveur garde la conversation")
            again(tab, page)
            until(tab, END, f"{who} : page rechargée, toujours la conversation", 15)
            click(tab, "[data-act=chat-resume]")
            until(tab, TERM, f"{who} : reprise, retour au terminal", 15)
            expect(wait_idle()["id"] == sid, f"{who} : c'est la même conversation")
            time.sleep(1.5)
            tab.js("document.querySelector('.xterm-helper-textarea').focus()")
            press(tab, "c", "KeyC", "\x03", True)
            until(tab, END, f"{who} : Ctrl+C aussi")
            # le shell resté derrière se ferme à son tour (exit tapé en SSH)
            subprocess.run([*s.T, "kill-session", "-t", "=atlas"], check=True)
            time.sleep(4)
            expect(tab.js(END), f"{who} : session tmux fermée, la conversation reste")
            click(tab, "[data-act=chat-resume]")
            until(tab, TERM, f"{who} : reprise dans une session neuve", 15)
            expect(wait_idle()["id"] == sid, f"{who} : toujours la même")
            click(tab, ".vsw button", "Conversation")
            until(tab, TALK, f"{who} : vue conversation")
            subprocess.run([*s.T, "send-keys", "-t", "=atlas:", "/exit", "Enter"], check=True)
            until(tab, END, f"{who} : fermée ailleurs pendant qu'on lit la conversation")
            click(tab, "[data-act=chat-resume]")
            until(tab, TALK, f"{who} : reprise, on reste dans la conversation", 15)
            wait_idle()
            # reprise impossible : le terminal dit pourquoi
            subprocess.run([*s.T, "send-keys", "-t", "=atlas:", "/exit", "Enter"], check=True)
            until(tab, END, f"{who} : fermée")
            good = (s.tmp / "bin/claude").read_text()
            (s.tmp / "bin/claude").write_text("#!/bin/sh\necho installation abimee >&2\nexit 1\n")
            click(tab, "[data-act=chat-resume]")
            until(tab, "document.querySelector('#chat-end').textContent.includes('démarre')", f"{who} : démarrage annoncé", 3)
            until(tab, "document.querySelector('#chat-end').textContent.includes('n’a pas redémarré')", f"{who} : échec annoncé", 25)
            shot(tab, f"{who}-2-echec")
            click(tab, "#chat-end [data-act=aview]")
            until(tab, "(document.querySelector('.xterm')?.textContent || '').includes('installation abimee')", f"{who} : le terminal dit pourquoi")
            (s.tmp / "bin/claude").write_text(good)
            click(tab, ".vsw button", "Conversation")
            click(tab, "[data-act=chat-fresh]")
            until(tab, "!!document.querySelector('#chat-form')?.getClientRects().length && !document.querySelector('#chat-list .bub')", f"{who} : nouvelle conversation, vide", 15)
            expect(wait_idle()["id"] != sid, f"{who} : c'en est bien une autre")
            errors = [e for e in tab.errors if not any(x in e for x in ("404", "409", "api/me"))] + (tab.js("window.__bad || []") or [])
            expect(not errors, f"{who} : aucune erreur {errors[:2] or ''}")

        def say(text):
            wait_idle()
            s.web.call("POST", f"{P}/chat/send", {"text": text})
            time.sleep(2)
        try:
            root = f"http://127.0.0.1:{s.port}"
            s.web.call("POST", f"{P}/claude/repo/open", {})
            say("Bonjour")
            if part != "client":
                web = look("large" if part == "web" else "tel", root)
                until(web, "document.readyState === 'complete' && !!document.querySelector('input[type=password]')", "page web")
                r = web.js(f"fetch('/api/login', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json', 'X-BlinkerCode': '1' }}, body: {j(j({'password': PASSWORD}))} }}).then((r) => r.status)")
                expect(r == 200, "connexion")
                if part == "tel":
                    subprocess.run([*s.T, "send-keys", "-t", "=atlas:", "/exit", "Enter"], check=True)
                again(web, root + "/#/projets/atlas/claude")
                until(web, TALK if part == "web" else END, "web : conversation ouverte" if part == "web" else "téléphone : conversation terminée", 15)
                if part == "web":
                    tour(web, "web", root + "/#/projets/atlas/claude")
                else:
                    expect(web.js("document.documentElement.scrollWidth <= innerWidth"), "téléphone : rien ne dépasse")
                    shot(web, "tel")
            else:
                pc = look("large", d)
                until(pc, "!!document.querySelector('#pair')", "page d'association")
                s.admin()
                pc.js(f"(() => {{ const e = document.querySelector('#pair [name=link]'); e.value = {j(s.desk_link())}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
                until(pc, "!document.querySelector('#pair-to').hidden", "lien lu")
                click(pc, "#pair button")
                until(pc, "!!document.querySelector('.pair-code')", "code affiché")
                s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
                until(pc, "!!document.querySelector('#new-p .ellipsis')", "accueil")
                pc.js("location.hash = '#/projets/atlas/claude'")
                until(pc, TALK, "client : conversation ouverte", 15)
                tour(pc, "client", d + "/#/projets/atlas/claude")
        finally:
            chrome.close() if hasattr(chrome, "close") else None
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
