"""Entrée directe des applications : chiffrée, sur le port de l'interface web, jamais ouverte sur Internet.

Un PC y administre le serveur ; un téléphone peut y passer aussi, sans passerelle, avec ses droits de téléphone.

- Aucun port de plus : server.py reconnaît le premier octet d'une connexion chiffrée et la sépare de la page web.
- Chiffrée par un certificat créé ici, dont l'empreinte est dans le lien d'ajout : l'application refuse tout autre certificat.
- Mêmes appareils et mêmes signatures que l'application mobile (devices.py), avec un droit d'administration en plus.
- Une adresse d'Internet est refusée avant même le début du chiffrement, quels que soient les réglages.

Ce module tient aussi l'ouverture et la fermeture de l'interface web : un serveur peut s'en passer. server.py fournit de
quoi écouter ; tout le reste (interface web, commande « blinkercode ») passe par les fonctions d'ici."""
import hashlib
import ipaddress
import os
import re
import ssl
import subprocess
import threading
import time
import urllib.parse

from . import access, config, devices, gateway_setup, mobile_routes
from .i18n import _
from .util import ApiError, child_env, log_login

DIR = config.DATA_DIR / "desk"
CERT, KEY = DIR / "certificat.pem", DIR / "cle.pem"
_lock = threading.RLock()


class Entry:
    """Une entrée ouverte ou fermée pendant que BlinkerCode tourne. `make` l'ouvre et rend de quoi la fermer (server.py)."""

    def __init__(self, name):
        self.name, self.make, self.srv, self.error = name, None, None, ""
        self.shut = False  # fermée en cours de route : les connexions gardées ouvertes ne servent plus

        self.ops, self.turn = threading.RLock(), 0  # ouvrir et fermer ne se croisent pas

    def on(self):
        return self.srv is not None

    def start(self):
        with self.ops:
            self.turn += 1  # annule une fermeture qui attendait
            if self.srv or not self.make:
                return
            self.error = ""
            self.srv, self.shut = self.make(), False

    def stop(self, turn=None):
        with self.ops:
            if turn not in (None, self.turn):
                return
            srv, self.srv, self.shut = self.srv, None, True
            if srv:
                srv.close()

    def stop_soon(self):
        """Ferme une fois la réponse en cours partie : la demande arrive souvent par cette entrée même."""
        with self.ops:
            self.turn += 1
            turn = self.turn

        def run():
            time.sleep(0.5)
            self.stop(turn)
        threading.Thread(target=run, daemon=True).start()


web, desk = Entry("web"), Entry("desk")


# --- Certificat ------------------------------------------------------------------

def _certificate():
    """Crée la clé et le certificat s'ils manquent. Vingt ans : c'est son empreinte qui compte, pas sa date."""
    if CERT.is_file() and KEY.is_file():
        return
    DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DIR, 0o700)
    tmp = [p.with_suffix(".tmp") for p in (CERT, KEY)]
    for p in tmp:
        p.unlink(missing_ok=True)
        os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    try:
        r = subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-sha256",
                            "-days", "7300", "-subj", "/CN=blinkercode", "-keyout", str(tmp[1]), "-out", str(tmp[0])],
                           capture_output=True, text=True, timeout=30, env=child_env(), stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise ApiError(_("Il manque le programme openssl sur ce serveur : installe-le, puis recommence"), 409) from None
    except subprocess.TimeoutExpired:
        raise ApiError(_("Le certificat n'a pas pu être créé"), 500) from None
    if r.returncode:
        print(f"[desk] openssl : {r.stderr[-400:]}", flush=True)
        raise ApiError(_("Le certificat n'a pas pu être créé"), 500)
    os.replace(tmp[1], KEY)
    os.replace(tmp[0], CERT)


def fingerprint():
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(CERT.read_text())).hexdigest()


def tls():
    """Réglages du chiffrement : TLS 1.3 seulement, les deux côtés sont à nous."""
    with _lock:
        _certificate()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(CERT, KEY)
    return ctx


# --- Adresses --------------------------------------------------------------------

def web_port():
    return int(os.environ.get("BLINKERCODE_PORT") or 8787)


def port():
    """Celui de l'interface web, sauf si BLINKERCODE_DESK_PORT en demande un à part."""
    try:
        return int(os.environ.get("BLINKERCODE_DESK_PORT") or web_port())
    except ValueError:
        return web_port()


def bind():
    """Mêmes interfaces que le web ; BLINKERCODE_DESK_HOST ne compte qu'avec un port à part."""
    apart = os.environ.get("BLINKERCODE_DESK_HOST") if port() != web_port() else ""
    return apart or os.environ.get("BLINKERCODE_HOST") or "0.0.0.0"


def reachable(ip):
    """Cette adresse peut-elle ouvrir une connexion ? Jamais depuis Internet ; sinon, la règle d'accès réseau du web.
    La machine elle-même passe toujours : c'est par là qu'arrive un tunnel SSH, et la signature reste exigée."""
    try:
        a = ipaddress.ip_address(str(ip))
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    if a.is_global or a.is_multicast or a.is_unspecified:
        return False
    return a.is_loopback or bool(access.evaluate(str(a), {})["allowed"])


def addresses():
    """Adresses où l'application essaie de joindre le serveur, dans l'ordre. Celles que la règle d'accès refuserait n'y sont pas."""
    given = config.get("desk_hosts") or []
    found = given or [a["ip"] for a in gateway_setup.networks()["addresses"] if reachable(a["ip"])]
    return [f"https://{'[' + h + ']' if ':' in h else h}:{port()}" for h in found or ["127.0.0.1"]]


def _hosts(values):
    out = []
    for h in values if isinstance(values, list) else re.split(r"[\s,]+", str(values or "")):
        h = str(h).strip().strip("[]").lower()
        if not h:
            continue
        try:
            if ipaddress.ip_address(h).is_global:
                raise ApiError(_("L'administration ne passe pas par Internet : donne une adresse du réseau local ou du VPN"))
        except ValueError:
            if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?", h):
                raise ApiError(_("Adresse invalide : {value}", value=h[:80])) from None
        if h not in out:
            out.append(h)
    return out[:8]


# --- Réglages --------------------------------------------------------------------

def info():
    on = devices.enabled(True)
    return {"enabled": on, "running": on and desk.on(), "error": desk.error, "port": port(), "hosts": config.get("desk_hosts") or [],
            "web": web.on(), "admins": len(devices.admins())}


def phones():
    """Les téléphones passent-ils par ici, sans passerelle ? (gateway_setup.py)"""
    g = config.get("mobile_gateway")
    return devices.enabled() and isinstance(g, dict) and g.get("kind") == "entry"


def sync():
    """Ouvre ou ferme l'entrée selon les réglages : elle sert tant qu'un PC ou un téléphone peut en avoir besoin."""
    if devices.enabled(True) or phones():
        _open_desk()
    else:
        desk.stop_soon()


def _open_desk():
    try:
        desk.start()
    except ApiError as e:
        desk.error = str(e)
        raise
    except OSError as e:
        desk.error = _("Le port {port} ne s'ouvre pas : {error}", port=port(), error=e.strerror or e)
        raise ApiError(desk.error, 409) from None


def configure(on, hosts=None):
    vals = {} if hosts is None else {"desk_hosts": _hosts(hosts)}
    if not on and not web.on():
        raise ApiError(_("C'est la seule entrée de ce serveur : active d'abord l'interface web"), 409)
    before = devices.enabled(True)
    old = {k: config.get(k) for k in vals}
    config.update(**vals, desk_enabled=bool(on))
    _seen["t"] = 0.0
    try:
        sync()
    except ApiError:
        config.update(**old, desk_enabled=before)
        raise
    if not on:
        devices.close_sessions(desk=True)
    if before != bool(on):
        log_login(_("Administration depuis un PC activée") if on else _("Administration depuis un PC désactivée"))
    return info()


def set_web(on, force=False):
    """Ouvre ou ferme l'interface web. On ne la ferme que si un PC peut prendre le relais (`force` : depuis le serveur même)."""
    if on:
        try:
            web.start()
        except OSError as e:
            raise ApiError(_("L'interface web ne s'ouvre pas : {error}", error=e.strerror or e), 409) from None
    elif not force and not (info()["running"] and devices.admins()):
        raise ApiError(_("Relie d'abord un PC qui peut administrer le serveur : sinon, plus rien ne permettrait de l'ouvrir"), 409)
    before = config.get("web_enabled") is not False
    config.update(web_enabled=bool(on))
    if not on:
        web.stop_soon()
    if before != bool(on):
        log_login(_("Interface web activée") if on else _("Interface web désactivée"))
    return info()


def pair(rights=(), start=False):
    """Lien d'ajout d'un PC, valable 5 minutes et une seule fois ; `start` ouvre d'abord l'administration. Sans interface web, le premier PC reçoit tous les droits :
    rien d'autre ne permettrait de régler le serveur."""
    if not web.on() and not devices.admins():
        rights = devices.RIGHTS
    rights = devices.clean_rights(rights, True)
    if not any(r in devices.DESK_RIGHTS for r in rights):
        raise ApiError(_("Choisis au moins un droit pour ce PC"))
    if start and not info()["running"]:
        configure(True)
    if not info()["running"]:
        raise ApiError(desk.error or _("Active d'abord l'administration depuis un PC"), 409)
    return {**_link("desk", devices.open_pairing(True, rights)), "rights": rights}


def gateway():
    """Adresse publique de la passerelle, s'il y en a une."""
    return config.get("mobile_url") or "" if devices.enabled() and not phones() else ""


def _link(kind, secret):
    urls = addresses()
    # Le domaine de la passerelle d'abord : c'est l'adresse que la personne connaît, et la seule qui réponde hors du réseau et du VPN
    gate = gateway() if kind == "desk" else ""
    q = urllib.parse.urlencode([*([("gate", gate)] if gate.startswith("https://") else []), *(("url", u) for u in urls), ("s", secret), ("fp", fingerprint())])
    return {"link": f"blinkercode://{kind}?{q}", "expires": devices.PAIR_TTL, "addresses": urls}


def pair_phone():
    """Lien du QR code : par la passerelle, ou par ici avec l'empreinte du certificat."""
    if not phones():
        return devices.start_pairing()
    if not desk.on():
        raise ApiError(desk.error or _("Active d'abord l'accès mobile"), 409)
    return _link("pair", devices.open_pairing(False))


# --- Droits ------------------------------------------------------------------------

_S = r"/api/projects/[A-Za-z0-9][A-Za-z0-9._-]*"
# Ce qui s'ajoute aux routes du téléphone (mobile_routes.py), droit par droit. Une route qui n'est nulle part demande « settings ».
_RIGHTS = [(right, re.compile(m), re.compile(p)) for right, m, p in (
    ("", "GET", r"/api/(?:device|version|overview|activity|metrics|sessions|repo-sessions|tasks|(?:claude|codex)/usage)"),
    ("", "GET", _S + r"/(?:search|agents/history|claude|claude/history(?:/[\w-]+)?|site/version)"),
    ("edit", ".*", _S),
    ("edit", ".*", r"/api/folders|/api/trash(?:/.*)?"),
    ("edit", ".*", _S + r"/(?:icon(?:/candidates)?|file|mkdir|newfile|rename|delete|files|upload|download)"),
    ("edit", ".*", _S + r"/(?:git/.*|branches(?:/.*)?|skills|tasks|on-fail(?:/fix)?|claude/.*)"),
    ("edit", ".*", r"/api/tasks(?:/.*)?"),
    ("terminal", ".*", r"/api/(?:term|terminals)(?:/.*)?"),
    ("terminal", ".*", _S + r"/(?:run|commands)"),
    ("deploy", ".*", r"/api/deploy/.*"),
)]


def needed(method, path):
    """Droit demandé par une route : « » si tout appareil l'a."""
    if mobile_routes.allowed(method, "/m" + path):
        return ""
    return next((right for right, m, p in _RIGHTS if m.fullmatch(method) and p.fullmatch(path)), "settings")


def set_rights(device_id, rights):
    if not web.on() and devices.admins() == [device_id] and "settings" not in (rights or ()):
        raise ApiError(_("C'est le seul PC qui peut régler ce serveur : donne d'abord ce droit à un autre"), 409)
    if devices.gains(device_id, rights) and not devices.enabled(True):
        configure(True)
    devices.set_rights(device_id, rights)


def gate_session(data, ip):
    """Session ouverte par la passerelle : un PC qui a l'administration apprend par où elle passe, sans nouveau lien."""
    out = devices.open_session(data, ip)
    if out.get("session") and devices.enabled(True) and desk.on():
        found = devices.offer(str(data.get("id")), str(data.get("nonce")), fingerprint(), addresses_seen())
        if found:
            out["admin"] = found
    return out


def session(data, ip, pc=True):
    """Session ouverte par ici ; l'application apprend au passage les adresses du moment, et un PC celle de la passerelle."""
    out = devices.open_session(data, ip, desk=pc)
    if out.get("session"):
        out["desk"] = addresses_seen()
        if pc:
            out["gateway"] = gateway()
    return out


_seen = {"t": 0.0, "urls": []}


def addresses_seen():
    """Adresses, relues au plus une fois par minute (la recherche lance un programme)."""
    with _lock:
        if time.time() - _seen["t"] > 60:
            _seen.update(t=time.time(), urls=addresses())
        return list(_seen["urls"])


def start():
    """Au démarrage : un refus est écrit au journal et dans les réglages, sans arrêter BlinkerCode."""
    if not (devices.enabled(True) or phones()):
        return
    try:
        sync()
        print(_("Entrée directe des applications : port {port}, chiffrée", port=port()), flush=True)
    except ApiError as e:
        print(_("Entrée directe des applications indisponible : {error}", error=e), flush=True)
