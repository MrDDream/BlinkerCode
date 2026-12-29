"""Routes : Git et copies de travail."""
from .. import branches, points, projects
from .routing import S, route


# Git
@route("GET", r"/api/projects/" + S + r"/git")
def r_git(req, m):
    return projects.git_info(m["slug"])


@route("GET", r"/api/projects/" + S + r"/git/diff")
def r_git_diff(req, m):
    if req.mobile:
        projects.changed_only(m["slug"], req.q("path"))
    return {"diff": projects.git_diff(m["slug"], req.q("path"))}


@route("POST", r"/api/projects/" + S + r"/git/commit")
def r_git_commit(req, m):
    d = req.json()
    paths = d.get("paths")
    return {"output": projects.git_commit(m["slug"], d.get("message", ""), bool(d.get("push")),
                                          paths if isinstance(paths, list) else [])}


@route("GET", r"/api/projects/" + S + r"/git/branches")
def r_git_branches(req, m):
    return projects.git_branches(m["slug"])


@route("POST", r"/api/projects/" + S + r"/git/checkout")
def r_git_checkout(req, m):
    d = req.json()
    return {"output": projects.git_checkout(m["slug"], d.get("branch", ""), bool(d.get("create")))}


@route("GET", r"/api/projects/" + S + r"/git/log")
def r_git_log(req, m):
    return projects.git_log(m["slug"], req.number("skip"), req.number("n", 30, 1, 100))


@route("GET", r"/api/projects/" + S + r"/git/show")
def r_git_show(req, m):
    return projects.git_show(m["slug"], req.q("rev"))


@route("POST", r"/api/projects/" + S + r"/git/init")
def r_git_init(req, m):
    return {"output": projects.git_init(m["slug"])}


@route("POST", r"/api/projects/" + S + r"/git/fetch")
def r_git_fetch(req, m):
    return projects.git_fetch(m["slug"], force=bool(req.json().get("force")))


@route("POST", r"/api/projects/" + S + r"/git/remote")
def r_git_remote(req, m):
    return projects.git_set_remote(m["slug"], req.json().get("url", ""))


@route("POST", r"/api/projects/" + S + r"/git/pull")
def r_git_pull(req, m):
    return {"output": projects.git_pull(m["slug"])}


@route("POST", r"/api/projects/" + S + r"/git/suggest")
def r_git_suggest(req, m):
    return {"message": projects.suggest_commit(m["slug"])}


# Branches en parallèle : une copie de travail par branche (~/projets/.branches/<projet>/<branche>)
@route("GET", r"/api/projects/" + S + r"/branches")
def r_copies(req, m):
    return branches.list_copies(m["slug"])


@route("POST", r"/api/projects/" + S + r"/branches")
def r_copy_create(req, m):
    d = req.json()
    return branches.create(m["slug"], d.get("branch", ""), d.get("base") or None)


@route("POST", r"/api/projects/" + S + r"/branches/merge")
def r_copy_merge(req, m):
    return branches.merge(m["slug"], req.json().get("branch", ""))


@route("POST", r"/api/projects/" + S + r"/branches/remove")
def r_copy_remove(req, m):
    d = req.json()
    return branches.remove(m["slug"], d.get("branch", ""), bool(d.get("delete_branch")), bool(d.get("force")))


# Points de retour : état des fichiers avant chaque message
@route("GET", r"/api/projects/" + S + r"/points")
def r_points(req, m):
    return points.listing(m["slug"], req.q("branch") or None)


@route("GET", r"/api/projects/" + S + r"/points/(?P<id>\d{13})")
def r_point(req, m):
    return points.compare(m["slug"], m["id"])


@route("POST", r"/api/projects/" + S + r"/points/(?P<id>\d{13})")
def r_point_restore(req, m):
    return points.restore(m["slug"], m["id"], bool(req.json().get("force")))
