"""Routes : projets, icônes, fichiers, corbeille."""
import json
import mimetypes
import re
import urllib.parse

from .. import config, deployer, projects
from ..i18n import _
from ..util import ApiError, log_activity
from .agents import send_open
from .live import _attach_app
from .. import devserver, preview
from .routing import MAX_UPLOAD, PDF, S, SAFE_INLINE, route


@route("GET", r"/api/projects")
def r_projects(req, m):
    return _attach_app(projects.list_projects())


@route("POST", r"/api/projects")
def r_create(req, m):
    return projects.create_project(projects.from_phone(req.json()) if req.mobile else req.json())


@route("POST", r"/api/folders")
def r_folder(req, m):
    return projects.create_folder(req.json().get("name", ""))


@route("GET", r"/api/projects/" + S)
def r_project(req, m):
    info = projects.details(m["slug"])
    _attach_app([info])
    # suggestion de liaison d'après l'URL du dépôt
    if deployer.configured() and not info.get("app_id") and info.get("remote"):
        norm = lambda u: re.sub(r"(\.git)?/?$", "", re.sub(r"^(https?://|git@)", "", u).replace(":", "/"))
        try:
            for a in deployer.require().apps():
                if a["repo"] and norm(a["repo"]).endswith(norm(info["remote"]).split("/", 1)[-1]):
                    info["app_suggestion"] = a
                    break
        except ApiError:
            pass
    return info


@route("DELETE", r"/api/projects/" + S)
def r_project_delete(req, m):
    if req.json().get("confirm") != m["slug"]:
        raise ApiError(_("Confirmation manquante"))
    return projects.delete_project(m["slug"])


@route("PATCH", r"/api/projects/" + S)
def r_project_patch(req, m):
    projects.project_dir(m["slug"])
    data = req.json()
    vals = {k: data[k] for k in ("name", "description") if k in data}
    if "name" in vals:
        vals["name"] = projects.clean_name(vals["name"])
    if "app_id" in data:
        if not deployer.meta_key():
            raise ApiError(_("Aucun outil de déploiement n'est configuré"))
        vals[deployer.meta_key()] = str(data["app_id"] or "") or None
    if "tags" in data:
        # null ou liste vide : retour à la détection automatique
        vals["tags"] = [str(t).strip()[:30] for t in (data["tags"] or []) if str(t).strip()][:12] or None
    if "platforms" in data:
        if data["platforms"] is None:
            vals["platforms"] = None
        else:
            bad = [x for x in data["platforms"] if x not in projects.PLATFORM_ORDER]
            if bad:
                raise ApiError(_("Plateforme inconnue : {names}", names=", ".join(map(str, bad))))
            vals["platforms"] = sorted(set(data["platforms"]), key=projects.PLATFORM_ORDER.index)
    config.set_project_meta(m["slug"], **vals)
    return {"ok": True}


@route("GET", r"/api/projects/" + S + r"/icon")
def r_icon(req, m):
    projects.project_dir(m["slug"])
    f = projects.icon_file(m["slug"])
    if not f:
        raise ApiError(_("Pas d'icône"), 404)
    ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    if ctype not in SAFE_INLINE:
        ctype = "application/octet-stream"
    data = f.read_bytes()
    req.send_response(200)
    req.send_header("Content-Type", ctype)
    req.send_header("Content-Length", str(len(data)))
    req.send_header("Cache-Control", "private, max-age=604800")
    req.send_header("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'")
    req.send_header("X-Content-Type-Options", "nosniff")
    req.end_headers()
    req.wfile.write(data)
    return Ellipsis


@route("PUT", r"/api/projects/" + S + r"/icon")
def r_icon_upload(req, m):
    length = req.body_length()
    if length > projects.ICON_MAX:
        raise ApiError(_("Image trop grosse (2 Mo max)"), 413)
    data = req.rfile.read(length) if length else b""
    name = req.q("name") or ""
    return {"icon": projects.set_icon(m["slug"], data, name.rsplit(".", 1)[-1] if "." in name else "")}


@route("POST", r"/api/projects/" + S + r"/icon")
def r_icon_from_repo(req, m):
    return {"icon": projects.set_icon_from_repo(m["slug"], req.json().get("path", ""))}


@route("DELETE", r"/api/projects/" + S + r"/icon")
def r_icon_delete(req, m):
    projects.project_dir(m["slug"])
    projects.remove_icon(m["slug"])
    return {"icon": 0}


@route("GET", r"/api/projects/" + S + r"/icon/candidates")
def r_icon_candidates(req, m):
    return projects.icon_candidates(m["slug"])


def _reduced(req):
    """Vrai si une application reçoit la liste ou le texte réduits. Un PC qui a le droit de modifier peut demander ceux de l'interface web (« full »)."""
    return req.app and not (req.desk and req.q("full") and req.may("edit"))


def _phone_files(req):
    if not req.may("files"):
        raise ApiError(_("La lecture des fichiers n'est pas autorisée pour cet appareil : autorise-la dans Mon compte › Appareils, sur le web"), 403)


@route("GET", r"/api/projects/" + S + r"/tree")
def r_tree(req, m):
    if _reduced(req):
        _phone_files(req)
        return projects.phone_tree(m["slug"], req.q("path"))
    return projects.tree(m["slug"], req.q("path"))


@route("GET", r"/api/projects/" + S + r"/file")
def r_file(req, m):
    if _reduced(req):
        _phone_files(req)
        f = projects.phone_file(m["slug"], req.q("path"))
        if req.q("raw"):
            return send_open(req, f.name, mimetypes.guess_type(f.name)[0] or "application/octet-stream", open(f, "rb"))
        return projects.phone_text(f, req.q("path"))
    return projects.read_file(m["slug"], req.q("path"))


@route("PUT", r"/api/projects/" + S + r"/file")
def r_file_put(req, m):
    d = req.json()
    return {"version": projects.write_file(m["slug"], req.q("path"), str(d.get("content") or ""), str(d.get("version") or ""))}


@route("POST", r"/api/projects/" + S + r"/mkdir")
def r_mkdir(req, m):
    projects.mkdir(m["slug"], req.json().get("path", ""))
    return {"ok": True}


@route("POST", r"/api/projects/" + S + r"/newfile")
def r_newfile(req, m):
    projects.newfile(m["slug"], req.json().get("path", ""))
    return {"ok": True}


@route("POST", r"/api/projects/" + S + r"/rename")
def r_rename(req, m):
    d = req.json()
    projects.rename(m["slug"], d.get("from", ""), d.get("to", ""))
    return {"ok": True}


@route("POST", r"/api/projects/" + S + r"/delete")
def r_delete(req, m):
    return projects.delete(m["slug"], req.json().get("path", ""))


@route("GET", r"/api/projects/" + S + r"/files")
def r_files(req, m):
    return projects.all_files(m["slug"])


@route("GET", r"/api/projects/" + S + r"/commands")
def r_commands(req, m):
    return projects.commands(m["slug"])


@route("PUT", r"/api/projects/" + S + r"/commands")
def r_commands_put(req, m):
    return projects.set_commands(m["slug"], req.json().get("commands"))


@route("POST", r"/api/projects/" + S + r"/run")
def r_run(req, m):
    projects.run_command(m["slug"], req.json().get("cmd", ""))
    return {"ok": True}


# Corbeille
@route("GET", r"/api/trash")
def r_trash(req, m):
    return projects.list_trash()


@route("POST", r"/api/trash/(?P<id>[\w-]+)/restore")
def r_trash_restore(req, m):
    return projects.restore_trash(m["id"])


@route("DELETE", r"/api/trash/(?P<id>[\w-]+)")
def r_trash_purge(req, m):
    projects._trash_item(m["id"])
    projects.purge_trash(m["id"])
    return {"ok": True}


@route("DELETE", r"/api/trash")
def r_trash_empty(req, m):
    projects.purge_trash()
    log_activity(_("Corbeille vidée"), "file")
    return {"ok": True}


@route("PUT", r"/api/projects/" + S + r"/upload")
def r_upload(req, m):
    length = req.body_length()
    if length > MAX_UPLOAD:
        raise ApiError(_("Fichier trop gros (512 Mo max)"), 413)
    data = req.rfile.read(length) if length else b""
    projects.write_bytes(m["slug"], req.q("path"), data)
    return {"ok": True}


@route("GET", r"/api/projects/" + S + r"/download")
def r_download(req, m):
    base = projects.project_dir(m["slug"])
    f = projects.safe_path(base, req.q("path"))
    if not f.is_file():
        raise ApiError(_("Fichier introuvable"), 404)
    ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    inline = (ctype in SAFE_INLINE or ctype == PDF) and req.q("inline") == "1"
    req.send_response(200)
    req.send_header("Content-Type", ctype if inline else "application/octet-stream")
    req.send_header("Content-Length", str(f.stat().st_size))
    disp = "inline" if inline else "attachment"
    req.send_header("Content-Disposition", f"{disp}; filename*=UTF-8''{urllib.parse.quote(f.name)}")
    if not (inline and ctype == PDF):
        req.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
    req.send_header("X-Content-Type-Options", "nosniff")
    req.end_headers()
    with open(f, "rb") as fh:
        while chunk := fh.read(65536):
            req.wfile.write(chunk)
    return Ellipsis


# Aperçu du site : serveur de développement ou dossier du projet, affiché à travers BlinkerCode
def _phone(req):
    """Vrai si la demande vient d'une application ; refusée tant que l'aperçu n'est pas autorisé pour cet appareil."""
    if not req.may("preview"):
        raise ApiError(_("L'aperçu du site n'est pas autorisé pour cet appareil : autorise-le dans Mon compte › Appareils, sur le web"), 403)
    return req.app


@route("GET", r"/api/projects/" + S + r"/site")
def r_site(req, m):
    if _phone(req):
        src, server = preview.sources(m["slug"]), devserver.state(m["slug"])
        return {"here": src["here"], "folders": src["folders"], "error": src["error"], "command": (devserver.commands(m["slug"]) or [""])[0],
                "server": server and {k: server[k] for k in ("running", "code", "output")}}
    return {**preview.sources(m["slug"]), "server": devserver.state(m["slug"]), "commands": devserver.commands(m["slug"]), "path": str(projects.project_dir(m["slug"]))}


@route("POST", r"/api/projects/" + S + r"/site")
def r_site_open(req, m):
    d = req.json()
    if _phone(req):
        return preview.start_phone(m["slug"], d.get("port"), d.get("folder"))
    return preview.start(m["slug"], d.get("port"), d.get("folder"))


@route("GET", r"/api/projects/" + S + r"/site/version")
def r_site_version(req, m):
    return {"version": devserver.stamp(m["slug"], req.q("folder") or None)}


@route("POST", r"/api/projects/" + S + r"/site/server")
def r_site_server(req, m):
    if _phone(req):  # la commande déjà connue du projet, jamais une autre : le terminal reste fermé au téléphone
        return devserver.start(m["slug"], (devserver.commands(m["slug"]) or [""])[0])
    return devserver.start(m["slug"], req.json().get("cmd"))


@route("GET", r"/api/projects/" + S + r"/site/page")
def r_site_page(req, m):
    """Une page du site, pour l'application : une ligne d'en-têtes en JSON, puis le contenu."""
    if not _phone(req):
        raise ApiError("404", 404)
    meta, data = preview.page(m["slug"], req.q("t") or "", req.q("path") or "/", (req.q("accept") or "")[:300])
    data = json.dumps(meta).encode() + b"\n" + data
    req.send_response(200)
    req.send_header("Content-Type", "application/octet-stream")
    req.send_header("Content-Length", str(len(data)))
    req.end_headers()
    req.wfile.write(data)
    return Ellipsis


@route("DELETE", r"/api/projects/" + S + r"/site/server")
def r_site_server_stop(req, m):
    _phone(req)
    devserver.stop(m["slug"])
    return {"ok": True}
