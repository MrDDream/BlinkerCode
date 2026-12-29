"""Lecture suivie d'un journal JSON (une ligne par évènement) : seule la fin ajoutée est relue.

Une longue conversation pèse des centaines de Mo et s'affiche en direct : la relire en entier à chaque message occupait un
cœur en permanence. Le lecteur garde ce qu'il a compris du début ; si le fichier n'est plus la suite du même, il repart de zéro."""
import json
import os
import threading
from collections import OrderedDict

from .i18n import lang

KEEP = 6             # conversations gardées en mémoire, les dernières lues
SMALL = 512 * 1024   # en dessous, relire est immédiat : rien n'est gardé
TAIL = 64            # derniers octets lus, comparés avant de reprendre
_files, _lock = OrderedDict(), threading.Lock()


class _File:
    def __init__(self):
        self.lock, self.reader = threading.Lock(), None


class Log:
    """Un lecteur par agent : `event` reçoit chaque évènement et sa position dans le fichier."""

    def __init__(self, path):
        self.path = path

    def event(self, e, at):
        raise NotImplementedError

    def line(self, line, at):
        try:
            e = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            return
        if isinstance(e, dict):
            self.event(e, at)


def _whole(line):
    """Dernière ligne sans retour à la ligne : déjà entière, ou en train d'être écrite ?"""
    try:
        return isinstance(json.loads(line.decode("utf-8", "replace")), dict)
    except ValueError:
        return False


def _feed(fh, item, new):
    """Donne au lecteur les lignes complètes ajoutées depuis la dernière fois."""
    st = os.fstat(fh.fileno())
    key = (st.st_dev, st.st_ino)
    if item.reader is not None:
        fh.seek(max(0, item.pos - TAIL))
        if key != item.key or st.st_size < item.pos or fh.read(min(TAIL, item.pos)) != item.tail:
            item.reader = None
    if item.reader is None:
        item.reader, item.pos, item.tail, item.key = new(), 0, b"", key
    fh.seek(item.pos)
    for line in fh:
        # Dernière ligne en cours d'écriture : gardée pour la prochaine fois, sauf si elle est déjà entière
        if not line.endswith(b"\n") and not _whole(line):
            break
        item.reader.line(line, item.pos)
        item.pos += len(line)
        item.tail = (item.tail + line)[-TAIL:]
    return item.reader


def read(path, log, result, *args):
    """result(lecteur) pour ce fichier ; `log` : la classe du lecteur, créée avec le chemin et `args`. Ce que renvoie
    `result` ne doit rien partager avec le lecteur : il continue de se remplir."""
    key = (str(path), log, lang(), *args)

    def new():
        return log(path, *args)
    with open(path, "rb") as fh:
        if os.fstat(fh.fileno()).st_size < SMALL:
            return result(_feed(fh, _File(), new))
        with _lock:
            item = _files.setdefault(key, _File())
            _files.move_to_end(key)
            while len(_files) > KEEP:
                _files.popitem(last=False)
        with item.lock:
            try:
                return result(_feed(fh, item, new))
            except BaseException:
                item.reader = None  # interrompu au milieu d'une ligne : à refaire
                raise
