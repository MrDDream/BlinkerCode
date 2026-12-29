"""Alertes du serveur : disque ou mémoire presque pleins, déploiement en échec.

Elles partent vers les téléphones (alerts.py) et le service de notification réglé (notify.py). Ce qui a été annoncé est
gardé sur le disque : redémarrer BlinkerCode ne le répète pas."""
import json
import threading
import time
import traceback

from . import alerts, config, deployer, notify, projects, system, tokens, triggers
from .i18n import _
from .util import ApiError

EVERY = 60
SWEEP = 300            # s : toutes les applications ; entre-temps, seulement ceux qui se déployaient
DISK, DISK_OK = 90, 85  # % : on prévient au premier, on considère que c'est réglé sous le second
MEM, MEM_OK = 95, 88
MEM_FOR = 300          # s de mémoire pleine avant de prévenir : un pic pendant un build n'est pas un problème
_state = {"mem_since": None, "swept": 0.0, "active": set(), "tokens": 0.0}
_told = None
_started = False


def _file():
    return config.DATA_DIR / "alertes.json"


def _load():
    global _told
    if _told is None:
        try:
            d = json.loads(_file().read_text())
            _told = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            _told = {}
    return _told


def _save():
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(_told))
    tmp.replace(_file())


def _tell(key, title, text, slug="", page="serveur"):
    # « failed » : aussi compris par les applications qui ne connaissent pas encore `title`
    alerts.push(key, "failed", title=title, text=text, slug=slug, agent="", branch=None, name=config.project_meta(slug).get("name") or slug if slug else "",
                open="deploys" if key.startswith("deploy:") else "server")
    base = notify.public_url()
    notify.send(title, text, click=f"{base}/#/{page}" if base else "", priority=4, tags=["warning"])


def gauges(disk, mem, now):
    """`disk`, `mem` : % utilisés."""
    told, before = _load(), dict(_load())
    if disk >= DISK and "disk" not in told:
        told["disk"] = now
        _tell("server:disk", _("Disque presque plein"), _("{pct} % utilisés sur le disque des projets", pct=round(disk)))
    elif disk < DISK_OK and told.pop("disk", None):
        alerts.push("server:disk", "clear")
    if mem < MEM:
        _state["mem_since"] = None
        if mem < MEM_OK and told.pop("mem", None):
            alerts.push("server:mem", "clear")
    else:
        _state["mem_since"] = _state["mem_since"] or now
        if now - _state["mem_since"] >= MEM_FOR and "mem" not in told:
            told["mem"] = now
            _tell("server:mem", _("Mémoire presque pleine"), _("{pct} % utilisés depuis plus de 5 minutes", pct=round(mem)))
    if told != before:
        _save()


def deployments(prov, linked, now):
    """`linked` : application → projet, ou « ». Le premier passage relève l'existant sans rien annoncer."""
    told = _load()
    seen = told.setdefault("deploys", {})
    names = {a["uuid"]: a["name"] for a in prov.apps()}
    running = {d["app"] for d in prov.deployments()}
    active = {u for u in linked if names.get(u) in running}
    todo = _state["active"] | active
    if now - _state["swept"] >= SWEEP:
        _state["swept"], todo = now, set(linked)
    _state["active"] = active
    changed = False
    for uuid in sorted(todo & set(names)):
        last = next((d for d in prov.app_deployments(uuid, 3) if d["status"] not in ("in_progress", "queued")), None)
        if not last or seen.get(uuid) == last["uuid"]:
            continue
        known, seen[uuid], changed = uuid in seen, last["uuid"], True
        if last["status"] == "failed":
            if known:
                triggers.failed(linked[uuid], prov, names[uuid], last)
            if known and config.get("notify_server") is not False:
                _tell(f"deploy:{uuid}", _("Déploiement en échec : {name}", name=names[uuid]), last["label"], linked[uuid], "deploiements")
        elif known and last["status"] == "finished":
            alerts.push(f"deploy:{uuid}", "clear")  # réussi depuis : l'échec affiché n'a plus lieu d'être
    if changed:
        _save()


def tick(now=None):
    now, on = now or time.time(), config.get("notify_server") is not False
    if on:
        s = system.stats(str(projects.root()))
        gauges(100 * s["disk_used"] / s["disk_total"], 100 * s["mem_used"] / s["mem_total"], now)
    if deployer.configured() and (on or any((m.get("on_fail") or {}).get("on") for m in list(config.load()["projects"].values()))):
        linked = {deployer.app_id(m): slug for slug, m in config.load()["projects"].items() if deployer.app_id(m)}
        try:
            prov = deployer.require()
            # Toutes les applications de la plateforme : beaucoup ne sont reliées à aucun projet
            deployments(prov, {a["uuid"]: linked.get(a["uuid"], "") for a in prov.apps()}, now)
        except ApiError:
            pass  # plateforme injoignable : au prochain passage


def _loop():
    time.sleep(20)
    while True:
        try:
            tick()
        except Exception:  # noqa: BLE001 — une mesure ratée ne doit pas arrêter la veille
            traceback.print_exc()
        if time.time() - _state["tokens"] > 6 * 3600:  # les agents effacent leurs vieilles conversations : comptées avant
            _state["tokens"] = time.time()
            tokens.refresh()
        time.sleep(EVERY)


def start():
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="blinkercode-watchdog").start()
