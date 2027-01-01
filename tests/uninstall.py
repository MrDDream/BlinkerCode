#!/usr/bin/env python3
"""Test de la désinstallation : deux confirmations, ce qui part, ce qui reste. Tout se passe dans un dossier jetable.

    python3 tests/uninstall.py        (demande git ; systemctl, tmux et sudo sont remplacés par des faux)"""
import json
import os
import pty
import re
import select
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKE = """#!/bin/sh
echo "$(basename "$0") $*" >> "$JOURNAL"
case "$(basename "$0") $*" in
  "tmux list-sessions"*) printf 'claude-demo\\nperso\\nblinkercode-serveur\\n_connexion-codex\\n' ;;
  "sudo -n true") exit "${SUDO_NON:-0}" ;;
  "sudo -v"*) exit 1 ;;
esac
"""


def git(d, *args):
    subprocess.run(["git", "-C", str(d), "-c", "user.name=x", "-c", "user.email=x@example.invalid", *args], check=True, capture_output=True)


class Home:
    def __init__(self, tmp, origin):
        self.home, self.journal = tmp / "home", tmp / "journal"
        self.app, self.conf = self.home / "blinkercode", self.home / ".config/blinkercode"
        units, bins, fake = self.home / ".config/systemd/user", self.home / ".local/bin", tmp / "faux"
        for d in (units, bins, fake, self.conf / "sauvegardes", self.home / "projects/demo"):
            d.mkdir(parents=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(self.app)], check=True)
        for n in ("systemctl", "tmux", "sudo", "loginctl", "docker"):
            (fake / n).write_text(FAKE)
            (fake / n).chmod(0o755)
        (self.conf / "config.json").write_text(json.dumps({"language": "en", "mobile_gateway": {"kind": "coolify", "id": "x"}}))
        (self.conf / "blinkercode.env").write_text("BLINKERCODE_PORT=8790\n")
        (self.conf / "sauvegardes/blinkercode-2026.sauvegarde").write_text("x")
        for n in ("blinkercode", "blinkercode-gateway"):
            (units / f"{n}.service").write_text(f"[Service]\nWorkingDirectory={self.app}\n")
        (units / "autre.service").write_text("")
        (bins / "blinkercode").symlink_to(self.app / "bin/blinkercode")
        (self.home / "projects/demo/a.txt").write_text("garde")
        self.units, self.bins = units, bins
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("BLINKERCODE", "HELMSHELL", "TMUX", "SSH_"))}
        self.env.update(HOME=str(self.home), PATH=f"{fake}:{os.environ['PATH']}", JOURNAL=str(self.journal), TERM="dumb", TMPDIR=str(tmp))
        self.journal.touch()

    def talk(self, answers, *args, **env):
        """La vraie commande dans un vrai terminal. `answers` : (texte attendu, réponse), dans l'ordre."""
        pid, fd = pty.fork()
        if not pid:
            os.chdir(self.app if self.app.exists() else "/")
            os.execve(str(self.bins / "blinkercode"), ["blinkercode", "uninstall", *args], {**self.env, **env})
        text, at, todo, end = "", 0, list(answers), time.time() + 40
        while time.time() < end:
            if not select.select([fd], [], [], 0.5)[0]:
                continue
            try:
                part = os.read(fd, 4096).decode(errors="replace")
            except OSError:
                break
            if not part:
                break
            text += part
            if todo and todo[0][0] in text[at:]:
                os.write(fd, todo.pop(0)[1].encode() + b"\n")
                at = len(text)
        else:
            os.kill(pid, 9)
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        assert not todo, (todo, text)
        return code, re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", text).replace("\r", "")

    def intact(self):
        return self.app.exists() and self.conf.exists() and (self.units / "blinkercode.service").exists() and "disable" not in self.journal.read_text()

    def kept(self):
        return (self.home / "projects/demo/a.txt").read_text() == "garde" and (self.units / "autre.service").exists()


def main():
    with tempfile.TemporaryDirectory(prefix="blinkercode-test-") as t:
        base = Path(t)
        origin = base / "origine"
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
        for f in files:
            if f and (ROOT / f).is_file() and not f.startswith(("android/", "site/", "desktop/")):
                (origin / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / f, origin / f)
        git(base, "init", "-q", "-b", "main", str(origin))
        git(origin, "add", "-A")
        git(origin, "commit", "-q", "-m", "x")

        one, two = "1 of 2. Uninstall BlinkerCode?", "2 of 2. Type 'uninstall' to confirm"

        h = Home(base / "a", origin)
        for answers in ([("Your choice", "1"), (one, "")], [("Your choice", "1"), (one, "n")], [("Your choice", "1"), (one, "y"), (two, "")],
                        [("Your choice", "1"), (one, "y"), (two, "yes")]):
            code, text = h.talk(answers)
            assert code == 0 and "Nothing was changed" in text and h.intact(), text
        r = subprocess.run(["bash", str(h.app / "install.sh"), "--uninstall", "--yes"], env=h.env, capture_output=True, text=True)
        assert r.returncode and h.intact(), "--yes ne doit jamais passer outre les confirmations"
        code, text = h.talk([("Your choice", "1")], "--dry-run")
        assert code == 0 and h.intact() and "[dry-run] rm -rf" in text, text
        print("OK  rien ne change sans les deux confirmations, ni avec --yes ou --dry-run")

        code, text = h.talk([("Your choice", "1"), (one, "y"), (two, "uninstall")])
        assert code == 0 and "BlinkerCode is uninstalled" in text, text
        assert re.search(r"will be deleted:.*the program: .*password, paired PCs.*the automatic backups.*\(1\).*This stays:.*your projects.*Claude Code.*"
                         r"mobile gateway in Coolify", text, re.S), text
        assert not h.app.exists() and not h.conf.exists() and not os.path.lexists(h.bins / "blinkercode") and h.kept(), text
        assert [f.name for f in h.units.iterdir()] == ["autre.service"]
        log = h.journal.read_text()
        assert "disable --now blinkercode\n" in log and "disable --now blinkercode-gateway" in log
        assert all(f"kill-session -t ={n}\n" in log for n in ("claude-demo", "blinkercode-serveur", "_connexion-codex")) and "=perso" not in log, log
        print("OK  tout supprimer : programme, services, réglages et sessions ; projets et autres sessions gardés")

        h = Home(base / "b", origin)
        code, text = h.talk([("Your choice", "2"), (one, "y"), (two, "uninstall")])
        assert code == 0 and not h.app.exists() and (h.conf / "config.json").exists() and h.kept() and "password, paired" not in text, text
        print("OK  garder les réglages")

        h = Home(base / "c", origin)
        shutil.rmtree(h.conf / "sauvegardes")  # installation récente : aucune sauvegarde encore
        (h.app / "server.py").write_text("# à moi\n")
        code, text = h.talk([("Your choice", "1"), (one, "y"), (two, "uninstall")], BLINKERCODE_ROOT="1")
        assert code == 77 and "changes of yours" in text and (h.app / "server.py").exists() and not h.conf.exists(), (code, text)
        assert "sudo" not in h.journal.read_text(), "lancé par root, l'utilisateur ne demande rien à sudo"
        print("OK  code modifié : son dossier est gardé ; root prend la suite")
    print("\nTout est bon")


if __name__ == "__main__":
    main()
