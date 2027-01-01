#!/usr/bin/env python3
"""Installations depuis l'interface, connexion des IA et programme d'administration, avec de faux installateurs.
Rien n'est installé ni téléchargé, et rien ne tourne en root.

    python3 tests/setup.py        (demande tmux)"""
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = tempfile.TemporaryDirectory()
BASE = Path(TMP.name)
(BASE / "bin").mkdir()
os.environ.update(HOME=TMP.name, BLINKERCODE_DATA=TMP.name + "/data", PROJECTS_ROOT=TMP.name + "/projets", BLINKERCODE_LANGUAGE="fr",
                  BLINKERCODE_PASSWORD="", BLINKERCODE_TMUX_SOCKET=TMP.name + "/t.sock", PATH=TMP.name + "/bin:/usr/bin:/bin", LANG="C.UTF-8")
for k in ("CLAUDE_BIN", "CODEX_BIN", "ANTIGRAVITY_BIN"):
    os.environ.pop(k, None)
SECRET = "Voiture-Bleue-7381"


def program(name, text, where=BASE / "bin"):
    where.mkdir(parents=True, exist_ok=True)
    (where / name).write_text("#!/bin/bash\n" + text)
    (where / name).chmod(0o755)


# curl : écrit un faux script officiel, qui installe une fausse IA
program("curl", f'''while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; case $1 in https://*) url=$1;; esac; shift; done
[ -f {BASE}/sans-reseau ] && exit 6
case $url in *claude*) n=claude;; *chatgpt*) n=codex;; *) n=agy;; esac
echo "$url" >> {BASE}/adresses
printf '#!/bin/bash\\n[ -f {BASE}/lent ] && sleep 3\\n[ -f {BASE}/casse ] && {{ echo "disque plein"; exit 3; }}\\n( : </dev/tty ) 2>/dev/null && sleep 60\\nmkdir -p ~/.local/bin; cp {BASE}/faux/%s ~/.local/bin/%s; echo installé\\n' $n $n > "$out"
''')
FAUX = BASE / "faux"
program("claude", f'''case "$1 $2" in
 "auth status") [ -f {BASE}/claude-on ] && echo '{{"loggedIn": true, "email": "alex@example.com"}}' || {{ echo '{{"loggedIn": false}}'; exit 1; }} ;;
 "auth login") echo "Opening browser to sign in…"; echo "If the browser did not open, visit: https://claude.ai/oauth/authorize?code=true&state=abc"; read -r -p "Paste code here if prompted > " c; echo "Finishing sign-in…"
   if [ "$c" = "bon-code#1234" ]; then touch {BASE}/claude-on; [ ! -f {BASE}/traine ] || sleep 60; else echo "Couldn't log in: Request failed with status code 400"; exit 1; fi ;;
 "auth logout") rm -f {BASE}/claude-on ;;
esac''', FAUX)
program("codex", f'''case "$1 $2" in
 "login status") [ -f {BASE}/codex-on ] && echo "Logged in using ChatGPT" || {{ echo "Not logged in"; exit 1; }} ;;
 "login --device-auth") printf 'Open this link\\n   https://auth.openai.com/codex/device\\n\\nEnter this one-time code\\n   ABCD-12345\\n'; while [ ! -f {BASE}/codex-on ]; do sleep 0.2; done ;;
 "logout ") rm -f {BASE}/codex-on ;;
esac''', FAUX)
program("agy", 'exit 1', FAUX)
# sudo : exécute, sans droits, et note la commande demandée
program("sudo", f'[ "$1" = -n ] && shift; echo "$*" >> {BASE}/sudo; exec "$@"')
ADMIN = BASE / "admin"
STATUS = '{"version": 1, "tools": "%s", "own": "%s", "link": false, "swarm": false, "memory": 4000, "disk": 40}'
program("admin", f'''case $1 in
 status) printf '%s\\n' '{STATUS % ("", "")}' ;;
 coolify) read -r e; read -r p; echo "@@step check"; [ -f {BASE}/port-pris ] && {{ echo "@@error ports 80 443"; exit 1; }}; echo "@@step install"; printf '%s|%s' "$e" "$p" > {BASE}/recu; echo "installé pour $e" ;;
 coolify-link) [ -f {BASE}/lien-rate ] && {{ echo "@@error coolify-link"; exit 1; }}; echo "7|abcdefABCDEF1234" ;;
 dokploy) echo "@@step install" ;;
 remove) touch {BASE}/retire ;;
esac''', BASE)

import server  # noqa: E402
from blinkercode import agent_login, agents, config, coolify, installer, mobile_routes  # noqa: E402
from blinkercode.util import ApiError  # noqa: E402

config.ensure_initialized()
installer.ADMIN = str(ADMIN)
subprocess.run(["tmux", "-f", "/dev/null", "-S", TMP.name + "/t.sock", "new-session", "-d", "-s", "_test"], check=True)
fails = []


def check(label, fn):
    try:
        fn()
        print("ok   ", label)
    except Exception as e:  # noqa: BLE001
        fails.append(label)
        print("ÉCHEC", label, "→", type(e).__name__, e)


def refused(fn, status=None):
    try:
        fn()
    except ApiError as e:
        assert status in (None, e.status), (e.status, str(e))
        return str(e)
    raise AssertionError("aurait dû être refusé")


def wait(fn, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        got = fn()
        if got:
            return got
        time.sleep(0.1)
    raise AssertionError("trop long : " + repr(installer.progress()))


def ended():
    p = installer.progress()
    return p if p and p["state"] != "running" else None


def first_run():
    assert config.get("setup") == "todo"  # installation neuve : l'assistant s'affiche
    script = "import os,sys;sys.path.insert(0,%r);from blinkercode import config;config.ensure_initialized();print(repr(config.get('setup')))" % str(ROOT)
    old = BASE / "ancienne"
    old.mkdir()
    (old / "config.json").write_text('{"secret": "x", "password_hash": "y", "language": "fr"}')
    out = subprocess.run([sys.executable, "-c", script], env=dict(os.environ, BLINKERCODE_DATA=str(old)), capture_output=True, text=True).stdout
    assert out.strip() == "''", out  # installation existante : jamais


def agent():
    assert not agents.get("claude").available()
    p = installer.start("claude")
    assert p["state"] == "running" and p["kind"] == "claude"
    p = wait(ended)
    assert p["state"] == "done" and p["step"] == "install" and "installé" in p["log"], p
    assert config.get("default_mode") == "auto"
    assert agents.get("claude").available() and "https://claude.ai/install.sh" in (BASE / "adresses").read_text()
    assert not (BASE / "sudo").exists() or "claude" not in (BASE / "sudo").read_text()  # jamais en administrateur
    installer.dismiss()
    assert installer.progress() is None


def busy_and_restart():
    (BASE / "lent").touch()
    installer.start("codex")
    refused(lambda: installer.start("antigravity"), 409)
    refused(installer.dismiss, 409)
    # BlinkerCode redémarre pendant l'installation : un autre processus la retrouve et la termine
    code = f"import sys,time;sys.path.insert(0,{str(ROOT)!r});from blinkercode import installer;installer.ADMIN={str(ADMIN)!r};p=installer.progress();assert p['state']=='running',p;installer.watch()\nwhile installer.running(): time.sleep(.1)\nprint(installer.progress()['state'])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert out.stdout.strip() == "done", out
    (BASE / "lent").unlink()
    assert wait(ended)["state"] == "done" and agents.get("codex").available()


def failures():
    (BASE / "casse").touch()
    installer.start("antigravity")
    p = wait(ended)
    assert (p["state"], p["error"]) == ("failed", "install") and "disque plein" in p["log"] and "@@" not in p["log"], p
    (BASE / "casse").unlink()
    (BASE / "sans-reseau").touch()
    installer.start("antigravity")
    assert wait(ended)["error"] == "download"
    (BASE / "sans-reseau").unlink()
    refused(lambda: installer.start("rm -rf /"), 404)
    installer.start("antigravity")
    subprocess.run(["tmux", "-S", TMP.name + "/t.sock", "kill-session", "-t", "=_installation"], check=False)
    assert wait(ended)["error"] in ("stopped", "")


def everywhere(text):
    return [str(p) for p in BASE.rglob("*") if p.is_file() and p.name != "recu" and text in p.read_bytes().decode(errors="replace")]


def coolify_ok():
    good = {"email": "alex@example.com", "password": SECRET}
    for bad in ({}, dict(good, email="a;b"), dict(good, email="a@b.c\nx"), dict(good, password="court"), dict(good, password="sansmajuscule1!"), dict(good, password=SECRET + "\nx")):
        refused(lambda bad=bad: installer.start("coolify", bad), 400)
    (BASE / "port-pris").touch()
    installer.start("coolify", good)
    p = wait(ended)
    assert (p["error"], p["detail"]) == ("ports", "80 443"), p
    (BASE / "port-pris").unlink()
    coolify.meta = lambda: {"projects": [], "servers": []}
    installer.start("coolify", good, "192.0.2.10")
    p = wait(ended)
    assert p["state"] == "done" and p["link"] == "done" and p["open"] == "http://192.0.2.10:8000", p
    assert (BASE / "recu").read_text() == "alex@example.com|" + SECRET
    assert config.get("coolify_token") == "7|abcdefABCDEF1234" and config.get("deploy_provider") == "coolify"
    assert everywhere(SECRET) == [], everywhere(SECRET)  # ni journal, ni script, ni réglages, ni ligne de commande
    assert not (config.DATA_DIR / "installations/tube").exists() and not installer._account


def link_failed():
    config.update(coolify_token="", coolify_url="http://ancienne", deploy_provider="")
    (BASE / "lien-rate").touch()
    installer.start("coolify", {"email": "alex@example.com", "password": SECRET})
    p = wait(ended)
    assert p["state"] == "done" and p["link"] == "failed" and not config.get("coolify_token"), p

    def no():
        raise ApiError("clé refusée", 502)
    coolify.meta = no
    refused(lambda: installer.use_key("coolify", "1|mauvaise-cle", "h"), 502)
    assert config.get("coolify_url") == "http://ancienne" and not config.get("coolify_token")  # réglages d'avant
    refused(lambda: installer.use_key("coolify", "a b", "h"), 400)
    coolify.meta = lambda: {}
    installer.use_key("coolify", "1|bonne-cle-1234", "h")
    assert installer.progress()["link"] == "done" and config.get("coolify_token") == "1|bonne-cle-1234"
    (BASE / "lien-rate").unlink()


def dokploy_ok():
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            seen.append((self.path, body, self.headers.get("Cookie")))
            out, code = {}, 200
            if self.path.endswith("sign-up/email") and len([1 for x in seen if x[0] == self.path]) > 1:
                code, out = 400, {"message": "Admin is already created"}
            elif self.path.endswith("organization.all"):
                out = [{"id": "org1"}]
            elif self.path.endswith("createApiKey"):
                out = {"key": "cle-dokploy-123456"}
            self.send_response(code)
            if "sign-" in self.path and code == 200:
                self.send_header("Set-Cookie", "session=abc; HttpOnly; Path=/")
            self.end_headers()
            self.wfile.write(json.dumps(out).encode())
        do_GET = do_POST = do

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    installer.local_url = lambda tool: f"http://127.0.0.1:{srv.server_port}"
    installer.dokploy.meta = lambda: {}
    installer.start("dokploy", {"email": "alex@example.com", "password": SECRET}, "h")
    p = wait(ended)
    assert p["link"] == "done" and config.get("dokploy_token") == "cle-dokploy-123456", p
    assert seen[-1][1]["metadata"] == {"organizationId": "org1"} and seen[-1][2] == "session=abc", seen
    installer._link({"host": "", "kind": "dokploy"}, "dokploy", {"email": "alex@example.com", "password": SECRET})  # compte déjà créé : connexion
    assert any(x[0].endswith("sign-in/email") for x in seen) and everywhere(SECRET) == []


def permission():
    assert installer.admin(force=True)["on"]
    program("admin", f"echo '{STATUS % ('dokploy', '')}'", BASE)
    assert "Dokploy" in refused(lambda: installer.start("coolify", {"email": "a@b.fr", "password": SECRET}), 409)
    program("admin", "exit 1", BASE)
    assert installer.admin(force=True) == {"on": False}
    refused(lambda: installer.start("codex-sandbox"), 409)
    name = installer.open_terminal("admin")
    text = wait(lambda: (lambda s: s if "setup" in s or "mot de passe" in s.lower() else "")((BASE / "sudo").read_text().splitlines()[-1]))
    assert name == "_reglage-admin" and re.fullmatch(r"bash \S+/installations/blinkercode-admin setup \S+", text), text


def screens():
    r = agent_login.read
    assert r("claude", "")["state"] == "starting"
    assert r("claude", "visit: https://claude.ai.evil.example/x\n")["url"] == ""  # seulement le site officiel de chaque IA
    assert r("claude", "visit: https://evil.example/?u=https://claude.ai/\nhttps://claude.ai/ok")["url"] == "https://claude.ai/ok"
    assert r("codex", "https://auth.openai.com/codex/device\n")["state"] == "starting"  # pas encore de code
    done = r("antigravity", "Error: token exchange failed: bad\n\n@@fin 1")
    assert (done["state"], done["error"]) == ("failed", "Error: token exchange failed: bad") and "cpu" not in done
    assert r("antigravity", "bash: line 1: 3435 Illegal instruction (core dumped)\n\n@@fin 132")["cpu"] is True


def old_processor():
    """Une IA que le processeur ne sait pas exécuter : dit clairement, et pas « à connecter »."""
    program("agy", "kill -ILL $$", FAUX)
    real, agent_login.CPUINFO = agent_login.CPUINFO, BASE / "cpuinfo"
    for text, want in (("flags\t\t: fpu sse4_2 aes hypervisor\n", (True, True)), ("flags\t\t: fpu sse4_2 pclmulqdq hypervisor\n", (False, True)),
                       ("flags\t\t: fpu sse2\n", (True, False)), ("Features\t: fp asimd\n", (False, False))):
        (BASE / "cpuinfo").write_text("processor\t: 0\n" + text)
        assert tuple(agent_login.processor("antigravity").values()) == want, text
    assert agent_login.processor("claude")["lacks"] is False
    agent_login.CPUINFO = real
    before = config.load().get("antigravity_bin", "")
    config.update(antigravity_bin=str(FAUX / "agy"))
    try:
        assert agent_login.account("antigravity", force=True) == {"on": False, "who": "", "cpu": True}
        agent_login.begin("antigravity")
        st = wait(lambda: (lambda s: s if s["state"] == "failed" else None)(agent_login.state("antigravity")))
        assert st["cpu"] is True, st
        agent_login.cancel("antigravity")
    finally:
        program("agy", "exit 1", FAUX)
        config.update(antigravity_bin=before)
        agent_login._seen.clear()


def sign_in():
    st = agent_login.begin("claude")
    st = wait(lambda: (lambda s: s if s["state"] == "open" else None)(agent_login.state("claude")))
    assert st["url"] == "https://claude.ai/oauth/authorize?code=true&state=abc" and st["kind"] == "code"
    refused(lambda: agent_login.send("claude", "a b"), 400)
    refused(lambda: agent_login.send("claude", "x\x1b[A1234"), 400)
    agent_login.send("claude", "mauvais-code")
    st = wait(lambda: (lambda s: s if s["state"] == "failed" else None)(agent_login.state("claude")))
    assert "Couldn't log in" in st["error"], st
    agent_login.begin("claude")
    wait(lambda: agent_login.state("claude")["state"] == "open")
    agent_login.send("claude", " bon-code#1234 \n")
    st = wait(lambda: (lambda s: s if s["state"] == "done" else None)(agent_login.state("claude")))
    assert st["account"] == {"on": True, "who": "alex@example.com"}, st
    assert json.loads((BASE / ".claude.json").read_text())["hasCompletedOnboarding"] is True
    assert sorted(everywhere("bon-code#1234")) == sorted([str(FAUX / "claude"), str(BASE / ".local/bin/claude")]), everywhere("bon-code#1234")
    assert not agent_login.logout("claude")["on"]
    (BASE / ".claude.json").write_text('{"hasCompletedOnboarding": false, "theme": "light"}')
    agent_login._welcome("claude")
    assert json.loads((BASE / ".claude.json").read_text()) == {"hasCompletedOnboarding": False, "theme": "light"}  # réglages existants gardés


def sign_in_slow_exit():
    """La commande de connexion traîne après avoir réussi : la page le dit quand même vite, et les chiffres du compte sont relus."""
    from blinkercode import usage
    asked, real = [], usage.after_login
    usage.after_login = asked.append
    (BASE / "traine").touch()
    try:
        agent_login.begin("claude")
        wait(lambda: agent_login.state("claude")["state"] == "open")
        assert not asked
        agent_login.send("claude", "bon-code#1234")
        began = time.time()
        st = wait(lambda: (lambda s: s if s["state"] == "done" else None)(agent_login.state("claude")), 10)
        assert st["account"]["on"] and time.time() - began < 6 and "claude" in asked, (st, asked)
        asked.clear()
        agent_login.begin("claude")  # déjà connecté : un autre compte, on attend la vraie fin
        time.sleep(2.5)
        assert agent_login.state("claude")["state"] == "open"
        agent_login.cancel("claude")
        agent_login.logout("claude")
    finally:
        usage.after_login = real
        (BASE / "traine").unlink()


def sign_in_device():
    agent_login.begin("codex")
    st = wait(lambda: (lambda s: s if s["state"] == "open" else None)(agent_login.state("codex")))
    assert (st["code"], st["url"], st["kind"]) == ("ABCD-12345", "https://auth.openai.com/codex/device", "device")
    (BASE / "codex-on").touch()  # validé dans le navigateur
    wait(lambda: agent_login.state("codex")["state"] == "done")
    agent_login.begin("codex")
    agent_login.cancel("codex")
    agent_login._done.clear()
    assert agent_login.state("codex")["state"] == "off"
    refused(lambda: agent_login.begin("antigravity"), 409) if not agents.get("antigravity").available() else None
    refused(lambda: agent_login.begin("autre"), 404)


def antigravity_box():
    """Profil AppArmor d'agy : reconnu quand il nomme ce programme, demandé seulement à une autorisation assez récente."""
    from blinkercode import antigravity
    old, prof = (antigravity.USERNS_SYSCTL, antigravity.PROFILES), BASE / "apparmor.d"
    prof.mkdir()
    program("agy", "exit 1", BASE / ".local/bin")
    (BASE / "userns").write_text("1\n")
    antigravity.USERNS_SYSCTL, antigravity.PROFILES = BASE / "userns", str(prof)
    agy = BASE / ".local/bin/agy"
    before = config.load().get("antigravity_bin", "")
    config.update(antigravity_bin=str(agy))
    try:
        assert antigravity.auto_check(force=True) == {"ok": False}
        (prof / "autre").write_text(f"profile x {agy} flags=(unconfined) {{\n}}\n")  # ne permet rien
        (prof / "bwrap").write_text("profile bwrap /usr/bin/bwrap flags=(unconfined) {\n  userns,\n}\n")  # pas ce programme
        assert antigravity.auto_check(force=True) == {"ok": False}
        (prof / "agy").write_text(f"profile a {agy} flags=(unconfined) {{\n  userns,\n}}\n")
        assert antigravity.auto_check() == {"ok": False} and antigravity.auto_check(force=True) == {"ok": True}
        (BASE / "userns").write_text("0\n")
        assert antigravity.auto_check() == {"ok": True}
        a = installer.admin(force=True)
        assert a["on"] and a["old"], a  # programme de la version 1 : tout le reste marche encore
        refused(lambda: installer.start("antigravity-sandbox"), 409)
        assert "antigravity-sandbox" in installer._agent_script("antigravity") and "antigravity-sandbox" not in installer._agent_script("claude")
    finally:
        antigravity.USERNS_SYSCTL, antigravity.PROFILES = old
        config.update(antigravity_bin=before)
        agy.unlink()


def not_for_phones():
    setup = [rx.pattern for _m, rx, _f in server.ROUTES if "/api/setup" in rx.pattern]
    assert len(setup) >= 12
    for path in ("/api/setup", "/api/setup/job", "/api/setup/admin", "/api/setup/login/claude", "/api/setup/terminal", "/api/setup/key"):
        for method in ("GET", "POST", "PUT", "DELETE"):
            assert not mobile_routes.allowed(method, path), (method, path)


# --- Le programme d'administration lui-même : copie dont seuls les dossiers et le PATH changent -----------------------

SBIN = BASE / "sbin"
program("id", 'echo 0', SBIN)
program("ss", f'case "$*" in *":443") [ -f {BASE}/p443 ] && echo LISTEN;; esac; true', SBIN)
program("systemctl", "true", SBIN)
program("df", "printf 'x\\n/dev/a 1 1 %s 1 /\\n' $((40 * 1048576))", SBIN)
program("docker", f'''echo "$*" >> {BASE}/docker-args
case "$*" in *Swarm*) [ -f {BASE}/swarm ] && echo active;; *tinker*) echo "KEY=3|SECRETkey99=KEY";; *RootUserSeeder*) [ -f {BASE}/compte-refuse ] && {{ echo "  → The given password has appeared in a data leak."; exit 1; }}; echo "$ROOT_USER_EMAIL $ROOT_USER_PASSWORD" > {BASE}/recu; echo "Root user created successfully." ;; *inspect*|*service*) exit 1;; esac''', SBIN)
text = (ROOT / "deploy/blinkercode-admin").read_text()
for a, b in (("export PATH=/usr/sbin", f"export PATH={SBIN}:/usr/sbin"), ("STATE=/var/lib/blinkercode-admin", f"STATE={BASE}/etat"), ("DIR=/usr/local/lib/blinkercode", f"DIR={BASE}/lib"),
             ("RULE=/etc/sudoers.d/blinkercode", f"RULE={BASE}/regle"), ("/data/coolify", f"{BASE}/data-coolify"), ("/etc/dokploy", f"{BASE}/etc-dokploy"), ("MIN_MEM_MB=1700", "MIN_MEM_MB=${MEM:-1}")):
    assert a in text, a
    text = text.replace(a, b)
(BASE / "vrai").write_text(text)


def admin(*a, stdin="", **env):
    r = subprocess.run(["bash", str(BASE / "vrai"), *a], input=stdin, capture_output=True, text=True, env=dict(os.environ, **env), timeout=30)
    return r.returncode, r.stdout + r.stderr


def admin_program():
    assert subprocess.run(["bash", str(ROOT / "deploy/blinkercode-admin"), "status"], capture_output=True).returncode == 1 or os.getuid() == 0
    assert admin("autre")[0] == 2 and admin("status", "x")[0] == 2 and admin()[0] == 2
    code, out = admin("status")
    assert code == 0 and json.loads(out)["tools"] == "", out
    ok = "alex@example.com\n" + SECRET + "\n"
    for bad in ("", "alex@example.com\n", "a b@c\n" + SECRET + "\n", "alex@example.com\ncourt\n", "$(id)@x\n" + SECRET + "\n"):
        assert "@@error account" in admin("coolify", stdin=bad)[1], bad
    (BASE / "p443").touch()
    assert "@@error ports 443" in admin("coolify", stdin=ok)[1] and "@@error ports 443" in admin("dokploy")[1]
    (BASE / "p443").unlink()
    assert "@@error memory" in admin("coolify", stdin=ok, MEM="99999999")[1]
    (BASE / "swarm").touch()
    assert "@@error swarm" in admin("dokploy")[1]
    (BASE / "swarm").unlink()
    (BASE / "data-coolify/source").mkdir(parents=True)
    assert "@@error present coolify" in admin("dokploy")[1]
    # Un Coolify qui n'a pas été installé d'ici ne donne jamais de clé ni de compte
    assert "@@error forbidden" in admin("coolify-link")[1] and "@@error forbidden" in admin("coolify-account", stdin=ok)[1]
    (BASE / "etat/coolify").touch()
    (BASE / "compte-refuse").touch()
    out = admin("coolify-account", stdin=ok)[1]
    assert "@@detail The given password has appeared in a data leak." in out and "@@error coolify-account" in out and SECRET not in out, out
    (BASE / "compte-refuse").unlink()
    assert "@@error forbidden" in admin("coolify-link")[1]  # pas de compte : pas de clé
    assert admin("coolify-account", stdin=ok)[0] == 0 and (BASE / "recu").read_text().strip() == "alex@example.com " + SECRET
    assert SECRET not in (BASE / "docker-args").read_text()
    assert admin("coolify-link") == (0, "3|SECRETkey99\n")
    assert "@@error forbidden" in admin("coolify-link")[1] and "@@error forbidden" in admin("coolify-account", stdin=ok)[1]  # une seule fois


def sudo_rule():
    actions = re.search(r"^ACTIONS=\((.*)\)", text, re.M).group(1).split()
    assert "setup" not in actions and set(actions) == set(re.findall(r"^  ([a-z-]+)\) do_", text, re.M)) - {"setup"}
    assert not re.search(r"NOPASSWD: ?ALL", text)


try:
    for label, fn in [
        ("installation neuve : assistant ; installation existante : jamais", first_run),
        ("IA : installée sans administrateur, puis retrouvée", agent),
        ("une installation à la fois, reprise après un redémarrage", busy_and_restart),
        ("échecs : script, réseau, session arrêtée, nom inconnu", failures),
        ("Coolify : contrôles, compte par le tube, liaison, secret nulle part", coolify_ok),
        ("liaison ratée : clé collée à la main, réglages d'avant gardés si elle est refusée", link_failed),
        ("Dokploy : compte, clé, second essai", dokploy_ok),
        ("lecture des écrans de connexion, sites officiels seulement", screens),
        ("connexion de Claude : mauvais code, bon code, déconnexion", sign_in),
        ("connexion : dite aussitôt même si la commande traîne, chiffres relus", sign_in_slow_exit),
        ("connexion de Codex : code court, fin détectée, annulation", sign_in_device),
        ("processeur trop limité pour une IA : dit à la connexion et sur sa carte", old_processor),
        ("bac à sable d'Antigravity : profil reconnu, autorisation à jour demandée", antigravity_box),
        ("autorisation : absente, retirée, terminal", permission),
        ("aucune de ces routes n'est ouverte aux téléphones", not_for_phones),
        ("programme d'administration : actions fixes, contrôles, clé une seule fois", admin_program),
        ("règle sudo : les actions, jamais « setup »", sudo_rule),
    ]:
        check(label, fn)
finally:
    subprocess.run(["tmux", "-S", TMP.name + "/t.sock", "kill-server"], check=False)
    TMP.cleanup()
print("\n" + ("Tout est bon" if not fails else f"{len(fails)} échec(s)"))
sys.exit(1 if fails else 0)
