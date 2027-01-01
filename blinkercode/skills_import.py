"""Import de skills depuis un dépôt Git : on regarde d'abord ce qu'il contient, on importe ensuite ce qui a été choisi.

On colle l'adresse d'un dépôt, ou les commandes que donnent les auteurs (« claude plugin install x@y », « codex plugin
marketplace add a/b »…). Ces commandes ne sont jamais lancées : elles disent seulement quel dépôt lire. D'un plugin, seuls
les skills sont repris, pas ses hooks ni ses serveurs MCP.

Le dépôt n'est pas de confiance : cloné dans un dossier jetable, liens symboliques ignorés, tailles bornées, et seuls le nom,
la description, les consignes et les fichiers joints sont repris. Le reste de l'en-tête (`allowed-tools`, `hooks`…) est
laissé de côté : il donnerait à un skill venu d'ailleurs le droit de lancer des commandes sans accord."""
import json
import os
import re
import shlex
import tempfile
import urllib.parse
from pathlib import Path

from . import config, skills
from .i18n import _
from .util import ApiError, child_env, run

MAX_SKILLS = 200
MAX_REPOS = 6
# Catalogues que les agents connaissent d'avance : une commande peut les nommer sans dire où ils sont
MARKETS = {"claude-plugins-official": "anthropics/claude-plugins-official", "claude-code-plugins": "anthropics/claude-code",
           "anthropic-agent-skills": "anthropics/skills", "openai-curated": "openai/plugins"}
CATALOGS = (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json")
SKIP = {".git", "node_modules", "__pycache__", ".venv"}
SHORT_RE = re.compile(r"^[A-Za-z0-9][\w.-]*/[\w.-]+$")
SSH_RE = re.compile(r"^(?:ssh://)?[\w.-]+@[\w.-]+[:/][\w./~-]+$")
# …/tree/<branche>/<dossier> (GitHub, Gitea), …/-/tree/<branche>/<dossier> (GitLab), …/src/branch/<branche>/<dossier> (Forgejo)
TREE_RE = re.compile(r"^(https?://[^/]+/[^/]+/[^/]+?(?:/[^/]+?)*?)(?:/-)?/(?:tree|blob|src/branch)/([^/]+)(?:/(.*))?$")


def address(text):
    """(dépôt, branche, dossier) d'après ce qui a été collé : adresse du dépôt, page d'un dossier, ou « compte/dépôt »."""
    text = str(text or "").strip()
    if SHORT_RE.match(text):
        return f"https://github.com/{text}", "", ""
    if m := re.match(r"^([A-Za-z0-9][\w.-]*/[\w.-]+)@([\w./-]+)$", text):  # compte/dépôt@branche
        return f"https://github.com/{m[1]}", m[2], ""
    if SSH_RE.match(text):
        return text, "", ""
    u = urllib.parse.urlsplit(text)
    if u.scheme not in ("http", "https") or not u.hostname or re.search(r"[\s\x00-\x1f]", text):
        raise ApiError(_("Adresse d'un dépôt Git attendue, par exemple https://github.com/anthropics/skills"))
    if "@" in u.netloc:
        raise ApiError(_("Pas d'identifiant ni de jeton dans l'URL : lie plutôt le compte dans Paramètres › Git."))
    text = f"{u.scheme}://{u.netloc}{u.path}".rstrip("/")
    m = TREE_RE.match(text)
    if not m:
        return text, "", ""
    sub = urllib.parse.unquote(m[3] or "")
    if sub.endswith("SKILL.md"):
        sub = sub[:-len("SKILL.md")]
    return m[1], urllib.parse.unquote(m[2]), sub.strip("/")


def header(text):
    """(champs, consignes) d'un SKILL.md. Assez de YAML pour `name` et `description`, sans dépendance."""
    m = re.match(r"\A\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)(.*)\Z", text, re.S)
    if not m:
        return {}, text.strip()
    out, key, block = {}, "", ""
    for line in m[1].splitlines():
        top = re.match(r"^([A-Za-z][\w-]*):[ \t]*(.*)$", line)
        if top:
            key, val = top[1].lower(), top[2].strip()
            block = val[0] if re.fullmatch(r"[|>][+-]?\d?", val) else ""
            out[key] = "" if block else val
        elif key and line.strip() and line[0] in " \t":  # suite de la valeur, sur plusieurs lignes
            out[key] = (out[key] + ("\n" if block == "|" else " ") + line.strip()).strip()
    for k, v in out.items():
        if len(v) > 1 and v[0] == v[-1] == '"':
            out[k] = re.sub(r"\\(.)", lambda e: {"n": "\n", "t": " "}.get(e[1], e[1]), v[1:-1])
        elif len(v) > 1 and v[0] == v[-1] == "'":
            out[k] = v[1:-1].replace("''", "'")
    return out, m[2].strip()


def _same(url):
    return url.rstrip("/").removesuffix(".git").lower()


def commands(text):
    """Ce qui a été collé -> (adresses, [(plugin, catalogue)], catalogues ajoutés, agents nommés)."""
    urls, plugins, markets, who = [], [], [], []
    for line in re.split(r"[\r\n]+|&&|;", str(text or "")[:4000]):
        line = re.sub(r"^\s*(?:[$>❯#]\s+)?(?:sudo\s+)?", "", line).strip().strip("`")
        if not line:
            continue
        try:
            words = shlex.split(line)
        except ValueError:
            words = line.split()
        head, plain = words[0].lstrip("/").lower(), [w for w in words[1:] if not w.startswith("-")]
        if len(words) == 1:
            urls.append(words[0])
            continue
        if head in ("claude", "codex", "agy", "antigravity") and plain and plain[0] in ("plugin", "plugins"):
            who.append({"agy": "antigravity"}.get(head, head))
            plain = plain[1:]
        elif head in ("npx", "bunx", "pnpm") and plain and re.match(r"^skills(@.*)?$", next((w for w in plain if w != "dlx"), "")):
            plain = plain[plain.index("add"):][:2] if "add" in plain else []
        elif head not in ("plugin", "plugins"):  # « /plugin … » tapé dans Claude Code
            raise ApiError(_("Commande non reconnue : {line}\nColle l'adresse d'un dépôt, ou une commande « plugin install » ou « marketplace add »", line=line[:200]))
        if plain[:1] in (["marketplace"], ["market"]) and plain[1:2] == ["add"] and len(plain) > 2:
            ref = next((words[i + 1] for i, w in enumerate(words[:-1]) if w == "--ref"), "")
            markets.append(plain[2] + (f"@{ref}" if ref and SHORT_RE.match(plain[2]) else ""))
        elif plain[:1] in (["install"], ["add"], ["i"]) and len(plain) > 1:
            m = re.match(r"^([A-Za-z0-9][\w.-]*)(?:@([A-Za-z0-9][\w.-]*))?$", plain[1])
            plugins.append((m[1], m[2] or "")) if m else urls.append(plain[1])
        else:
            raise ApiError(_("Commande non reconnue : {line}\nColle l'adresse d'un dépôt, ou une commande « plugin install » ou « marketplace add »", line=line[:200]))
    return urls, plugins, markets, list(dict.fromkeys(who))


def _json(f):
    try:
        d = json.loads(f.read_text(encoding="utf-8", errors="replace")) if f.is_file() and not f.is_symlink() else None
    except ValueError:
        d = None
    return d if isinstance(d, dict) else {}


def _strings(v):
    return [x for x in ([v] if isinstance(v, str) else v if isinstance(v, list) else []) if isinstance(x, str)]


class Repos:
    """Dépôts clonés pour cette demande, chacun une seule fois."""

    def __init__(self, box):
        self.box, self.done = Path(box), {}

    def get(self, url, ref="", commit=""):
        key = (_same(url), commit or ref)
        if key not in self.done:
            if len(self.done) >= MAX_REPOS:
                raise ApiError(_("Trop de dépôts d'un coup"))
            to = self.box / str(len(self.done))
            self.done[key] = (to, _clone(url, ref, commit, to))
        return self.done[key]


def _clone(url, ref, commit, to):
    """Copie de travail sans historique, à cette version. Le serveur peut refuser un commit précis : la branche, alors."""
    from . import forges
    env = forges.git_env(url, dict(child_env(), GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1", GIT_ALLOW_PROTOCOL="http:https:ssh"))
    env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes -oConnectTimeout=10")
    if ref and not re.fullmatch(r"[A-Za-z0-9_][\w./+@-]*", ref):
        raise ApiError(_("Nom de branche invalide"))
    to.mkdir()
    run(["git", "init", "-q"], cwd=str(to), timeout=10, env=env)
    out = ""
    for what in ([commit] if re.fullmatch(r"[0-9a-f]{40}", commit or "") else []) + [ref or "HEAD"]:
        code, out = run(["git", "fetch", "--depth", "1", "--no-tags", "--quiet", "--", url, what], cwd=str(to), timeout=90, env=env)
        if code == 0:
            code, out = run(["git", "checkout", "--quiet", "FETCH_HEAD"], cwd=str(to), timeout=60, env=env)
        if code == 0:
            return run(["git", "rev-parse", "HEAD"], cwd=str(to), timeout=10)[1].strip()
    raise ApiError(_("Ce dépôt n'a pas pu être lu :\n{output}", output=out[-600:]), 502)


def _plugin(repos, name, market, added):
    """Où sont les skills de ce plugin : (url, branche, commit, copie, dossiers) d'après le catalogue qui le propose."""
    places = [MARKETS[market]] if market in MARKETS else added
    if not places:
        raise ApiError(_("Le catalogue « {market} » n'est pas connu ici : colle aussi la ligne « marketplace add » que donne l'auteur", market=market or "?"))
    for place in places:
        url, ref, _sub = address(place)
        base, commit = repos.get(url, ref)
        for f in CATALOGS:
            cat = _json(base / f)
            entry = next((x for x in cat.get("plugins") or [] if isinstance(x, dict) and x.get("name") == name), None)
            if not entry or market and market not in MARKETS and cat.get("name") != market:
                continue
            src = entry.get("source")
            if isinstance(src, dict) and src.get("source") == "local":
                src = src.get("path")
            if isinstance(src, str):  # rangé dans le dépôt du catalogue
                root = str((cat.get("metadata") or {}).get("pluginRoot") or "") if not src.startswith("./") else ""
                return url, ref, commit, base, _plugin_dirs(base, f"{root}/{src}", entry)
            src = src if isinstance(src, dict) else {}
            where = f"https://github.com/{src.get('repo')}" if src.get("source") == "github" else src.get("url") if src.get("source") in ("url", "git-subdir") else ""
            if not where:
                raise ApiError(_("Le plugin « {name} » ne vient pas d'un dépôt Git : il ne peut pas être importé ici", name=name))
            url, ref = address(where)[0], str(src.get("ref") or "")
            base, commit = repos.get(url, ref, str(src.get("sha") or ""))
            return url, ref, commit, base, _plugin_dirs(base, str(src.get("path") or ""), entry)
    raise ApiError(_("Le plugin « {name} » n'est pas dans ce catalogue", name=name), 404)


def _below(base, sub):
    """Dossier `sub` du dépôt, ou une erreur s'il en sort ou n'existe pas."""
    top = (base / str(sub).strip("/")).resolve()
    if top != base.resolve() and base.resolve() not in top.parents or not top.is_dir():
        raise ApiError(_("Ce dossier n'existe pas dans le dépôt"), 404)
    return top


def _plugin_dirs(base, sub, entry):
    """Dossiers de skills d'un plugin : skills/* et ceux que nomment son manifeste ou le catalogue."""
    root = _below(base, sub)
    listed = _strings(entry.get("skills"))  # le catalogue dit lesquels : ceux-là seulement, le dossier peut servir à plusieurs plugins
    named = listed or ["skills", *_strings(_json(root / ".claude-plugin/plugin.json").get("skills")), *_strings(_json(root / ".codex-plugin/plugin.json").get("skills"))]
    out = [root] if (root / "SKILL.md").is_file() and not listed else []
    for x in dict.fromkeys(named):
        try:
            d = _below(base, (root / x).relative_to(base).as_posix())
        except (ApiError, ValueError):
            continue
        out += [d] if (d / "SKILL.md").is_file() else sorted(k for k in d.iterdir() if (k / "SKILL.md").is_file() and not k.is_symlink())
    return list(dict.fromkeys(out))[:MAX_SKILLS]


def _files(top):
    """Fichiers joints d'un skill : [(chemin, contenu, exécutable)], sans SKILL.md. Trop gros : erreur."""
    out, total = [], 0
    for d, dirs, names in os.walk(top):
        dirs[:] = sorted(x for x in dirs if x not in SKIP and not (Path(d) / x).is_symlink())
        for n in sorted(names):
            f = Path(d) / n
            rel = f.relative_to(top).as_posix()
            if f.is_symlink() or not f.is_file() or not skills._clean_rel(rel):
                continue
            total += f.stat().st_size
            if len(out) >= skills.MAX_FILES or total > skills.MAX_SIZE:
                raise ApiError(_("Fichiers joints trop nombreux ou trop lourds ({n} fichiers et {size} Mo au plus)", n=skills.MAX_FILES, size=skills.MAX_SIZE // 1_000_000))
            out.append((rel, f, bool(f.stat().st_mode & 0o100)))
    return out


def _found(base, sub):
    """Skills du dépôt : un dossier avec un SKILL.md, sous `sub`."""
    top = _below(base, sub)
    out = []
    for d, dirs, names in os.walk(top):
        dirs[:] = sorted(x for x in dirs if x not in SKIP and not (Path(d) / x).is_symlink())
        if "SKILL.md" in names and not (Path(d) / "SKILL.md").is_symlink():
            out.append(Path(d))
            dirs[:] = []  # le reste du dossier appartient à ce skill
            if len(out) >= MAX_SKILLS:
                break
    return out


def _read(base, d, repo):
    from . import projects
    head, body = header((d / "SKILL.md").read_text(encoding="utf-8", errors="replace")[:skills.MAX_BODY * 2])
    rel = d.relative_to(base.resolve()).as_posix()
    raw = head.get("name") or (repo.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") if rel == "." else d.name)
    name = raw if skills.NAME_RE.match(raw) else projects.slugify(raw)[:64].strip("-") if raw.strip() else ""
    out = {"path": rel, "name": name, "description": " ".join(head.get("description", "").split())[:skills.MAX_DESC], "body": body,
           "options": {k: "true" if k == skills.OPTIONS[0] else " ".join(head[k].split())[:200] for k in skills.OPTIONS if head.get(k) and (k != skills.OPTIONS[0] or head[k].lower() == "true")},
           "dropped": sorted(k for k in head if k in ("allowed-tools", "disallowed-tools", "tools", "hooks")), "files": [], "error": ""}
    try:
        out["_files"] = _files(d)
        out["files"] = [x[0] for x in out["_files"]]
        if not name or not skills.NAME_RE.match(name) or not out["description"] or not body:
            raise ApiError(_("Nom, description ou consignes manquants"))
        if len(body) > skills.MAX_BODY:
            raise ApiError(_("Skill trop long"))
    except ApiError as e:
        out["error"] = str(e)
    return out


def run_import(d):
    """`text` : ce que contiennent ces dépôts. `picks` : importe ces skills, à la version exacte qui a été montrée."""
    tmp = config.DATA_DIR / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp, prefix="skills-") as box:
        return _import(Repos(box), d) if "picks" in d else _look(Repos(box), d)


def _known(rows):
    """Dit de chaque skill s'il est déjà là : importé d'ici (`same`, peut-être renommé depuis) ou un autre (`other`)."""
    mine = skills.listing()
    have, from_ = {s["name"] for s in mine}, {(_same(str(s["source"].get("url"))), s["source"].get("path")): s["name"] for s in mine if s["source"]}
    for r in rows:
        r["here"] = from_.get((_same(r["url"]), r["path"]), "")
        r["known"] = "same" if r["here"] else "other" if r["name"] in have else ""
    return rows


def _look(repos, d):
    src = d.get("source")
    if isinstance(src, dict):  # mise à jour d'un skill déjà importé
        url, branch, _sub = address(src.get("url"))
        targets, plugins, who = [(url, branch or str(src.get("branch") or ""), str(src.get("path") or ""))], [], []
    else:
        urls, plugins, markets, who = commands(d.get("text"))
        # Un catalogue ajouté sans dire quel plugin installer : tout ce qu'il contient
        targets = [address(x) for x in (urls if plugins else urls + markets)]
    if not targets and not plugins:
        raise ApiError(_("Adresse d'un dépôt Git attendue, par exemple https://github.com/anthropics/skills"))
    found = [(url, ref, commit, base, _found(base, sub)) for url, ref, sub in targets for base, commit in [repos.get(url, ref)]]
    for name, market in plugins:
        found.append(_plugin(repos, name, market, markets))
    rows, seen = [], set()
    for url, ref, commit, base, dirs in found:
        for x in dirs:
            r = _read(base, x, url)
            # Même skill rangé deux fois, ou même plugin demandé pour deux IA
            if (r["name"], r["body"]) in seen or (_same(url), r["path"]) in seen:
                continue
            seen |= {(r["name"], r["body"]), (_same(url), r["path"])}
            rows.append({**{k: v for k, v in r.items() if k != "_files"}, "url": url, "branch": ref, "commit": commit})
    if not rows:
        raise ApiError(_("Aucun skill dans ce dépôt : il faut un dossier avec un fichier SKILL.md"), 404)
    return {"skills": _known(rows[:MAX_SKILLS]), "plugin": bool(plugins), "agents": who}


def _import(repos, d):
    rows = []
    for p in d["picks"][:MAX_SKILLS] if isinstance(d["picks"], list) else []:
        if not isinstance(p, dict):
            continue
        url, ref, commit = address(p.get("url"))[0], str(p.get("branch") or ""), str(p.get("commit") or "")
        base, got = repos.get(url, ref, commit)
        if got != commit:
            raise ApiError(_("Le dépôt vient de changer : relis ce qu'il contient avant d'importer"), 409)
        top = _below(base, p.get("path") or "")
        if not (top / "SKILL.md").is_file() or (top / "SKILL.md").is_symlink():
            raise ApiError(_("Ce dossier n'existe pas dans le dépôt"), 404)
        rows.append({**_read(base, top, url), "url": url, "branch": ref, "commit": commit})
    _known(rows)
    if not rows or any(r["error"] or r["known"] == "other" for r in rows) or len({r["name"] for r in rows}) < len(rows):
        raise ApiError(_("Ces skills ne peuvent pas être importés : relis la liste"), 409)
    try:
        for r in rows:
            # Déjà importé d'ici : mis à jour, en gardant ses projets et ses IA
            opts = {} if r["known"] else {k: d[k] for k in ("all", "projects", "agents") if k in d}
            skills.save({**opts, "name": r["here"] or r["name"], "description": r["description"], "body": r["body"]}, r["here"] or None,
                        files=[(rel, f.read_bytes(), x) for rel, f, x in r["_files"]], options=r["options"],
                        source={k: r[k] for k in ("url", "branch", "path", "commit")}, spread=False)
    finally:
        skills.sync_all()
    return {"imported": [r["here"] or r["name"] for r in rows]}
