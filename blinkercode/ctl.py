"""Ce que la commande « blinkercode » demande au serveur qui tourne, par un socket Unix.

Aucun mot de passe ici : le socket est dans le dossier des réglages, fermé aux autres comptes. Qui peut l'ouvrir peut déjà
lire et changer ces réglages. C'est aussi la sortie de secours : mot de passe oublié, PC perdu, interface web fermée."""
import os

from . import __version__, config, desk, devices, totp
from .i18n import _
from .util import ApiError, log_login

SOCKET = config.DATA_DIR / "ctl.sock"


def status(d):
    return {**desk.info(), "version": __version__, "projects": config.get("projects_root"), "language": config.get("language") or "en",
            "mobile": devices.enabled(), "password_env": bool(os.environ.get("BLINKERCODE_PASSWORD")), "totp": totp.enabled()}


def password(d):
    new = d.get("password")
    if os.environ.get("BLINKERCODE_PASSWORD"):
        raise ApiError(_("Le mot de passe est fixé par BLINKERCODE_PASSWORD"))
    if not isinstance(new, str) or len(new) < 8:
        raise ApiError(_("8 caractères minimum"))
    config.set_password(new)
    log_login(_("Mot de passe changé depuis le serveur"))


def totp_off(d):
    totp.disable()
    log_login(_("Double authentification désactivée depuis le serveur"))


def waiting(d):
    """PC qui attend la réponse, et temps restant pour coller le lien."""
    p = devices.public()
    return {"device": next((x for x in p["devices"] if x["status"] == "pending" and x["desk"]), None),
            "left": p["pairing"] if p["pairing_desk"] else 0}


def decide(d):
    devices.decide(str(d.get("id")), d.get("ok") is True)


COMMANDS = {
    "status": status,
    "password": password,
    "2fa-off": totp_off,
    "desk": lambda d: desk.configure(d.get("on") is True, d.get("port"), d.get("hosts")),
    "web": lambda d: desk.set_web(d.get("on") is True, force=True),
    "pair": lambda d: desk.pair(d.get("rights") or devices.RIGHTS),
    "pair-stop": lambda d: devices.cancel_pairing(),
    "waiting": waiting,
    "decide": decide,
    "devices": lambda d: devices.public(),
    "revoke": lambda d: devices.revoke(str(d.get("id"))),
    "rights": lambda d: devices.set_rights(str(d.get("id")), d.get("rights")),
}


def call(name, data):
    if name not in COMMANDS:
        raise ApiError(_("Commande inconnue"), 404)
    return COMMANDS[name](data)
