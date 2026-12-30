"""Installation de la passerelle mobile (gateway.py) depuis Paramètres › Accès mobile.

- Coolify ou Dokploy : un service Compose, avec le domaine et le HTTPS gérés par l'outil ;
- « direct » : un service systemd de l'utilisateur, sans Docker. L'adresse à donner au reverse proxy est affichée ;
- « local » : rien à installer. Le téléphone passe par l'entrée directe (desk.py), sur le port de l'interface web, par le réseau
  local ou le VPN. Les installations d'avant avaient ici une passerelle sur une adresse locale : elle marche toujours.

La passerelle ne voit que deux dossiers : une copie de son code (deux fichiers) et celui du socket."""
import ipaddress
import json
import os
import re
import shutil
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import config, coolify, desk, devices, dokploy, legacy
from .i18n import _
from .util import ApiError, host_run, log_activity, open_url

SOURCE = Path(__file__).resolve().parent.parent
CODE = config.DATA_DIR / "gateway"
SOCKETS = config.DATA_DIR / "mobile"
UNIT = legacy.installed_name() + "-gateway"
NAME = "blinkercode-mobile"
# python:3.14-alpine, épinglée par son empreinte
IMAGE = "python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193"
TOOLS = {"coolify": coolify, "dokploy": dokploy}
_lock = threading.Lock()


def _saved():
    g = config.get("mobile_gateway")
    return g if isinstance(g, dict) and g.get("kind") else {}


def _copy():
    """Code de la passerelle, à part de celui de BlinkerCode. Vrai s'il a changé."""
    changed = False
    for src, dst in ((SOURCE / "gateway.py", CODE / "gateway.py"),
                     (SOURCE / "blinkercode" / "mobile_routes.py", CODE / "blinkercode" / "mobile_routes.py")):
        data = src.read_bytes()
        if dst.is_file() and dst.read_bytes() == data:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.chmod(0o644)
        os.replace(tmp, dst)
        changed = True
    (CODE / "blinkercode" / "__init__.py").touch()
    return changed


# --- Sans Docker : service systemd de l'utilisateur, sur l'hôte ----------------------

_ENV = 'export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"\n'


def unit(host, port):
    def q(v):  # « % » a un sens pour systemd
        return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
    return f"""[Unit]
Description=BlinkerCode mobile gateway
After=network.target

[Service]
ExecStart=/usr/bin/env python3 -u {q(CODE / "gateway.py").replace("$", "$$")}
Environment={q(f"BLINKERCODE_MOBILE_SOCKET={SOCKETS / 'api.sock'}")} BLINKERCODE_GATEWAY_HOST={host} BLINKERCODE_GATEWAY_PORT={port} PYTHONDONTWRITEBYTECODE=1
Restart=always
RestartSec=5
NoNewPrivileges=yes
MemoryMax=256M
TasksMax=512

[Install]
WantedBy=default.target
"""


def _install_direct(host, port):
    body = _ENV + f"""set -e
command -v python3 >/dev/null || {{ echo "python3"; exit 3; }}
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/{UNIT}.service <<'BLINKERCODE_FIN'
{unit(host, port)}BLINKERCODE_FIN
systemctl --user daemon-reload
systemctl --user enable {UNIT}
systemctl --user restart {UNIT}
sleep 2
systemctl --user is-active --quiet {UNIT} || {{ journalctl --user -u {UNIT} -n 6 --no-pager -o cat; exit 4; }}
"""
    code, out = host_run(body)
    if code == 3:
        raise ApiError(_("python3 est introuvable sur le serveur"), 502)
    if code:
        if code == 4:
            _remove_direct()  # ne pas la laisser redémarrer en boucle
        if "Address already in use" in out:
            raise ApiError(_("Le port {port} est déjà utilisé sur le serveur", port=port), 409)
        raise ApiError(_("La passerelle n'a pas démarré : {detail}", detail=out[-400:] or code), 502)


_SKIP = re.compile(r"lo$|docker|br-|veth|virbr|cni|flannel|cali|podman|lxcbr|lxdbr|incusbr|vmnet|vboxnet")
_VPN = (("tailscale", "Tailscale"), ("wt", "NetBird"), ("nb", "NetBird"), ("netbird", "NetBird"), ("wg", "WireGuard"), ("zt", "ZeroTier"),
        ("tun", ""), ("tap", ""), ("ppp", ""))


def networks():
    """Adresses privées du serveur (réseau local, VPN) où l'application peut le joindre, le VPN d'abord, et le pare-feu actif."""
    _code, out = host_run("""ip -o -4 addr show up scope global 2>/dev/null
if grep -qi '^ENABLED=yes' /etc/ufw/ufw.conf 2>/dev/null; then echo "PAREFEU ufw"
elif systemctl is-active --quiet firewalld 2>/dev/null; then echo "PAREFEU firewalld"; fi""", timeout=15)
    found, wall = {}, ""
    for line in out.splitlines():
        p = line.split()
        if len(p) == 2 and p[0] == "PAREFEU":
            wall = p[1]
        elif len(p) > 3 and p[2] == "inet" and re.fullmatch(r"[\w.@:-]+", p[1]) and not _SKIP.match(p[1]):
            try:
                ip = ipaddress.IPv4Address(p[3].split("/")[0])
            except ValueError:
                continue
            if ip.is_global or ip.is_link_local or ip.is_multicast:
                continue
            vpn = next((n for k, n in _VPN if p[1].startswith(k)), None)
            found.setdefault(str(ip), {"ip": str(ip), "iface": p[1], "kind": "lan" if vpn is None else "vpn", "name": vpn or ""})
    return {"addresses": sorted(found.values(), key=lambda a: a["kind"] != "vpn"), "firewall": wall}


def _remove_direct():
    return host_run(_ENV + f"""systemctl --user disable --now {UNIT} || [ ! -e ~/.config/systemd/user/{UNIT}.service ] || exit 1
rm -f ~/.config/systemd/user/{UNIT}.service
systemctl --user daemon-reload""")


# --- Coolify et Dokploy --------------------------------------------------------------

def compose():
    st = SOCKETS.stat()
    s = json.dumps  # une chaîne JSON est une chaîne YAML valable
    return f"""# Passerelle mobile de BlinkerCode, créée depuis Paramètres > Accès mobile.
services:
  gateway:
    image: {IMAGE}
    restart: unless-stopped
    command: ["python3", "-u", "/app/gateway.py"]
    user: "{st.st_uid}:{st.st_gid}"
    expose:
      - "8788"
    environment:
      BLINKERCODE_MOBILE_SOCKET: /run/blinkercode/api.sock
      PYTHONDONTWRITEBYTECODE: "1"
    volumes:
      - {s(f"{CODE}:/app:ro")}
      - {s(f"{SOCKETS}:/run/blinkercode")}
    healthcheck:
      test: ["CMD-SHELL", "python3 -c \\"import socket; socket.create_connection(('127.0.0.1', 8788), 5)\\""]
      interval: 60s
      timeout: 10s
      retries: 3
      start_period: 10s
    read_only: true
    mem_limit: 256m
    pids_limit: 512
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
"""


# --- Vue de l'interface web ----------------------------------------------------------

def _url(url):
    url = str(url or "").strip().rstrip("/")
    if url and not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::\d{1,5})?", url):
        raise ApiError(_("Adresse attendue sous la forme http(s)://…"))
    return url


def info():
    g = _saved()
    return {"installed": {k: g.get(k) for k in ("kind", "host", "port", "local")} if g else None,
            "addresses": desk.addresses_seen() if g.get("kind") == "entry" else [],
            "tools": [k for k, m in TOOLS.items() if m.configured()]}


def install(d):
    kind, url = d.get("kind"), _url(d.get("url"))
    if kind not in ("coolify", "dokploy", "direct", "local"):
        raise ApiError(_("Choisis où installer la passerelle"))
    if kind not in ("direct", "local") and not url:
        raise ApiError(_("Indique l'adresse publique de la passerelle mobile"))
    if not _lock.acquire(blocking=False):
        raise ApiError(_("Une installation est déjà en cours"), 409)
    try:
        if _saved():
            raise ApiError(_("Une passerelle est déjà installée : retire-la d'abord"), 409)
        saved = {"kind": kind}
        if kind == "local":
            return _enter()
        if kind == "direct":
            try:
                host, port = str(ipaddress.IPv4Address(str(d.get("host") or "127.0.0.1"))), int(d.get("port") or 8788)
            except (ValueError, TypeError):
                raise ApiError(_("Adresse ou port d'écoute invalide")) from None
            if not 1024 <= port <= 65535:
                raise ApiError(_("Le port doit être compris entre 1024 et 65535"))
            saved.update(host=host, port=port)
        _copy()
        if kind == "direct":
            _install_direct(host, port)
        else:
            if not TOOLS[kind].configured():
                raise ApiError(_("Cet outil n'est pas relié à BlinkerCode (Paramètres › Déploiement)"))
            saved["id"] = TOOLS[kind].create_compose(NAME, compose(), "gateway", 8788, url)
        config.update(mobile_gateway=saved)
        if url:
            devices.configure(True, url)
        log_activity(_("Passerelle mobile installée"), "deploy")
    finally:
        _lock.release()
    return info()


def _enter():
    """Téléphones par l'entrée directe. Les adresses d'un téléphone suivent celles du serveur : aucune à choisir."""
    if not config.get("desk_hosts") and not [a for a in networks()["addresses"] if desk.reachable(a["ip"])]:
        raise ApiError(_("Aucune adresse locale ou VPN de ce serveur n'est autorisée par l'accès réseau (Paramètres › Sécurité)"), 409)
    before = {k: config.get(k) for k in ("mobile_gateway", "mobile_enabled", "mobile_url")}
    config.update(mobile_gateway={"kind": "entry"}, mobile_enabled=True, mobile_url=desk.addresses()[0])
    try:
        desk.sync()
    except ApiError:
        config.update(**before)
        raise
    log_activity(_("Accès mobile par le réseau local ou le VPN activé"), "deploy")
    return info()


def switch(on, url):
    """Active ou coupe l'accès mobile. Sans passerelle, l'adresse n'est pas à saisir."""
    entry = _saved().get("kind") == "entry"
    devices.configure(on, desk.addresses()[0] if entry else url)
    if entry:
        desk.sync()


def remove():
    with _lock:
        g = _saved()
        if not g:
            raise ApiError(_("Aucune passerelle installée d'ici"), 404)
        if g["kind"] == "entry":
            config.update(mobile_gateway=None)
            devices.configure(False, "")
            desk.sync()
            return info()
        if g["kind"] == "direct":
            code, out = _remove_direct()
            if code:
                raise ApiError(_("La passerelle n'a pas pu être retirée : {detail}", detail=out[-400:]), 502)
        else:
            TOOLS[g["kind"]].delete_compose(g["id"])
        config.update(mobile_gateway=None)
        shutil.rmtree(CODE, ignore_errors=True)
        log_activity(_("Passerelle mobile retirée"), "deploy")
    return info()


def check():
    """L'adresse publique mène-t-elle à la passerelle, et la passerelle à BlinkerCode ? ok | upstream | other | down | moved | off"""
    url = config.get("mobile_url")
    if not url or not devices.enabled():
        return {"state": "off"}
    if _saved().get("kind") == "entry":
        return {"state": "ok"} if desk.desk.on() else {"state": "down", "detail": desk.desk.error}
    req = urllib.request.Request(url + "/m/challenge", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "BlinkerCode"})
    try:
        with open_url(req, timeout=8) as r:
            return {"state": "ok" if _ours(r.read(4096)) else "other"}
    except urllib.error.HTTPError as e:
        if _ours(e.read(4096)):
            return {"state": "ok"}
        return {"state": "upstream" if e.code == 502 else "other", "detail": f"HTTP {e.code}"}
    except (urllib.error.URLError, OSError, ValueError) as e:
        g = _saved()
        if g.get("local") and g["host"] not in [a["ip"] for a in networks()["addresses"]]:
            return {"state": "moved", "detail": g["host"]}
        return {"state": "down", "detail": str(getattr(e, "reason", e))[:200]}


def _ours(raw):
    try:
        d = json.loads(raw)
    except ValueError:
        return False
    return isinstance(d, dict) and "nonce" in d


def refresh():
    """Au démarrage : après une mise à jour de BlinkerCode, la passerelle reprend le nouveau code."""
    def go():
        try:
            with _lock:  # pas pendant une installation ou un retrait
                g = _saved()
                if not g or g["kind"] == "entry" or not _copy():
                    return
                if g["kind"] == "direct":
                    host_run(_ENV + f"systemctl --user restart {UNIT}")
                else:
                    TOOLS[g["kind"]].restart_compose(g["id"])
        except Exception as e:
            print(f"[passerelle] {e}", file=sys.stderr, flush=True)
    threading.Thread(target=go, daemon=True).start()
