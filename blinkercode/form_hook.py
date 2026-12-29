#!/usr/bin/env python3
"""Appelé par Claude Code (PreToolUse) juste avant d'afficher un formulaire : garde les questions pour BlinkerCode, qui les
présente dans l'application et sur le web. N'affiche rien et ne bloque jamais Claude.
Bibliothèque standard uniquement : il tourne sur l'hôte, en dehors de BlinkerCode."""
import json
import os
import sys
import time
from pathlib import Path

_BASE = Path.home() / ".config"
_OLD = (_BASE / "helmshell" / "config.json").exists() and not (_BASE / "blinkercode" / "config.json").exists()  # voir legacy.py
DIR = Path(os.environ.get("BLINKERCODE_DATA") or _BASE / ("helmshell" if _OLD else "blinkercode")) / "forms"


def main():
    try:
        d = json.load(sys.stdin)
        sid = "".join(c for c in str(d.get("session_id") or "") if c.isalnum() or c == "-")[:80]
        if not sid or d.get("tool_name") != "AskUserQuestion":
            return
        DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        for f in DIR.glob("*.json"):
            if time.time() - f.stat().st_mtime > 86400:
                f.unlink(missing_ok=True)
        tmp = DIR / f"{sid}.tmp"
        tmp.write_text(json.dumps({"id": d.get("tool_use_id") or str(time.time()), "input": d.get("tool_input")}, ensure_ascii=False))
        os.replace(tmp, DIR / f"{sid}.json")
    except (OSError, ValueError, AttributeError):
        pass


if __name__ == "__main__":
    main()
