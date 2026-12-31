"""Installations lancées depuis l'interface web : IA, Coolify, Dokploy, sans terminal.

- Les IA s'installent avec leur script officiel, dans le dossier de la personne, sans droits administrateur.
- Coolify, Dokploy et les bacs à sable de Codex et d'Antigravity passent par deploy/blinkercode-admin : un programme de root limité à une
  liste fixe d'actions, activé par install.sh ou depuis Paramètres (voir ce fichier).

L'installation tourne dans une session tmux de l'hôte, avec un journal : elle survit à un redémarrage de BlinkerCode ou
de Docker. Une seule à la fois. L'adresse e-mail et le mot de passe d'un compte passent par un tube nommé et restent en
mémoire le temps de l'installation : ils ne sont écrits nulle part."""
import json
import os
import re
import secrets
import shlex
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import agents, antigravity, config, coolify, dokploy
from .i18n import _
from .util import ApiError, host_run, log_activity, open_url, run, tmux_cmd

ADMIN = "/usr/local/lib/blinkercode/blinkercode-admin"
ADMIN_VERSION = 2
SINCE = {"antigravity-sandbox": 2}  # actions ajoutées après la version 1 : l'autorisation est à redonner pour celles-là
SOURCE = Path(__file__).resolve().parent.parent / "deploy" / "blinkercode-admin"
DIR = config.DATA_DIR / "installations"
SESSION = "_installation"
SCRIPTS = {
    "claude": ("https://claude.ai/install.sh", "bash"),
    "codex": ("https://chatgpt.com/codex/install.sh", "sh"),
    "antigravity": ("https://antigravity.google/cli/install.sh", "bash"),
}
UPDATE = "blinkercode"  # mise à jour de BlinkerCode lui-même (voir selfupdate.py)
NAMES = {UPDATE: "BlinkerCode", "claude": "Claude Code", "codex": "Codex", "antigravity": "Antigravity", "codex-sandbox": "Codex", "antigravity-sandbox": "Antigravity", "coolify": "Coolify",
         "coolify-account": "Coolify", "dokploy": "Dokploy"}
TOOLS = {"coolify": (coolify, 8000), "dokploy": (dokploy, 3000)}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z0-9-]+")
ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_lock = threading.RLock()
_account = {}      # compte de l'installation en cours, en mémoire seulement
_admin = {"t": 0.0, "res": None}
_watching = threading.Event()


# --- Programme d'administration ------------------------------------------------------

def admin(force=False):
    """État du programme d'administration : {"on", "old"? (des actions récentes manquent), "tools", "own", "swarm", "memory", "disk"}."""
    if not force and _admin["res"] is not None and time.time() - _admin["t"] < 30:
        return _admin["res"]
    code, out = host_run(_sudo("status"))
    res = {"on": False}
    if code == 0:
        try:
            d = json.loads(out.splitlines()[-1])
            res = {"on": True, "old": d["version"] < ADMIN_VERSION, "tools": [x for x in d["tools"].split(",") if x],
                   "own": [x for x in d["own"].split(",") if x], "swarm": d["swarm"], "memory": d["memory"], "disk": d["disk"]}
        except (ValueError, KeyError, IndexError, AttributeError):
            pass
    _admin.update(t=time.time(), res=res)
    return res


def _in_container():
    return bool(os.environ.get("BLINKERCODE_TMUX_SOCKET"))


def _sudo(action):
    return f"{ADMIN} {action}" if os.getuid() == 0 and not _in_container() else f"sudo -n {ADMIN} {action}"


def open_terminal(kind):
    """Terminal avec la commande déjà lancée : autorisation d'administration, ou connexion d'une IA en secours. Renvoie sa session."""
    from . import agent_login
    if kind == "admin":
        DIR.mkdir(parents=True, exist_ok=True)
        DIR.chmod(0o700)
        copy = DIR / "blinkercode-admin"  # en conteneur, l'hôte ne voit pas le code de l'image
        shutil.copyfile(SOURCE, copy)
        copy.chmod(0o755)
        cmd = f"sudo bash {shlex.quote(str(copy))} setup \"$(id -un)\""
        said = _("Mot de passe de ton compte sur le serveur (rien ne s'affiche pendant la frappe) :")
    elif kind in agents.AGENTS:
        cmd, said = agent_login.command(kind), ""
    else:
        raise ApiError(_("Installation inconnue"), 404)
    name = f"_reglage-{kind}"
    run(tmux_cmd("kill-session", "-t", "=" + name), timeout=10)
    ok, no = _("C'est fait. Tu peux fermer cette fenêtre."), _("Cela n'a pas marché. Ferme cette fenêtre et réessaie.")
    script = (f"clear; {'echo ' + shlex.quote(said) + '; ' if said else ''}if {cmd}; then echo; echo {shlex.quote(ok)}; "
              f"else echo; echo {shlex.quote(no)}; fi; sleep 900")
    code, out = run(tmux_cmd("new-session", "-d", "-s", name, "-c", str(config.HOME), "bash", "-c", script), timeout=10)
    if code:
        raise ApiError(_("Impossible de créer la session tmux : {error}", error=out))
    _admin["res"] = None
    return name


def remove_admin():
    code, out = host_run(_sudo("remove"))
    _admin["res"] = None
    if code:
        raise ApiError(_("L'autorisation n'a pas pu être retirée : {detail}", detail=out[-300:]), 502)
    log_activity(_("Autorisation d'administration retirée"), "security")


# --- Installation en cours -----------------------------------------------------------

def _read():
    try:
        d = json.loads((DIR / "etat.json").read_text())
        return d if isinstance(d, dict) and d.get("kind") in NAMES else None
    except (OSError, ValueError):
        return None


def _write(job):
    tmp = DIR / "etat.tmp"
    tmp.write_text(json.dumps(job, ensure_ascii=False))
    tmp.chmod(0o600)
    os.replace(tmp, DIR / "etat.json")


def _log():
    try:
        with open(DIR / "journal.log", "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200_000))
            text = f.read().decode(errors="replace")
    except OSError:
        return []
    return [ln.rsplit("\r", 1)[-1].rstrip() for ln in ANSI_RE.sub("", text.replace("\r\n", "\n")).split("\n")]


def _code():
    try:
        return int((DIR / "code").read_text().strip())
    except (OSError, ValueError):
        return None


def _alive():
    try:
        return run(tmux_cmd("has-session", "-t", "=" + SESSION), timeout=10)[0] == 0
    except ApiError:  # serveur tmux de l'hôte pas encore joignable : on ne sait pas, on redemandera
        return True


def _agent_script(kind):
    url, shell = SCRIPTS[kind]
    out = f"""set -o pipefail
echo '@@step download'
f=$(mktemp) && curl --proto '=https' --proto-redir '=https' --tlsv1.2 -fsSL --retry 3 --max-time 120 {url} -o "$f" || {{ echo '@@error download'; exit 1; }}
echo '@@step install'
{shell} "$f" </dev/null || {{ rm -f "$f"; echo '@@error install'; exit 1; }}
rm -f "$f"
"""
    if kind == "codex":
        # Sans bubblewrap du système et son profil, Ubuntu refuse le bac à sable de Codex : corrigé dans la foulée si c'est autorisé
        out += f"""b="$HOME/.local/bin/codex"
if [ -x "$b" ] && ! timeout 20 "$b" sandbox -- true >/dev/null 2>&1; then
  {_sudo('codex-sandbox')} || true
fi
"""
    if kind == "antigravity":
        # Même chose pour Antigravity : un profil AppArmor pour lui seul, si Ubuntu bloque son isolation et si c'est autorisé
        out += f"""if [ "$(cat {antigravity.USERNS_SYSCTL} 2>/dev/null)" = 1 ]; then
  {_sudo('antigravity-sandbox')} || true
fi
"""
    return out


def start(kind, data=None, host=""):
    data = data or {}
    if kind not in NAMES or kind == UPDATE:
        raise ApiError(_("Installation inconnue"), 404)
    account = None
    if kind in ("coolify", "coolify-account", "dokploy"):
        account = check_account(data)
    if kind not in SCRIPTS:
        a = admin(force=True)
        if not a["on"] or (a["old"] and kind in SINCE):
            raise ApiError(_("Active d'abord l'autorisation d'administration"), 409)
        if kind in TOOLS and a["tools"]:
            raise ApiError(_("{name} est déjà installé sur ce serveur", name=NAMES[a["tools"][0]]), 409)
    body = _agent_script(kind) if kind in SCRIPTS else _sudo(kind)
    launch(kind, body, account, host)
    if account and kind != "dokploy":
        threading.Thread(target=_feed, args=(dict(account),), daemon=True).start()
    log_activity(_("Installation lancée : {name}", name=NAMES[kind]), "deploy")
    watch()
    return progress()


def launch(kind, body, account=None, host="", **more):
    """Lance `body` dans la session de l'hôte. `body` vide : rien à lancer ici, la suite est suivie par ailleurs (Coolify)."""
    with _lock:
        if running():
            raise ApiError(_("Une installation est déjà en cours"), 409)
        DIR.mkdir(parents=True, exist_ok=True)
        DIR.chmod(0o700)
        for f in ("code", "tube"):
            (DIR / f).unlink(missing_ok=True)
        q = shlex.quote
        if account and kind != "dokploy":
            os.mkfifo(DIR / "tube", 0o600)
            body = f"{body} < {q(str(DIR / 'tube'))}"
        script = DIR / "etape.sh"
        script.write_text('export PATH="$HOME/.local/bin:$PATH"\n' + body + "\n")
        script.chmod(0o600)
        (DIR / "journal.log").write_text("")
        (DIR / "journal.log").chmod(0o600)
        _write({"kind": kind, "started": time.time(), "ended": 0, "host": host, "link": "", **more})
        _account.clear()
        _account.update(account or {})
        if not body:
            return
        done = q(str(DIR / "code"))
        # setsid : sans terminal de contrôle, un script officiel ne peut pas poser de question et attendre pour toujours
        wrap = f"umask 077; setsid -w bash {q(str(script))} > {q(str(DIR / 'journal.log'))} 2>&1; echo $? > {done}.tmp; mv {done}.tmp {done}"
        run(tmux_cmd("kill-session", "-t", "=" + SESSION), timeout=10)
        code, out = run(tmux_cmd("new-session", "-d", "-s", SESSION, "-c", str(config.HOME), "bash", "-c", wrap), timeout=10)
        if code:
            _write(dict(_read(), ended=time.time(), error="tmux"))
            _account.clear()
            raise ApiError(_("Impossible de créer la session tmux : {error}", error=out))


def _feed(account):
    """Donne le compte au programme d'administration, par le tube, dès qu'il l'ouvre."""
    pipe, end = DIR / "tube", time.time() + 30
    try:
        while time.time() < end:
            try:
                fd = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK)
            except OSError:  # personne ne lit encore
                time.sleep(0.1)
                continue
            with os.fdopen(fd, "w") as f:
                f.write(f"{account['email']}\n{account['password']}\n")
            break
    except OSError:
        pass
    finally:
        pipe.unlink(missing_ok=True)


def check_account(d):
    email, password = str(d.get("email") or "").strip(), str(d.get("password") or "")
    if not EMAIL_RE.fullmatch(email) or len(email) > 200:
        raise ApiError(_("Adresse e-mail invalide"))
    if not 8 <= len(password) <= 200 or not password.isprintable() or not all(
            re.search(rx, password) for rx in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9\s]")):
        raise ApiError(_("Mot de passe : 8 caractères au moins, avec une majuscule, une minuscule, un chiffre et un symbole"))
    return {"email": email, "password": password}


def host_name(header):
    """Nom ou adresse par lequel la personne joint ce serveur, sans le port."""
    m = re.fullmatch(r"(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]{1,200})(?::\d+)?", header or "")
    return m.group(1) if m else ""


def running():
    job = _read()
    return bool(job and not job["ended"])


def end(error=""):
    """Fin d'une étape suivie ailleurs qu'ici (Coolify)."""
    with _lock:
        job = _read()
        if job and not job["ended"]:
            _write(dict(job, ended=time.time(), error=error))


def progress():
    """Avancement pour l'interface : état, étape, erreur et fin du journal."""
    job = _read()
    if not job:
        return None
    lines = _log()
    marks = [ln[2:].split(None, 1) for ln in lines if ln.startswith("@@")]
    steps = [m[1] for m in marks if m[0] == "step" and len(m) > 1]
    out = {"kind": job["kind"], "name": NAMES[job["kind"]], "started": job["started"], "ended": job["ended"], "step": steps[-1] if steps else "",
           "link": job["link"], "log": "\n".join(ln for ln in lines if not ln.startswith("@@"))[-20_000:].strip(),
           "state": "running" if not job["ended"] else "failed" if job.get("error") else "done"}
    if job["kind"] == UPDATE:
        out["target"] = job.get("target", "")
    if job.get("error"):
        code, _sep, detail = job["error"].partition(" ")
        out.update(error=code, detail=detail or "\n".join(m[1] for m in marks if m[0] == "detail" and len(m) > 1))
    if job["kind"] in ("coolify", "coolify-account", "dokploy"):
        tool = job["kind"].split("-")[0]
        out.update(tool=tool, open=public_url(tool, job["host"]), link_detail=job.get("link_detail", ""))
    return out


def dismiss():
    with _lock:
        if running():
            raise ApiError(_("Une installation est déjà en cours"), 409)
        for f in ("etat.json", "journal.log", "code", "etape.sh"):
            (DIR / f).unlink(missing_ok=True)


# --- Suite d'une installation --------------------------------------------------------

def watch():
    """Suit l'installation en cours jusqu'à sa fin, puis règle ce qui vient d'être installé."""
    if _watching.is_set() or not running() or (_read() or {}).get("remote"):
        return
    _watching.set()

    def go():
        try:
            while True:
                if _code() is None and _alive():
                    time.sleep(1)
                    continue
                time.sleep(0.2)
                _finish(_code())
                break
        except Exception as e:  # noqa: BLE001
            print(f"[installation] {e}", file=sys.stderr, flush=True)
        finally:
            _watching.clear()
            _account.clear()
    threading.Thread(target=go, daemon=True).start()


def _finish(code):
    job, error = _read(), ""
    if not job:
        return
    if code:
        errors = [ln[8:] for ln in _log() if ln.startswith("@@error ")]
        error = errors[-1] if errors else "install"
    elif code is None:
        error = "stopped"
    kind = job["kind"]
    if not error and kind in SCRIPTS:
        error = _settle_agent(kind)
    _admin["res"] = None
    if not error and kind == "codex-sandbox":
        from . import codex
        codex.sandbox_check(force=True)
    if not error and kind in ("antigravity", "antigravity-sandbox"):
        antigravity.auto_check(force=True)
    if kind in ("coolify", "coolify-account", "dokploy") and not error:
        job["link"] = "running"
        _write(job)
        _link(job, kind.split("-")[0], dict(_account))
    job.update(ended=time.time(), error=error)
    _write(job)
    if kind == UPDATE:
        log_activity(_("BlinkerCode mis à jour : version {v}", v=job.get("target", "")) if not error else _("Mise à jour de BlinkerCode en échec"), "deploy")
        return
    log_activity(_("Installation terminée : {name}", name=NAMES[kind]) if not error else _("Installation en échec : {name}", name=NAMES[kind]), "deploy")


def _settle_agent(kind):
    """Réglage de l'IA qui vient d'être installée. Un chemin choisi à la main et valable est gardé."""
    ag = agents.get(kind)
    if not ag.available() and (config.load().get(ag.bin_key) or ""):
        config.update(**{ag.bin_key: ""})  # chemin enregistré qui ne mène à rien : celui de l'installation
    if not ag.available():
        return "missing"
    if kind == "claude" and config.get("setup") == "todo" and config.get("default_mode") == config.DEFAULTS["default_mode"]:
        config.update(default_mode="auto")  # installation neuve : Automatique, comme les deux autres IA
    if kind == "codex":
        from . import codex
        codex.sandbox_check(force=True)
    return ""


def local_url(tool):
    return f"http://{'host.docker.internal' if _in_container() else 'localhost'}:{TOOLS[tool][1]}"


def public_url(tool, host):
    return f"http://{host}:{TOOLS[tool][1]}" if host else ""


def _use(tool, key, host):
    """Enregistre la clé et vérifie qu'elle marche ; sinon, les réglages d'avant reviennent."""
    vals = {f"{tool}_url": local_url(tool), f"{tool}_token": key, "deploy_provider": tool}
    if host and not config.get(f"{tool}_public_url"):
        vals[f"{tool}_public_url"] = public_url(tool, host)
    before = {k: config.load().get(k, "") for k in vals}
    config.update(**vals)
    TOOLS[tool][0].invalidate()
    try:
        TOOLS[tool][0].meta()
    except ApiError:
        config.update(**before)
        TOOLS[tool][0].invalidate()
        raise


def use_key(tool, key, host):
    """Clé collée par la personne, pour l'outil installé sur ce serveur."""
    key = key.strip()
    if tool not in TOOLS or not re.fullmatch(r"[\x21-\x7e]{10,400}", key):
        raise ApiError(_("Clé d'accès invalide"))
    _use(tool, key, host)
    log_activity(_("{name} relié à BlinkerCode", name=NAMES[tool]), "deploy")
    with _lock:
        job = _read()
        if job and job["ended"] and job["link"] == "failed" and job["kind"].split("-")[0] == tool:
            _write(dict(job, link="done", link_detail=""))


def _link(job, tool, account):
    """Relie l'outil à BlinkerCode. En cas d'échec, l'interface propose de réessayer ou de coller une clé."""
    try:
        key = _coolify_key() if tool == "coolify" else _dokploy_key(account)
        _use(tool, key, job["host"])
        job.update(link="done", link_detail="")
        log_activity(_("{name} relié à BlinkerCode", name=NAMES[tool]), "deploy")
    except Exception as e:  # noqa: BLE001 — l'outil est installé : la personne peut finir à la main
        job.update(link="failed", link_detail=str(e)[:300])


def link(data):
    """Nouvel essai de liaison, après un échec."""
    with _lock:
        job = _read()
        if not job or not job["ended"] or job.get("error") or job["link"] not in ("failed", "done"):
            raise ApiError(_("Rien à relier"), 409)
        tool = job["kind"].split("-")[0]
        _link(job, tool, check_account(data) if tool == "dokploy" else {})
        _write(job)
    return progress()


def _coolify_key():
    code, out = host_run(_sudo("coolify-link"), timeout=60)
    key = out.splitlines()[-1].strip() if out else ""
    if code or not re.fullmatch(r"\d+\|[A-Za-z0-9]+", key):
        raise ApiError(_("Coolify n'a pas donné de clé d'accès"), 502)
    return key


def _dokploy_call(path, body, cookie=""):
    base = local_url("dokploy")
    headers = {"Content-Type": "application/json", "Accept": "application/json", "Origin": base, "User-Agent": "BlinkerCode"}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=headers, method="GET" if body is None else "POST")
    try:
        with open_url(req, timeout=30) as r:
            raw, cookies = r.read(), r.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read())
            detail = d.get("message") or (d.get("error") or {}).get("message") or ""
        except (ValueError, AttributeError):
            detail = ""
        raise ApiError(_("Dokploy a répondu {code} : {detail}", code=e.code, detail=str(detail)[:200]), 502) from None
    except OSError as e:
        raise ApiError(_("Dokploy injoignable : {reason}", reason=getattr(e, "reason", e)), 502) from None
    try:
        d = json.loads(raw) if raw else {}
    except ValueError:
        d = {}
    if isinstance(d, dict) and isinstance(d.get("result"), dict):
        d = d["result"].get("data", d["result"])
        d = d["json"] if isinstance(d, dict) and set(d) == {"json"} else d
    return d, "; ".join(c.split(";", 1)[0] for c in cookies)


def _dokploy_key(account):
    """Compte administrateur (le premier de Dokploy), puis une clé d'API à son nom."""
    if not account:
        raise ApiError(_("BlinkerCode a redémarré pendant l'installation : redonne l'adresse et le mot de passe"), 409)
    who = {"email": account["email"], "password": account["password"]}
    try:
        _d, cookie = _dokploy_call("/api/auth/sign-up/email", dict(who, name="Admin", lastName=""))
    except ApiError:  # compte déjà créé lors d'un essai précédent
        cookie = ""
    if not cookie:
        _d, cookie = _dokploy_call("/api/auth/sign-in/email", who)
    orgs, _c = _dokploy_call("/api/organization.all", None, cookie)
    if not isinstance(orgs, list) or not orgs:
        raise ApiError(_("Dokploy n'a pas donné de clé d'accès"), 502)
    d, _c = _dokploy_call("/api/user.createApiKey", {"name": "BlinkerCode-" + secrets.token_hex(3), "metadata": {"organizationId": orgs[0]["id"]},
                                                     "rateLimitEnabled": False}, cookie)
    if not isinstance(d, dict) or not d.get("key"):
        raise ApiError(_("Dokploy n'a pas donné de clé d'accès"), 502)
    return d["key"]
