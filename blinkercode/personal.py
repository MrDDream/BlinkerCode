"""Préférences de l'interface web : conversations épinglées ou archivées, messages enregistrés, blocs de l'accueil, barre latérale."""
import re

from . import config
from .i18n import _
from .util import ApiError

BLOCKS = ("agents", "digest", "todo", "tasks", "pins", "recent")
WIDE = ("agents", "recent")  # toute la largeur, par défaut
# Menus de la barre latérale, puis ses sections (« s-… »)
SIDE = ("home", "projets", "skills", "planifiees", "agents", "deploiements", "serveur", "terminal", "s-agents", "s-pins", "s-quota")
OFF = {"home": ("pins",), "side": ("agents",)}  # masqués par défaut
MAX_PINS, MAX_ARCHIVED, MAX_SNIPPETS, MAX_TEXT = 30, 500, 60, 8000


def _pin(x):
    p = {k: " ".join(str(x.get(k) or "").split())[:200] for k in ("slug", "agent", "id", "title")}
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", p["slug"]) or not re.fullmatch(r"[a-z]{1,20}", p["agent"]) or not re.fullmatch(r"[\w-]{1,100}", p["id"]):
        raise ApiError(_("Conversation introuvable"))
    return p


def _clean(data):
    out = {}
    if "pins" in data:
        pins = {(p["agent"], p["id"]): p for p in map(_pin, data["pins"])}
        if len(pins) > MAX_PINS:
            raise ApiError(_("Trop de conversations épinglées ({n} au plus)", n=MAX_PINS))
        out["pins"] = list(pins.values())
    if "archived" in data:  # les plus anciennes ressortent des archives, rien n'est supprimé
        out["archived"] = list({(p["agent"], p["id"]): p for p in map(_pin, data["archived"])}.values())[-MAX_ARCHIVED:]
    if "snippets" in data:
        texts = list(dict.fromkeys(str(s).strip() for s in data["snippets"] if str(s).strip()))
        if len(texts) > MAX_SNIPPETS or any(len(s) > MAX_TEXT for s in texts):
            raise ApiError(_("Trop de messages enregistrés, ou message trop long"))
        out["snippets"] = texts
    if "home" in data:
        out["home"] = list({b["id"]: {"id": b["id"], "on": bool(b.get("on")), "wide": bool(b.get("wide", b["id"] in WIDE))} for b in data["home"] if b.get("id") in BLOCKS}.values())
    if "side" in data:
        out["side"] = list({b["id"]: {"id": b["id"], "on": bool(b.get("on"))} for b in data["side"] if b.get("id") in SIDE}.values())
    return out


def get():
    try:
        d = _clean(config.get("personal") or {})
    except (ApiError, TypeError, AttributeError, KeyError):  # fichier modifié à la main
        d = {}
    home, side = d.get("home") or [], d.get("side") or []
    known, seen = {b["id"] for b in home}, {b["id"] for b in side}
    named = {k: [dict(p, title=config.title_of(p["agent"], p["id"]) or p["title"]) for p in d.get(k) or []] for k in ("pins", "archived")}
    return {**named,
            "snippets": d.get("snippets") or [], "home": home + [{"id": i, "on": i not in OFF["home"], "wide": i in WIDE} for i in BLOCKS if i not in known],
            "side": side + [{"id": i, "on": i not in OFF["side"]} for i in SIDE if i not in seen]}


def _one(data):
    """Un seul ajout ou retrait, appliqué à la liste du serveur : une page restée ouverte ne remet pas son ancienne liste."""
    now = config.get("personal") or {}
    pins, texts, kept = list(now.get("pins") or []), list(now.get("snippets") or []), list(now.get("archived") or [])
    if "pin" in data:
        x = _pin(data["pin"])
        pins = [p for p in pins if (p["agent"], p["id"]) != (x["agent"], x["id"])] + [x]
    if "unpin" in data:
        pins = [p for p in pins if (p["agent"], p["id"]) != (data["unpin"].get("agent"), data["unpin"].get("id"))]
    if "archive" in data:  # une conversation, ou plusieurs à la fois (celles qu'un téléphone gardait pour lui)
        new = [_pin(x) for x in (data["archive"] if isinstance(data["archive"], list) else [data["archive"]])]
        seen = {(x["agent"], x["id"]) for x in new}
        kept = [p for p in kept if (p["agent"], p["id"]) not in seen] + new
    if "unarchive" in data:
        kept = [p for p in kept if (p["agent"], p["id"]) != (data["unarchive"].get("agent"), data["unarchive"].get("id"))]
    if "snippet" in data:
        texts.append(str(data["snippet"]))
    if "forget" in data:
        texts = [s for s in texts if s != str(data["forget"])]
    return {**({"pins": pins} if {"pin", "unpin"} & set(data) else {}), **({"archived": kept} if {"archive", "unarchive"} & set(data) else {}), **({"snippets": texts} if {"snippet", "forget"} & set(data) else {})}


def save(data):
    try:
        with config.locked():
            new = _clean({**data, **_one(data)})
            config.update(personal={**(config.get("personal") or {}), **new})
    except (TypeError, AttributeError, KeyError):
        raise ApiError(_("JSON invalide")) from None
    return get()
