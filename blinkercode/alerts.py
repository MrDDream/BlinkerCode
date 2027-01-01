"""Alertes pour les téléphones : un agent a fini, pose une question, ou une tâche se termine.

L'application garde une requête ouverte (GET /api/alerts) à laquelle BlinkerCode répond dès qu'il y a du nouveau : rien ne
passe par un service extérieur. Une seule alerte par conversation, la dernière ; « clear » retire celle qui n'a plus
lieu d'être (réponse donnée depuis l'ordinateur, par exemple)."""
import re
import threading
import time

from . import config, points
from .i18n import _

MIN_BUSY = 8     # s : une réponse plus rapide que ça a été lue sur place
KEEP = 60
WHOLE = 400       # question lisible en entier dans une notification : au-delà, on répond dans l'application
SHORT = 140       # extrait d'une réponse : l'essentiel d'un coup d'œil, la suite est dans l'application
QUOTA = 90        # % utilisé à partir duquel on prévient
HOLD = 240       # s d'attente au plus : le téléphone l'allonge tant qu'aucun proxy ne coupe, il se réveille moins souvent
_cond = threading.Condition()
_items = []      # du plus ancien au plus récent
_last = int(time.time() * 1000)
_seen = {}       # session -> {"phase", "since", "question", "told"}
_tasks = None
_asked = None
_quota = {"at": 0.0, "told": None}  # limites déjà annoncées -> heure de remise à zéro


def push(key, kind, **data):
    """`kind` : question, done, failed ou clear."""
    global _last
    with _cond:
        _last = max(_last + 1, int(time.time() * 1000))  # l'heure : les numéros continuent de monter après un redémarrage
        _items[:] = [a for a in _items if a["key"] != key][-KEEP + 1:]
        _items.append({"id": _last, "key": key, "kind": kind, **data})
        _cond.notify_all()


def after(last, hold=0):
    """Alertes plus récentes que `last` ; attend jusqu'à `hold` secondes. `last` = 0 : seulement le numéro actuel."""
    def new():
        return [a for a in _items if a["id"] > last]
    with _cond:
        if last <= 0:
            return {"last": _last, "alerts": []}
        _cond.wait_for(new, max(0, min(hold, HOLD)))
        found = new()
        return {"last": found[-1]["id"] if found else last, "alerts": [dict(a) for a in found]}


_MARKS = [(re.compile(a, re.M | re.S), b) for a, b in (
    (r"^ *(```|~~~).*?(^ *\1`*~* *$|\Z)", ""),                         # blocs de code
    (r"^ *\|[^\n]*$", ""),                                                # tableaux
    (r"^ {0,3}#{1,6} +", ""), (r"^ {0,3}(> ?)+", ""), (r"^ *([-*_] *){3,}$", ""),
    (r"^ *[-*+] +(\[[ xX]\] +)?", "• "),
    (r"!\[([^\]\n]*)\]\([^)\n]*\)", r"\1"), (r"\[([^\]\n]+)\]\([^)\n]*\)", r"\1"),
    (r"(\*\*|~~)(?=\S)(.+?)(?<=\S)\1", r"\2"), (r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w|\.\w)", r"\1"),
    (r"(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=\S)\*(?![\w*])", r"\1"), (r"(?<!\w)_(?=[^\s_])([^_\n]+?)(?<=\S)_(?!\w)", r"\1"))]


def plain(text):
    """Markdown en texte simple : une notification afficherait les signes tels quels. Le code entre ` reste intact."""
    text = text or ""
    for rx, by in _MARKS[:2]:
        text = rx.sub(by, text)
    code = []
    text = re.sub(r"(`+)([^`\n]+)\1", lambda m: code.append(m[2].strip()) or f"\0{len(code) - 1}\0", text)
    for rx, by in _MARKS[2:]:
        text = rx.sub(by, text)
    return " ".join(re.sub(r"\0(\d+)\0", lambda m: code[int(m[1])], text).split())


def short(text, limit=SHORT):
    """Début du texte, coupé à la fin d'une phrase si possible, sinon entre deux mots."""
    text = plain(text)
    if len(text) <= limit:
        return text
    cut = text[:limit + 1]
    ends = [m.start() + 1 for m in re.finditer(r"[.!?…](?= )", cut)]
    if ends and ends[-1] >= limit // 3:
        return cut[:ends[-1]]
    head = cut[:limit]
    return (cut[:cut.rfind(" ")] if cut.rfind(" ") > limit // 2 else head).rstrip(" ,;:•(«-–—") + "…"


def _excerpt(r):
    """Début de la dernière réponse de l'agent."""
    from . import chat
    try:
        for m in reversed(chat.state(r["slug"], r["branch"], r["agent"])["messages"] or []):
            if m["role"] == "user":
                break
            if m["role"] == "assistant" and (m.get("text") or "").strip():
                return short(m["text"])
    except Exception:  # noqa: BLE001 — l'alerte part quand même, sans extrait
        pass
    return ""


def _menu(r):
    from . import chat
    try:
        return chat.parse_menu(chat._screen(r["tmux"])) or {}
    except Exception:  # noqa: BLE001
        return {}


def _question(r):
    """Texte de la question et, si elle tient en entier dans une notification, de quoi y répondre."""
    from . import chat, prompts
    try:
        screen = chat._screen(r["tmux"])
        if r["agent"] in ("claude", "antigravity"):
            sid, f = chat._live_file(r["slug"], r["branch"], r["agent"], {"alive": True, "name": r["tmux"], "created": r["started"]})
            form = chat._form(r["agent"], sid, f, screen, "waiting")
            if form:  # plusieurs choix ou réponse libre : dans l'application
                return form["questions"][0]["question"], None
        raw = chat.whole(r["tmux"], chat.parse_menu(screen))
        if prompts.is_plan(r["agent"], raw):  # à lire avant d'approuver : dans l'application
            sid = chat._live_file(r["slug"], r["branch"], r["agent"], {"alive": True, "name": r["tmux"], "created": r["started"]})[0]
            title = next((x for x in prompts.plan(sid, screen, raw)["text"].splitlines() if x.strip()), "")
            return _("Plan à approuver : {title}", title=title.lstrip("# ")) if title else _("Un plan est à approuver"), None
        menu = prompts.shown(r["agent"], raw) or {}
    except Exception:  # noqa: BLE001 — l'alerte part quand même
        return r["question"], None
    text = menu.get("question") or r["question"]
    whole = menu and len(text) <= WHOLE and not text.startswith("…") and len(menu["options"]) <= 4 and all(len(o) <= 300 for o in menu["options"])
    return text, {"id": menu["id"], "options": menu["options"]} if whole else None


def _ask(key, r, where):
    text, menu = _question(r)
    push(key, "question", text=plain(text)[:WHOLE], menu=menu, **where)


def _said(r):
    """Dernier message de la personne dans cette session."""
    from . import chat
    time.sleep(1)  # l'agent l'écrit dans sa conversation un instant après
    sid, _f = chat._live_file(r["slug"], r["branch"], r["agent"], {"alive": True, "name": r["tmux"], "created": r["started"]})
    msgs = chat._messages(r["slug"], r["branch"], r["agent"], sid, 10)["messages"] if sid else []
    return next((m.get("text") for m in reversed(msgs) if m.get("role") == "user"), "")


def repeated(r):
    """La même question, mot pour mot, est revenue après une réponse : entre deux relevés, rien d'autre ne le montre."""
    from . import chat
    was = _seen.get(r["key"])
    if not was or was["phase"] != "waiting" or r["status"] != "waiting":
        return False
    at = chat.answered_at(r["tmux"])  # 2 s : le relevé peut dater d'avant la réponse
    return was.get("asked", 0) < at <= time.time() - 2


def _session(r, now):
    key = r["key"]
    was = _seen.get(key)
    status = r["status"] if r["alive"] else ""
    if was is None:  # déjà là au démarrage : rien à annoncer
        _seen[key] = {"phase": status, "since": now, "question": r["question"], "told": False}
        return
    where = {"slug": r["slug"], "agent": r["agent"], "branch": r["branch"], "name": r["name"], "open": "chat"}
    if status == "busy":
        if was["phase"] in ("idle", "") and r["slug"] != config.FREE:
            points.typed(r["slug"], r["branch"], r["agent"], lambda: _said(r))
        if was["phase"] != "busy":
            if was["phase"] != "settling":
                was["since"] = now
            if was["told"]:
                push(key, "clear", **where)
            was.update(phase="busy", told=False)
        return
    if status == "waiting":
        question = r["question"] or _menu(r).get("question") or ""
        if was["phase"] != "waiting" or (question and question != was["question"]) or repeated(r):
            was.update(phase="waiting", question=question, told=True, asked=time.time())
            _ask(key, r, where)
        return
    if was["phase"] == "busy" and status:
        was["phase"] = "settling"  # confirmé au passage suivant : entre deux étapes, l'agent peut paraître au repos
        return
    if was["phase"] == "settling" and status:
        menu = _menu(r) if r["agent"] == "claude" else {}
        if menu.get("numbered"):
            was.update(phase="waiting", question=menu.get("question") or "", told=True, asked=time.time())
            _ask(key, r, where)
            return
        if now - was["since"] >= MIN_BUSY:
            was["told"] = True
            push(key, "done", text=_excerpt(r), **where)
    elif was["phase"] == "waiting":
        if status and r["agent"] == "claude" and _menu(r).get("numbered"):
            return
        if was["told"]:
            push(key, "clear", **where)
            was["told"] = False
    was["phase"] = status


def _tell_quota(agent, x, near):
    """Même alerte vers le service de notification (ntfy, Gotify, Discord)."""
    from . import agents, notify
    if config.get("notify_quota") is False:
        return
    who = agents.get(agent).short
    title = _("{agent} : quota bientôt atteint", agent=who) if near else _("{agent} : quota de nouveau disponible", agent=who)
    notify.send(title, f"{x['label']} · {round(x['used'])} %", tags=["hourglass" if near else "white_check_mark"])


def quotas(limits, now):
    """Prévient une fois par période quand une limite approche, puis quand elle est remise à zéro.
    `limits` : [(agent, limite)] déjà relevées ; rien n'est demandé aux agents pour cela."""
    first = _quota["told"] is None
    told = _quota["told"] = _quota["told"] or {}
    for agent, x in limits:
        key, reset = f"quota:{agent}:{x['id']}", x.get("resets_at") or 0
        over = x["used"] >= QUOTA and (not reset or reset > now)
        data = {"slug": "", "agent": agent, "branch": None, "name": x["label"], "open": "usage"}
        if over and (key not in told or reset > told[key] + 3600):
            told[key] = reset
            if not first:
                push(key, "quota", text="", used=round(x["used"]), resets=reset, **data)
                _tell_quota(agent, x, True)
        elif key in told and not over and (x["used"] < QUOTA - 10 or (reset or told[key]) < now or told[key] < now):
            del told[key]
            push(key, "quota_reset", text="", **data)
            _tell_quota(agent, x, False)


def _compared(ended):
    """Tâches qui font partie d'une comparaison : une seule alerte, quand toutes les IA ont fini."""
    from . import versus
    out = set()
    if ended:
        for c in versus.listing():
            mine = set(c["tasks"]) & {t["id"] for t in ended}
            out |= mine
            if mine and not c["running"] and not c["closed"]:
                push("versus:" + c["id"], "done", slug=c["slug"], agent="", branch=None, name=c["name"], open="versus:" + c["id"],
                     title=_("Correction prête : à relire") if c.get("kind") == "fix" else _("Comparaison terminée : choisis une version"), text=short(c["prompt"]))
    return out


def watch(repos, task_list, delegations):
    """Appelé à chaque relevé des sessions (events.py)."""
    global _tasks, _asked
    now = time.time()
    for r in repos:
        _session(r, now)
    for key in set(_seen) - {r["key"] for r in repos}:
        if _seen.pop(key)["told"]:
            push(key, "clear")

    if now - _quota["at"] > 60:
        _quota["at"] = now
        from . import usage
        quotas(usage.known(), now)

    state = {t["id"]: t["status"] for t in task_list}
    ended = [t for t in task_list if (_tasks or {}).get(t["id"]) == "running" and t["status"] != "running"]
    duel = _compared(ended)
    for t in ended:
        if t["id"] not in duel:
            text = (t.get("result") or {}).get("text") or t.get("last") or t.get("prompt") or ""
            push("task:" + t["id"], "done" if t["status"] == "ok" else "failed", slug=t["slug"], agent=t.get("agent") or "claude", branch=None,
                 name=t.get("title") or t["name"], open="schedules" if t.get("title") else "tasks", text=short(text))
    _tasks = state

    asked = {d["id"]: d for d in delegations if d["status"] == "pending"}
    if _asked is not None:
        for i in set(asked) - _asked:
            d = asked[i]
            push("ask:" + i, "question", slug=d["slug"], agent=d["source"], branch=d.get("branch"), open="chat", delegate=d["agent"],
                 name=config.project_meta(d["slug"]).get("name") or d["slug"], text=short(d["prompt"]))
        for i in _asked - set(asked):
            push("ask:" + i, "clear")
    _asked = set(asked)
