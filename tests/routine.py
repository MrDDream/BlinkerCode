#!/usr/bin/env python3
"""Relais vers une autre IA, sauvegarde automatique et résumé du jour, sans agent ni réseau.

    python3 tests/routine.py        (demande git et tmux)"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = tempfile.TemporaryDirectory()
BASE = Path(TMP.name)
os.environ.update(HOME=TMP.name, BLINKERCODE_DATA=TMP.name + "/data", PROJECTS_ROOT=TMP.name + "/projets", BLINKERCODE_LANGUAGE="fr",
                  BLINKERCODE_PASSWORD="", BLINKERCODE_TMUX_SOCKET=TMP.name + "/t.sock", GIT_CONFIG_GLOBAL="/dev/null")

from blinkercode import alerts, attachments, autobackup, backup, config, digest, handover, notify, routine, usage  # noqa: E402
from blinkercode.util import ApiError  # noqa: E402

config.update(language="fr")

subprocess.run(["tmux", "-f", "/dev/null", "-S", TMP.name + "/t.sock", "new-session", "-d", "-s", "_test"], check=True)
P = BASE / "projets" / "atlas"
P.mkdir(parents=True)
GIT = ["git", "-C", str(P), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
subprocess.run([*GIT, "init", "-q", "-b", "main"], check=True)
(P / "a.txt").write_text("a")
subprocess.run([*GIT, "add", "-A"], check=True)
subprocess.run([*GIT, "commit", "-qm", "début"], check=True)
SID = "11111111-2222-4333-8444-555555555555"
LOG = BASE / ".claude" / "projects" / re.sub("[^A-Za-z0-9]", "-", str(P)) / f"{SID}.jsonl"
sent, pushed, fails = [], [], []
notify.send = lambda *a, **k: sent.append(a)
alerts.push = lambda key, kind, **k: pushed.append((key, kind, k))
PHRASE = "une phrase assez longue"


def check(label, fn):
    try:
        fn()
        print("ok   ", label)
    except Exception as e:  # noqa: BLE001
        fails.append(label)
        print("ÉCHEC", label, "→", type(e).__name__, e)


def refused(fn, status=None):
    try:
        fn()
    except ApiError as e:
        assert status in (None, e.status), (e.status, str(e))
        return
    raise AssertionError("aurait dû être refusé")


def talk(*turns):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, (role, content) in enumerate(turns):
        e = {"type": role, "uuid": str(i), "sessionId": SID, "cwd": str(P), "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "message": {"role": role, "content": content}}
        lines.append(json.dumps(e | ({"origin": {"kind": "human"}} if role == "user" and isinstance(content, str) else {}), separators=(",", ":")))
    LOG.write_text("\n".join(lines) + "\n")


def relay():
    refused(lambda: handover.prepare("atlas"), 409)  # rien à transmettre
    refused(lambda: handover.prepare("absent"), 404)
    talk(("user", "Ajoute la pagination"), ("assistant", [{"type": "text", "text": "Je regarde."}]),
         ("assistant", [{"type": "tool_use", "id": "t1", "name": "Edit", "input": {"file_path": str(P / "a.txt"), "old_string": "a", "new_string": "b"}}]),
         ("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]),
         ("user", "Plutôt 20 par page"), ("assistant", [{"type": "text", "text": "Il reste les tests à écrire."}]))
    r = handover.prepare("atlas", None, "claude", SID)
    for part in ("Claude", "> Ajoute la pagination", "- Plutôt 20 par page", "> Il reste les tests à écrire.", "a.txt"):
        assert part in r["text"], (part, r["text"])
    info, f = attachments.content(r["file"]["id"])
    whole = f.read_text()
    assert f.is_relative_to(P / ".blinkercode") and stat.S_IMODE(f.stat().st_mode) == 0o600
    assert "Je regarde." in whole and "[Edit]" in whole.replace("[Modifier]", "[Edit]"), whole
    assert subprocess.run([*GIT, "status", "--porcelain"], capture_output=True, text=True).stdout == "", "ignoré par Git"
    # Conversation énorme : la fin est gardée
    big = handover._whole([{"role": "user", "text": "é" * handover.MAX_FILE}, {"role": "assistant", "text": "FIN"}], "x", "Claude")
    assert len(big) < handover.MAX_FILE + 200 and big.decode().rstrip().endswith("FIN")


def backups():
    d = config.DATA_DIR / "sauvegardes"
    assert autobackup.status()["on"] is False
    autobackup.tick(time.time())
    assert not autobackup.status()["files"], "désactivée : rien n'est écrit"
    refused(lambda: autobackup.configure(True))
    refused(lambda: autobackup.configure(True, 8, "court"))
    refused(lambda: autobackup.configure(True, 7, PHRASE))
    s = autobackup.configure(True, 4, PHRASE)
    assert s["on"] and len(s["files"]) == 1 and s["phrase_set"] and PHRASE not in json.dumps(s)
    assert stat.S_IMODE(d.stat().st_mode) == 0o700 and all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in d.iterdir())
    blob = autobackup.read(s["files"][0]["name"])
    whole = backup.unseal(blob, PHRASE)
    assert PHRASE not in json.dumps(whole) and "backup_auto" not in json.dumps(whole)
    refused(lambda: backup.unseal(blob, "une autre phrase"), 403)
    for bad in ("../config.json", "phrase", "blinkercode-2026-01-01-000000.sauvegarde", "", None):
        refused(lambda bad=bad: autobackup.read(bad), 404)
        refused(lambda bad=bad: autobackup.delete(bad), 404)
    # Une par semaine, les plus anciennes effacées
    now = time.time()
    autobackup.tick(now)
    assert len(autobackup.status()["files"]) == 1
    for i in range(1, 7):
        old = d / f"blinkercode-2020-01-0{i}-000000.sauvegarde"
        old.write_bytes(b"x")
        os.utime(old, (now - 30 * 86400,) * 2)
    os.utime(d / s["files"][0]["name"], (now - 8 * 86400,) * 2)
    routine.note(backup_tried=0)
    time.sleep(1.1)
    autobackup.tick(now)
    names = [f["name"] for f in autobackup.status()["files"]]
    assert len(names) == 4 and names[2:] == ["blinkercode-2020-01-06-000000.sauvegarde", "blinkercode-2020-01-05-000000.sauvegarde"], names
    # En échec : annoncé une seule fois, réessayé plus tard, les anciennes restent
    for f in d.glob("*.sauvegarde"):
        os.utime(f, (now - 30 * 86400,) * 2)
    seal, backup.seal = backup.seal, lambda *a: (_ for _ in ()).throw(OSError("disque plein"))
    try:
        sent.clear()
        for later in (0, 60, autobackup.RETRY + 60):
            routine.note(backup_tried=(routine.state().get("backup_tried") or 0) if later == 60 else 0)
            autobackup.tick(now + later)
        s = autobackup.status()
        assert "disque plein" in s["error"] and len(s["files"]) == 4 and len(sent) == 1, (s, sent)
    finally:
        backup.seal = seal
    s = autobackup.configure(False)
    assert not s["on"] and not s["phrase_set"] and not (d / "phrase").exists() and len(s["files"]) == 4


def summary():
    refused(lambda: digest.configure({"parts": []}))
    refused(lambda: digest.configure({"on": True, "time": "25:00"}))
    refused(lambda: digest.configure({"on": True, "tz": "../etc"}))
    digest.tick(time.time())
    assert digest.items() == [] and digest.public()["next"] is None, "désactivé"
    assert digest.public()["settings"]["on"] is False
    talk(("user", "Ajoute la pagination"), ("assistant", [{"type": "text", "text": "La **liste** est paginée."}]))
    usage_known, usage.known = usage.known, lambda: [("claude", {"id": "week", "label": "Semaine", "used": 95.4, "resets_at": time.time() + 999})]
    try:
        s = digest.configure({"on": True, "time": "18:00", "tz": "Europe/Paris"})
        due = s["next"]
        assert 0 < due - time.time() <= 86400 + 3600
        sent.clear()
        pushed.clear()
        digest.tick(due - 1)
        assert not digest.items()
        now = time.time()
        digest.tick(due + 5)
        digest.tick(due + 40)
        assert len(digest.items()) == 1, "une seule fois"
        assert len(sent) == 1 and [x[:2] for x in pushed] == [("digest", "digest")], (sent, pushed)
        d = digest.make(now, tell=False)
        row = d["done"][0]
        assert row["slug"] == "atlas" and row["commits"] == 1 and row["conversations"][0]["last"] == "La liste est paginée.", d
        assert d["quota"] == [{"agent": "claude", "label": "Semaine", "used": 95, "resets": d["quota"][0]["resets"]}]
        assert len(sent) == 1, "à la demande : sans notification"
        d["waiting"] = [{"name": "Atlas", "text": "Quel format ?"}]
        title, body = digest.text(d)
        assert title == "Résumé du jour" and body.startswith("1 chose t'attend · 1 conversation\n• Atlas : Quel format ?"), body
        # Contenu choisi seulement ; rien de neuf : rien d'envoyé, sauf demande contraire
        digest.configure({"parts": ["failed"]})
        n = len(digest.items())
        assert digest.make(now) is None and len(digest.items()) == n and len(sent) == 1
        digest.configure({"empty": True, "notify": False})
        assert digest.make(now + 9)["empty"] and len(sent) == 1
        # Arrêté à l'heure dite depuis longtemps : pas de résumé en retard, on passe au suivant
        n, due = len(digest.items()), digest.public()["next"]
        digest.tick(due + digest.LATE + 60)
        assert len(digest.items()) == n and digest.public()["next"] > due + digest.LATE
        for i in range(40):
            digest.make(now + 100 + i, tell=False)
        assert len(list((config.DATA_DIR / "resumes").glob("*.json"))) == digest.KEEP
    finally:
        usage.known = usage_known


def broken():
    """Un fichier abîmé ou une partie en panne n'arrête pas le reste."""
    routine._file().write_text("{abîmé")
    config.update(digest={"on": True, "time": 7, "days": "x", "tz": 3, "parts": 9}, backup_auto=[1])
    assert digest.settings()["time"] == "18:00" and autobackup.status()["on"] is False
    done, tick = [], autobackup.tick
    err, sys.stderr = sys.stderr, open(os.devnull, "w")
    digest_tick, digest.tick, autobackup.tick = digest.tick, done.append, lambda now: 1 / 0
    try:
        routine.tick(5)
    finally:
        sys.stderr, digest.tick, autobackup.tick = err, digest_tick, tick
    assert done == [5]


check("relais : résumé, conversation jointe hors de Git, conversation vide refusée", relay)
check("sauvegarde automatique : chiffrée, tournante, échec annoncé une fois, phrase jamais rendue", backups)
check("résumé du jour : à l'heure, une fois, contenu choisi, rien si désactivé", summary)
check("réglages abîmés et panne d'une partie : le reste continue", broken)
subprocess.run(["tmux", "-S", TMP.name + "/t.sock", "kill-server"], capture_output=True)
print("\nTout est OK" if not fails else f"\n{len(fails)} échec(s)")
sys.exit(bool(fails))
