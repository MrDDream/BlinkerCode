"""Connexion : jetons de session et limite des essais ratés."""
import hashlib
import hmac
import ipaddress
import os
import secrets
import threading
import time

from .. import config, totp
from ..i18n import _
from ..util import ApiError

COOKIE = "blinkercode"
OLD_COOKIE = "helmshell"  # connexions ouvertes avant le changement de nom : valables jusqu'à leur expiration
SESSION_DAYS = 7    # glissant : le cookie est renouvelé à l'usage
_fails = {}
_fails_lock = threading.Lock()


# Jeton de session : « génération.expiration.session.signature ». La session reste la même quand le cookie est renouvelé :
# se déconnecter refuse aussi les copies plus anciennes. La génération (session_epoch) change pour
# déconnecter tous les appareils d'un coup (bouton dédié, 2FA, réglages OIDC) ; le changement de mot de
# passe, lui, régénère le secret.
def _epoch():
    try:
        return int(config.get("session_epoch") or 0)
    except (TypeError, ValueError):
        return 0


def _sign(payload):
    return hmac.new(config.secret(), payload.encode(), hashlib.sha256).hexdigest()


def make_token(session=""):
    payload = f"{_epoch()}.{int(time.time()) + SESSION_DAYS * 86400}.{session or secrets.token_hex(8)}"
    return f"{payload}.{_sign(payload)}"


def _ended():
    now = time.time()
    return {k: v for k, v in (config.get("ended_sessions") or {}).items() if v > now}


def end_session(token):
    """Déconnexion : les jetons de cette session sont refusés jusqu'à leur expiration, même copiés ailleurs."""
    if token_exp(token):
        config.update(ended_sessions={**_ended(), session_of(token): int(time.time()) + SESSION_DAYS * 86400})


def session_of(token):
    """Session d'un jeton ; ceux d'avant la 0.4 (trois parties) n'en portent pas : la leur vient du
    jeton lui-même, et passe à celui qui le renouvelle (se déconnecter refuse alors les deux)."""
    parts = token.split(".")
    return parts[2] if len(parts) == 4 else hashlib.sha256(token.encode()).hexdigest()[:16]


def token_exp(token):
    """Expiration d'un jeton valide, sinon None."""
    try:
        payload, _sep, sig = token.rpartition(".")
        epoch, exp = payload.split(".")[:2]
        if payload.count(".") > 2 or not hmac.compare_digest(sig, _sign(payload)) or int(epoch) != _epoch():
            return None
        if session_of(token) in (config.get("ended_sessions") or {}):
            return None
        return int(exp) if int(exp) > time.time() else None
    except (ValueError, AttributeError, TypeError):
        return None


def revoke_sessions(req=None):
    """Déconnecte tous les appareils ; celui qui fait la demande reçoit un nouveau cookie."""
    config.update(session_epoch=_epoch() + 1)
    if req is not None:
        req.extra_headers.append(("Set-Cookie", req.cookie_header(make_token())))


# Limitation des tentatives : enregistrée AVANT la vérification (pas de course pendant le hachage),
# par IP (IPv6 regroupées par /64) et au total, 10 minutes glissantes.
FAIL_WINDOW = 600
FAIL_MAX = int(os.environ.get("BLINKERCODE_LOGIN_MAX_FAILS") or 8)      # par IP (réglable pour les tests)
FAIL_GLOBAL = max(50, FAIL_MAX * 3)                                    # toutes IP confondues


def _fail_key(ip):
    try:
        a = ipaddress.ip_address(ip)
        if a.version == 6 and not getattr(a, "ipv4_mapped", None):
            return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    except ValueError:
        pass
    return ip


def _purge(now):
    for k in list(_fails):
        _fails[k] = [t for t in _fails[k] if now - t < FAIL_WINDOW]
        if not _fails[k]:
            del _fails[k]


def too_many_failures(ip):
    with _fails_lock:
        _purge(time.time())
        return (len(_fails.get(_fail_key(ip), [])) >= FAIL_MAX
                or sum(len(v) for v in _fails.values()) >= FAIL_GLOBAL)


def begin_attempt(ip):
    """Réserve une tentative ; None si la limite est atteinte. À annuler (end_attempt) en cas de succès."""
    with _fails_lock:
        now = time.time()
        _purge(now)
        key = _fail_key(ip)
        if len(_fails.get(key, [])) >= FAIL_MAX or sum(len(v) for v in _fails.values()) >= FAIL_GLOBAL:
            return None
        _fails.setdefault(key, []).append(now)
        return (key, now)


def end_attempt(handle):
    with _fails_lock:
        key, t = handle
        if t in _fails.get(key, []):
            _fails[key].remove(t)


def note_failure(ip):
    with _fails_lock:
        _fails.setdefault(_fail_key(ip), []).append(time.time())


def confirm(req, data):
    """Actions sensibles : mot de passe, et code 2FA s'il est actif, redemandés même si l'on est connecté."""
    handle = begin_attempt(req.client_ip())
    if not handle:
        raise ApiError(_("Trop de tentatives, réessaie dans quelques minutes"), 429)
    if not isinstance(data.get("password"), str) or not config.check_password(data["password"]):
        time.sleep(1)
        raise ApiError(_("Mot de passe incorrect"), 403)
    if totp.enabled() and not totp.verify(str(data.get("code") or "").strip()):
        raise ApiError(_("Code incorrect ou déjà utilisé"), 403)
    end_attempt(handle)
