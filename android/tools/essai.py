#!/usr/bin/env python3
"""La vraie application dans l'émulateur, face à un serveur jetable : import d'un skill, filtres, comparaison, domaines, renommage, archives communes.

    python3 tools/essai.py <n° de série de l'émulateur> <skills|pages|conversations|rename|models> [dossier des captures]
    python3 tools/essai.py <n° de série de l'émulateur> ancien <dossier des captures> <copie d'un serveur plus ancien>

L'application est à compiler avant (gradlew :app:assembleDebug). « ancien » : les archives restent sur le téléphone, puis rejoignent le serveur
dès qu'il est mis à jour."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ARGS = sys.argv[1:]
sys.argv[1:] = ARGS[:1]
import captures  # noqa: E402
from captures import REPO, adb, nodes, sh, tap  # noqa: E402

sys.path.insert(0, str(REPO / "tests"))
import isole  # noqa: E402
from ecrans import talk  # noqa: E402
from essai_projets import coolify  # noqa: E402
from skills_ia import TOP, git_server, model_server  # noqa: E402

PART = ARGS[1]
SHOTS = Path(ARGS[2]) if len(ARGS) > 2 else None
OLD = Path(ARGS[3]) if PART == "ancien" else None
bad = []


def expect(ok, what):
    print(("  ok   " if ok else "  ÉCHEC ") + what, flush=True)
    if not ok:
        bad.append(what)


def texts():
    return re.findall(r'(?:text|content-desc)="([^"]+)"', "".join(nodes()))


def see(what, tries=12):
    for _i in range(tries):
        if any(re.search(what, x) for x in texts()):
            return True
        time.sleep(0.5)
    return False


def shot(name):
    if SHOTS:
        time.sleep(0.6)
        SHOTS.mkdir(parents=True, exist_ok=True)
        (SHOTS / f"{name}.png").write_bytes(adb("exec-out", "screencap", "-p", raw=True))


def write(text, close=True):
    sh("input", "text", "'" + text.replace(" ", "%s") + "'")
    if close:
        sh("input", "keyevent", "111")  # le clavier ; fermerait aussi une petite fenêtre
    time.sleep(0.6)


def back():
    sh("input", "keyevent", "4")
    time.sleep(0.8)


def down():
    sh("input", "swipe", "540", "1900", "540", "700", "200")
    time.sleep(0.6)


def tab(name):
    """Onglet du bas : le tiroir, en haut, porte aussi le nom du premier."""
    for _i in range(15):
        found = [n for n in nodes() if f'"{name}"' in n and int(captures.center(n)[1]) > 1900]
        if found:
            sh("input", "tap", *captures.center(found[-1]))
            time.sleep(1)
            return
        time.sleep(0.6)
    raise SystemExit(f"onglet introuvable : {name} " + " | ".join(texts()))


def page(name):
    if "Back" in texts():
        tap('content-desc="Back"')
    else:
        tap('content-desc="Conversations"')  # le tiroir, en haut à gauche
        tap('text="Settings"|content-desc="Settings"')
    for _i in range(5):
        if any(f'text="{name}"' in n for n in nodes()):
            break
        down()
    tap(f'text="{name}"')


def hold(what):
    n = next(n for n in nodes() if re.search(what, n))
    x, y = captures.center(n)
    sh("input", "swipe", x, y, x, y, "900")
    time.sleep(0.8)


def launch(app, link=None):
    sh("am", "force-stop", app)
    sh("am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{link}'", app) if link else sh("monkey", "-p", app, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(3)


def kept(s):
    return sorted(x["id"][-1] for x in s.web.call("GET", "/api/personal").get("archived", []))


def main():
    new = isole.REPO
    if OLD:
        isole.REPO = OLD
    with isole.isolated(lang="en", fake=isole.TALKS) as s:
        root = s.tmp / "forge/outils"
        root.mkdir(parents=True)
        for n in ("relire", "publier", "resume"):
            (root / "skills" / n).mkdir(parents=True)
            (root / "skills" / n / "SKILL.md").write_text(TOP.format(name=n))
        (root / "skills/relire/check.sh").write_text("echo ok\n")
        for c in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "un"]):
            subprocess.run(["git", *c], cwd=root, env=s.env, check=True)
        s.web.call("POST", "/api/projects", {"name": "Atlas", "git": True})
        for i in range(5):
            talk(s.tmp / "home", s.tmp / "projets/atlas", f"00000000-0000-4000-8000-00000000000{i}", f"Question {i}", i, "Answer.")
        for name, agents in (("review", ["claude"]), ("release", [])):
            s.web.call("POST", "/api/skills", {"name": name, "description": f"When asked to {name}", "body": "Do it.", "all": True, "agents": agents})
        for t, when, on in (("Weekly report", {"type": "weekly", "time": "09:00", "days": [0, 1, 2, 3, 4]}, True), ("Night check", {"type": "daily", "time": "03:00"}, False)):
            s.web.call("POST", "/api/schedules", {"title": t, "kind": "prompt", "slug": "atlas", "text": "Sum up", "agent": "claude", "mode": "plan", "when": when, "tz": "UTC", "enabled": on, "trust": True})
        adb("reverse", f"tcp:{s.gport}", f"tcp:{s.gport}")
        for k in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
            sh("settings", "put", "global", k, "0")
        sh("wm", "size", "1080x2340")
        sh("wm", "density", "440")
        adb("install", "-r", str(next((REPO / "android/app/build/outputs/apk/debug").glob("*.apk"))))
        app = re.search(r"package:(\S*blinkercode\S*)", sh("pm", "list", "packages"))[1]
        APP.append(app)
        sh("pm", "clear", app)
        sh("logcat", "-b", "crash", "-c")
        sh("pm", "grant", app, "android.permission.POST_NOTIFICATIONS")
        launch(app, s.link())
        tap('text="Request access"', 25)
        for _i in range(40):
            if s.devices():
                break
            time.sleep(0.5)
        s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
        see("^Notify me$", 40)  # l'écran de liaison a aussi son « Cancel »
        tap('text="Cancel"')

        if OLD:
            tab("Conversations")
            tap('text="History"')
            see("^Question 1$")
            hold('text="Question 1"')
            tap('text="Archive"')
            time.sleep(1.5)
            expect("Question 1" not in texts() and "archived" not in s.web.call("GET", "/api/personal"), "serveur ancien : archivée sur le téléphone seulement")
            launch(app)
            tab("Conversations")
            tap('text="Archived"')
            expect(see("^Question 1$"), "et toujours là après avoir relancé l'application")
            s.srv.terminate()
            s.srv.wait(10)
            isole.REPO = new
            s.start_server()
            launch(app)
            for _i in range(20):
                if kept(s):
                    break
                time.sleep(0.5)
            expect(kept(s) == ["1"], f"serveur mis à jour : elle rejoint les archives communes {kept(s)}")
            return

        PARTS[PART](s)
        crash = sh("logcat", "-d", "-b", "crash")
        expect("blinkercode" not in crash, f"aucun plantage {crash[-600:] if 'blinkercode' in crash else ''}")


def skills(s):
    page("Skills")
    expect(see("^review$") and see("^Claude Code$|^Claude$"), "skills listés, avec le logo de l'IA")
    shot("skills")
    tap('content-desc="Codex"')
    expect(see("^release$") and "review" not in texts(), "filtre par IA")
    tap('text="All"')
    tap('content-desc="Import from a repository"')
    tap('class="android.widget.EditText"')
    write(f"{git_server(s.tmp / 'forge')}/outils")
    shot("import-adresse")
    tap('text="See the skills"')
    expect(see("^relire$", 30) and see("^publier$"), "contenu du dépôt")
    shot("import-liste")
    tap('text="relire"')
    expect(see("check.sh") and see("Consignes relire"), "un skill se lit avant l'import")
    shot("import-lecture")
    back()
    tap('content-desc="relire"')
    for _i in range(3):
        down()
    tap('content-desc="Claude"')
    tap('content-desc="Antigravity"')
    shot("import-portee")
    tap('text="All projects"')
    down()
    tap('text="Import"')
    time.sleep(2.5)
    got = next((x for x in s.web.call("GET", "/api/skills") if x["name"] == "relire"), {})
    expect(got.get("agents") == ["codex"] and got.get("all") and got.get("files") == ["check.sh"], f"importé, pour Codex seulement {got.get('agents')}")
    tap('text="relire"')
    for _i in range(4):
        down()
    expect(see("Imported from"), "d'où il vient")
    shot("skill-importe")
    tap('text="Update from the repository"')
    expect(see("^To update$", 30), "mise à jour depuis le dépôt")
    back()
    back()


def pages(s):
    page("Scheduled tasks")
    expect(see("Monday to Friday"), "du lundi au vendredi")
    shot("taches")
    tap('text="Paused"')
    time.sleep(0.6)
    expect("Night check" in texts() and "Weekly report" not in texts(), "filtre des tâches")

    # Comparaisons
    page("Comparisons")
    tap('text="Compare several AIs"')
    expect(see("^Atlas$") and "No project" not in texts(), "le projet d'abord")
    tap('text="Atlas"')
    expect(see("Each AI works"), "demande à comparer")
    shot("comparer")
    back()

    # Déploiements
    url, _calls = coolify()
    s.web.call("PUT", "/api/settings", {"deploy_provider": "coolify", "coolify_url": url, "coolify_token": "1|essai"})
    page("Deployments")
    shot("deploiements")
    row = next(x for x in s.web.call("GET", "/api/deploy/apps") if x.get("fqdn"))
    tap(f'text="{row["name"]}"')
    expect(see("^" + re.escape(row["fqdn"].split(",")[0].split("://")[1]) + "$"), "domaine affiché")
    shot("deploiement")
    back()


def conversations(s):
    tab("Conversations")
    tap('text="History"')
    see("^Question 1$")
    hold('text="Question 1"')
    tap('text="Archive"')
    time.sleep(1.5)
    expect(kept(s) == ["1"], f"archivée sur le téléphone : le serveur le sait {kept(s)}")
    s.web.call("PUT", "/api/personal", {"archive": {"slug": "atlas", "agent": "claude", "id": "00000000-0000-4000-8000-000000000003", "title": "Question 3"}})
    tab("Projects")
    tab("Conversations")
    tap('text="Archived"')
    expect(see("^Question 3$") and see("^Question 1$"), "archivée sur le web : rangée aussi sur le téléphone")
    shot("archives")
    hold('text="Question 3"')
    tap('text="Unarchive"')
    time.sleep(1.5)
    expect(kept(s) == ["1"], "sortie des archives depuis le téléphone")


def rename(s):
    """Conversation ouverte : la renommer depuis son menu, et la comparaison dans le « + »."""
    s.web.call("POST", "/api/projects/atlas/claude/repo/resume", {"id": "00000000-0000-4000-8000-000000000000"})
    tab("Conversations")
    time.sleep(2)
    tap('text="Question 0"|text="Atlas"')
    tap('content-desc="More"')
    shot("menu-conversation")
    tap('text="Rename"')
    sh("input", "keycombination", "113", "29")
    write("Nouveau nom", False)
    tap('text="Save"|text="Rename"')
    time.sleep(1.5)
    expect(s.web.call("GET", "/api/projects/atlas/chat").get("own_title") == "Nouveau nom", "conversation ouverte renommée")
    tap('content-desc="Options"')
    expect(see("^Compare several AIs$"), "comparaison proposée dans une conversation ouverte")
    shot("plus-conversation")


def models(s):
    """Modèles locaux : le logo de qui les a faits. Et les écrans en sombre."""
    s.web.call("PUT", "/api/settings", {"local_ai_url": model_server([])})
    launch(APP[0])
    tap('content-desc="Agent : Claude"')
    tap('text="Codex"')
    tap('content-desc="Options"')
    tap('text="Model and effort"|text="Model"')
    expect(see("qwen3-coder"), "modèles locaux proposés")
    shot("modeles")
    sh("cmd", "uimode", "night", "yes")
    time.sleep(2)
    shot("modeles-sombre")
    back()
    page("Skills")
    shot("skills-sombre")
    tap('content-desc="Codex"')
    shot("skills-filtre-sombre")
    tap('text="release"')
    shot("skill-sombre")
    sh("cmd", "uimode", "night", "no")


APP = []
PARTS = {"models": models, "rename": rename, "skills": skills, "pages": pages, "conversations": conversations}

if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as e:  # noqa: BLE001
        shot("arret")
        expect(False, f"arrêté : {type(e).__name__} {e}")
    print("\nTout est OK" if not bad else f"\n{len(bad)} échec(s)")
    sys.exit(bool(bad))
