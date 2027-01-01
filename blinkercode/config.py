"""Configuration persistante de BlinkerCode (~/.config/blinkercode/config.json)."""
import hashlib
import hmac
import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path

from . import legacy

HOME = Path.home()
DATA_DIR = Path(os.environ.get("BLINKERCODE_DATA") or legacy.data_dir())
CONFIG_FILE = DATA_DIR / "config.json"
_lock = threading.RLock()
_cache = None
_file_existed = None  # le fichier de configuration existait-il au premier chargement (installation existante) ?
LANGUAGES = ("en", "fr")
FREE = "conversation-libre"   # identifiant du dossier des conversations sans projet (voir projects.project_dir)
FREE_DIR = ".conversations"   # son nom sur le disque, dans le dossier des projets (caché : absent des listes)


def _default_root():
    env = os.environ.get("PROJECTS_ROOT")
    if env:
        return env
    srv = Path("/srv/projets")
    if srv.is_dir() and os.access(srv, os.W_OK):
        return str(srv)
    return str(HOME / "projets")


def _default_claude():
    return (os.environ.get("CLAUDE_BIN")
            or shutil.which("claude")
            or str(HOME / ".local" / "bin" / "claude"))


def _default_bin(env_var, name, extra=()):
    """Binaire d'un agent : variable d'environnement, PATH, puis emplacements d'installation habituels."""
    env = os.environ.get(env_var)
    if env:
        return env
    found = shutil.which(name)
    if found:
        return found
    for cand in (HOME / ".local" / "bin" / name, *extra):
        if cand.is_file():
            return str(cand)
    return str(HOME / ".local" / "bin" / name)


def _default_codex():
    return _default_bin("CODEX_BIN", "codex", (HOME / ".npm-global" / "bin" / "codex",))


def _default_antigravity():
    # Script d'installation officiel : ~/.local/bin/agy
    return _default_bin("ANTIGRAVITY_BIN", "agy")


DEFAULTS = {
    "projects_root": "",
    "titles": {},   # conversations renommées : « agent:identifiant » -> titre
    "coolify_url": os.environ.get("COOLIFY_URL", "http://localhost:8000"),
    "coolify_public_url": "",
    "coolify_token": os.environ.get("COOLIFY_TOKEN", ""),
    "coolify_project_uuid": "",
    "coolify_server_uuid": "",
    "coolify_environment": "production",
    "deploy_provider": None,  # "" | "coolify" | "dokploy" (None = Coolify s'il a un jeton, réglage d'avant)
    "dokploy_url": os.environ.get("DOKPLOY_URL", ""),
    "dokploy_public_url": "",
    "dokploy_token": os.environ.get("DOKPLOY_TOKEN", ""),
    "dokploy_project_id": "",
    "dokploy_environment_id": "",
    "dokploy_server_id": "",
    "domain_suffix": "",
    "default_mode": "acceptEdits",
    "claude_bin": "",
    "default_agent": "",   # "" = Claude Code s'il est installé, sinon le premier agent disponible (voir agents.py)
    "codex_bin": "",
    "codex_default_mode": "auto",
    "local_ai_url": "",    # serveur de modèles locaux, utilisés par Codex (voir localai.py)
    "local_ai_key": "",
    "antigravity_bin": "",
    "antigravity_default_mode": "auto",
    "display_name": "",    # pseudo affiché dans l'interface ; vide = compte du serveur
    "language": None,      # "en" | "fr" ; None = pas encore choisie (fixée par ensure_initialized)
    "update_check": True,
    "notify_service": "",
    "codex_usage_every": 5,  # idem pour les limites de Codex (account/rateLimits/read)
    "antigravity_usage_every": 5,  # idem pour Antigravity (agy usage)
    "usage_every": 5,      # minutes entre deux lectures de /usage en tâche de fond (0 = seulement quand l'Accueil est ouvert)
    "notify_done": True,   # prévenir quand Claude a fini de travailler  # ntfy | gotify | discord | off ("" = ntfy si une adresse est réglée)
    "notify_quota": True,   # quota d'une IA à 90 %, puis remis à zéro (voir alerts.py)
    "notify_server": True,  # disque, mémoire, déploiement en échec (voir watchdog.py)
    "ntfy_url": "",
    "ntfy_token": "",
    "gotify_url": "",
    "gotify_token": "",
    "discord_webhook": "",
    "public_url": os.environ.get("BLINKERCODE_PUBLIC_URL", ""),
    "password_hash": "",
    "forges": [],          # comptes Git liés (voir forges.py)
    "totp_secret": "",     # double authentification active si renseigné
    "totp_pending": "",    # secret en cours d'activation
    "totp_last": 0,        # dernier pas de temps accepté (anti-rejeu)
    "totp_recovery": [],   # codes de secours hachés
    "oidc_issuer": "",     # connexion OIDC (voir oidc.py)
    "oidc_client_id": "",
    "oidc_client_secret": "",
    "oidc_allowed_emails": "",
    "oidc_group": "",
    "oidc_label": "",
    "oidc_tested": False,
    "oidc_enabled": False, # True = mot de passe refusé (secours : BLINKERCODE_OIDC_DISABLE=1)
    "backup_auto": {},     # sauvegarde de la semaine : active ou non, nombre gardé (voir autobackup.py)
    "digest": {},          # résumé du jour (voir digest.py)
    "personal": {},        # épingles, messages enregistrés, accueil (voir personal.py)
    "passkeys": [],        # clés d'accès : clés publiques seulement (voir passkeys.py)
    "passkey_user": "",
    "access": {},          # accès réseau (voir access.py) ; vide = BLINKERCODE_ALLOWED_NETWORKS
    "web_enabled": True,      # interface web servie (sinon : l'application de bureau seulement, voir desk.py)
    "desk_enabled": False,    # administration depuis un PC, par une entrée chiffrée (voir desk.py)
    "desk_hosts": [],         # adresses données aux applications ; vide = trouvées sur le serveur
    "mobile_enabled": False,  # accès des appareils mobiles par la passerelle (voir devices.py)
    "mobile_url": "",
    "mobile_gateway": None,  # passerelle installée d'ici, ou {"kind": "entry"} : pas de passerelle (gateway_setup.py)
    "agents_delegate": True,  # les agents peuvent demander à déléguer (accord toujours demandé, voir delegate.py)
    "setup": "",           # "todo" : installation neuve, l'assistant de premier lancement s'affiche (voir installer.py)
    "secret": "",
    "session_epoch": 0,    # changé pour déconnecter tous les appareils
    "ended_sessions": {},  # jetons déconnectés avant leur expiration : empreinte -> expiration
    "projects": {},
}


def _set_aside():
    """Réglages illisibles : gardés à côté avant de repartir de zéro."""
    copy = CONFIG_FILE.with_name(time.strftime("config-illisible-%Y%m%d-%H%M%S.json"))
    try:
        os.replace(CONFIG_FILE, copy)
        os.chmod(copy, 0o600)
        print(f"BlinkerCode : réglages illisibles, gardés dans {copy} / unreadable settings, kept in {copy}", flush=True)
    except OSError as e:
        raise SystemExit(f"BlinkerCode : réglages illisibles et impossibles à mettre de côté ({e}) / unreadable settings") from None


def load():
    global _cache, _file_existed
    with _lock:
        if _cache is None:
            data = {}
            if _file_existed is None:
                _file_existed = CONFIG_FILE.exists()
            if CONFIG_FILE.exists():
                try:
                    data = json.loads(CONFIG_FILE.read_text())
                    if not isinstance(data, dict):
                        raise ValueError
                except ValueError:
                    data = {}
                    _set_aside()
            merged = json.loads(json.dumps(DEFAULTS))
            merged.update(data)
            _cache = merged
        return _cache


def save():
    with _lock:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(DATA_DIR, 0o700)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(_cache, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CONFIG_FILE)


def get(key):
    value = load().get(key)
    if key == "projects_root":
        return value or _default_root()
    if key == "claude_bin":
        return value or _default_claude()
    if key == "codex_bin":
        return value or _default_codex()
    if key == "antigravity_bin":
        return value or _default_antigravity()
    if key == "coolify_token":
        return value or os.environ.get("COOLIFY_TOKEN", "")
    return value


def locked():
    """Verrou des réglages, pour lire puis modifier une même liste sans qu'une autre requête passe entre les deux."""
    return _lock


def update(**values):
    with _lock:
        load().update(values)
        save()


def title_of(agent, sid):
    """Titre donné à une conversation par la personne, ou « »."""
    return load()["titles"].get(f"{agent}:{sid}", "")


def titled(agent, conv):
    """La conversation avec ce titre, s'il y en a un, à la place de celui de l'agent."""
    own = title_of(agent, conv.get("id"))
    return dict(conv, title=own) if own else conv


def set_title(agent, sid, title):
    """`title` vide : retour au titre de l'agent."""
    with _lock:
        titles = load()["titles"]
        titles.pop(f"{agent}:{sid}", None)
        if title:
            titles[f"{agent}:{sid}"] = title
        while len(titles) > 2000:  # les plus anciens d'abord
            titles.pop(next(iter(titles)))
        save()


def project_meta(slug):
    meta = dict(load()["projects"].get(slug, {}))
    if slug == FREE:  # conversations sans projet : un dossier à part, avec un nom lisible partout
        from .i18n import _
        meta["name"] = _("Sans projet")
    return meta


def remove_project_meta(slug):
    with _lock:
        meta = load()["projects"].pop(slug, None)
        save()
        return meta or {}


def set_project_meta(slug, **values):
    with _lock:
        projects = load()["projects"]
        meta = projects.setdefault(slug, {})
        for k, v in values.items():
            if v is None:
                meta.pop(k, None)
            else:
                meta[k] = v
        save()


# --- Mot de passe -----------------------------------------------------------

PBKDF2_ITERATIONS = 600_000  # recommandation OWASP pour PBKDF2-HMAC-SHA256


def _hash(password, salt=None, iterations=PBKDF2_ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    return f"pbkdf2${iterations}${salt}${digest.hex()}"


def check_password(password):
    if not isinstance(password, str):
        return False
    env = os.environ.get("BLINKERCODE_PASSWORD")
    if env:
        return hmac.compare_digest(password.encode(), env.encode())
    stored = load().get("password_hash") or ""
    try:
        _, iterations, salt, _digest = stored.split("$")
        iterations = int(iterations)
    except ValueError:
        return False
    ok = hmac.compare_digest(_hash(password, salt, iterations), stored)
    if ok and iterations < PBKDF2_ITERATIONS:  # ancien hachage : renforcé au passage, sans déconnecter personne
        update(password_hash=_hash(password))
    return ok


def set_password(password):
    # Changer le mot de passe change aussi le secret : toutes les sessions sont invalidées.
    update(password_hash=_hash(password), secret=secrets.token_hex(32))
    # Le mot de passe initial n'a plus lieu de rester sur le disque
    try:
        (DATA_DIR / "mot-de-passe-initial.txt").unlink()
    except OSError:
        pass


def ensure_initialized():
    """Crée le secret et, si besoin, un mot de passe initial. Renvoie ce mot de passe s'il vient d'être créé."""
    cfg = load()
    created = None
    if cfg.get("language") not in LANGUAGES:
        # Installation existante (BlinkerCode n'était qu'en français) : on garde le français.
        # Nouvelle installation : BLINKERCODE_LANGUAGE (en/fr), anglais par défaut.
        if _file_existed:
            lang = "fr"
        else:
            lang = (os.environ.get("BLINKERCODE_LANGUAGE") or "").strip().lower()[:2]
            lang = lang if lang in LANGUAGES else "en"
        update(language=lang)
    if not _file_existed and not cfg.get("setup"):
        update(setup="todo")
        if os.environ.get("BLINKERCODE_HEADLESS") == "1":  # premier démarrage seulement : ensuite, « blinkercode web on »
            update(web_enabled=False, desk_enabled=True)
    if not cfg.get("secret"):
        update(secret=secrets.token_hex(32))
    if not os.environ.get("BLINKERCODE_PASSWORD") and not cfg.get("password_hash"):
        created = secrets.token_urlsafe(12)
        update(password_hash=_hash(created))
        path = DATA_DIR / "mot-de-passe-initial.txt"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(created + "\n")
    return created


def secret():
    return load()["secret"].encode()
