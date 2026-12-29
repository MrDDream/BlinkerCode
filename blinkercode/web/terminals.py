"""Routes : terminaux."""
import base64
import time

from .. import agents, terminal
from .routing import route


# Terminal
@route("POST", r"/api/term")
def r_term_open(req, m):
    d = req.json()
    target = d.get("target", "server")
    name = d.get("name")
    if target == "new":
        name, target = terminal.new_session(d.get("slug") or None), "session"
    agent = agents.get(d.get("agent") or "claude").id
    t = terminal.open_term(target, d.get("slug"), d.get("cols"), d.get("rows"), name, d.get("branch") or None, agent)
    return {"id": t.id, "title": t.title, "name": name or t.title}


@route("GET", r"/api/terminals")
def r_terminals(req, m):
    return terminal.list_sessions()


@route("DELETE", r"/api/terminals/(?P<name>[\w.@-]+)")
def r_terminal_kill(req, m):
    terminal.kill_session(m["name"])
    return {"ok": True}


@route("POST", r"/api/term/(?P<id>[\w-]+)/input")
def r_term_input(req, m):
    terminal.get(m["id"]).write(req.json().get("data", ""))
    return {"ok": True}


@route("POST", r"/api/term/(?P<id>[\w-]+)/resize")
def r_term_resize(req, m):
    d = req.json()
    terminal.get(m["id"]).resize(d.get("cols"), d.get("rows"))
    return {"ok": True}


@route("DELETE", r"/api/term/(?P<id>[\w-]+)")
def r_term_close(req, m):
    terminal.close(m["id"])
    return {"ok": True}


@route("GET", r"/api/term/(?P<id>[\w-]+)/stream")
def r_term_stream(req, m):
    t = terminal.get(m["id"])
    req.send_response(200)
    req.send_header("Content-Type", "text/event-stream")
    req.send_header("Cache-Control", "no-cache")
    req.send_header("X-Accel-Buffering", "no")
    req.send_header("Connection", "close")
    req.end_headers()
    req.close_connection = True
    last = req.headers.get("Last-Event-ID")
    pos = int(last) if last and last.isdigit() else None
    t.clients += 1
    try:
        while True:
            data, pos, closed = t.read_from(pos)
            if not req.still_allowed():
                break
            if data:
                req.wfile.write(f"id: {pos}\ndata: {base64.b64encode(data).decode()}\n\n".encode())
            else:
                req.wfile.write(b": ping\n\n")
            if closed:
                req.wfile.write(b"event: exit\ndata: fin\n\n")
                req.wfile.flush()
                break
            req.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        t.clients -= 1
        t.last_client = time.time()
    return Ellipsis
