"""Conversation d'une session ouverte : messages, état et choix proposés à l'écran, pour l'application Android.

Le terminal reste la source : l'agent tourne dans tmux, on lit ses messages dans ses propres fichiers et la
question en cours sur son écran. Répondre revient à déplacer la sélection du menu puis valider, en vérifiant
à chaque étape que l'écran montre toujours la même question."""
import contextlib
import hashlib
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from . import attachments, claude, config, forms, points, projects, prompts
from .i18n import _
from .util import ApiError

SCREEN_LINES = 700
TALL = 600  # hauteur donnée au terminal, au plus, pour lire une longue question
# Cadre d'une question. Une commande à approuver peut contenir des traits ou un faux menu : seul compte un trait collé au
# bord gauche, où l'agent n'écrit jamais le texte d'une commande. Le cadre d'un plan de Claude est en retrait : il se
# reconnaît à la ligne d'aide sous les choix, où rien ne vient de l'agent.
EDGE_RE = re.compile(r"^[╭┌]?[─━═▔▁]{4,}[╮┐]?$")
INSET_RE = re.compile(r"^ +─{20,}$")
PLAN_HELP_RE = re.compile(r"^ +ctrl\+g to edit in ")
DASHED_RE = re.compile(r"^ ?[╌╍┄┅┈┉]{4,}$")  # pointillés autour de la commande
GUTTER_RE = re.compile(r"^ │ ")  # marge de Claude devant chaque ligne d'une commande
RULE_RE = re.compile(r"^\s*[╌╍┄┅┈┉─━]{20,}$")  # filet sur toute la largeur : dit où le texte passe à la ligne
MESSAGES = 200  # derniers messages envoyés au téléphone
# Ligne choisie d'un menu : « ❯ 1. Yes », « › 1. Yes, proceed (y) », « > Yes, I trust this folder »
CURSOR_RE = re.compile(r"^(\s*[│┃]?\s*)([❯›>])(\s+)(\S.*)$")
NUMBER_RE = re.compile(r"^(\d{1,2})[.)]\s+(\S.*)$")
START_RE = re.compile(r"(?:Yes, I trust|Trust and continue|Update now)\b")
HIDDEN_RE = re.compile(r"^⋯ \(\d+ lines? hidden\)$")  # Antigravity raccourcit une longue commande
MORE_RE = re.compile(r"^\s*↑ (\d+) more lines?\s*$")  # Claude fait défiler une question plus haute que le terminal
TICK_RE = re.compile(r"^\[.\] ")
FRAME = " \t│┃"
# Codex : ses messages commencent tout à gauche, alors que le texte d'une question est toujours en retrait. Une commande
# à approuver ne peut donc pas imiter cette marque pour cacher son début.
HISTORY_RE = re.compile(r"^([•›]) \S")


def _clean(line):
    return line.strip(FRAME).strip()


def _label(text):
    """Libellé d'un choix ; sa description est parfois alignée en colonne."""
    return re.sub(r"\s{3,}", " — ", text)  # jamais coupé : la fin d'une commande compte autant que le début


def _separator(line):
    return bool(EDGE_RE.match(line.rstrip()))


def parse_menu(screen):
    """Menu affiché en bas de l'écran : {"question", "options": [libellé], "selected", "id"} ou None.
    Seule la sélection la plus basse compte : au-dessus, un menu peut être une imitation dans la commande à approuver."""
    lines = (screen or "").rstrip().splitlines()[-SCREEN_LINES:]
    for i in range(len(lines) - 1, -1, -1):
        m = CURSOR_RE.match(lines[i])
        if m:
            return _numbered(lines, i) if NUMBER_RE.match(m.group(4)) else _plain(lines, i, m)
    return None


def _menu(lines, first, options, selected, numbered):
    # Question : tout le bloc au-dessus du premier choix, jusqu'au cadre, sans lignes vides ni pointillés.
    # Sans cadre visible, le début a pu sortir de l'écran : « … » le signale (on ne valide pas à l'aveugle). Seules les
    # questions du démarrage (confiance au dossier, mise à jour), posées sous l'invite du shell, s'en passent.
    above, whole, plan = [], False, any(PLAN_HELP_RE.match(ln) for ln in lines[first:][-4:])
    for ln in reversed(lines[:first]):
        if _separator(ln) or plan and above == [prompts.PLAN_ASK] and INSET_RE.match(ln.rstrip()):
            whole = True
            break
        past = HISTORY_RE.match(ln)
        if past:
            whole = True
            if past.group(1) == "•":  # l'action pour laquelle il demande
                above.append(_clean(ln))
            break
        text = ln[3:].rstrip() if GUTTER_RE.match(ln) else _clean(ln)
        if text and not DASHED_RE.match(ln.rstrip()):
            above.append(text)
    if any(HIDDEN_RE.match(x) for x in above) or not whole and (first > 30 or not any(START_RE.match(o) for o in options)):
        above.append("…")
    question = "\n".join(reversed(above))
    raw = question + "\0" + "\0".join(options)
    return {"question": question, "options": options, "selected": selected, "numbered": numbered,
            "id": hashlib.sha256(raw.encode()).hexdigest()[:16]}


def _numbered(lines, cur):
    """Choix numérotés à la suite (1, 2, 3…) ; les lignes de description entre deux choix sont ignorées."""
    found, col = [], CURSOR_RE.match(lines[cur]).start(4)
    for i, ln in enumerate(lines):
        c = CURSOR_RE.match(ln)
        m = NUMBER_RE.match(_clean(c.group(4) if c else ln))
        # Aligné sur le choix sélectionné : une ligne numérotée ailleurs est du texte
        if m and abs((c.start(4) if c else len(ln) - len(ln.lstrip(FRAME))) - col) <= len(m.group(1)) - 1:
            found.append((i, int(m.group(1)), m.group(2).strip()))
    at = next((k for k, f in enumerate(found) if f[0] == cur), None)
    if at is None:
        return None
    start = end = at
    while start > 0 and found[start][1] > 1 and found[start - 1][1] == found[start][1] - 1:
        start -= 1
    while end + 1 < len(found) and found[end + 1][1] == found[end][1] + 1:
        end += 1
    block = found[start:end + 1]
    if block[0][1] != 1 or len(block) < 2:
        return None
    if sum(bool(CURSOR_RE.match(lines[f[0]])) for f in block) != 1:  # citation « > 1. … », pas un menu
        return None
    ends = [f[0] for f in block[1:]] + [len(lines)]
    return _menu(lines, block[0][0], [_label(_whole(lines, f[0], end, f[2])) for f, end in zip(block, ends)], at - start, True)


def _whole(lines, at, end, text):
    """Choix trop long pour le terminal, avec sa suite : « ne plus demander pour ls dans… » doit dire où. Une ligne n'est
    une suite que si son premier mot ne tenait plus au bout de la précédente ; sinon c'est une description."""
    width = max((len(ln.rstrip(FRAME)) for ln in lines if RULE_RE.match(ln.rstrip(FRAME))), default=0)
    before = lines[at].rstrip(FRAME)
    for ln in lines[at + 1:end]:
        more = _clean(ln)
        if not width or not more or more.startswith("shift+tab to ") or len(before) + 1 + len(more.split()[0]) <= width:
            break
        text, before = f"{text} {more}", ln.rstrip(FRAME)
    return text


def _plain(lines, cur, m):
    """Choix sans numéro, alignés sur celui qui est sélectionné (« > Yes » / « No, exit »)."""
    col = m.start(4)

    def same(ln):
        return len(ln) > col and not ln[:col].strip(FRAME) and ln[col] not in FRAME and not _separator(ln)
    start = end = cur
    while start > 0 and same(lines[start - 1]):
        start -= 1
    while end + 1 < len(lines) and same(lines[end + 1]):
        end += 1
    # L'aide des touches (« ↑/↓ Navigate · enter Confirm ») est alignée sur les choix : ce n'en est pas un
    while end > cur and re.search(r"[↑↓]|\benter\b.*\bconfirm\b|\besc\b", lines[end], re.I):
        end -= 1
    options = [_label(_clean(CURSOR_RE.match(ln).group(4) if n == cur else ln))
               for n, ln in enumerate(lines[start:end + 1], start)]
    if not 2 <= len(options) <= 12:
        return None
    return _menu(lines, start, options, cur - start, False)


def _screen(name):
    return claude.screen_of(name) or ""


def _cut(menu):
    """Vrai si le début de la question est hors de l'écran."""
    return bool(menu and menu["question"].startswith("…"))


def _tall(menu):
    """Vrai si agrandir le terminal peut montrer ce début : pas quand l'agent raccourcit lui-même la commande."""
    return _cut(menu) and not any(HIDDEN_RE.match(x) for x in menu["question"].splitlines())


@contextlib.contextmanager
def _opened(name, screen):
    """Terminal assez haut pour montrer toute la question, le temps de la lire ou d'y répondre.
    Donne une liste, à remplir si la réponse est partie : sinon, attendre que la question soit redessinée comme avant."""
    before, gone = parse_menu(screen)["id"], []
    more = next((int(m[1]) for ln in reversed(screen.splitlines()[-6:]) if (m := MORE_RE.match(ln))), 150)
    with forms._tall(name, min(TALL, len(screen.splitlines()) + more + 6)):
        end = time.time() + 2.5
        while time.time() < end:
            menu = parse_menu(_screen(name))
            if menu and not _cut(menu):
                break
            time.sleep(0.05)
        try:
            yield gone
        except ApiError as e:
            error = e
        else:
            error = None
    end = time.time() + 2
    while not gone and time.time() < end and (parse_menu(_screen(name)) or {}).get("id") != before:
        time.sleep(0.05)
    if error:
        raise error


_long = {}  # session -> (question visible, question entière ou None, essais, heure)


def whole(name, menu):
    """La question entière quand son début est hors de l'écran, sinon `menu` tel quel. Lue une fois : elle sert à l'affichage,
    et _answer la relit avant de valider."""
    if not _tall(menu):
        return menu
    lock = claude.typing(name)
    if not lock.acquire(timeout=6):
        return menu
    try:
        screen = _screen(name)
        now = parse_menu(screen)  # une autre demande a pu la lire ou y répondre entre-temps
        if not _tall(now):
            return now or menu
        was, full, tries, at = _long.get(name) or (None, None, 0, 0)
        if was != now["id"]:
            full, tries = None, 0
        if not full and tries < 3 and time.time() - at > (2 if tries else 0):
            with _opened(name, screen):
                full = parse_menu(_screen(name))
            # Même fin que ce qui était visible : pas une autre question arrivée pendant la lecture
            seen = now["question"].split("\n")[1:]
            if _cut(full) or not full or full["options"] != now["options"] or full["question"].split("\n")[-len(seen):] != seen:
                full = None
            _long[name] = (now["id"], full, tries + 1, time.time())
        return full or now
    finally:
        lock.release()


# Bas du terminal de Claude : le mode en cours, même changé au clavier (Maj+Tab) ou par l'accord donné à un plan
CLAUDE_MODES = (("plan mode on", "plan"), ("accept edits on", "acceptEdits"), ("auto mode on", "auto"), ("don't ask on", "dontAsk"),
                ("bypass permissions on", ""), ("manual mode on", "default"), ("? for shortcuts", "default"))


def live_mode(name, agent, screen):
    """Mode de permission de la session, ou « » s'il ne fait pas partie de ceux proposés ici."""
    from . import agents
    if agent == "claude":
        foot = "\n".join([x for x in screen.splitlines() if x.strip()][-4:]).lower().replace("’", "'")
        for text, mode in CLAUDE_MODES:
            if text in foot:
                return mode
    return claude._session_env(name, "BLINKERCODE_MODE") or agents.get(agent).default_mode()


def _live_file(slug, branch, agent, st):
    """(identifiant, fichier) de la conversation affichée dans la session, ou ("", None). Agent fermé : celle qu'il
    vient de quitter, que l'on peut encore lire et reprendre."""
    path = claude._where(slug, branch, agent)[1]
    since = (st.get("created") or 0) - 5
    if not st.get("alive") and (agent == "claude" or not st.get("exists")):
        return _ended_file(path, agent, claude.last_of(st["name"]) if st.get("name") else "")
    sid, f = _found_file(path, agent, st, since)
    if agent != "claude":  # Claude : retenue par repo_state, à chaque lecture de sa fiche
        claude.keep_last(st["name"], sid)
    return sid, f


def _ended_file(path, agent, sid):
    """La conversation `sid`, une fois l'agent fermé ; rien si aucun message n'y a été écrit."""
    if agent == "claude":
        f = projects.transcript_file(path, sid)
    elif agent == "codex":
        from . import codex
        f = codex.find(path, sid)
    else:
        from . import antigravity
        f = antigravity._transcript_file(sid) if antigravity.find(path, sid) else None
    return (sid, f) if f else ("", None)


def _found_file(path, agent, st, since):
    if agent == "claude":
        info = claude._bridge(st["name"], claude._pane(st["name"], "#{pane_id}"), st.get("created") or 0) or {}
        sid = str(info.get("sessionId") or "")
        return sid, projects.transcript_file(path, sid)
    if agent == "codex":
        from . import codex
        for f in codex._session_files():
            if f.stat().st_mtime < since:
                break
            meta = codex._meta(f)
            if meta and meta[3] != "exec" and codex._same_dir(meta[1], path):
                return meta[0], f
        return "", None
    from . import antigravity
    sid = str((antigravity._card(path, since) or {}).get("id") or "")
    if not sid:  # ligne d'état absente : la conversation de ce dossier la plus récente depuis l'ouverture
        last = next(iter(antigravity.history(path, 1)), None)
        sid = last["id"] if last and (last["mtime"] or 0) >= since else ""
    return sid, antigravity._transcript_file(sid) if antigravity.SID_RE.match(sid) else None


def own_title(slug, branch, agent, st):
    """Titre donné par la personne à la conversation ouverte, ou « ». Rien n'est cherché si aucune n'est renommée."""
    if not any(k.startswith(agent + ":") for k in list(config.load()["titles"])):
        return ""
    try:
        return config.title_of(agent, _live_file(slug, branch, agent, st)[0])
    except (ApiError, OSError):
        return ""


def rename(slug, title, sid="", branch=None, agent="claude"):
    """Renomme une conversation passée (`sid`) ou celle qui est ouverte. Le fichier de l'agent n'est pas modifié."""
    projects.project_dir(slug)
    title = " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(title or "")).split())[:120]
    if not sid:
        sid = _live_file(slug, branch, agent, claude.repo_state(slug, branch, agent))[0]
        if not sid:
            raise ApiError(_("Écris d'abord un message : la conversation n'existe pas encore"))
    if not re.fullmatch(r"[\w-]{8,64}", str(sid)):
        raise ApiError(_("Conversation introuvable"), 404)
    config.set_title(agent, sid, title)
    return {"id": sid, "title": title}


def _messages(slug, branch, agent, sid, limit=MESSAGES):
    path = claude._where(slug, branch, agent)[1]
    if agent == "claude":
        return projects.transcript(slug, sid, limit, path)
    if agent == "codex":
        from . import codex
        return codex.transcript(path, sid, limit)
    from . import antigravity
    return antigravity.transcript(path, sid, limit)


# Claude Code entoure ainsi un message collé : à l'affichage, seul le message compte
PASTED_RE = re.compile(r'\A\s*<pasted_content id="([^"]*)">\n?(.*?)\n?</pasted_content(?: id="\1")?>\s*\Z', re.S)


def with_files(messages):
    """Fichiers joints présentés à part : l'application montre des vignettes, pas des chemins."""
    out = []
    for m in messages:
        if m.get("role") == "user":
            text, files = attachments.split(PASTED_RE.sub(r"\2", m.get("text") or ""))
            files = (m.get("files") or []) + files  # images incluses dans le message, puis fichiers joints ici
            m = dict(m, text=text, files=files) if files else dict(m, text=text)
        out.append(m)
    return out


_sent, _sent_lock = {}, threading.Lock()  # clés des derniers messages reçus


def send_once(key, *args):
    """send(), une seule fois par clé : un téléphone renvoie son message quand la réponse s'est perdue en route."""
    key = str(key or "")[:80]
    if not key:
        return send(*args)
    with _sent_lock:
        if key in _sent:
            return {"ok": True}
        _sent[key] = True
        while len(_sent) > 500:
            _sent.pop(next(iter(_sent)))
    try:
        return send(*args)
    except BaseException:
        with _sent_lock:
            _sent.pop(key, None)
        raise


def send(slug, text, files=None, branch=None, agent="claude"):
    """Message avec fichiers joints."""
    text = str(text or "").strip()
    extra = attachments.block(slug, files, branch)
    if not text and not extra:
        raise ApiError(_("Message vide"))
    points.before(slug, branch, text, agent)
    return claude.repo_send(slug, "\n\n".join(x for x in (text, extra) if x), None, branch, agent)


def state(slug, branch=None, agent="claude", known=""):
    """État et messages de la session. `known` : signature déjà reçue ; si rien n'a bougé, `messages` vaut None
    (l'application interroge souvent, on ne relit pas toute la conversation pour rien)."""
    projects.project_dir(slug)
    st = claude.repo_state(slug, branch, agent)
    out = {"slug": slug, "branch": branch, "agent": agent,
           "name": config.project_meta(slug).get("name") or slug, "exists": st["exists"], "alive": st["alive"],
           "status": (st.get("under") or st.get("status", "")) if st["alive"] else "", "context": st.get("context"),
           "url": st["url"], "rc": st["rc"], "menu": None, "form": None, "screen": "", "id": "", "title": "", "own_title": "",
           "messages": [], "total": 0, "sig": "", "doing": None, "now": time.time(),
           "mode": "", "model": claude._session_env(st["name"], "BLINKERCODE_MODEL") if st["alive"] else "",
           "model_name": (st.get("context") or {}).get("model") or "",
           "effort": (st.get("context") or {}).get("effort") or ""}  # effort réel, quand l'agent l'annonce
    if not st["alive"]:
        return _ended(out, slug, branch, agent, st, known)
    screen = _screen(st["name"])
    out["mode"] = live_mode(st["name"], agent, screen)
    if out["status"] != "busy":
        # Au repos, un menu peut être ouvert (/model, /config) : retenu seulement s'il est numéroté. Sans état
        # connu, l'agent démarre : c'est sa question de confiance, sans numéros chez Claude et Antigravity.
        menu = parse_menu(screen)
        if menu and agent == "claude" and TICK_RE.match(menu["options"][0]):
            menu, out["status"] = None, "waiting"  # formulaire à cocher : un bouton par case n'y répondrait pas (voir _form)
        if menu and (out["status"] != "idle" or menu["numbered"]):
            menu = whole(st["name"], menu)
            out["menu"], out["status"] = prompts.shown(agent, menu, _live_file(slug, branch, agent, st)[0], screen), "waiting"
        if out["status"] == "waiting":
            out["screen"] = claude.preview(slug, lines=24, name=st["name"])
    sid, f = _live_file(slug, branch, agent, st)
    out["id"] = sid
    out["own_title"] = config.title_of(agent, sid)
    out["form"] = _form(agent, sid, f, screen, out["status"], st["name"])
    try:
        info = f.stat() if f else None
    except OSError:
        info = None
    if not info:
        return out
    out["sig"] = f"{sid}:{info.st_mtime_ns}:{info.st_size}"
    key = (slug, branch, agent)
    seen = _doing.get(key)
    if known == out["sig"] and seen and seen[0] == known:
        out.update(messages=None, doing=seen[1])
        return out
    try:
        t = _messages(slug, branch, agent, sid)
    except ApiError:  # fichier pas encore exploitable (session qui démarre)
        out["sig"] = ""
        return out
    out.update(title=out["own_title"] or t.get("title") or "", messages=with_files(t["messages"]), total=t["total"])
    out["doing"] = doing(t["messages"], st.get("since") or 0)
    _doing[key] = (out["sig"], out["doing"])
    return out


def _ended(out, slug, branch, agent, st, known):
    """L'agent est fermé : sa dernière conversation, à lire et à reprendre (`id` vide s'il n'y en a pas)."""
    try:
        sid, f = _live_file(slug, branch, agent, st)
        if not f:
            return out
        info = f.stat()
        sig = f"fin:{sid}:{info.st_mtime_ns}:{info.st_size}"
        out["own_title"] = config.title_of(agent, sid)
        if known == sig:
            return dict(out, id=sid, sig=sig, messages=None)
        t = _messages(slug, branch, agent, sid)
    except (ApiError, OSError):
        return out
    return dict(out, id=sid, sig=sig, title=out["own_title"] or t.get("title") or "", messages=with_files(t["messages"]), total=t["total"])


def _epoch(when):
    if isinstance(when, (int, float)):
        return float(when)
    try:
        return datetime.fromisoformat(str(when).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


_doing = {}  # conversation -> (signature, dernière étape) : redonnée tant que rien n'a bougé


def doing(messages, since=0):
    """Ce que fait l'agent d'après sa dernière étape : action en cours, ou réflexion depuis la précédente."""
    if not messages:
        return None
    last = messages[-1]
    out = {"kind": "think", "since": _epoch(last.get("when"))}
    if last["role"] == "tool" and not last.get("done"):
        out.update({k: last[k] for k in ("kind", "desc", "text", "detail") if last.get(k)})
    start = next((m for m in reversed(messages) if m["role"] == "user"), None)
    out["turn"] = _epoch(start.get("when")) if start else since  # début du tour trop loin : depuis qu'il travaille
    return out


# --- Fichiers de la conversation : joints par l'utilisateur, ou écrits par l'agent ---

def _all_messages(slug, branch, agent, sid=""):
    from . import agents
    if sid:  # conversation passée
        if not agents.get(agent).find(slug, sid):
            raise ApiError(_("Conversation introuvable pour ce projet"), 404)
    else:
        sid, f = _live_file(slug, branch, agent, claude.repo_state(slug, branch, agent))
        if not f:
            return []
    return _messages(slug, branch, agent, sid, 20_000)["messages"]


# Livrables cités dans une réponse : pour les agents qui n'ont pas d'outil pour remettre un fichier
MENTION_RE = re.compile(r"`([^`\n]{3,300})`|\]\(<?([^)>\n]{3,300})>?\)")
DELIVERABLES = {".apk", ".aab", ".zip", ".gz", ".tgz", ".7z", ".deb", ".appimage", ".exe", ".dmg", ".pdf", ".docx", ".xlsx", ".pptx",
                ".odt", ".ods", ".csv", ".epub", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".mp3", ".wav", ".mp4", ".webm"}


def _mentioned(base, text):
    for m in MENTION_RE.finditer(text or ""):
        p = Path((m.group(1) or m.group(2)).strip())
        if p.suffix.lower() not in DELIVERABLES:
            continue
        try:
            f = (base / p).resolve()
            if f.is_relative_to(base) and f.is_file():
                yield f
        except (OSError, ValueError):
            continue


def files(slug, branch=None, agent="claude", sid=""):
    projects.project_dir(slug)
    base = claude._where(slug, branch, agent)[1].resolve()
    sent, edited, given = [], {}, {}
    for m in with_files(_all_messages(slug, branch, agent, sid)):
        sent += m.get("files") or [] if m["role"] == "user" else []
        found = m.get("given") or []
        if m["role"] == "assistant":
            found = [attachments.given(f) for f in _mentioned(base, m["text"])]
        for g in found:  # remis plusieurs fois : une seule ligne, à sa dernière place
            given.pop(g["id"], None)
            given[g["id"]] = dict(g, when=m.get("when") or "")
        paths = m.get("paths") or [] if m["role"] == "tool" else []
        for p in paths:
            try:
                rel = str((base / p).resolve().relative_to(base))
            except (ValueError, OSError):
                continue  # hors du projet : ni listé ni lisible ici
            f = edited.setdefault(rel, {"path": rel, "add": 0, "del": 0, "created": m.get("kind") == "create"})
            if len(paths) == 1:
                f["add"] += m.get("add") or 0
                f["del"] += m.get("del") or 0
    # Seulement ce qui est encore sur le serveur
    edited = [dict(f, exists=True) for f in edited.values() if (base / f["path"]).is_file()]
    here = {f["id"]: f for f in attachments.present([*given.values(), *sent])}
    return {"given": [here[k] for k in given if k in here][::-1], "sent": [here[f["id"]] for f in sent if f["id"] in here][::-1],
            "edited": edited[::-1]}


def open_file(slug, path, branch=None, agent="claude", sid=""):
    """Comme read_file, pour le télécharger en entier : (nom, type, fichier ouvert)."""
    if path not in {f["path"] for f in files(slug, branch, agent, sid)["edited"]}:
        raise ApiError(_("Ce fichier ne fait pas partie de la conversation"), 404)
    base = claude._where(slug, branch, agent)[1].resolve()
    f = (base / path).resolve()
    if not f.is_relative_to(base) or not f.is_file():
        raise ApiError(_("Ce fichier n'est plus sur le serveur"), 404)
    return f.name, "application/octet-stream", open(f, "rb")


def read_file(slug, path, branch=None, agent="claude", sid=""):
    """Contenu d'un fichier écrit dans cette conversation, et d'aucun autre."""
    if path not in {f["path"] for f in files(slug, branch, agent, sid)["edited"]}:
        raise ApiError(_("Ce fichier ne fait pas partie de la conversation"), 404)
    f = projects.safe_path(claude._where(slug, branch, agent)[1], path)
    if not f.is_file():
        raise ApiError(_("Ce fichier n'existe plus"), 404)
    with open(f, "rb") as fh:
        raw = fh.read(300_001)
    if b"\0" in raw:
        raise ApiError(_("Ce fichier n'est pas du texte"), 415)
    return {"path": path, "text": raw[:300_000].decode("utf-8", "replace"), "truncated": len(raw) > 300_000}


def _form(agent, sid, f, screen, status, name=""):
    """Questions à choix posées par l'agent (forms.py), ou None."""
    if agent == "codex":
        return forms.asked(f) if f and status in ("idle", "busy") else None
    if status != "waiting":
        return None
    if agent == "claude":
        return forms.current(sid, f, screen) or (forms.discover(name, sid, screen, _screen) if name else None)
    seen = forms.look_step(screen) if agent == "antigravity" else None
    return seen and seen["form"]


def answer_form(slug, form_id, answers, branch=None, agent="claude"):
    """Remplit et envoie le formulaire affiché (voir forms.py)."""
    st = claude.repo_state(slug, branch, agent)
    if not st["alive"]:
        raise ApiError(_("La question a changé : vérifie la nouvelle avant de répondre"), 409)
    with claude.typing(st["name"]):
        sid, f = _live_file(slug, branch, agent, st)
        form = _form(agent, sid, f, _screen(st["name"]), "idle" if agent == "codex" else "waiting")
        if not form or form["id"] != form_id:
            raise ApiError(_("La question a changé : vérifie la nouvelle avant de répondre"), 409)
        if form.get("reply"):
            return send(slug, forms.as_message(form, answers), None, branch, agent)
        forms.fill(st["name"], form, answers, _screen)
        if agent == "claude":
            forms.forget(sid)
        time.sleep(0.4)
    return state(slug, branch, agent)


def _select(name, menu, option):
    """Déplace la sélection jusqu'à ce choix et vérifie qu'elle y est, sur la même question."""
    now = parse_menu(_screen(name))
    delta = option - now["selected"] if now and now["id"] == menu["id"] else 0
    for _i in range(abs(delta)):
        claude._tmux("send-keys", "-t", f"={name}:", "Down" if delta > 0 else "Up")
        time.sleep(0.06)
    for _i in range(10):
        now = parse_menu(_screen(name))
        if now and now["id"] == menu["id"] and now["selected"] == option:
            return
        time.sleep(0.1)
    raise ApiError(_("Le terminal n'a pas suivi le choix : réponds depuis le terminal"), 409)


_answered = {}  # session -> (question, heure) de la dernière réponse


def answered_at(name):
    """Heure de la dernière réponse donnée depuis BlinkerCode dans cette session, une fois sa question partie ; 0 : aucune."""
    return _answered.get(name, ("", 0))[1]


def answer(slug, menu_id, option, branch=None, agent="claude", text=""):
    """Choisit une réponse du menu affiché : flèches jusqu'au choix, vérification, puis Entrée. `text` : ce qu'il faut
    changer dans un plan ; Claude referme alors le plan et rend la main, la remarque part comme un message.
    Une réponse à la fois : arrivée en même temps qu'une autre, la seconde validerait la question suivante sans l'avoir vue."""
    name = claude._where(slug, branch, agent)[0]
    with claude.typing(name):
        last = _answered.get(name)
        if last and last[0] == menu_id and time.time() - last[1] < 2:  # la question suivante peut être la même, mot pour mot
            raise ApiError(_("La question a changé : vérifie la nouvelle avant de répondre"), 409)
        _answer(name, slug, menu_id, option, branch, agent, text)
        _answered[name] = (menu_id, time.time())
    return state(slug, branch, agent)


def _answer(name, slug, menu_id, option, branch, agent, text):
    screen = _screen(name)
    if not _tall(parse_menu(screen)):
        return _reply(name, slug, menu_id, option, branch, agent, text)
    try:
        with _opened(name, screen) as gone:  # tout est vérifié sur la question entière
            _reply(name, slug, menu_id, option, branch, agent, text)
            gone.append(True)
    finally:
        _long.pop(name, None)


def _reply(name, slug, menu_id, option, branch, agent, text):
    screen, text = _screen(name), str(text or "").strip()
    menu = parse_menu(screen)
    sid = _live_file(slug, branch, agent, claude.repo_state(slug, branch, agent))[0] if prompts.is_plan(agent, menu) else ""
    seen = prompts.shown(agent, menu, sid, screen)
    if not menu or seen["id"] != menu_id:
        raise ApiError(_("La question a changé : vérifie la nouvelle avant de répondre"), 409)
    if isinstance(option, bool) or not isinstance(option, int) or not 0 <= option < len(menu["options"]):
        raise ApiError(_("Choix inconnu"))
    if text and option != (seen.get("plan") or {}).get("change"):
        raise ApiError(_("Choix inconnu"))
    if menu["question"].startswith("…"):
        raise ApiError(prompts.partial(), 409)
    if option == menu["selected"]:  # aller et retour : un menu imité dans une commande ne suit pas les flèches
        _select(name, menu, option - 1 if option else 1)
    _select(name, menu, option)
    claude._tmux("send-keys", "-t", f"={name}:", "Enter")
    time.sleep(0.3)
    for _i in range(20):  # réponse prise en compte : le menu a disparu ou changé
        now = parse_menu(_screen(name))
        if not now or now["id"] != menu["id"]:
            break
        time.sleep(0.1)
    if text:
        for _i in range(30):
            if not prompts.is_plan(agent, parse_menu(_screen(name))):
                break
            time.sleep(0.1)
        else:
            raise ApiError(_("Le terminal n'a pas suivi le choix : réponds depuis le terminal"), 409)
        time.sleep(0.3)
        send(slug, text, None, branch, agent)
