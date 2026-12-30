"""BlinkerCode et sa passerelle, isolés dans un dossier jetable, avec un faux agent : de quoi essayer le client sans toucher au vrai serveur."""
import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DESKTOP = Path(__file__).resolve().parent.parent
REPO = DESKTOP.parent
sys.path[:0] = [str(REPO / "tests"), str(REPO)]
sys.dont_write_bytecode = True
from mobile import FAKE  # noqa: E402
from smoke import PASSWORD, Client, free_port  # noqa: E402


# Agent qui répond comme Claude (tools/faux_claude.py) : questions, formulaires, plans
TALKS = f"#!/bin/sh\nexec {sys.executable} -B {DESKTOP / 'tools/faux_claude.py'} \"$@\"\n"

ALL = ("files", "preview", "edit", "deploy", "terminal", "settings")


def wait_port(port, tries=100):
    for _i in range(tries):
        with contextlib.suppress(OSError):
            socket.create_connection(("127.0.0.1", port), 1).close()
            return
        time.sleep(0.1)
    raise RuntimeError(f"rien sur le port {port}")


class Isolated:
    def __init__(self, tmp, lang="fr", fake=FAKE, stored=False):
        self.tmp, self.port, self.gport = tmp, free_port(), free_port()
        self.dport = self.port  # un seul port : la page web, et l'entrée chiffrée des applications
        for d in ("projets", "bin", "home"):
            (tmp / d).mkdir()
        (tmp / "home/.zshrc").touch()  # sans lui, zsh pose ses questions de première fois
        f = tmp / "bin" / "claude"
        f.write_text(fake)
        f.chmod(0o755)
        self.T = ["tmux", "-S", str(tmp / "tmux.sock")]
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("BLINKERCODE_", "HELMSHELL_", "CLAUDE", "TMUX"))}
        self.env.update(HOME=str(tmp / "home"), BLINKERCODE_DATA=str(tmp / "data"), PROJECTS_ROOT=str(tmp / "projets"), BLINKERCODE_PASSWORD=PASSWORD,
                        BLINKERCODE_PORT=str(self.port), BLINKERCODE_HOST="127.0.0.1", BLINKERCODE_TMUX_SOCKET=str(tmp / "tmux.sock"),
                        BLINKERCODE_ALLOWED_NETWORKS="", BLINKERCODE_UPDATE_CHECK="0", CLAUDE_BIN=str(f), CODEX_BIN=str(f), BLINKERCODE_LANGUAGE=lang,
                        GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@t", PYTHONDONTWRITEBYTECODE="1")
        if stored:  # mot de passe gardé par BlinkerCode, donc modifiable, au lieu de la variable
            (tmp / "data").mkdir()
            subprocess.run([sys.executable, "-c", f"from blinkercode import config; config.update(password_hash=config._hash({PASSWORD!r}))"], env=self.env, cwd=REPO, check=True)
            del self.env["BLINKERCODE_PASSWORD"]
        subprocess.run([*self.T, "new-session", "-d", "-s", "_garde"], check=True, env=self.env)
        self.srv = self.gw = None
        self.start_server()
        self.start_gateway()
        self.web, self.base = Client(f"http://127.0.0.1:{self.port}"), f"http://127.0.0.1:{self.gport}"
        self.web.call("POST", "/api/login", {"password": PASSWORD})
        self.web.call("PUT", "/api/devices", {"enabled": True, "url": self.base})

    def start_server(self):
        self.srv = subprocess.Popen([sys.executable, str(REPO / "server.py")], env=self.env, stdout=open(self.tmp / "srv.log", "a"), stderr=subprocess.STDOUT)
        wait_port(self.port)
        for _i in range(100):
            with socket.socket(socket.AF_UNIX) as u:
                if u.connect_ex(str(self.tmp / "data/mobile/api.sock")) == 0:
                    return
            time.sleep(0.1)
        raise RuntimeError("le socket mobile ne s'ouvre pas")

    def start_gateway(self):
        self.gw = subprocess.Popen([sys.executable, str(REPO / "gateway.py")], stdout=open(self.tmp / "gw.log", "a"), stderr=subprocess.STDOUT,
                                   env={"PATH": os.environ["PATH"], "BLINKERCODE_MOBILE_SOCKET": str(self.tmp / "data/mobile/api.sock"), "PYTHONDONTWRITEBYTECODE": "1",
                                        "BLINKERCODE_GATEWAY_HOST": "127.0.0.1", "BLINKERCODE_GATEWAY_PORT": str(self.gport)})
        wait_port(self.gport)

    def link(self):
        return self.web.call("POST", "/api/devices/pair", {})["link"]

    def admin(self, on=True):
        """Ouvre ou ferme l'administration depuis un PC."""
        self.web.call("PUT", "/api/desk", {"enabled": on, "hosts": ["127.0.0.1"], "password": PASSWORD})

    def desk_link(self, *rights):
        return self.web.call("POST", "/api/desk/pair", {"password": PASSWORD, "rights": list(rights or ALL)})["link"]

    def rights(self, *names):
        """Droits du seul appareil relié (files, preview)."""
        d = next(x for x in self.devices() if x["status"] == "active")
        self.web.call("PUT", f"/api/devices/{d['id']}/rights", {"rights": list(names)})

    def devices(self):
        return self.web.call("GET", "/api/devices")["devices"]

    def stop(self):
        for p in (self.srv, self.gw):
            if p and p.poll() is None:
                p.terminate()
                p.wait(10)
        subprocess.run([*self.T, "kill-server"], stderr=subprocess.DEVNULL)


@contextlib.contextmanager
def isolated(**kw):
    with tempfile.TemporaryDirectory(prefix="bc-bureau-", ignore_cleanup_errors=True) as tmp:
        s = Isolated(Path(tmp), **kw)
        try:
            yield s
        finally:
            s.stop()


@contextlib.contextmanager
def desktop(data, dist=None, port=None):
    """Le noyau servi à un navigateur (core/examples/dev.rs). À compiler avant : tools/dk cargo build --example dev"""
    port = port or free_port()
    p = subprocess.Popen([str(DESKTOP / "target/debug/examples/dev"), str(data), str(dist or DESKTOP / "dist"), str(port), str(free_port())], stdout=subprocess.DEVNULL)
    try:
        wait_port(port)
        yield f"http://127.0.0.1:{port}"
    finally:
        p.terminate()
        p.wait(10)
