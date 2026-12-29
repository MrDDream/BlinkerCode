"""Routes : sauvegarde automatique, résumé du jour, relais vers une autre IA."""
import base64

from .. import autobackup, digest, handover
from .auth import confirm
from .routing import S, route

NAME = r"(?P<name>(?:blinkercode|helmshell)-[\d-]{17}\.sauvegarde)"


@route("GET", r"/api/backup/auto")
def r_auto(req, m):
    return autobackup.status()


@route("PUT", r"/api/backup/auto")
def r_auto_put(req, m):
    d = req.json()
    confirm(req, d)
    return autobackup.configure(d.get("on") is True, d.get("keep"), d.get("phrase") or "")


@route("POST", r"/api/backup/auto")
def r_auto_now(req, m):
    autobackup.run()
    return autobackup.status()


@route("GET", r"/api/backup/auto/" + NAME)
def r_auto_file(req, m):
    return {"name": m["name"], "file": base64.b64encode(autobackup.read(m["name"])).decode()}


@route("DELETE", r"/api/backup/auto/" + NAME)
def r_auto_delete(req, m):
    autobackup.delete(m["name"])
    return autobackup.status()


@route("GET", r"/api/digest")
def r_digest(req, m):
    return digest.public(full=req.q("last") != "1")


@route("PUT", r"/api/digest")
def r_digest_put(req, m):
    return digest.configure(req.json())


@route("POST", r"/api/digest")
def r_digest_now(req, m):
    digest.make(tell=False)
    return digest.public()


# De quoi continuer la conversation avec une autre IA : le texte à relire et la conversation jointe
@route("POST", r"/api/projects/" + S + r"/chat/handover")
def r_handover(req, m):
    d = req.json()
    return handover.prepare(m["slug"], d.get("branch") or None, str(d.get("agent") or "claude"), str(d.get("id") or ""))
