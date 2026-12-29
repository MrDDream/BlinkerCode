"""Mise à jour de BlinkerCode en un clic, vers la dernière version publiée sur GitHub.

- Service systemd et clone Git : récupère le tag de la version, vérifie que le code se lit, redémarre le service.
- Docker Compose : récupère l'image, recrée le conteneur. Demande que la personne puisse utiliser Docker sans sudo.
- Coolify : demande à Coolify de redémarrer le service avec la nouvelle image.

Dans les deux premiers cas, tout tourne sur l'hôte, dans la session tmux des installations (installer.py) : la mise à jour
survit au redémarrage de BlinkerCode, et la version d'avant revient si la nouvelle ne démarre pas. Le nouveau serveur dit
qu'il a démarré en écrivant sa version dans installations/version (started())."""
import json
import os
import re
import shlex
import sys
import threading
import time
import urllib.error
import urllib.request

from . import __version__, config, coolify, installer, legacy, updates
from .i18n import _
from .util import ApiError, host_run, log_activity, open_url

REPO = "https://github.com/MrDDream/BlinkerCode.git"
IMAGE = "mrddream/blinkercode"
REGISTRY = "https://ghcr.io"
MARK = installer.DIR / "version"
WAIT = 90            # secondes laissées au nouveau serveur pour démarrer
REMOTE_WAIT = 600    # avec Coolify, téléchargement de l'image compris
_VERSION_RE = re.compile(r"\d+\.\d+\.\d+")


def started():
    """Appelé quand le serveur écoute : la mise à jour en cours sait que cette version démarre."""
    try:
        MARK.parent.mkdir(parents=True, exist_ok=True)
        MARK.parent.chmod(0o700)
        MARK.write_text(__version__ + "\n")
    except OSError:
        pass
    job = installer.progress()
    if job and job["kind"] == installer.UPDATE and job["state"] == "running" and _remote():
        threading.Thread(target=_follow_remote, args=(True,), daemon=True).start()


def _remote():
    return bool((installer._read() or {}).get("remote"))


def _container_id():
    host = os.environ.get("HOSTNAME", "")
    return host if re.fullmatch(r"[0-9a-f]{12}", host) else ""


def _unit():
    return legacy.installed_name() + ".service"


# Ajoutée au groupe docker après le démarrage de ses services, la personne n'y a pas encore droit partout : sg le lui donne.
# Le script est relancé une seule fois, par son propre chemin.
_DOCKER_SH = """if [ -z "${BLINKERCODE_SG:-}" ] && ! docker version >/dev/null 2>&1 && id -nG "$(id -un)" | grep -qw docker; then
  export BLINKERCODE_SG=1
  exec sg docker -c "bash '$0'"
fi
"""


def plan():
    """{"how": "git" | "docker" | "coolify" | "", "why"} : la façon de mettre à jour cette installation, ou ce qui l'empêche."""
    if not installer._in_container():
        if updates.install_kind() != "git":
            return {"how": "", "why": "manual"}
        code, out = host_run(f"systemctl --user show -p MainPID --value {_unit()}", timeout=10)
        return {"how": "git", "why": ""} if code == 0 and out.strip() == str(os.getpid()) else {"how": "", "why": "manual"}
    if updates.install_kind() != "docker":
        return {"how": "", "why": "manual"}  # code monté depuis un dossier : à la main
    if os.environ.get("COOLIFY_RESOURCE_UUID"):
        return {"how": "coolify", "why": ""} if coolify.configured() else {"how": "", "why": "coolify"}
    cid = _container_id()
    if not cid:
        return {"how": "", "why": "manual"}
    code, out = host_run(_DOCKER_SH + "docker inspect -f "
                         f"'{{{{index .Config.Labels \"com.docker.compose.project.working_dir\"}}}}' {cid}", timeout=15)
    folder = out.splitlines()[-1].strip() if code == 0 and out else ""
    if not folder.startswith("/"):
        return {"how": "", "why": "docker"}
    if folder.startswith("/etc/dokploy"):
        return {"how": "", "why": "dokploy"}
    return {"how": "docker", "why": ""}


def image_ready(version):
    """L'image de cette version est-elle publiée ? Elle arrive quelques minutes après la release."""
    try:
        with open_url(f"{REGISTRY}/token?scope=repository:{IMAGE}:pull", timeout=10) as r:
            token = json.loads(r.read(100_000)).get("token", "")
        req = urllib.request.Request(f"{REGISTRY}/v2/{IMAGE}/manifests/{version}", method="HEAD", headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json"})
        with open_url(req, timeout=10):
            return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise ApiError(_("Le registre des images a répondu {code}", code=e.code), 502) from None
    except (OSError, ValueError) as e:
        raise ApiError(_("Registre des images injoignable : {reason}", reason=getattr(e, "reason", e)), 502) from None


# Attend que le nouveau serveur se signale, puis qu'il tienne quelques secondes. Abandonne dès qu'il a planté plusieurs fois.
_WAIT_SH = """wait_new() {
  local i
  for ((i = 0; i < WAIT; i++)); do
    sleep 1
    if [ "$(cat "$MARK" 2>/dev/null)" = "$WANT" ]; then
      sleep 4
      if alive; then return 0; fi
    fi
    if [ "$(crashes)" -ge 2 ] 2>/dev/null; then return 1; fi
  done
  return 1
}
"""


def _git_script(version):
    q = shlex.quote
    return f"""set -u
export GIT_TERMINAL_PROMPT=0
MARK={q(str(MARK))}; WAIT={WAIT}; UNIT={q(_unit())}; PY={q(sys.executable)}; TAG=v{version}
alive() {{ systemctl --user is-active --quiet "$UNIT"; }}
crashes() {{ systemctl --user show -p NRestarts --value "$UNIT"; }}
{_WAIT_SH}
git() {{ command git -c core.hooksPath=/dev/null "$@"; }}
cd {q(str(updates.REPO_DIR))} || {{ echo '@@error local'; exit 1; }}
echo '@@step download'
OLD=$(git rev-parse HEAD) || {{ echo '@@error local'; exit 1; }}
git fetch --no-tags {q(REPO)} "+refs/tags/$TAG:refs/tags/$TAG" || {{ echo '@@error download'; exit 1; }}
echo '@@step install'
if ! git merge-base --is-ancestor "$TAG^{{commit}}" HEAD; then
  git merge --ff-only "$TAG^{{commit}}" || {{ echo '@@error local'; exit 1; }}
fi
undo() {{ git reset --keep "$OLD"; }}
"$PY" -B - <<'FIN' || {{ undo; echo '@@error code'; exit 1; }}
import ast, pathlib
for f in [pathlib.Path("server.py"), pathlib.Path("gateway.py"), *pathlib.Path("blinkercode").rglob("*.py")]:
    ast.parse(f.read_bytes(), str(f))
FIN
WANT=$(cat VERSION)
echo '@@step restart'
rm -f "$MARK"
systemctl --user restart "$UNIT"
if wait_new; then exit 0; fi
journalctl --user -u "$UNIT" -n 30 --no-pager 2>/dev/null
echo '@@step rollback'
undo; WANT=$(cat VERSION); rm -f "$MARK"
systemctl --user restart "$UNIT"
if wait_new; then echo '@@error rolled-back'; else echo '@@error down'; fi
exit 1
"""


def _docker_script(version):
    q = shlex.quote
    return _DOCKER_SH + f"""set -u
export GIT_TERMINAL_PROMPT=0
MARK={q(str(MARK))}; WAIT={WAIT}; WANT={version}; CID={_container_id()}
label() {{ docker inspect -f "{{{{index .Config.Labels \\"com.docker.compose.$1\\"}}}}" "$CID"; }}
echo '@@step download'
DIR=$(label project.working_dir) && FILES=$(label project.config_files) && PROJECT=$(label project) && SERVICE=$(label service) \\
  && ENVF=$(label project.environment_file) && REF=$(docker inspect -f '{{{{.Config.Image}}}}' "$CID") \\
  && OLD=$(docker inspect -f '{{{{.Image}}}}' "$CID") || {{ echo '@@error docker'; exit 1; }}
case $REF in ghcr.io/{IMAGE}:*) ;; *) echo "$REF"; echo '@@error image'; exit 1 ;; esac
[ -n "$ENVF" ] || ENVF=$DIR/.env
[ -f "$ENVF" ] || {{ echo "$ENVF"; echo '@@error env'; exit 1; }}
cd "$DIR" || {{ echo '@@error docker'; exit 1; }}
ARGS=(-p "$PROJECT" --env-file "$ENVF")
while IFS= read -r f; do ARGS+=(-f "$f"); done < <(tr ',' '\\n' <<< "$FILES")
# La passerelle mobile, si elle tourne dans le même projet, suit la même version
if [ -n "$(docker ps -q --filter "label=com.docker.compose.project=$PROJECT" --filter label=com.docker.compose.service=gateway)" ]; then
  ARGS+=(--profile mobile)
fi
compose() {{ docker compose "${{ARGS[@]}}" "$@"; }}
alive() {{
  local id; id=$(compose ps -q "$SERVICE") && [ "$(docker inspect -f '{{{{.State.Running}}}} {{{{.RestartCount}}}}' "$id")" = 'true 0' ]
}}
crashes() {{ docker inspect -f '{{{{.RestartCount}}}}' "$(compose ps -aq "$SERVICE")"; }}
{_WAIT_SH}
# Version choisie à la main dans le fichier de réglages : remplacée par la nouvelle
if [[ $REF =~ :[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then
  cp -p "$ENVF" "$ENVF.bak"
  sed -i -E 's/^((BLINKERCODE|HELMSHELL)_VERSION=).*/\\1{version}/' "$ENVF"
fi
back() {{ if [[ $REF =~ :[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then mv -f "$ENVF.bak" "$ENVF"; else docker tag "$OLD" "$REF"; fi; }}
NEW=$(compose config --images | grep -m1 -F 'ghcr.io/{IMAGE}:') || {{ back; echo '@@error docker'; exit 1; }}
compose pull "$SERVICE" || {{ back; echo '@@error download'; exit 1; }}
if [ "$(docker image inspect -f '{{{{index .Config.Labels "org.opencontainers.image.version"}}}}' "$NEW")" != "$WANT" ]; then
  back; echo "$NEW"; echo '@@error image'; exit 1
fi
# Le fichier Compose suit la version, s'il vient d'un clone Git sans modification locale
CODE=$(git rev-parse HEAD 2>/dev/null)
if [ -n "$CODE" ] && git fetch --no-tags {q(REPO)} "+refs/tags/v{version}:refs/tags/v{version}"; then
  git -c core.hooksPath=/dev/null merge --ff-only "v{version}^{{commit}}" || true
fi
echo '@@step restart'
rm -f "$MARK"
if compose up -d && wait_new; then docker image rm "$OLD" >/dev/null 2>&1; exit 0; fi
compose logs --tail 30 --no-color "$SERVICE"
echo '@@step rollback'
[ -z "$CODE" ] || git reset --keep "$CODE"
back; WANT={__version__}; rm -f "$MARK"
if compose up -d --pull never && wait_new; then echo '@@error rolled-back'; else echo '@@error down'; fi
exit 1
"""


def start():
    v = updates.check()
    version = v.get("latest") or ""
    if not v["available"] or not _VERSION_RE.fullmatch(version):
        raise ApiError(_("BlinkerCode est déjà à jour"), 409)
    how = plan()["how"]
    if not how:
        raise ApiError(_("Cette installation se met à jour à la main"), 409)
    if how != "git" and not image_ready(version):
        raise ApiError(_("L'image Docker de cette version est encore en préparation. Réessaie dans quelques minutes."), 409)
    if how == "coolify":
        installer.launch(installer.UPDATE, "", target=version, remote=True)
        try:
            coolify.update_compose(os.environ["COOLIFY_RESOURCE_UUID"])
        except ApiError:
            installer.end("coolify")
            raise
        threading.Thread(target=_follow_remote, daemon=True).start()
    else:
        installer.launch(installer.UPDATE, _git_script(version) if how == "git" else _docker_script(version), target=version)
        installer.watch()
    log_activity(_("Mise à jour de BlinkerCode lancée : version {v}", v=version), "deploy")
    return installer.progress()


def _follow_remote(restarted=False):
    """Coolify recrée le conteneur : le nouveau serveur constate la fin, l'ancien abandonne si rien ne se passe."""
    job = installer._read() or {}
    if updates.parse_version(__version__) >= updates.parse_version(job.get("target")):
        installer.end()
        log_activity(_("BlinkerCode mis à jour : version {v}", v=__version__), "deploy")
        return
    if restarted:  # redémarré, mais avec la même image : version fixée dans Coolify
        installer.end("image")
        return
    left = job.get("started", 0) + REMOTE_WAIT - time.time()
    time.sleep(max(0, left))
    if (installer._read() or {}).get("started") == job.get("started"):
        installer.end("coolify")
