"""Routes : skills, tâches planifiées, tâches de fond."""
from .. import agents, projects, schedules, skills, skills_import, tasks, triggers, versus
from ..i18n import _
from ..util import ApiError
from .routing import S, route


# Skills : consignes réutilisables, rattachées à des projets
NAME = r"(?P<name>[a-z0-9-]{1,64})"


@route("GET", r"/api/skills")
def r_skills(req, m):
    return skills.listing()


@route("POST", r"/api/skills")
def r_skill_create(req, m):
    return skills.save(req.json())


@route("POST", r"/api/skills/import")
def r_skill_import(req, m):
    return skills_import.run_import(req.json())


@route("PUT", r"/api/skills/" + NAME)
def r_skill_save(req, m):
    return skills.save(req.json(), m["name"])


@route("DELETE", r"/api/skills/" + NAME)
def r_skill_delete(req, m):
    skills.delete(m["name"])
    return {"ok": True}


@route("GET", r"/api/projects/" + S + r"/skills")
def r_project_skills(req, m):
    return skills.for_project(m["slug"])


@route("PUT", r"/api/projects/" + S + r"/skills")
def r_project_skills_set(req, m):
    return skills.attach(m["slug"], req.json().get("names"))


# Tâches planifiées
SID = r"(?P<id>[0-9a-f]{12})"


@route("GET", r"/api/schedules")
def r_schedules(req, m):
    return schedules.listing(req.q("project") or None)


@route("POST", r"/api/schedules")
def r_schedule_create(req, m):
    return schedules.save(req.json(), mobile=req.mobile)


@route("PATCH", r"/api/schedules/" + SID)
def r_schedule_save(req, m):
    return schedules.save(req.json(), m["id"], req.mobile)


@route("DELETE", r"/api/schedules/" + SID)
def r_schedule_delete(req, m):
    schedules.delete(m["id"])
    return {"ok": True}


@route("POST", r"/api/schedules/" + SID + r"/run")
def r_schedule_run(req, m):
    return schedules.run_now(m["id"])


# Tâches en arrière-plan
@route("GET", r"/api/tasks")
def r_tasks(req, m):
    return tasks.list_tasks(req.q("project") or None, req.number("limit", 20, 1, 500))


@route("POST", r"/api/projects/" + S + r"/tasks")
def r_task_start(req, m):
    d = req.json()
    agent = agents.get(d.get("agent") or "claude").id  # sans agent : Claude, comme avant
    return tasks.start(m["slug"], d.get("prompt", ""), d.get("mode") or agents.get(agent).default_mode(),
                       "" if d.get("kind") == "command" else d.get("kind") or "", bool(d.get("trust")), agent, model=d.get("model"))


@route("GET", r"/api/tasks/(?P<id>[\w-]+)")
def r_task(req, m):
    return tasks.state(m["id"], full=True)


@route("POST", r"/api/tasks/(?P<id>[\w-]+)/retry")
def r_task_retry(req, m):
    return tasks.retry(m["id"], bool(req.json().get("trust")))


@route("DELETE", r"/api/tasks")
def r_tasks_clear(req, m):
    if req.q("done") != "1":
        raise ApiError(_("Précise ?done=1"))
    return {"deleted": tasks.clear_finished()}


@route("POST", r"/api/tasks/(?P<id>[\w-]+)/stop")
def r_task_stop(req, m):
    tasks.stop(m["id"])
    return {"ok": True}


@route("DELETE", r"/api/tasks/(?P<id>[\w-]+)")
def r_task_delete(req, m):
    tasks.delete(m["id"])
    return {"ok": True}


# Comparer plusieurs IA sur la même demande
CID = r"(?P<id>[0-9a-f]{10})"


# Déploiement en échec : l'IA qui l'analyse (triggers.py)
@route("GET", r"/api/projects/" + S + r"/on-fail")
def r_on_fail(req, m):
    projects.project_dir(m["slug"])
    return triggers.view(m["slug"])


@route("PUT", r"/api/projects/" + S + r"/on-fail")
def r_on_fail_put(req, m):
    d = req.json()
    return triggers.configure(m["slug"], d, d.get("trust") is True)


@route("POST", r"/api/projects/" + S + r"/on-fail/fix")
def r_on_fail_fix(req, m):
    d = req.json()
    return triggers.fix(m["slug"], d.get("note"), d.get("trust") is True)


@route("GET", r"/api/versus")
def r_versus_list(req, m):
    return versus.listing()


@route("POST", r"/api/projects/" + S + r"/versus")
def r_versus_new(req, m):
    d = req.json()
    return versus.create(m["slug"], d.get("prompt"), d.get("runs"), bool(d.get("trust")), d.get("files"))


@route("GET", r"/api/versus/" + CID)
def r_versus(req, m):
    return versus.state(m["id"])


@route("GET", r"/api/versus/" + CID + r"/diff")
def r_versus_diff(req, m):
    return versus.diff(m["id"], req.q("branch"), phone=req.mobile)


@route("POST", r"/api/versus/" + CID + r"/keep")
def r_versus_keep(req, m):
    d = req.json()
    return versus.keep(m["id"], str(d.get("branch") or ""), str(d.get("mine") or ""))


@route("DELETE", r"/api/versus/" + CID)
def r_versus_discard(req, m):
    return versus.discard(m["id"])
