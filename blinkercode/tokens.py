"""Historique d'utilisation : jetons par heure, IA, projet et modèle, comptés dans les conversations locales.

Claude et Codex notent les jetons de chaque échange dans leurs fichiers de conversation ; Antigravity ne les donne pas.
Ces fichiers pèsent vite des gigaoctets et ne font que grandir : on retient jusqu'où chacun a été lu, et l'on ne relit
que la suite. Rien n'est envoyé ailleurs, et seul le nombre de jetons est gardé, jamais le texte."""
import hashlib
import json
import threading
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import branches, codex, config, projects
from .i18n import _
from .util import ApiError

KEEP_DAYS = 400
FRESH = 60
KINDS = 4  # lus, mis en cache, relus du cache, écrits
_lock = threading.Lock()
_db = None
_run = {"on": False, "at": 0.0}


def _file():
    return config.DATA_DIR / "usage" / "historique.json"


def _load():
    global _db
    if _db is None:
        try:
            _db = json.loads(_file().read_text())
            if _db["v"] != 1:
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            _db = {"v": 1, "files": {}, "hours": {}, "ids": {}}
    return _db


def _save(db):
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, separators=(",", ":")))
    tmp.chmod(0o600)
    tmp.replace(f)


def _epoch(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


class _Slugs:
    """Dossier de travail → projet (copies de branches comprises), « » hors des projets."""
    def __init__(self):
        roots = (branches.base_dir("x").parent, projects.root())  # les copies de branches d'abord : elles sont dans le dossier des projets
        self.roots = [str(p) for r in roots for p in (r, r.resolve())]
        self.seen = {}

    def __call__(self, cwd):
        if cwd not in self.seen:
            slug = ""
            for r in self.roots:
                if cwd.startswith(r + "/"):
                    slug = cwd[len(r) + 1:].split("/")[0]
                    break
            self.seen[cwd] = config.FREE if slug == config.FREE_DIR else slug
        return self.seen[cwd]


def _add(db, at, agent, slug, model, values, sign=1):
    row = db["hours"].setdefault(str(int(at // 3600)), {}).setdefault("|".join((agent, slug, model.replace("|", " "))), [0] * KINDS)
    for i, v in enumerate(values):
        row[i] = max(0, row[i] + sign * v)


def _num(d, key):
    v = d.get(key)
    return v if isinstance(v, int) and v > 0 else 0


def _claude(db, st, line, slugs):
    if b'"usage"' not in line:
        return
    d = json.loads(line)
    m = d.get("message")
    u = m.get("usage") if isinstance(m, dict) else None
    at = _epoch(d.get("timestamp"))
    if not isinstance(u, dict) or not at or not m.get("id") or str(m.get("model", "")).startswith("<"):
        return
    values = [_num(u, k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")]
    # Une réponse occupe plusieurs lignes, et une conversation reprise recopie les anciennes : une réponse = un seul compte
    key = hashlib.blake2b(str(m["id"]).encode(), digest_size=6).hexdigest()
    old = db["ids"].get(key)
    if old:
        more = [max(0, v - o) for v, o in zip(values, old[1])]
        if not any(more):
            return
        values, old[1] = more, [max(v, o) for v, o in zip(values, old[1])]
    else:
        db["ids"][key] = [int(at // 3600), list(values)]
    _add(db, at, "claude", slugs(str(d.get("cwd") or "")), str(m.get("model") or ""), values)


def _codex(db, st, line, slugs):
    if b'"session_meta"' in line or b'"turn_context"' in line:
        p = json.loads(line).get("payload") or {}
        st["slug"] = slugs(str(p["cwd"])) if p.get("cwd") else st.get("slug", "")
        st["model"] = str(p.get("model") or st.get("model", ""))
        return
    if b'"token_count"' not in line:
        return
    d = json.loads(line)
    info = (d.get("payload") or {}).get("info") or {}
    u, total = info.get("last_token_usage") or {}, (info.get("total_token_usage") or {}).get("total_tokens")
    at = _epoch(d.get("timestamp"))
    if not at or total == st.get("total"):  # le même relevé peut être écrit deux fois
        return
    st["total"] = total
    cached, wrote = _num(u, "cached_input_tokens"), _num(u, "cache_write_input_tokens")
    _add(db, at, "codex", st.get("slug", ""), st.get("model", ""),
         [max(0, _num(u, "input_tokens") - cached - wrote), wrote, cached, _num(u, "output_tokens")])


def _sources():
    for f in (config.HOME / ".claude" / "projects").rglob("*.jsonl"):
        yield f, _claude
    for f in (codex.home() / "sessions").rglob("*.jsonl"):
        yield f, _codex


def scan():
    """Lit ce qui s'est ajouté depuis la dernière fois."""
    db, slugs, changed = _load(), _Slugs(), False
    for f, parse in _sources():
        key = str(f)
        try:
            size = f.stat().st_size
            st = db["files"].get(key) or {"off": 0}
            if size == st["off"]:
                continue
            if size < st["off"]:  # fichier réécrit : la suite seulement, pour ne pas compter deux fois
                st["off"] = size
            with open(f, "rb") as h:
                h.seek(st["off"])
                for line in h:
                    if not line.endswith(b"\n"):  # ligne en cours d'écriture
                        break
                    st["off"] += len(line)
                    try:
                        parse(db, st, line, slugs)
                    except (ValueError, TypeError, AttributeError, KeyError):
                        continue
        except OSError:
            continue
        db["files"][key], changed = st, True
    if changed:
        old = int(time.time() // 3600) - KEEP_DAYS * 24
        db["hours"] = {h: v for h, v in db["hours"].items() if int(h) >= old}
        db["ids"] = {k: v for k, v in db["ids"].items() if v[0] >= old}
        db["files"] = {k: v for k, v in db["files"].items() if Path(k).exists()}
        _save(db)


def refresh():
    """Lance une lecture en tâche de fond si la dernière date un peu ; rend « en cours »."""
    with _lock:
        if not _run["on"] and time.time() - _run["at"] > FRESH:
            _run["on"] = True

            def go():
                try:
                    scan()
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
                _run.update(on=False, at=time.time())
            threading.Thread(target=go, daemon=True, name="blinkercode-tokens").start()
        return _run["on"]


def report(days=30, tz="UTC", per="day"):
    """{series: [{t, agents: {id: [4]}}], projects, models, total} sur la période, dans le fuseau de la personne."""
    if days not in (7, 30, 90, 365) or per not in ("day", "week"):
        raise ApiError(_("Période invalide"))
    try:
        zone = ZoneInfo(str(tz))
    except Exception:  # noqa: BLE001 — fuseau inconnu
        zone = ZoneInfo("UTC")
    today = datetime.now(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=days - 1)
    if per == "week":
        start -= timedelta(days=start.weekday())
    step = 7 if per == "week" else 1
    slots, d = {}, start
    while d <= today:
        slots[d.strftime("%Y-%m-%d")] = {}
        d += timedelta(days=step)
    by_project, by_model, total = {}, {}, {}

    def plus(box, key, row):
        cur = box.setdefault(key, [0] * KINDS)
        for i, v in enumerate(row):
            cur[i] += v
    for hour, rows in list(_load()["hours"].items()):
        at = datetime.fromtimestamp(int(hour) * 3600, zone)
        if at < start:
            continue
        day = at - timedelta(days=at.weekday() if per == "week" else 0)
        slot = slots.get(day.strftime("%Y-%m-%d"))
        if slot is None:
            continue
        for key, row in list(rows.items()):
            agent, slug, model = key.split("|", 2)
            plus(slot, agent, row)
            plus(by_project, (slug, agent), row)
            plus(by_model, (agent, model), row)
            plus(total, agent, row)
    names = {s: config.project_meta(s).get("name") or s for s, _a in by_project if s}
    return {"scanning": refresh(), "days": days, "per": per, "total": total,
            "series": [{"day": k, "agents": v} for k, v in slots.items()],
            "projects": [{"slug": s, "name": names.get(s, ""), "agent": a, "tokens": v} for (s, a), v in by_project.items()],
            "models": [{"agent": a, "model": m, "tokens": v} for (a, m), v in by_model.items()]}
