"""Routes : sauvegarde et restauration."""
import base64
import time

from .. import backup
from .auth import confirm
from .routing import route


def _open(d):
    try:
        blob = base64.b64decode(d.get("file") or "", validate=True)
    except (ValueError, TypeError):
        blob = b""
    return backup.unseal(blob, str(d.get("phrase") or ""))


@route("POST", r"/api/backup")
def r_backup(req, m):
    d = req.json()
    confirm(req, d)
    blob = backup.create(d.get("phrase"))
    return {"name": time.strftime("blinkercode-%Y-%m-%d.sauvegarde"), "file": base64.b64encode(blob).decode()}


@route("POST", r"/api/backup/open")
def r_backup_open(req, m):
    """Ce que contient le fichier, sans rien changer."""
    return backup.summary(_open(req.json(backup.MAX)))


@route("POST", r"/api/backup/restore")
def r_backup_restore(req, m):
    d = req.json(backup.MAX)
    confirm(req, d)
    return backup.restore(_open(d), d.get("parts"))
