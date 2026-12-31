"""Connexion d'une IA à son compte, sans terminal : la commande officielle tourne dans une session cachée de l'hôte, son lien
et son code sont lus à l'écran, et le code donné par la page de connexion lui est transmis.

BlinkerCode ne voit jamais le mot de passe du compte. Le code collé n'est ni gardé ni journalisé."""
import json
import re
import shlex
import threading
import time
import urllib.parse
from pathlib import Path

from . import agents, config, usage
from .i18n import _
from .util import ApiError, host_run, log_activity, run, tmux_cmd

# mode « code » : la page donne un code à coller ici ; « device » : un code court affiché ici, à recopier dans la page
FLOWS = {
    "claude": {"login": "auth login", "logout": "auth logout", "status": "auth status", "kind": "code",
               "hosts": ("claude.ai", "claude.com", "platform.claude.com", "console.anthropic.com")},
    "codex": {"login": "login --device-auth", "logout": "logout", "status": "login status", "kind": "device", "hosts": ("auth.openai.com",)},
    "antigravity": {"login": "login --no-browser", "logout": "logout", "status": "login --status", "kind": "code", "hosts": ("accounts.google.com",)},
}
# Instructions du processeur sans lesquelles l'IA s'arrête au démarrage (Antigravity 1.6 : « compiled with pclmul enabled »)
NEEDS = {"antigravity": {"pclmulqdq", "sse4_2"}}
CPUINFO = Path("/proc/cpuinfo")
END = "@@fin "
NO_CPU = (132, -4)  # SIGILL : le processeur (souvent celui d'une machine virtuelle) n'a pas les instructions du programme
TTL = 300
_seen = {}      # agent -> {"t", "res"}
_sent = {}      # agent -> heure du dernier code transmis
_done = {}      # agent -> (heure, dernier résultat) : redit si la première réponse s'est perdue
_was = {}       # agent -> déjà connecté quand la fenêtre s'est ouverte ?
_on = {}        # agent -> depuis quand l'IA se dit connectée, alors que sa commande tourne encore
_lock = threading.Lock()


def _flow(agent):
    if agent not in FLOWS:
        raise ApiError(_("Agent inconnu"), 404)
    if not agents.get(agent).available():
        raise ApiError(_("Installe d'abord {agent}", agent=agents.get(agent).label), 409)
    return FLOWS[agent]


def _bin(agent):
    return shlex.quote(agents.get(agent).bin())


def command(agent):
    flow = _flow(agent)
    return f"BROWSER=true {_bin(agent)} {flow['login']}"


def processor(agent):
    """{"lacks": bool, "vm": bool} : manque-t-il à ce serveur de quoi lancer cette IA, et est-ce une machine virtuelle ?
    Une machine virtuelle cache souvent des instructions que la vraie possède. Processeur non x86 : rien à signaler."""
    try:
        m = re.search(r"^flags\s*:\s*(.*)$", CPUINFO.read_text(errors="replace"), re.M)
    except OSError:
        m = None
    flags = set(m.group(1).split()) if m else set()
    return {"lacks": bool(flags) and not NEEDS.get(agent, set()) <= flags, "vm": "hypervisor" in flags}


def _session(agent):
    return f"_connexion-{agent}"


def account(agent, force=False):
    """{"on": bool | None, "who", "cpu"?} : None si l'IA n'a pas répondu ; `cpu` si ce serveur ne peut pas la lancer."""
    if agent not in FLOWS or not agents.get(agent).available():
        return {"on": False, "who": ""}
    hit = _seen.get(agent)
    if hit and not force and time.time() - hit["t"] < TTL:
        return hit["res"]
    code, out = host_run(f"timeout 20 {_bin(agent)} {FLOWS[agent]['status']} 2>&1", timeout=25)
    res = {"on": None if code in (124, 127) else code == 0, "who": ""}
    if code in NO_CPU:
        res = {"on": False, "who": "", "cpu": True}
    elif agent == "claude":
        try:
            d = json.loads(out[out.index("{"):out.rindex("}") + 1])
            res = {"on": bool(d.get("loggedIn")), "who": str(d.get("email") or "")}
        except ValueError:
            pass
    elif "not logged in" in out.lower():
        res["on"] = False
    _seen[agent] = {"t": time.time(), "res": res}
    if res["on"] and hit and not hit["res"]["on"]:  # connexion faite ici, ou dans un terminal
        usage.after_login(agent)
    return res


def begin(agent):
    cmd = command(agent)
    with _lock:
        cancel(agent)
        _sent.pop(agent, None)
        _done.pop(agent, None)
        _on.pop(agent, None)
        _was[agent] = account(agent)["on"]
        code, out = run(tmux_cmd("new-session", "-d", "-s", _session(agent), "-x", "500", "-y", "60", "-c", str(config.HOME), "bash", "-c",
                                 f"{cmd}; r=$?; echo; echo \"{END}$r\"; sleep 120"), timeout=10)
    if code:
        raise ApiError(_("Impossible de créer la session tmux : {error}", error=out))
    return state(agent)


def cancel(agent):
    if agent not in FLOWS:
        raise ApiError(_("Agent inconnu"), 404)
    run(tmux_cmd("kill-session", "-t", "=" + _session(agent)), timeout=10)


def read(agent, screen):
    """Ce que montre l'écran de la commande : {"state": starting | open | done | failed, "url", "code", "error"}."""
    flow, out = FLOWS[agent], {"state": "starting", "kind": FLOWS[agent]["kind"], "url": "", "code": "", "error": ""}
    end = re.search(r"^" + END + r"(\d+)", screen, re.M)
    for url in re.findall(r"https://[^\s\"'<>]+", screen):
        if urllib.parse.urlsplit(url).hostname in flow["hosts"]:
            out["url"] = url
            break
    if end:
        ok = end.group(1) == "0"
        lines = [ln.strip() for ln in screen[:end.start()].splitlines() if ln.strip() and "https://" not in ln]
        if int(end.group(1)) in NO_CPU:
            out["cpu"] = True
        return dict(out, state="done" if ok else "failed", url="", error="" if ok else (lines[-1] if lines else "")[:300])
    if flow["kind"] == "device":
        m = re.search(r"^\s*([A-Z0-9]{4,5}-[A-Z0-9]{4,6})\s*$", screen, re.M)
        out["code"] = m.group(1) if m else ""
    if out["url"] and (flow["kind"] == "code" or out["code"]):
        out["state"] = "open"
    return out


def state(agent):
    if agent not in FLOWS:
        raise ApiError(_("Agent inconnu"), 404)
    code, screen = run(tmux_cmd("capture-pane", "-p", "-J", "-S", "-200", "-t", f"={_session(agent)}:"), timeout=10)
    if code:
        if time.time() - _done.get(agent, (0,))[0] < 120:
            return _done[agent][1]
        return {"state": "off", "kind": FLOWS[agent]["kind"], "url": "", "code": "", "error": ""}
    out = read(agent, screen)
    if out["state"] == "open" and time.time() - _sent.get(agent, 0) < 60:
        out["state"] = "checking"
    # La commande peut traîner après la connexion : on n'attend pas sa fin si l'IA se dit connectée depuis un moment
    if out["state"] in ("open", "checking") and _was.get(agent) is False and (agent in _sent or out["kind"] == "device"):
        if account(agent, force=True)["on"]:
            if time.time() - _on.setdefault(agent, time.time()) >= 2:
                out.update(state="done", url="", code="")
    if out["state"] == "done":
        cancel(agent)
        _welcome(agent)
        out["account"] = account(agent, force=True)
        if _was.get(agent):  # autre compte : les chiffres de l'ancien ne valent plus
            usage.after_login(agent)
        log_activity(_("{agent} connecté à son compte", agent=agents.get(agent).label), "security")
        _done[agent] = (time.time(), out)
    return out


def send(agent, text):
    text = str(text or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{4,4000}", text):
        raise ApiError(_("Ce code n'est pas valable : copie-le en entier depuis la page de connexion"))
    if state(agent)["state"] != "open":
        raise ApiError(_("Cette connexion n'attend plus de code : recommence"), 409)
    target = f"={_session(agent)}:"
    # Par l'entrée standard : le code n'apparaît dans aucune ligne de commande
    if run(tmux_cmd("load-buffer", "-b", "bc-connexion", "-"), input=text, timeout=10)[0] == 0:
        run(tmux_cmd("paste-buffer", "-d", "-p", "-b", "bc-connexion", "-t", target), timeout=10)
    time.sleep(0.2)
    run(tmux_cmd("send-keys", "-t", target, "Enter"), timeout=10)
    _sent[agent] = time.time()
    return state(agent)


def logout(agent):
    flow = _flow(agent)
    code, out = host_run(f"timeout 20 {_bin(agent)} {flow['logout']} 2>&1", timeout=25)
    now = account(agent, force=True)
    if now["on"]:
        raise ApiError(_("La déconnexion n'a pas marché : {detail}", detail=out[-300:] or code), 502)
    log_activity(_("{agent} déconnecté de son compte", agent=agents.get(agent).label), "security")
    return now


def _welcome(agent):
    """Première installation de Claude Code : ses écrans de bienvenue (thème) bloqueraient la première conversation. La
    confiance donnée à un projet, elle, reste demandée. Rien n'est changé si la personne a déjà utilisé Claude Code."""
    f = config.HOME / ".claude.json"
    if agent != "claude":
        return
    try:
        d = json.loads(f.read_text()) if f.exists() else {}
        if not isinstance(d, dict) or "hasCompletedOnboarding" in d:
            return
        d["hasCompletedOnboarding"] = True
        tmp = f.with_name(".claude.json.blinkercode")
        tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False))
        tmp.chmod(0o600)
        tmp.replace(f)
    except (OSError, ValueError):
        pass
