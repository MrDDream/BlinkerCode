"""Routes : déploiements."""
from .. import config, deployer
from ..i18n import _
from ..util import ApiError
from .routing import route


# Déploiement (Coolify ou Dokploy, selon Paramètres)
@route("GET", r"/api/deploy/apps")
def r_cf_apps(req, m):
    if req.q("fresh"):
        deployer.require().invalidate()
    apps = deployer.require().apps()
    links = {deployer.app_id(meta): slug for slug, meta in config.load()["projects"].items()
             if deployer.app_id(meta)}
    for a in apps:
        a["project"] = links.get(a["uuid"])
    return apps


@route("GET", r"/api/deploy/apps/(?P<uuid>[\w-]+)/deployments")
def r_cf_app_deps(req, m):
    return deployer.require().app_deployments(m["uuid"])


@route("POST", r"/api/deploy/deploy")
def r_cf_deploy(req, m):
    d = req.json()
    return deployer.require().deploy(d.get("uuid", ""), bool(d.get("force")))


@route("DELETE", r"/api/deploy/apps/(?P<uuid>[\w-]+)")
def r_cf_app_delete(req, m):
    if req.json().get("confirm") != m["uuid"]:
        raise ApiError(_("Confirmation manquante"))
    return deployer.require().delete_app(m["uuid"])


@route("POST", r"/api/deploy/apps/(?P<uuid>[\w-]+)/(?P<act>start|stop|restart)")
def r_cf_app_action(req, m):
    return deployer.require().app_action(m["uuid"], m["act"])


@route("GET", r"/api/deploy/deployments")
def r_cf_deps(req, m):
    return deployer.require().deployments()


@route("POST", r"/api/deploy/apps/(?P<uuid>[\w-]+)/domains")
def r_cf_domains(req, m):
    d = req.json()
    deployer.require().set_domains(m["uuid"], d.get("domains", ""))
    if d.get("redeploy"):
        deployer.require().deploy(m["uuid"])
    return {"ok": True}


@route("GET", r"/api/deploy/apps/(?P<uuid>[\w-]+)/logs")
def r_cf_logs(req, m):
    return {"logs": deployer.require().logs(m["uuid"], req.number("lines", 200, 10, 2000))}


@route("GET", r"/api/deploy/apps/(?P<uuid>[\w-]+)/envs")
def r_cf_envs(req, m):
    # Les valeurs (mots de passe, clés) restent sur le serveur : la page les demande une par une, quand on veut les voir
    return [dict(e, value="", filled=bool(e["value"])) for e in deployer.require().envs(m["uuid"])]


@route("GET", r"/api/deploy/apps/(?P<uuid>[\w-]+)/envs/(?P<env>[\w-]+)")
def r_cf_env_value(req, m):
    e = next((e for e in deployer.require().envs(m["uuid"]) if e["uuid"] == m["env"]), None)
    if not e:
        raise ApiError(_("Variable introuvable"), 404)
    return {"value": e["value"]}


@route("POST", r"/api/deploy/apps/(?P<uuid>[\w-]+)/envs")
def r_cf_env_set(req, m):
    d = req.json()
    deployer.require().set_env(m["uuid"], d.get("key", ""), str(d.get("value", "")), bool(d.get("create")))
    return {"ok": True}


@route("DELETE", r"/api/deploy/apps/(?P<uuid>[\w-]+)/envs/(?P<env>[\w-]+)")
def r_cf_env_del(req, m):
    deployer.require().delete_env(m["uuid"], m["env"])
    return {"ok": True}


@route("GET", r"/api/deploy/apps/(?P<uuid>[\w-]+)/rollback")
def r_cf_rollback_list(req, m):
    return deployer.require().rollback_images(m["uuid"])


@route("POST", r"/api/deploy/apps/(?P<uuid>[\w-]+)/rollback")
def r_cf_rollback(req, m):
    return deployer.require().rollback(m["uuid"], req.json().get("commit", ""))


@route("GET", r"/api/deploy/resources")
def r_cf_resources(req, m):
    if req.q("fresh"):
        deployer.require().invalidate()
    return deployer.require().resources()


@route("GET", r"/api/deploy/meta")
def r_cf_meta(req, m):
    # ?provider=… : tester un outil avant de l'avoir choisi
    return (deployer.MODULES.get(req.q("provider")) or deployer.require()).meta()
