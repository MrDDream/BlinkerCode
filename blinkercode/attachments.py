"""Fichiers joints à un message : reçus par morceaux (reprise possible), rangés dans <projet>/.blinkercode/fichiers.

Dans le projet, l'agent les lit sans demander l'accès à un autre dossier. Ils sont ignorés par Git grâce à
.git/info/exclude (le .gitignore du projet n'est pas modifié) et supprimés au bout de 30 jours."""
import base64
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import threading
import time
from pathlib import Path

from . import config
from .i18n import _
from .util import ApiError, run, tmux_cmd

DIR = ".blinkercode/fichiers"
OLD_DIR = ".helmshell/fichiers"  # fichiers reçus avant le changement de nom
_ANY = f"(?:{re.escape(DIR)}|{re.escape(OLD_DIR)})"
MAX_SIZE = 50 * 1024 * 1024
MAX_CHUNK = 1_000_000
MAX_PER_MESSAGE = 10
KEEP = 30 * 86400
ID_RE = re.compile(r"^[0-9a-f]{16}$")
_lock = threading.Lock()

HEAD = {"fr": "Fichiers joints (à lire) :", "en": "Attached files (read them):"}
BLOCK_RE = re.compile(r"\n*^(?:" + "|".join(re.escape(h) for h in HEAD.values()) + r")\n((?:- " + _ANY
                      + r"/[^\n]+(?:\n|\Z))+)\s*\Z", re.M)
LINE_RE = re.compile(r"^- (" + _ANY + r"/([0-9a-f]{16})-([^\n]+))$", re.M)


def _where(info):
    return DIR if info.get("dir") == DIR else OLD_DIR


def _meta_dir():
    d = config.DATA_DIR / "fichiers"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read(aid):
    if not ID_RE.match(aid or ""):
        raise ApiError(_("Fichier inconnu"), 404)
    try:
        return json.loads((_meta_dir() / f"{aid}.json").read_text())
    except (OSError, ValueError):
        raise ApiError(_("Fichier inconnu"), 404) from None


def _base(slug, branch):
    from . import claude
    return claude._where(slug, branch or None)[1]


def _file(info):
    """Chemin du fichier, revérifié à chaque accès : un lien symbolique posé dans le dépôt ne fait pas sortir."""
    base = _base(info["slug"], info.get("branch")).resolve()
    f = base / _where(info) / f"{info['id']}-{info['name']}"
    if f.parent.resolve() != base / _where(info) or f.is_symlink():
        raise ApiError(_("Chemin en dehors du projet"), 403)
    return f


def clean_name(name):
    name = re.sub(r"[^\w.() -]", "_", str(name or "").replace("\\", "/").split("/")[-1]).strip(" .")
    stem, dot, ext = name.rpartition(".")
    if dot and stem:
        return f"{stem[:60]}.{ext[:10]}"
    return name[:60] or "fichier"


def exclude(base, lines=("/.blinkercode/", "/.helmshell/")):
    """Ignore ces chemins dans ce dépôt, sans toucher à son .gitignore."""
    from . import projects
    code, out = projects.git(base, "rev-parse", "--git-path", "info/exclude")
    if code != 0:
        return
    f = Path(out.strip())
    f = f if f.is_absolute() else base / f
    try:
        text = f.read_text() if f.exists() else ""
        new = [x for x in lines if x not in text.splitlines()]
        if new:
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a") as h:
                h.write(("" if not text or text.endswith("\n") else "\n") + "\n".join(new) + "\n")
    except OSError:
        pass


def create(slug, name, size, branch=None):
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ApiError(_("Fichier vide"))
    if size > MAX_SIZE:
        raise ApiError(_("Fichier trop gros (50 Mo au plus)"), 413)
    base = _base(slug, branch).resolve()
    folder = base / DIR
    for d in (base / ".blinkercode", folder):  # créés un par un : jamais à travers un lien symbolique
        if d.is_symlink():
            raise ApiError(_("Chemin en dehors du projet"), 403)
        d.mkdir(exist_ok=True)
    exclude(base)
    purge()
    name = clean_name(name)
    info = {"id": secrets.token_hex(8), "slug": slug, "branch": branch or None, "name": name, "size": size,
            "type": mimetypes.guess_type(name)[0] or "application/octet-stream", "t": time.time(), "done": False, "dir": DIR}
    fd = os.open(_file(info), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    (_meta_dir() / f"{info['id']}.json").write_text(json.dumps(info, ensure_ascii=False))
    return public(info, 0)


def public(info, received=None):
    out = {k: info[k] for k in ("id", "name", "size", "type")}
    if received is not None:
        out["received"] = received
    return out


def write(aid, offset, data):
    """Ajoute un morceau. `offset` doit être la taille déjà reçue ; sinon 409 avec la bonne valeur (reprise)."""
    with _lock:
        info = _read(aid)
        f = _file(info)
        have = f.stat().st_size if f.exists() else 0
        if offset != have:
            if offset + len(data) <= have:   # morceau déjà reçu (réponse perdue en route)
                return public(info, have)
            raise ApiError(_("Reprise attendue à {n}", n=have), 409)
        if have + len(data) > info["size"]:
            raise ApiError(_("Fichier plus gros qu'annoncé"), 413)
        with open(f, "ab") as h:
            h.write(data)
        have += len(data)
        if have == info["size"]:
            info["done"] = True
            (_meta_dir() / f"{aid}.json").write_text(json.dumps(info, ensure_ascii=False))
        return public(info, have)


def status(aid):
    info = _read(aid)
    f = _file(info)
    return public(info, f.stat().st_size if f.exists() else 0)


def content(aid):
    info = _read(aid)
    f = _file(info)
    if not info["done"] or not f.is_file():
        raise ApiError(_("Fichier inconnu"), 404)
    return info, f


# --- Images incluses dans la conversation (envoyées depuis l'app Claude, claude.ai ou le terminal) ---
# Elles restent dans le fichier de Claude Code : on retient seulement où les relire.
IMAGE_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp"}
_embedded = {}  # identifiant -> (fichier, position de la ligne, rangs dans le message)


def embedded(f, at, content, within=(), name=""):
    """Images d'un message lu à la position `at` de la conversation, présentées comme des fichiers joints.
    `within` : rang du bloc qui les contient, pour celles que l'agent a lues (résultat d'un outil)."""
    out = []
    for n, b in enumerate(content if isinstance(content, list) else []):
        src = b.get("source") if isinstance(b, dict) and b.get("type") == "image" else None
        kind = src.get("media_type") if isinstance(src, dict) and src.get("type") == "base64" else None
        if kind not in IMAGE_TYPES:
            continue
        aid = hashlib.sha256(":".join(map(str, (f, at, *within, n))).encode()).hexdigest()[:16]
        with _lock:
            _embedded.pop(aid, None)
            _embedded[aid] = (f, at, (*within, n))
            while len(_embedded) > 50_000:  # une longue conversation n'est plus relue en entier (follow.py) : ses images restent connues
                del _embedded[next(iter(_embedded))]
        out.append({"id": aid, "name": name or f"image.{IMAGE_TYPES[kind]}", "type": kind})
    return out


def embedded_content(aid):
    """(type, octets) d'une image incluse dans une conversation, ou None si ce n'en est pas une."""
    with _lock:
        found = _embedded.get(aid)
    if not found:
        return None
    f, at, ranks = found
    try:
        with open(f, "rb") as h:
            h.seek(at)
            e = json.loads(h.readline())
        content = e["attachment"]["prompt"] if e.get("type") == "attachment" else e["message"]["content"]
        for n in ranks[:-1]:
            content = content[n]["content"]
        src = content[ranks[-1]]["source"]
        if src["media_type"] not in IMAGE_TYPES:
            return None
        return src["media_type"], base64.b64decode(src["data"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise ApiError(_("Fichier inconnu"), 404) from None


# --- Fichiers remis par l'agent (APK, PDF, captures…) ---
# Seuls ceux qu'il a remis dans une conversation ont un identifiant : on ne télécharge pas un chemin quelconque.
_given = {}  # identifiant -> chemin
mimetypes.add_type("application/vnd.android.package-archive", ".apk")


def _on_host(path):
    """Hors du dossier personnel, un BlinkerCode en conteneur ne voit pas les fichiers de l'hôte (/tmp surtout)."""
    return bool(os.environ.get("BLINKERCODE_TMUX_SOCKET")) and not path.is_relative_to(config.HOME)


def given(path, size=None):
    p = Path(str(path))
    if not p.is_absolute():
        return None
    aid = hashlib.sha256(f"remis:{p}".encode()).hexdigest()[:16]
    with _lock:
        _given.pop(aid, None)
        _given[aid] = p
        while len(_given) > 5000:
            del _given[next(iter(_given))]
    try:
        size, exists = p.stat().st_size, p.is_file()
    except OSError:
        exists = _on_host(p)  # on ne le saura qu'en le demandant à l'hôte
    return {"id": aid, "name": p.name, "type": mimetypes.guess_type(p.name)[0] or "application/octet-stream",
            "size": size if isinstance(size, int) else 0, "exists": exists}


def present(items):
    """Ceux de ces fichiers (remis par l'agent ou joints par la personne) qui sont encore sur le serveur."""
    ask, gone = {}, set()
    for f in items:
        aid = str(f.get("id") or "")
        with _lock:
            p, inside = _given.get(aid), aid in _embedded
        if inside:
            continue  # image gardée dans la conversation elle-même
        try:
            if p is None:
                if not _file(_read(aid)).is_file():
                    gone.add(aid)
            elif not p.is_file():
                gone.add(aid)
                if _on_host(p):
                    ask[aid] = p
        except (ApiError, OSError):
            gone.add(aid)
    if ask:  # hors du dossier personnel : une seule question à l'hôte pour tous
        script, out = _meta_dir() / f"{secrets.token_hex(8)}.sh", _meta_dir() / f"{secrets.token_hex(8)}.liste"
        try:
            script.write_text("{\n" + "".join(f"[ -f {shlex.quote(str(p))} ] && echo {aid}\n" for aid, p in ask.items())
                              + f":\n}} > {shlex.quote(str(out))}\n")
            run(tmux_cmd("run-shell", f"sh {shlex.quote(str(script))}".replace("#", "##")), timeout=20)
            gone -= set(out.read_text().split())
        except OSError:
            gone -= set(ask)  # hôte muet : on ne cache rien sans savoir
        finally:
            script.unlink(missing_ok=True)
            out.unlink(missing_ok=True)
    return [dict(f, exists=True) for f in items if str(f.get("id") or "") not in gone]


def open_given(aid):
    """(nom, type, fichier ouvert) d'un fichier remis par l'agent, ou None si l'identifiant n'en désigne pas un."""
    with _lock:
        p = _given.get(aid)
    if not p:
        return None
    kind = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    try:
        if p.is_file():
            return p.name, kind, open(p, "rb")
        if _on_host(p):
            copy = _meta_dir() / f"{secrets.token_hex(8)}.copie"
            src, dst = shlex.quote(str(p)), shlex.quote(str(copy))
            # tmux interprète « # » dans la commande
            run(tmux_cmd("run-shell", f"[ -f {src} ] && cp -L -- {src} {dst}; true".replace("#", "##")), timeout=60)
            try:
                return p.name, kind, open(copy, "rb")
            finally:
                copy.unlink(missing_ok=True)  # reste lisible tant qu'il est ouvert
    except OSError:
        pass
    raise ApiError(_("Ce fichier n'est plus sur le serveur"), 404)


def delete(aid):
    info = _read(aid)
    try:
        _file(info).unlink(missing_ok=True)
    except ApiError:
        pass  # projet supprimé
    (_meta_dir() / f"{aid}.json").unlink(missing_ok=True)


def purge():
    for m in _meta_dir().glob("*.json"):
        try:
            if time.time() - m.stat().st_mtime > KEEP:
                delete(m.stem)
        except (ApiError, OSError):
            continue


def block(slug, ids, branch=None):
    """Lignes ajoutées au message pour que l'agent lise les fichiers."""
    if not ids:
        return ""
    if not isinstance(ids, list) or len(ids) > MAX_PER_MESSAGE:
        raise ApiError(_("{n} fichiers au plus par message", n=MAX_PER_MESSAGE))
    lines = []
    for aid in ids:
        info, _f = content(str(aid))
        if info["slug"] != slug or (info.get("branch") or None) != (branch or None):
            raise ApiError(_("Fichier inconnu"), 404)
        lines.append(f"- {_where(info)}/{info['id']}-{info['name']}")
    return HEAD["fr" if config.get("language") == "fr" else "en"] + "\n" + "\n".join(lines)


def copy_to(ids, base):
    """Copie des fichiers joints dans une autre copie du projet, au même endroit : le message y désigne les mêmes chemins."""
    base = Path(base).resolve()
    for aid in ids:
        info, f = content(str(aid))
        for d in ((base / _where(info)).parent, base / _where(info)):
            if d.is_symlink():
                raise ApiError(_("Chemin en dehors du projet"), 403)
            d.mkdir(exist_ok=True)
        to = base / _where(info) / f"{info['id']}-{info['name']}"
        fd = os.open(to, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out, open(f, "rb") as src:
            shutil.copyfileobj(src, out)
    if ids:
        exclude(base)


def split(text):
    """Message relu dans la conversation → (texte, fichiers joints)."""
    m = BLOCK_RE.search(text or "")
    if not m:
        return text, []
    files = [{"id": x.group(2), "name": x.group(3), "type": mimetypes.guess_type(x.group(3))[0] or "application/octet-stream"}
             for x in LINE_RE.finditer(m.group(1))]
    return text[:m.start()].strip(), files
