"""Routes : sessions des agents, conversations, utilisation."""
import os
import urllib.parse

from .. import agents, chat, claude, commands, config, points, projects, tokens, usage
from ..i18n import _
from ..util import ApiError
from .routing import S, SAFE_INLINE, route


# Claude
@route("GET", r"/api/sessions")
def r_sessions(req, m):
    return claude.list_sessions()


@route("GET", r"/api/repo-sessions")
def r_repo_sessions(req, m):
    return claude.list_repo_sessions(with_preview=req.q("preview") == "1", agent=req.q("agent") or None)


def _agent(req):
    """Agent de la session du dépôt : ?agent=claude (défaut), ?agent=codex, ?agent=antigravity…"""
    return agents.get(req.q("agent") or "claude").id


# Agents de code (Claude Code, Codex, Antigravity) : installés ?, modes, agent par défaut
@route("GET", r"/api/agents")
def r_agents(req, m):
    return agents.public_info(recheck=req.q("recheck") == "1")


@route("POST", r"/api/projects/" + S + r"/chat/title")
def r_chat_title(req, m):
    d = req.json()
    return chat.rename(m["slug"], d.get("title"), d.get("id") or "", req.q("branch") or None, _agent(req))


@route("GET", r"/api/projects/" + S + r"/agents/history")
def r_agent_history(req, m):
    projects.project_dir(m["slug"])
    return [config.titled(_agent(req), c) for c in agents.get(_agent(req)).history(m["slug"], req.number("limit", 8, 1, 60))]


@route("GET", r"/api/projects/" + S + r"/agents/history/(?P<sid>[\w-]+)")
def r_agent_transcript(req, m):
    projects.project_dir(m["slug"])
    t = config.titled(_agent(req), agents.get(_agent(req)).transcript(m["slug"], m["sid"]))
    return dict(t, messages=chat.with_files(t["messages"]))


@route("GET", r"/api/usage/history")
def r_usage_history(req, m):
    return tokens.report(req.number("days", 30), req.q("tz") or "UTC", req.q("per") or "day")


@route("GET", r"/api/claude/usage")
def r_claude_usage(req, m):
    return usage.summary()


@route("GET", r"/api/codex/usage")
def r_codex_usage(req, m):
    return usage.agent_summary("codex")


@route("GET", r"/api/agents/(?P<agent>[a-z]+)/usage")
def r_agent_usage(req, m):
    ag = agents.get(m["agent"])
    if ag.id == "claude":
        return usage.summary()
    if not ag.has_usage():
        raise ApiError(_("Agent inconnu"), 404)
    return usage.agent_summary(ag.id)


@route("GET", r"/api/claude/history")
def r_history_all(req, m):
    agent = req.q("agent") or None
    if agent is not None and agent not in agents.AGENTS:
        raise ApiError(_("Agent inconnu"))
    return projects.recent_conversations(req.number("limit", 20, 1, 100), agent, req.q("project") or None)


@route("POST", r"/api/projects/" + S + r"/claude/repo/send")
def r_repo_send(req, m):
    d = req.json()
    if str(d.get("text") or "").strip():
        points.before(m["slug"], req.q("branch") or None, str(d["text"]), _agent(req))
    return claude.repo_send(m["slug"], d.get("text"), d.get("key"), req.q("branch") or None, _agent(req))


# Conversation de la session ouverte (application Android) : messages, état, réponse aux questions de l'agent
@route("GET", r"/api/projects/" + S + r"/chat")
def r_chat(req, m):
    return chat.state(m["slug"], req.q("branch") or None, _agent(req), req.q("known"))


# Ce qu'on peut taper après « / »
@route("GET", r"/api/projects/" + S + r"/chat/commands")
def r_chat_commands(req, m):
    return commands.listing(m["slug"], req.q("branch") or None, _agent(req), req.q("stage"))


@route("POST", r"/api/projects/" + S + r"/chat/answer")
def r_chat_answer(req, m):
    d = req.json()
    return chat.answer(m["slug"], d.get("menu"), d.get("option"), req.q("branch") or None, _agent(req), d.get("text"))


@route("POST", r"/api/projects/" + S + r"/chat/form")
def r_chat_form(req, m):
    d = req.json()
    return chat.answer_form(m["slug"], d.get("id"), d.get("answers"), req.q("branch") or None, _agent(req))


@route("POST", r"/api/projects/" + S + r"/chat/send")
def r_chat_send(req, m):
    d = req.json()
    return chat.send_once(d.get("key"), m["slug"], d.get("text"), d.get("files"), req.q("branch") or None, _agent(req))


@route("POST", r"/api/projects/" + S + r"/chat/model")
def r_chat_model(req, m):
    d = req.json()  # « model », « mode » ou les deux ; absent : inchangé
    if "model" not in d and "mode" not in d:
        raise ApiError(_("Rien à changer"))
    return claude.repo_settings(m["slug"], str(d.get("model") or "") if "model" in d else None, str(d.get("mode") or "") if "mode" in d else None,
                                req.q("branch") or None, _agent(req))


def send_open(req, name, ctype, fh):
    """Fichier déjà ouvert, envoyé puis fermé. Seules les images sûres s'affichent, le reste se télécharge."""
    with fh:
        inline = ctype in SAFE_INLINE and ctype != "image/svg+xml" and not req.q("download")
        req.send_response(200)
        req.send_header("Content-Type", ctype if inline else "application/octet-stream")
        req.send_header("Content-Length", str(os.fstat(fh.fileno()).st_size))
        req.send_header("Content-Disposition", f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{urllib.parse.quote(name)}")
        req.send_header("X-Content-Type-Options", "nosniff")
        req.send_header("Cache-Control", "private, no-cache")
        req.end_headers()
        while chunk := fh.read(262_144):
            req.wfile.write(chunk)
    return Ellipsis


@route("GET", r"/api/projects/" + S + r"/chat/files")
def r_chat_files(req, m):
    return chat.files(m["slug"], req.q("branch") or None, _agent(req), req.q("sid"))


@route("GET", r"/api/projects/" + S + r"/chat/file")
def r_chat_file(req, m):
    if req.mobile:
        projects.phone_open(req.q("path"))
    if req.q("raw"):
        return send_open(req, *chat.open_file(m["slug"], req.q("path"), req.q("branch") or None, _agent(req), req.q("sid")))
    return chat.read_file(m["slug"], req.q("path"), req.q("branch") or None, _agent(req), req.q("sid"))


@route("POST", r"/api/projects/" + S + r"/claude/repo/resume")
def r_repo_resume(req, m):
    d = req.json()
    return claude.repo_resume(m["slug"], d.get("id", ""), _agent(req), d.get("model"), req.q("branch") or None)


@route("GET", r"/api/projects/" + S + r"/claude")
def r_claude(req, m):
    projects.project_dir(m["slug"])
    return claude.state(m["slug"])


@route("GET", r"/api/projects/" + S + r"/claude/history")
def r_claude_history(req, m):
    return [config.titled("claude", c) for c in projects.transcripts(m["slug"])]


@route("GET", r"/api/projects/" + S + r"/claude/history/(?P<sid>[\w-]+)")
def r_claude_transcript(req, m):
    t = config.titled("claude", projects.transcript(m["slug"], m["sid"]))
    return dict(t, messages=chat.with_files(t["messages"]))


@route("POST", r"/api/projects/" + S + r"/claude/start")
def r_claude_start(req, m):
    d = req.json()
    return claude.start(m["slug"], d.get("mode") or config.get("default_mode"), bool(d.get("continue")),
                        d.get("spawn") or None)


@route("POST", r"/api/projects/" + S + r"/claude/stop")
def r_claude_stop(req, m):
    claude.stop(m["slug"])
    return {"ok": True}


@route("POST", r"/api/projects/" + S + r"/claude/send")
def r_claude_send(req, m):
    """Réponse Oui / Non à la question que Claude pose (sessions en arrière-plan) : rien d'autre."""
    d = req.json()
    text = d.get("text")
    if text is not None:
        if text not in ("y", "n") or not isinstance(d.get("question"), str):
            raise ApiError(_("Réponse attendue : Oui ou Non, à une question précise"))
        st = claude.state(m["slug"], light=True)  # la question doit encore être posée
        if st.get("phase") != "question" or st.get("question") != d["question"]:
            raise ApiError(_("Cette question n'attend plus de réponse"), 409)
    return claude.send(m["slug"], text, d.get("key"))


# Session interactive du dépôt (tmux « nom-du-dossier » avec Claude dedans).
# ?branch=x : celle de la copie de travail de la branche x (tmux « nom-du-dossier@x »).
@route("GET", r"/api/projects/" + S + r"/claude/repo")
def r_repo_state(req, m):
    return claude.repo_state(m["slug"], req.q("branch") or None, _agent(req))


@route("POST", r"/api/projects/" + S + r"/claude/repo/open")
def r_repo_open(req, m):
    d = req.json()
    return claude.repo_open(m["slug"], d.get("mode") or None, bool(d.get("continue")), bool(d.get("rc")),
                            req.q("branch") or None, _agent(req), d.get("model"))


@route("POST", r"/api/projects/" + S + r"/claude/repo/(?P<act>rc|restart|kill)")
def r_repo_act(req, m):
    branch = req.q("branch") or None
    agent = _agent(req)
    if m["act"] == "rc":
        return claude.repo_remote_control(m["slug"], branch, agent)
    if m["act"] == "restart":
        return claude.repo_restart(m["slug"], branch, agent)
    claude.repo_kill(m["slug"], branch, agent=agent)
    return claude.repo_state(m["slug"], branch, agent)
