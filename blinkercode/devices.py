"""Appareils mobiles : ajout par QR code, validation dans BlinkerCode, sessions signées, révocation.

Ce qui circule entre l'application et BlinkerCode passe par des intermédiaires (proxy, passerelle) qui voient le trafic.
Rien de ce qu'ils voient ne permet donc d'agir à la place de l'appareil :
- le secret du QR code ne circule jamais ; l'application prouve qu'elle le connaît (HMAC) ;
- l'appareil a sa propre clé ECDSA, non exportable, qui signe chaque ouverture de session ;
- chaque requête est signée avec une clé de session dérivée du secret, et ne peut servir qu'une fois."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

from . import config, p256
from .i18n import _
from .util import ApiError, log_login

PAIR_TTL = 300
SESSION_TTL = 3600
CHALLENGE_TTL = 60
SKEW = 300           # écart d'horloge toléré, et durée de mémoire des requêtes déjà vues (s)
MAX_DEVICES = 20
FAIL_MAX, FAIL_WINDOW = 20, 600
FILE = config.DATA_DIR / "devices.json"

_lock = threading.RLock()
_pairing = None      # {"secret": bytes, "exp"} : une seule période d'ajout à la fois, à usage unique
_sessions = {}       # sid -> {"device", "key", "exp", "seen": {nonce: t}}
_used = {}           # défis déjà utilisés -> expiration
_fails = {}          # ip -> [t]
_devices = None
_gone = {}           # appareils retirés : id -> preuve (HMAC avec leur ancienne clé), voir open_session


def _load():
    global _devices, _gone
    if _devices is None:
        try:
            d = json.loads(FILE.read_text())
            _devices, _gone = d["devices"], d.get("gone") or {}
        except (OSError, ValueError, KeyError, TypeError):
            _devices = []
    return _devices


def _save():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"devices": _devices, "gone": _gone}, f, indent=1, ensure_ascii=False)
    os.replace(tmp, FILE)


def _mac(key, *parts):
    return hmac.new(key, "\n".join(parts).encode(), hashlib.sha256)


def _get(device_id):
    return next((d for d in _load() if d["id"] == device_id), None)


def _remove(d):
    """Retire un appareil. Le téléphone efface sa liaison seulement si le refus vient bien d'ici : on garde de quoi le prouver."""
    _devices.remove(d)
    _gone[d["id"]] = _mac(bytes.fromhex(d["key"]), "gone").hexdigest()
    for k in list(_gone)[:-200]:
        del _gone[k]


def enabled():
    return config.get("mobile_enabled") is True


# --- Côté BlinkerCode (interface web) ------------------------------------------------

def public():
    with _lock:
        items = [{k: d.get(k) for k in ("id", "name", "model", "status", "created", "seen", "ip", "code")} for d in _load()]
        left = int(_pairing["exp"] - time.time()) if _pairing else 0
    for d in items:
        if d["status"] != "pending":
            d["code"] = None
    return {"enabled": enabled(), "url": config.get("mobile_url") or "", "preview": config.get("mobile_preview") is True, "files": config.get("mobile_files") is True, "devices": items, "pairing": max(0, left)}


def configure(on, url):
    url = str(url or "").strip().rstrip("/")
    if url and not re.match(r"^https?://[^\s/?#@]+$", url):
        raise ApiError(_("Adresse attendue sous la forme http(s)://…"))
    if on and not url:
        raise ApiError(_("Indique l'adresse de la passerelle mobile"))
    config.update(mobile_enabled=bool(on), mobile_url=url)
    if not on:
        with _lock:
            _sessions.clear()
            _stop_pairing()
        _poke()


def _stop_pairing():
    global _pairing
    _pairing = None


def start_pairing():
    """Ouvre l'ajout d'un appareil pendant 5 minutes. Renvoie le lien à afficher en QR code."""
    global _pairing
    if not enabled():
        raise ApiError(_("Active d'abord l'accès mobile"), 409)
    with _lock:
        if len(_load()) >= MAX_DEVICES:
            raise ApiError(_("Trop d'appareils : retires-en un d'abord"), 409)
        raw = secrets.token_bytes(20)
        _pairing = {"secret": raw, "exp": time.time() + PAIR_TTL}
    q = urllib.parse.urlencode({"url": config.get("mobile_url"), "s": base64.b32encode(raw).decode()})
    return {"link": f"blinkercode://pair?{q}", "expires": PAIR_TTL}


def cancel_pairing():
    with _lock:
        _stop_pairing()


def decide(device_id, ok):
    with _lock:
        d = _get(device_id)
        if not d or d["status"] != "pending":
            raise ApiError(_("Cette demande n'existe plus"), 404)
        if ok:
            d.update(status="active", approved=time.time())
        else:
            _remove(d)
        _save()
    log_login(_("Appareil mobile validé : {name}", name=d["name"]) if ok
              else _("Appareil mobile refusé : {name}", name=d["name"]))


def rename(device_id, name):
    name = _label(name)
    with _lock:
        d = _get(device_id)
        if not d or not name:
            raise ApiError(_("Appareil inconnu"), 404)
        d["name"] = name
        _save()


def revoke(device_id):
    with _lock:
        d = _get(device_id)
        if not d:
            raise ApiError(_("Appareil inconnu"), 404)
        _remove(d)
        for sid in [s for s, v in _sessions.items() if v["device"] == device_id]:
            del _sessions[sid]
        _save()
    log_login(_("Appareil mobile révoqué : {name}", name=d["name"]))
    _poke()


def saved():
    """Copie des appareils, pour la sauvegarde."""
    with _lock:
        return json.loads(json.dumps(_load()))


def restore(items):
    """Appareils d'une sauvegarde : ajoutés à ceux d'ici, sans toucher à un appareil déjà connu."""
    with _lock:
        for x in items if isinstance(items, list) else []:
            try:
                pub = str(x["pub"]).lower()
                p256.point(pub)
                if len(bytes.fromhex(x["key"])) != 32 or x["status"] != "active":
                    continue
                dev = {"id": hashlib.sha256(bytes.fromhex(pub)).hexdigest()[:16], "name": _label(x.get("name")) or "Android",
                       "model": _label(x.get("model")), "pub": pub, "key": x["key"], "status": "active", "code": None,
                       "created": float(x.get("created") or time.time()), "seen": None, "ip": ""}
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if not _get(dev["id"]) and len(_load()) < MAX_DEVICES:
                _devices.append(dev)
        _save()


def _poke():
    from . import events
    events.poke()  # réveille les flux ouverts, qui se ferment si leur appareil n'a plus le droit


# --- Côté application ------------------------------------------------------------

class Denied(ApiError):
    """Refus volontairement sans détail."""
    def __init__(self, status=401):
        super().__init__(_("Appareil non reconnu"), status)
        self.more = {}


def _label(v):
    return re.sub(r"[\x00-\x1f\x7f<>]", "", str(v or "")).strip()[:60]


def _blocked(ip):
    now = time.time()
    with _lock:
        for k in list(_fails):
            _fails[k] = [t for t in _fails[k] if now - t < FAIL_WINDOW]
            if not _fails[k]:
                del _fails[k]
        return len(_fails.get(ip, ())) >= FAIL_MAX


def _fail(ip, status=401):
    with _lock:
        _fails.setdefault(ip, []).append(time.time())
    return Denied(status)


def pair(data, ip):
    """Demande d'ajout : {pub, name, model, mac}. L'appareil reste « en attente » jusqu'à la validation dans BlinkerCode."""
    if _blocked(ip):
        raise Denied(429)
    pub, name, model, mac = (str(data.get(k) or "") for k in ("pub", "name", "model", "mac"))
    try:
        p256.point(pub)
    except ValueError:
        raise _fail(ip, 403) from None
    with _lock:
        if not _pairing or _pairing["exp"] < time.time():
            raise _fail(ip, 403)
        s = _pairing["secret"]
        if not hmac.compare_digest(_mac(s, "helmshell-pair", pub, name, model).hexdigest(), mac.lower()):
            raise _fail(ip, 403)
        _stop_pairing()  # usage unique
        pub = pub.lower()
        dev = {"id": hashlib.sha256(bytes.fromhex(pub)).hexdigest()[:16], "name": _label(name) or "Android",
               "model": _label(model), "pub": pub, "key": _mac(s, "helmshell-key", pub).hexdigest(), "status": "pending",
               "code": f"{int(_mac(s, 'helmshell-code', pub).hexdigest()[:12], 16) % 1_000_000:06d}",
               "created": time.time(), "seen": None, "ip": ip}
        _load()[:] = [d for d in _load() if d["id"] != dev["id"]]
        _devices.append(dev)
        _save()
    log_login(_("Appareil mobile à valider : {name} ({model}) depuis {ip}", name=dev["name"], model=dev["model"], ip=ip))
    from . import notify
    base = notify.public_url()
    notify.send(_("Nouvel appareil à valider"),
                _("{name} ({model}) demande l'accès. Valide-le seulement s'il affiche le code {code}.",
                  name=dev["name"], model=dev["model"], code=dev["code"]),
                click=f"{base}/#/parametres" if base else "", priority=4, tags=["iphone"])
    return {"id": dev["id"]}


def challenge():
    """Défi signé par BlinkerCode : rien à mémoriser tant qu'il n'a pas servi."""
    body = f"{int(time.time()) + CHALLENGE_TTL}.{secrets.token_hex(16)}"
    sig = _mac(config.secret(), "mobile-challenge", body).hexdigest()
    return {"nonce": f"{body}.{sig}", "time": int(time.time() * 1000)}


def _check_challenge(nonce):
    try:
        exp, rnd, sig = nonce.split(".")
        good = hmac.compare_digest(sig, _mac(config.secret(), "mobile-challenge", f"{exp}.{rnd}").hexdigest())
        return good and int(exp) > time.time()
    except (ValueError, TypeError):
        return False


def open_session(data, ip):
    """{id, nonce, sig} → session d'une heure, ou {"status": "pending"} tant que l'appareil n'est pas validé."""
    if _blocked(ip):
        raise Denied(429)
    did, nonce, sig = (str(data.get(k) or "") for k in ("id", "nonce", "sig"))
    with _lock:
        d = dict(_get(did) or {})
        proof = _gone.get(did)
    if not d or len(nonce) > 200 or not _check_challenge(nonce):
        e = _fail(ip)
        if not d and proof and len(nonce) <= 200 and _check_challenge(nonce):
            e.more = {"gone": proof}
        raise e
    try:
        raw = base64.b64decode(sig, validate=True)
    except ValueError:
        raise _fail(ip) from None
    if not p256.verify(d["pub"], f"helmshell-session\n{did}\n{nonce}".encode(), raw):
        raise _fail(ip)
    now = time.time()
    with _lock:
        _gone.pop(did, None)
        for k in [k for k, exp in _used.items() if exp < now]:
            del _used[k]
        cur = _get(did)
        if nonce in _used or not cur:
            raise _fail(ip)
        _used[nonce] = now + CHALLENGE_TTL + 5
        if cur["status"] != "active":
            return {"status": "pending"}
        for k in [k for k, v in _sessions.items() if v["exp"] < now]:
            del _sessions[k]
        mine = sorted((v["exp"], k) for k, v in _sessions.items() if v["device"] == did)
        for _exp, k in mine[:-4]:
            del _sessions[k]
        sid = secrets.token_hex(16)
        _sessions[sid] = {"device": did, "key": _mac(bytes.fromhex(cur["key"]), "session", nonce).digest(),
                          "exp": now + SESSION_TTL, "seen": {}}
        if not cur.get("seen") or cur.get("ip") != ip:
            log_login(_("Appareil mobile {name} connecté depuis {ip}", name=cur["name"], ip=ip))
        cur.update(seen=now, ip=ip)
        _save()
    return {"status": "active", "session": sid, "expires": SESSION_TTL}


def authenticate(headers, method, target, body):
    """Vérifie la signature d'une requête. Renvoie (session, appareil) ou lève Denied."""
    sid, ts, nonce, sig = (headers.get("X-Helm-" + k) or "" for k in ("Session", "Time", "Nonce", "Sig"))
    now = time.time()
    with _lock:
        s = _sessions.get(sid)
        if not s or s["exp"] < now or not enabled():
            raise Denied()
        want = _mac(s["key"], method, target, ts, nonce, hashlib.sha256(body).hexdigest()).hexdigest()
        if not hmac.compare_digest(want.encode(), sig.encode()):
            raise Denied()
        if not ts.isdigit() or abs(int(ts) / 1000 - now) > SKEW or not 8 <= len(nonce) <= 64 or nonce in s["seen"]:
            raise Denied()
        for k in [k for k, t in s["seen"].items() if now - t > 2 * SKEW]:
            del s["seen"][k]
        s["seen"][nonce] = now
        d = _get(s["device"])
        if not d or d["status"] != "active":
            raise Denied()
        return sid, dict(d)


def still_valid(sid):
    with _lock:
        s = _sessions.get(sid)
        d = _get(s["device"]) if s else None
        return bool(enabled() and s and s["exp"] > time.time() and d and d["status"] == "active")
