"""Comparer plusieurs IA : la même demande, chacune dans sa propre copie du projet, puis on garde le résultat voulu.

Une copie est un worktree Git sur une branche à part (branches.py) et le travail, une tâche de fond (tasks.py). Le dossier
principal ne change que lorsqu'on garde une version, par une fusion ordinaire."""
import json
import re
import secrets
import threading
import time

from . import agents, attachments, branches, claude, config, points, projects, tasks
from .i18n import _
from .util import ApiError, log_activity

ID_RE = re.compile(r"^[0-9a-f]{10}$")
MAX_RUNS, KEEP = 4, 30
_lock = threading.RLock()


def _dir():
    d = config.DATA_DIR / "comparaisons"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _save(c):
    f = _dir() / f"{c['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False))
    tmp.chmod(0o600)
    tmp.replace(f)


def _get(cid):
    try:
        if not ID_RE.match(cid or ""):
            raise ValueError
        return json.loads((_dir() / f"{cid}.json").read_text())
    except (OSError, ValueError):
        raise ApiError(_("Comparaison introuvable"), 404) from None


def _drop(slug, branch):
    """Retire une copie d'essai et sa branche, quel que soit leur contenu : elles n'existent que pour la comparaison."""
    try:
        branches.remove(slug, branch, force=True)
    except ApiError:
        if branch in branches.names(slug):
            raise
    projects.git(projects.project_dir(slug), "branch", "-D", branch)


def create(slug, prompt, runs, trust=False, files=None, kind=""):
    """`kind` : « fix » pour une correction demandée à une seule IA (triggers.py), relue et gardée de la même façon."""
    p = projects.project_dir(slug)
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ApiError(_("Écris la consigne de la tâche"))
    runs = [r for r in runs if isinstance(r, dict)] if isinstance(runs, list) else []
    if len(runs) != 1 if kind == "fix" else not 2 <= len(runs) <= MAX_RUNS:
        raise ApiError(_("Choisis de 2 à {n} IA", n=MAX_RUNS))
    if not (p / ".git").exists():
        raise ApiError(_("Ce projet n'a pas de dépôt Git"))
    clean = []
    for r in runs:  # tout est vérifié avant de créer la première copie
        ag = agents.require(r.get("agent")).id
        clean.append({"agent": ag, "model": agents.check_model(ag, r.get("model")), "mode": agents.check_mode(ag, r.get("mode"))})
    joined = attachments.block(slug, files or [])  # revérifie chaque fichier
    tasks.check_trust(slug, p, trust)
    code, head = projects.git(p, "rev-parse", "--verify", "-q", "HEAD")
    if code != 0:
        raise ApiError(_("Le dépôt n'a encore aucun commit : fais-en un avant de créer une branche"))
    cid = secrets.token_hex(5)
    c = {"id": cid, "kind": kind, "slug": slug, "prompt": prompt, "created": time.time(), "base": head, "kept": None, "runs": [], "files": [attachments.content(str(x))[0]["name"] for x in files or []]}
    try:
        for i, r in enumerate(clean):
            branch = f"essai/{cid}-{i + 1}-{r['agent']}"
            branches.create(slug, branch)
            c["runs"].append({**r, "branch": branch, "task": None})
            attachments.copy_to(files or [], branches.path_of(slug, branch))
        for r in c["runs"]:
            r["task"] = tasks.start(slug, prompt + (f"\n\n{joined}" if joined else ""), r["mode"], "", trust, r["agent"], r["branch"], r["model"], prompt.splitlines()[0][:200])["id"]
    except BaseException:
        for r in c["runs"]:
            _quiet_drop(slug, r)
        raise
    _save(c)
    for old in sorted(_dir().glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[KEEP:]:
        if json.loads(old.read_text()).get("closed"):  # celles qui ont encore des copies restent visibles
            old.unlink()
    name = config.project_meta(slug).get("name") or slug
    log_activity(_("{name} : correction demandée à {agent}", name=name, agent=agents.get(clean[0]["agent"]).short) if kind == "fix" else _("{name} : {n} IA comparées", name=name, n=len(clean)), "claude", slug)
    return state(cid)


def _quiet_drop(slug, r):
    try:
        if r.get("task"):
            tasks.stop(r["task"])
    except ApiError:
        pass
    try:
        _drop(slug, r["branch"])
    except ApiError:
        pass


def _run(c, r):
    out = dict(r, status="gone", files=[], text="", started=None, finished=None, last="")
    try:
        t = tasks.state(r["task"])
        out.update(status=t["status"], started=t["started"], finished=t["finished"], last=t.get("last") or "", text=(t.get("result") or {}).get("text") or "")
    except (ApiError, OSError, ValueError, KeyError):
        pass
    out["copy"] = False
    if not c.get("closed"):
        try:
            p = branches.path_of(c["slug"], r["branch"])
            out["copy"] = True
            out["files"] = points.changes(p, c["base"], points.snapshot(p))[:300]
        except ApiError:
            pass
    return out


def public(c):
    return {k: c.get(k) for k in ("id", "slug", "prompt", "created", "kept", "closed", "files")} | {"kind": c.get("kind") or ""} | {"name": config.project_meta(c["slug"]).get("name") or c["slug"]}


def state(cid):
    c = _get(cid)
    runs, root = [_run(c, r) for r in c["runs"]], projects.project_dir(c["slug"])
    new = {f["path"] for r in runs for f in r["files"] if f["status"] == "A"}
    return public(c) | {"runs": runs, "dirty": 0 if c.get("closed") else len(_dirty(root)) + len(_same_name(root, new))}


def _dirty(p):
    """Fichiers suivis et modifiés du dossier principal : Git refuserait la fusion."""
    code, out = projects.git(p, "status", "--porcelain", "--untracked-files=no", strip=False)
    return [x for x in out.splitlines() if x.strip()] if code == 0 else []


def _same_name(p, new):
    """Fichiers du dossier principal que Git ne suit pas et qui portent le nom d'un fichier créé par la version : Git
    refuserait de les remplacer."""
    if not new:
        return []
    code, out = projects.git(p, "ls-files", "-z", "--others", "--exclude-standard", strip=False)
    return sorted(new & set(out.split("\0"))) if code == 0 else []


def _commit(p, title):
    code, out = projects.git(p, "add", "-A")
    if code == 0:
        who = projects._identity_args(p)
        code, out = projects.git(p, *who, "commit", "-m", title, timeout=120)
    if code != 0:
        raise ApiError(_("Git a refusé : {error}", error=out[-300:]))


def listing():
    out = []
    for f in sorted(_dir().glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[:KEEP]:
        try:
            c = _get(f.stem)
        except ApiError:
            continue
        busy = 0
        for r in [] if c.get("closed") else c["runs"]:
            try:
                busy += tasks.state(r["task"])["status"] == "running"
            except (ApiError, OSError, ValueError, KeyError):
                pass
        out.append(public(c) | {"agents": [r["agent"] for r in c["runs"]], "running": busy, "tasks": [r["task"] for r in c["runs"]]})
    return out


def _entry(c, branch):
    r = next((r for r in c["runs"] if r["branch"] == branch), None)
    if not r or c.get("closed"):
        raise ApiError(_("Cette version n'existe plus"), 404)
    return r


def diff(cid, branch, phone=False):
    """`phone` : les fichiers de secrets sont retirés, et seulement nommés dans `hidden`."""
    c = _get(cid)
    p = branches.path_of(c["slug"], _entry(c, branch)["branch"])
    tree = points.snapshot(p)
    hidden = [f["path"] for f in points.changes(p, c["base"], tree) if projects.private_path(f["path"])] if phone else []
    # Sans suivi des renommages quand on masque : le côté retiré ne doit pas revenir par l'autre
    only = ["--no-renames", c["base"], tree, "--", ".", *(f":(top,exclude,literal){f}" for f in hidden)] if hidden else ["-M", c["base"], tree]
    code, out = projects.git(p, "diff", "--no-ext-diff", "--no-textconv", "--no-color", *only, strip=False)
    return {"diff": out[:600_000] if code == 0 else "", "truncated": code == 0 and len(out) > 600_000, "hidden": hidden}


def _aside(p):
    """Met les modifications en cours de côté. Renvoie de quoi les remettre : True si tout est revenu en place."""
    who = projects._identity_args(p)
    code, out = projects.git(p, *who, "stash", "push", "-m", "BlinkerCode", timeout=120)
    if code != 0:
        raise ApiError(_("Git a refusé : {error}", error=out[-300:]))

    def back():
        if projects.git(p, "stash", "pop", "--index", timeout=120)[0] == 0 or projects.git(p, "stash", "pop", timeout=120)[0] == 0:
            return True
        # Les deux touchent les mêmes lignes : la version gardée reste nette, les modifications attendent dans le stash
        projects.git(p, "reset", "--hard", "-q", "HEAD")
        return False
    return back


def _aside_new(p, paths):
    """Met de côté des fichiers que la version gardée remplace. À remettre seulement si elle n'a pas pu être ajoutée."""
    who = projects._identity_args(p)
    code, out = projects.git(p, *who, "stash", "push", "-u", "-m", "BlinkerCode", "--", *(f":(top,literal){x}" for x in paths), timeout=120)
    if code != 0:
        raise ApiError(_("Git a refusé : {error}", error=out[-300:]))


def keep(cid, branch, mine=""):
    """Garde une version : validée sur sa branche si besoin, fusionnée dans le dossier principal, puis les copies partent.
    `mine` : que faire des modifications non validées du dossier principal, « commit » ou « aside » (de côté, puis remises)."""
    with _lock:
        c = _get(cid)
        r = _entry(c, branch)
        slug = c["slug"]
        if _run(c, r)["status"] == "running":
            raise ApiError(_("Cette IA travaille encore"), 409)
        p = branches.path_of(slug, branch)
        if projects.git(p, "status", "--porcelain")[1].strip():
            _commit(p, c["prompt"].splitlines()[0][:72])
        root, back, kept = projects.project_dir(slug), None, True
        same = _same_name(root, {f["path"] for f in points.changes(p, c["base"], points.snapshot(p)) if f["status"] == "A"})
        if same and mine not in ("commit", "aside"):
            raise ApiError(_("Ces fichiers existent déjà dans le projet sans être validés : {files}", files=", ".join(same[:5])), 409)
        dirty = mine in ("commit", "aside") and _dirty(root)
        if (dirty or same) and any(claude.repo_state(slug, None, agent=a).get("status") == "busy" for a in claude.REPO_AGENTS):
            raise ApiError(_("Un agent travaille dans ce projet : attends qu'il ait fini, ou arrête-le"), 409)
        points.before(slug, None, _("Avant de garder la version de {agent}", agent=agents.get(r["agent"]).short), r["agent"])
        if (dirty or same) and mine == "commit":
            _commit(root, _("Travail en cours, avant la version de {agent}", agent=agents.get(r["agent"]).short))
        else:
            if same:
                _aside_new(root, same)
            try:
                back = _aside(root) if dirty else None
            except ApiError:
                if same:
                    projects.git(root, "stash", "pop", timeout=120)
                raise
        merged = False
        try:
            res = branches.merge(slug, branch)
            merged = True
        finally:
            if back:
                kept = back()
            if same and mine == "aside":
                if merged:
                    kept = False  # remplacés par la version gardée : les anciens restent dans le stash
                elif kept:
                    projects.git(root, "stash", "pop", timeout=120)
        c["kept"] = r["agent"]
        _close(c)
        return {"into": res["into"], "aside": not kept}


def _close(c):
    for r in c["runs"]:
        _quiet_drop(c["slug"], r)
    c["closed"] = True
    _save(c)


def discard(cid):
    """Abandonne : les agents s'arrêtent, les copies et leurs branches disparaissent."""
    with _lock:
        c = _get(cid)
        if not c.get("closed"):
            _close(c)
        else:
            (_dir() / f"{cid}.json").unlink(missing_ok=True)
    return {"ok": True}
