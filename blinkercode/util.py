import errno
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from . import config, legacy
from .i18n import _


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


_request = threading.local()  # chaque requête a son propre fil


def from_phone(value=None):
    """La requête en cours vient-elle de l'application mobile ? Avec une valeur : le note (server.py)."""
    if value is not None:
        _request.phone = bool(value)
    return getattr(_request, "phone", False)


# Lu une fois au démarrage : le lire oblige à le changer un instant, pour tous les fils à la fois
_UMASK = os.umask(0o077)
os.umask(_UMASK)


def write_atomic(path, data, mode=None):
    """Écrit à côté puis remplace : disque plein ou arrêt brutal, l'ancien contenu reste entier.
    `path` est suivi s'il est un lien ; les droits du fichier remplacé sont gardés."""
    path = Path(os.path.realpath(path))
    try:
        old = path.stat()
    except FileNotFoundError:
        old = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".blinkercode-", dir=path.parent)
    except PermissionError:
        if not old:
            raise
        path.write_bytes(data)  # dossier où l'on ne peut rien créer, mais fichier modifiable
        return
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if old:
            os.chmod(tmp, old.st_mode & 0o7777)
            if (old.st_uid, old.st_gid) != (os.geteuid(), os.getegid()):
                try:
                    os.chown(tmp, old.st_uid, old.st_gid)
                except OSError:
                    pass
        else:
            os.chmod(tmp, mode if mode is not None else 0o666 & ~_UMASK)
        try:
            os.replace(tmp, path)
        except OSError as e:
            if e.errno not in (errno.EBUSY, errno.EXDEV):
                raise
            path.write_bytes(data)  # fichier monté seul dans un conteneur : la place vient d'être vérifiée
            os.unlink(tmp)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def run(args, cwd=None, timeout=30, input=None, env=None, strip=True):
    """Lance une commande sans shell. Renvoie (code, sortie combinée).

    strip=False garde les espaces de début (indispensables pour `git status --porcelain`)."""
    try:
        proc = subprocess.run(
            args, cwd=cwd, input=input, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, env=env,
        )
    except FileNotFoundError:
        return 127, _("Commande introuvable : {command}", command=args[0])
    except subprocess.TimeoutExpired:
        return 124, _("Délai dépassé ({seconds} s)", seconds=timeout)
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, (out.strip() if strip else out.rstrip())


# Secrets du serveur : jamais transmis aux terminaux, tâches et sessions Claude (une commande d'un dépôt
# ou un Claude détourné pourrait les lire et les envoyer ailleurs).
CHILD_ENV_DROP = {"BLINKERCODE_PASSWORD", "HELMSHELL_PASSWORD", "COOLIFY_TOKEN", "DOKPLOY_TOKEN"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # la 30x remonte comme une erreur : le jeton n'est pas renvoyé vers une autre adresse


_OPENER = urllib.request.build_opener(_NoRedirect)


def open_url(req, timeout):
    """urlopen sans suivre les redirections (les en-têtes d'authentification ne partent pas ailleurs)."""
    return _OPENER.open(req, timeout=timeout)


def tmux_slug(slug):
    """Nom de projet → morceau de nom de session tmux, sans collision possible.

    tmux interdit « . » et « : » ; « a.b » et « a_b » donnaient la même session. Ici « _ » devient « __ »
    et « . » devient « _d » : les noms faits de lettres, chiffres et tirets ne changent pas.
    """
    return slug.replace("_", "__").replace(".", "_d")


def child_env():
    env = {k: v for k, v in os.environ.items() if k not in CHILD_ENV_DROP}
    from . import agents
    # Dossiers des binaires des agents (un nom sans chemin n'ajoute rien : pas de « . » dans le PATH)
    extra = [str(config.HOME / ".local" / "bin")] + [str(Path(b).parent) for a in agents.AGENTS.values()
                                                      if os.sep in (b := a.bin() or "")]
    parts = env.get("PATH", "/usr/local/bin:/usr/bin:/bin").split(":")
    env["PATH"] = ":".join(dict.fromkeys(extra + parts))
    env.setdefault("LANG", "C.UTF-8")
    return env


# --- tmux ---------------------------------------------------------------------
# En conteneur (Coolify), BLINKERCODE_TMUX_SOCKET pointe vers le socket d'un serveur tmux
# lancé sur l'hôte : les sessions Claude et les shells tournent alors sur l'hôte.

def tmux_socket():
    return os.environ.get("BLINKERCODE_TMUX_SOCKET", "")


def tmux_cmd(*args):
    # Pour tmux, un « ; » à la fin d'un texte sépare deux commandes : il serait perdu. « ; » seul reste ce séparateur, sauf
    # après « -- », où tout est du texte.
    end = args.index("--") if "--" in args else len(args)
    args = [a[:-1] + "\\;" if a.endswith(";") and (a != ";" or i > end) else a for i, a in enumerate(args)]
    sock = tmux_socket()
    if sock:
        if not os.path.exists(sock):
            raise ApiError(_("Le serveur tmux de l'hôte n'est pas lancé "
                             "(sur le serveur : systemctl --user start {unit})", unit=legacy.installed_name() + "-tmux"), 503)
        return ["tmux", "-S", sock, *args]
    return ["tmux", *args]


def host_copy(src):
    """Script lancé par un agent, copié dans le dossier de données : l'agent tourne sur l'hôte, qui ne voit pas le code de
    BlinkerCode quand celui-ci vient de l'image Docker."""
    f = config.DATA_DIR / "mcp" / src.name
    code = src.read_text()
    try:
        if f.read_text() == code:
            return f
    except OSError:
        f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=src.name + ".")
    with os.fdopen(fd, "w") as h:
        h.write(code)
    os.replace(tmp, f)
    return f


def host_run(script, timeout=40):
    """Exécute un script sur l'hôte (par son serveur tmux quand BlinkerCode est en conteneur). (code, sortie)."""
    if not tmux_socket():
        return run(["bash", "-c", script], timeout=timeout, env=child_env())
    base = config.DATA_DIR / "hote"
    base.mkdir(parents=True, exist_ok=True)
    base.chmod(0o700)
    with tempfile.TemporaryDirectory(dir=base) as d:  # dossier personnel : vu au même endroit par l'hôte
        f, out = Path(d) / "etape.sh", Path(d) / "etape.log"
        f.write_text('export PATH="$HOME/.local/bin:$PATH"\n' + script)
        try:
            run(tmux_cmd("run-shell", f"timeout {int(timeout)} bash {shlex.quote(str(f))} > {shlex.quote(str(out))} 2>&1; "
                                      f"echo \"code $?\" >> {shlex.quote(str(out))}"), timeout=timeout + 5)
            text = out.read_text(errors="replace")
        except (OSError, ApiError) as e:  # serveur tmux de l'hôte arrêté : un état inconnu, pas une page en panne
            return 1, str(e)
    m = re.search(r"code (\d+)\s*$", text)
    return (int(m.group(1)), text[:m.start()].strip()) if m else (1, text.strip())


_styled = {"done": False}


def tmux_style():
    """Barre d'état de tmux discrète, aux couleurs du terminal de BlinkerCode (serveur tmux de BlinkerCode seulement)."""
    if _styled["done"] or not tmux_socket():
        return
    for opt, val in (("status-style", "bg=#18211F,fg=#8FA29C"), ("status-left", " #S "), ("status-left-length", "40"),
                     ("status-left-style", "fg=#9EF2E4,bold"), ("status-right", " %H:%M "),
                     ("window-status-current-style", "fg=#DDE4E1")):
        run(tmux_cmd("set-option", "-g", opt, val), timeout=5)
    _styled["done"] = True


# --- Journal d'activité -----------------------------------------------------

_act_lock = threading.Lock()


def log_activity(text, kind="info", project=None):
    entry = {"t": time.time(), "text": text, "kind": kind, "project": project}
    with _act_lock:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        path = config.DATA_DIR / "activite.jsonl"
        with open(path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        # garde le fichier raisonnable
        if path.stat().st_size > 512_000:
            lines = path.read_text().splitlines()[-500:]
            path.write_text("\n".join(lines) + "\n")


def log_login(text):
    """Journal des connexions, séparé de l'activité : un flot de requêtes ne peut pas en effacer l'historique."""
    entry = {"t": time.time(), "text": text}
    with _act_lock:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        path = config.DATA_DIR / "connexions.jsonl"
        with open(path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if path.stat().st_size > 2_000_000:
            lines = path.read_text().splitlines()[-10_000:]
            path.write_text("\n".join(lines) + "\n")


def last_activity_map():
    """Dernière activité connue par projet (horodatage)."""
    path = config.DATA_DIR / "activite.jsonl"
    out = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("project"):
            out[e["project"]] = max(out.get(e["project"], 0), e.get("t", 0))
    return out


def recent_activity(limit=20, project=None):
    path = config.DATA_DIR / "activite.jsonl"
    if not path.exists():
        return []
    out = []
    for line in reversed(path.read_text().splitlines()):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if project and e.get("project") != project:
            continue
        out.append(e)
        if len(out) >= limit:
            break
    return out
