"""Résumé du jour : ce que les IA ont fait, ce qui t'attend, ce qui a échoué. Désactivé tant qu'on ne le demande pas.

Il est calculé à partir de ce que BlinkerCode sait déjà : aucune IA n'est sollicitée, aucun quota n'est utilisé."""
import json
import re
import threading
import time

from . import agents, alerts, chat, claude, config, delegate, notify, projects, routine, schedules, tasks, usage, versus
from .i18n import _
from .util import ApiError

PARTS = ("done", "waiting", "failed", "quota")
KEEP = 30
LATE = 6 * 3600        # BlinkerCode arrêté à l'heure dite : rattrapé jusque-là
SPAN = 7 * 86400       # au plus une semaine par résumé
ID_RE = re.compile(r"^\d{10}$")
_lock = threading.Lock()


def _dir():
    d = config.DATA_DIR / "resumes"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def settings():
    s = config.get("digest")
    s = s if isinstance(s, dict) else {}
    when = {"type": "weekly", "time": s.get("time") or "18:00", "days": s.get("days") if isinstance(s.get("days"), list) else list(range(7))}
    try:
        when = schedules.check_when(when)
        tz = str(s.get("tz") or "UTC")
        schedules._zone(tz)
    except ApiError:
        when, tz = {"type": "weekly", "time": "18:00", "days": list(range(7))}, "UTC"
    parts = s.get("parts") if isinstance(s.get("parts"), list) else PARTS
    return {"on": s.get("on") is True, "time": when["time"], "days": when["days"], "tz": tz, "parts": [p for p in PARTS if p in parts],
            "notify": s.get("notify") is not False, "empty": s.get("empty") is True}


def configure(data):
    s = {**settings(), **{k: data[k] for k in ("on", "time", "days", "tz", "parts", "notify", "empty") if k in data}}
    when = schedules.check_when({"type": "weekly", "time": s["time"], "days": s["days"]})
    schedules._zone(s["tz"])
    parts = [p for p in PARTS if isinstance(s["parts"], list) and p in s["parts"]]
    if not parts:
        raise ApiError(_("Choisis au moins une chose à mettre dans le résumé"))
    was = settings()["on"]
    config.update(digest={"on": bool(s["on"]), "time": when["time"], "days": when["days"], "tz": s["tz"], "parts": parts,
                          "notify": bool(s["notify"]), "empty": bool(s["empty"])})
    if s["on"] and (not was or {"time", "days", "tz"} & set(data)):
        routine.note(digest_seen=time.time())  # la prochaine heure choisie, pas celle déjà passée
    return public()


def _due():
    s = settings()
    seen = routine.state().get("digest_seen") or 0
    return schedules.next_run({"type": "weekly", "time": s["time"], "days": s["days"]}, s["tz"], seen) if s["on"] and seen else None


def items():
    out = []
    for f in sorted((f for f in _dir().glob("*.json") if ID_RE.match(f.stem)), reverse=True)[:KEEP]:
        try:
            out.append(json.loads(f.read_text()))
        except (OSError, ValueError):
            continue
    return out


def public(full=True):
    return {"settings": settings(), "next": _due(), "items": items() if full else items()[:1]}


# --- contenu --------------------------------------------------------------------
def _short(text, n=220):
    text = " ".join(projects._MARKS.sub("", str(text or "")).split())
    return text if len(text) <= n else text[:n].rstrip() + "…"


def _name(slug):
    if slug == config.FREE:
        return _("Sans projet")
    return config.project_meta(slug).get("name") or slug if slug else _("Serveur")


def _last(c):
    try:
        msgs = chat._messages(c["slug"], None, c["agent"], c["id"], 12)["messages"]
    except Exception:  # noqa: BLE001 — conversation effacée ou d'une copie : son titre suffit
        return ""
    return next((_short(m["text"]) for m in reversed(msgs) if m["role"] == "assistant" and (m.get("text") or "").strip()), "")


def _commits(slug, since):
    try:
        p = projects.project_dir(slug)
        if not (p / ".git").exists():
            return 0
        code, out = projects.git(p, "rev-list", "--count", "--all", f"--since={int(since)}", timeout=10)
        return int(out) if code == 0 and out.strip().isdigit() else 0
    except (ApiError, OSError):
        return 0


def _done(since, tasks_):
    rows = {}

    def row(slug):
        return rows.setdefault(slug, {"slug": slug, "name": _name(slug), "conversations": [], "tasks": [], "commits": 0})
    ran = [t for t in tasks_ if t["status"] == "ok" and (t.get("finished") or 0) >= since]
    talks = [c for c in projects.recent_conversations(60) if c["mtime"] >= since and not c.get("task")]
    for c in talks[:20]:
        row(c["slug"])["conversations"].append({"agent": c["agent"], "id": c["id"], "title": _short(c["title"], 120), "last": _last(c)})
    for t in ran[:30]:
        result = t.get("result") or {}
        row(t["slug"])["tasks"].append({"id": t["id"], "agent": t.get("agent") or "", "title": _short(t.get("title") or t["prompt"], 120),
                                        "last": _short(result.get("text") or t.get("last"))})
    for slug in projects.slugs(free=False):
        n = _commits(slug, since)
        if n:
            row(slug)["commits"] = n
    return sorted(rows.values(), key=lambda r: -(len(r["conversations"]) + len(r["tasks"]) + r["commits"]))


def _waiting():
    out = [{"slug": r["slug"], "name": r["name"], "agent": r["agent"], "branch": r["branch"], "kind": "question", "text": _short(r["question"])}
           for r in claude.list_repo_sessions() if r["alive"] and r["status"] == "waiting"]
    out += [{"slug": d["slug"], "name": d["name"], "agent": d["source"], "branch": d.get("branch"), "kind": "delegate", "text": _short(d["prompt"])}
            for d in delegate.listing() if d["status"] == "pending"]
    out += [{"slug": c["slug"], "name": c["name"], "agent": "", "branch": None, "kind": "versus", "id": c["id"], "text": _short(c["prompt"])}
            for c in versus.listing() if not c["closed"] and not c["running"]]
    return out


def _failed(since, tasks_):
    out = [{"slug": t["slug"], "name": _name(t["slug"]), "kind": "task", "id": t["id"], "text": _short(t.get("title") or t["prompt"], 120)}
           for t in tasks_ if t["status"] == "error" and (t.get("finished") or 0) >= since]
    for s in schedules.listing():
        for r in s["runs"]:
            if r["at"] >= since and r["status"] in ("missed", "error") and not r.get("task"):
                out.append({"slug": s["slug"], "name": _name(s["slug"]), "kind": "schedule", "text": _short(f"{s['title']} : {r.get('last') or ''}")})
    for a in list(alerts._items):  # déploiements en échec, disque ou mémoire presque pleins
        if a["kind"] == "failed" and a.get("title") and a["id"] >= since * 1000:
            out.append({"slug": a.get("slug") or "", "name": a.get("name") or _("Serveur"), "kind": "server", "text": _short(f"{a['title']} : {a.get('text') or ''}")})
    return out[:30]


def _quota():
    return [{"agent": a, "label": x["label"], "used": round(x["used"]), "resets": x.get("resets_at")}
            for a, x in usage.known() if x["used"] >= alerts.QUOTA and (not x.get("resets_at") or x["resets_at"] > time.time())]


def build(since, now, parts):
    recent = tasks.list_tasks(limit=200) if {"done", "failed"} & set(parts) else []
    d = {"from": since, "to": now, "parts": list(parts)}
    d["done"] = _done(since, recent) if "done" in parts else []
    d["waiting"] = _waiting() if "waiting" in parts else []
    d["failed"] = _failed(since, recent) if "failed" in parts else []
    d["quota"] = _quota() if "quota" in parts else []
    return d


def text(d):
    """(titre, texte) de la notification."""
    talks = sum(len(r["conversations"]) for r in d["done"])
    ran = sum(len(r["tasks"]) for r in d["done"])
    head = []
    if d["waiting"]:
        head.append(_("{n} chose t'attend", n=1) if len(d["waiting"]) == 1 else _("{n} choses t'attendent", n=len(d["waiting"])))
    if d["failed"]:
        head.append(_("{n} échec", n=1) if len(d["failed"]) == 1 else _("{n} échecs", n=len(d["failed"])))
    if talks:
        head.append(_("{n} conversation", n=talks) if talks == 1 else _("{n} conversations", n=talks))
    if ran:
        head.append(_("{n} tâche finie", n=ran) if ran == 1 else _("{n} tâches finies", n=ran))
    if not head:
        return _("Résumé du jour"), _("Rien de nouveau.")
    lines = [f"• {x['name']} : {_short(x['text'] or _('attend ta réponse'), 100)}" for x in d["waiting"][:3]]
    lines += [f"✗ {x['name']} : {_short(x['text'], 100)}" for x in d["failed"][:3]]
    for r in d["done"][:6]:
        what = [x["title"] for x in (*r["conversations"], *r["tasks"])][:2]
        if r["commits"]:
            what.append(_("{n} commit", n=1) if r["commits"] == 1 else _("{n} commits", n=r["commits"]))
        lines.append(f"✓ {r['name']} : " + _short(" ; ".join(what), 130))
    lines += [f"◔ {agents.get(x['agent']).short} : {x['used']} % · {x['label']}" for x in d["quota"][:3]]
    return _("Résumé du jour"), " · ".join(head) + "\n" + "\n".join(lines)


def make(now=None, tell=True):
    """Prépare le résumé depuis le précédent (un jour au moins, une semaine au plus) et le garde."""
    with _lock:
        now = now or time.time()
        s, before = settings(), items()
        auto = next((x["to"] for x in before if x.get("auto")), 0)
        since = max(now - SPAN, min(auto or now - 86400, now - 86400))
        d = build(since, now, s["parts"])
        empty = not (d["done"] or d["waiting"] or d["failed"])
        if tell and empty and not s["empty"]:
            return None
        d.update(id=str(int(now)), auto=tell, empty=empty)
        f = _dir() / f"{d['id']}.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False))
        tmp.chmod(0o600)
        tmp.replace(f)
        for old in sorted((x for x in _dir().glob("*.json") if ID_RE.match(x.stem)), reverse=True)[KEEP:]:
            old.unlink(missing_ok=True)
    if tell and s["notify"]:
        title, body = text(d)
        alerts.push("digest", "digest", title=title, text=body[:900], slug="", agent="", branch=None, name="", open="digest")
        base = notify.public_url()
        notify.send(title, body, click=f"{base}/#/resume" if base else "", tags=["newspaper"])
    return d


def tick(now):
    due = _due()
    if not due or due > now:
        return
    routine.note(digest_seen=now)
    if now - due <= LATE:
        make(now)
