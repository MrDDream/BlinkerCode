"""Commande « blinkercode », à lancer sur le serveur : relier un PC, changer le mot de passe, ouvrir ou fermer le web.

Elle parle au serveur qui tourne (ctl.py). Arrêté, elle écrit seulement ce qui peut l'être sans lui."""
import getpass
import http.client
import json
import os
import socket
import sys
import time
from pathlib import Path

from . import config
from .i18n import _
from .util import ApiError

RIGHTS = ("files", "preview", "edit", "deploy", "terminal", "settings")


def names():
    return {"files": _("lire les fichiers"), "preview": _("aperçu des sites"), "edit": _("modifier les projets"), "deploy": _("déploiements complets"),
            "terminal": _("terminal"), "settings": _("réglages du serveur")}


class Stopped(Exception):
    """BlinkerCode ne tourne pas."""


class _Unix(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(60)
        self.sock.connect(str(config.DATA_DIR / "ctl.sock"))


def call(name, **data):
    c = _Unix("blinkercode")
    try:
        c.connect()
    except OSError:
        raise Stopped from None
    try:
        c.request("POST", "/" + name, json.dumps(data), {"Content-Type": "application/json"})
        r = c.getresponse()
        out = json.loads(r.read())
    except (OSError, ValueError, http.client.HTTPException):
        raise ApiError(_("BlinkerCode n'a pas répondu")) from None
    finally:
        c.close()
    if r.status != 200:
        raise ApiError(out.get("error") or str(r.status))
    return out


def clean(text):
    """Texte venu d'ailleurs (nom d'un PC) : rien qui puisse agir sur le terminal."""
    return "".join(c for c in str(text or "") if c.isprintable())


def yes(question, default=False):
    if not sys.stdin.isatty():
        return False
    try:
        a = input(f"{question} {_('[O/n]') if default else _('[o/N]')} ").strip().lower()
    except EOFError:
        return False
    return a[:1] in ("o", "y") if a else default


def status(args):
    s = call("status")
    if "--json" in args:
        print(json.dumps(s))
        return 0
    print(f"BlinkerCode {s['version']}")
    print("  " + (_("Interface web : ouverte") if s["web"] else _("Interface web : fermée")))
    if s["running"]:
        print("  " + _("Administration depuis un PC : ouverte, port {port}", port=s["port"]))
    elif s["enabled"]:
        print("  " + _("Administration depuis un PC : ne démarre pas ({error})", error=s["error"]))
    else:
        print("  " + _("Administration depuis un PC : fermée"))
    print("  " + _("PC qui peuvent régler le serveur : {n}", n=s["admins"]))
    print("  " + _("Double authentification : {state}", state=_("oui") if s["totp"] else _("non")))
    return 0


def pair(args):
    s = call("status")
    if not s["running"]:
        if not s["enabled"] and not yes(_("L'administration depuis un PC est fermée. L'ouvrir, pour ton réseau local et ton VPN seulement ?"), True):
            return 1
        s = call("desk", on=True)
    rights = list(RIGHTS)
    if (s["web"] or s["admins"]) and not yes(_("Donner tous les droits à ce PC (terminal, réglages, mot de passe) ?")):
        rights = [r for r in RIGHTS if yes("  " + _("{right} ?", right=names()[r].capitalize()), r in ("files", "preview", "edit"))]
    p = call("pair", rights=rights)
    print("\n" + _("Dans BlinkerCode, sur ton PC, colle ce lien. Il marche une seule fois, pendant 5 minutes. Ne l'envoie à personne :") + "\n")
    print(p["link"] + "\n")
    if p["addresses"] == [f"https://127.0.0.1:{s['port']}"]:
        # Connexion SSH en cours : l'adresse et le port qui ont servi à venir ici
        came = (os.environ.get("SSH_CONNECTION") or "").split()
        host, port = (came[2], came[3]) if len(came) == 4 else (_("adresse-du-serveur"), "22")
        print(_("Ce serveur n'est joignable que par SSH. Dans l'application, l'adresse SSH à indiquer est celle-ci :"))
        print(f"  {getpass.getuser()}@" + (f"[{host}]" if ":" in host else host) + ("" if port == "22" else f":{port}") + "\n")
    print(_("J'attends ton PC…"), flush=True)
    try:
        while True:
            w = call("waiting")
            if w["device"]:
                break
            if not w["left"]:
                print(_("Le lien a expiré. Relance : blinkercode pair"))
                return 1
            time.sleep(1)
    except KeyboardInterrupt:
        call("pair-stop")
        print("\n" + _("Annulé."))
        return 130
    d = w["device"]
    print("\n" + _("{name} ({model}) demande l'accès depuis {ip}.", name=clean(d["name"]), model=clean(d["model"]), ip=clean(d["ip"])))
    print(_("Code : {code}", code=f"{d['code'][:3]} {d['code'][3:]}"))
    ok = yes(_("Le PC affiche-t-il exactement ce code ?"))
    call("decide", id=d["id"], ok=ok)
    print(_("C'est fait : ce PC est relié.") if ok else _("Refusé."))
    return 0 if ok else 1


def devices(args):
    items = call("devices")["devices"]
    if args and args[0] == "remove":
        d = next((x for x in items if len(args) > 1 and x["id"].startswith(args[1])), None)
        if not d or len(args[1]) < 4:
            print(_("Aucun appareil avec cet identifiant"), file=sys.stderr)
            return 1
        call("revoke", id=d["id"])
        print(_("{name} n'a plus accès au serveur.", name=clean(d["name"])))
        return 0
    if args:
        return usage(2)
    for title, kind in ((_("Ordinateurs"), "pc"), (_("Téléphones"), "phone")):
        mine = [d for d in items if d["kind"] == kind]
        if mine:
            print(title)
        for d in mine:
            rights = ", ".join(names()[r] for r in d["rights"]) or _("aucun droit en plus")
            print(f"  {d['id'][:8]}  {clean(d['name'])}  · {_('à valider') if d['status'] == 'pending' else rights}")
    if not items:
        print(_("Aucun appareil relié."))
    return 0


def _new_password():
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\n")
    while True:
        a = getpass.getpass(_("Nouveau mot de passe de BlinkerCode (8 caractères minimum) : "))
        if len(a) < 8:
            print(_("8 caractères minimum"))
        elif a != getpass.getpass(_("Encore une fois : ")):
            print(_("Les deux saisies sont différentes"))
        else:
            return a


def password(args):
    new = _new_password()
    try:
        call("password", password=new)
    except Stopped:
        import os
        if len(new) < 8:
            raise ApiError(_("8 caractères minimum")) from None
        if os.environ.get("BLINKERCODE_PASSWORD"):
            raise ApiError(_("Le mot de passe est fixé par BLINKERCODE_PASSWORD")) from None
        config.set_password(new)
    print(_("Mot de passe changé. Les navigateurs connectés sont déconnectés."))
    return 0


def two_factor(args):
    if args != ["off"]:
        return usage(2)
    try:
        call("2fa-off")
    except Stopped:
        from . import totp
        totp.disable()
    print(_("Double authentification désactivée."))
    return 0


def web(args):
    if args not in (["on"], ["off"]):
        return usage(2)
    on = args == ["on"]
    try:
        s = call("web", on=on)
        lone = not on and not s["admins"]
    except Stopped:
        config.update(web_enabled=on)
        lone = False
        print(_("BlinkerCode est arrêté : ce sera fait à son démarrage."))
    print(_("Interface web ouverte.") if on else _("Interface web fermée."))
    if lone:
        print(_("Aucun PC ne peut encore régler ce serveur : relie-en un avec « blinkercode pair »."))
    return 0


def desk(args):
    if not args or args[0] not in ("on", "off") or len(args) > 1:
        return usage(2)
    s = call("desk", on=args[0] == "on")
    print(_("Administration depuis un PC ouverte, port {port}.", port=s["port"]) if s["enabled"] else _("Administration depuis un PC fermée."))
    return 0


def uninstall(args):
    """Fait par install.sh, qui sait tout ce qu'il a posé : il l'explique, demande deux fois, puis l'enlève."""
    script = Path(__file__).resolve().parent.parent / "install.sh"
    if args not in ([], ["--dry-run"]):
        return usage(2)
    if os.path.exists("/.dockerenv") or not script.is_file():
        print(_("À lancer sur le serveur lui-même, pas dans le conteneur : voir « Désinstaller » dans le README."), file=sys.stderr)
        return 1
    sys.stdout.flush()
    os.execvp("bash", ["bash", str(script), "--uninstall", "--lang", "fr" if config.get("language") == "fr" else "en", *args])


def usage(code=0):
    print(_("""Utilisation : blinkercode <commande>

  status               état du serveur
  pair                 relier un PC (application BlinkerCode pour Windows ou Linux)
  devices              appareils reliés
  devices remove ID    retirer un appareil
  password             changer le mot de passe de BlinkerCode
  2fa off              désactiver la double authentification
  web on|off           ouvrir ou fermer l'interface web
  desk on|off          ouvrir ou fermer l'administration depuis un PC
  uninstall            désinstaller BlinkerCode (dit ce qui part et ce qui reste, puis demande deux fois)"""), file=sys.stderr if code else sys.stdout)
    return code


COMMANDS = {"status": status, "pair": pair, "devices": devices, "password": password, "2fa": two_factor, "web": web, "desk": desk, "uninstall": uninstall}


def main(argv):
    if not argv or argv[0] in ("help", "-h", "--help"):
        return usage()
    if argv[0] not in COMMANDS:
        return usage(2)
    if argv[0] != "uninstall" and not config.CONFIG_FILE.exists():
        print("BlinkerCode : aucune installation trouvée pour ce compte / no installation found for this account", file=sys.stderr)
        return 1
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stopped:
        print(_("BlinkerCode ne tourne pas. Lance-le, puis recommence."), file=sys.stderr)
    except ApiError as e:
        print(str(e), file=sys.stderr)
    except KeyboardInterrupt:
        print()
        return 130
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
