"""Délégation : confier une sous-tâche à un autre agent, depuis une conversation.

Lancée par l'utilisateur, elle démarre tout de suite. Demandée par un agent (outil MCP, voir delegate_mcp.py), elle
attend toujours l'accord de l'utilisateur. La sous-tâche est une tâche ordinaire (tasks.py), dans le dossier du projet
ou dans une copie isolée ; elle n'a pas l'outil de délégation, donc ne peut pas déléguer à son tour."""
import hashlib
import hmac
import json
import os
import re
import secrets
import socketserver
import threading
import time
from pathlib import Path

from . import config, prompts
from .i18n import _
from .util import ApiError, log_activity

ID_RE = re.compile(r"^[0-9a-f]{16}$")
PENDING_TTL = 3600
MAX_RUNNING, MAX_PENDING = 3, 5
MAX_PROMPT = 20_000
KEEP = 30 * 86400
SCRIPT = Path(__file__).resolve().parent / "delegate_mcp.py"
SOCKET = config.DATA_DIR / "agents.sock"
_lock = threading.RLock()


def _dir():
    d = config.DATA_DIR / "delegations"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _save(d):
    f = _dir() / f"{d['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False))
    os.replace(tmp, f)


def _read(did):
    if not ID_RE.match(did or ""):
        raise ApiError(_("Délégation inconnue"), 404)
    try:
        return json.loads((_dir() / f"{did}.json").read_text())
    except (OSError, ValueError):
        raise ApiError(_("Délégation inconnue"), 404) from None


def _safe_modes(agent):
    """Modes proposés : jamais « accès complet » quand c'est un agent qui demande."""
    from . import agents
    return [m for m in agents.get(agent).modes() if m["id"] != "full-access"]


def public(d):
    """État à jour, avec celui de la tâche."""
    from . import agents, tasks
    out = {k: d.get(k) for k in ("id", "slug", "branch", "source", "agent", "prompt", "mode", "isolated", "by", "created",
                                 "status", "error", "work_branch")}
    out["name"] = config.project_meta(d["slug"]).get("name") or d["slug"]
    out["result"], out["last"], out["finished"] = "", "", d.get("finished")
    if d["status"] == "pending" and time.time() - d["created"] > PENDING_TTL:
        out["status"] = "expired"
    if d["status"] == "pending":
        out["prompt"] = prompts.visible(d["prompt"])  # à approuver : rien de caché
        out["modes"] = _safe_modes(d["agent"]) if d["by"] == "agent" else agents.get(d["agent"]).modes()
    if d.get("task"):
        try:
            t = tasks.state(d["task"])
            out["status"] = {"running": "running", "ok": "done"}.get(t["status"], "error")
            out["last"], out["finished"] = t["last"], t["finished"]
            res = t.get("result") or {}
            out["result"] = str(res.get("text") or "")[:60_000]
            out["error"] = str(res.get("error") or "")[:2000] if out["status"] == "error" else None
        except (ApiError, OSError, ValueError):
            out["status"] = "error" if d["status"] == "running" else d["status"]
    return out


def listing(limit=40):
    out, now = [], time.time()
    files = sorted(_dir().glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    for f in files:
        if now - f.stat().st_mtime > KEEP:
            f.unlink(missing_ok=True)
        elif len(out) < limit:
            try:
                out.append(public(json.loads(f.read_text())))
            except (OSError, ValueError, KeyError, ApiError):
                continue
    return sorted(out, key=lambda d: d["created"], reverse=True)


def live():
    """Pour le flux en direct : sans les résultats, qui peuvent être longs."""
    return [dict(d, result="", prompt=d["prompt"] if d["status"] == "pending" else d["prompt"][:300]) for d in listing(20)]


def create(slug, agent, prompt, mode="", isolated=False, branch=None, source="claude", by="user", trust=False, model=""):
    from . import agents, claude, projects
    projects.project_dir(slug)
    if branch:
        claude._where(slug, branch)
    ag = agents.require(agent)
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ApiError(_("Écris la consigne de la tâche"))
    if len(prompt) > MAX_PROMPT:
        raise ApiError(_("Consigne trop longue"))
    mode = agents.check_mode(agent, mode or ag.report_mode)
    model = agents.check_model(agent, model)
    d = {"id": secrets.token_hex(8), "slug": slug, "branch": branch or None, "source": source, "agent": agent,
         "prompt": prompt, "mode": mode, "model": model, "isolated": bool(isolated), "by": by, "created": time.time(),
         "status": "pending", "task": None, "error": None, "work_branch": None}
    with _lock:
        if by == "agent":
            waiting = [x for x in listing() if x["status"] == "pending"]
            if len(waiting) >= MAX_PENDING:
                raise ApiError(_("Trop de demandes en attente"), 429)
            if mode == "full-access":
                d["mode"] = ag.report_mode
            _save(d)
            _notify(d, ag)
        else:
            _launch(d, trust)
    return public(d)


def _notify(d, ag):
    from . import alerts, agents, notify
    base = notify.public_url()
    name = config.project_meta(d["slug"]).get("name") or d["slug"]
    notify.send(_("{name} : {agent} veut déléguer à {target}", name=name, agent=agents.get(d["source"]).short, target=ag.short),
                alerts.short(d["prompt"]), click=f"{base}/#/" if base else "", priority=4, tags=["question"])


def _launch(d, trust=False):
    from . import branches, tasks
    if sum(x["status"] == "running" for x in listing()) >= MAX_RUNNING:
        raise ApiError(_("{n} sous-tâches tournent déjà : attends qu'une se termine", n=MAX_RUNNING), 409)
    work = d["branch"]
    if d["isolated"]:
        work = d["work_branch"] or f"delegation/{d['id'][:8]}"
        if not d["work_branch"]:
            branches.create(d["slug"], work, d["branch"])
            d["work_branch"] = work
    try:
        t = tasks.start(d["slug"], d["prompt"], d["mode"], "", trust, d["agent"], branch=work, model=d.get("model"))
    except ApiError:
        if d["isolated"]:  # rien n'a tourné : pas de copie vide laissée derrière
            try:
                branches.remove(d["slug"], work, delete_branch=True)
                d["work_branch"] = None
            except ApiError:
                pass
        raise
    d.update(status="running", task=t["id"])
    _save(d)


def approve(did, mode=None, isolated=None, trust=False):
    from . import agents
    with _lock:
        d = _read(did)
        if public(d)["status"] != "pending":
            raise ApiError(_("Cette demande n'attend plus de réponse"), 409)
        if mode:
            d["mode"] = agents.check_mode(d["agent"], mode)
        if d["by"] == "agent" and d["mode"] == "full-access":
            raise ApiError(_("Mode refusé pour une demande faite par un agent"), 403)
        if isolated is not None:
            d["isolated"] = bool(isolated)
        _launch(d, trust)
    return public(d)


def refuse(did):
    with _lock:
        d = _read(did)
        if public(d)["status"] != "pending":
            raise ApiError(_("Cette demande n'attend plus de réponse"), 409)
        d.update(status="refused", finished=time.time())
        _save(d)
    log_activity(_("Délégation refusée"), "claude", d["slug"])
    return public(d)


def stop(did):
    from . import tasks
    d = _read(did)
    if d.get("task"):
        tasks.stop(d["task"])
    return public(d)


# --- Demandes des agents (serveur MCP local) -----------------------------------------

def _token(who):
    return hmac.new(config.secret(), ("delegate:" + who).encode(), hashlib.sha256).hexdigest()


def session_file(slug, agent, branch=None):
    """Fiche lue par delegate_mcp.py : dit quelle conversation demande, et le prouve."""
    d = config.DATA_DIR / "mcp"
    d.mkdir(parents=True, exist_ok=True)
    who = json.dumps([slug, agent, branch or None])
    f = d / (hashlib.sha256(who.encode()).hexdigest()[:20] + ".json")
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as h:
        json.dump({"who": who, "token": _token(who), "socket": str(SOCKET)}, h)
    return f


def script():
    """delegate_mcp.py, copié dans le dossier de données : l'agent tourne sur l'hôte, qui ne voit pas le code de
    BlinkerCode quand celui-ci vient de l'image Docker."""
    f = config.DATA_DIR / "mcp" / SCRIPT.name
    code = SCRIPT.read_text()
    try:
        if f.read_text() == code:
            return f
    except OSError:
        f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(code)
    os.replace(tmp, f)
    return f


def claude_flags(slug, branch=None):
    if config.get("agents_delegate") is False:
        return []
    f = session_file(slug, "claude", branch)
    cfg = f.with_suffix(".mcp")
    cfg.write_text(json.dumps({"mcpServers": {"blinkercode": {"command": "python3", "args": [str(script()), str(f)]}}}))
    # Pas de double question : BlinkerCode demande déjà l'accord avant de lancer quoi que ce soit
    return [f"--mcp-config={cfg}", "--allowedTools=mcp__blinkercode__delegate_task,mcp__blinkercode__delegation_result"]


def codex_flags(slug, branch=None):
    if config.get("agents_delegate") is False:
        return []
    args = json.dumps([str(script()), str(session_file(slug, "codex", branch))])
    # Pour cet outil seulement, Codex ne demande pas en plus : la demande attend déjà l'accord dans BlinkerCode
    return ["-c", 'mcp_servers.blinkercode.command="python3"', "-c", f"mcp_servers.blinkercode.args={args}",
            "-c", 'mcp_servers.blinkercode.default_tools_approval_mode="approve"']


def agy_added(names=("blinkercode", "helmshell")):
    """L'outil est-il dans les réglages MCP d'agy ? (agy n'a pas d'option de lancement pour ça)"""
    for f in (config.HOME / ".gemini" / "antigravity-cli" / "mcp_config.json", config.HOME / ".gemini" / "config" / "mcp_config.json"):
        try:
            if any(n in (json.loads(f.read_text()).get("mcpServers") or {}) for n in names):
                return True
        except (OSError, ValueError, AttributeError):
            continue
    return False


def agy_configure(on):
    from . import agents
    from .util import child_env, run
    b = agents.require("antigravity").bin()
    cmd = [b, "mcp", "add", "blinkercode", "python3", str(script())] if on else [b, "mcp", "remove", "blinkercode"]
    old = agy_added(("helmshell",))
    if old:  # ajouté avant le changement de nom
        run([b, "mcp", "remove", "helmshell"], timeout=30, env=child_env())
    if not on and old and not agy_added(("blinkercode",)):
        return
    code, out = run(cmd, timeout=30, env=child_env())
    if code != 0:
        raise ApiError(_("Antigravity a refusé le réglage : {error}", error=out[-300:]))


def handle(msg):
    from . import agents
    who = str(msg.get("who") or "")
    if not hmac.compare_digest(str(msg.get("token") or "").encode(), _token(who).encode()):
        raise ApiError("token", 403)
    slug, source, branch = json.loads(who)
    if config.get("agents_delegate") is False:
        raise ApiError(_("La délégation par les agents est désactivée"), 403)
    if msg.get("op") == "agents":
        return {"agents": [a.id for a in agents.AGENTS.values() if a.available() and a.id != source]}
    if msg.get("op") == "create":
        agent = str(msg.get("agent") or "")
        if agent == source:
            raise ApiError(_("Choisis un autre agent que toi-même"))
        return create(slug, agent, msg.get("prompt"), isolated=msg.get("isolated") is True, branch=branch, source=source,
                      by="agent")
    d = _read(str(msg.get("id") or ""))
    if (d["slug"], d["source"], d["branch"]) != (slug, source, branch):
        raise ApiError(_("Délégation inconnue"), 404)
    return public(d)


class _Handler(socketserver.StreamRequestHandler):
    timeout = 10

    def handle(self):
        try:
            try:
                out = handle(json.loads(self.rfile.readline(200_000)))
            except ApiError as e:
                out = {"error": str(e)}
            except (ValueError, TypeError):
                out = {"error": "?"}
            self.wfile.write(json.dumps(out, ensure_ascii=False).encode() + b"\n")
        except OSError:
            pass


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def serve():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        SOCKET.unlink(missing_ok=True)
        srv = _Server(str(SOCKET), _Handler)
        os.chmod(SOCKET, 0o600)
    except OSError as e:
        print(f"agents.sock : {e}", flush=True)
        return
    threading.Thread(target=srv.serve_forever, daemon=True, name="blinkercode-delegate").start()
