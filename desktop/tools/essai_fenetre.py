#!/usr/bin/env python3
"""La vraie fenêtre (version Linux) sur un écran virtuel, dans le conteneur : association au clavier, liste, instance unique.

    python3 tools/essai_fenetre.py <dossier des captures> [detacher|bureau|sans-icones]
    # avant : tools/dk sh -c 'cargo build -p blinkercode-desktop --features custom-protocol --bins --example bureau'"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import DESKTOP, TALKS, isolated, wait_port  # noqa: E402
from smoke import free_port  # noqa: E402

GLOBE = (325, 133)  # onglet « Aperçu du site » du panneau, depuis le coin haut droit

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
DETACH = sys.argv[2:] == ["detacher"]  # seconde partie, à part : une conversation dans sa propre fenêtre
LINUX = sys.argv[2:] == ["bureau"]  # ce qui passe par le bureau : notifications, icône, compteur
BARE = sys.argv[2:] == ["sans-icones"]  # un bureau sans place pour les icônes (GNOME seul)
SCREEN = 78 if DETACH else 79 if LINUX else 80 if BARE else 77
APP, DESK = "/work/target/debug/BlinkerCode", "/work/target/debug/examples/bureau"
OUT = (110, 72)  # bouton « Détacher », depuis le coin haut droit
bad = 0


def expect(ok, what):
    global bad
    bad += not ok
    print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)


with isolated(fake=TALKS) as s:
    s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True})
    (s.tmp / "passwd").write_text("root:x:0:0::/root:/bin/sh\nessai:x:1000:1000::/tmp/h:/bin/sh\n")  # dbus veut connaître l'utilisateur
    name = f"bc-fenetre-{s.gport}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "--network", "host", "--memory", "2g", "-v", f"{DESKTOP}:/work:ro", "-v", f"{out}:/out", "-v", f"{s.tmp / 'passwd'}:/etc/passwd:ro", "-u", "1000:1000",
                    "-e", "HOME=/tmp/h", "-e", f"DISPLAY=:{SCREEN}", "-e", "LIBGL_ALWAYS_SOFTWARE=1", "-e", "WEBKIT_DISABLE_COMPOSITING_MODE=1", "blinkercode-desktop-build", "sh", "-c",
                    f"mkdir -p /tmp/h; Xvfb :{SCREEN} -screen 0 1400x900x24 -nolisten tcp >/dev/null 2>&1 & sleep 1; openbox & dbus-run-session sh -c '{DESK} /tmp/ordres >/out/bureau.log 2>&1 & sleep 0.5; exec {APP}' >/out/fenetre.log 2>&1; exec sleep 120"],
                   check=True, stdout=subprocess.DEVNULL)

    def x(cmd):
        return subprocess.run(["docker", "exec", name, "sh", "-c", cmd], capture_output=True, text=True).stdout.strip()

    def told():
        return (out / "bureau.log").read_text()

    def order(line):
        x(f"echo '{line}' >> /tmp/ordres")

    def until(test, tries=60):
        for _ in range(tries):
            if test():
                return True
            time.sleep(0.25)
        return False

    def desktop():
        big = "xdotool search --onlyvisible --name '^BlinkerCode$'"
        said = lambda: "".join(f.read_text() for f in (s.tmp / "home/.claude/projects").rglob("*.jsonl"))
        send = lambda text, key: s.web.call("POST", "/api/projects/atlas/chat/send", {"text": text, "files": [], "key": key})
        close = lambda: x(f"xdotool windowactivate --sync $({big} | tail -1); xdotool key alt+F4")
        expect("icône posée" in told(), "icône posée")
        close()
        expect(until(lambda: x(big) == ""), "fenêtre fermée, cachée")
        order("icône")
        expect(until(lambda: x(big) != ""), "clic sur l'icône : la fenêtre revient")
        close()
        until(lambda: x(big) == "")
        send("lance la commande", "k1")
        expect(until(lambda: "'o0'" in told() or '"o0"' in told()), "question : notification avec ses réponses")
        expect(until(lambda: "compteur Some(I64(1))" in told()), "compteur du dock à 1")
        order("clic o0")
        expect(until(lambda: told().count("compteur Some(I64(0))") > 1), "réponse donnée depuis la notification : plus rien n'attend")
        expect(x(big) == "", "sans ouvrir la fenêtre")
        time.sleep(2)
        send("réfléchis longtemps", "k2")
        expect(until(lambda: '"inline-reply"' in told()), "fin du travail : notification avec un champ de réponse")
        order("réponse Merci depuis la notification")
        expect(until(lambda: "Reçu : Merci depuis la notification" in said()), "réponse écrite dans la notification, reçue par l'IA")
        time.sleep(2)
        send("encore longtemps", "k3")
        until(lambda: told().count('"inline-reply"') > 1)
        order("clic default")
        expect(until(lambda: x(big) != ""), "clic sur la notification : la fenêtre s'ouvre")
        time.sleep(1.5)
        x("import -window root /out/b1.png")
        order("menu")
        expect(until(lambda: "Ctrl+Alt+B)" in told()), "menu de l'icône")
        order("menu Quit")
        order("menu Quitter")
        expect(until(lambda: x("pgrep -x BlinkerCode") == ""), "Quitter arrête tout")

    def bare():
        """Fermer arrête, et rien ne reste caché sans moyen de revenir."""
        big = "xdotool search --onlyvisible --name '^BlinkerCode$'"
        run = lambda more="": subprocess.run(["docker", "exec", "-d", name, "sh", "-c", f"exec dbus-run-session {APP} {more} >/out/fenetre2.log 2>&1"], check=True)
        x("pkill -x BlinkerCode; sleep 1")
        run("--hidden")
        time.sleep(4)
        expect(x(big) == "" and x("pgrep -x BlinkerCode") != "", "démarrage discret : cachée d'abord")
        expect(until(lambda: x(big) != "", 100), "puis montrée, faute d'icône")
        time.sleep(1)
        x(f"xdotool windowactivate --sync $({big} | tail -1); xdotool key alt+F4")
        expect(until(lambda: x("pgrep -x BlinkerCode") == ""), "fermer arrête l'application")

    def detach():
        def geo(w):
            return [int(v) for v in x(f"xdotool getwindowgeometry --shell {w} | grep -E '^(X|Y|WIDTH|HEIGHT)=' | cut -d= -f2").split()]

        def click(w, right, y):
            left, top, wide, _h = geo(w)
            x(f"xdotool mousemove {left + wide - right} {top + y} click 1")

        def seen(name, there=True, tries=40):
            for _ in range(tries):
                w = x(f"xdotool search --onlyvisible --name '{name}' | tail -1")
                if bool(w) == there:
                    break
                time.sleep(0.25)
            return w
        talk = "Bonjour de la fenetre .*BlinkerCode"
        click(win, *OUT)
        w = seen(talk)
        time.sleep(1.5)
        x("import -window root /out/d1.png")
        expect(w not in ("", win) and seen("^BlinkerCode$") == win, "détachée : deux fenêtres à l'écran, la nouvelle porte le nom de la conversation")
        x(f"xdotool windowactivate --sync {w}; xdotool windowmove {w} 600 60; sleep 0.5")
        left, top, wide, high = geo(w)
        x(f"xdotool mousemove {left + wide // 2} {top + high - 85} click 1; xdotool type --delay 15 'Ecrit a cote'; sleep 0.3; xdotool key Return")
        for _ in range(60):
            if "Reçu : Ecrit a cote" in "".join(f.read_text() for f in logs.rglob("*.jsonl")):
                break
            time.sleep(0.25)
        else:
            expect(False, "message écrit dans la fenêtre détachée")
        was = geo(w)
        x(f"xdotool mousemove {was[0] + 260} {was[1] + 8} mousedown 1; for i in 1 2 3 4 5 6 7 8; do xdotool mousemove_relative -- -8 6; sleep 0.05; done; xdotool mouseup 1; sleep 0.5; import -window root /out/d2.png")
        placed = geo(w)
        expect(placed[:2] != was[:2] and placed[2:] == was[2:], f"déplacée par son en-tête {was} {placed}")
        # La grande fenêtre se ferme : la conversation reste
        x(f"xdotool windowactivate --sync {win}")
        click(win, 23, 16)
        expect(seen("^BlinkerCode$", False) == "" and seen(talk) == w, "grande fenêtre fermée : la conversation reste à l'écran")
        click(w, 23, 16)
        expect(seen(talk, False) == "" and x("pgrep -x BlinkerCode") != "", "sa croix la ferme, l'application continue")
        env = "export $(tr '\\0' '\\n' < /proc/$(pgrep -x BlinkerCode | head -1)/environ | grep DBUS_SESSION)"
        x(f"{env}; timeout 10 /work/target/debug/BlinkerCode >/dev/null 2>&1")
        big = seen("^BlinkerCode$")
        time.sleep(1.5)
        x("import -window root /out/d3.png")
        click(big, *OUT)
        w = seen(talk)
        time.sleep(1.5)
        x("import -window root /out/d4.png")
        now = geo(w) if w else []
        expect(bool(w) and abs(now[0] - placed[0]) < 12 and abs(now[1] - placed[1]) < 40, f"rouverte là où on l'avait mise {placed} {now}")
    try:
        for _ in range(40):
            if x("xdotool search --onlyvisible --name '^BlinkerCode$'"):
                break
            time.sleep(0.5)
        else:
            sys.exit("la fenêtre ne s'ouvre pas : " + (out / "fenetre.log").read_text()[-1500:])
        if BARE:
            bare()
            sys.exit(bool(bad))
        time.sleep(2)
        x("import -window root /out/f1.png")
        win = x("xdotool search --onlyvisible --name '^BlinkerCode$' | tail -1")
        x(f"xdotool windowactivate --sync {win}; xdotool type --delay 8 '{s.link()}'; sleep 1; import -window root /out/f2.png; xdotool key Return")
        for _ in range(40):
            if s.devices():
                break
            time.sleep(0.25)
        expect(bool(s.devices()), "lien collé, demande reçue par BlinkerCode")
        time.sleep(1)
        x("import -window root /out/f3.png")
        s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
        time.sleep(4)
        x("import -window root /out/f4.png")
        expect(s.devices()[0]["status"] == "active" and s.devices()[0]["seen"] > 0, "validée, session ouverte")
        # Première demande au clavier : la zone de saisie a déjà le curseur
        x("xdotool type --delay 15 'Bonjour de la fenetre'; sleep 0.3; xdotool key Return")
        logs = s.tmp / "home/.claude/projects"
        for _ in range(60):
            said = "".join(f.read_text() for f in logs.rglob("*.jsonl"))
            if "Reçu : Bonjour de la fenetre" in said:
                break
            time.sleep(0.25)
        expect(said.count('"content":"Bonjour de la fenetre"') == 1 and "Reçu : Bonjour de la fenetre" in said, "message tapé dans la fenêtre, reçu une fois par l'IA")
        time.sleep(3)
        x("import -window root /out/f4b.png")
        if DETACH or LINUX:
            detach() if DETACH else desktop()
            sys.exit(bool(bad))
        # Aperçu d'un site dans le panneau : l'autre protocole de la fenêtre, sous sa propre adresse
        s.rights("files", "preview")
        port, folder = free_port(), s.tmp / "projets/atlas"
        (folder / "index.html").write_text("""<!doctype html><title>Site</title><h1>Bonjour</h1><script>
let store = 'non', up = 'non'; try { localStorage.a = 1; store = localStorage.a; } catch (e) {} try { up = parent.document.title; } catch (e) {}
fetch('/vu-' + store + '-' + up);</script>""")
        with open(s.tmp / "site.log", "w") as log:
            site = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=folder, stdout=log, stderr=log)
        wait_port(port)
        left, top, wide, _h = map(int, x(f"xdotool getwindowgeometry --shell {win} | grep -E '^(X|Y|WIDTH|HEIGHT)=' | cut -d= -f2").split())
        x("xdotool key ctrl+j; sleep 1.5; import -window root /out/f4c.png")
        x(f"xdotool mousemove {left + wide - GLOBE[0]} {top + GLOBE[1]} click 1; sleep 4; import -window root /out/f4d.png")
        seen = (s.tmp / "site.log").read_text()
        site.terminate()
        site.wait()
        expect("/vu-1-non" in seen, "aperçu dans la fenêtre : affiché, mémoire à lui, sans accès à l'application")
        # Boutons dessinés par l'interface, déplacement à la souris
        def geo():
            return x(f"xdotool getwindowgeometry --shell {win} | grep -E '^(X|Y|WIDTH|HEIGHT)=' | cut -d= -f2").split()

        def at(right, y=16):
            left, top, wide, _h = map(int, geo())
            return f"xdotool mousemove {left + wide - right} {top + y}"
        first = geo()
        x(at(69) + " click 1")
        time.sleep(1)
        grown = geo()
        x("import -window root /out/f5.png; " + at(69) + " click 1")
        time.sleep(1)
        expect(int(grown[2]) == 1400 and geo()[2:] == first[2:], f"agrandir puis restaurer {first} {grown} {geo()}")
        was = geo()
        x(at(500) + " mousedown 1; for i in 1 2 3 4 5 6 7 8; do xdotool mousemove_relative -- -8 6; sleep 0.05; done; xdotool mouseup 1")
        time.sleep(0.5)
        expect(geo()[:2] != was[:2] and geo()[2:] == was[2:], f"déplacée à la souris {was} {geo()}")
        # Un second lancement se termine tout seul et ramène la première fenêtre
        x(at(115) + " click 1")
        time.sleep(0.8)
        hidden = x("xdotool search --onlyvisible --name '^BlinkerCode$'") == ""
        env = "export $(tr '\\0' '\\n' < /proc/$(pgrep -x BlinkerCode | head -1)/environ | grep DBUS_SESSION)"
        code = x(f"{env}; timeout 10 /work/target/debug/BlinkerCode >/dev/null 2>&1; echo $?")
        time.sleep(1)
        expect(hidden and code == "0" and x("xdotool search --onlyvisible --name '^BlinkerCode$'") != "", f"une seule instance, fenêtre ramenée devant (code {code}, réduite {hidden})")
        # Fermer : l'application reste, le raccourci clavier ouvre la petite fenêtre
        small, pid = "xdotool search --onlyvisible --name 'nouvelle demande|new request'", x("pgrep -x BlinkerCode")
        big = "xdotool search --onlyvisible --name '^BlinkerCode$'"
        x(at(23) + " click 1")
        time.sleep(1)
        expect(x(big) == "" and x("pgrep -x BlinkerCode") == pid != "", "fermer : fenêtre cachée, application toujours là")
        expect("still running" in told() or "reste ouvert" in told(), "la première fois, elle le dit")
        x("xdotool key ctrl+alt+b; sleep 5; import -window root /out/f6.png")
        expect(x(small) != "", "Ctrl Alt B : petite fenêtre")
        x("xdotool type --delay 15 'Depuis le raccourci'; sleep 0.3; xdotool key Return")
        for _ in range(60):
            said = "".join(f.read_text() for f in logs.rglob("*.jsonl"))
            if "Depuis le raccourci" in said:
                break
            time.sleep(0.25)
        time.sleep(0.5)
        left_ = x(small)
        x("import -window root /out/f6b.png")
        expect("Depuis le raccourci" in said and left_ == "", f"demande envoyée {'Depuis le raccourci' in said}, petite fenêtre partie {left_ == ''}")
        time.sleep(2)
        x("xdotool key ctrl+alt+b; sleep 1.5")
        again = x(small)
        x("xdotool key Escape; sleep 0.8")
        expect(again != "" and x(small) == "", "rouverte puis fermée par Échap")
        # Une question arrive, fenêtre cachée : notification et point sur l'icône
        s.web.call("POST", "/api/projects/atlas/chat/send", {"text": "lance la commande", "files": [], "key": "k9"})
        for _ in range(60):
            text = told()
            if ("attend ta r" in text or "waiting for your answer" in text) and "compteur Some(I64(1))" in text:
                break
            time.sleep(0.25)
        else:
            text = ""
        expect(text != "", "question annoncée, icône marquée")
        # Relancée par Windows à l'ouverture de la session : rien à l'écran, tout de même joignable
        x(f"kill {pid}; sleep 1")
        subprocess.run(["docker", "exec", "-d", name, "sh", "-c", f"exec dbus-run-session sh -c '{DESK} /tmp/rien >/dev/null 2>&1 & exec {APP} --hidden' >/out/fenetre2.log 2>&1"], check=True)
        time.sleep(6)
        expect(x("pgrep -x BlinkerCode") != "" and x(big) == "", "démarrage discret : aucune fenêtre")
        x("xdotool key ctrl+alt+b; sleep 5; import -window root /out/f7.png")
        expect(x(small) != "", "et le raccourci répond")
    finally:
        subprocess.run(["docker", "stop", "-t", "2", name], stdout=subprocess.DEVNULL)
print((out / "fenetre.log").read_text()[-1500:])
sys.exit(bool(bad))
