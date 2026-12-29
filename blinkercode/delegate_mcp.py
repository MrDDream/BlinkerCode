#!/usr/bin/env python3
"""Serveur MCP (stdio) donné aux agents par BlinkerCode : demander qu'un autre agent fasse une sous-tâche.
Autonome (aucun import de BlinkerCode) : il tourne à côté de l'agent et parle à BlinkerCode par un socket local."""
import json
import os
import socket
import sys
import time

FILE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("BLINKERCODE_DELEGATE") or os.environ.get("HELMSHELL_DELEGATE", "")
DONE = {"done", "error", "refused", "expired"}


def ask(**msg):
    with open(FILE) as f:
        info = json.load(f)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(20)
    s.connect(info["socket"])
    s.sendall(json.dumps(dict(msg, who=info["who"], token=info["token"])).encode() + b"\n")
    out = json.loads(s.makefile().readline())
    s.close()
    if "id" not in out and out.get("error"):
        raise RuntimeError(out["error"])
    return out


def tools():
    try:
        names = ask(op="agents")["agents"]
    except Exception:  # noqa: BLE001 — pas de session BlinkerCode : aucun outil proposé
        return []
    if not names:
        return []
    return [
        {"name": "delegate_task",
         "description": "Ask the user to let another AI agent (" + ", ".join(names) + ") do a sub-task in this project. Use it "
                        "when the user asks for another AI, or for an independent review or a second opinion. Nothing runs until "
                        "the user approves. Returns an id: then call delegation_result. The other agent does not see this "
                        "conversation, so the prompt must be self-contained.",
         "inputSchema": {"type": "object", "required": ["agent", "prompt"], "additionalProperties": False, "properties": {
             "agent": {"type": "string", "enum": names},
             "prompt": {"type": "string", "description": "Complete instructions, with the relevant file paths."},
             "isolated": {"type": "boolean", "description": "Work on a separate copy (new Git branch from the last commit) "
                                                            "instead of the current folder."}}}},
        {"name": "delegation_result",
         "description": "Wait up to 50 seconds for a delegated task, then return its status and result. If it is still pending "
                        "(waiting for the user) or running, call it again or go on with other work.",
         "inputSchema": {"type": "object", "required": ["id"], "additionalProperties": False,
                         "properties": {"id": {"type": "string"}}}},
    ]


def call(name, args):
    if name == "delegate_task":
        d = ask(op="create", agent=args.get("agent"), prompt=args.get("prompt"), isolated=args.get("isolated") is True)
    elif name == "delegation_result":
        end = time.time() + 50
        while True:
            d = ask(op="get", id=args.get("id"))
            if d["status"] in DONE or time.time() > end:
                break
            time.sleep(2)
    else:
        raise RuntimeError("unknown tool")
    return json.dumps({k: d.get(k) for k in ("id", "status", "agent", "result", "error", "work_branch") if d.get(k)},
                      ensure_ascii=False)


def main():
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if "id" not in m:
            continue
        out = {"jsonrpc": "2.0", "id": m["id"]}
        method, p = m.get("method"), m.get("params") or {}
        if method == "initialize":
            out["result"] = {"protocolVersion": p.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}},
                             "serverInfo": {"name": "blinkercode", "version": "1"}}
        elif method == "tools/list":
            out["result"] = {"tools": tools()}
        elif method == "ping":
            out["result"] = {}
        elif method == "tools/call":
            try:
                out["result"] = {"content": [{"type": "text", "text": call(p.get("name"), p.get("arguments") or {})}]}
            except Exception as e:  # noqa: BLE001 — l'agent doit recevoir l'erreur, pas une coupure
                out["result"] = {"content": [{"type": "text", "text": str(e)}], "isError": True}
        else:
            out["error"] = {"code": -32601, "message": "method not found"}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
