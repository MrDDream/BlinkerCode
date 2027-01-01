#!/usr/bin/env python3
"""L'interface quand l'application tourne sous Linux : ses propres textes, rien de Windows, le raccourci donné par le bureau, le verrou seulement s'il est possible.

    python3 tools/essai_linux.py [dossier des captures]"""
import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import desktop, isolated  # noqa: E402
import screens  # noqa: E402


def main():
    shots, bad, j = Path(sys.argv[1]) if sys.argv[1:] else None, [], json.dumps
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def expect(ok, what):
        print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
        if not ok:
            bad.append(what)
    with isolated() as s, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        (s.tmp / "pc").mkdir()
        for f in ("linux", "sans-icones", "sans-hello"):
            (s.tmp / "pc" / f).touch()  # core/examples/dev.rs
        (s.tmp / "pc/paquet").write_text("aucun")
        with desktop(s.tmp / "pc") as d:
            chrome = screens.Chrome(screens.find_chrome(None), profile)
            try:
                for lang in ("fr", "en"):
                    screens.SCREENS[lang] = (1280, 900, False, "light", lang)
                tab = screens.Tab(chrome, "fr")
                tab("Page.addScriptToEvaluateOnNewDocument", source="localStorage.getItem('blinkercode.lang') || localStorage.setItem('blinkercode.lang', 'fr');")
                tab("Page.navigate", url=d + "/")
                expect(tab.until("!!document.querySelector('#pair')", 10) and tab.js("document.documentElement.dataset.os") == "linux", "page marquée Linux")
                expect(tab.js("document.querySelector('[name=sshkey]').placeholder").startswith("/home/"), "exemple de clé SSH à la façon de Linux")
                tab.js(f"(() => {{ const f = document.querySelector('#pair'); f.link.value = {j(s.link())}; f.link.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")
                tab.until("!document.querySelector('#pair-to').hidden")
                tab.js("document.querySelector('#pair button').click()")
                tab.until("!!document.querySelector('.pair-code')")
                dev = s.devices()[0]
                expect(dev["model"] == "Linux (Ubuntu 26.04)", f"système annoncé au serveur : {dev['model']}")
                s.web.call("POST", f"/api/devices/{dev['id']}/approve", {})
                for lang, start in (("fr", "Démarrer avec la session"), ("en", "Start when I log in")):
                    tab.js(f"localStorage.setItem('blinkercode.lang', '{lang}')")
                    tab("Page.navigate", url=d + "/#/")
                    tab("Page.reload")
                    tab.until("document.querySelectorAll('.side .nav a:not([hidden])').length === 5", 10)
                    tab.js("location.hash = '#/parametres'")
                    expect(tab.until("!!document.querySelector('#set-pc [data-k=autostart]')", 8), f"{lang} : réglages de ce PC")
                    text = tab.js("document.querySelector('#main, main').innerText")
                    expect(start in text and "Windows" not in text, f"{lang} : aucun mot de Windows")
                    expect("AppIndicator" in text, f"{lang} : bureau sans icônes, dit")
                    expect(not tab.js("!!document.querySelector('[data-k=lock]')"), f"{lang} : pas de verrou proposé")
                    expect("only your account can read" in text or "seul ton compte peut lire" in text, f"{lang} : dit que la clé est dans un fichier, faute de trousseau")
                    if shots:
                        (shots / f"linux-{lang}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))
                # Raccourci tenu par le bureau (Wayland), et verrou quand polkit répond
                (s.tmp / "pc" / "sans-hello").unlink()
                for state, keys, said in (("none", "", "BlinkerCode --quick"), ("off", "", "Your desktop will ask"), ("on", "Ctrl+Alt+B", "can be changed in your desktop")):
                    (s.tmp / "pc" / "raccourci").write_text(j({"state": state, "text": keys}))
                    tab("Page.reload")
                    tab.until("!!document.querySelector('#set-pc [data-k=lock]')", 10)
                    text = tab.js("document.querySelector('#set-pc').innerText")
                    expect(said in text and keys in text and "Press the keys" not in text, f"raccourci du bureau, {state}")
                    expect(tab.js("document.querySelector('#set-pc [data-k=granted]')?.checked ?? null") == {"none": None, "off": False, "on": True}[state], f"interrupteur, {state}")
                    if shots:
                        tab.js("document.querySelector('#set-pc').scrollIntoView()")
                        (shots / f"raccourci-{state}.png").write_bytes(base64.b64decode(tab("Page.captureScreenshot")["data"]))
                expect("session password" in text and "Hello" not in text, "verrou : le mot de passe de la session, pas Windows Hello")
                ask = "fetch('/app/{0}', {{ method: '{1}', headers: {{ 'X-BlinkerCode': '1', 'Content-Type': 'application/json' }}, body: {2} }}).then((r) => r.json())"
                expect(tab.js(ask.format("update", "POST", "'{}'")) == {"version": "", "pending": False}, "installé autrement que par un paquet : aucune mise à jour proposée")
                errors = [e for e in tab.errors if "404" not in e]  # ce qu'un appareil sans administration n'a pas
                expect(not errors, f"aucune erreur {errors[:3]}")
            finally:
                chrome.close()
    print("échecs :", len(bad))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
