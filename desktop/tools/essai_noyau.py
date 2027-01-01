#!/usr/bin/env python3
"""Le noyau face à un vrai BlinkerCode isolé : association, refus, révocation, session expirée, coupures, routes interdites, direct."""
import json
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isole import REPO, desktop, isolated  # noqa: E402

from blinkercode.mobile_routes import _API, _S  # noqa: E402

bad = []


def check(label, fn):
    t = time.time()
    try:
        fn()
        print(f"  ok   {label} ({time.time() - t:.1f} s)", flush=True)
    except Exception as e:  # noqa: BLE001
        bad.append(label)
        print(f"  ÉCHEC {label} : {type(e).__name__} {e}", flush=True)


def call(base, method, path, d=None, expect=200, body=None, headers=None, raw=False):
    h = {"X-BlinkerCode": "1", "Content-Type": "application/json", **(headers or {})}
    q = urllib.request.Request(base + path, body if body is not None else None if d is None else json.dumps(d).encode(), {k: v for k, v in h.items() if v is not None}, method=method)
    try:
        with urllib.request.urlopen(q, timeout=40) as r:
            code, out = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, out = e.code, e.read()
    assert code == expect, f"{method} {path} → {code}, attendu {expect} : {out[:200]}"
    return out if raw else json.loads(out or b"{}")


def main():
    # Même liste que la passerelle, dans le même ordre
    src = (Path(__file__).resolve().parent.parent / "core/src/routes.rs").read_text()
    ours = [(m, p.replace("{P}", _S)) for m, p in re.findall(r'^    \("([^"]+)", r"([^"]+)"\),$', src, re.M)]
    check("routes identiques à celles de la passerelle", lambda: (_ for _ in ()).throw(AssertionError(set(ours) ^ set(_API))) if ours != _API else None)

    with isolated() as s, desktop(s.tmp / "pc", s.tmp / "dist") as d:
        web = s.web
        slug = web.call("POST", "/api/projects", {"name": "Démo", "git": True})["slug"]

        def unpaired():
            assert call(d, "GET", "/app/state")["paired"] is False
            assert call(d, "GET", "/api/projects", expect=401)["code"] == "unpaired"
            assert call(d, "POST", "/app/link", {"link": "n'importe quoi"}, expect=400)["code"] == "link"
            assert call(d, "POST", "/app/link", {"link": s.link().replace("127.0.0.1", "1.2.3.4")}, expect=400)["code"] == "cleartext"
        check("sans serveur : rien ne part", unpaired)

        def refused():
            link = s.link()
            call(d, "POST", "/app/pair", {"link": link[:-2] + ("AA" if link[-2:] != "AA" else "BB"), "name": "x"}, expect=403)
            assert not call(d, "GET", "/app/state")["paired"] and not (s.tmp / "pc/sign.key").exists()
            call(d, "POST", "/app/pair", {"link": link, "name": "Bureau <b>"})
            dev = s.devices()[0]
            assert dev["status"] == "pending" and dev["code"] == call(d, "GET", "/app/state")["code"], dev
            assert call(d, "GET", "/api/projects", expect=401)["code"] == "pending"
            assert call(d, "POST", "/app/approved", {})["approved"] is False
            web.call("POST", f"/api/devices/{dev['id']}/refuse", {})
            assert call(d, "POST", "/app/approved", {}, expect=401)["code"] == "gone"
            assert not (s.tmp / "pc/shared.key").exists() and call(d, "GET", "/app/state")["paired"] is False
            assert not call(d, "GET", "/app/state")["paired"]
        check("lien faux, attente, refus dans BlinkerCode", refused)

        def paired():
            call(d, "POST", "/app/pair", {"link": s.link(), "name": "Bureau d'Alex"})
            dev = s.devices()[0]
            assert (dev["name"], dev["model"]) == ("Bureau d'Alex", "Windows 11"), dev
            web.call("POST", f"/api/devices/{dev['id']}/approve", {})
            assert call(d, "POST", "/app/approved", {})["approved"] is True
            assert call(d, "GET", "/api/projects")[0]["slug"] == slug
            for f in ("sign.key", "shared.key", "settings.json"):
                assert (s.tmp / "pc" / f).stat().st_mode & 0o777 == 0o600, f
            text = call(d, "GET", "/app/diagnostic")["text"]
            assert "127.0.0.1" not in text and str(s.gport) not in text and dev["id"] not in text and "paired" in text, text
        check("association et validation", paired)

        def closed():
            for m, p in (("GET", "/api/settings"), ("PUT", "/api/settings"), ("POST", "/api/term"), ("GET", "/api/devices"), ("GET", "/api/projects/../settings"),
                         ("GET", "/api/projects/%2e%2e/chat"), ("DELETE", "/api/me"), ("POST", "/api/me"), ("GET", "/api/me/x"), ("DELETE", f"/api/projects/{slug}")):
                assert call(d, m, p, {} if m != "GET" else None, expect=404)["code"] == "closed", p
            call(d, "POST", "/app/inconnu", {}, expect=404)
        check("routes que la passerelle n'ouvre pas", closed)

        def foreign():
            for h in ({"X-BlinkerCode": None}, {"Origin": "http://site.localhost"}, {"Origin": "null"}):
                call(d, "POST", "/app/unpair", {}, expect=403, headers=h, raw=True)
            call(d, "GET", "/api/projects", expect=403, headers={"Origin": "null"}, raw=True)
            assert call(d, "GET", "/app/state", headers={"Origin": d})["paired"]
            for u in ("file:///etc/passwd", "javascript:alert(1)", "ms-settings:", "", "http://"):
                call(d, "POST", "/app/browse", {"url": u}, expect=400, raw=True)
            call(d, "POST", "/app/browse", {"url": "https://example.com/a?b=c"})
            assert (s.tmp / "pc/host.log").read_text() == "browse https://example.com/a?b=c\n"
        check("une autre page n'obtient rien, et seules les adresses web s'ouvrent", foreign)

        def data():
            f = call(d, "POST", f"/api/projects/{slug}/attachments", {"name": "é ü.txt", "size": 1_200_000})
            blob = bytes(range(256)) * 4688
            blob = blob[:1_200_000]
            for off in (0, 900_000):
                call(d, "PUT", f"/api/attachments/{f['id']}?offset={off}", body=blob[off:off + 900_000], headers={"Content-Type": "application/octet-stream"})
            assert call(d, "GET", f"/api/attachments/{f['id']}", raw=True) == blob
            call(d, "PUT", "/api/personal", {"pins": [], "snippets": ["l'été & « ça »"]})
            assert "ça" in call(d, "GET", "/api/personal")["snippets"][0]
            assert call(d, "GET", "/api/search?q=" + "d%C3%A9mo%20%26%20%2B") is not None
        check("fichier en deux morceaux, accents, adresse avec signes", data)

        def inert():
            s.rights("files")
            folder = s.tmp / "projets" / slug
            for name, text in (("mal.js", "window.__piege = 1"), ("mal.css", "*{}"), ("mal.html", "<script>1</script>"), ("mal.mjs", "1")):
                (folder / name).write_text(text)
                with urllib.request.urlopen(f"{d}/api/projects/{slug}/file?raw=1&path={name}", timeout=20) as r:
                    kind, csp = r.headers["Content-Type"], r.headers["Content-Security-Policy"]
                    assert r.read().decode() == text and r.headers["X-Content-Type-Options"] == "nosniff" and "sandbox" in csp and "default-src 'none'" in csp, csp
                    assert "script" not in kind and "css" not in kind, (name, kind)
                (folder / name).unlink()
            s.rights()
        check("fichier d'un projet : jamais un script ni un style de l'application", inert)

        def account():
            web.call("PUT", "/api/settings", {"display_name": "Alex Martin"})
            assert call(d, "GET", "/api/me") == {"user": "Alex Martin", "avatar": 0}
            call(d, "GET", "/api/me/avatar", expect=404)
            (s.tmp / "data/photo-profil").write_bytes(b"\x89PNG\r\n\x1a\nx")
            assert call(d, "GET", "/api/me")["avatar"] > 0 and call(d, "GET", "/api/me/avatar", raw=True).endswith(b"x")
            raw = {"Content-Type": "application/octet-stream"}
            assert call(d, "PUT", "/api/me", {"display_name": " Zoé\n<b> ", "new_password": "pirate-pirate", "projects_root": "/"}) ["user"] == "Zoé <b>"
            assert call(d, "PUT", "/api/me/avatar", body=b"\xff\xd8\xffy", headers=raw)["avatar"] and call(d, "GET", "/api/me/avatar", raw=True) == b"\xff\xd8\xffy"
            call(d, "PUT", "/api/me/avatar", body=b"<svg onload=alert(1)>", headers=raw, expect=400)
            assert call(d, "DELETE", "/api/me/avatar") == {"avatar": 0} and web.call("GET", "/api/settings")["projects_root"] != "/"
        check("nom et photo du compte, rien d'autre", account)

        def save():
            f, out = call(d, "POST", f"/api/projects/{slug}/attachments", {"name": "note.txt", "size": 3}), s.tmp / "pc/Telechargements"
            u = f"/api/attachments/{f['id']}"
            call(d, "POST", "/app/save", {"url": u, "name": "incomplet.txt"}, expect=404)
            call(d, "PUT", u + "?offset=0", body=b"abc", headers={"Content-Type": "application/octet-stream"})
            got = [call(d, "POST", "/app/save", {"url": u + "?download=1", "name": n}) for n in ("note.txt", "note.txt", "../../../evil.txt", "C:\\Windows\\x.exe", "CON", "")]
            assert [g["name"] for g in got] == ["note.txt", "note (2).txt", "_.._.._evil.txt", "C__Windows_x.exe", "_CON", "fichier"], got
            assert sorted(x.name for x in out.iterdir()) == sorted(g["name"] for g in got) and all(x.read_bytes() == b"abc" for x in out.iterdir())
            for bad_url in ("https://example.com/a", "/app/state", "/api/settings", "//example.com/api/x", "/api/projects/%2e%2e/chat", ""):
                call(d, "POST", "/app/save", {"url": bad_url, "name": "x"}, expect=404)
            call(d, "POST", "/app/reveal", {"id": got[1]["id"]})
            assert (s.tmp / "pc/host.log").read_text().endswith("reveal note (2).txt\n")
            for n in (99, -1, "../x", None):
                call(d, "POST", "/app/reveal", {"id": n}, expect=404)
        check("fichier enregistré : nom nettoyé, jamais remplacé, seulement depuis BlinkerCode", save)

        def live():
            a = call(d, "GET", "/app/live?after=0")
            for _i in range(20):
                if a["link"] == "up" and a["state"]:
                    break
                a = call(d, "GET", f"/app/live?after={a['v']}")
            assert a["link"] == "up" and "repos" in a["state"], a
            t = time.time()
            threading.Timer(0.5, lambda: web.call("POST", f"/api/projects/{slug}/claude/repo/open", {"mode": "default"})).start()
            while not a["state"]["repos"]:
                a = call(d, "GET", f"/app/live?after={a['v']}")
                assert time.time() - t < 15, "session jamais annoncée"
            assert a["state"]["repos"][0]["slug"] == slug
        check("état en direct", live)

        def cut():
            s.gw.terminate()
            s.gw.wait()
            assert call(d, "GET", "/api/projects", expect=503)["code"] == "offline"
            a = call(d, "GET", "/app/live?after=0")
            t = time.time()
            while a["link"] != "down":
                a = call(d, "GET", f"/app/live?after={a['v']}")
                assert time.time() - t < 30, a["link"]
            assert str(s.gport) not in a["why"] and "127.0.0.1" not in a["why"], a["why"]
            s.start_gateway()
            assert call(d, "GET", "/api/projects")[0]["slug"] == slug
            while a["link"] != "up":
                a = call(d, "GET", f"/app/live?after={a['v']}")
                assert time.time() - t < 60, a["link"]
        check("passerelle coupée puis revenue", cut)

        def restarted():
            s.srv.terminate()
            s.srv.wait()
            s.start_server()   # ses sessions étaient en mémoire : la nôtre n'existe plus
            assert call(d, "GET", "/api/projects")[0]["slug"] == slug
        check("serveur redémarré : session rouverte sans rien demander", restarted)

        def revoked():
            s.web.call("POST", "/api/login", {"password": "x"}, expect=403)
            dev = s.devices()[0]
            s.web.call("DELETE", f"/api/devices/{dev['id']}")
            assert call(d, "GET", "/api/projects", expect=401)["code"] == "gone"
            assert not (s.tmp / "pc/shared.key").exists() and call(d, "GET", "/app/state")["paired"] is False
        check("révocation prouvée par le serveur", revoked)

        def unpair():
            call(d, "POST", "/app/pair", {"link": s.link(), "name": "Encore"})
            s.web.call("POST", f"/api/devices/{s.devices()[0]['id']}/approve", {})
            call(d, "POST", "/app/approved", {})
            assert call(d, "POST", "/app/unpair", {})["told"] is True and s.devices() == []
            assert not (s.tmp / "pc/shared.key").exists() and call(d, "GET", "/app/state")["server"] == ""
        check("dissociation : retiré des deux côtés", unpair)

        def redirect():
            hits = []

            class H(BaseHTTPRequestHandler):
                def do_POST(self):
                    hits.append(self.path)
                    self.send_response(302 if "vole" not in self.path else 200)
                    self.send_header("Location", "/vole")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                def log_message(self, *a): pass
            h = ThreadingHTTPServer(("127.0.0.1", 0), H)
            threading.Thread(target=h.serve_forever, daemon=True).start()
            call(d, "POST", "/app/pair", {"link": s.link().replace(str(s.gport), str(h.server_port)), "name": "x"}, expect=502)
            h.shutdown()
            assert hits == ["/m/pair"], hits
        check("redirection jamais suivie", redirect)

    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
