"""Routes : événements, alertes, recherche, mesures, activité."""
import json

from .. import alerts, claude, config, deployer, events, projects, system
from ..i18n import _
from ..util import ApiError, recent_activity
from .account import _avatar_version, system_user
from .routing import S, route


# Version de BlinkerCode et nouvelle version publiée sur GitHub (vérifiée au plus une fois par jour, en cache)
@route("GET", r"/api/version")
def r_version(req, m):
    import blinkercode
    from blinkercode import legacy, updates
    return dict(updates.check(force=req.q("force") == "1"), version=blinkercode.__version__, unit=legacy.installed_name(),
                repo="https://github.com/MrDDream/BlinkerCode")


# Mise à jour en un clic. Interface web seulement : fermé aux téléphones (voir mobile_routes.py)
@route("GET", r"/api/update")
def r_update(req, m):
    from blinkercode import installer, selfupdate
    job = installer.progress()
    job = job if job and job["kind"] == installer.UPDATE else None
    return {"job": job, **({} if job and job["state"] == "running" else selfupdate.plan())}


@route("POST", r"/api/update")
def r_update_start(req, m):
    from blinkercode import selfupdate
    return {"job": selfupdate.start()}


@route("GET", r"/api/overview")
def r_overview(req, m):
    root = projects.root()
    st = system.stats(str(root))
    st["projects_size"] = projects.dir_size_cached()
    return {
        "root": str(root),
        "user": config.get("display_name") or system_user(),
        "avatar": _avatar_version(),
        "stats": st,
        "sessions": claude.list_sessions(),
        "repos": claude.list_repo_sessions(),
        "activity": recent_activity(12),
        "deploy": deployer.info(),
    }


def _attach_app(items):
    """Ajoute à chaque projet l'application liée chez le fournisseur de déploiement (ou None)."""
    apps = {}
    if deployer.configured():
        try:
            apps = {a["uuid"]: a for a in deployer.require().apps()}
        except ApiError:
            apps = {}
    for p in items:
        p["app"] = apps.get(p.get("app_id")) if p.get("app_id") else None
    return items


@route("GET", r"/api/projects/" + S + r"/search")
def r_search_files(req, m):
    return projects.search(m["slug"], req.q("q"), req.q("regex") == "1", req.q("case") == "1")


# Direct : état des sessions, tâches et santé du serveur
@route("GET", r"/api/events")
def r_events(req, m):
    req.send_response(200)
    req.send_header("Content-Type", "text/event-stream")
    req.send_header("Cache-Control", "no-cache")
    req.send_header("X-Accel-Buffering", "no")
    req.send_header("Connection", "close")
    req.end_headers()
    req.close_connection = True
    version = None
    try:
        while True:
            snap = events.wait(version, 15)
            if snap["v"] != version:
                version = snap["v"]
                req.wfile.write(f"data: {json.dumps(snap, ensure_ascii=False)}\n\n".encode())
            else:
                req.wfile.write(b": ping\n\n")
            req.wfile.flush()
            if not req.still_allowed():
                break
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    return Ellipsis


@route("GET", r"/api/search")
def r_search(req, m):
    return projects.search_conversations(req.q("q"))


@route("GET", r"/api/alerts")
def r_alerts(req, m):
    """Alertes du téléphone : la réponse attend qu'il y en ait une (4 min au plus)."""
    out = alerts.after(req.number("after", high=2**62), req.number("wait"))
    if not req.still_allowed():  # appareil révoqué pendant l'attente
        raise ApiError("401", 401)
    return out


# Activité et paramètres
@route("GET", r"/api/activity")
def r_activity(req, m):
    return recent_activity(req.number("limit", 30, 1, 1000), req.q("project") or None)
