"""Tâches confiées à un agent en arrière-plan (`claude -p`, `codex exec`, `agy -p`), une session tmux par tâche.

Chaque tâche écrit dans ~/.config/blinkercode/taches/<id>.* :
  .json   description (projet, consigne, agent, mode, début)
  .prompt consigne envoyée sur l'entrée standard
  .jsonl  sortie de l'agent (Claude et Antigravity : --output-format stream-json ; Codex : exec --json)
  .code   code de sortie, écrit à la fin
"""
import json
import re
import secrets
import shlex
import time

from . import config
from .actions import describe
from .i18n import _
from .util import ApiError, child_env, log_activity, run, tmux_cmd

PREFIX = "tache-"
ID_RE = re.compile(r"^[0-9]{10}-[a-z0-9]{6}$")
MAX_PROMPT = 20_000
ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b.")


def task_dir():
    d = config.DATA_DIR / "taches"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _f(task_id, ext):
    if not ID_RE.match(task_id or ""):
        raise ApiError(_("Tâche inconnue"), 404)
    return task_dir() / f"{task_id}.{ext}"


def _tmux(*args):
    try:
        return run(tmux_cmd(*args), timeout=10)
    except ApiError as e:
        return 1, str(e)


def _running(task_id):
    return _tmux("has-session", "-t", "=" + PREFIX + task_id)[0] == 0


KINDS = {"", "clean-report", "clean", "command"}  # nettoyage (rapport, puis nettoyage validé) ; commande sans agent


# Fichiers d'un dépôt qui font exécuter quelque chose à l'agent (hooks, serveurs MCP, commandes)
def _trust_files():
    from . import agents
    return tuple(f for a in agents.AGENTS.values() for f in a.trust_files)


TRUST_FILES = _trust_files()


def check_trust(slug, p, trust=False):
    """`claude -p` ne demande pas si l'on fait confiance au dossier : les hooks et serveurs MCP qu'un dépôt
    déclare lui-même s'exécuteraient sans prévenir. On demande donc une fois, avant la première tâche."""
    found = [f for f in TRUST_FILES if (p / f).exists()]
    if not found or config.project_meta(slug).get("claude_trusted"):
        return
    if not trust:
        raise ApiError(_("Ce dépôt a sa propre configuration Claude ({files}) : ses hooks et "
                         "serveurs MCP s'exécuteront avec tes droits. Confirme que tu fais confiance à ce dépôt.",
                         files=", ".join(found)), 428)
    config.set_project_meta(slug, claude_trusted=True)


def start(slug, prompt, mode, kind="", trust=False, agent=None, branch=None, model=None, title=""):
    """Lance une tâche. `agent` : un agent du registre (vide = l'agent par défaut des réglages, ou le seul
    installé) ; mode vide = mode par défaut de l'agent. `branch` : dans la copie de travail de cette branche.
    Sans projet : dans le dossier des conversations sans projet."""
    from . import agents, branches, points, projects, skills
    if (kind or "") not in KINDS:
        raise ApiError(_("Type de tâche inconnu"))
    if kind == "command":
        return _start_command(slug, prompt, title)
    slug = slug or config.FREE
    p = projects.project_dir(slug)
    if branch:
        p = branches.path_of(slug, branch)
    agent = agent or agents.default_agent()
    ag = agents.get(agent)
    if agent != "claude":  # Claude absent : la tâche échoue et le dit dans son journal, comme avant
        agents.require(agent)
    check_trust(slug, p, trust)
    prompt = (prompt or "").strip()
    if not prompt:
        raise ApiError(_("Écris la consigne de la tâche"))
    if len(prompt) > MAX_PROMPT:
        raise ApiError(_("Consigne trop longue"))
    mode = agents.check_mode(agent, mode, known=True)
    model = agents.check_model(agent, model)
    skills.sync_quiet(slug, p)
    prompt = skills.spoken(agent, prompt, p)
    if not (branch or "").startswith("essai/"):  # copie de comparaison : jetable
        points.before(slug, branch, title or prompt, agent)
    task_id = f"{int(time.time())}-{secrets.token_hex(3)}"
    meta = config.project_meta(slug)
    info = {"id": task_id, "slug": slug, "name": meta.get("name") or slug, "prompt": prompt,
            "agent": agent, "mode": mode, "kind": kind or "", "branch": branch or None, "started": time.time(),
            "model": model, "title": title}
    _f(task_id, "json").write_text(json.dumps(info, ensure_ascii=False))
    _f(task_id, "prompt").write_text(prompt)
    return _run(info, ag.exec_cmd(p, mode, model or None), p, ag.short)


def _start_command(slug, command, title=""):
    """Commande lancée telle quelle, dans le projet ou, sans projet, dans le dossier personnel."""
    from . import projects
    command = (command or "").strip()
    if not command:
        raise ApiError(_("Écris la commande à lancer"))
    if len(command) > MAX_PROMPT:
        raise ApiError(_("Consigne trop longue"))
    p = projects.project_dir(slug) if slug else config.HOME
    task_id = f"{int(time.time())}-{secrets.token_hex(3)}"
    info = {"id": task_id, "slug": slug or "", "name": (config.project_meta(slug).get("name") or slug) if slug else _("Serveur"),
            "prompt": command, "agent": "", "mode": "", "kind": "command", "branch": None, "started": time.time(),
            "model": "", "title": title}
    _f(task_id, "json").write_text(json.dumps(info, ensure_ascii=False))
    _f(task_id, "prompt").write_text(command + "\n")
    return _run(info, None, p, _("Commande"))


def _run(info, cmd, p, who):
    """Session tmux de la tâche : l'agent lit sa consigne sur l'entrée standard ; une commande est un script bash."""
    task_id = info["id"]
    first = shlex.join(cmd) + " <" if cmd else "bash -l"
    shell = (f"{first} {shlex.quote(str(_f(task_id, 'prompt')))} "
             f"> {shlex.quote(str(_f(task_id, 'jsonl')))} 2>&1; "
             f"echo $? > {shlex.quote(str(_f(task_id, 'code')))}")
    env = child_env()
    try:
        code, out = run(tmux_cmd("new-session", "-d", "-s", PREFIX + task_id, "-c", str(p),
                                 "-e", f"PATH={env['PATH']}", "bash", "-lc", shell), timeout=15)
        if code != 0:
            raise ApiError(_("Impossible de lancer la tâche : {error}", error=out))
    except ApiError:
        for ext in ("json", "prompt"):  # pas de tâche fantôme
            _f(task_id, ext).unlink(missing_ok=True)
        raise
    log_activity(_("Tâche confiée à {agent} sur {name} : {prompt}", agent=who, name=info["name"],
                   prompt=(info["title"] or info["prompt"].splitlines()[0])[:60]), "claude", info["slug"])
    return state(task_id)


_parsed = {}  # id -> (taille du journal, évènements, résultat) : on ne relit que si le journal a grandi


def _events(task_id, limit=400, agent="claude"):
    f = _f(task_id, "jsonl")
    if not f.exists():
        return [], None
    size = f.stat().st_size
    hit = _parsed.get(task_id)
    if not hit or hit[0] != size:
        events, result = _parse(f, agent)
        hit = _parsed[task_id] = (size, events, result)
    return hit[1][-limit:], hit[2]


def _parse(f, agent="claude"):
    """Résumé lisible de la sortie de l'agent : (évènements, résultat ou None tant que ce n'est pas fini)."""
    from . import agents
    if not agent:  # commande : la fin de sa sortie, telle quelle
        with open(f, "rb") as fh:
            fh.seek(max(0, f.stat().st_size - 40_000))
            text = ANSI_RE.sub("", fh.read().decode("utf-8", "replace")).strip("\r\n")
        return ([{"k": "out", "t": text}] if text.strip() else []), None
    ag = agents.AGENTS.get(agent) or agents.AGENTS["claude"]
    with open(f, encoding="utf-8", errors="replace") as fh:
        return ag.parse_exec(fh)


def parse_claude(lines):
    """Sortie de `claude -p --output-format stream-json`."""
    events, result = [], None
    for line in lines:
        line = (line or "").strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            events.append({"k": "text", "t": line[:2000]})
            continue
        if not isinstance(e, dict):
            events.append({"k": "text", "t": line[:2000]})
            continue
        kind = e.get("type")
        if kind == "assistant":
            for block in (e.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text", "").strip():
                    events.append({"k": "text", "t": block["text"][:6000]})
                elif block.get("type") == "tool_use":
                    events.append({"k": "tool", "name": block.get("name", ""),
                                   "detail": tool_detail(block.get("input") or {}),
                                   **describe(block.get("name"), block.get("input"))})
        elif kind == "result":
            result = {"text": (e.get("result") or "")[:8000], "error": bool(e.get("is_error")),
                      "cost": e.get("total_cost_usd"), "turns": e.get("num_turns"),
                      "duration": (e.get("duration_ms") or 0) / 1000}
    return events[-400:], result


def tool_detail(inp):
    for key in ("file_path", "path", "command", "pattern", "url", "description", "query", "prompt"):
        v = inp.get(key)
        if isinstance(v, str) and v:
            return v.replace("\n", " ")[:200]
    return ""


def state(task_id, full=False):
    info = json.loads(_f(task_id, "json").read_text())
    info.setdefault("agent", "claude")  # tâches d'avant Codex
    code_f = _f(task_id, "code")
    running = not code_f.exists() and _running(task_id)
    info["running"] = running
    info["finished"] = None
    info["exit_code"] = None
    if code_f.exists():
        raw = code_f.read_text().strip()
        info["exit_code"] = int(raw) if raw.lstrip("-").isdigit() else raw
        info["finished"] = code_f.stat().st_mtime
    elif not running:
        info["exit_code"] = "interrompue"
        info["finished"] = info["started"]
    info["status"] = ("running" if running and not code_f.exists()
                      else "ok" if info["exit_code"] == 0 else "error")
    events, result = _events(task_id, 400 if full else 40, info["agent"])
    if result and result["error"] and info["status"] == "ok":
        info["status"] = "error"
    info["result"] = result
    last = next((e for e in reversed(events) if e["k"] in ("text", "tool", "out")), None)
    info["last"] = ("" if not last else f"{last['name']} {last['detail']}" if last["k"] == "tool"
                    else last["t"].rstrip().splitlines()[-1] if last["k"] == "out" else last["t"])[:200]
    if full:
        info["events"] = events
    return info


def list_tasks(slug=None, limit=20):
    out = []
    for f in sorted(task_dir().glob("*.json"), reverse=True):
        if not ID_RE.match(f.stem):
            continue
        if slug:
            try:
                if json.loads(f.read_text()).get("slug") != slug:
                    continue
            except ValueError:
                continue
        try:
            out.append(state(f.stem))
        except (ValueError, OSError):
            continue
        if len(out) >= limit:
            break
    return out


def stop(task_id):
    _f(task_id, "json")
    if _running(task_id):
        _tmux("kill-session", "-t", "=" + PREFIX + task_id)
        code_f = _f(task_id, "code")
        if not code_f.exists():
            code_f.write_text("arrêtée\n")


def delete(task_id):
    if _running(task_id):
        raise ApiError(_("Arrête la tâche avant de la supprimer"))
    _parsed.pop(task_id, None)
    for ext in ("json", "prompt", "jsonl", "code"):
        f = _f(task_id, ext)
        if f.exists():
            f.unlink()


def retry(task_id, trust=False):
    """Relance une tâche avec la même consigne et les mêmes permissions."""
    info = json.loads(_f(task_id, "json").read_text()) if _f(task_id, "json").exists() else None
    if not info:
        raise ApiError(_("Tâche inconnue"), 404)
    agent = info.get("agent") or "claude"
    mode = info.get("mode") or ("default" if agent == "claude" else "")
    return start(info["slug"], info["prompt"], mode, info.get("kind") or "", trust, agent, info.get("branch"),
                 info.get("model"), info.get("title") or "")


def clear_finished():
    n = 0
    for f in list(task_dir().glob("*.json")):
        if ID_RE.match(f.stem) and not _running(f.stem) and _f(f.stem, "code").exists():
            delete(f.stem)
            n += 1
    return n
