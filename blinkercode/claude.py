"""Sessions `claude remote-control` lancées dans tmux (une par projet : claude-<slug>)."""
import re
import shlex
import threading
import time
import unicodedata
from pathlib import Path

from . import config, legacy, prompts
from .i18n import _
from .util import ApiError, child_env, host_copy, log_activity, run, tmux_cmd, tmux_style, tmux_slug

PREFIX = "claude-"
MODES = {"default", "acceptEdits", "plan", "auto", "dontAsk"}
RC_ACTIVE_RE = re.compile(r"/rc active|Remote Control (?:is )?(?:active|connected|enabled)", re.I)
URL_RE = re.compile(r"https://claude\.ai/code[^\s'\"<>)\]│]*")
EXIT_RE = re.compile(r"\[(?:blinkercode|helmshell):fin code=(\d+)\]")
QUESTION_RE = re.compile(r"(\[y/N\]|\[Y/n\]|\(y/n\)|\(Y/n\)|\(y/N\))\s*$")


def tmux_name(slug):
    return PREFIX + tmux_slug(slug)


def _tmux(*args, timeout=10):
    try:
        return run(tmux_cmd(*args), timeout=timeout)
    except ApiError as e:  # serveur tmux de l'hôte absent : rien ne tourne
        return 1, str(e)


def running(slug):
    code, _x = _tmux("has-session", "-t", "=" + tmux_name(slug))
    return code == 0


def capture(slug, lines=400):
    code, out = _tmux("capture-pane", "-p", "-J", "-t", f"={tmux_name(slug)}:", "-S", f"-{lines}")
    return out if code == 0 else ""


def _env(slug, key):
    code, out = _tmux("show-environment", "-t", "=" + tmux_name(slug), key)
    if code != 0 or "=" not in out:  # session ouverte avant le changement de nom
        code, out = _tmux("show-environment", "-t", "=" + tmux_name(slug), legacy.old_key(key))
    if code == 0 and "=" in out:
        return out.split("=", 1)[1]
    return ""


def _created(slug):
    code, out = _tmux("display-message", "-p", "-t", f"={tmux_name(slug)}:", "#{session_created}")
    try:
        return int(out) if code == 0 else 0
    except ValueError:
        return 0


def parse(output):
    lines = [l.rstrip() for l in output.splitlines()]
    while lines and not lines[-1].strip():
        lines.pop()
    urls = URL_RE.findall(output)
    m = EXIT_RE.search(output)
    last = lines[-1] if lines else ""
    question = ""
    if QUESTION_RE.search(last):
        question = prompts.visible(last.strip())  # part aussi dans les notifications, avec Oui et Non
    if m:
        phase = "exited"
    elif question:
        phase = "question"
    elif urls:
        phase = "ready"
    else:
        phase = "starting"
    return {"phase": phase, "url": urls[-1].rstrip(".,") if urls else "",
            "question": question, "exit_code": int(m.group(1)) if m else None}


def state(slug, light=False):
    """État d'une session. `light` = sans la sortie complète (pour les listes)."""
    if not running(slug):
        return {"running": False}
    out = capture(slug, 200 if light else 400)
    info = parse(out)
    started = _created(slug)
    # Sans lien affiché ni question en attente après quelques secondes : la session tourne.
    if info["phase"] == "starting" and started and time.time() - started > 12:
        info["phase"] = "running"
    info.update({"running": True, "tmux": tmux_name(slug), "started": started,
                 "mode": _env(slug, "BLINKERCODE_MODE"), "spawn": _env(slug, "BLINKERCODE_SPAWN") or "same-dir"})
    if not light:
        tail = [l for l in out.splitlines()]
        while tail and not tail[-1].strip():
            tail.pop()
        info["output"] = "\n".join(tail[-60:])
    return info


def list_sessions():
    code, out = _tmux("list-sessions", "-F", "#{session_name}")
    if code != 0:
        return []
    from . import projects
    root = projects.root()
    sessions = []
    for name in out.splitlines():
        if not name.startswith(PREFIX):
            continue
        # retrouve le slug du projet correspondant
        slug = None
        for p in root.iterdir():
            if p.is_dir() and tmux_name(p.name) == name:
                slug = p.name
                break
        if not slug:
            continue
        st = state(slug, light=True)
        meta = config.project_meta(slug)
        st.update({"slug": slug, "name": meta.get("name") or slug, "path": str(root / slug)})
        sessions.append(st)
    return sessions


SPAWN_MODES = {"same-dir", "worktree"}


def start(slug, mode, cont=False, spawn=None):
    from . import projects
    p = projects.project_dir(slug)
    if mode not in MODES:
        raise ApiError(_("Mode de permission inconnu"))
    name = tmux_name(slug)
    if running(slug):
        st = parse(capture(slug))
        if st["phase"] != "exited":
            raise ApiError(_("Une session Claude tourne déjà pour ce projet"))
        _tmux("kill-session", "-t", "=" + name)
    meta = config.project_meta(slug)
    cmd = [config.get("claude_bin"), "remote-control", "--name", meta.get("name") or slug,
           "--permission-mode", mode]
    if cont and _has_conversation(p):
        cmd.append("--continue")
    if spawn and spawn != "same-dir":
        if spawn not in SPAWN_MODES:
            raise ApiError(_("Mode de lancement inconnu"))
        if not (p / ".git").exists():
            raise ApiError(_("Les copies de travail (worktrees) demandent un dépôt Git"))
        cmd += ["--spawn", spawn]
    # Quand Claude s'arrête, on garde la fenêtre ouverte pour pouvoir lire l'erreur.
    shell = (f"{shlex.join(cmd)}; code=$?; echo; echo \"[blinkercode:fin code=$code]\"; "
             "exec sleep 86400")
    env = child_env()
    code, out = run(tmux_cmd("new-session", "-d", "-s", name, "-x", "200", "-y", "50", "-c", str(p),
                     "-e", f"PATH={env['PATH']}", "-e", f"BLINKERCODE_MODE={mode}", "-e", f"BLINKERCODE_SPAWN={spawn or 'same-dir'}",
                     "bash", "-lc", shell), timeout=15)
    if code != 0:
        raise ApiError(_("Impossible de lancer tmux : {error}", error=out))
    log_activity(_("Session Remote Control démarrée sur {name}", name=meta.get("name") or slug), "claude", slug)
    time.sleep(0.6)
    return state(slug)


def stop(slug):
    if not running(slug):
        return
    name = tmux_name(slug)
    _tmux("send-keys", "-t", f"={name}:", "C-c")
    for _i in range(10):
        time.sleep(0.25)
        if parse(capture(slug))["phase"] == "exited":
            break
    _tmux("kill-session", "-t", "=" + name)
    meta = config.project_meta(slug)
    log_activity(_("Session Claude arrêtée sur {name}", name=meta.get("name") or slug), "stop", slug)


ALLOWED_KEYS = {"Enter", "C-c", "Escape", "Up", "Down", "Tab"}


def send(slug, text=None, key=None):
    if not running(slug):
        raise ApiError(_("Aucune session en cours"), 404)
    target = f"={tmux_name(slug)}:"
    if text:
        if len(text) > 2000:
            raise ApiError(_("Texte trop long"))
        _tmux("send-keys", "-t", target, "-l", "--", text)
    if key:
        if key not in ALLOWED_KEYS:
            raise ApiError(_("Touche non autorisée"))
        _tmux("send-keys", "-t", target, key)
    time.sleep(0.4)
    return state(slug)


# --- Session interactive « du dépôt » ------------------------------------------
# Une session tmux nommée comme le dossier du projet, avec `claude` lancé dedans en mode
# interactif. On peut s'y attacher depuis l'onglet Claude (ou en SSH) et activer Remote
# Control à la volée avec la commande /remote-control.
#
# Les autres agents du registre (Codex, Antigravity) ont chacun leur session par projet, à côté :
# « codex-<projet> », « agy-<projet> » (« …@<branche> » pour la copie d'une branche). Les fonctions repo_*
# prennent `agent="claude"` (défaut) ou l'identifiant d'un autre agent. Leur état (travaille, attend une
# validation) est lu à l'écran du TUI ; Remote Control pour ceux qui l'ont (Antigravity : /remote-control,
# lien antigravity.google.com relevé à l'écran), pas pour Codex.

SHELLS = {"bash", "zsh", "sh", "dash", "fish", "-bash", "-zsh", "login"}


def _registry():
    from . import agents
    return agents.AGENTS


REPO_AGENTS = tuple(_registry())
RESERVED = ("claude-", "tache-", "blinkercode-", "helmshell-") + tuple(a.tmux_prefix for a in _registry().values() if a.tmux_prefix)


def _agent_id(agent):
    agent = agent or "claude"
    if agent not in REPO_AGENTS:
        raise ApiError(_("Agent inconnu"))
    return agent


def _label(agent):
    return _registry()[agent].short


def repo_session(slug, agent="claude"):
    name = tmux_slug(slug)
    agent = _agent_id(agent)
    if agent != "claude":
        return _registry()[agent].tmux_prefix + name
    # Préfixes réservés aux sessions de BlinkerCode : « claude-x » devient « depot-claude-x », et un projet
    # appelé « depot-… » prend aussi le préfixe (sinon les deux auraient la même session).
    return "depot-" + name if name.startswith(RESERVED + ("depot-",)) else name


def _where(slug, branch=None, agent="claude"):
    """(session tmux, dossier, nom affiché) : dossier principal, ou copie de travail d'une branche."""
    from . import branches, projects
    p = projects.project_dir(slug)
    label = config.project_meta(slug).get("name") or slug
    base = repo_session(slug, agent)
    if not branch:
        return base, p, label
    return f"{base}@{branches.safe(branch)}", branches.path_of(slug, branch), f"{label} · {branch}"


def _bridge(name, pane_id, since):
    """Fiche que Claude écrit pour chaque session (~/.claude/sessions/<pid>.json).

    On y trouve la session tmux qui l'héberge (« Atlas:@12.%12 ») et, quand Remote Control
    est actif, son identifiant distant (bridgeSessionId) : de quoi refaire le lien claude.ai
    sans rien taper dans le terminal.
    """
    import json
    best = None
    try:
        files = list((config.HOME / ".claude" / "sessions").glob("*.json"))
    except OSError:
        return None
    for f in files:
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        where = str(d.get("tmux") or "")
        if not where.startswith(name + ":") or (pane_id and not where.endswith("." + pane_id)):
            continue
        started = (d.get("startedAt") or 0) / 1000
        if started + 5 < since:  # fiche d'une session tmux précédente du même nom
            continue
        if not best or started > (best.get("startedAt") or 0) / 1000:
            best = d
    return best


def _pane(name, fmt):
    code, out = _tmux("display-message", "-p", "-t", f"={name}:", fmt)
    return out if code == 0 else ""


_last = {}  # session tmux -> dernière conversation vue dedans : l'agent la retire de ses fiches en se fermant


def keep_last(name, sid):
    """Retient la conversation ouverte dans la session, pour la montrer et la reprendre une fois l'agent fermé."""
    if sid and _last.get(name) != sid:
        _last[name] = sid
        _tmux("set-environment", "-t", "=" + name, "BLINKERCODE_LAST", sid)  # survit à un redémarrage de BlinkerCode


def last_of(name):
    return _last.get(name) or _session_env(name, "BLINKERCODE_LAST")


def repo_state(slug, branch=None, agent="claude"):
    """État de la session du dépôt. `claude` (nom historique) = l'agent tourne au premier plan, comme `alive`."""
    agent = _agent_id(agent)
    name = _where(slug, branch, agent)[0]
    if _tmux("has-session", "-t", "=" + name)[0] != 0:
        return {"exists": False, "name": name, "claude": False, "alive": False, "url": "", "rc": False,
                "branch": branch, "agent": agent}
    cmd = _pane(name, "#{pane_current_command}")
    try:
        created = int(_pane(name, "#{session_created}") or 0)
    except ValueError:
        created = 0
    # L'agent tourne au premier plan du volet (le shell lui laisse le terminal : contrôle de tâches)
    alive = bool(cmd) and cmd not in SHELLS
    if agent != "claude":
        # État lu à l'écran du TUI (travaille, attend une validation, au repos), contexte lu dans sa session
        ag = _registry()[agent]
        path = _where(slug, branch, agent)[1]
        status, question, under = "", "", ""
        if alive:
            code, out = _tmux("capture-pane", "-p", "-J", "-t", f"={name}:")
            status, question = ag.live_status(path, created - 5, out if code == 0 else "")
            if agent == "codex" and status in ("busy", "idle"):
                # Codex pose ses questions sans s'arrêter : il t'attend, même si son écran dit qu'il travaille
                from . import codex, forms
                f = codex.current_session(path, created - 5)
                form = forms.asked(f) if f else None
                if form:
                    under, status, question = status, "waiting", form["questions"][0]["question"][:300]
        ctx = ag.session_context(path, created - 5) if alive else None
        url, rc = _other_rc(ag, name, alive)
        return {"exists": True, "name": name, "branch": branch, "agent": agent, "claude": alive, "alive": alive,
                "command": cmd, "created": created, "url": url, "rc": rc, "status": status,
                "question": prompts.visible(question), "since": 0, "context": ctx, "under": under}
    code, out = _tmux("capture-pane", "-p", "-J", "-t", f"={name}:", "-S", "-2000")
    urls = URL_RE.findall(out if code == 0 else "")
    text = out if code == 0 else ""
    url = urls[-1].rstrip(".,") if urls and alive else ""
    info = _bridge(name, _pane(name, "#{pane_id}"), created) if alive else None
    keep_last(name, str((info or {}).get("sessionId") or ""))
    if info and info.get("bridgeSessionId"):
        url = "https://claude.ai/code/" + info["bridgeSessionId"]
    # Le lien disparaît de l'écran quand Claude referme son panneau : on le garde dans la session.
    saved = _session_env(name, "BLINKERCODE_RC_URL")
    if url and url != saved:
        _tmux("set-environment", "-t", "=" + name, "BLINKERCODE_RC_URL", url)
    elif not url and alive:
        url = saved
    return {"exists": True, "name": name, "branch": branch, "agent": agent, "claude": alive, "alive": alive,
            "command": cmd, "created": created,
            "url": url, "rc": alive and bool(url or RC_ACTIVE_RE.search(text[-6000:])),
            "status": (info or {}).get("status", "") if alive else "",
            "since": ((info or {}).get("statusUpdatedAt") or 0) / 1000, "sid": str((info or {}).get("sessionId") or ""),
            "context": _context(info) if alive else None}


def _other_rc(ag, name, alive):
    """(lien, actif) du Remote Control d'un autre agent : dernier message à l'écran, sinon celui gardé dans la
    session (le message finit par sortir de l'historique du terminal)."""
    if not ag.remote_control or not alive:
        return "", False
    code, out = _tmux("capture-pane", "-p", "-J", "-t", f"={name}:", "-S", "-2000")
    url, on = ag.rc_state(out if code == 0 else "")
    saved = _session_env(name, "BLINKERCODE_RC_URL")
    if on is None:
        return saved, bool(saved)
    if not on:
        if saved:
            for k in ("BLINKERCODE_RC_URL", "HELMSHELL_RC_URL"):
                _tmux("set-environment", "-t", "=" + name, "-u", k)
        return "", False
    url = url or saved or ag.rc_home
    if url != saved:
        _tmux("set-environment", "-t", "=" + name, "BLINKERCODE_RC_URL", url)
    return url, True


def _context(info):
    from . import usage
    return usage.session_context((info or {}).get("sessionId"))


def _session_env(name, key):
    code, out = _tmux("show-environment", "-t", "=" + name, key)
    if code != 0 or "=" not in out:  # session ouverte avant le changement de nom
        code, out = _tmux("show-environment", "-t", "=" + name, legacy.old_key(key))
    return out.split("=", 1)[1] if code == 0 and "=" in out else ""


STATUSLINE = Path(__file__).resolve().parent / "statusline.py"
FORM_HOOK = Path(__file__).resolve().parent / "form_hook.py"


def _has_conversation(path):
    d = config.HOME / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9-]", "-", str(path))
    try:
        return any(d.glob("*.jsonl"))
    except OSError:
        return False


EFFORTS = ["low", "medium", "high", "xhigh", "max"]
FAMILIES = ("fable", "opus", "sonnet", "haiku")
# Versions actives fin 2026 ; Claude Code en annonce d'autres au fil du temps (voir models)
VERSIONS = ("claude-fable-5-2", "claude-fable-5-1", "claude-fable-5", "claude-opus-5-6", "claude-opus-5-5", "claude-opus-5",
            "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-5-6", "claude-sonnet-5-5", "claude-sonnet-5",
            "claude-sonnet-4-6", "claude-haiku-5-5", "claude-haiku-4-5-20251001")
VERSION_RE = re.compile(r"claude-(fable|opus|sonnet|haiku)-(\d{1,2})(?:-(\d{1,2}))?(?:-(\d{8}))?")
_models = {"key": None, "list": []}


def models():
    """Chaque famille : sa dernière version (alias de Claude Code), puis chaque version précise, la plus récente d'abord."""
    import json
    f = config.HOME / ".claude.json"
    try:
        key = f.stat().st_mtime_ns
    except OSError:
        key = 0
    if _models["key"] == key:
        return _models["list"]
    ids = set(VERSIONS)
    try:
        ids |= set(json.loads(f.read_text()).get("additionalModelCostsCache") or {})  # modèles sortis depuis
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    found = {}
    for i in sorted(ids):
        m = VERSION_RE.fullmatch(str(i))
        v = m and (int(m[2]), int(m[3] or 0))
        if m and v >= (4, 6) or i in VERSIONS:  # avant : retirées, ou sur le point de l'être
            found[(m[1], v)] = i
    out = []
    for fam in FAMILIES:
        name = fam.capitalize()
        out.append({"id": fam, "label": name, "group": name, "latest": True, "efforts": EFFORTS})
        for (_f, v), i in sorted((x for x in found.items() if x[0][0] == fam), reverse=True):
            efforts = EFFORTS if v >= (4, 7) else ["low", "medium", "high", "max"] if v == (4, 6) else []
            out.append({"id": i, "label": f"{name} {v[0]}" + (f".{v[1]}" if v[1] else ""), "group": name, "efforts": efforts})
    _models.update(key=key, list=out)
    return out


def model_flags(model):
    from .agents import split_model
    name, effort = split_model(model)
    return (["--model", name] if name else []) + (["--effort", effort] if effort else [])


def _claude_cmd(slug, rc=False, mode=None, cont=False, branch=None, model=None):
    import json
    # Nom de la session (liste /resume, claude.ai, app mobile) : celui du projet, ex. « Atlas » ou « Atlas · ma-branche »
    label = _where(slug, branch)[2]
    cmd = [config.get("claude_bin"), "--name", label,
           "--permission-mode", mode or config.get("default_mode") or "default"]
    if cont and _has_conversation(_where(slug, branch)[1]):
        # Sans conversation passée dans ce dossier, --continue ferait échouer le lancement
        cmd.append("--continue")
    cmd += model_flags(model)
    # Ligne d'état de BlinkerCode : elle relève le contexte et les limites du forfait pour la page d'accueil
    settings = {"statusLine": {"type": "command", "command": f"python3 {shlex.quote(str(host_copy(STATUSLINE)))}"},
                # Questions à choix de Claude, gardées pour les présenter dans l'application (forms.py)
                "hooks": {"PreToolUse": [{"matcher": "AskUserQuestion", "hooks": [
                    {"type": "command", "command": f"python3 {shlex.quote(str(host_copy(FORM_HOOK)))}", "timeout": 5}]}]}}
    if rc:
        cmd += ["--remote-control", label]
    else:
        # Remote Control seulement sur demande (bouton), même si ~/.claude/settings.json l'active au démarrage
        settings["remoteControlAtStartup"] = False
    from . import delegate
    cmd += delegate.claude_flags(slug, branch)
    cmd += ["--settings", json.dumps(settings, separators=(",", ":"))]
    return cmd


def _other_cmd(slug, agent, mode=None, cont=False, branch=None, resume_id=None, rc=False, model=None):
    """Commande du TUI d'un agent autre que Claude (Codex, Antigravity)."""
    from . import agents
    ag = agents.require(agent)
    cmd = ag.interactive_cmd(_where(slug, branch, agent)[1], mode, cont, resume_id, rc and ag.remote_control, model)
    if agent == "codex":
        from . import delegate
        cmd += delegate.codex_flags(slug, branch)
    return cmd


def _agent_cmd(slug, agent="claude", rc=False, mode=None, cont=False, branch=None, model=None):
    from . import skills
    skills.sync_quiet(slug, _where(slug, branch, agent)[1])
    if agent != "claude":
        return _other_cmd(slug, agent, mode, cont, branch, rc=rc, model=model)
    return _claude_cmd(slug, rc, mode, cont, branch, model)


def _remember(name, mode=None, model=None):
    """Options du lancement, gardées dans la session tmux : reprises quand on change de modèle."""
    for key, v in (("BLINKERCODE_MODE", mode), ("BLINKERCODE_MODEL", model)):
        _tmux("set-environment", "-t", "=" + name, *([key, v] if v else ["-u", key]))


def _type(name, cmd):
    """Tape la commande dans le shell de la session puis Entrée."""
    # Un retour à la ligne ou Ctrl+C dans un nom de projet sortirait des guillemets et lancerait autre chose
    _tmux("send-keys", "-t", f"={name}:", "-l", "--", shlex.join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(x)) for x in cmd))
    _tmux("send-keys", "-t", f"={name}:", "Enter")


def _relaunch(name, agent, cmd):
    """Relance l'agent dans une session restée sur le shell. Le lien Remote Control de la session précédente ne
    vaut plus ; pour les agents dont on lit l'état Remote Control à l'écran, on efface aussi le terminal."""
    for k in ("BLINKERCODE_RC_URL", "HELMSHELL_RC_URL"):
        _tmux("set-environment", "-t", "=" + name, "-u", k)
    if agent != "claude" and _registry()[agent].remote_control:
        _tmux("send-keys", "-R", "-t", f"={name}:")
        _tmux("clear-history", "-t", f"={name}:")
    _type(name, cmd)


def _new_shell(slug, branch=None, agent="claude"):
    """Session tmux sur le shell du projet (ou de la copie de la branche). Renvoie son nom."""
    name, p, _x = _where(slug, branch, agent)
    env = child_env()
    args = ["new-session", "-d", "-s", name, "-x", "200", "-y", "50", "-c", str(p), "-e", f"PATH={env['PATH']}",
            "-e", f"BLINKERCODE_AGENT={agent}"]
    if agent == "antigravity":  # lu par l'outil de délégation, s'il a été ajouté aux réglages d'agy
        from . import delegate
        args += ["-e", f"BLINKERCODE_DELEGATE={delegate.session_file(slug, agent, branch)}"]
    if branch:
        args += ["-e", f"BLINKERCODE_BRANCH={branch}"]
    code, out = run(tmux_cmd(*args), timeout=15)
    if code != 0:
        raise ApiError(_("Impossible de lancer tmux : {error}", error=out))
    _last.pop(name, None)
    tmux_style()
    return name


def repo_ensure(slug, rc=False, mode=None, cont=False, branch=None, agent="claude", model=None):
    """Crée la session (avec l'agent dedans) si elle n'existe pas. Renvoie son nom."""
    agent = _agent_id(agent)
    name, _x, label = _where(slug, branch, agent)
    if _tmux("has-session", "-t", "=" + name)[0] == 0:
        return name
    cmd = _agent_cmd(slug, agent, rc, mode, cont, branch, model)  # avant la session : Codex absent -> erreur claire
    # Shell interactif normal, puis l'agent tapé dedans : quand il se termine on retrouve
    # le shell du projet (et la commande dans l'historique), et tmux voit l'agent au premier plan.
    _new_shell(slug, branch, agent)
    _remember(name, mode, model)
    _type(name, cmd)
    if agent != "claude" and rc and _registry()[agent].remote_control:
        log_activity(_("{agent} lancé dans tmux « {name} » ({label}) avec Remote Control", agent=_label(agent),
                       name=name, label=label), "claude", slug)
    elif agent != "claude":
        log_activity(_("{agent} lancé dans tmux « {name} » ({label})", agent=_label(agent), name=name, label=label),
                     "claude", slug)
    elif rc:
        log_activity(_("Claude lancé dans tmux « {name} » ({label}) avec Remote Control", name=name, label=label),
                     "claude", slug)
    else:
        log_activity(_("Claude lancé dans tmux « {name} » ({label})", name=name, label=label), "claude", slug)
    return name


def repo_open(slug, mode=None, cont=False, rc=False, branch=None, agent="claude", model=None):
    """Ouvre l'agent dans la session du dépôt avec les options choisies (fenêtre « Lancer Claude »)."""
    from . import agents
    agent = _agent_id(agent)
    if mode:
        agents.check_mode(agent, mode)
    model = agents.check_model(agent, model)
    st = repo_state(slug, branch, agent)
    if st["exists"] and st["alive"]:
        if branch:
            raise ApiError(_("{agent} est déjà ouvert sur la branche {branch}", agent=_label(agent), branch=branch))
        raise ApiError(_("{agent} est déjà ouvert dans ce projet", agent=_label(agent)))
    if st["exists"]:
        # Session tmux restée sur le shell : on y relance l'agent
        _remember(st["name"], mode, model)
        _relaunch(st["name"], agent, _agent_cmd(slug, agent, rc, mode, cont, branch, model))
    else:
        repo_ensure(slug, rc, mode, cont, branch, agent, model)
    time.sleep(0.8)
    return repo_state(slug, branch, agent)


def repo_remote_control(slug, branch=None, agent="claude"):
    """Active Remote Control dans la session du dépôt (la crée ou relance l'agent au besoin)."""
    agent = _agent_id(agent)
    ag = _registry()[agent]
    if not ag.remote_control:
        raise ApiError(_("{agent} n'a pas de Remote Control", agent=_label(agent)))
    st = repo_state(slug, branch, agent)
    name = st["name"]
    if not st["exists"]:
        repo_ensure(slug, rc=True, branch=branch, agent=agent)
    elif not st["claude"]:
        _relaunch(name, agent, _agent_cmd(slug, agent, rc=True, branch=branch))
    elif agent != "claude":
        # agy annonce « Remote control on » et le lien sous la commande
        _tmux("send-keys", "-t", f"={name}:", "-l", "/remote-control")
        time.sleep(0.5)  # laisse l'autocomplétion des commandes s'afficher
        _tmux("send-keys", "-t", f"={name}:", "Enter")
        for _i in range(16):
            time.sleep(0.5)
            code, out = _tmux("capture-pane", "-p", "-J", "-t", f"={name}:")
            if code == 0 and ag.rc_state(out)[1]:
                break
        return repo_state(slug, branch, agent)
    else:
        _tmux("send-keys", "-t", f"={name}:", "-l", "/remote-control")
        time.sleep(0.4)  # laisse l'autocomplétion des commandes s'afficher
        _tmux("send-keys", "-t", f"={name}:", "Enter")
        # Claude affiche le lien dans un panneau : on le relève puis on referme le panneau.
        for _i in range(12):
            time.sleep(0.5)
            code, out = _tmux("capture-pane", "-p", "-J", "-t", f"={name}:")
            if code == 0 and URL_RE.search(out):
                st = repo_state(slug, branch)
                if "Esc to close" in out:
                    _tmux("send-keys", "-t", f"={name}:", "Escape")
                return st
    time.sleep(1.2)
    return repo_state(slug, branch, agent)


def repo_settings(slug, model=None, mode=None, branch=None, agent="claude"):
    """Change de modèle ou de mode dans la session ouverte (None : inchangé) : l'agent est relancé dans le même
    terminal, sur la même conversation. (/model garderait ce choix pour toutes les sessions suivantes.)"""
    from . import agents, chat
    agent = _agent_id(agent)
    if model is not None:
        model = agents.check_model(agent, model)
    if mode is not None:
        mode = agents.check_mode(agent, mode)
    st = repo_state(slug, branch, agent)
    if not st["exists"] or not st["alive"]:
        raise ApiError(_("Aucune session ouverte pour ce projet"), 404)
    now = chat.state(slug, branch, agent)
    if now["status"] not in ("idle", ""):
        raise ApiError(_("Attends que {agent} ait fini pour changer de mode ou de modèle", agent=_label(agent)), 409)
    name = st["name"]
    mode = mode or now["mode"] or _session_env(name, "BLINKERCODE_MODE") or None
    if model is None:
        model = _session_env(name, "BLINKERCODE_MODEL") or None
    sid = now["id"] if any(m["role"] == "user" for m in now["messages"] or []) else None
    if agent != "claude":
        cmd = _other_cmd(slug, agent, mode, False, branch, sid, st["rc"], model)
    else:
        cmd = _claude_cmd(slug, st["rc"], mode, False, branch, model)
        if sid:
            cmd[1:1] = ["--resume", sid]
    # Le volet repart sur un shell neuf ; la session tmux et les terminaux ouverts dessus restent
    code, out = _tmux("respawn-pane", "-k", "-t", f"={name}:", "-c", str(_where(slug, branch, agent)[1]))
    if code != 0:
        raise ApiError(_("Impossible de relancer l'agent : {error}", error=out))
    _tmux("clear-history", "-t", f"={name}:")
    _remember(name, mode, model)
    _relaunch(name, agent, cmd)
    time.sleep(0.8)
    return repo_state(slug, branch, agent)


def repo_restart(slug, branch=None, agent="claude"):
    """Relance l'agent dans la session (après une sortie) sans toucher au reste."""
    agent = _agent_id(agent)
    st = repo_state(slug, branch, agent)
    if not st["exists"]:
        repo_ensure(slug, branch=branch, agent=agent)
    elif not st["alive"]:
        model = _session_env(st["name"], "BLINKERCODE_MODEL") or None
        _remember(st["name"], None, model)
        _relaunch(st["name"], agent, _agent_cmd(slug, agent, branch=branch, model=model))
    time.sleep(0.6)
    return repo_state(slug, branch, agent)


BOX_RE = re.compile(r"^[\s─━│┃╭╮╰╯┌┐└┘├┤┬┴┼═║▔▁▏▕▎▐▌█▛▜▝▘▗▖▀▄]*$")


RULE_RE = re.compile(r"^[─━═▔▁╌╍┄┅┈┉]{10,}")  # trait collé au bord gauche : jamais le texte d'une commande
PANEL_RE = re.compile(r"(?<=[ │])\d+ files? changed(?: [+-]\d+)*(?= {2}| ?$)")


def _cells(line):
    """La ligne case par case : un caractère large en occupe deux, un accent combiné aucune."""
    out = []
    for c in line:
        if unicodedata.combining(c) or c in "\u200d\ufe0f":
            if out:
                out[-1] += c
        else:
            out += [c, ""] if unicodedata.east_asian_width(c) in "WF" else [c]
    return out


def without_panel(screen, width=0):
    """L'écran sans la liste des fichiers modifiés que Claude affiche à droite : elle se mêlerait à ses questions.
    Retirée seulement si tout le cadre est là (croix et traits collés au bord droit, colonne vide ou « │ » à gauche) : un
    texte qui l'imiterait ne doit pas pouvoir cacher une partie d'une commande à approuver.
    `width` : largeur du terminal. Sans elle, le bord est déduit des lignes, dont la longueur varie : tmux ne rend pas les
    cases jamais écrites, et colle parfois deux lignes."""
    lines = (screen or "").split("\n")
    if width:
        lines = [part for ln in lines for part in _cut(ln, width)]
    found = [(i, m.start()) for i, ln in enumerate(lines) for m in PANEL_RE.finditer(ln)]
    if not found:
        return screen
    rows = [_cells(ln) for ln in lines]
    right = (width or max(map(len, rows))) - 1
    rows = [r + [" "] * (right + 1 - len(r)) for r in rows]
    for i, at in found:
        left = len(_cells(lines[i][:at]))
        edge = "│" if rows[i][left - 1] == "│" else " "
        side = [r[left - 1] == edge for r in rows]
        top = end = i  # la colonne de gauche suit le panneau jusqu'au premier trait qui traverse l'écran, ou jusqu'au bord
        while top and side[top - 1]:
            top -= 1
        while end < len(rows) and side[end]:
            end += 1
        # Titre écrit sous un trait qui passe dans la colonne du panneau : il est dans la question, c'est une imitation
        if any((m := RULE_RE.match(ln)) and m.end() >= left for ln in lines[:i]):
            continue
        cross = [n for n in (i, i - 1) if n >= top and rows[n][right - 1:] == ["✕", " "]]
        if cross and any(set(r[left:right]) == {"─"} for r in rows[i:end]):
            return "\n".join("".join(r[:left - 1]).rstrip() if cross[0] <= n < end else lines[n] for n, r in enumerate(rows))
    return screen


def _cut(line, width):
    """Lignes collées par tmux, séparées à la largeur du terminal."""
    cells = _cells(line)
    return ["".join(cells[k:k + width]) for k in range(0, len(cells), width)] or [line]


def screen_of(name):
    """Écran de la session, sans le panneau des fichiers modifiés ; None si elle ne répond pas."""
    target = f"={name}:"
    code, out = _tmux("display-message", "-p", "-t", target, "#{pane_width}", ";", "capture-pane", "-p", "-J", "-t", target)
    if code != 0:
        return None
    width, _sep, screen = out.partition("\n")
    return without_panel(screen, int(width) if width.strip().isdigit() else 0)


def preview(slug, lines=8, branch=None, name=None, agent="claude"):
    """Dernières lignes utiles du terminal (sans les cadres de l'interface de l'agent)."""
    out = screen_of(name or _where(slug, branch, agent)[0])
    if out is None:
        return ""
    keep = [l.rstrip() for l in out.splitlines() if l.strip() and not BOX_RE.match(l)]
    return "\n".join((["…"] if len(keep) > lines else []) + [l if len(l) <= 240 else l[:240] + "…" for l in keep[-lines:]])


def repo_key(slug, branch=None, agent="claude"):
    """Clé unique d'une session du dépôt : « projet », « projet@branche » ; « codex:… », « antigravity:… » pour
    les autres agents."""
    key = f"{slug}@{branch}" if branch else slug
    return key if (agent or "claude") == "claude" else f"{agent}:{key}"


def list_repo_sessions(with_preview=False, agent=None):
    """Sessions « dépôt » ouvertes, de tous les agents (`agent` pour n'en garder qu'un)."""
    code, out = _tmux("list-sessions", "-F", "#{session_name}")
    if code != 0:
        return []
    names = set(out.splitlines())
    wanted = (_agent_id(agent),) if agent else REPO_AGENTS
    from . import chat, projects
    items = []
    for slug in sorted(projects.slugs(), key=str.lower):
        meta = config.project_meta(slug)
        for ag in wanted:
            base = repo_session(slug, ag)
            # Dossier principal puis copies des branches (« Atlas@ma-branche », branche notée dans la session)
            found = [None] if base in names else []
            found += [b for n in sorted(names) if n.startswith(base + "@") and (b := _session_env(n, "BLINKERCODE_BRANCH"))]
            for branch in found:
                try:
                    st = repo_state(slug, branch, ag)
                    path = _where(slug, branch, ag)[1]
                except ApiError:  # copie supprimée entre-temps
                    continue
                if not st["exists"]:
                    continue
                item = {"title": chat.own_title(slug, branch, ag, st), "id": st.get("sid", ""), "slug": slug, "branch": branch, "key": repo_key(slug, branch, ag), "agent": ag,
                        "name": (meta.get("name") or slug) + (f" · {branch}" if branch else ""),
                        "path": str(path), "tmux": st["name"],
                        "started": st.get("created", 0), "claude": st["claude"], "alive": st["alive"],
                        "rc": st["rc"], "url": st["url"],
                        "status": st.get("status", ""), "since": st.get("since", 0),
                        "question": st.get("question", "")}
                if with_preview:
                    item["preview"] = preview(slug, name=st["name"])
                items.append(item)
    return items


MAX_TEXT = 20_000
MAX_TYPED = 4_000
# Caractères de contrôle, et marques invisibles de sens d'écriture (numéro copié d'un contact, chemin copié de Windows) :
# Claude Code retire ces dernières puis attend un second Entrée, le message resterait dans la saisie.
CONTROL_RE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_typing, _typing_lock = {}, threading.Lock()


def typing(name):
    """Verrou de frappe d'une session : une seule réponse ou un seul message à la fois (téléphone et web ensemble)."""
    with _typing_lock:
        return _typing.setdefault(name, threading.RLock())


def _write_message(name, text):
    """Écrit un message puis Entrée. Tapé ligne par ligne (Ctrl+J : retour à la ligne sans envoi dans les trois agents) :
    un collage serait présenté à l'agent comme un texte venu d'ailleurs. Seuls les très longs messages sont collés."""
    target = f"={name}:"
    if len(text) <= MAX_TYPED and text.count("\n") <= 60:
        for i, line in enumerate(text.split("\n")):
            if i:
                _tmux("send-keys", "-t", target, "C-j")
            for at in range(0, len(line), 400):
                _tmux("send-keys", "-t", target, "-l", "--", line[at:at + 400])
                time.sleep(0.03)
        time.sleep(0.2)
    else:
        import secrets
        buf = "blinkercode-" + secrets.token_hex(4)
        code, out = run(tmux_cmd("load-buffer", "-b", buf, "-"), timeout=10, input=text)
        if code == 0:
            code, out = _tmux("paste-buffer", "-p", "-r", "-d", "-b", buf, "-t", target)
        if code != 0:
            raise ApiError(_("Impossible d'envoyer le message : {error}", error=out))
        time.sleep(0.5 + len(text) / 20_000)
    _tmux("send-keys", "-t", target, "Enter")


def _refused(name, cmd):
    """Une commande que Codex ne connaît pas reste dans sa zone de saisie et se collerait au message suivant : on l'efface et on le dit."""
    for _i in range(6):
        time.sleep(0.25)
        code, out = _tmux("capture-pane", "-p", "-t", f"={name}:")
        rows = [x.rstrip() for x in out.splitlines() if x.strip()] if code == 0 else []
        if f"Unrecognized command '{cmd}'" in out and any(x.startswith(f"› {cmd}") for x in rows[-5:]):
            for key in ("C-e", "C-u"):
                _tmux("send-keys", "-t", f"={name}:", key)
            raise ApiError(_("Codex ne connaît pas la commande {cmd}", cmd=cmd))


def repo_send(slug, text=None, key=None, branch=None, agent="claude"):
    """Tape du texte (puis Entrée) ou une touche dans la session du dépôt."""
    agent = _agent_id(agent)
    name = _where(slug, branch, agent)[0]
    if _tmux("has-session", "-t", "=" + name)[0] != 0:
        raise ApiError(_("Aucune session ouverte pour ce projet"), 404)
    if text:
        # Sans caractères de contrôle : une séquence d'échappement collée serait lue comme des touches
        text = CONTROL_RE.sub("", str(text).replace("\r\n", "\n").replace("\r", "\n")).strip()
        if len(text) > MAX_TEXT:
            raise ApiError(_("Message trop long ({n} caractères au plus)", n=MAX_TEXT))
        if text:
            from . import skills
            text = skills.spoken(agent, text, _where(slug, branch, agent)[1])
            with typing(name):
                _write_message(name, text)
                if agent == "codex" and text.startswith("/"):
                    _refused(name, text.split()[0])
    if key:
        if key not in ALLOWED_KEYS:
            raise ApiError(_("Touche non autorisée"))
        with typing(name):
            _tmux("send-keys", "-t", f"={name}:", key)
    time.sleep(0.3)
    return repo_state(slug, branch, agent)


UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def repo_resume(slug, sid, agent="claude", model=None, branch=None):
    """Reprend une conversation passée du projet (ou de la copie de la branche) dans sa session tmux."""
    from . import agents, projects, skills
    agent = _agent_id(agent)
    projects.project_dir(slug)
    model = agents.check_model(agent, model) if model else None  # rien de choisi : celui de la conversation
    path = _where(slug, branch, agent)[1]
    if not _registry()[agent].find(slug, sid, path):
        raise ApiError(_("Conversation introuvable pour ce projet"), 400)
    st = repo_state(slug, branch, agent)
    name = st["name"]
    if not model and st["exists"] and last_of(name) == sid:
        model = _session_env(name, "BLINKERCODE_MODEL") or None  # celle qui vient de se fermer : même modèle
    if st["exists"] and st["alive"]:
        if agent != "claude":
            raise ApiError(_("{agent} tourne déjà dans ce projet : ferme-le avant de reprendre une conversation",
                             agent=_label(agent)), 409)
        raise ApiError(_("Claude tourne déjà dans ce projet : ferme-le (/exit) avant de reprendre une conversation"), 409)
    if agent != "claude":
        cmd = _other_cmd(slug, agent, branch=branch, resume_id=sid, model=model)
    else:
        cmd = _claude_cmd(slug, branch=branch, model=model)
        cmd[1:1] = ["--resume", sid]
    skills.sync_quiet(slug, path)
    if not st["exists"]:
        _new_shell(slug, branch, agent)
        _remember(name, None, model)
        _type(name, cmd)
    else:
        _remember(name, None, model)
        _relaunch(name, agent, cmd)
    keep_last(name, sid)
    log_activity(_("Conversation reprise dans tmux « {name} » ({label})", name=name, label=_where(slug, branch, agent)[2]),
                 "claude", slug)
    time.sleep(0.6)
    return repo_state(slug, branch, agent)


def repo_kill(slug, branch=None, log=True, agent="claude"):
    name, _x, label = _where(slug, branch, agent)
    _last.pop(name, None)
    if _tmux("kill-session", "-t", "=" + name)[0] == 0 and log:
        log_activity(_("Session tmux « {name} » fermée ({label})", name=name, label=label), "stop", slug)


def repo_kill_all(slug, branch=None, log=True):
    """Ferme les sessions du dépôt de tous les agents (projet ou copie supprimés)."""
    for agent in REPO_AGENTS:
        repo_kill(slug, branch, log, agent)
