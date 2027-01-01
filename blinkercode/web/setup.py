"""Routes : assistant de premier lancement, installations et connexion des IA. Interface web seulement : aucune n'est ouverte
aux téléphones (voir mobile_routes.py)."""
from concurrent.futures import ThreadPoolExecutor

from .. import agent_login, agents, config, coolify, deployer, dokploy, installer
from .routing import route

A = r"(?P<agent>claude|codex|antigravity)"


@route("GET", r"/api/setup")
def r_setup(req, m):
    """`?recheck=1` : redemande l'état des comptes aux IA."""
    force = "recheck=1" in req.path
    ids = list(agents.AGENTS)
    with ThreadPoolExecutor(5) as pool:
        admin, accounts = pool.submit(installer.admin, force), {a: pool.submit(agent_login.account, a, force) for a in ids}
        return {"first": config.get("setup") == "todo", "job": installer.progress(), "admin": admin.result(),
                "agents": [{"id": a, "label": agents.get(a).label, "installed": agents.get(a).available(), "account": accounts[a].result(), "cpu": agent_login.processor(a)} for a in ids],
                "deploy": {"provider": deployer.provider_id(), "coolify": coolify.configured(), "dokploy": dokploy.configured()},
                "initial_password": (config.DATA_DIR / "mot-de-passe-initial.txt").exists()}


@route("PUT", r"/api/setup")
def r_setup_done(req, m):
    config.update(setup="done" if req.json().get("done") is True else "todo")
    return {"ok": True}


@route("GET", r"/api/setup/job")
def r_job(req, m):
    return {"job": installer.progress()}


@route("POST", r"/api/setup/job")
def r_job_start(req, m):
    d = req.json()
    return {"job": installer.start(str(d.get("kind") or ""), d, installer.host_name(req.headers.get("Host")))}


@route("DELETE", r"/api/setup/job")
def r_job_dismiss(req, m):
    installer.dismiss()
    return {"job": None}


@route("POST", r"/api/setup/link")
def r_link(req, m):
    return {"job": installer.link(req.json())}


@route("POST", r"/api/setup/key")
def r_key(req, m):
    d = req.json()
    installer.use_key(str(d.get("tool") or ""), str(d.get("key") or ""), installer.host_name(req.headers.get("Host")))
    return {"ok": True}


@route("POST", r"/api/setup/terminal")
def r_terminal(req, m):
    return {"name": installer.open_terminal(str(req.json().get("kind") or ""))}


@route("DELETE", r"/api/setup/admin")
def r_admin_remove(req, m):
    installer.remove_admin()
    return {"admin": installer.admin(force=True)}


@route("GET", r"/api/setup/login/" + A)
def r_login(req, m):
    return agent_login.state(m["agent"])


@route("POST", r"/api/setup/login/" + A)
def r_login_start(req, m):
    return agent_login.begin(m["agent"])


@route("PUT", r"/api/setup/login/" + A)
def r_login_code(req, m):
    return agent_login.send(m["agent"], req.json().get("code"))


@route("DELETE", r"/api/setup/login/" + A)
def r_login_cancel(req, m):
    agent_login.cancel(m["agent"])
    return {"ok": True}


@route("POST", r"/api/setup/logout/" + A)
def r_logout(req, m):
    return {"account": agent_login.logout(m["agent"])}
