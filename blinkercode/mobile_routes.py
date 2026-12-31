"""Routes ouvertes à l'application mobile. Lu par la passerelle (filtre grossier) et par BlinkerCode (qui décide).
Aucun import : la passerelle tourne isolée, sans accès à la configuration."""
import re

MAX_BODY = 1_000_000   # JSON ou morceau de fichier (900 Ko)
_S = r"/api/projects/[A-Za-z0-9][A-Za-z0-9._-]*"
PUBLIC = {("POST", "/m/pair"), ("POST", "/m/challenge"), ("POST", "/m/session")}  # avant toute session
_API = [
    ("GET", r"/api/(?:projects|agents|events|alerts|delegations|search|app)"),
    # Pseudo et photo seulement : mot de passe, double authentification et appareils restent fermés
    ("(?:GET|PUT)", r"/api/me(?:/avatar)?"),
    ("DELETE", r"/api/me/avatar"),
    ("POST", r"/api/projects"),  # ce qu'un téléphone peut y demander est limité par projects.from_phone
    ("GET", r"/api/claude/history"),
    ("GET", r"/api/app/(?:apk|windows|windows/exe|linux/(?:deb|rpm)(?:/file)?)"),
    ("GET", _S + r"/git(?:/diff)?"),
    ("POST", _S + r"/git/(?:commit|suggest)"),
    # Déploiements : suivre, relancer, redémarrer. Ni variables, ni domaines, ni arrêt ou suppression depuis un téléphone
    ("GET", r"/api/deploy/(?:apps|deployments)"),
    ("GET", r"/api/deploy/apps/[\w-]+/(?:deployments|logs)"),
    ("POST", r"/api/deploy/deploy"),
    ("POST", r"/api/deploy/apps/[\w-]+/restart"),
    ("GET", r"/api/agents/[a-z]+/usage"),
    ("GET", r"/api/usage/history"),  # jetons par jour, projet et modèle : des nombres, aucun contenu
    ("GET", r"/api/tasks/[0-9]{10}-[a-z0-9]{6}"),
    # Une commande planifiée ne se crée ni ne se modifie d'ici (schedules.py) : le terminal reste fermé au téléphone
    ("(?:GET|POST)", r"/api/(?:skills|schedules)"),
    ("(?:PUT|DELETE)", r"/api/skills/[a-z0-9-]{1,64}"),
    ("POST", r"/api/skills/import"),
    ("(?:PATCH|DELETE)", r"/api/schedules/[0-9a-f]{12}"),
    ("POST", r"/api/schedules/[0-9a-f]{12}/run"),
    ("GET", _S + r"/agents/history/[\w-]+"),
    ("GET", _S + r"/icon"),
    ("GET", _S + r"/chat"),
    ("GET", _S + r"/chat/files?"),
    ("GET", _S + r"/chat/commands"),
    ("POST", _S + r"/chat/(?:answer|form|send|model|title)"),
    ("GET", _S + r"/claude/repo"),
    ("POST", _S + r"/claude/repo/(?:open|send|resume|kill)"),
    ("POST", _S + r"/attachments"),
    ("(?:GET|PUT|DELETE)", r"/api/attachments/[0-9a-f]{16}"),
    ("POST", _S + r"/delegations"),
    # Partagé avec le web : épingles et messages enregistrés ; le résumé du jour et ses réglages
    ("(?:GET|PUT)", r"/api/personal"),
    ("(?:GET|PUT)", r"/api/digest"),
    ("POST", _S + r"/chat/handover"),
    ("GET", _S + r"/points"),
    ("(?:GET|POST)", _S + r"/points/\d{13}"),
    ("GET", r"/api/versus"),
    ("POST", _S + r"/versus"),
    ("(?:GET|DELETE)", r"/api/versus/[0-9a-f]{10}"),
    ("GET", r"/api/versus/[0-9a-f]{10}/diff"),
    ("POST", r"/api/versus/[0-9a-f]{10}/keep"),
    # Fichiers d'un projet, en lecture : selon le droit de l'appareil (web/files.py)
    ("GET", _S + r"/(?:tree|file)"),
    # Aperçu du site : selon le droit de l'appareil (web/files.py)
    ("(?:GET|POST)", _S + r"/site"),
    ("GET", _S + r"/site/page"),
    ("(?:POST|DELETE)", _S + r"/site/server"),
    ("POST", r"/api/delegations/[0-9a-f]{16}/(?:approve|refuse|stop)"),
]
_RX = [(re.compile(m), re.compile(p)) for m, p in _API]


def api_path(path):
    """« /m/api/… » → « /api/… », ou None."""
    return path[2:] if path.startswith("/m/api/") else None


def allowed(method, path):
    if (method, path) in PUBLIC or (method, path) == ("DELETE", "/m/device"):
        return True
    api = api_path(path)
    return bool(api) and any(m.fullmatch(method) and p.fullmatch(api) for m, p in _RX)
