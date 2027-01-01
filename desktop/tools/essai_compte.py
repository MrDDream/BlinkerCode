#!/usr/bin/env python3
"""Menu du compte, pseudo et photo, paramètres, conversation élargie, et aucune barre de défilement en trop : dans Chrome, barres visibles.

    python3 tools/essai_compte.py [dossier des captures]"""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecrans import talk  # noqa: E402
from isole import desktop, isolated  # noqa: E402
import screens  # noqa: E402

OLD = "--ancien" in sys.argv  # serveur d'avant la route du compte
# Ce qui défile sans raison : la page elle-même, ou une largeur
BARS = """(() => { const h = document.documentElement, o = [];
  if (h.scrollHeight > h.clientHeight || innerWidth !== h.clientWidth) o.push(`page ${h.scrollHeight}/${h.clientHeight}`);
  for (const e of document.querySelectorAll('body *')) if (/auto|scroll/.test(getComputedStyle(e).overflowX) && e.clientWidth && e.scrollWidth > e.clientWidth + 1) o.push(`${e.className} ${e.scrollWidth}/${e.clientWidth}`);
  return o; })()"""

MENUS = "[...document.querySelectorAll('.side .nav a:not([hidden])')].map((x) => x.textContent.trim()).join() + ' ' + localStorage.getItem('blinkercode.desk.side')"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    shots, bad, popen = Path(args[0]) if args else None, [], subprocess.Popen
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    screens.subprocess.Popen = lambda a, *r, **k: popen([x for x in a if x != "--hide-scrollbars"] if isinstance(a, list) else a, *r, **k)
    with isolated() as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True})
        for i in range(30):
            talk(s.tmp / "home", s.tmp / "projets/atlas", f"00000000-0000-4000-8000-0000000000{i:02}", f"Question {i} ?", i, "Du texte assez long pour défiler. " * 12 + "\n\n" + "Encore.\n\n" * 40)
        s.web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        for n, w, h in (("bureau", 1280, 820), ("grand", 1920, 1080), ("etroit", 820, 600)):
            screens.SCREENS[n] = (w, h, False, "light", "fr")
        try:
            tab, j = None, json.dumps

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def click(sel, text=""):
                expect(tab.until(f"(() => {{ const e = [...document.querySelectorAll({j(sel)})].find((x) => x.textContent.includes({j(text)}) && x.getClientRects().length && !x.disabled); if (e) e.click(); return !!e; }})()", 8), f"clic {sel} {text}")

            def look(name):
                nonlocal tab
                tab = screens.Tab(chrome, name)
                tab("Page.addScriptToEvaluateOnNewDocument", source="localStorage.setItem('blinkercode.lang', localStorage.getItem('blinkercode.lang') || 'fr');")
                tab("Page.navigate", url=d + "/")
            look("bureau")
            tab.until("!!document.querySelector('#pair')")
            tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); f.name.value = 'PC-Essai'; }})()")
            tab.until("!document.querySelector('#pair-to').hidden")
            click("#pair button")
            tab.until("!!document.querySelector('.pair-code')")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            expect(tab.until("document.querySelectorAll('.side .nav a:not([hidden])').length === 5", 10), "barre du web")
            for name in ("bureau", "grand", "etroit"):
                if name != "bureau":
                    look(name)
                    tab.until("document.querySelectorAll('.side .nav a:not([hidden])').length === 5", 10)
                for page, ready in (("#/", "#new"), ("#/parametres", "#set-me .me-row"), ("#/agents", "#hist .asbtn"), ("", "#past-form")):
                    tab.js(f"location.hash = {j(page)}" if page else "document.querySelector('#hist .asbtn').click()")
                    tab.until(f"!!document.querySelector({j(ready)})")
                    shot(f"{name}-{page.strip('#/') or ('accueil' if page else 'conversation')}")
                    bars = tab.js(BARS)
                    expect(not bars, f"{name} {page or 'conversation'} : pas de barre en trop {bars or ''}")
                if name != "etroit":
                    size = "Math.round(document.querySelector('.chat-in').getBoundingClientRect().width)"
                    a = tab.js(size)
                    click(".desk-wide")
                    b = tab.js(size)
                    shot(f"{name}-elargie")
                    expect(b > a and not tab.js(BARS), f"{name} : conversation élargie {a} -> {b}")
                    tab.js("location.hash = '#/agents'")
                    tab.until("document.querySelectorAll('#hist .asbtn').length > 20")
                    tab.js("document.querySelectorAll('#hist .asbtn')[2].click()")
                    expect(tab.until("document.querySelector('.desk-talk.wide .desk-wide')?.getAttribute('aria-pressed') === 'true'"), "largeur retenue")
                    click(".desk-wide")
                    expect(tab.js(size) == a, "recentrée")
            look("bureau")
            who = "PC-Essai" if OLD else "Alex Martin"
            expect(tab.until(f"document.querySelector('#side-name')?.textContent === {j(who)}"), f"nom affiché : {who}")
            click("#desk-me")
            expect(tab.js("[...document.querySelectorAll('.menu button')].map((b) => b.textContent.trim())") == ["Personnaliser la barre latérale", "Raccourcis clavier", "Paramètres", "Se déconnecter"], "menu du compte")
            shot("menu")
            click(".menu button", "Raccourcis")
            expect(tab.js("document.querySelectorAll('#shortcuts tr').length") == 9, "raccourcis de l'application seulement")
            shot("raccourcis")
            click("#shortcuts .btn")
            tab.js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }))")
            expect(tab.until("document.activeElement.id === 'pal-q'"), "Ctrl K : la recherche")
            tab.js("(() => { const q = document.querySelector('#pal-q'); q.value = 'question 3 '; q.dispatchEvent(new Event('input')); })()")
            expect(tab.until("[...document.querySelectorAll('#pal-list li')].some((x) => x.textContent.includes('Question 3 ?'))"), "conversation retrouvée par la recherche")
            shot("recherche")
            tab.js("[...document.querySelectorAll('#pal-list li')].find((x) => x.textContent.includes('Question 3 ?')).click()")
            expect(tab.until("location.hash.startsWith('#/conversation/atlas/') && !!document.querySelector('#past-form')"), "et ouverte dans la fenêtre")
            # Barre : mêmes menus que sur le web, « Agents » pour ce PC seulement
            before = [(b["id"], b["on"]) for b in s.web.call("GET", "/api/personal")["side"]]
            click("#desk-me")
            click(".menu button", "Personnaliser")
            expect(tab.until("!!document.querySelector('#sb-nav')") and tab.js("[...document.querySelectorAll('#sb-nav .sbrow')].map((x) => x.dataset.id).join()") == "home,projets,skills,planifiees,agents,deploiements", "menus proposés")
            shot("barre")
            tab.js("document.querySelector('[data-i=agents]').click(); document.querySelector('[data-i=skills]').click()")
            tab.js("(() => { const g = document.querySelector('[data-id=deploiements] .grip'); for (let i = 0; i < 4; i++) g.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true })); })()")
            click("dialog .btn.primary")
            expect(tab.until("[...document.querySelectorAll('.side .nav a:not([hidden])')].map((x) => x.textContent.trim()).join() === 'Accueil,Projets,Tâches planifiées'", 4), f"menus masqués {tab.js(MENUS)}")
            after = [(b["id"], b["on"]) for b in s.web.call("GET", "/api/personal")["side"]]
            expect(after == before, f"le web garde ses menus {after}")
            tab("Page.reload")
            time.sleep(0.5)
            expect(tab.until("[...document.querySelectorAll('.side .nav a:not([hidden])')].map((x) => x.textContent.trim()).join() === 'Accueil,Projets,Tâches planifiées'"), f"retenu sur ce PC {tab.js(MENUS)}")
            tab.js("localStorage.removeItem('blinkercode.desk.side')")
            if OLD:
                tab.js("location.hash = '#/utilisation'")
                tab.until("!!document.querySelector('.du-tabs [data-t=h]')")
                tab.js("document.querySelector('.du-tabs [data-t=h]').click()")
                expect(tab.until("document.querySelector('#du-tokens .notice')?.textContent.includes('mets BlinkerCode à jour')"), "serveur plus ancien : la page dit pourquoi l'historique des jetons manque")
            # Barre réduite aux icônes
            click(".side-mini")
            expect(tab.js("document.querySelector('.side').getBoundingClientRect().width") == 84 and not tab.js(BARS), "barre réduite aux icônes")
            shot("icones")
            click(".side-mini")
            # Accueil : blocs rangés
            tab.js("location.hash = '#/'")
            click("[data-act=home-edit]")
            tab.until("!!document.querySelector('#hblocks')")
            shot("blocs")
            click("[data-off=recent]")
            click("dialog .btn.primary")
            expect(tab.until("!!document.querySelector('#home-blocks') && !document.querySelector('#rec')"), "bloc masqué, accueil redessiné")
            click("#desk-me")
            click(".menu button", "Paramètres")
            tab.until("!!document.querySelector('#set-me .me-row')")
            if OLD:
                expect(tab.js("!document.querySelector('#me-form') && document.querySelector('#set-me .notice').textContent.includes('à jour')"), "ancien serveur : expliqué, rien à modifier")
            else:
                tab.js("(() => { document.querySelector('#me-name').value = 'Zoé <b>'; })()")
                click("#me-form .btn")
                expect(tab.until("document.querySelector('#side-name').textContent === 'Zoé <b>'") and s.web.call("GET", "/api/settings")["display_name"] == "Zoé <b>", "pseudo changé, sur le serveur aussi")
                tab.js("""(async () => { const c = document.createElement('canvas'); c.width = 900; c.height = 600; const g = c.getContext('2d'); g.fillStyle = '#2A7'; g.fillRect(0, 0, 900, 600);
                  const b = await new Promise((r) => c.toBlob(r)), t = new DataTransfer(), i = document.querySelector('#av-file'); t.items.add(new File([b], 'moi.png', { type: 'image/png' })); i.files = t.files; i.dispatchEvent(new Event('change', { bubbles: true })); })()""")
                expect(tab.until("document.querySelector('#side-av img')?.naturalWidth === 256 && document.querySelector('#me-av img')?.naturalWidth === 256"), "photo recadrée, affichée partout")
                expect((s.tmp / "data/photo-profil").read_bytes()[8:12] == b"WEBP", "photo reçue par le serveur")
                shot("profil")
                click("[data-act=av-del]")
                expect(tab.until("!document.querySelector('#side-av img') && !document.querySelector('[data-act=av-del]')") and not (s.tmp / "data/photo-profil").exists(), "photo retirée")
            tab.js("document.querySelector('[data-act=theme][data-v=oled]').click()")
            expect(tab.js("'oled' in document.documentElement.dataset && document.querySelector('[data-v=oled]').getAttribute('aria-pressed') === 'true'"), "thème noir")
            shot("noir")
            click("#desk-me")
            click(".menu button", "Se déconnecter")
            click("dialog .btn", "Annuler")
            time.sleep(0.2)
            expect(len(s.devices()) == 1, "déconnexion annulée")
            click("#desk-me")
            click(".menu button", "Se déconnecter")
            click("dialog .btn", "Se déconnecter")
            expect(tab.until("!!document.querySelector('#pair')", 8) and not [x for x in s.devices() if x["status"] == "active"], "déconnecté : PC retiré du serveur")
            errors = [e for e in tab.errors if "404" not in e]
            expect(not errors, f"aucune erreur JavaScript {errors or ''}")
        finally:
            chrome.close()
    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
