"""Ce qu'on peut taper après « / » dans une conversation : skills et commandes que l'agent trouvera, plus quelques-unes des siennes.

Seules les commandes dont le résultat se voit dans la conversation sont proposées (vérifié avec Claude 2 et Codex 0.171) :
/model, /status ou /diff ouvrent un écran qui n'existe que dans le terminal, et /clear change de conversation."""
import json
import re

from . import config, skills, skills_import
from .i18n import _

NAME_RE = re.compile(r"^[A-Za-z0-9][\w.-]{0,63}$")
HEAD = 16_000  # de quoi lire l'en-tête d'un skill, pas ses consignes
FOLDERS = {"claude": ((".claude/skills",), (".claude/skills",)),
           "codex": ((".agents/skills", ".codex/skills"), (".agents/skills", ".codex/skills")),
           "antigravity": ((".agents/skills", ".agent/skills"), (".gemini/config/skills", ".agents/skills", ".gemini/antigravity-cli/skills"))}


def _own(agent):
    """(nom, ce qu'elle fait, suite attendue, utile dès le premier message)"""
    compact = ("compact", _("Résume la conversation pour libérer du contexte"), "", False)
    init = _("Étudie le projet et écrit ses consignes dans {file}", file="CLAUDE.md" if agent == "claude" else "AGENTS.md")
    if agent == "claude":
        return [compact, ("context", _("Montre ce qui remplit le contexte"), "", False), ("init", init, "", True),
                ("code-review", _("Relit les changements en cours et cherche les bugs"), "", True),
                ("security-review", _("Cherche des failles dans les changements de la branche"), "", True)]
    if agent == "codex":
        return [compact, ("init", init, "", True)]
    # D'après sa documentation : https://antigravity.google/docs/cli/reference
    return [compact, ("plan", _("Étudie le projet et propose un plan avant d'agir"), _("[tâche]"), True),
            ("goal", _("Travaille sans pause jusqu'à ce que l'objectif soit atteint"), _("<objectif>"), True),
            ("grill-me", _("Te pose des questions une par une avant de commencer"), _("[tâche]"), True),
            ("browser", _("Confie une tâche au navigateur de l'agent"), _("<tâche>"), True),
            ("learn", _("Retient les corrections de la conversation"), "", False)]


def _entry(f, name, inside):
    """Un skill ou une commande lue sur le disque ; None si son auteur ne veut pas qu'on l'appelle."""
    try:
        if not NAME_RE.match(name.rpartition(":")[2]) or not f.is_file() or inside.resolve() not in f.resolve().parents:
            return None
        with f.open(encoding="utf-8", errors="replace") as fh:
            head, body = skills_import.header(fh.read(HEAD))
    except (OSError, ValueError):
        return None
    if str(head.get("user-invocable", "")).lower() == "false":
        return None
    line = next((x.strip(" #") for x in body.splitlines() if x.strip()), "")
    return {"name": name, "description": " ".join((head.get("description") or line).split())[:240], "hint": " ".join((head.get("argument-hint") or "").split())[:80]}


def _folder(top, inside, prefix="", md=False):
    try:
        found = sorted(top.glob("*.md") if md else top.iterdir())[:200] if top.is_dir() else []
    except OSError:
        return []
    return [x for f in found for x in [_entry(f if md else f / "SKILL.md", prefix + (f.stem if md else f.name), inside)] if x]


def _cut():
    try:
        return {k for k, v in (json.loads((config.HOME / ".claude/settings.json").read_text()).get("enabledPlugins") or {}).items() if v is False}
    except (OSError, ValueError, AttributeError):
        return set()


def _plugins(path):
    """Plugins de Claude installés pour la personne ou pour ce projet, et pas coupés : leurs skills s'appellent « plugin:skill »."""
    home, out = config.HOME / ".claude", []
    try:
        rows = json.loads((home / "plugins" / "installed_plugins.json").read_text())["plugins"]
        off = _cut()
        for key, places in rows.items():
            for x in places if key not in off else []:
                base = config.HOME / x["installPath"]
                if x.get("projectPath") in (None, str(path)) and home.resolve() in base.resolve().parents:
                    pre = key.partition("@")[0] + ":"
                    out += _folder(base / "skills", base, pre) + _folder(base / "commands", base, pre, True)
                    break
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return out


def listing(slug, branch=None, agent="claude", stage=""):
    """`stage` : « new » pour un premier message, « task » pour une tâche de fond, sans terminal."""
    from . import claude
    path = claude._where(slug, branch, agent)[1]
    here, home = FOLDERS[agent]
    rows = [x for rel in here for x in _folder(path / rel, path)] + [x for rel in home for x in _folder(config.HOME / rel, config.HOME)]
    if agent == "claude":
        rows += _folder(path / ".claude/commands", path, md=True) + _folder(config.HOME / ".claude/commands", config.HOME, md=True) + _plugins(path)
    # Rattachés au projet, mais copiés dans son dossier seulement à l'ouverture de l'agent
    for name in skills.attached(slug):
        s = skills.get(name)
        if not s["agents"] or agent in s["agents"]:
            rows.append({"name": name, "description": s["description"][:240], "hint": s["options"].get("argument-hint", "")})
    out, seen = [], set()
    for x in rows:
        if x["name"] not in seen:
            seen.add(x["name"])
            # Codex garde pour lui le nom de ses commandes : son skill du même nom s'appelle par « $ »
            out.append({**x, "text": f"{'$' if agent == 'codex' and x['name'] in skills.CODEX_OWN else '/'}{x['name']}", "own": False})
    out.sort(key=lambda x: x["name"].lower())
    own = [] if stage == "task" and agent == "codex" else [x for x in _own(agent) if x[0] not in seen and (x[3] or not stage)]
    return out + [{"name": n, "description": d, "hint": h, "text": f"/{n}", "own": True} for n, d, h, _first in own]
