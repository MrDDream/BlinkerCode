"""Skills : consignes réutilisables que les agents chargent d'eux-mêmes quand la tâche s'y prête.

Écrits une fois ici (DATA_DIR/skills.json, fichiers joints dans DATA_DIR/skills-fichiers), rattachés à des projets ou à
tous, puis copiés dans chaque projet là où les agents les lisent :
  .claude/skills  Claude Code seul        .codex/skills  Codex seul
  .agents/skills  Codex et Antigravity    .agent/skills  Antigravity seul (son ancien dossier, qu'il lit encore)
Un skill limité à une IA va donc dans le dossier que les autres ne regardent pas. Ces copies sont ignorées par Git
(.git/info/exclude) ; un skill que le dépôt fournit lui-même sous le même nom n'est jamais remplacé."""
import base64
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from . import config
from .i18n import _
from .util import ApiError, log_activity

NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
BASES = (".claude/skills", ".agents/skills", ".codex/skills", ".agent/skills")
MARK = ".blinkercode"  # présent dans un dossier que BlinkerCode a créé : lui seul peut être modifié ou retiré
MARKS = (MARK, ".helmshell")  # le second : dossiers créés avant le changement de nom
MAX_BODY = 200_000
MAX_DESC = 1000
OPTIONS = ("disable-model-invocation", "argument-hint")  # réglages gardés à l'import : aucun ne donne un droit
MAX_FILES = 200           # fichiers joints d'un skill (scripts, modèles…)
MAX_SIZE = 10_000_000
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
            "projects": list(s.get("projects") or []), "agents": list(s.get("agents") or []), "source": s.get("source"), "options": dict(s.get("options") or {}),
            "files": [rel for rel, _f in _own_files(name)], "updated": s.get("updated", 0)}


def bases(only):
    """Dossiers où copier un skill réservé à ces agents (vide : tous)."""
    who = set(only or ("claude", "codex", "antigravity"))
    out = {".claude/skills"} if "claude" in who else set()
    if {"codex", "antigravity"} <= who:
        return out | {".agents/skills"}
    return out | ({".codex/skills"} if "codex" in who else set()) | ({".agent/skills"} if "antigravity" in who else set())


# --- Fichiers joints : ce qu'un skill importé contient en plus de SKILL.md ---

def _files_dir(name):
    return config.DATA_DIR / "skills-fichiers" / name


def _own_files(name):
    top = _files_dir(name)
    return sorted((f.relative_to(top).as_posix(), f) for f in top.rglob("*") if f.is_file()) if top.is_dir() else []


def _clean_rel(rel):
    """Chemin d'un fichier joint, sûr à écrire et à retirer dans un projet."""
    parts = str(rel).split("/")
    return (bool(rel) and len(str(rel)) <= 300 and not re.search(r"[\\\x00-\x1f]", str(rel)) and rel != "SKILL.md"
            and not any(p in ("", ".", "..", ".git") for p in parts) and parts[0] not in MARKS)


def _inside(d, rel):
    """Ce fichier dans la copie `d`, ou None si un lien symbolique mène ailleurs."""
    p = d
    for part in rel.split("/"):
        p = p / part
        if p.is_symlink():
            return None
    return p


def _keep_files(name, files):
    """Remplace les fichiers joints : [(chemin, contenu, exécutable)]."""
    top = _files_dir(name)
    shutil.rmtree(top, ignore_errors=True)
    for rel, data, x in files:
        if not _clean_rel(rel):
            continue
        f = top / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        f.chmod(0o755 if x else 0o644)


def export():
    """Pour la sauvegarde : les skills et leurs fichiers joints."""
    with _lock:
        return {n: dict(s, files=[[rel, base64.b64encode(f.read_bytes()).decode(), os.access(f, os.X_OK)] for rel, f in _own_files(n)])
                for n, s in _load().items()}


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


def _agents(values):
    """Agents à qui le skill est réservé ; vide : tous (aussi quand ils sont tous cochés)."""
    from . import agents
    out = [a for a in agents.AGENTS if isinstance(values, list) and a in values]
    return [] if len(out) == len(agents.AGENTS) else out


def save(data, name=None, files=None, source=None, options=None, spread=True):
    """Crée un skill (`name` vide) ou modifie celui qui existe ; les projets concernés sont mis à jour aussitôt.
    Import (skills_import.py) : `files` remplace les fichiers joints, `source` dit d'où il vient,
    `options` garde ses autres réglages (n'être lancé qu'à la demande, par exemple)."""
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
        if len(desc) > MAX_DESC or len(body) > MAX_BODY:
            raise ApiError(_("Skill trop long"))
        s = {"description": desc, "body": body, "updated": time.time(),
             "all": bool(data.get("all", old.get("all"))),
             "projects": _projects(data["projects"]) if "projects" in data else list(old.get("projects") or []),
             "agents": _agents(data["agents"]) if "agents" in data else list(old.get("agents") or [])}
        if source or old.get("source"):
            s["source"] = source or old["source"]
        if options or options is None and old.get("options"):
            s["options"] = options or old["options"]
        if name and new != name:
            all_.pop(name)
            shutil.rmtree(_files_dir(new), ignore_errors=True)
            if _files_dir(name).is_dir():
                _files_dir(name).rename(_files_dir(new))
        if files is not None or not name:
            _keep_files(new, files or [])
        all_[new] = s
        _save(all_)
    log_activity(_("Skill « {name} » enregistré", name=new), "claude")
    if spread:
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
        shutil.rmtree(_files_dir(name), ignore_errors=True)
    log_activity(_("Skill « {name} » supprimé", name=name), "claude")
    sync_all()


def render(name, s):
    # Une chaîne JSON est aussi une chaîne YAML valide : pas d'échappement à inventer
    more = "".join(f"{k}: {'true' if v == 'true' else json.dumps(str(v), ensure_ascii=False)}\n" for k, v in (s.get("options") or {}).items() if k in OPTIONS)
    return f"---\nname: {name}\ndescription: {json.dumps(s['description'], ensure_ascii=False)}\n{more}---\n\n{s['body']}\n"


def _marked(d):
    return any((d / m).is_file() for m in MARKS)


def _copied(d):
    """Fichiers joints que BlinkerCode a copiés là, notés dans son repère. Relus avec prudence : un agent peut y écrire."""
    try:
        lines = (d / MARK).read_text(errors="replace").splitlines()[1:]
    except OSError:
        return []
    return [x for x in lines if _clean_rel(x)]


def _forget(d, rels):
    for rel in rels:
        f = _inside(d, rel)
        if not f or not f.is_file():
            continue
        f.unlink()
        for up in f.relative_to(d).parents:
            try:
                (d / up).rmdir() if up != Path(".") else None
            except OSError:
                break


def _drop(d):
    _forget(d, _copied(d))
    for f in ("SKILL.md", *MARKS):
        (d / f).unlink(missing_ok=True)
    try:
        d.rmdir()  # fichiers ajoutés à la main dedans : le dossier reste
    except OSError:
        pass


def _copy_files(d, name):
    """Met à jour les fichiers joints de la copie `d`. Vrai si quelque chose a changé."""
    own, old, wrote = _own_files(name), _copied(d), False
    _forget(d, set(old) - {rel for rel, _f in own})
    for rel, src in own:
        f = _inside(d, rel)
        if not f or f.is_dir():
            continue
        x = os.access(src, os.X_OK)
        if not f.is_file() or f.stat().st_size != src.stat().st_size or f.read_bytes() != src.read_bytes() or os.access(f, os.X_OK) != x:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(src.read_bytes())
            f.chmod(0o755 if x else 0o644)
            wrote = True
    if wrote or old != [rel for rel, _f in own]:
        (d / MARK).write_text("\n".join(["Copie gérée par BlinkerCode : modifie ce skill dans BlinkerCode.", *(rel for rel, _f in own)]) + "\n")
    return wrote


def sync(slug, path=None):
    """Aligne les dossiers de skills de `path` (le projet, ou la copie d'une branche). Renvoie les noms déjà pris
    par des skills du dépôt, laissés tels quels."""
    from . import attachments, projects
    base = path or projects.project_dir(slug)
    root = base.resolve()
    with _lock:
        all_ = _load()
        mine = {n: bases(all_[n].get("agents")) for n in attached(slug)}
        conflicts, wrote = set(), False
        for rel in BASES:
            top, wanted = base / rel, {n for n, where in mine.items() if rel in where}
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
                        if not (d / MARK).is_file():  # sinon il garde la liste des fichiers joints déjà copiés
                            (d / MARK).write_text("Copie gérée par BlinkerCode : modifie ce skill dans BlinkerCode.\n")
                        f.write_text(text)
                        wrote = True
                    wrote = _copy_files(d, n) or wrote
                for d in (top, top.parent):
                    if not wanted and d.is_dir() and not d.is_symlink():
                        try:
                            d.rmdir()  # seulement s'il est vide
                        except OSError:
                            break
            except OSError as e:
                raise ApiError(_("Impossible d'écrire les skills dans ce projet : {error}", error=e)) from None
        if wrote:
            attachments.exclude(base, [f"/{rel}/{n}/" for rel in BASES for n in sorted(set(mine) - conflicts) if rel in mine[n]])
    return sorted(conflicts)


CODEX_OWN = {"review", "model", "plan", "status", "init", "new", "resume", "diff", "compact", "mcp", "skills", "permissions", "approvals", "help"}


def spoken(agent, text, path):
    """« /skill suite » marche dans Claude et Antigravity ; Codex appelle ses skills par « $skill » et refuse le reste."""
    m = re.match(r"/([a-z0-9][a-z0-9-]{0,63})(?=\s|$)", text) if agent == "codex" else None
    if not m or m[1] in CODEX_OWN:
        return text
    tops = [path / b for b in (".agents/skills", ".codex/skills")] + [config.HOME / b for b in (".agents/skills", ".codex/skills")]
    # L'espace ferme la liste de choix de Codex : sans lui, Entrée choisirait dedans au lieu d'envoyer
    return f"${text[1:]}" + ("" if " " in text else " ") if any((t / m[1] / "SKILL.md").is_file() for t in tops) else text


def sync_quiet(slug, path=None):
    """Avant de lancer un agent : un dossier illisible ne doit pas empêcher de travailler."""
    try:
        sync(slug, path)
    except (ApiError, OSError):
        pass


def _saved_files(rows):
    out, total = [], 0
    for row in rows if isinstance(rows, list) else []:
        try:
            rel, data, x = str(row[0]), base64.b64decode(row[1], validate=True), bool(row[2])
        except (ValueError, TypeError, IndexError, KeyError):
            continue
        total += len(data)
        if total > MAX_SIZE or len(out) >= MAX_FILES:
            break
        out.append((rel, data, x))
    return out


def restore(items):
    with _lock:
        all_ = _load()
        for name, s in items.items():
            desc, body = s.get("description"), s.get("body")
            if NAME_RE.match(name) and isinstance(desc, str) and desc and isinstance(body, str) and body:
                src = s.get("source")
                all_[name] = {"description": desc[:MAX_DESC], "body": body[:MAX_BODY], "updated": time.time(), "all": bool(s.get("all")),
                              "projects": [str(p) for p in s.get("projects") or []] if isinstance(s.get("projects"), list) else [],
                              "agents": _agents(s.get("agents")), **({"source": src} if isinstance(src, dict) else {}),
                              **({"options": {k: str(v)[:200] for k, v in s["options"].items() if k in OPTIONS}} if isinstance(s.get("options"), dict) else {})}
                _keep_files(name, _saved_files(s.get("files")))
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

