#!/usr/bin/env python3
"""Le paquet Linux sur un vrai bureau GNOME, sous Wayland, dans un conteneur : association, raccourci et capture par les portails, notifications, verrou.

    docker build -t blinkercode-gnome -f tools/Dockerfile.gnome tools     # une fois
    python3 tools/essai_gnome.py <dossier des captures> [verrou | trousseau | maj]   # après tools/paquets.sh"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import DESKTOP, TALKS, isolated  # noqa: E402

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
out.chmod(0o777)
for f in ("ordres", "reponses"):
    (out / f).unlink(missing_ok=True)
PART = (sys.argv[2:] or [""])[0]
bad, asked = [], 0


def expect(ok, what):
    print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
    if not ok:
        bad.append(what)


def do(*order, wait=30):
    """Un geste dans la session, et sa réponse."""
    global asked
    with open(out / "ordres", "a") as f:
        f.write(json.dumps(order) + "\n")
    asked += 1
    for _i in range(int(wait / 0.05)):
        got = (out / "reponses").read_text().splitlines() if (out / "reponses").exists() else []
        if len(got) >= asked:
            return json.loads(got[asked - 1])
        time.sleep(0.05)
    raise RuntimeError(f"sans réponse : {order} " + (out / "session.log").read_text()[-600:])


def until(test, wait=15):
    end = time.time() + wait
    while time.time() < end:
        if r := test():
            return r
        time.sleep(0.25)
    return None


def windows():
    """[titre, devant, x, y, largeur, hauteur] de chaque fenêtre à l'écran."""
    return do("js", "global.get_window_actors().filter(a => a.visible && !a.meta_window.minimized).map(a => { const w = a.meta_window, r = w.get_frame_rect(); return [w.get_title() ?? '', w.has_focus(), r.x, r.y, r.width, r.height]; })") or []


def seen(title, front=None):
    return next((w for w in windows() if title in w[0] and front in (None, w[1])), None)


def drawn(name):
    """Accueil arrivé : la barre de gauche et les projets récents sont dessinés."""
    do("shot", name)
    return all(do("look", name, *part) > 9 for part in ((20, 170, 250, 40), (300, 640, 1050, 110)))


def settings():
    """Réglages, partie « Sur ce PC »."""
    do("click", 250, 858)
    time.sleep(1.5)
    do("move", 1000, 500)
    do("wheel", 30)
    time.sleep(0.8)


def click_in(w, right, y):
    do("click", w[2] + w[4] - right, w[3] + y)


def pair(s):
    s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True})
    said = lambda: "".join(f.read_text() for f in (s.tmp / "home/.claude/projects").rglob("*.jsonl"))
    do("js", "1", wait=40)
    do("run", "BlinkerCode")
    expect(until(lambda: seen("BlinkerCode", True)), "fenêtre ouverte sous Wayland")
    time.sleep(2.5)
    do("js", f"imports.gi.St.Clipboard.get_default().set_text(imports.gi.St.ClipboardType.CLIPBOARD, {json.dumps(s.link())}); 1")
    do("press", "ctrl+v")
    time.sleep(1.5)
    do("press", "Return")
    if PART == "trousseau":
        expect(until(lambda: do("js", "Main.modalCount") > 0), "trousseau fermé : GNOME interroge la personne")
        time.sleep(0.8)
        do("shot", "0-trousseau")
        do("text", "essai")
        do("press", "Return")
    expect(until(s.devices), "lien collé, demande reçue")
    dev = s.devices()[0]
    expect("Ubuntu" in dev["model"], f"système annoncé : {dev['model']}")
    s.web.call("POST", f"/api/devices/{dev['id']}/approve", {})
    expect(until(lambda: drawn("1-accueil"), 30), "approuvé : accueil affiché")
    return said


def main(s):
    said = pair(s)
    # Raccourci : l'interrupteur des réglages, puis la question de GNOME
    settings()
    do("shot", "2-reglages")
    do("click", 772, 671)
    ask = until(lambda: seen("Add Keyboard Shortcuts", True))
    expect(ask, "raccourci demandé à GNOME, qui interroge la personne")
    click_in(ask, 25, 22)
    until(lambda: not seen("Add Keyboard Shortcuts"))
    time.sleep(0.8)
    do("press", "ctrl+alt+b")
    expect(until(lambda: seen("new request", True)), "accordé : Ctrl Alt B ouvre la petite fenêtre, prête à écrire")
    do("shot", "3-petite")

    # Capture de l'écran : permise une fois pour toutes
    w = seen("new request")
    do("click", w[2] + 98, w[3] + 148)
    expect(until(lambda: do("js", "Main.modalCount") > 0), "capture : GNOME demande la permission")
    do("shot", "4-permission")
    do("click", 805, 524)
    expect(until(lambda: seen("new request", True)), "la petite fenêtre revient")
    time.sleep(1)
    do("shot", "5-capture")
    expect(do("sh", "find ~ -name 'Screenshot*'") == "", "aucune image laissée dans le dossier de la personne")
    do("text", "lance la commande")
    do("press", "Return")
    expect(until(lambda: "lance la commande" in said()), "demande envoyée")
    expect(".png" in said(), "avec la capture")

    # Notification, pendant qu'un autre programme est devant
    do("run", "gnome-control-center")
    until(lambda: seen("Settings", True))
    told = lambda: do("js", "Main.messageTray.getSources().flatMap(s => s.notifications.map(n => [s.title, n.title, n.body]))") or []
    n = until(told)
    expect(n and n[0][0] == "BlinkerCode" and "waiting for your answer" in n[0][1] and n[0][2].startswith("Atlas · "), f"notification à notre nom : {n}")
    time.sleep(1)
    do("click", 700, 16)
    time.sleep(0.8)
    do("click", 685, 73)
    time.sleep(0.8)
    do("shot", "6-notification")
    do("click", 440, 197)
    expect(until(lambda: "tool_result" in said() or not told()), "Oui, depuis la notification")
    expect(not seen("BlinkerCode", True), "sans quitter l'autre programme")
    do("press", "Escape")
    s.web.call("POST", "/api/projects/atlas/chat/send", {"text": "réfléchis longtemps", "files": [], "key": "k2"})
    expect(until(told, 30), "fin du travail annoncée")
    do("click", 700, 16)
    time.sleep(0.8)
    do("click", 500, 115)
    expect(until(lambda: seen("BlinkerCode", True)), "clic sur la notification : BlinkerCode passe devant, malgré Wayland")
    do("shot", "7-devant")


def keyring(s):
    """Trousseau fermé à l'arrivée : l'association attend la réponse, puis continue."""
    pair(s)
    kept = do("sh", "cd ~/.local/share/io.github.mrddream.blinkercode.desktop && ls")
    expect("sealed" in kept, f"clé gardée par le trousseau : {kept.split()}")


def update(s):
    """Nouvelle version : un clic, le mot de passe demandé à notre nom, et l'application rouverte. Après « tools/paquets.sh essai »."""
    s.web.call("PUT", "/api/settings", {"update_check": False})  # rien n'est demandé à GitHub
    (s.tmp / "data/app").mkdir(parents=True, exist_ok=True)
    for f in (DESKTOP / "target/essai/neuf").iterdir():
        shutil.copy(f, s.tmp / "data/app")
    pair(s)
    version = lambda: do("sh", "dpkg-query -W -f '${Version}' blinkercode-desktop")
    pid = lambda: do("sh", "pgrep -o -x BlinkerCode")
    before = pid()
    expect(until(lambda: do("shot", "20-annonce") and do("look", "20-annonce", 20, 770, 240, 40) > 9), "nouvelle version annoncée dans la barre latérale")
    for part, said in (("refus", "Annuler : rien n'est installé"), ("oui", "mot de passe donné : nouvelle version installée")):
        do("click", 140, 790)
        time.sleep(1)
        do("shot", f"21-{part}")
        do("press", "Tab")
        do("press", "Return")
        expect(until(lambda: do("js", "Main.modalCount") > 0, 20), "GNOME demande le mot de passe")
        time.sleep(0.8)
        do("shot", f"22-{part}")
        if part == "refus":
            do("press", "Escape")
            time.sleep(2)
            do("shot", "23-refus")
            expect(version() != "9.0.0" and pid() == before, said)
        else:
            do("text", "essai")
            do("press", "Return")
            expect(until(lambda: version() == "9.0.0", 60), said)
    expect(until(lambda: pid() not in ("", before) and seen("BlinkerCode"), 30), "application rouverte, la précédente fermée")
    expect(until(lambda: drawn("24-rouverte"), 20), "toujours associée")
    expect(do("sh", "ls -d /tmp/blinkercode-pc-maj-* /run/blinkercode-* 2>/dev/null") == "", "aucun fichier laissé")


def lock(s):
    """Verrou : le mot de passe de la session, demandé par GNOME."""
    pair(s)
    settings()
    do("click", 772, 777)
    expect(until(lambda: do("js", "Main.modalCount") > 0), "verrou : GNOME demande le mot de passe")
    time.sleep(0.8)
    do("shot", "8-mot-de-passe")
    do("text", "faux")
    do("press", "Return")
    time.sleep(3.5)
    do("shot", "9-refus")
    do("press", "Escape")
    until(lambda: do("js", "Main.modalCount") == 0)
    time.sleep(1)
    kept = lambda: json.loads(do("sh", "cat ~/.local/share/io.github.mrddream.blinkercode.desktop/settings.json"))
    expect(kept()["lock"] is False, "faux mot de passe : verrou non posé")
    do("click", 772, 777)
    until(lambda: do("js", "Main.modalCount") > 0)
    time.sleep(0.8)
    do("text", "essai")
    do("press", "Return")
    expect(until(lambda: kept()["lock"]), "bon mot de passe : verrou posé")
    do("sh", "pkill -x BlinkerCode; sleep 1")
    do("run", "BlinkerCode")
    expect(until(lambda: do("js", "Main.modalCount") > 0), "à l'ouverture : mot de passe demandé")
    time.sleep(1)
    do("shot", "10-verrouille")
    do("press", "Escape")
    time.sleep(1.5)
    do("shot", "11-refuse")
    do("press", "Return")
    until(lambda: do("js", "Main.modalCount") > 0)
    time.sleep(0.8)
    do("text", "essai")
    do("press", "Return")
    until(lambda: do("js", "Main.modalCount") == 0)
    time.sleep(2.5)
    do("shot", "12-ouvert")


if __name__ == "__main__":
    with isolated(fake=TALKS, lang="en") as s:
        s.lang = "en"
        name = f"bc-gnome-{s.gport}"
        subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "--network", "host", "--memory", "3g", "--security-opt", "seccomp=unconfined", "--security-opt", "apparmor=unconfined", "--security-opt", "writable-cgroups=true", "--cgroupns", "private",
                        "--tmpfs", "/run", "--tmpfs", "/run/lock", "-e", "container=docker",
                        "-v", f"{DESKTOP / 'target/essai/ancien.deb' if PART == 'maj' else next((DESKTOP / 'out').glob('BlinkerCode-Linux-*.deb'))}:/b.deb:ro", "-v", f"{DESKTOP / 'tools'}:/g:ro", "-v", f"{out}:/out", "blinkercode-gnome", "bash", "/g/gnome.sh", PART], check=True, stdout=subprocess.DEVNULL)
        try:
            (pair if os.environ.get("GARDER") else {"": main, "verrou": lock, "trousseau": keyring, "maj": update}[PART])(s)
            time.sleep(int(os.environ.get("GARDER", 0)))  # pour regarder à la main
        except Exception as e:  # noqa: BLE001
            expect(False, repr(e)[:300])
            do("shot", "echec")
        finally:
            subprocess.run(["docker", "exec", name, "sh", "-c", "cp /tmp/app.log /out/app.log"], capture_output=True)
            subprocess.run(["docker", "stop", "-t", "1", name], stdout=subprocess.DEVNULL)
    print("échecs :", len(bad))
    sys.exit(bool(bad))
