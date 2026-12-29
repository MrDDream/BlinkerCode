"""Points de retour : l'état des fichiers d'un projet, photographié avant chaque message envoyé à un agent.

La photo est un arbre Git gardé sous refs/blinkercode/points/ : ni la branche, ni l'index, ni l'historique ne changent, et
`git push` ne l'envoie pas. Les fichiers ignorés par Git (.env, node_modules…) n'y sont pas et ne sont jamais touchés.
Revenir en arrière prend d'abord une photo de l'état actuel : on peut donc toujours annuler un retour."""
import json
import os
import re
import shutil
import tempfile
import threading
import time
import traceback
from pathlib import Path

from . import branches, config, projects
from .i18n import _
from .util import ApiError, child_env, log_activity

REF = "refs/blinkercode/points/"
OLD_REF = "refs/helmshell/points/"  # points pris avant le changement de nom
KEEP = 60            # par projet
RECENT = 20          # s : un message envoyé par BlinkerCode a déjà son point
BIG = 30 * 1024 * 1024  # fichier nouveau plus gros : laissé de côté, pour ne pas gonfler le dépôt
ID_RE = re.compile(r"^\d{13}$")
_lock = threading.RLock()


def _file(slug):
    return config.DATA_DIR / "points" / f"{slug}.json"


def _load(slug):
    try:
        d = json.loads(_file(slug).read_text())
        return [x for x in d if isinstance(x, dict) and ID_RE.match(str(x.get("id")))] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _save(slug, items):
    f = _file(slug)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False))
    tmp.chmod(0o600)
    tmp.replace(f)


def _path(slug, branch):
    return branches.path_of(slug, branch) if branch else projects.project_dir(slug)


def _git(p, *args, index=None, timeout=60, strip=True, raw=False):
    # Une photo est prise sans que personne la demande : rien de ce que le dépôt déclare (hooks, fsmonitor, filtres,
    # téléchargement d'objets manquants) ne se lance. `raw` : sans les filtres du dépôt, fichiers gardés tels quels.
    env = dict(child_env(), GIT_NO_LAZY_FETCH="1", **({"GIT_INDEX_FILE": str(index)} if index else {}), **(projects.no_filters(p) if raw else {}))
    return projects.git(p, "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "diff.ignoreSubmodules=dirty",
                        *args, timeout=timeout, strip=strip, env=env)


def _must(result):
    if result[0] != 0:
        raise ApiError(_("Git a refusé : {error}", error=result[1][-300:]))
    return result[1]


def _big(p):
    out = _must(_git(p, "ls-files", "-z", "--others", "--exclude-standard", strip=False))
    skip = []
    for rel in filter(None, out.split("\0")):
        try:
            if (p / rel).lstat().st_size > BIG:
                skip.append(rel)
        except OSError:
            continue
    return skip


def snapshot(p, raw=True):
    """Arbre Git des fichiers tels qu'ils sont dans `p`. `raw` : octet pour octet, sans les filtres que le dépôt déclare
    (faux pour comparer avec un point pris avant la 0.4, qui les utilisait)."""
    if not (p / ".git").exists():
        raise ApiError(_("Ce projet n'a pas de dépôt Git"))
    with tempfile.TemporaryDirectory(prefix="blinkercode-point-") as tmp:
        index = Path(tmp) / "index"
        real = Path(_must(_git(p, "rev-parse", "--path-format=absolute", "--git-path", "index")))
        if real.is_file():  # copie de l'index : seuls les fichiers changés sont relus
            shutil.copy2(real, index)
            if raw and projects.no_filters(p):
                os.utime(index, (1, 1))  # l'index peut contenir des versions filtrées : tout est relu
        skip = [f":(exclude,top,literal){x}" for x in _big(p)]
        _must(_git(p, "add", "-A", "--", ":/", *skip, index=index, raw=raw))
        return _must(_git(p, "write-tree", index=index, raw=raw))  # peut relire un fichier tout juste écrit


def _adopt(p):
    for line in _git(p, "for-each-ref", "--format=%(refname) %(objectname)", OLD_REF)[1].splitlines():
        ref, _s, obj = line.partition(" ")
        if ref.startswith(OLD_REF) and _git(p, "update-ref", REF + ref[len(OLD_REF):], obj)[0] == 0:
            _git(p, "update-ref", "-d", ref)


def take(slug, branch=None, text="", agent=""):
    """Prend un point ; None si le projet n'est pas suivi par Git."""
    p = _path(slug, branch)
    if not (p / ".git").exists():
        return None
    with _lock:
        _adopt(p)
        tree = snapshot(p)
        items = _load(slug)
        pid = str(max(int(time.time() * 1000), int(items[-1]["id"]) + 1 if items else 0))
        _must(_git(p, "update-ref", REF + pid, tree))
        items.append({"id": pid, "tree": tree, "raw": True, "branch": branch or None, "agent": agent, "text": " ".join(text.split())[:200],
                      "head": _git(p, "rev-parse", "-q", "--verify", "HEAD")[1][:40]})
        for old in items[:-KEEP]:
            _git(p, "update-ref", "-d", REF + old["id"])
        _save(slug, items[-KEEP:])
        return pid


def before(slug, branch, text, agent):
    """Avant un message. Un point raté n'empêche jamais d'écrire à l'agent."""
    try:
        take(slug, branch, text, agent)
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def typed(slug, branch, agent, text=lambda: ""):
    """Message tapé directement dans le terminal : l'agent vient de se mettre au travail. Pris quelques secondes après le
    message, donc avant ses premières modifications dans presque tous les cas."""
    def run():
        try:
            last = next((x for x in reversed(_load(slug)) if (x.get("branch") or None) == (branch or None)), None)
            if last and time.time() - int(last["id"]) / 1000 < RECENT:
                return  # envoyé par BlinkerCode : le point existe déjà
            pid = take(slug, branch, "", agent)
            said = " ".join(str(text() or "").split())[:200] if pid else ""
            if said:
                with _lock:
                    items = _load(slug)
                    for x in items:
                        if x["id"] == pid:
                            x["text"] = said
                    _save(slug, items)
        except ApiError as e:
            if e.status != 404:  # projet supprimé entre-temps : rien à garder
                traceback.print_exc()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    t = threading.Thread(target=run, daemon=True, name="blinkercode-point")
    t.start()
    return t


def _get(slug, pid):
    x = next((x for x in _load(slug) if x["id"] == pid), None)
    if not x:
        raise ApiError(_("Ce point de retour n'existe plus"), 404)
    return x


def changes(p, old, new):
    """Fichiers qui diffèrent entre deux arbres : [{path, status, added, deleted}] ; status A, M ou D."""
    names = _must(_git(p, "diff-tree", "-r", "-z", "--no-renames", "--name-status", old, new, strip=False)).split("\0")
    stats = {}
    for line in _must(_git(p, "diff-tree", "-r", "-z", "--no-renames", "--numstat", old, new, strip=False)).split("\0"):
        a, _x, rest = line.partition("\t")
        d, _x, path = rest.partition("\t")
        if path:
            stats[path] = (int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0)
    return [{"path": path, "status": st[:1], "added": stats.get(path, (0, 0))[0], "deleted": stats.get(path, (0, 0))[1]}
            for st, path in zip(names[::2], names[1::2]) if path]


def listing(slug, branch=None):
    """Points de cette branche, le plus récent d'abord."""
    p = _path(slug, branch)
    if (p / ".git").exists():
        _adopt(p)
    # Un projet supprimé puis recréé sous le même nom n'a plus les photos de l'ancien
    known = set(_git(p, "for-each-ref", "--format=%(refname)", REF)[1].split()) if (p / ".git").exists() else set()
    items = [x for x in _load(slug) if (x.get("branch") or None) == (branch or None) and REF + x["id"] in known]
    return {"git": (p / ".git").exists(), "points": [{k: x.get(k) for k in ("id", "text", "agent", "back")} | {"at": int(x["id"]) / 1000} for x in reversed(items)]}


def compare(slug, pid):
    """Ce que changerait un retour à ce point."""
    x = _get(slug, pid)
    p = _path(slug, x.get("branch"))
    head = _git(p, "rev-parse", "-q", "--verify", "HEAD")[1][:40]
    return {"files": changes(p, snapshot(p, bool(x.get("raw"))), x["tree"])[:500], "commits": bool(x.get("head")) and x["head"] != head}


def restore(slug, pid, force=False):
    from . import claude
    x = _get(slug, pid)
    branch = x.get("branch")
    p = _path(slug, branch).resolve()
    if not force and any(claude.repo_state(slug, branch, agent=a).get("status") == "busy" for a in claude.REPO_AGENTS):
        raise ApiError(_("Un agent travaille dans ce projet : attends qu'il ait fini, ou arrête-le"), 409)
    with _lock:
        back = take(slug, branch, _("Avant le retour en arrière"))
        items = _load(slug)
        items[-1]["back"] = True
        _save(slug, items)
        raw = bool(x.get("raw"))
        todo = changes(p, items[-1]["tree"] if raw else snapshot(p, False), x["tree"])
        for c in (c for c in todo if c["status"] == "D"):
            f = p / c["path"]
            if p not in f.parent.resolve().parents and f.parent.resolve() != p:
                continue  # un dossier remplacé par un lien : rien à effacer hors du projet
            try:
                f.unlink()
                for d in f.parents:
                    if d == p:
                        break
                    d.rmdir()
            except OSError:
                pass  # déjà absent, ou dossier encore utilisé
        with tempfile.TemporaryDirectory(prefix="blinkercode-point-") as tmp:
            index, names = Path(tmp) / "index", [c["path"] for c in todo if c["status"] != "D"]
            _must(_git(p, "read-tree", x["tree"], index=index, raw=raw))
            for i in range(0, len(names), 200):
                _must(_git(p, "checkout-index", "-f", "-q", "--", *names[i:i + 200], index=index, raw=raw))
    meta = config.project_meta(slug)
    log_activity(_("{name} : retour en arrière ({n} fichier(s))", name=meta.get("name") or slug, n=len(todo)), "git", slug)
    return {"undo": back, "files": len(todo)}
