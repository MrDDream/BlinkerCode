"""Formulaires des agents : plusieurs questions, choix simples ou multiples, réponse libre.

- Claude (AskUserQuestion) : toutes les questions d'un coup.
- Antigravity (ask_question) : une question à la fois, lue à l'écran.
- Codex (request_user_input_async) : il n'attend pas devant un menu, la réponse part comme un message ordinaire.

Pour Claude, les questions viennent de form_hook.py, que Claude appelle avant de les afficher ; pour une session lancée sans lui, du
fichier de la conversation (Claude ne les y écrit parfois qu'après la réponse). Les réponses sont données au clavier
dans le terminal, comme le ferait la personne : après chaque touche on relit l'écran, et au moindre écart on s'arrête
avant d'envoyer. Le formulaire reste alors ouvert, à terminer au terminal."""
import contextlib
import hashlib
import json
import re
import threading
import time

from . import claude, config
from .i18n import _
from .util import ApiError

TAIL = 1_500_000
MAX_TEXT = 1000
TRIES = 3
ROWS = 90  # assez haut pour quatre choix à longue description
ROW_RE = re.compile(r"^  (❯| ) (\d{1,2})\. (?:\[(.)\] )?(.*)$")   # les descriptions sont plus en retrait
ACTION_RE = re.compile(r"^  (❯| )    (Next|Submit)\s*$")
MORE_RE = re.compile(r"^\s+([↑↓]) \d+ more(?: lines)?\s*$")  # choix hors de l'écran, terminal trop petit
HEAD_RE = re.compile(r"^(?:  )?Ask(?: ·|  )")
STEP_RE = re.compile(r"^Question (\d+)/(\d+): (.*)$")
STEP_ROW_RE = re.compile(r"^(>| ) (\d{1,2})\. (?:\[(.)\] )?(?:✓ )?(.*)$")
_locks, _guard, _tried = {}, threading.Lock(), {}


def _squash(text):
    return re.sub(r"\s+", "", text or "")


def current(sid, path, screen):
    """Formulaire affiché à l'écran : {"id", "questions"} ou None."""
    try:
        saved = _public(json.loads((config.DATA_DIR / "forms" / f"{sid}.json").read_text())) if re.fullmatch(r"[\w-]{1,80}", sid or "") else None
    except (OSError, ValueError, AttributeError):
        saved = None
    if saved and look(screen, saved):
        return saved
    form = pending(path) if path and re.search(HEAD_RE.pattern, screen or "", re.M) else None
    return form if form and look(screen, form) else None


def pending(path):
    """Dernier formulaire posé et resté sans réponse, d'après le fichier de la conversation."""
    try:
        with open(path, "rb") as fh:
            size = fh.seek(0, 2)
            fh.seek(max(0, size - TAIL))
            lines = fh.read().split(b"\n")
    except OSError:
        return None
    done = set()
    for raw in reversed(lines):
        ask, result = b'"AskUserQuestion"' in raw, b'"tool_result"' in raw
        if not ask and not result:
            continue
        try:
            row = json.loads(raw)
            blocks = row["message"]["content"]
        except (ValueError, KeyError, TypeError):
            continue
        if row.get("isSidechain") or not isinstance(blocks, list):
            continue
        for b in reversed(blocks):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                done.add(b.get("tool_use_id"))
            elif b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion":
                return None if b.get("id") in done else _public(b)
    return None


def _public(block):
    out = []
    try:
        for q in block["input"]["questions"]:
            options = [{"label": str(o["label"]), "description": str(o.get("description") or ""), "preview": str(o.get("preview") or "")[:4000]}
                       for o in q["options"]]
            out.append({"header": str(q.get("header") or ""), "question": str(q["question"]), "multi": bool(q.get("multiSelect")), "options": options})
    except (KeyError, TypeError):
        return None
    return {"id": str(block.get("id")), "questions": out} if out else None


def _parse(screen):
    """Question de Claude affichée à l'écran, sans savoir laquelle : intitulé, choix, descriptions, onglets."""
    lines = (screen or "").rstrip().splitlines()
    head = next((i for i in range(len(lines) - 1, -1, -1) if HEAD_RE.match(lines[i])), None)
    clipped = head is None and _clipped(lines)
    if head is None and not clipped:
        return None
    rows, cursor, title, above, notes, multi, open_ = {}, None, [], clipped, {}, False, False
    head = -1 if clipped else head
    for ln in lines[head + 1:]:
        r, a, more = ROW_RE.match(ln), ACTION_RE.match(ln), MORE_RE.match(ln)
        n = int(r.group(2)) if r else 0
        if r and (n == max(rows) + 1 if rows else n == 1 or above):
            rows[n] = (r.group(3) not in (None, " "), r.group(4).strip())
            multi, open_ = multi or r.group(3) is not None, True
            if r.group(1) == "❯":
                cursor = n
        elif more:
            above, open_ = above or more.group(1) == "↑", False
        elif a and rows:
            cursor, open_ = "action" if a.group(1) == "❯" else cursor, False
        elif not rows:
            title.append(re.sub(r"^\s*│", "", ln))  # question sur plusieurs lignes : filet à gauche
        elif open_ and ln.strip():
            notes.setdefault(max(rows), []).append(ln.strip())
        else:
            open_ = False
    if not rows:
        return None
    tabs = [t.strip() for t in re.split(r"\s{2,}", re.sub(r"^\s*Ask(?: ·)?", "", "" if clipped else lines[head]).strip()) if t.strip()]
    return {"clipped": clipped, "rows": rows, "cursor": cursor, "title": " ".join(" ".join(title).split()), "multi": multi, "tabs": tabs,
            "notes": {n: " ".join(x) for n, x in notes.items()}}


def _clipped(lines):
    """Terminal si petit que Claude cache le haut de la question, onglets compris : « ↑ 3 more lines »."""
    return bool(lines) and "esc to cancel" in lines[-1] and any(re.match(r"^\s*↑ \d+ more lines\s*$", ln) for ln in lines[-3:])


def look(screen, form):
    """Ce que montre l'écran : {"at": question ou nombre de questions pour le récapitulatif, "cursor": n° de ligne ou
    « action », "rows": {n°: (coché, libellé)}}. None si le formulaire n'y est pas."""
    p = _parse(screen)
    if not p:
        return None
    rows, seen, qs = p["rows"], _squash(p["title"]), form["questions"]
    at = next((i for i, q in enumerate(qs) if _squash(q["question"]) == seen), None)
    if at is None and p["clipped"]:  # intitulé coupé : reconnue à ses choix, s'il n'y a pas de doute
        same = [i for i, q in enumerate(qs) if all(n == len(q["options"]) + 1 or n <= len(q["options"]) and _squash(q["options"][n - 1]["label"]) == _squash(row[1])
                                                   for n, row in rows.items()) and min(rows) <= len(q["options"])]
        at = same[0] if len(same) == 1 else None
    if at is None and len(qs) > 1 and _recap(p):
        at = len(qs)
    return None if at is None else {"at": at, "cursor": p["cursor"], "rows": rows}


def _recap(p):
    return p["rows"].get(1, (0, ""))[1] == "Submit answers"


def _count(p):
    """Nombre de questions, d'après les onglets."""
    return len([t for t in p["tabs"] if not t.endswith("Submit")]) if len(p["tabs"]) > 1 else 1


def _untouched(p):
    """Question entière, que personne n'a commencé à remplir au terminal."""
    n = len(p["rows"])
    return (p["title"] and n > 1 and set(p["rows"]) == set(range(1, n + 1)) and p["cursor"] == 1
            and not any(on for on, _l in p["rows"].values()) and p["rows"][n][1].startswith("Type something"))


def discover(name, sid, screen, read):
    """Formulaire d'une session lancée sans form_hook.py : BlinkerCode passe d'un onglet à l'autre pour lire chaque question,
    revient à la première, et garde le tout comme l'aurait fait form_hook.py. Rien n'est coché ni envoyé. Trois
    tentatives par formulaire (il est peut-être encore en train de s'afficher), et aucune si la personne a commencé à y répondre au terminal."""
    first = _parse(screen)
    if not first or not re.fullmatch(r"[\w-]{1,80}", sid or "") or first["cursor"] != 1 and not first["clipped"]:
        return None
    with _guard:
        lock = _locks.setdefault(name, threading.Lock())
    if not lock.acquire(timeout=6):
        return None
    try:
        form = current(sid, None, screen)  # lu entre-temps par une autre demande
        key = (sid, first["title"], tuple(first["tabs"]))
        before, count, at = _tried.get(name) or (None, 0, 0)
        count = count if before == key else 0
        if form or count >= TRIES or count and time.time() - at < 2:
            return form
        _tried[name] = (key, count + 1, time.time())
        if first["clipped"]:
            with _tall(name):
                end = time.time() + 2
                while time.time() < end and (not first or first["clipped"]):
                    time.sleep(0.05)
                    first = _parse(read(name))
                questions = _walk(name, read, _count(first)) if first and not first["clipped"] else None
        elif _count(first) == 1 and _untouched(first):
            questions = _walk(name, read, 1)
        else:
            with _tall(name):
                questions = _walk(name, read, _count(first))
        end = time.time() + 2  # le terminal reprend sa taille : attendre qu'il soit redessiné
        while time.time() < end and not _parse(read(name)):
            time.sleep(0.05)
        if not questions:
            return None
        block = {"id": f"lu-{time.time_ns()}", "input": {"questions": questions}}
        folder = config.DATA_DIR / "forms"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = folder / f"{sid}.lu"
        tmp.write_text(json.dumps(block, ensure_ascii=False))
        tmp.replace(folder / f"{sid}.json")
        return _public(block)
    except OSError:
        return None
    finally:
        lock.release()


def _walk(name, read, total):
    """Les `total` questions, lues une par une. None dès que l'écran n'est pas celui attendu."""
    def see(ok, wait=2.0):
        end = time.time() + wait
        while True:
            p = _parse(read(name))
            if p and ok(p):
                return p
            if time.time() > end:
                return None
            time.sleep(0.05)

    def press(key):
        claude._tmux("send-keys", "-t", f"={name}:", key)

    out, moved = [], 0
    p = see(_untouched)
    try:
        while p:
            n = len(p["rows"])
            out.append({"header": p["tabs"][len(out)] if len(out) < len(p["tabs"]) else "", "question": p["title"], "multiSelect": p["multi"],
                        "options": [{"label": p["rows"][i][1], "description": p["notes"].get(i, "")} for i in range(1, n)]})
            if total == 1:
                return out
            title = p["title"]
            press("Right")
            moved += 1
            p = see(lambda x, title=title: x["title"] != title and (_recap(x) or _untouched(x)))
            if p and _recap(p):
                return out if len(out) == total else None
            if len(out) >= total:
                return None
        return None
    finally:
        for _i in range(moved):
            at = (_parse(read(name)) or {}).get("title")
            press("Left")
            see(lambda x, at=at: x["title"] != at, 1.0)


def forget(sid):
    """Formulaire répondu : le même, reposé plus tard, sera relu."""
    if re.fullmatch(r"[\w-]{1,80}", sid or ""):
        (config.DATA_DIR / "forms" / f"{sid}.json").unlink(missing_ok=True)


def look_step(screen, form=None):
    """Question affichée par Antigravity, même forme que look() avec "form" et "writing" en plus."""
    lines = (screen or "").rstrip().splitlines()
    head = next((i for i in range(len(lines) - 1, -1, -1) if STEP_RE.match(lines[i])), None)
    if head is None:
        return None
    m, rows, cursor, writing = STEP_RE.match(lines[head]), {}, None, False
    title, multi = [m.group(3)], False
    for ln in lines[head + 1:]:
        r = STEP_ROW_RE.match(ln)
        if r and int(r.group(2)) == len(rows) + 1:
            rows[len(rows) + 1] = [r.group(3) not in (None, " "), r.group(4).strip()]
            multi = multi or r.group(3) is not None
            cursor = len(rows) if r.group(1) == ">" else cursor
        elif ln.strip() == "Your answer:":
            writing = True
            break
        elif re.search(r"[↑↓←→] |\benter\b|\besc\b", ln):
            break
        elif ln.strip():
            if rows:
                rows[len(rows)][1] += " " + ln.strip()
            else:
                title.append(ln.strip())
    if len(rows) < 2:
        return None
    for r in rows.values():
        r[1] = " ".join(r[1].split())
    options = [rows[n][1] for n in sorted(rows)][:-1]  # la dernière ligne est la réponse libre
    # Antigravity complète ses lignes par des espaces, en nombre variable : sans ceci la question semblerait changer
    question = " ".join(" ".join(title).split())
    now = {"id": hashlib.sha256("\0".join([m.group(1), m.group(2), question, *options]).encode()).hexdigest()[:16],
           "step": [int(m.group(1)), int(m.group(2))],
           "questions": [{"header": "", "question": question, "multi": multi, "options": [_option(o) for o in options]}]}
    if form and form["id"] != now["id"]:
        return None
    return {"at": 0, "cursor": cursor, "rows": {n: tuple(r) for n, r in rows.items()}, "writing": writing, "form": now}


def _option(o):
    """« Pomme - Fruit croquant » → libellé et description."""
    if isinstance(o, dict):
        return {"label": str(o.get("label") or o.get("title") or ""), "description": str(o.get("description") or ""), "preview": ""}
    label, sep, rest = re.split(r"( [-—–] )", str(o), maxsplit=1) if re.search(r" [-—–] ", str(o)) else (str(o), "", "")
    return {"label": label, "description": rest, "preview": ""}


_asked = {}  # fichier → (taille, date, questions) : relu seulement s'il a changé


def asked(path):
    """Questions de Codex laissées sans réponse : aucune consigne ne les suit dans sa session, et il n'a pas été interrompu.
    Il peut les poser en plein travail et attendre la réponse sans s'arrêter."""
    try:
        st = path.stat()
    except OSError:
        return None
    hit = _asked.get(path)
    if not hit or hit[:2] != (st.st_size, st.st_mtime_ns):
        if len(_asked) > 50:
            _asked.clear()
        hit = _asked[path] = (st.st_size, st.st_mtime_ns, _read_asked(path))
    return hit[2]


def _read_asked(path):
    try:
        with open(path, "rb") as fh:
            size = fh.seek(0, 2)
            fh.seek(max(0, size - TAIL))
            lines = fh.read().split(b"\n")
    except OSError:
        return None
    for raw in reversed(lines):
        if b"request_user_input_async" not in raw and b'"user"' not in raw and b'"turn_aborted"' not in raw:
            continue
        try:
            row = json.loads(raw)
            p = row["payload"]
            if row.get("type") == "event_msg" and p.get("type") == "turn_aborted":
                return None
            if row.get("type") != "response_item":
                continue
            if p.get("type") == "message" and p.get("role") == "user":
                return None
            if p.get("type") == "function_call" and p.get("name") == "request_user_input_async":
                qs = [{"header": str(q.get("header") or ""), "question": str(q.get("title") or q["question"]), "multi": bool(q.get("multiple")),
                       "options": [_option(o) for o in q.get("options") or []]} for q in json.loads(p["arguments"])["questions"]]
                return {"id": str(p.get("call_id") or row.get("timestamp")), "questions": qs, "reply": True} if qs else None
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def as_message(form, answers):
    """Réponses en un message, pour un agent qui n'attend pas devant un menu."""
    out = []
    for q, (picked, text) in zip(form["questions"], _check(form, answers)):
        given = [q["options"][i]["label"] for i in picked] + ([text] if text else [])
        if given:
            out.append(f"{q['question']} → {', '.join(given)}")
    return "\n".join(out)


def _check(form, answers):
    """Réponses attendues : une par question, {"options": [n], "text": ""} ; vide ou null pour passer."""
    if not isinstance(answers, list) or len(answers) != len(form["questions"]):
        raise ApiError(_("Choix inconnu"))
    out = []
    for q, a in zip(form["questions"], answers):
        a = a if isinstance(a, dict) else {}
        picked, text = a.get("options") or [], a.get("text") or ""
        if (not isinstance(picked, list) or not isinstance(text, str)
                or any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(q["options"]) for i in picked)):
            raise ApiError(_("Choix inconnu"))
        text = " ".join(claude.CONTROL_RE.sub(" ", text).split())
        if len(text) > MAX_TEXT:
            raise ApiError(_("Réponse trop longue ({n} caractères au plus)", n=MAX_TEXT))
        if not q["multi"] and len(set(picked)) + bool(text) > 1:
            raise ApiError(_("Une seule réponse pour cette question"))
        out.append((sorted(set(picked)), text))
    if not any(p or t for p, t in out):
        raise ApiError(_("Choisis au moins une réponse"))
    return out


class _Pilot:
    """Clavier du terminal, avec relecture de l'écran après chaque touche."""

    def __init__(self, name, form, read, look=look):
        self.name, self.form, self.read, self.look = name, form, read, look

    def lost(self):
        return ApiError(_("Le terminal n'a pas suivi : le formulaire n'est pas envoyé, termine-le depuis le terminal"), 409)

    def see(self, ok=lambda s: True, wait=2.0):
        end = time.time() + wait
        while True:
            s = self.look(self.read(self.name), self.form)
            if s and ok(s):
                return s
            if time.time() > end:
                raise self.lost()
            time.sleep(0.05)

    def press(self, *keys):
        claude._tmux("send-keys", "-t", f"={self.name}:", *keys)
        time.sleep(0.04)

    def row(self, n):
        """Amène la sélection sur la ligne `n` ; « action » : la ligne « Next » ou « Submit »."""
        s = self.see()
        rank = lambda c: len(s["rows"]) + 1 if c == "action" else c or 1  # noqa: E731
        for _i in range(40):
            if s["cursor"] == n:
                return s
            at = s["cursor"]
            self.press("Down" if rank(n) > rank(at) else "Up")
            s = self.see(lambda x, at=at: x["cursor"] != at)
        raise self.lost()

    def tab(self, i):
        for _i in range(12):
            s = self.see()
            if s["at"] == i:
                return s
            if s["at"] < len(self.form["questions"]) and s["cursor"] not in range(1, len(s["rows"])):
                self.row(1)  # dans le champ libre, ← et → déplacent le curseur du texte
            at = s["at"]
            self.press("Right" if i > at else "Left")
            self.see(lambda x, at=at: x["at"] != at)
        raise self.lost()

    def write(self, n, text):
        self.row(n)
        self.press("C-u")
        for at in range(0, len(text), 400):
            self.press("-l", "--", text[at:at + 400])
        begin = _squash(text)[:20]
        self.see(lambda s: _squash(s["rows"].get(n, (0, ""))[1]).startswith(begin), 3)


@contextlib.contextmanager
def _tall(name, rows=ROWS):
    """Terminal agrandi le temps de répondre : trop petit, Claude fait défiler les choix et on n'en voit qu'une partie."""
    target = f"={name}:"
    code, out = claude._tmux("display-message", "-p", "-t", target, "#{window_height}")
    height = int(out) if code == 0 and out.strip().isdigit() else 0
    if not 0 < height < rows:
        yield
        return
    claude._tmux("resize-window", "-t", target, "-y", str(rows))
    try:
        yield
    finally:
        claude._tmux("resize-window", "-t", target, "-y", str(height))
        claude._tmux("set-option", "-w", "-u", "-t", target, "window-size")  # suit de nouveau l'écran qui l'affiche


def fill(name, form, answers, read):
    """Remplit puis envoie le formulaire affiché dans la session `name`. `read(name)` : contenu de l'écran."""
    want = _check(form, answers)
    with _guard:
        lock = _locks.setdefault(name, threading.Lock())
    if not lock.acquire(blocking=False):
        raise ApiError(_("Une réponse est déjà en cours d'envoi"), 409)
    try:
        if form.get("step"):
            return _fill_step(_Pilot(name, form, read, look_step), *want[0])
        with _tall(name):
            _fill_all(_Pilot(name, form, read), form, want, read)
        _tried.pop(name, None)  # la même question, reposée plus tard, sera relue
    finally:
        lock.release()


def _fill_all(p, form, want, read):
    """Toutes les questions de Claude, puis l'envoi."""
    qs = form["questions"]
    last = len(qs) - 1
    for i, (q, (picked, text)) in enumerate(zip(qs, want)):
        if not picked and not text and not q["multi"]:
            continue
        s, free = p.tab(i), len(q["options"]) + 1
        if len(s["rows"]) != free:
            s = p.see(lambda x: len(x["rows"]) == free)  # le terminal vient d'être agrandi
        if q["multi"]:
            for n in range(1, free):
                if s["rows"][n][0] != (n - 1 in picked):
                    p.row(n)
                    p.press("Space")
                    s = p.see(lambda x, n=n: x["rows"].get(n, (None,))[0] == (n - 1 in picked))
            if text:
                p.write(free, text)
            elif s["rows"][free][0]:  # texte laissé au terminal : retiré
                p.row(free)
                p.press("C-u")
            p.row("action")
        elif text:
            p.write(free, text)
        else:
            p.row(picked[0] + 1)
        p.press("Enter")
        if last:
            p.see(lambda x, i=i: x["at"] != i)
    if last:
        p.tab(len(qs))
        p.row(1)
        p.press("Enter")
    end = time.time() + 3
    while look(read(p.name), form):
        if time.time() > end:
            raise p.lost()
        time.sleep(0.1)


def _fill_step(p, picked, text):
    """Question d'Antigravity : la valider passe à la suivante, ou envoie le tout à la dernière."""
    s = p.see()
    if s["writing"]:
        p.press("Escape")
        s = p.see(lambda x: not x["writing"])
    free = len(s["rows"])
    if p.form["questions"][0]["multi"]:
        for n in range(1, free):
            if s["rows"][n][0] != (n - 1 in picked):
                p.row(n)
                p.press("Space")
                s = p.see(lambda x, n=n: x["rows"][n][0] == (n - 1 in picked))
    if text:
        p.row(free)
        p.press("Enter")
        p.see(lambda x: x["writing"])
        p.press("C-u")
        for at in range(0, len(text), 400):
            p.press("-l", "--", text[at:at + 400])
        end, begin = time.time() + 3, _squash(text)[:20]
        while begin not in _squash(p.read(p.name).rsplit("Your answer:", 1)[-1]):
            if time.time() > end:
                raise p.lost()
            time.sleep(0.05)
    else:
        p.row(picked[0] + 1)
    p.press("Enter")
    end = time.time() + 3
    while look_step(p.read(p.name), p.form):
        if time.time() > end:
            raise p.lost()
        time.sleep(0.05)
