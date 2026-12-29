"""Passer une conversation à une autre IA : de quoi reprendre le travail, sans rien demander à la première.

Son quota est peut-être épuisé : le résumé est donc tiré de la conversation enregistrée, pas écrit par elle. La
conversation entière part en fichier joint, dans le dossier du projet ignoré par Git (attachments.py)."""
import time

from . import agents, attachments, chat, claude, config, projects
from .i18n import _
from .util import ApiError

MAX_FILE = 3 * 1024 * 1024
MESSAGES = 20_000


def _cut(text, n):
    text = (text or "").strip()
    return text if len(text) <= n else text[:n].rstrip() + "…"


def _quote(text):
    return "\n".join("> " + x for x in text.splitlines())


def _whole(messages, name, who):
    out = [f"# {name}", ""]
    for m in messages:
        text = (m.get("text") or "").strip()
        if m["role"] == "tool":
            out.append(f"- [{text}] {_cut(str(m.get('detail') or ''), 300)}")
        elif text:
            out += ["", "## " + (_("Moi") if m["role"] == "user" else who), "", text, ""]
    data = "\n".join(out).encode("utf-8", "replace")
    if len(data) > MAX_FILE:  # la fin compte plus que le début
        data = (_("(Début retiré : conversation trop longue)") + "\n\n").encode() + data[-MAX_FILE:].decode("utf-8", "ignore").encode()
    return data


def prepare(slug, branch=None, agent="claude", sid=""):
    """{text, file} : le message à relire avant de l'envoyer à l'autre IA, et la conversation jointe."""
    projects.project_dir(slug)
    ag = agents.get(agent)
    if not sid:
        sid, _f = chat._live_file(slug, branch, agent, claude.repo_state(slug, branch, agent))
    messages = chat.with_files(chat._messages(slug, branch, agent, sid, MESSAGES)["messages"]) if sid else []
    asked = [m["text"].strip() for m in messages if m["role"] == "user" and (m.get("text") or "").strip()]
    if not asked:
        raise ApiError(_("Cette conversation est vide : rien à transmettre"), 409)
    said = [m["text"].strip() for m in messages if m["role"] == "assistant" and (m.get("text") or "").strip()]
    parts = [_("Tu reprends un travail commencé avec {agent} dans ce même dossier. Lis ce résumé, vérifie l'état actuel des fichiers, puis continue là où il s'est arrêté.", agent=ag.short),
             _("Ma demande de départ :") + "\n" + _quote(_cut(asked[0], 700))]
    if len(asked) > 1:
        parts.append(_("Mes derniers messages :") + "\n" + "\n".join("- " + " ".join(_cut(x, 350).split()) for x in asked[1:][-4:]))
    if said:
        parts.append(_("Dernière réponse de {agent} :", agent=ag.short) + "\n" + _quote(_cut(said[-1], 1000)))
    try:
        edited = chat.files(slug, branch, agent, sid)["edited"]
    except ApiError:
        edited = []
    if edited:
        more = len(edited) - 15
        parts.append(_("Fichiers modifiés pendant cette conversation :") + "\n" + "\n".join(f"- {f['path']}" for f in edited[:15])
                     + ("\n" + _("- et {n} autres", n=more) if more > 0 else ""))
    parts.append(_("La conversation complète est dans le fichier joint : ne la lis que s'il te manque quelque chose."))
    data = _whole(messages, config.project_meta(slug).get("name") or slug, ag.short)
    f = attachments.create(slug, f"conversation-{agent}-{time.strftime('%Y-%m-%d')}.md", len(data), branch)
    attachments.write(f["id"], 0, data)
    return {"text": "\n\n".join(parts), "file": {"id": f["id"], "name": f["name"]}}
