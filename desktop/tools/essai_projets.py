#!/usr/bin/env python3
"""Projets, fichiers, Git, aperçu d'un site, versions, comparaisons, tâches, skills, déploiements, utilisation : dans Chrome, face à un serveur isolé.

    python3 tools/essai_projets.py [dossier des captures]"""
import base64
import json
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import TRAP, talk  # noqa: E402
from essai_compte import BARS  # noqa: E402
from isole import TALKS, desktop, isolated, wait_port  # noqa: E402
from smoke import free_port  # noqa: E402
import screens  # noqa: E402

def _png(w, h):
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + b"\x2f\x6f\xc0" * w) * h)) + part(b"IEND", b"")


PNG = _png(64, 64)
APPS = [{"uuid": "app1", "name": "atlas-web", "status": "running:healthy", "fqdn": "https://atlas.example.com", "git_repository": "exemple/atlas", "git_branch": "main"},
        {"uuid": "app2", "name": f"piege{TRAP}", "status": "exited", "fqdn": "", "git_repository": "exemple/x", "git_branch": "main"}]
# Un site qui essaie de sortir de son cadre
SITE = """<!doctype html><html><head><meta charset="utf-8"><title>Site été</title><link rel="stylesheet" href="/style.css"></head><body>
<h1>Bienvenue</h1><a id="in" href="/page2.html?q=1#bas" target="_blank">Suite</a> <a id="out" href="https://example.com/doc">Dehors</a><p id="r"></p>
<script type="module">import { n } from '/mod.js'; document.querySelector('#r').dataset.mod = n;</script>
<script>
const say = (k, v) => { document.querySelector('#r').dataset[k] = v; };
try { localStorage.setItem('a', '1'); say('store', localStorage.getItem('a')); } catch (e) { say('store', 'non'); }
try { say('parent', String(parent.document.title)); } catch (e) { say('parent', 'non'); }
try { top.location = '/perdu'; } catch (e) { say('top', 'non'); }
fetch('/style.css').then((r) => say('own', r.status));
fetch('/envoi', { method: 'POST', body: 'x' }).then((r) => say('post', r.status));
const main = MAIN;
fetch(main + '/api/projects').then((r) => r.text()).then((x) => say('api', x.length)).catch(() => say('api', 'non'));
fetch(main + '/app/window', { method: 'POST', mode: 'no-cors', body: '{"do":"close"}' }).then(() => say('app', 'opaque')).catch(() => say('app', 'non'));
parent.postMessage({ blinkercode: 1, open: 'https://evil.example/' }, '*');
</script></body></html>"""


def coolify():
    calls = []

    class H(BaseHTTPRequestHandler):
        def go(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = self.path.split("?")[0].removeprefix("/api/v1")
            calls.append((self.command, path))
            out = {"/applications": APPS, "/deployments": []}.get(path, {"ok": True})
            if path.startswith("/deployments/applications/"):
                out = {"deployments": [{"deployment_uuid": "d1", "status": "finished", "commit": "abcdef1234", "commit_message": f"Corrige {TRAP}", "created_at": "2026-12-29T10:00:00Z"},
                                       {"deployment_uuid": "d2", "status": "failed", "commit": "1234567", "commit_message": "Essai", "created_at": "2026-12-28T10:00:00Z"}]}
            elif path.endswith("/logs"):
                out = {"logs": "\n".join(f"ligne {i} {TRAP}" for i in range(200))}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        do_GET = do_POST = go

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}", calls


def main():
    shots, bad, popen = Path(sys.argv[1]) if len(sys.argv) > 1 else None, [], subprocess.Popen
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    screens.subprocess.Popen = lambda a, *r, **k: popen([x for x in a if x != "--hide-scrollbars"] if isinstance(a, list) else a, *r, **k)
    tool, calls = coolify()
    sport, web = free_port(), None
    with isolated(fake=TALKS) as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        root, j = s.tmp / "projets/atlas", json.dumps
        git = lambda *a: subprocess.run(["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@t", *a], check=True, capture_output=True)  # noqa: E731
        s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True, "description": "Boutique de cartes anciennes"})
        s.web.call("POST", "/api/projects", {"name": f"Piège {TRAP}"[:60]})
        (root / "docs").mkdir(exist_ok=True)
        (root / "src/profond").mkdir(parents=True, exist_ok=True)
        (root / "README.md").write_text(f"# Atlas\n\nVoir [le guide](docs/guide.md). ![logo](logo.png)\n\n{TRAP}\n\n[mal](javascript:window.__piege=1)\n")
        (root / "docs/guide.md").write_text("# Guide\n\nTexte du guide.\n")
        (root / "src/app.py").write_text("# Atlas\n" + "".join(f"def f{i}():\n    return {i}\n\n" for i in range(200)))
        (root / f"src/profond/{TRAP.replace('/', '_')}.txt").write_text("nom piégé")
        (root / ".env").write_text("SECRET=1\n")
        (root / "logo.png").write_bytes(PNG)
        (root / "donnees.bin").write_bytes(bytes(range(256)) * 40)
        (root / "gros.txt").write_text("ligne\n" * 100_000)
        (root / "public").mkdir()
        (root / "public/index.html").write_text(SITE.replace("MAIN", j(d)))
        (root / "public/style.css").write_text("h1 { color: rgb(1, 2, 3); }")
        (root / "public/mod.js").write_text("export const n = 7;")
        (root / "public/page2.html").write_text("<!doctype html><title>Deux</title><p>Page deux</p>")
        git("init", "-qb", "main")
        git("add", "-A")
        git("commit", "-qm", "Base du projet")
        (root / "src/app.py").write_text((root / "src/app.py").read_text().replace("return 1\n", "return 'été'\n"))
        (root / "docs/nouveau.md").write_text("Neuf\n")
        (root / "docs/guide.md").unlink()
        s.web.call("PUT", "/api/settings", {"deploy_provider": "coolify", "coolify_url": tool, "coolify_token": "jeton"})
        s.web.call("PATCH", "/api/projects/atlas", {"app_id": "app1"})
        s.web.call("POST", "/api/skills", {"name": "revue", "description": "Relire du code", "body": "Lis tout.", "all": True, "projects": []})
        s.web.call("POST", "/api/schedules", {"kind": "prompt", "title": "Bilan", "text": "Fais le bilan", "slug": "atlas", "agent": "claude", "when": {"type": "daily", "time": "09:00"}, "tz": "UTC", "trust": True, "enabled": True})
        s.web.call("POST", "/api/schedules", {"kind": "command", "title": "Ménage", "text": "true", "slug": "", "when": {"type": "daily", "time": "09:00"}, "tz": "UTC", "enabled": True})
        for i in range(4):
            talk(s.tmp / "home", root, f"00000000-0000-4000-8000-0000000000{i:02}", f"Question {i} ?", i, "Réponse.\n\n" * 30)
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        for n, w, h, th in (("bureau", 1360, 840, "light"), ("sombre", 1600, 900, "dark"), ("noir", 1360, 840, "dark"), ("etroit", 820, 640, "light"), ("anglais", 1360, 840, "light")):
            screens.SCREENS[n] = (w, h, False, th, "en" if n == "anglais" else "fr")
        try:
            tab = None

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def has(sel, text="", sec=6):
                return tab.until(f"[...document.querySelectorAll({j(sel)})].some((x) => x.getClientRects().length && x.textContent.includes({j(text)}))", sec)

            def click(sel, text=""):
                if not tab.until(f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", 6):
                    expect(False, f"bouton {sel} {text}")

            def write(sel, text):
                tab.js(f"(() => {{ const e = document.querySelector({j(sel)}); e.value = {j(text)}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")

            def go(h):
                tab.js(f"location.hash = {j(h)}")

            def look(name):
                nonlocal tab
                tab = screens.Tab(chrome, name)
                _w, _h, _m, th, lang = screens.SCREENS[name]
                tab("Page.addScriptToEvaluateOnNewDocument", source=f"if (window === top) {{ localStorage.setItem('blinkercode.lang', '{lang}'); localStorage.setItem('blinkercode.theme', '{th}'); {'localStorage.setItem' if name == 'noir' else 'localStorage.removeItem'}('blinkercode.oled', '1'); }}")
                tab("Page.navigate", url=d + "/")

            def tidy(what):
                bars = tab.js(BARS)
                expect(not bars, f"{what} : pas de barre en trop {bars or ''}")
            look("bureau")
            tab.until("!!document.querySelector('#pair')")
            write("#pair [name=link]", s.link())
            tab.until("!document.querySelector('#pair-to').hidden")
            click("#pair button")
            tab.until("!!document.querySelector('.pair-code')")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            expect(has(".side .nav a", "Déploiements", 12), "menus, déploiements compris")

            # --- projets
            click(".side .nav a", "Projets")
            expect(has(".ptable b", "Atlas") and has(".side .nav a[aria-current=page]", "Projets"), "liste des projets")
            shot("01-projets")
            click("[data-act=pmenu]")
            expect(has(".popover", "Fichiers") and not has(".popover", "Supprimer", 0.3) and not has(".popover", "Nettoyer", 0.2), "menu d'un projet sans ce qu'un appareil ne peut pas faire")
            tab.js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
            go("#/projets/atlas")
            expect(has(".dpj-home .ag-row", "Question 3") and has(".dpj-app", "atlas-web"), "page d'un projet : conversations et application")
            shot("02-projet")
            tidy("projet")

            # --- fichiers : refusés, puis permis
            click(".dp-tabs [role=tab]", "Fichiers")
            expect(has(".part-why", "Mon compte"), "fichiers désactivés : expliqué")
            shot("03-fichiers-refuses")
            s.rights("files")
            click(".part-why button")
            expect(has(".tree .name", "README.md") and not has(".part-why", "", 0.2), "fichiers permis : l'arbre s'affiche")
            click(".tree button", "README.md")
            expect(has(".pf-md h1", "Atlas") and tab.until("document.querySelector('.pf-md img')?.naturalWidth === 64"), "document mis en forme, avec son image")
            click(".pf-md a", "le guide")
            expect(has(".part-why", "", 4) or has(".pf-view", "introuvable"), "lien vers un fichier disparu : expliqué")
            click(".tree button", "src")
            click(".tree button", "app.py")
            expect(has(".pf-body .code", "def f3"), "code affiché")
            shot("04-fichiers")
            tidy("fichiers")
            click(".tree button", "profond")
            expect(has(".tree .name", "<img src=x") and tab.js("window.__piege === undefined"), "nom piégé sans effet")
            click(".tree button", "logo.png")
            expect(tab.until("document.querySelector('.pf-img img')?.naturalWidth === 64"), "image affichée")
            click(".tree button", "donnees.bin")
            expect(has(".pf-body", "télécharger"), "fichier binaire")
            click(".pf-view a[download]")
            expect(has(".toast", "Téléchargements") and (s.tmp / "pc/Telechargements/donnees.bin").read_bytes() == bytes(range(256)) * 40, "téléchargement exact")
            click(".tree button", "gros.txt")
            expect(has(".pf-view .notice", "début"), "gros fichier coupé, dit")
            click(".tree button", ".env")
            expect(has(".part-why", ""), "secrets : jamais lus")

            # --- Git
            click(".dp-tabs [role=tab]", "Git")
            expect(has(".git-files .change", "src/app.py") and has(".pg-log", "Base du projet"), "modifications et commits")
            click(".git-files .change", "src/app.py")
            expect(has(".pgit .diffview tr.add", "été"), "différences")
            click(".pgit [data-p=view][data-v=split]")
            shot("05-git")
            tidy("Git")
            tab.js("document.querySelector('.chk[data-path=\"docs/guide.md\"]').click()")
            click(".pgit [data-p=commit]", "Valider")
            expect(has(".toast", "message"), "commit sans message refusé")
            write(".pg-msg", "Traduit une valeur")
            tab.js("document.querySelector('.pgit [data-p=again]').click()")
            time.sleep(0.4)
            expect(tab.js("document.querySelector('.pg-msg').value") == "Traduit une valeur", "message gardé quand la liste se rafraîchit")
            click(".pgit [data-p=commit]", "Valider")
            expect(has(".pg-log", "Traduit une valeur"), "commit fait")
            names = subprocess.run(["git", "-C", str(root), "show", "--name-only", "--format=", "HEAD"], capture_output=True, text=True).stdout.split()
            expect(sorted(names) == ["docs/nouveau.md", "src/app.py"], f"seulement les fichiers cochés {names}")

            # --- versions
            click(".dp-tabs [role=tab]", "Versions")
            expect(has(".pversions", "Aucune comparaison"), "versions")

            # --- aperçu
            click(".dp-tabs [role=tab]", "Aperçu")
            expect(has(".ppreview .part-why", "Mon compte"), "aperçu désactivé : expliqué")
            s.rights("files", "preview")
            web = popen([sys.executable, "-m", "http.server", str(sport), "--bind", "127.0.0.1"], cwd=root / "public", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            wait_port(sport)
            click(".ppreview .part-why button")
            expect(tab.until("!!document.querySelector('.ppreview iframe')", 8), "le site lancé s'ouvre seul")
            for _i in range(80):  # la page de l'aperçu, scripts compris
                frame = next((f for f in _frames(tab("Page.getFrameTree")["frameTree"]) if ".localhost" in f["url"]), None)
                if frame and _inside(chrome, "document.readyState === 'complete'") is True:
                    break
                time.sleep(0.1)
            time.sleep(1.2)
            expect(tab.js("document.querySelector('.pv-at').value") == "/", "adresse de la page")
            seen = _inside(chrome, "Object.assign({ color: getComputedStyle(document.querySelector('h1')).color }, document.querySelector('#r').dataset)")
            expect(seen and {k: seen.get(k) for k in ("color", "mod", "store", "own", "post")} == {"color": "rgb(1, 2, 3)", "mod": "7", "store": "1", "own": "200", "post": "501"}, f"site complet, en lecture seule {seen}")
            expect(seen and seen.get("parent") == "non" and seen.get("api") == "non" and tab.js("location.pathname") == "/", f"le site ne lit pas BlinkerCode et ne le remplace pas {frame and frame['url'][:20]}")
            log = (s.tmp / "pc/host.log").read_text() if (s.tmp / "pc/host.log").exists() else ""
            expect("window close" not in log and "evil" not in log, "ni commande, ni lien ouvert sans clic")
            shot("06-apercu")
            tidy("aperçu")
            _tap(chrome, tab, "#out")
            time.sleep(0.6)
            expect("browse https://example.com/doc" in (s.tmp / "pc/host.log").read_text(), "lien extérieur cliqué : ouvert dans le navigateur")
            _tap(chrome, tab, "#in")
            expect(tab.until("document.querySelector('.pv-at').value === '/page2.html?q=1#bas'"), "lien intérieur : même cadre, adresse suivie")
            click(".ppreview [data-p=reload]")
            time.sleep(0.8)
            expect(_inside(chrome, "document.body.textContent.trim()") == "Page deux", "rechargé sur la même page")
            web.terminate()
            web.wait()

            # --- panneau dans une conversation
            go("#/conversation/atlas/00000000-0000-4000-8000-000000000000?agent=claude")
            has("#past-form")
            expect(not has(".desk-panel", "", 0.3), "panneau fermé au départ")
            click("#dp-b")
            expect(has(".desk-panel .tree .name", "README.md"), "panneau ouvert sur les fichiers")
            click(".desk-panel .tree button", "README.md")
            expect(tab.until("document.querySelector('.desk-panel .pf-md img')?.naturalWidth === 64"), "image du document, dans le panneau " + str(tab.js("(() => { const i = document.querySelector('.desk-panel .pf-md img'); return i && [i.src, i.complete, i.naturalWidth]; })()")))
            shot("07-panneau")
            tidy("panneau")
            click(".desk-panel [data-p=insert]")
            expect(tab.js("document.querySelector('#past-text').value") == "`README.md` ", "chemin ajouté au message")
            click(".dp-tabs [role=tab]", "")
            for name in ("Git", "Versions", "Aperçu du site"):
                tab.js(f"document.querySelector('.desk-panel [role=tab][title=\"{name}\"]').click()")
                time.sleep(0.5)
                shot(f"08-panneau-{name}")
                tidy(f"panneau {name}")
            click(".desk-panel [data-p=full]")
            expect(tab.js("document.querySelector('.desk-panel').getBoundingClientRect().width > 900"), "panneau agrandi")
            click(".desk-panel [data-p=close]")
            expect(not has(".desk-panel", "", 0.2) and has("#past-form"), "panneau fermé")

            # --- pages
            go("#/deploiements")
            expect(has("#apps .ag-row", "atlas-web"), "déploiements")
            shot("09-deploiements")
            click("#apps .ag-row", "atlas-web")
            expect(has("dialog .trow", "Corrige"), "déploiements d'une application")
            shot("10-application")
            click("dialog [data-x=logs]")
            expect(has("dialog .journal", "ligne 199"), "journaux")
            click("dialog [data-x=deploy]")
            click("dialog button", "Redéployer")
            tab.js("[...document.querySelectorAll('dialog[open]')].at(-1).querySelector('button.primary, .btn.danger').click()")
            time.sleep(0.8)
            expect(("POST", "/deploy") in calls, "redéploiement demandé")
            tab.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())")
            for h, sel, text in (("#/planifiees", "#scheds .srow", "Bilan"), ("#/skills", "#skills .srow", "revue"), ("#/utilisation", ".du-grid .desk-set", "Claude"), ("#/comparaisons", "#vsl", "Aucune"),
                                 ("#/resume", ".page-head h1", "Résumé"), ("#/nouveau", "#np", "Nom du projet")):
                go(h)
                expect(has(sel, text), h)
                shot(f"11-{h[2:]}")
                tidy(h)
            go("#/planifiees")
            click("#scheds [data-act=edit]", "Ménage")
            expect(has(".toast", "interface web") and not has("dialog", "", 0.2), "commande planifiée : modifiable seulement sur le web")
            click("#scheds [data-act=edit]", "Bilan")
            expect(has("dialog", "Modifier la tâche") and not has("#sc-k", "", 0.2), "consigne planifiée : modifiable")
            tab.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())")
            go("#/resume")
            click("[data-act=set]")
            expect(has("dialog [data-box]", "Résumé du jour") and not has("[data-act=now]", "", 0.2), "résumé du jour : réglable ici")
            tab.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())")

            # --- nouveau projet
            go("#/nouveau")
            has("#np")
            click("#np [data-act=src]", "Dépôt")
            write("#np [name=repo]", "https://exemple.invalid/moi/super-depot.git")
            expect(tab.js("document.querySelector('#np').elements.name.value") == "super-depot", "nom tiré du dépôt")
            click("#np [data-act=src]", "vide")
            write("#np [name=name]", "Météo")
            click("#np .primary")
            expect(has(".pbar h1", "Météo", 15) and has(".dpj-home", "Aucune conversation"), "projet créé et ouvert")
            click(".dpj-home button", "Nouvelle conversation")
            expect(has("#new-p", "Météo"), "nouvelle conversation dans ce projet")

            # --- accueil : blocs du web
            go("#/")
            expect(has("#todo .list-row", "Atlas") and has("#rec a", "Météo"), "accueil : à traiter, projets récents")
            tab.js("location.hash = '#/utilisation'")
            tab.until("!!document.querySelector('.du-tabs [data-t=h]')")
            tab.js("document.querySelector('.du-tabs [data-t=h]').click()")
            expect(tab.until("document.querySelectorAll('#du-tokens .tkchart path').length > 0 && document.querySelectorAll('#du-tokens .kpi').length === 3", 20), "historique des jetons, par jour")
            shot("utilisation-jetons")
            tab.js("(() => { const s = document.querySelector('#du-tokens [data-act=per]'); s.value = 'week'; s.dispatchEvent(new Event('change', { bubbles: true })); })()")
            expect(tab.until("document.querySelector('#du-tokens .tktabs [data-t=\"\"]')?.textContent === 'Par semaine'"), "et par semaine")
            for k, name in (("p", "Atlas"), ("m", "claude-opus-5-6")):
                tab.js(f"document.querySelector('#du-tokens .tktabs [data-t={k}]').click()")
                expect(tab.until(f"document.querySelector('#du-tokens .tkrow')?.textContent.includes('{name}')"), f"onglet des jetons : {name}")
            shot("utilisation-modeles")
            tab.js("document.querySelector('.du-tabs [data-t=\"\"]').click()")
            expect(tab.until("document.querySelector('#du-tokens').hidden && !document.querySelector('#du').hidden && !document.querySelector('#du h2').innerText.includes('Claude Code')"), "retour aux limites, logos seuls")
            expect(tab.js("document.querySelectorAll('h1').length") == 1 and not tab.js(BARS), "un seul titre, pas de barre en trop")
            tab.js("Promise.all([import('/ui/direct.js'), import('/ui/shell.js')]).then(([d, s]) => { d.USAGE.claude.data = { limits: [{ id: 'session', label: 'Session', used: 42 }] }; s.drawQuota(); })")
            expect(has("#side-quota [data-usage=claude]", "42"), "quotas dans la barre")
            shot("12-accueil")
            tidy("accueil")
            expect(tab.js("window.__piege === undefined"), "aucun piège déclenché")
            errors = [e for e in tab.errors if not any(x in e for x in ("403", "404", "501", "409", "502"))]
            expect(not errors, f"aucune erreur JavaScript {errors[:3] or ''}")

            # --- autres apparences
            for name in ("sombre", "noir", "etroit", "anglais"):
                look(name)
                has(".side .nav a" if name != "etroit" else ".mobar", "", 10)
                for h, sel in (("#/", "#rec a"), ("#/projets", ".ptable b"), ("#/projets/atlas", ".dpj-home .ag-row"), ("#/projets/atlas/git", ".pgit .pf-list"), ("#/projets/atlas/fichiers", ".tree .name"), ("#/deploiements", "#apps .ag-row"), ("#/utilisation", ".du-grid section")):
                    go(h)
                    expect(has(sel, "", 8), f"{name} {h}")
                    shot(f"20-{name}-{h[2:].replace('/', '-') or 'accueil'}")
                    tidy(f"{name} {h}")
            go("#/conversation/atlas/00000000-0000-4000-8000-000000000000?agent=claude")
            has("#past-form")
        finally:
            if web and web.poll() is None:
                web.terminate()
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s) : " + " ; ".join(bad))
    return bool(bad)


def _frames(t):
    return [t["frame"], *[x for c in t.get("childFrames", []) for x in _frames(c)]]


def _site(chrome):
    """Le cadre du site, qui a son propre processus dans Chrome : une cible à part."""
    t = next((t for t in chrome.call("Target.getTargets")["targetInfos"] if t["type"] == "iframe" and ".localhost" in t["url"]), None)
    return t and chrome.call("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})["sessionId"]


def _inside(chrome, code):
    sid = _site(chrome)
    if not sid:
        return None
    r = chrome.call("Runtime.evaluate", {"returnByValue": True, "expression": f"(() => {{ try {{ const v = ({code}); return JSON.stringify(v instanceof DOMStringMap ? {{ ...v }} : v); }} catch (e) {{ return JSON.stringify('' + e); }} }})()"}, sid)
    return json.loads(r["result"].get("value") or "null")


def _tap(chrome, tab, sel):
    """Un vrai clic dans le cadre : le navigateur le compte comme un geste de la personne."""
    x, y = _inside(chrome, f"(() => {{ const r = document.querySelector({json.dumps(sel)}).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    ox, oy = tab.js("(() => { const r = document.querySelector('.ppreview iframe').getBoundingClientRect(); return [r.left, r.top]; })()")
    for kind in ("mousePressed", "mouseReleased"):
        tab("Input.dispatchMouseEvent", type=kind, x=ox + x, y=oy + y, button="left", clickCount=1)


if __name__ == "__main__":
    sys.exit(main())
