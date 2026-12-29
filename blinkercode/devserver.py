"""Le serveur de développement d'un projet, lancé et arrêté depuis la page de son site.

Il tourne dans une session tmux du projet, visible dans la page Terminal : fermer BlinkerCode ne l'arrête pas."""
import json
import os
import re
import time
from pathlib import Path

from . import config, projects
from .i18n import _
from .util import ApiError, child_env, log_activity, run, tmux_cmd, tmux_slug

PREFIX = "blinkercode-site@"
SCRIPTS = ("dev", "start", "serve", "develop", "preview")
FOLDERS = ("", "frontend", "web", "app", "client", "site", "www", "ui")
URL = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\]):(\d{2,5})")
MAX_FILES = 6000
# zsh sans réglages poserait ses questions de première utilisation : bash à la place
RUN = 's="${SHELL:-bash}"; case "$s" in *zsh) [ -e "${ZDOTDIR:-$HOME}/.zshrc" ] || s=bash;; esac; exec "$s" -ic "$BLINKERCODE_SITE"'


def _name(slug):
    return PREFIX + tmux_slug(slug)


def commands(slug):
    """Commandes proposées : la dernière utilisée, puis celles que les fichiers du projet annoncent."""
    p = projects.project_dir(slug)
    out = [config.project_meta(slug).get("site_cmd") or ""]
    for folder in FOLDERS:
        d = p / folder
        if (d / "package.json").is_file():
            try:
                scripts = json.loads(projects.read_small(d / "package.json") or "{}").get("scripts") or {}
            except (ValueError, OSError, AttributeError):
                continue
            runner = "pnpm" if (d / "pnpm-lock.yaml").exists() else "yarn" if (d / "yarn.lock").exists() else "npm"
            before = (f"cd {folder} && " if folder else "") + ("" if (d / "node_modules").exists() else f"{runner} install && ")
            out += [f"{before}{runner} run {s}" for s in SCRIPTS if s in scripts]
    for f, cmd in (("manage.py", "python3 manage.py runserver"), ("artisan", "php artisan serve"), ("bin/rails", "bin/rails server"),
                   ("mkdocs.yml", "mkdocs serve"), ("hugo.toml", "hugo server"), ("_config.yml", "bundle exec jekyll serve"),
                   ("index.php", "php -S localhost:8000")):
        if (p / f).is_file():
            out.append(cmd)
    return list(dict.fromkeys(c for c in out if c))[:8]


def state(slug):
    """{running, code, output, ports} ; None si rien n'a été lancé d'ici."""
    name = _name(slug)
    code, out = run(tmux_cmd("display-message", "-p", "-t", f"={name}:", "#{session_name}\t#{pane_dead}\t#{pane_dead_status}\t."), timeout=10)
    got = out.strip("\n").split("\t")
    if code != 0 or got[0] != name or len(got) < 4:
        return None
    _c, screen = run(tmux_cmd("capture-pane", "-p", "-J", "-S", "-200", "-t", f"={name}:"), timeout=10)
    lines = [x.rstrip() for x in screen.splitlines() if x.strip()]
    return {"running": got[1] != "1", "code": int(got[2]) if got[2].isdigit() else None, "output": "\n".join(lines[-14:])[-3000:],
            "ports": list(dict.fromkeys(int(x) for x in URL.findall(screen)))[::-1], "session": name}


def start(slug, cmd):
    p = projects.project_dir(slug)
    cmd = str(cmd or "").strip()
    if not cmd or len(cmd) > 500 or any(ord(c) < 32 for c in cmd):
        raise ApiError(_("Commande invalide"))
    now = state(slug)
    if now and now["running"]:
        raise ApiError(_("Le site tourne déjà"), 409)
    name = _name(slug)
    if now:
        run(tmux_cmd("kill-session", "-t", "=" + name), timeout=10)
    # Le shell habituel du compte, en mode interactif : il trouve node, php… comme le terminal du projet.
    # remain-on-exit dans la même commande : si le serveur s'arrête aussitôt, son message d'erreur reste lisible.
    code, out = run(tmux_cmd("new-session", "-d", "-s", name, "-x", "160", "-y", "50", "-c", str(p), "-e", f"PATH={child_env()['PATH']}",
                             "-e", "BROWSER=none", "-e", "DISABLE_AUTO_UPDATE=true", "-e", f"BLINKERCODE_SITE={cmd}", "sh", "-c", RUN,
                             ";", "set-option", "-w", "-t", f"={name}:", "remain-on-exit", "on"), timeout=15)
    if code != 0:
        raise ApiError(_("Impossible de lancer le site : {error}", error=out), 502)
    config.set_project_meta(slug, site_cmd=cmd)
    log_activity(_("Site lancé : {cmd}", cmd=cmd[:80]), "project", slug)
    return state(slug)


def stop(slug):
    name = _name(slug)
    now = state(slug)
    if not now:
        return
    if now["running"]:
        run(tmux_cmd("send-keys", "-t", f"={name}:", "C-c"), timeout=10)
        for _i in range(20):  # le temps de fermer proprement
            time.sleep(0.1)
            now = state(slug)
            if not now or not now["running"]:
                break
    run(tmux_cmd("kill-session", "-t", "=" + name), timeout=10)
    log_activity(_("Site arrêté"), "project", slug)


def stamp(slug, folder=None):
    """Change dès qu'un fichier du projet (ou du dossier affiché) change : l'aperçu se recharge."""
    p = projects.project_dir(slug).resolve()
    if folder and folder != ".":
        root = projects.safe_path(p, folder)
        files = [Path(d) / f for d, dirs, names in os.walk(root) for f in names][:MAX_FILES] if root.is_dir() else []
    else:
        files = [p / f for f in projects.all_files(slug, MAX_FILES)]
    last = n = 0
    for f in files:
        try:
            last = max(last, f.stat().st_mtime_ns)
            n += 1
        except OSError:
            continue
    return f"{n}-{last}"
