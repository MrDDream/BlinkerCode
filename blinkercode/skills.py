"""Skills : consignes réutilisables que les agents chargent d'eux-mêmes quand la tâche s'y prête.

Écrits une fois ici (DATA_DIR/skills.json), rattachés à des projets ou à tous, puis copiés dans chaque projet là où
les agents les lisent : .claude/skills/<nom>/SKILL.md (Claude Code) et .agents/skills/<nom>/SKILL.md (Codex,
Antigravity). Ces copies sont ignorées par Git (.git/info/exclude) ; un skill que le dépôt fournit lui-même sous le
même nom n'est jamais remplacé."""
import json
import re
import threading
import time

from . import config
from .i18n import _
from .util import ApiError, log_activity

NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
BASES = (".claude/skills", ".agents/skills")
MARK = ".blinkercode"  # présent dans un dossier que BlinkerCode a créé : lui seul peut être modifié ou retiré
MARKS = (MARK, ".helmshell")  # le second : dossiers créés avant le changement de nom
MAX_BODY = 60_000
_lock = threading.RLock()


def _file():
    return config.DATA_DIR / "skills.json"


def _load():
    try:
        d = json.loads(_file().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    tmp.chmod(0o600)
    tmp.replace(f)


def _public(name, s):
    return {"name": name, "description": s.get("description", ""), "body": s.get("body", ""), "all": bool(s.get("all")),
            "projects": list(s.get("projects") or []), "updated": s.get("updated", 0)}


def listing():
    return [_public(n, s) for n, s in sorted(_load().items())]


def get(name):
    s = _load().get(name)
    if not s:
        raise ApiError(_("Skill introuvable"), 404)
    return _public(name, s)


def attached(slug):
    return [n for n, s in _load().items() if s.get("all") or slug in (s.get("projects") or [])]


def _projects(values):
    from . import projects
    out = []
    for slug in values if isinstance(values, list) else []:
        projects.project_dir(str(slug))
        if slug not in out:
            out.append(str(slug))
    return out


def save(data, name=None):
    """Crée un skill (`name` vide) ou modifie celui qui existe ; les projets concernés sont mis à jour aussitôt."""
    from . import projects
    with _lock:
        all_ = _load()
        old = all_.get(name) if name else None
        if name and not old:
            raise ApiError(_("Skill introuvable"), 404)
        new = str(data.get("name", name or "") or "").strip()
        if not NAME_RE.match(new):
            new = projects.slugify(new) if new else ""
        if not new or not NAME_RE.match(new):
            raise ApiError(_("Donne un nom au skill"))
        if new != name and new in all_:
            raise ApiError(_("Un skill porte déjà ce nom"), 409)
        old = old or {}
        desc = " ".join(str(data.get("description", old.get("description", "")) or "").split())
        body = str(data.get("body", old.get("body", "")) or "").strip()
        if not desc:
            raise ApiError(_("Explique quand utiliser ce skill : c'est ce que l'agent lit pour décider"))
        if not body:
            raise ApiError(_("Écris les consignes du skill"))
        if len(desc) > 1000 or len(body) > MAX_BODY:
            raise ApiError(_("Skill trop long"))
        s = {"description": desc, "body": body, "updated": time.time(),
             "all": bool(data.get("all", old.get("all"))),
             "projects": _projects(data["projects"]) if "projects" in data else list(old.get("projects") or [])}
        if name and new != name:
            all_.pop(name)
        all_[new] = s
        _save(all_)
    log_activity(_("Skill « {name} » enregistré", name=new), "claude")
    sync_all()
    return get(new)


def attach(slug, names):
    """Skills rattachés à un projet (ceux qui valent pour tous ne changent pas)."""
    from . import projects
    projects.project_dir(slug)
    wanted = {str(n) for n in names or []}
    with _lock:
        all_ = _load()
        if wanted - set(all_):
            raise ApiError(_("Skill introuvable"), 404)
        for n, s in all_.items():
            keep = [p for p in s.get("projects") or [] if p != slug]
            s["projects"] = keep + ([slug] if n in wanted else [])
        _save(all_)
    return {"attached": attached(slug), "conflicts": sync(slug)}


def delete(name):
    with _lock:
        all_ = _load()
        if name not in all_:
            raise ApiError(_("Skill introuvable"), 404)
        all_.pop(name)
        _save(all_)
    log_activity(_("Skill « {name} » supprimé", name=name), "claude")
    sync_all()


def render(name, s):
    # Une chaîne JSON est aussi une chaîne YAML valide : pas d'échappement à inventer
    return f"---\nname: {name}\ndescription: {json.dumps(s['description'], ensure_ascii=False)}\n---\n\n{s['body']}\n"


def _marked(d):
    return any((d / m).is_file() for m in MARKS)


def _drop(d):
    for f in ("SKILL.md", *MARKS):
        (d / f).unlink(missing_ok=True)
    try:
        d.rmdir()  # fichiers ajoutés à la main dedans : le dossier reste
    except OSError:
        pass


def sync(slug, path=None):
    """Aligne les dossiers de skills de `path` (le projet, ou la copie d'une branche). Renvoie les noms déjà pris
    par des skills du dépôt, laissés tels quels."""
    from . import attachments, projects
    base = path or projects.project_dir(slug)
    root = base.resolve()
    with _lock:
        all_ = _load()
        wanted = {n for n in attached(slug)}
        conflicts, wrote = set(), False
        for rel in BASES:
            top = base / rel
            try:
                # Dossier du dépôt pointant ailleurs : on n'écrit pas hors du projet
                if root not in top.resolve().parents:
                    conflicts |= wanted
                    continue
                for d in list(top.iterdir()) if top.is_dir() else []:
                    if d.name not in wanted and not d.is_symlink() and _marked(d):
                        _drop(d)
                for n in wanted:
                    d = top / n
                    if d.is_symlink() or (d.exists() and not _marked(d)):
                        conflicts.add(n)
                        continue
                    text = render(n, all_[n])
                    f = d / "SKILL.md"
                    if f.is_symlink() or any((d / m).is_symlink() for m in MARKS):
                        conflicts.add(n)
                        continue
                    if not f.is_file() or f.read_text(errors="replace") != text:
                        d.mkdir(parents=True, exist_ok=True)
                        (d / MARK).write_text("Copie gérée par BlinkerCode : modifie ce skill dans BlinkerCode.\n")
                        f.write_text(text)
                        wrote = True
                for d in (top, top.parent):
                    if not wanted and d.is_dir() and not d.is_symlink():
                        try:
                            d.rmdir()  # seulement s'il est vide
                        except OSError:
                            break
            except OSError as e:
                raise ApiError(_("Impossible d'écrire les skills dans ce projet : {error}", error=e)) from None
        if wrote:
            attachments.exclude(base, [f"/{rel}/{n}/" for rel in BASES for n in sorted(wanted - conflicts)])
    return sorted(conflicts)


def sync_quiet(slug, path=None):
    """Avant de lancer un agent : un dossier illisible ne doit pas empêcher de travailler."""
    try:
        sync(slug, path)
    except (ApiError, OSError):
        pass


def restore(items):
    with _lock:
        all_ = _load()
        for name, s in items.items():
            desc, body = s.get("description"), s.get("body")
            if NAME_RE.match(name) and isinstance(desc, str) and desc and isinstance(body, str) and body:
                all_[name] = {"description": desc[:1000], "body": body[:MAX_BODY], "updated": time.time(), "all": bool(s.get("all")),
                              "projects": [str(p) for p in s.get("projects") or []] if isinstance(s.get("projects"), list) else []}
        _save(all_)
    sync_all()


def sync_all():
    from . import projects
    for slug in projects.slugs():
        sync_quiet(slug)


def of_repo(slug):
    """Skills que le dépôt fournit lui-même (lecture seule ici)."""
    from . import projects
    base, out = projects.project_dir(slug), {}
    for rel in BASES:
        top = base / rel
        try:
            dirs = [d for d in sorted(top.iterdir()) if d.is_dir() and not _marked(d)][:50] if top.is_dir() else []
            for d in dirs:
                f = d / "SKILL.md"
                if f.is_file() and base.resolve() in f.resolve().parents:
                    m = re.search(r"^description:\s*(.+)$", f.read_text(errors="replace")[:4000], re.M)
                    out.setdefault(d.name, m.group(1).strip().strip("\"'")[:300] if m else "")
        except OSError:
            continue
    return [{"name": n, "description": d} for n, d in out.items()]


def for_project(slug):
    mine = set(attached(slug))
    return {"skills": [dict(s, attached=s["name"] in mine, body="") for s in listing()], "repo": of_repo(slug)}

