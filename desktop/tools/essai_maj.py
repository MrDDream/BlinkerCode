#!/usr/bin/env python3
"""Nouvelle version de l'application : annoncée seulement si elle est signée par nous, contrôlée, puis lancée. L'installeur est faux, sa signature est vraie.

    python3 tools/essai_maj.py [dossier des captures ou -] [exe | deb | rpm] [tel : par la passerelle, avec les droits d'un téléphone]"""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import desktop, isolated  # noqa: E402
import screens  # noqa: E402
import signer  # noqa: E402

EXE = b"FAUX INSTALLEUR"


def main():
    shots, bad, j = Path(sys.argv[1]) if sys.argv[1:] and sys.argv[1] != "-" else None, [], json.dumps
    kind = (sys.argv[2:] or ["exe"])[0]
    name = lambda v: f"BlinkerCode-{'Windows' if kind == 'exe' else 'Linux'}-v{v}.{kind}"  # noqa: E731
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated() as s, desktop(s.tmp / "pc") as d, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        s.web.call("PUT", "/api/settings", {"update_check": False})  # rien n'est demandé à GitHub
        app = s.tmp / "data/app"
        app.mkdir(parents=True, exist_ok=True)
        log = s.tmp / "pc/host.log"
        keys = {}
        for n in ("ours", "other"):
            keys[n] = s.tmp / f"{n}.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(keys[n])], check=True, capture_output=True)

        def offer(version, key):
            for f in app.glob("BlinkerCode-[WL]*"):
                f.unlink()
            f = app / name(version)
            f.write_bytes(EXE)
            card, public = signer.sign(f, keys[key])
            f.with_name(f.name + ".sig").write_text(json.dumps(card))
            return f, public
        _f, public = offer("9.0.0", "other")
        (s.tmp / "pc").mkdir(exist_ok=True)
        if kind != "exe":
            (s.tmp / "pc/linux").touch()
            (s.tmp / "pc/paquet").write_text(kind)
        _f, public = offer("0.0.1", "ours")
        (s.tmp / "pc/cle-maj").write_text(public)
        chrome = screens.Chrome(screens.find_chrome(None), profile)
        screens.SCREENS["pc"] = (1280, 820, False, "light", "fr")
        try:
            tab = screens.Tab(chrome, "pc")
            tab("Page.addScriptToEvaluateOnNewDocument", source="localStorage.setItem('blinkercode.lang', 'fr'); localStorage.setItem('blinkercode.theme', 'light'); addEventListener('unhandledrejection', (e) => (window.__bad ??= []).push(String(e.reason)));")
            tab("Page.navigate", url=d + "/")

            def shot(name):
                tab.js("Promise.all([document.fonts.ready, new Promise((r) => setTimeout(r, 300))]).then(() => 1)")
                if shots:
                    (shots / f"maj-{name}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))

            def until(js, what, wait=10):
                ok = tab.until(js, wait)
                expect(ok, what)
                if not ok:
                    print("       ", tab.js("location.hash + ' ' + document.body.innerText.slice(-300)"), tab.errors[-2:])
                    shot(f"echec-{len(bad)}")

            def reopen():
                tab.js("window.__old = 1; setTimeout(() => location.reload(), 30); 1")
                until("!window.__old && !!document.querySelector('#side-update')", "application rouverte", 15)
                time.sleep(1)
            until("!!document.querySelector('#pair')", "page d'association")
            phone = sys.argv[3:] == ["tel"]
            if not phone:
                s.admin()
            tab.js(f"(() => {{ const e = document.querySelector('#pair [name=link]'); e.value = {j(s.link() if phone else s.desk_link())}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
            until("!document.querySelector('#pair-to').hidden", "lien lu")
            tab.js("document.querySelector('#pair button').click()")
            until("!!document.querySelector('.pair-code')", "code affiché")
            offer("9.0.0", "ours")
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            until("!!document.querySelector('#side-update')", "accueil", 15)
            until("!!document.querySelector('#side-update [data-update]')", "annoncée dès l'association, sans rouvrir l'application", 8)
            offer("0.0.1", "ours")
            reopen()
            none = "!document.querySelector('[data-update]')"
            expect(tab.js(none), "version plus ancienne : rien n'est proposé")
            offer("9.0.0", "other")
            reopen()
            expect(tab.js(none), "signée par une autre clé : rien n'est annoncé")
            f, _p = offer("9.0.0", "ours")
            reopen()
            until("document.querySelector('#side-update [data-update]')?.textContent.includes('9.0.0')", "la nôtre : annoncée dans la barre latérale")
            shot("barre")
            tab.js("document.querySelector('.side-mini').click()")
            shot("barre-reduite")
            tab.js("document.querySelector('.side-mini').click()")
            tab.js("location.hash = '#/parametres'")
            until("document.querySelector('#set-update [data-update]')?.textContent.includes('9.0.0')", "et dans les paramètres")
            tab.js("document.querySelector('#set-update').scrollIntoView({ block: 'center' })")
            shot("parametres")

            def go():
                tab.js("document.querySelector('#side-update [data-update]').click()")
                until("!!document.querySelector('dialog[open] [value=ok]')", "confirmation demandée")
            go()
            shot("confirmation")
            tab.js("document.querySelector('dialog[open] [data-close]').click()")
            time.sleep(0.5)
            expect("install" not in log.read_text(), "Annuler : rien n'est lancé")
            f.write_bytes(b"INSTALLEUR PIEGE")
            go()
            tab.js("document.querySelector('dialog[open] [value=ok]').click()")
            until("document.body.textContent.includes('pas celui de BlinkerCode')", "fichier changé sur le serveur : refusé, et dit")
            expect("install" not in log.read_text(), "fichier changé : rien n'est lancé")
            f.write_bytes(EXE)
            until("!document.querySelector('#side-update [data-update]').disabled", "on peut réessayer")
            go()
            expect(tab.js("document.querySelector('dialog[open]').innerText.includes('administrateur')") == (kind != "exe"), "mot de passe annoncé sous Linux seulement")
            for why, said in (("refused", None), ("E: paquet cassé", "E: paquet cassé")):  # la personne dit non ; le gestionnaire de paquets échoue
                (s.tmp / "pc/install-refus").write_text(why)
                tab.js("document.querySelectorAll('.toast').forEach((t) => (t.textContent = '')); 1")
                asked = "performance.getEntriesByType('resource').filter((e) => e.name.endsWith('/app/update') && e.responseEnd).length"
                was = tab.js(asked)
                tab.js("document.querySelector('dialog[open] [value=ok]').click()")
                until(f"{asked} > {was}", "réponse reçue")  # avant elle, le bouton n'est pas encore grisé, ou l'est encore
                if said:
                    until(f"document.body.textContent.includes({j(said)})", "échec de l'installation : dit")
                until("!document.querySelector('dialog[open]') && !document.querySelector('#side-update [data-update]').disabled", "le bouton revient")
                if not said:
                    expect(not tab.js("[...document.querySelectorAll('.toast')].some((t) => t.offsetParent && /install/i.test(t.textContent))"), "refus : aucune erreur montrée")
                go()
            (s.tmp / "pc/install-refus").unlink()
            tab.js("document.querySelector('dialog[open] [value=ok]').click()")
            for _i in range(50):
                if "install" in log.read_text():
                    break
                time.sleep(0.1)
            expect(f"install {name('9.0.0')} FAUX INSTALLEUR" in log.read_text(), "installeur vérifié, puis lancé")
            until("document.querySelector('#side-update [data-update]').disabled", "installation en cours")
            expect(not tab.js("window.__bad || []"), f"aucune erreur {tab.js('window.__bad || []')}")
        finally:
            chrome.close()
    print(f"\n{len(bad)} échec(s)" if bad else "\nTout est bon")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
