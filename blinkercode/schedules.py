"""Tâches planifiées : une consigne confiée à un agent, ou une commande, à une date précise ou régulièrement.

Chaque lancement est une tâche de fond ordinaire (tasks.py) : journal, arrêt et notification sont les mêmes.
Les heures sont celles du fuseau de la personne (envoyé par le navigateur) : le conteneur tourne souvent en UTC."""
import json
import re
import secrets
import threading
import time
import traceback
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import config
from .i18n import _
from .util import ApiError, log_activity

GRACE = 3600        # BlinkerCode arrêté à l'heure dite : rattrapé jusqu'à une heure après, sinon « manquée »
KEEP = 10           # exécutions gardées par planification
TICK = 10
MAX = 100
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
AT_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")
ID_RE = re.compile(r"^[0-9a-f]{12}$")
_lock = threading.RLock()
_started = False


def _file():
    return config.DATA_DIR / "planifications.json"


def _load():
    try:
        d = json.loads(_file().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    tmp.chmod(0o600)
    tmp.replace(f)


def _zone(name):
    try:
        return ZoneInfo(str(name or "UTC"))
    except Exception:  # noqa: BLE001 — nom inconnu, chemin piégé ou base absente
        raise ApiError(_("Fuseau horaire inconnu")) from None


def check_when(w):
    """Moment valide et nettoyé : {"type": once|interval|daily|weekly|monthly, …}."""
    w = w if isinstance(w, dict) else {}
    kind = w.get("type")
    if kind == "once":
        at = str(w.get("at") or "")[:16]
        try:
            datetime.strptime(at, "%Y-%m-%dT%H:%M")
        except ValueError:
            raise ApiError(_("Date invalide")) from None
        if not AT_RE.match(at):
            raise ApiError(_("Date invalide"))
        return {"type": "once", "at": at}
    if kind == "interval":
        n = w.get("minutes")
        if isinstance(n, bool) or not isinstance(n, int) or not 5 <= n <= 7 * 24 * 60:
            raise ApiError(_("Intervalle entre 5 minutes et 7 jours"))
        return {"type": "interval", "minutes": n}
    if kind not in ("daily", "weekly", "monthly"):
        raise ApiError(_("Choisis quand lancer cette tâche"))
    if not TIME_RE.match(str(w.get("time") or "")):
        raise ApiError(_("Heure invalide"))
    out = {"type": kind, "time": w["time"]}
    if kind == "weekly":
        raw = w.get("days") if isinstance(w.get("days"), list) else []
        out["days"] = sorted({d for d in raw if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6})  # 0 = lundi
        if not out["days"]:
            raise ApiError(_("Choisis au moins un jour"))
    if kind == "monthly":
        d = w.get("day")
        if isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 31:
            raise ApiError(_("Jour du mois entre 1 et 31"))
        out["day"] = d
    return out


def next_run(when, tz, after):
    """Prochain lancement strictement après `after` (secondes), ou None."""
    zone = _zone(tz)
    if when["type"] == "once":
        t = datetime.strptime(when["at"], "%Y-%m-%dT%H:%M").replace(tzinfo=zone).timestamp()
        return t if t > after else None
    if when["type"] == "interval":
        return after + when["minutes"] * 60
    h, mi = map(int, when["time"].split(":"))
    day = datetime.fromtimestamp(after, zone).date()
    for _i in range(64):
        last = ((day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
        ok = (when["type"] == "daily" or (when["type"] == "weekly" and day.weekday() in when["days"])
              or (when["type"] == "monthly" and day.day == min(when["day"], last)))  # le 31 devient le dernier jour
        if ok:
            t = datetime(day.year, day.month, day.day, h, mi, tzinfo=zone).timestamp()
            if t > after:
                return t
        day += timedelta(days=1)
    return None


def _public(s):
    from . import projects, tasks
    out = dict(s, runs=[])
    for r in reversed(s.get("runs") or []):
        item = dict(r)
        if r.get("task"):
            try:
                t = tasks.state(r["task"])
                item.update(status=t["status"], finished=t["finished"], last=t["last"])
            except (ApiError, OSError, ValueError):
                continue  # tâche effacée depuis
        out["runs"].append(item)
    out["name_project"] = "" if not s["slug"] else (config.project_meta(s["slug"]).get("name") or s["slug"])
    out["missing"] = bool(s["slug"]) and s["slug"] not in projects.slugs()
    return out


def listing(slug=None):
    items = [s for s in _load().values() if not slug or s["slug"] == slug]
    items.sort(key=lambda s: (not s["enabled"], s.get("next") or 9e12, s["title"].lower()))
    return [_public(s) for s in items]


def _get(all_, sid):
    if not ID_RE.match(sid or "") or sid not in all_:
        raise ApiError(_("Tâche planifiée introuvable"), 404)
    return all_[sid]


def _no_phone(s, mobile):
    # Le terminal n'est pas ouvert au téléphone : une commande planifiée depuis lui en serait un
    if mobile and s.get("kind") == "command":
        raise ApiError(_("Une commande se crée ou se modifie depuis l'interface web"), 403)


def save(data, sid=None, mobile=False):
    from . import agents, projects, tasks
    with _lock:
        all_ = _load()
        old = _get(all_, sid) if sid else {}
        if set(data) == {"enabled"} and sid:  # simple pause ou reprise
            old["enabled"] = bool(data["enabled"])
            old["next"] = next_run(old["when"], old["tz"], time.time()) if old["enabled"] else None
            if old["enabled"] and not old["next"]:
                raise ApiError(_("Cette date est passée : choisis-en une autre"))
            _save(all_)
            return _public(old)
        if len(all_) >= MAX and not sid:
            raise ApiError(_("Trop de tâches planifiées"))
        _no_phone(old, mobile)
        d = {**old, **{k: data[k] for k in ("title", "kind", "slug", "text", "agent", "mode", "model", "when", "tz", "enabled") if k in data}}
        _no_phone(d, mobile)
        kind = d.get("kind")
        if kind not in ("prompt", "command"):
            raise ApiError(_("Choisis une consigne ou une commande"))
        text = str(d.get("text") or "").strip()
        if not text:
            raise ApiError(_("Écris la consigne de la tâche") if kind == "prompt" else _("Écris la commande à lancer"))
        if len(text) > tasks.MAX_PROMPT:
            raise ApiError(_("Consigne trop longue"))
        slug = str(d.get("slug") or "")
        path = projects.project_dir(slug) if slug else None
        agent = mode = model = ""
        if kind == "prompt":
            agent = agents.require(d.get("agent") or agents.default_agent()).id
            mode = agents.check_mode(agent, d.get("mode"))
            model = agents.check_model(agent, d.get("model"))
            if path:  # personne ne sera là pour répondre à l'heure dite : la confiance se donne maintenant
                tasks.check_trust(slug, path, bool(data.get("trust")))
        when, tz = check_when(d.get("when")), str(d.get("tz") or "UTC")
        enabled = bool(d.get("enabled", True))
        nxt = next_run(when, tz, time.time())
        if enabled and not nxt:
            raise ApiError(_("Cette date est passée : choisis-en une autre"))
        s = {"id": sid or secrets.token_hex(6), "title": str(d.get("title") or "").strip()[:120] or text.splitlines()[0][:80],
             "kind": kind, "slug": slug, "text": text, "agent": agent, "mode": mode, "model": model, "when": when, "tz": tz,
             "enabled": enabled, "next": nxt if enabled else None, "created": old.get("created") or time.time(), "runs": old.get("runs") or []}
        all_[s["id"]] = s
        _save(all_)
    if not sid:
        log_activity(_("Tâche planifiée : {title}", title=s["title"]), "claude", slug)
    return _public(s)


def delete(sid, mobile=False):
    with _lock:
        all_ = _load()
        _get(all_, sid)
        all_.pop(sid)
        _save(all_)


def restore(items):
    """Tâches d'une sauvegarde : mêmes contrôles qu'à la création ; une date passée reste, en pause. Celles que ce serveur
    n'avait pas arrivent en pause aussi : l'ancien, s'il tourne encore, les lancerait en même temps. Renvoie leur nombre."""
    with _lock:
        all_, paused = _load(), 0
        for sid, x in items.items():
            try:
                if not ID_RE.match(sid) or x["kind"] not in ("prompt", "command") or not str(x["text"]).strip():
                    continue
                when, tz = check_when(x["when"]), str(x.get("tz") or "UTC")
                nxt = next_run(when, tz, time.time()) if x.get("enabled") else None
                if nxt and sid not in all_:
                    nxt, paused = None, paused + 1
                s = {k: str(x.get(k) or "") for k in ("slug", "agent", "mode", "model")}
                s.update(id=sid, title=str(x.get("title") or "")[:120], kind=x["kind"], text=str(x["text"]), when=when, tz=tz,
                         enabled=bool(nxt), next=nxt, created=float(x.get("created") or time.time()), runs=(all_.get(sid) or {}).get("runs") or [])
            except (KeyError, TypeError, ValueError, ApiError):
                continue
            all_[sid] = s
        _save(all_)
    return paused


def _launch(s):
    """Lance la tâche ; renvoie la ligne d'historique (jamais d'exception)."""
    from . import tasks
    last = next((r for r in reversed(s["runs"]) if r.get("task")), None)
    try:
        if last and tasks.state(last["task"])["running"]:
            return {"at": time.time(), "task": None, "status": "skipped", "last": _("La précédente tournait encore")}
    except (ApiError, OSError, ValueError):
        pass
    try:
        t = tasks.start(s["slug"], s["text"], s["mode"], "command" if s["kind"] == "command" else "", False,
                        s["agent"] or None, model=s.get("model"), title=s["title"])
        return {"at": time.time(), "task": t["id"], "status": "running", "last": ""}
    except Exception as e:  # noqa: BLE001 — projet supprimé, agent absent… : gardé dans l'historique
        return {"at": time.time(), "task": None, "status": "error", "last": str(e)[:300]}


def _add_run(sid, run):
    from . import tasks
    with _lock:
        all_ = _load()
        s = all_.get(sid)
        if not s:
            return
        s["runs"] = (s.get("runs") or []) + [run]
        old, s["runs"] = s["runs"][:-KEEP], s["runs"][-KEEP:]
        _save(all_)
    for r in old:  # journaux des anciennes exécutions
        try:
            if r.get("task"):
                tasks.delete(r["task"])
        except (ApiError, OSError):
            pass


def run_now(sid):
    s = _get(_load(), sid)
    run = _launch(s)
    _add_run(sid, run)
    if run["status"] in ("error", "skipped"):
        raise ApiError(run["last"], 409)
    return _public(_get(_load(), sid))


def tick(now=None):
    """Lance ce qui est dû. Le prochain passage est noté avant : un arrêt brutal ne relance pas deux fois."""
    now = now or time.time()
    due = []
    with _lock:
        all_ = _load()
        for s in all_.values():
            if not s.get("enabled") or not s.get("next") or s["next"] > now:
                continue
            late = now - s["next"] > GRACE
            # Intervalle : compté depuis l'heure prévue, sinon chaque passage prendrait quelques secondes de retard
            step = s["when"]["minutes"] * 60 if s["when"]["type"] == "interval" else 0
            s["next"] = s["next"] + step * (int((now - s["next"]) // step) + 1) if step else next_run(s["when"], s["tz"], now)
            if not s["next"]:
                s["enabled"] = False
            due.append((dict(s), late))
        if due:
            _save(all_)
    for s, late in due:
        try:
            _add_run(s["id"], {"at": now, "task": None, "status": "missed", "last": _("BlinkerCode était arrêté à cette heure")} if late else _launch(s))
        except Exception:  # noqa: BLE001 — disque plein… : les autres tâches dues partent quand même
            traceback.print_exc()


def _loop():
    while True:
        try:
            tick()
        except Exception:  # noqa: BLE001 — la boucle ne doit jamais s'arrêter
            traceback.print_exc()
        time.sleep(TICK)


def start():
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="blinkercode-schedules").start()
