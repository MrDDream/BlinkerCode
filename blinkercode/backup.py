"""Sauvegarde de BlinkerCode : réglages, appareils, skills, tâches planifiées, icônes, dans un seul fichier chiffré.

Elle contient des jetons (Coolify, Git, notifications) : elle n'existe donc que chiffrée par une phrase de passe.
La bibliothèque standard n'a pas d'AES ; on y construit un chiffrement authentifié avec ses primitives :
scrypt (phrase → clés), HMAC-SHA256 en mode compteur (flux), puis HMAC-SHA256 sur l'ensemble, vérifié avant tout.

Ce qui sert à se connecter n'y est pas : chaque serveur garde son mot de passe, sa 2FA, ses clés d'accès, son OIDC et
son accès réseau. Une restauration complète ce qui existe, sans rien supprimer."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import struct
import time
import zlib

from . import __version__, config, deployer, devices, projects, schedules, skills
from .i18n import _
from .util import ApiError, log_activity

MAGIC = b"BLINKERCODE-SAUVEGARDE-1\n"
OLD_MAGIC = b"HELMSHELL-SAUVEGARDE-1\n"  # sauvegardes faites avant le changement de nom
MAX = 60 * 1024 * 1024
MIN_PHRASE = 10
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}
PARTS = ("settings", "skills", "schedules", "images", "devices")
# Jamais sauvegardé : la connexion à ce serveur, et ce qui n'a de sens que sur cette machine
LOCAL = {"password_hash", "secret", "session_epoch", "ended_sessions", "access", "mobile_gateway", "passkeys", "passkey_user", "update_check", "backup_auto", "web_enabled", "desk_enabled", "desk_port", "desk_hosts"}
LOCAL_PREFIX = ("totp_", "oidc_")
WITH_DEVICES = ("mobile_enabled", "mobile_url")
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}")


def _keys(phrase, salt):
    k = hashlib.scrypt(phrase.encode(), salt=salt, dklen=64, **SCRYPT)
    return k[:32], k[32:]


def _stream(key, data):
    out = bytearray()
    mac = hmac.new(key, digestmod=hashlib.sha256)
    for i in range(0, (len(data) + 31) // 32):
        m = mac.copy()
        m.update(struct.pack(">Q", i))
        out += m.digest()
    n = len(data)
    return (int.from_bytes(data, "big") ^ int.from_bytes(out[:n], "big")).to_bytes(n, "big")


def seal(obj, phrase):
    salt = secrets.token_bytes(16)  # neuf à chaque fois : les clés ne resservent jamais
    enc, mac = _keys(phrase, salt)
    body = MAGIC + salt + _stream(enc, zlib.compress(json.dumps(obj, ensure_ascii=False).encode(), 6))
    return body + hmac.new(mac, body, hashlib.sha256).digest()


def unseal(blob, phrase):
    magic = OLD_MAGIC if blob.startswith(OLD_MAGIC) else MAGIC
    head = len(magic) + 16
    if not blob.startswith(magic) or len(blob) < head + 33:
        raise ApiError(_("Ce fichier n'est pas une sauvegarde de BlinkerCode"))
    enc, mac = _keys(phrase, blob[len(magic):head])
    if not hmac.compare_digest(hmac.new(mac, blob[:-32], hashlib.sha256).digest(), blob[-32:]):
        raise ApiError(_("Phrase de passe incorrecte, ou fichier abîmé"), 403)
    try:
        z = zlib.decompressobj()
        raw = z.decompress(_stream(enc, blob[head:-32]), 4 * MAX)
        d = json.loads(raw)
    except (ValueError, zlib.error):
        d = None
    if not isinstance(d, dict) or not isinstance(d.get("parts"), dict):
        raise ApiError(_("Ce fichier n'est pas une sauvegarde de BlinkerCode"))
    return d


def _local(key):
    return key in LOCAL or key.startswith(LOCAL_PREFIX)


def _read(path):
    try:
        return path.read_bytes()
    except OSError:
        return b""


def _avatar():
    return config.DATA_DIR / "photo-profil"


def collect():
    conf = json.loads(json.dumps(config.load()))
    images = {}
    folder = projects.icons_dir()
    for f in sorted(folder.iterdir()) if folder.is_dir() else []:
        if f.is_file() and not f.name.startswith(".") and f.suffix[1:] in projects.ICON_EXT:
            images[f.name] = base64.b64encode(_read(f)).decode()
    for meta in conf["projects"].values():
        meta.pop("claude_trusted", None)  # la confiance dans un dépôt se redonne sur chaque serveur
    return {"version": __version__, "created": int(time.time()), "parts": {
        "settings": {k: v for k, v in conf.items() if k in config.DEFAULTS and not _local(k) and k not in WITH_DEVICES},
        "skills": skills._load(),
        "schedules": schedules._load(),
        "images": {"icons": images, "avatar": base64.b64encode(_read(_avatar())).decode()},
        "devices": {"list": [d for d in devices.saved() if d.get("status") == "active"], **{k: conf[k] for k in WITH_DEVICES}},
    }}


def create(phrase):
    if not isinstance(phrase, str) or len(phrase) < MIN_PHRASE:
        raise ApiError(_("Phrase de passe trop courte ({n} caractères minimum)", n=MIN_PHRASE))
    blob = seal(collect(), phrase)
    log_activity(_("Sauvegarde de BlinkerCode téléchargée"), "login")
    return blob


def _dict(v):
    return v if isinstance(v, dict) else {}


def _items(part):
    return {str(k): v for k, v in _dict(part).items() if isinstance(v, dict)}


def summary(d):
    p = d["parts"]
    s = _dict(p.get("settings"))
    counts = {"settings": len(_dict(s.get("projects"))), "skills": len(_items(p.get("skills"))), "schedules": len(_items(p.get("schedules"))),
              "images": len(_dict(_dict(p.get("images")).get("icons"))), "devices": len(_dict(p.get("devices")).get("list") or [])}
    return {"version": str(d.get("version", ""))[:20], "created": d.get("created") if isinstance(d.get("created"), int) else 0,
            "counts": counts, "parts": [x for x in PARTS if counts[x] or x == "settings" and s or x == "images" and _dict(p.get(x)).get("avatar")]}


def _keep_copy():
    """Copie de l'état d'avant, au même endroit et aussi protégée : une seule, la dernière."""
    dst = config.DATA_DIR / "avant-restauration"
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(mode=0o700, parents=True)
    for name in ("config.json", "devices.json", "skills.json", "planifications.json", "photo-profil"):
        f = config.DATA_DIR / name
        if f.is_file():
            shutil.copy2(f, dst / name)
    if projects.icons_dir().is_dir():
        shutil.copytree(projects.icons_dir(), dst / "icones")


def _settings(src):
    out, skipped = {}, []
    now = config.load()
    for k, default in config.DEFAULTS.items():
        if k not in src or _local(k) or k in WITH_DEVICES:
            continue
        v = src[k]
        if default is None:
            ok = v is None or isinstance(v, str)
        else:
            ok = type(v) is type(default)
        if ok and k in ("claude_bin", "codex_bin", "antigravity_bin") and v:
            ok = os.path.isfile(v) and os.access(v, os.X_OK)
        if ok and k == "projects_root" and v:
            ok = os.path.isdir(v) and os.access(v, os.W_OK)
        if not ok:
            skipped.append(k)
            continue
        if k == "projects":
            v = {s: {**_dict(now["projects"].get(s)), **{a: b for a, b in m.items() if a != "claude_trusted"}}
                 for s, m in _items(v).items() if SLUG_RE.fullmatch(s)}
        if k in ("projects", "titles"):
            v = {**now[k], **v}
        if k == "forges":
            v = [x for x in v if isinstance(x, dict)]
            ids = {x.get("id") for x in v}
            v += [x for x in now["forges"] if x.get("id") not in ids]
        out[k] = v
    return out, skipped


def _images(part):
    folder = projects.icons_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for name, b64 in _dict(part.get("icons")).items():
        slug, _dot, ext = str(name).rpartition(".")
        try:
            data = base64.b64decode(b64, validate=True)
            ext = projects._check_icon(data, ext)
        except (ValueError, TypeError, ApiError):
            continue
        if SLUG_RE.fullmatch(slug):
            projects.remove_icon(slug)
            (folder / f"{slug}.{ext}").write_bytes(data)
    from .web.account import _avatar_type  # ici : le module des routes importe celui-ci
    try:
        photo = base64.b64decode(part.get("avatar") or "", validate=True)
    except (ValueError, TypeError):
        photo = b""
    if photo and _avatar_type(photo):
        _avatar().write_bytes(photo)
        os.chmod(_avatar(), 0o600)


def restore(d, wanted):
    parts = [x for x in PARTS if x in (wanted if isinstance(wanted, list) else []) and _dict(d["parts"].get(x))]
    if not parts:
        raise ApiError(_("Choisis au moins une chose à restaurer"))
    _keep_copy()
    skipped, p, paused = [], d["parts"], 0
    if "settings" in parts:
        vals, skipped = _settings(p["settings"])
        config.update(**vals)
        deployer.invalidate()
    if "skills" in parts:
        skills.restore(_items(p["skills"]))
    if "schedules" in parts:
        paused = schedules.restore(_items(p["schedules"]))
    if "images" in parts:
        _images(p["images"])
    if "devices" in parts:
        devices.restore(p["devices"].get("list"))
        config.update(**{k: p["devices"][k] for k in WITH_DEVICES if type(p["devices"].get(k)) is type(config.DEFAULTS[k])})
    log_activity(_("Sauvegarde de BlinkerCode restaurée"), "login")
    return {"restored": parts, "skipped": skipped, "paused": paused}
