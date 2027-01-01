"""IA locales : les modèles d'un serveur Ollama, LM Studio, vLLM, llama.cpp… ajoutés à ceux de Codex.

Codex sait parler à un autre serveur que celui d'OpenAI (`model_providers`), sans compte : vérifié sur Codex 0.171.0. Le
serveur doit répondre à l'API « Responses » (/v1/responses), la seule que Codex parle encore. Tout passe par des options
de la ligne de commande : ~/.codex/config.toml n'est jamais modifié. Un modèle s'écrit « local/<nom> » dans BlinkerCode."""
import json
import os
import re
import shlex
import threading
import time
import urllib.error
import urllib.request

from . import config
from .i18n import _
from .util import ApiError, _OPENER, host_run, tmux_socket

PREFIX = "local/"
PROVIDER = "blinkercode-local"
URL_RE = re.compile(r"^https?://[A-Za-z0-9.\-_\[\]:]+(?:/[A-Za-z0-9.\-_~/%]*)?$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,150}$")
FRESH = 60  # secondes avant de redemander la liste, en arrière-plan
_seen = {"key": None, "at": 0, "models": [], "error": "", "busy": False}
_lock = threading.Lock()


def clean_url(url):
    """« http://localhost:11434 » -> « http://localhost:11434/v1 » ; vide : pas d'IA locale."""
    url = str(url or "").strip().rstrip("/")
    if not url:
        return ""
    if not URL_RE.match(url):
        raise ApiError(_("Adresse attendue sous la forme http(s)://…"))
    return url if url.count("/") > 2 else url + "/v1"


def on():
    return bool(config.get("local_ai_url"))


def _key_file():
    """Clé du serveur dans un fichier protégé : sur la ligne de commande, tout le monde la verrait."""
    key, f = config.get("local_ai_key"), config.DATA_DIR / "mcp" / "ia-locale"
    if not key:
        f.unlink(missing_ok=True)
        return None
    try:
        if f.read_text() == key:
            return f
    except OSError:
        pass
    f.parent.mkdir(parents=True, exist_ok=True)
    f.unlink(missing_ok=True)
    with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as h:
        h.write(key)
    return f


# En conteneur, « localhost » est l'hôte pour Codex, pas pour nous : la liste est demandée de là-bas
_ASK = """import sys, urllib.request
class No(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None
r = urllib.request.Request(sys.argv[1])
if len(sys.argv) > 2: r.add_header("Authorization", "Bearer " + open(sys.argv[2]).read())
try: sys.stdout.write(urllib.request.build_opener(No).open(r, timeout=4).read(2000000).decode())
except Exception as e: sys.exit(str(e)[:300])"""


def _fetch(url):
    """Noms des modèles du serveur (GET /v1/models, commun à tous ces serveurs)."""
    f = _key_file()
    if tmux_socket():
        code, out = host_run("python3 -I -c " + shlex.join([_ASK, url + "/models", *([str(f)] if f else [])]), timeout=12)
        if code != 0:
            raise OSError(out[-300:])
        raw = out
    else:
        r = urllib.request.Request(url + "/models")
        if f:
            r.add_header("Authorization", "Bearer " + config.get("local_ai_key"))
        with _OPENER.open(r, timeout=4) as h:
            raw = h.read(2_000_000).decode("utf-8", "replace")
    d = json.loads(raw)
    rows = d.get("data") if isinstance(d, dict) else None
    if not isinstance(rows, list):
        raise ValueError(_("Ce serveur ne donne pas la liste de ses modèles"))
    names = [str(m.get("id") or "") for m in rows if isinstance(m, dict)]
    # Modèles d'indexation : ils ne savent pas discuter
    return sorted({n for n in names if NAME_RE.match(n) and not re.search(r"embed|rerank|whisper", n, re.I)}, key=str.lower)


def refresh():
    url, key = config.get("local_ai_url"), (config.get("local_ai_url"), config.get("local_ai_key"))
    found, error = [], ""
    try:
        found = _fetch(url)
    except urllib.error.HTTPError as e:
        error = _("Le serveur répond « {code} »", code=e.code) if e.code not in (401, 403) else _("Le serveur refuse la clé")
    except (OSError, ValueError, ApiError) as e:
        error = str(getattr(e, "reason", "") or e)[:300]
    with _lock:
        same = _seen["key"] == key
        # Serveur éteint un moment : les modèles déjà vus restent proposés
        _seen.update(key=key, at=time.time(), models=_seen["models"] if error and same else found, error=error, busy=False)


def models():
    """Modèles locaux, comme ceux des agents. La liste est relue en arrière-plan : un serveur éteint ne bloque rien."""
    if not on():
        return []
    key = (config.get("local_ai_url"), config.get("local_ai_key"))
    with _lock:
        old = _seen["key"] != key or time.time() - _seen["at"] > FRESH
        go = old and not _seen["busy"]
        if _seen["key"] != key:
            _seen.update(key=key, models=[], error="")
        if go:
            _seen["busy"] = True
        first = go and not _seen["models"]
    if go:
        th = threading.Thread(target=refresh, daemon=True)
        th.start()
        if first:
            th.join(1.5)  # rien à montrer sinon : la page ne redemande pas la liste
    with _lock:
        names = list(_seen["models"]) if _seen["key"] == key else []
    # « @ » sépare le modèle de l'effort : écrit autrement dans l'identifiant
    return [{"id": PREFIX + n.replace("@", "%40"), "label": n + " · " + _("local"), "efforts": []} for n in names]


def status():
    """Relit la liste tout de suite (bouton « Tester »)."""
    if not on():
        return {"on": False, "models": [], "error": ""}
    refresh()
    return {"on": True, "url": config.get("local_ai_url"), "models": [m["label"].rsplit(" · ", 1)[0] for m in models()], "error": _seen["error"]}


def is_local(model):
    return str(model or "").startswith(PREFIX)


def flags(model):
    """Options de Codex pour ce modèle local."""
    if not on():
        raise ApiError(_("Aucune IA locale n'est réglée : Paramètres › Agents › IA locale"), 409)
    top, f = f"model_providers.{PROVIDER}.", _key_file()
    opts = [f'model_provider="{PROVIDER}"', top + 'name="Local"', top + f'base_url="{config.get("local_ai_url")}"', top + 'wire_api="responses"',
            'web_search="disabled"']  # outil d'OpenAI : un serveur local ne l'a pas
    if f:
        opts.append(top + f'auth={{command="cat",args=[{json.dumps(str(f))}]}}')
    return ["-m", model[len(PREFIX):].replace("%40", "@")] + [x for o in opts for x in ("-c", o)]
