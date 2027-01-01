#!/usr/bin/env python3
"""L'administration directe vue du client : lien, certificat vérifié, droits, retour par la passerelle, révocation."""
import base64
import contextlib
import http.server
import json
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from essai_noyau import bad, call, check  # noqa: E402
from isole import ALL, PASSWORD, desktop, isolated  # noqa: E402


class Liar(http.server.BaseHTTPRequestHandler):
    """Placé devant la passerelle : il relaie tout, sauf l'annonce de l'administration, qu'il change."""
    to, change, seen = "", None, 0

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if self.command == "POST" else None
        q = urllib.request.Request(self.to + self.path, body, {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection")}, method=self.command)
        try:
            with urllib.request.urlopen(q, timeout=40) as r:
                code, out = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, out = e.code, e.read()
        if self.path.endswith("/session") and b'"admin"' in out:
            d = json.loads(out)
            Liar.seen += 1
            Liar.change(d["admin"])
            out = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)
    do_GET = do_POST

    def log_message(self, *a):
        pass


def direct():
    with isolated() as s, desktop(s.tmp / "pc", s.tmp / "dist") as d:
        web = s.web
        slug = web.call("POST", "/api/projects", {"name": "Démo", "git": True})["slug"]
        s.admin()
        state = lambda: call(d, "GET", "/app/state")
        only = lambda: next(x for x in s.devices() if x["name"] == "Bureau")

        def fake():
            link = s.desk_link()
            fp = link.rsplit("fp=", 1)[1]
            assert call(d, "POST", "/app/link", {"link": link}) == {"server": f"https://127.0.0.1:{s.dport}/", "gate": False, "cleartext": False, "admin": True, "alone": True}
            assert call(d, "POST", "/app/link", {"link": link.replace("127.0.0.1", "192.168.1.9")})["alone"] is False
            assert call(d, "POST", "/app/pair", {"link": link.replace(fp, "ab" * 32), "name": "Bureau"}, expect=503)["code"] == "offline"
            for a, b in (("127.0.0.1", "8.8.8.8"), ("https", "http"), (fp, fp[2:])):
                assert call(d, "POST", "/app/link", {"link": link.replace(a, b)}, expect=400)["code"] in ("link", "cleartext"), b
            assert s.devices() == [] and not state()["paired"]
        check("mauvais certificat, adresse d'Internet, sans chiffrement : rien n'est envoyé", fake)

        def far():
            """PC hors du réseau : l'entrée directe ne répond pas, le domaine du lien prend le relais."""
            gate = urllib.parse.quote(s.base, safe="")
            link = s.desk_link("files", "edit").replace("desk?", f"desk?gate={gate}&").replace(str(s.dport), "1")
            assert call(d, "POST", "/app/link", {"link": link})["server"] == s.base + "/"
            call(d, "POST", "/app/pair", {"link": link, "name": "Bureau"})
            assert only()["code"] == state()["code"] and only()["desk"] and state()["server"] == s.base + "/", state()
            web.call("POST", f"/api/devices/{only()['id']}/approve", {})
            assert call(d, "POST", "/app/approved", {})["approved"] is True
            call(d, "GET", "/api/projects")
            x = state()  # l'adresse directe, apprise par la passerelle, sert aussitôt ; le domaine reste celle qu'on montre
            assert x["way"] == "desk" and x["server"] == s.base + "/" and str(s.dport) in x["direct"], x
            call(d, "POST", "/app/unpair")
            assert s.devices() == []
        check("lien avec le domaine, hors du réseau : association par la passerelle", far)

        def paired():
            link = s.desk_link("files", "edit").replace("url=", "url=https%3A%2F%2F127.0.0.1%3A1&url=", 1)  # première adresse morte
            call(d, "POST", "/app/pair", {"link": link, "name": "Bureau"})
            dev = only()
            assert dev["desk"] and dev["code"] == state()["code"], dev
            assert call(d, "POST", "/app/approved", {})["approved"] is False
            web.call("POST", f"/api/devices/{dev['id']}/approve", {})
            assert call(d, "POST", "/app/approved", {})["approved"] is True
            x = state()
            assert (x["way"], x["desk"], x["gateway"], x["server"]) == ("desk", True, True, s.base + "/") and str(s.dport) in x["direct"], x
            assert call(d, "GET", "/api/device")["rights"] == ["files", "edit"]
            assert "droit" in call(d, "GET", "/api/settings", expect=403)["error"]
            text = call(d, "GET", "/app/diagnostic")["text"]
            assert "127.0.0.1" not in text and str(s.dport) not in text and "desk" in text, text
        check("association par la deuxième adresse, droits du lien", paired)

        def settings():
            web.call("PUT", f"/api/devices/{only()['id']}/rights", {"rights": list(ALL), "password": PASSWORD})
            assert call(d, "GET", "/api/settings")["projects_root"] and call(d, "GET", "/api/device")["rights"] == list(ALL)
            call(d, "PUT", f"/api/projects/{slug}/file?path=b.txt", {"content": "du PC"})
            assert call(d, "POST", "/api/2fa/setup", {"password": "faux"}, expect=403)
            assert call(d, "GET", "/api/projects/../settings", expect=404)["code"] == "closed"
            a = call(d, "GET", "/app/live?after=0")
            for _i in range(20):
                if a["link"] == "up" and a["state"]:
                    break
                a = call(d, "GET", f"/app/live?after={a['v']}")
            assert a["link"] == "up", a
        check("droit ajouté sur le serveur : réglages, fichiers et direct par l'administration", settings)

        def away():
            s.admin(False)
            assert call(d, "GET", "/api/projects")[0]["slug"] == slug and state()["way"] == "gate"
            assert call(d, "GET", "/api/settings", expect=404)["code"] == "closed"
            s.admin()
            t = time.time()
            while state()["way"] != "desk":
                call(d, "GET", "/api/projects")
                assert time.time() - t < 65, "ne revient pas à l'administration"
                time.sleep(1)
            assert call(d, "GET", "/api/settings")
        check("hors du réseau : passerelle, droits du téléphone ; puis retour seul à l'administration", away)

        def imposter():
            s.srv.terminate()
            s.srv.wait()
            s.gw.terminate()
            s.gw.wait()
            shutil.rmtree(s.tmp / "data/desk")       # même adresse, autre certificat, et rien pour le confirmer
            s.start_server()
            assert call(d, "GET", "/api/projects", expect=503)["code"] == "offline"
            s.start_gateway()                        # la passerelle joint le vrai serveur : il annonce son certificat, signé avec la clé de ce PC
            t = time.time()
            while state()["way"] != "desk":
                with contextlib.suppress(AssertionError):
                    call(d, "GET", "/api/projects")
                assert time.time() - t < 65, state()
                time.sleep(.5)
            assert call(d, "GET", "/api/settings")
        check("autre certificat : jamais utilisé, sauf annoncé et signé par le serveur", imposter)

        def again():
            old = only()["id"]
            call(d, "POST", "/app/pair", {"link": s.desk_link().replace(str(s.dport), "1"), "name": "Bureau"}, expect=503)
            assert state()["paired"] and call(d, "GET", "/api/projects"), "association perdue pour un lien qui ne mène nulle part"
            call(d, "POST", "/app/pair", {"link": s.desk_link(), "name": "Bureau"})
            assert [x["id"] for x in s.devices()] == [only()["id"]] and only()["id"] != old, "ancien appareil resté"
            web.call("POST", f"/api/devices/{only()['id']}/approve", {})
            assert call(d, "POST", "/app/approved", {})["approved"] and state()["way"] == "desk"
        check("déjà relié : nouveau lien, l'ancien appareil est retiré", again)

        def closed_web():
            assert call(d, "PUT", "/api/desk/web", {"on": False, "password": PASSWORD})
            assert call(d, "GET", "/api/settings")
            call(d, "PUT", "/api/desk/web", {"on": True, "password": PASSWORD})
        check("page web fermée et rouverte depuis le PC", closed_web)

        def revoked():
            time.sleep(1)
            web.call("DELETE", f"/api/devices/{only()['id']}")
            assert call(d, "GET", "/api/projects", expect=401)["code"] == "gone"
            x = state()
            assert not x["paired"] and not x["desk"] and not (s.tmp / "pc/shared.key").exists(), x
        check("révocation : tout est oublié", revoked)


def given():
    with isolated() as s, desktop(s.tmp / "pc", s.tmp / "dist") as d:
        web = s.web
        slug = web.call("POST", "/api/projects", {"name": "Démo", "git": True})["slug"]
        state = lambda: call(d, "GET", "/app/state")
        only = lambda: s.devices()[0]

        def promoted():
            call(d, "POST", "/app/pair", {"link": s.link(), "name": "Bureau"})
            web.call("POST", f"/api/devices/{only()['id']}/approve", {})
            call(d, "POST", "/app/approved", {})
            assert call(d, "GET", "/api/projects") and state()["way"] == "gate" and not state()["desk"]
            s.admin()
            ident, code = only()["id"], state()["code"]
            web.call("PUT", f"/api/devices/{ident}/rights", {"rights": list(ALL), "password": PASSWORD})
            t = time.time()
            while state()["way"] != "desk":
                call(d, "GET", "/api/projects")
                assert time.time() - t < 20, state()
                time.sleep(.3)
            assert only()["id"] == ident and state()["code"] == code and state()["desk"]
            assert call(d, "GET", "/api/device")["rights"] == list(ALL) and call(d, "GET", "/api/settings")["projects_root"]
        check("PC relié comme un téléphone : les droits donnés sur le serveur arrivent seuls", promoted)

        def terminal():
            i = call(d, "POST", "/api/term", {"target": "server", "cols": 80, "rows": 24})
            ident, after, got, t = i["id"], 0, b"", time.time()
            call(d, "POST", f"/api/term/{ident}/input", {"data": "echo a$((40+2))b\r"})
            while b"a42b" not in got:
                r = call(d, "GET", f"/app/term?id={ident}&after={after}")
                after = r["v"]
                got += b"".join(base64.b64decode(x) for x in r["data"])
                assert not r["end"] and time.time() - t < 15, (r, got)
            assert call(d, "GET", "/app/term?id=inconnu&after=5", expect=404)["code"] == "closed"
            call(d, "POST", f"/api/term/{ident}/input", {"data": "exit\r"})
            while not r["end"]:
                r = call(d, "GET", f"/app/term?id={ident}&after={after}")
                after = r["v"]
                assert time.time() - t < 25, r
        check("terminal : saisie, réponse, fin", terminal)

        def back():
            web.call("PUT", f"/api/devices/{only()['id']}/rights", {"rights": ["files"], "password": PASSWORD})
            time.sleep(.5)
            assert call(d, "GET", "/api/projects")
            assert call(d, "GET", "/api/settings", expect=404 if state()["way"] == "gate" else 403)
        check("droits retirés : plus de réglages", back)


def forged():
    with isolated() as s, desktop(s.tmp / "pc", s.tmp / "dist") as d:
        Liar.to = s.base
        prox = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Liar)
        threading.Thread(target=prox.serve_forever, daemon=True).start()
        state = lambda: call(d, "GET", "/app/state")
        s.web.call("PUT", "/api/devices", {"enabled": True, "url": f"http://127.0.0.1:{prox.server_port}"})
        s.admin()

        def lies():
            call(d, "POST", "/app/pair", {"link": s.link(), "name": "Bureau"})
            ident = s.devices()[0]["id"]
            s.web.call("POST", f"/api/devices/{ident}/approve", {})
            for n, change in enumerate((lambda a: a.update(fp="ab" * 32), lambda a: a["desk"].insert(0, "https://127.0.0.1:1/"), lambda a: a.update(mac="0" * 64), lambda a: a.pop("mac"))):
                Liar.change, before = change, Liar.seen
                # Chaque changement de droits rouvre une session, donc une annonce
                s.web.call("PUT", f"/api/devices/{ident}/rights", {"rights": list(ALL)[:5 - n % 2], "password": PASSWORD})
                t = time.time()
                while Liar.seen == before:
                    with contextlib.suppress(AssertionError):
                        call(d, "GET", "/api/projects")
                    assert time.time() - t < 15, "aucune annonce"
                    time.sleep(.3)
                call(d, "GET", "/api/projects")
                assert state()["way"] == "gate" and not state()["desk"], (n, state())
        check("annonce changée en route (empreinte, adresse, signature) : ignorée", lies)
        prox.shutdown()


def main():
    parts = {"1": direct, "2": given, "3": forged}
    for n in sys.argv[1:] or parts:
        parts[n]()

    print("Tout passe." if not bad else f"{len(bad)} échec(s)")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
