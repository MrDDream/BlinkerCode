#!/usr/bin/env python3
"""Installation faite quand le projet s'appelait Helmshell : après la mise à jour, rien n'est perdu.

    python3 tests/legacy.py
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory(prefix="bc-ancien-", ignore_cleanup_errors=True)
H = Path(TMP.name)
OLD, P = H / ".config" / "helmshell", H / "projets" / "Atlas"
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("HELMSHELL_", "BLINKERCODE_"))}
ENV.update(HOME=str(H), GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@t")
fails = []


def check(name, fn):
    try:
        fn()
        print("ok   ", name, flush=True)
    except Exception as e:  # noqa: BLE001
        fails.append(name)
        print("ÉCHEC", name, ":", type(e).__name__, str(e)[:400], flush=True)


def git(*a):
    return subprocess.run(["git", "-C", str(P), *a], env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def py(code, **env):
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=dict(ENV, **env), capture_output=True, text=True, timeout=40)
    assert r.returncode == 0, r.stderr[-600:]
    return r.stdout.strip()


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
OLD.mkdir(parents=True)
P.mkdir(parents=True)
(P / "a.txt").write_text("un\n")
git("init", "-q")
git("add", "-A")
git("commit", "-qm", "un")
SECRET = "ab" * 32
(OLD / "config.json").write_text(json.dumps({"secret": SECRET, "language": "fr", "projects_root": str(H / "projets"), "password_hash": "x"}))
SOCK = str(OLD / "tmux.sock")
T = ["tmux", "-S", SOCK]
subprocess.run([*T, "new-session", "-d", "-s", "_garde"], env=ENV, check=True)
subprocess.run([*T, "new-session", "-d", "-s", "helmshell-Atlas", "-c", str(P)], env=ENV, check=True)
subprocess.run([*T, "new-session", "-d", "-s", "claude-essai", "-e", "HELMSHELL_MODE=plan"], env=ENV, check=True)
SRV = dict(ENV, HELMSHELL_PORT=str(PORT), HELMSHELL_HOST="127.0.0.1", HELMSHELL_TMUX_SOCKET=SOCK, HELMSHELL_ALLOWED_NETWORKS="", HELMSHELL_UPDATE_CHECK="0")
srv = subprocess.Popen([sys.executable, str(ROOT / "server.py")], env=SRV, stdout=open(H / "srv.log", "w"), stderr=subprocess.STDOUT)


def call(method, path, body=None, header="X-Helmshell"):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Cookie": f"helmshell={TOKEN}", header: "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read()), r.headers.get_all("Set-Cookie") or []


try:
    for _i in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            break
        except OSError:
            time.sleep(0.1)

    TOKEN = py("from blinkercode.web.auth import make_token; print(make_token())")

    def data():
        assert py("from blinkercode import config, legacy; print(config.DATA_DIR, legacy.installed_name())") == f"{OLD} helmshell"
        assert not (H / ".config" / "blinkercode").exists()
        for mod, var in (("statusline", "DATA"), ("agy_statusline", "DATA"), ("form_hook", "DIR")):
            assert py(f"from blinkercode import {mod} as m; print(m.{var})").startswith(str(OLD) + "/"), mod
        new = H / "neuf"
        new.mkdir()
        assert py("from blinkercode import config; print(config.DATA_DIR)", HOME=str(new)) == str(new / ".config" / "blinkercode")
    check("dossier de données : l'ancien est gardé, une installation neuve prend le nouveau", data)

    def env():
        out = py("import blinkercode, os; from blinkercode.util import child_env; print(os.environ['BLINKERCODE_PORT'], os.environ['BLINKERCODE_HOST'], "
                 "any('PASSWORD' in k for k in child_env()))", HELMSHELL_PORT="1", HELMSHELL_HOST="a", BLINKERCODE_HOST="b", HELMSHELL_PASSWORD="s")
        assert out == "1 b False", out
    check("variables : anciennes lues, nouvelles prioritaires, mot de passe jamais transmis", env)

    def web():
        for header in ("X-Helmshell", "X-BlinkerCode"):
            call("PUT", "/api/settings", {"language": "fr"}, header)
        try:
            call("PUT", "/api/settings", {"language": "fr"}, "X-Autre")
            raise AssertionError("sans en-tête : accepté")
        except urllib.error.HTTPError as e:
            assert e.code == 403, e.code
        cookies = call("POST", "/api/logout", {})[1]
        assert {c.split("=")[0] for c in cookies if "Max-Age=0" in c} == {"blinkercode", "helmshell"}, cookies
    check("connexion ouverte et page ouverte avant la mise à jour ; déconnexion complète", web)

    def tmux():
        names = subprocess.run([*T, "list-sessions", "-F", "#{session_name}"], env=ENV, capture_output=True, text=True).stdout.split()
        assert "blinkercode-Atlas" in names and "helmshell-Atlas" not in names, names
        assert py("from blinkercode import claude; print(claude._session_env('claude-essai', 'BLINKERCODE_MODE'))", HELMSHELL_TMUX_SOCKET=SOCK) == "plan"
    check("terminaux ouverts : renommés, réglages des sessions lus", tmux)

    def files():
        aid, d = "0123456789abcdef", P / ".helmshell" / "fichiers"
        d.mkdir(parents=True)
        (d / f"{aid}-note.txt").write_text("abc")
        (OLD / "fichiers").mkdir(exist_ok=True)
        (OLD / "fichiers" / f"{aid}.json").write_text(json.dumps({"id": aid, "slug": "Atlas", "branch": None, "name": "note.txt", "size": 3,
                                                                "type": "text/plain", "t": time.time(), "done": True}))
        out = py(f"from blinkercode import attachments as a; b=a.block('Atlas', ['{aid}']); print(a.content('{aid}')[1]); print(b.splitlines()[-1]); "
                 "print(a.split('Lis\\n\\n' + b)[1][0]['name']); print(a.create('Atlas', 'n.txt', 2)['id'])").splitlines()
        assert out[0] == str(d / f"{aid}-note.txt") and out[1] == f"- .helmshell/fichiers/{aid}-note.txt" and out[2] == "note.txt", out
        assert (P / ".blinkercode" / "fichiers" / f"{out[3]}-n.txt").exists() and git("status", "--porcelain") == ""
    check("fichiers joints : anciens lisibles, nouveaux dans .blinkercode, ignorés par Git", files)

    def points():
        tree, pid = git("rev-parse", "HEAD^{tree}"), "1700000000000"
        git("update-ref", f"refs/helmshell/points/{pid}", tree)
        out = json.loads(py("import json; from blinkercode import points as p; p._save('Atlas', [{'id': '%s', 'tree': '%s', 'branch': None, 'agent': 'claude', 'text': 'a', 'head': ''}]); "
                            "print(json.dumps(p.listing('Atlas')))" % (pid, tree)))
        assert [x["id"] for x in out["points"]] == [pid], out
        assert git("for-each-ref", "--format=%(refname) %(objectname)", "refs/helmshell", "refs/blinkercode") == f"refs/blinkercode/points/{pid} {tree}"
    check("points de retour : repris sous le nouveau nom", points)

    def backups():
        out = py("from blinkercode import backup as b, autobackup as a, mobile_app as m\n"
                 "x = b.seal({'parts': {}}, 'phrase de passe'); new = b.MAGIC\n"
                 "b.MAGIC = b.OLD_MAGIC; old = b.seal({'parts': {}}, 'phrase de passe'); b.MAGIC = new\n"
                 "print(x[:11], old[:9], b.unseal(x, 'phrase de passe') == b.unseal(old, 'phrase de passe'))\n"
                 "d = a._dir(); d.mkdir(parents=True, exist_ok=True)\n"
                 "for n in ('helmshell-2026-12-01-000000', 'blinkercode-2027-01-01-000000', 'helmshell-2026-12-20-000000'): (d / (n + '.sauvegarde')).write_bytes(b'')\n"
                 "print([f.name[-28:-18] for f in a._files()])\n"
                 "(b.config.DATA_DIR / 'app').mkdir()\n"
                 "for n in ('Helmshell-Android-v0.10.0-local.apk', 'BlinkerCode-Android-v0.11.0-local.apk'): (b.config.DATA_DIR / 'app' / n).write_bytes(b'x')\n"
                 "print(m.latest()[0]); (b.config.DATA_DIR / 'app' / 'BlinkerCode-Android-v0.11.0-local.apk').unlink(); print(m.latest()[0])").splitlines()
        assert out[0] == "b'BLINKERCODE' b'HELMSHELL' True" and out[1] == "['2027-01-01', '2026-12-20', '2026-12-01']", out
        assert out[2:] == ["0.11.0", "0.10.0"], out
    check("sauvegardes et application déjà rangées : anciennes et nouvelles, dans l'ordre", backups)

    def codes():
        # Empreinte des codes de secours et clés des téléphones : fixées, sinon les codes et appareils existants ne vaudraient plus rien
        assert py("import inspect; from blinkercode import totp, devices; s = inspect.getsource(totp) + inspect.getsource(devices); "
                  "print(all(x in s for x in ('helmshell-secours:', 'helmshell-pair', 'helmshell-key', 'helmshell-code', 'helmshell-session')))") == "True"
    check("codes de secours et téléphones associés : mêmes empreintes", codes)

    def log():
        assert "Traceback" not in (H / "srv.log").read_text(), (H / "srv.log").read_text()[-600:]
    check("aucune erreur interne", log)
finally:
    srv.terminate()
    srv.wait(10)
    subprocess.run([*T, "kill-server"], env=ENV, capture_output=True)
print("\nTout est OK" if not fails else f"\n{len(fails)} échec(s)")
sys.exit(bool(fails))
