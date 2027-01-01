"""Routes : compte, photo, déconnexion, double authentification, clés d'accès."""
import os

from .. import config, passkeys, personal, system, totp
from ..i18n import _
from ..util import ApiError, log_activity, log_login
from .auth import COOKIE, OLD_COOKIE, begin_attempt, confirm, end_attempt, end_session, revoke_sessions
from .routing import route


def clean_name(name):
    """Pseudo affiché : une ligne, 40 caractères."""
    return " ".join("".join(c if c.isprintable() else " " for c in name).split())[:40]


@route("GET", r"/api/me")
def r_me(req, m):
    if req.app:  # l'application a sa propre langue ; elle montre seulement qui l'utilise
        return {"user": config.get("display_name") or system_user(), "avatar": _avatar_version()}
    return {"ok": True, "language": config.get("language") or "en", "setup": config.get("setup") == "todo"}


@route("PUT", r"/api/me")
def r_me_put(req, m):
    """Pseudo seul : ce qu'un appareil associé peut changer du compte, avec la photo."""
    d = req.json()
    if "display_name" in d:
        config.update(display_name=clean_name(str(d["display_name"])))
    return {"user": config.get("display_name") or system_user(), "avatar": _avatar_version()}


# Profil : pseudo (réglage display_name) et photo, une seule image dans le dossier de configuration
AVATAR = config.DATA_DIR / "photo-profil"
AVATAR_MAX = 1024 * 1024


def _avatar_type(data):
    """Type lu dans l'image elle-même : seuls PNG, JPEG et WebP sont acceptés (jamais de SVG)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _avatar_version():
    try:
        return AVATAR.stat().st_mtime_ns // 1_000_000
    except OSError:
        return 0


@route("GET", r"/api/me/avatar")
def r_avatar(req, m):
    try:
        data = AVATAR.read_bytes()
    except OSError:
        raise ApiError(_("Pas de photo"), 404) from None
    req.send_response(200)
    req.send_header("Content-Type", _avatar_type(data) or "application/octet-stream")
    req.send_header("Content-Length", str(len(data)))
    req.send_header("Cache-Control", "private, max-age=604800")
    req.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
    req.send_header("X-Content-Type-Options", "nosniff")
    req.end_headers()
    req.wfile.write(data)
    return Ellipsis


@route("PUT", r"/api/me/avatar")
def r_avatar_put(req, m):
    length = req.body_length()
    if length > AVATAR_MAX:
        raise ApiError(_("Image trop grosse (1 Mo max)"), 413)
    data = req.rfile.read(length) if length else b""
    if not _avatar_type(data):
        raise ApiError(_("Format d'image non pris en charge (png, jpg, webp)"))
    tmp = AVATAR.with_name(".photo-profil.tmp")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o600)
    os.replace(tmp, AVATAR)
    return {"avatar": _avatar_version()}


@route("DELETE", r"/api/me/avatar")
def r_avatar_delete(req, m):
    AVATAR.unlink(missing_ok=True)
    return {"avatar": 0}


@route("POST", r"/api/logout")
def r_logout(req, m):
    for part in (req.headers.get("Cookie") or "").split(";"):
        k, _sep, v = part.strip().partition("=")
        if k in (COOKIE, OLD_COOKIE):
            end_session(v)
    # Une session renouvelée dans cette même réponse redonnerait un cookie valable
    req.extra_headers = [h for h in req.extra_headers if h[0] != "Set-Cookie"]
    for name in (COOKIE, OLD_COOKIE):
        req.extra_headers.append(("Set-Cookie", f"{name}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"))
    return {"ok": True}


@route("POST", r"/api/logout-all")
def r_logout_all(req, m):
    """Déconnecte tous les appareils (cookies volés compris) ; celui-ci reste connecté."""
    revoke_sessions(req)
    log_activity(_("Tous les appareils ont été déconnectés (depuis {ip})", ip=req.client_ip()), "login")
    return {"ok": True}


def system_user():
    return os.environ.get("HOST_USER") or os.environ.get("USER") or ""


@route("GET", r"/api/metrics")
def r_metrics(req, m):
    return system.metrics(req.number("hours", 24))


# Double authentification (TOTP)
@route("GET", r"/api/2fa")
def r_2fa(req, m):
    return totp.status()


@route("POST", r"/api/2fa/setup")
def r_2fa_setup(req, m):
    confirm(req, req.json())  # sinon une session laissée ouverte suffirait à fermer la porte à son propriétaire
    return totp.setup()


@route("POST", r"/api/2fa/enable")
def r_2fa_enable(req, m):
    codes = totp.enable(req.json().get("code", ""))
    revoke_sessions(req)  # les sessions ouvertes sans le second facteur ne valent plus
    log_activity(_("Double authentification activée"), "login")
    return {"recovery": codes}


@route("POST", r"/api/2fa/recovery")
def r_2fa_recovery(req, m):
    d = req.json()
    handle = begin_attempt(req.client_ip())  # mêmes limites que la connexion : un code à six chiffres se devine
    if not handle:
        raise ApiError(_("Trop de tentatives, réessaie dans quelques minutes"), 429)
    codes = totp.regenerate_recovery(str(d.get("code") or ""))
    end_attempt(handle)
    log_login(_("Nouveaux codes de secours créés"))
    return {"recovery": codes}


@route("POST", r"/api/2fa/disable")
def r_2fa_disable(req, m):
    d = req.json()
    confirm(req, d)
    totp.disable()
    revoke_sessions(req)
    log_activity(_("Double authentification désactivée"), "login")
    return totp.status()


# Clés d'accès (WebAuthn)
@route("GET", r"/api/passkeys")
def r_passkeys(req, m):
    return {"keys": passkeys.public(), "site": passkeys.site(req.headers.get("Host"))}


@route("POST", r"/api/passkeys/options")
def r_passkey_options(req, m):
    confirm(req, req.json())  # une session laissée ouverte ne suffit pas pour ajouter un moyen de se connecter
    return passkeys.register_options(req.headers.get("Host"))


@route("POST", r"/api/passkeys")
def r_passkey_add(req, m):
    name = passkeys.register(req.headers.get("Host"), req.json(100_000))
    line = _("Clé d'accès ajoutée : {name}", name=name)
    log_activity(line, "login")
    log_login(line)
    return {"keys": passkeys.public()}


@route("DELETE", r"/api/passkeys/(?P<id>[A-Za-z0-9_-]{16,1400})")
def r_passkey_delete(req, m):
    confirm(req, req.json())
    passkeys.remove(m["id"])
    log_login(_("Clé d'accès supprimée"))
    return {"keys": passkeys.public()}


@route("GET", r"/api/personal")
def r_personal(req, m):
    return personal.get()


@route("PUT", r"/api/personal")
def r_personal_save(req, m):
    d = req.json()
    # D'un appareil : ni l'accueil ni la barre du web, et les archives une par une (sa liste peut être ancienne)
    return personal.save({k: d[k] for k in ("pins", "snippets", "archive", "unarchive") if k in d} if req.mobile else d)
