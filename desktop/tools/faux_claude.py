#!/usr/bin/env python3
"""Imite Claude Code dans un terminal : fiche de session, conversation écrite au même endroit, et selon le message reçu une commande à
approuver (« commande »), un formulaire (« questions »), un plan (« plan ») ou une question sans choix lisible (« clavier »)."""
import json
import os
import re
import select
import subprocess
import sys
import termios
import time
import tty
import uuid
from pathlib import Path

A = sys.argv[1:]
HOME = Path(os.environ["HOME"]) / ".claude"
if "--output-format" in A:
    sys.stdin.read()
    print('{"type":"result","subtype":"success","is_error":false,"result":"relu, rien a dire","num_turns":1,"duration_ms":5}')
    sys.exit()

Q = [{"question": "Quel format pour l'export ?", "header": "Format", "multiSelect": False, "options": [{"label": "CSV", "description": "Lisible dans un tableur"}, {"label": "JSON", "description": "Pour un autre programme"}]},
     {"question": "Quelles colonnes garder ?", "header": "Colonnes", "multiSelect": True, "options": [{"label": "Date"}, {"label": "Client"}, {"label": "Total"}]}]
RULE = "─" * 70


class Claude:
    def __init__(self):
        self.sid = A[A.index("--resume") + 1] if "--resume" in A else str(uuid.uuid4())
        self.cwd = os.getcwd()
        self.file = HOME / "projects" / re.sub(r"[^A-Za-z0-9]", "-", self.cwd) / f"{self.sid}.jsonl"
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.card = HOME / "sessions" / f"{os.getpid()}.json"
        self.card.parent.mkdir(parents=True, exist_ok=True)
        self.where = subprocess.run(["tmux", "display-message", "-p", "-t", os.environ["TMUX_PANE"], "#S:#{window_id}.#{pane_id}"], capture_output=True, text=True).stdout.strip()
        self.started, self.mode, self.text, self.options, self.cur = int(time.time() * 1000), "idle", "", [], 0
        self.tab, self.many, self.one, self.free = 0, set(), None, ["", ""]

    def status(self, s):
        self.card.write_text(json.dumps({"pid": os.getpid(), "sessionId": self.sid, "startedAt": self.started, "statusUpdatedAt": int(time.time() * 1000), "tmux": self.where, "status": s}))

    def say(self, role, content):
        row = {"sessionId": self.sid, "cwd": self.cwd, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), "isSidechain": False, "version": "2.1.0",
               "type": role, "uuid": str(uuid.uuid4()), "message": {"role": role, "content": content}}
        if role == "user":
            row["origin"] = {"kind": "human"}
        else:
            row["message"]["model"] = "claude-opus-5-6"
        with open(self.file, "a") as f:
            f.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")

    def reply(self, text):
        self.say("assistant", [{"type": "text", "text": text}])
        self.mode = "idle"
        self.status("idle")

    def draw(self):
        mark = lambda on: "❯" if on else " "  # noqa: E731
        out = [RULE]
        if self.mode == "idle":
            out += [f"❯ {self.text}", RULE, "  ? for shortcuts"]
        elif self.mode == "menu":
            out += [" Bash command", "", "   rm -rf build && npm run build", "   Refait la version de production", "", " Do you want to proceed?"]
            out += [f" {mark(i == self.cur)} {i + 1}. {o}" for i, o in enumerate(self.options)]
        elif self.mode == "plan":
            out = ["   Ready to code?", "   # Plan", "  " + RULE, "   Would you like to proceed?", ""]
            out += [f"   {mark(i == self.cur)} {i + 1}. {o}" for i, o in enumerate(self.options)]
            out += ["        shift+tab to approve with this feedback", "", f"   ctrl+g to edit in Vim · ~/.claude/plans/essai-{self.sid}.md · esc to cancel"]
        elif self.mode == "keys":
            out += ["  Choisis une couleur avec les flèches", f"  {'[rouge]' if self.cur == 0 else ' rouge '}  {'[bleu]' if self.cur == 1 else ' bleu '}"]
        elif self.mode == "form":
            out += ["  Ask  Format   Colonnes   Submit", ""]
            if self.tab == 2:
                out += ["  Format:  …", "", f"  {mark(self.cur == 0)} 1. Submit answers", f"  {mark(self.cur == 1)} 2. Cancel"]
            else:
                q, multi = Q[self.tab], self.tab == 1
                out.append("  " + q["question"])
                for i, o in enumerate(q["options"]):
                    out += [f"  {mark(i == self.cur)} {i + 1}. " + (f"[{'✔' if i in self.many else ' '}] " if multi else "") + o["label"], "       " + o.get("description", "")]
                n = len(q["options"])
                out.append(f"  {mark(self.cur == n)} {n + 1}. " + (f"[{'✔' if self.free[1] else ' '}] " if multi else "") + (self.free[self.tab] or "Type something else"))
                out += ([f"  {mark(self.cur == n + 1)}    Next"] if multi else []) + ["", "  esc to cancel"]
        sys.stdout.write("\x1b[2J\x1b[H" + "\r\n".join(out))
        sys.stdout.flush()

    def ask(self, mode, options=()):
        self.mode, self.options, self.cur = mode, list(options), 0
        self.status("waiting")

    def receive(self, text):
        self.say("user", text)
        self.status("busy")
        self.mode = "busy"
        self.draw()
        time.sleep(9 if "longtemps" in text else 1.2)  # BlinkerCode n'annonce que les réponses qui ont pris plus de 8 s
        if "commande" in text:
            self.ask("menu", ["Yes", "Yes, allow all edits during this session", "No"])
        elif "questions" in text:
            d = Path(os.environ["BLINKERCODE_DATA"]) / "forms"
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{self.sid}.json").write_text(json.dumps({"id": "toolu_1", "input": {"questions": Q}}))
            self.tab, self.many, self.one, self.free = 0, set(), None, ["", ""]
            self.ask("form")
        elif "plan" in text:
            (HOME / "plans").mkdir(exist_ok=True)
            (HOME / "plans" / f"essai-{self.sid}.md").write_text("# Ajouter un export CSV\n\n1. Écrire `export.py`\n2. Tester les accents et les virgules\n3. Ajouter un bouton dans la page des commandes\n\n" + "Le fichier est écrit au fur et à mesure, pour ne pas garder toutes les commandes en mémoire. " * 6 + "\n")
            self.ask("plan", ["Yes, and use auto mode", "Yes, manually approve edits", "Tell Claude what to change"])
        elif "clavier" in text:
            self.ask("keys")
        else:
            self.reply(f"Reçu : {text}")

    def form_key(self, k):
        n = 1 if self.tab == 2 else len(Q[self.tab]["options"]) + self.tab  # dernière ligne
        own = self.tab < 2 and self.cur == len(Q[self.tab]["options"])
        if k in ("up", "down"):
            self.cur = max(0, min(n, self.cur + (1 if k == "down" else -1)))
        elif k in ("left", "right") and not own:
            self.tab, self.cur = max(0, min(2, self.tab + (1 if k == "right" else -1))), 0
        elif k == "\x15" and own:
            self.free[self.tab] = ""
        elif k == "\r":
            if self.tab == 2:
                self.reply(f"Réponses : {Q[0]['options'][self.one]['label'] if isinstance(self.one, int) else self.one} ; {', '.join(Q[1]['options'][i]['label'] for i in sorted(self.many))} {self.free[1]}".strip())
            elif self.tab == 0:
                self.one, self.tab, self.cur = self.free[0] if own else self.cur, 1, 0
            elif self.cur == n:
                self.tab, self.cur = 2, 0
        elif k == " " and self.tab == 1 and not own:
            self.many ^= {self.cur}
        elif own and len(k) == 1 and k.isprintable():
            self.free[self.tab] += k

    def key(self, k):
        if k == "esc":
            if self.mode != "idle":
                self.reply("Annulé.")
        elif self.mode == "form":
            self.form_key(k)
        elif self.mode in ("menu", "plan", "keys"):
            last = (len(self.options) or 2) - 1
            if k in ("up", "down"):
                self.cur = max(0, min(last, self.cur + (1 if k == "down" else -1)))
            elif k == "\r" and self.mode == "plan" and self.cur == 2:
                self.mode = "idle"
                self.status("idle")
            elif k == "\r":
                self.reply(f"Choix : {self.options[self.cur] if self.options else ['rouge', 'bleu'][self.cur]}")
        elif k == "\r":
            text, self.text = self.text, ""
            if text.strip() == "/exit":
                sys.exit()
            if text.strip():
                self.receive(text)
        elif k == "\n" or len(k) == 1 and k.isprintable():
            self.text += k

    def run(self):
        time.sleep(float(os.environ.get("FAUX_DEPART", "1.5")))
        self.status("idle")
        tty.setraw(0, termios.TCSANOW)
        names = {b"\x1b[A": "up", b"\x1b[B": "down", b"\x1b[C": "right", b"\x1b[D": "left", b"\x1bOA": "up", b"\x1bOB": "down", b"\x1bOC": "right", b"\x1bOD": "left"}
        self.draw()
        while True:
            data = os.read(0, 65536)
            while data[-1] >= 0x80 and select.select([0], [], [], 0.02)[0]:  # caractère coupé en deux
                data += os.read(0, 65536)
            while data:
                if data[:3] in names:
                    self.key(names[data[:3]])
                    data = data[3:]
                elif data[:1] == b"\x1b":
                    self.key("esc")
                    data = data[1:]
                elif data[:1] == b"\x03":
                    return
                else:
                    c = data.decode("utf-8", "replace")[0]
                    self.key(c)
                    data = data[len(c.encode()):]
            self.draw()


c = Claude()
try:
    c.run()
finally:
    c.card.unlink(missing_ok=True)
