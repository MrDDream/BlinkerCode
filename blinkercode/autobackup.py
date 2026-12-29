"""Sauvegarde automatique : une fois par semaine, chiffrée comme les autres (backup.py), les plus anciennes effacées.

La phrase de passe reste sur le serveur, à part, lisible par ce compte seulement : elle n'est jamais renvoyée ni mise
dans une sauvegarde. Ces fichiers sont sur le même disque que BlinkerCode : en télécharger un de temps en temps."""
import os
import re
import threading
import time

from . import backup, config, routine
from .i18n import _
from .util import ApiError, log_activity

WEEK = 7 * 86400
RETRY = 6 * 3600
KEEPS = (4, 8, 12, 26)
NAME_RE = re.compile(r"^(?:blinkercode|helmshell)-\d{4}-\d\d-\d\d-\d{6}\.sauvegarde$")
_lock = threading.Lock()


def _dir():
    d = config.DATA_DIR / "sauvegardes"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    d.chmod(0o700)
    return d


def _phrase_file():
    return _dir() / "phrase"


def _phrase():
    try:
        return _phrase_file().read_text()
    except OSError:
        return ""


def _write(path, data):
    tmp = path.with_name("." + path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _settings():
    s = config.get("backup_auto")
    s = s if isinstance(s, dict) else {}
    return {"on": s.get("on") is True, "keep": s["keep"] if s.get("keep") in KEEPS else 8}


def _files():
    return sorted((f for f in _dir().iterdir() if NAME_RE.match(f.name) and f.is_file()), key=lambda f: f.name.split("-", 1)[1], reverse=True)


def status():
    s, st = _settings(), routine.state()
    files = [{"name": f.name, "size": f.stat().st_size, "created": f.stat().st_mtime} for f in _files()]
    last = files[0]["created"] if files else 0
    return {**s, "keeps": KEEPS, "phrase_set": bool(_phrase()), "error": st.get("backup_error") or "", "files": files,
            "next": max(time.time(), last + WEEK) if s["on"] else None}


def configure(on, keep=None, phrase=""):
    s = _settings()
    if keep is not None:
        if isinstance(keep, bool) or keep not in KEEPS:
            raise ApiError(_("Nombre de sauvegardes invalide"))
        s["keep"] = keep
    if phrase:
        if not isinstance(phrase, str) or len(phrase) < backup.MIN_PHRASE:
            raise ApiError(_("Phrase de passe trop courte ({n} caractères minimum)", n=backup.MIN_PHRASE))
        _write(_phrase_file(), phrase.encode())
    if on and not _phrase():
        raise ApiError(_("Choisis une phrase de passe"))
    started = on and (phrase or not s["on"])
    if not on:
        _phrase_file().unlink(missing_ok=True)
    s["on"] = bool(on)
    config.update(backup_auto=s)
    if started:
        log_activity(_("Sauvegarde automatique activée"), "login")
    elif not on:
        log_activity(_("Sauvegarde automatique arrêtée"), "login")
    routine.note(backup_error="", backup_tried=0)
    if started:
        run()  # tout de suite : on sait qu'elle marche
    else:
        _trim()
    return status()


def run():
    with _lock:
        phrase = _phrase()
        if not phrase:
            raise ApiError(_("Choisis une phrase de passe"))
        blob = backup.seal(backup.collect(), phrase)
        if backup.unseal(blob, phrase)["parts"].keys() != set(backup.PARTS):  # relue avant d'effacer une ancienne
            raise ApiError(_("La sauvegarde n'a pas pu être relue"))
        _write(_dir() / time.strftime("blinkercode-%Y-%m-%d-%H%M%S.sauvegarde", time.gmtime()), blob)
        routine.note(backup_error="", backup_tried=time.time())
        _trim()
    log_activity(_("Sauvegarde automatique faite"), "login")


def _trim():
    for f in _files()[_settings()["keep"]:]:
        f.unlink(missing_ok=True)


def tick(now):
    if not _settings()["on"]:
        return
    files = _files()
    if files and now - files[0].stat().st_mtime < WEEK or now - (routine.state().get("backup_tried") or 0) < RETRY:
        return
    routine.note(backup_tried=now)
    try:
        run()
    except Exception as e:  # noqa: BLE001 — annoncé une fois, réessayé plus tard
        first = not routine.state().get("backup_error")
        routine.note(backup_error=str(e)[:300] or type(e).__name__)
        if first:
            from . import watchdog
            watchdog._tell("server:backup", _("Sauvegarde automatique en échec"), str(e)[:300], page="parametres")


def _one(name):
    if not NAME_RE.fullmatch(name or "") or not (_dir() / name).is_file():
        raise ApiError(_("Sauvegarde introuvable"), 404)
    return _dir() / name


def read(name):
    return _one(name).read_bytes()


def delete(name):
    _one(name).unlink()
