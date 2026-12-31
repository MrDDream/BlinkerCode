#!/usr/bin/env python3
"""Tests d'écran : chaque page de l'interface, ouverte dans un vrai navigateur, sur ordinateur et sur téléphone.

La démo du site sert de support : l'interface réelle avec des données fictives, sans serveur ni compte. Sur chaque page :
aucune erreur JavaScript, aucun fichier manquant, rien qui dépasse de l'écran, pas de « undefined » affiché, un nom pour
chaque bouton, des boutons assez grands pour le doigt.

    python3 tests/screens.py [--chrome /chemin/vers/chrome] [--only projets] [--shots dossier]

Bibliothèque standard uniquement : le navigateur est piloté par son canal de débogage (--remote-debugging-pipe)."""
import argparse
import base64
import functools
import glob
import http.server
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_site  # noqa: E402

PROJECT = "#/projets/atlas-web"
ROUTES = ["#/", "#/projets", *(f"{PROJECT}/{t}" for t in ("apercu", "claude", "fichiers", "git", "deploiement", "reglages")),
          f"{PROJECT}/fichiers?fichier=app/projects/page.tsx", f"{PROJECT}/fichiers?fichier=README.md",
          "#/nouveau", "#/skills", "#/planifiees", "#/agents", "#/terminal", "#/deploiements", "#/serveur", "#/utilisation", "#/resume", "#/comparer/c0a1b2c3d4", "#/site/atlas-web",
          *(f"#/bienvenue/{t}" for t in ("motdepasse", "ia", "deploiement", "mobile", "fin")), "#/compte/profil", "#/compte/securite", "#/compte/appareils",
          *(f"#/parametres>{t}" for t in ("claude", "deploy", "git", "notif", "securite", "mobile", "sauvegarde"))]
# nom : (largeur, hauteur, tactile, thème, langue)
SCREENS = {"ordinateur": (1440, 900, False, "light", "fr"), "ordinateur sombre": (1100, 760, False, "dark", "en"),
           "téléphone": (390, 844, True, "light", "fr"), "petit téléphone sombre": (340, 680, True, "dark", "en"),
           "serveur neuf": (1280, 800, False, "light", "fr")}
NEW = "serveur neuf"  # aucune IA installée, aucun projet
READY = "!!document.querySelector('#main') && ![...document.querySelectorAll('#main .skeleton')].some((e) => e.checkVisibility()) && document.querySelector('#main').innerText.trim().length > 20"
CHECK = r"""(touch) => {
  const out = [], W = innerWidth, seen = new Set();
  const say = (kind, el, more) => { const c = typeof el.className === 'string' ? el.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
    const k = `${kind} : <${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${c ? '.' + c : ''}> ${more}`; if (!seen.has(k)) { seen.add(k); out.push(k); } };
  const shown = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && el.checkVisibility({ visibilityProperty: true, opacityProperty: true }); };
  const held = (el) => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') return true; return false; };
  if (document.scrollingElement.scrollWidth > W + 1) out.push(`la page défile en largeur (${document.scrollingElement.scrollWidth} px pour ${W})`);
  const main = document.querySelector('#main');
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('svg') && el.tagName !== 'svg' || !shown(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.right > W + 1 && r.left < W && getComputedStyle(el).position !== 'fixed' && !held(el)) say('dépasse à droite', el, `de ${Math.round(r.right - W)} px`);
  }
  for (const el of main.querySelectorAll('p, h1, h2, h3, label, li, .hint, .sub')) {
    const s = getComputedStyle(el), r = el.getBoundingClientRect(), text = (el.textContent || '').trim();
    if (shown(el) && !el.closest('.md, .xterm, table') && s.whiteSpace !== 'nowrap' && text.length > 20 && r.width < 48 && r.height > 80) say('texte écrasé', el, text.slice(0, 40));
  }
  for (const el of document.querySelectorAll('button, a[href], [role=button], [role=tab], input:not([type=hidden]), select, textarea')) {
    if (!shown(el) || el.closest('.md, .xterm')) continue;
    const label = el.labels && [...el.labels].map((l) => l.innerText).join('');
    const name = (el.innerText || '').trim() || el.getAttribute('aria-label') || el.title || el.getAttribute('aria-labelledby') || label || el.placeholder || el.querySelector('img[alt]:not([alt=""])')?.alt;
    if (!name) say('sans nom', el, el.dataset.act || el.name || el.getAttribute('href') || '');
    const r = el.getBoundingClientRect();
    if (touch && /^(BUTTON|SELECT)$/.test(el.tagName) && (r.height < 24 || r.width < 24)) say('trop petit pour le doigt', el, `${Math.round(r.width)}×${Math.round(r.height)} ${(name || '').split('\n')[0]}`);
  }
  const ids = {};
  for (const el of document.querySelectorAll('[id]')) if (!el.closest('svg')) ids[el.id] = (ids[el.id] || 0) + 1;
  for (const [id, n] of Object.entries(ids)) if (n > 1) out.push(`identifiant en double : ${id}`);
  for (const el of main.querySelectorAll('.notice.err')) if (shown(el)) out.push(`erreur affichée : ${el.innerText.slice(0, 120)}`);
  const walk = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) { const x = walk.currentNode, p = x.parentElement;
    if (/\bundefined\b|\bNaN\b|\[object Object\]|\{[a-z_]+\}/.test(x.data) && !p.closest('pre, code, .mono, .md, .cm-editor, .xterm, .diff, td.s, textarea, script, style') && shown(p)) say('texte suspect', p, x.data.trim().slice(0, 60)); }
  return out;
}"""


# Une réponse d'IA ne doit rien aller chercher ailleurs ; un README du projet, lui, garde ses images
TRAPS = r"""(async () => {
  const { renderMarkdown } = await import(new URL('md.js', document.querySelector('script[type=module][src]').src));
  const bad = '![vu](https://x.invalid/a?b) <img src="//x.invalid/c"> <svg><image href="https://x.invalid/d"/></svg> <picture><source srcset="https://x.invalid/e"></picture>'
    + ' <video poster="https://x.invalid/f"></video>\n\n<table background="https://x.invalid/g"><tr><td>1</td></tr></table>\n\n<img src=x onerror="window.pwn=1"> [ok](https://x.invalid/h)';
  const box = document.createElement('div'), out = [];
  box.innerHTML = await renderMarkdown(bad);
  for (const el of box.querySelectorAll('*')) for (const a of el.attributes) if (/x\.invalid|^on/.test(a.name + a.value) && !(el.tagName === 'A' && a.name === 'href')) out.push(`réponse d'IA : ${el.tagName} ${a.name}=${a.value}`);
  if (box.querySelectorAll('a[href^="https://x.invalid"]').length !== 2) out.push("réponse d'IA : l'image distante devrait devenir un lien");
  box.innerHTML = await renderMarkdown('![x](https://x.invalid/a.png) ![y](img/b.png)', { base: '/api/projects/p', path: 'README.md' });
  const got = [...box.querySelectorAll('img')].map((i) => i.getAttribute('src')).join(' ');
  if (!/^https:\/\/x\.invalid\/a\.png (data:image|\/api\/projects\/p\/download)/.test(got)) out.push(`README : ${got}`);  // la démo remplace les images du projet
  return out;
})()"""


# Un texte commencé reste quand on change de page ou qu'on recharge ; chaque conversation a le sien ; l'envoi l'efface
def drafts(tab):
    def go(page, field, want=None, write=None):
        tab.js(f"location.hash = {json.dumps(page)}; 1")
        tab.until(f"!!document.querySelector({json.dumps(field)})")
        time.sleep(0.4)
        got = tab.js(f"document.querySelector({json.dumps(field)})?.value")
        if want is not None and got != want:
            out.append(f"{page} : « {got} » au lieu de « {want} »")
        if write is not None:
            tab.js(f"(() => {{ const x = document.querySelector({json.dumps(field)}); x.value = {json.dumps(write)}; x.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
    out, claude, codex = [], f"{PROJECT}/claude?agent=claude", f"{PROJECT}/claude?agent=codex"
    go("#/", "#hc-text", "", "tâche commencée")
    go(claude, "#chat-text", "", "message pour Claude")
    go(codex, "#chat-text", "", "message pour Codex")
    go(f"{PROJECT}/git", "#commit-msg", "", "commit commencé")
    go("#/projets", "#main")
    go(claude, "#chat-text", "message pour Claude")
    tab("Page.reload")
    tab.until(READY, 15)
    go("#/", "#hc-text", "tâche commencée")
    go(f"{PROJECT}/git", "#commit-msg", "commit commencé")
    go(codex, "#chat-text", "message pour Codex")
    go(claude, "#chat-text", "message pour Claude")
    tab.js("document.querySelector('#chat-form').requestSubmit(); new Promise((r) => setTimeout(r, 900))")
    go("#/projets", "#main")
    go(claude, "#chat-text", "")
    go(codex, "#chat-text", "message pour Codex")
    return out


class Chrome:
    """Un Chrome sans affichage et ses onglets, un par fil d'exécution."""

    def __init__(self, path, profile):
        (r_in, self.w), (self.r, w_out) = os.pipe(), os.pipe()

        def plug():
            a, b = os.dup(r_in), os.dup(w_out)  # 3 et 4 sont peut-être déjà pris
            os.dup2(a, 3)
            os.dup2(b, 4)
        # Bac à sable coupé : pages locales, et il ne démarre pas sur les exécuteurs Ubuntu récents
        self.proc = subprocess.Popen([path, "--headless", "--no-sandbox", "--disable-gpu", "--no-first-run", "--disable-extensions", "--hide-scrollbars",
                                      f"--user-data-dir={profile}", "--remote-debugging-pipe", "about:blank"],
                                     preexec_fn=plug, close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(r_in)
        os.close(w_out)
        self.lock, self.n, self.waiting, self.tabs = threading.Lock(), 0, {}, {}
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = b""
        while True:
            try:
                part = os.read(self.r, 1 << 20)
            except OSError:
                part = b""
            if not part:
                for q in list(self.waiting.values()):
                    q.put({"error": {"message": "navigateur fermé"}})
                return
            *whole, buf = (buf + part).split(b"\0")
            for raw in whole:
                m = json.loads(raw)
                if "id" in m:
                    self.waiting.pop(m["id"]).put(m)
                elif m.get("sessionId") in self.tabs:
                    self.tabs[m["sessionId"]](m["method"], m["params"])

    def call(self, method, params=None, session=None, timeout=30):
        q = queue.Queue()
        with self.lock:
            self.n += 1
            self.waiting[self.n] = q
            msg = {"id": self.n, "method": method, "params": params or {}, **({"sessionId": session} if session else {})}
            data = json.dumps(msg).encode() + b"\0"
            while data:
                data = data[os.write(self.w, data):]
        m = q.get(timeout=timeout)
        if "error" in m:
            raise RuntimeError(f"{method} : {m['error'].get('message')}")
        return m["result"]

    def close(self):
        self.proc.terminate()
        self.proc.wait(10)


class Tab:
    def __init__(self, chrome, screen, beside=None):
        w, h, self.touch, theme, _lang = SCREENS[screen]
        self.chrome, self.errors = chrome, []
        # Un contexte par écran : réglages et mémoire du navigateur séparés, sauf à côté d'un autre onglet
        self.context = context = beside.context if beside else chrome.call("Target.createBrowserContext")["browserContextId"]
        target = chrome.call("Target.createTarget", {"url": "about:blank", "browserContextId": context, **({} if beside else {"width": w, "height": h})})["targetId"]
        self.id = chrome.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        chrome.tabs[self.id] = self._event
        for x in ("Page", "Runtime", "Log"):
            self("%s.enable" % x)
        self("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=self.touch)
        self("Emulation.setTouchEmulationEnabled", enabled=self.touch)
        self("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": theme}, {"name": "prefers-reduced-motion", "value": "reduce"}])

    def __call__(self, method, **params):
        return self.chrome.call(method, params, self.id)

    def _event(self, method, p):
        if method == "Runtime.exceptionThrown":
            d = p["exceptionDetails"]
            self.errors.append("erreur JavaScript : " + (d.get("exception", {}).get("description") or d["text"])[:300])
        elif method == "Runtime.consoleAPICalled" and p["type"] == "error":
            self.errors.append("console : " + " ".join(str(a.get("value") or a.get("description")) for a in p["args"])[:300])
        elif method == "Log.entryAdded" and p["entry"]["level"] == "error":
            self.errors.append(f"journal : {p['entry']['text'][:200]} {p['entry'].get('url', '')}")

    def js(self, code):
        r = self("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description") or r["exceptionDetails"]["text"])
        return r["result"].get("value")

    def until(self, code, wait=8):
        end = time.time() + wait
        while time.time() < end:
            try:
                if self.js(code):
                    return True
            except RuntimeError as e:
                if "navigated or closed" not in str(e):  # page en train d'être rechargée : on redemande
                    raise
            time.sleep(0.05)
        return False


def visit(chrome, base, screen, routes, shots):
    """{page: [défauts]} pour un écran."""
    tab, out = Tab(chrome, screen), {}
    theme, lang = SCREENS[screen][3:]
    tab("Page.navigate", url=f"{base}?lang={lang}&theme={theme}&shot=1{'&fresh=1' if screen == NEW else ''}")
    if screen == NEW:
        routes = [r for r in routes if PROJECT not in r and "atlas-web" not in r]
    if not tab.until(READY, 15):
        return {"démarrage": ["l'interface ne s'affiche pas", *tab.errors]}
    traps = tab.js(TRAPS)
    if traps:
        out["contenu piégé"] = traps
    if screen == "ordinateur" and any(PROJECT in r for r in routes):
        out["brouillons"] = drafts(tab)
    for route in routes:
        tab.errors.clear()
        page, _sep, section = route.partition(">")
        tab.js(f"location.hash = {json.dumps(page)}; new Promise((r) => setTimeout(r, 60))")
        bad = [] if tab.until(READY) else ["la page reste vide"]
        if route.endswith(".tsx") and not tab.until("!!document.querySelector('.cm-line [class*=hl-]')"):
            bad.append("éditeur de code absent, ou sans couleurs")
        if section and not tab.js(f"(() => {{ const b = document.querySelector('#main [data-act=stab][data-t={section}]'); b?.click(); return !!b; }})()"):
            bad.append("rubrique introuvable")
        tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 450))]).then(() => 1)")
        bad += tab.js(f"({CHECK})({json.dumps(tab.touch)})") + tab.errors
        if shots:
            name = f"{screen}-{route.strip('#/').replace('/', '-').replace('>', '-').replace('?', '-') or 'accueil'}.png".replace(" ", "-")
            (shots / name).write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))
        out[route] = bad
    return out


def find_chrome(given):
    local = sorted(glob.glob(str(Path.home() / ".cache/ms-playwright/chromium*/chrome-*/*chrom*")) + glob.glob(str(Path.home() / ".cache/ms-playwright/chromium*/chrome-*/chrome-headless-shell")))
    for c in (given, os.environ.get("CHROME"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", *local):
        if c and shutil.which(c):
            return shutil.which(c)
    sys.exit("screens : Chrome introuvable (--chrome ou variable CHROME)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--chrome")
    ap.add_argument("--only", default="", help="seulement les pages dont l'adresse contient ce texte")
    ap.add_argument("--shots", type=Path, help="garde une image de chaque page dans ce dossier")
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    routes, bad = [r for r in ROUTES if args.only in r], 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # Démo construite à part : _site/ n'est pas touché
        build_site.OUT, build_site.DEMO = Path(tmp) / "site", Path(tmp) / "site" / "demo"
        build_site.ROOT = Path(tmp)
        build_site.build()
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(build_site.PagesHandler, directory=str(build_site.OUT)))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        chrome, results = Chrome(find_chrome(args.chrome), Path(tmp) / "profil"), {}

        def run(screen):
            try:
                results[screen] = visit(chrome, f"http://127.0.0.1:{httpd.server_port}{build_site.PREFIX}/demo/", screen, routes, args.shots)
            except Exception as e:  # noqa: BLE001 : à signaler, quel que soit l'écran
                results[screen] = {"arrêt": [f"{type(e).__name__} : {e}"]}
        try:
            threads = [threading.Thread(target=run, args=(s,)) for s in SCREENS]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
        finally:
            chrome.close()
            httpd.shutdown()
    for screen, pages in results.items():
        wrong = {r: b for r, b in pages.items() if b}
        bad += len(wrong)
        print(f"{'ÉCHEC' if wrong else 'ok   '} {screen} : {len(pages)} page(s)")
        for r, b in wrong.items():
            print(f"      {r}")
            for x in b:
                print(f"        - {x}")
    print("\nTout est OK" if not bad else f"\n{bad} page(s) à corriger")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
