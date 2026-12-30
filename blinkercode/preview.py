"""Aperçu du site d'un projet : son serveur de développement (ou son dossier de fichiers) affiché à travers BlinkerCode.

Aucun port n'est ouvert : la page passe par l'adresse de BlinkerCode et par un relais local (preview_relay.py).
Le code du projet n'est pas digne de confiance : chaque réponse porte « CSP: sandbox », donc la page vit dans une origine
à part, sans les cookies ni l'accès de BlinkerCode. Son droit de passage est un jeton au hasard, propre à cet aperçu.

Deux adresses pour la même chose : `/produits?apercu=JETON` pour les pages (le site voit son vrai chemin) et
`/apercu/JETON/…` pour ce que la page charge."""
import http.client
import json
import mimetypes
import os
import re
import secrets
import select
import shlex
import shutil
import socket
import threading
import time
import urllib.parse
import zlib
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

from . import config, desk, projects
from .i18n import _
from .util import ApiError, run, tmux_cmd

PARAM = "apercu"
PREFIX = "/apercu/"
SESSION = "_apercu"
SCRIPT = Path(__file__).resolve().parent / "preview_relay.py"
TTL, MAX_OPEN, RECHECK = 8 * 3600, 30, 15
MAX_BODY, MAX_TEXT, MAX_PHONE = 100 * 1024 * 1024, 20 * 1024 * 1024, 25 * 1024 * 1024
FOLDERS = ("dist", "build", "out", "_site", "public", "site", "docs", "")
SANDBOX = "sandbox allow-scripts allow-forms allow-popups allow-modals allow-downloads; frame-ancestors 'self'"
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade", "content-length"}
# Remplacés par ceux de BlinkerCode, ou sans effet possible ici
DROP = HOP | {"set-cookie", "content-security-policy", "content-security-policy-report-only", "x-frame-options", "referrer-policy", "location",
              "strict-transport-security", "content-encoding", "clear-site-data", "service-worker-allowed", "date", "server", "refresh", "link"}
_open, _lock = {}, threading.RLock()


# --- relais -------------------------------------------------------------------
def _dir():
    d = config.DATA_DIR / "apercu"
    d.mkdir(parents=True, exist_ok=True)
    d.chmod(0o700)
    return d


def _dial():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(10)
    try:
        s.connect(str(_dir() / "relais.sock"))
        return s
    except OSError:
        s.close()
        return None


def _relay():
    """Connexion au relais, lancé dans le tmux de la machine s'il ne tourne pas."""
    s = _dial()
    if s:
        return s
    with _lock:
        s = _dial()
        if s:
            return s
        script = _dir() / SCRIPT.name  # copie : le conteneur et la machine ne voient pas forcément le même dossier d'installation
        shutil.copyfile(SCRIPT, script)
        run(tmux_cmd("kill-session", "-t", "=" + SESSION), timeout=10)
        cmd = f"exec python3 -I {shlex.quote(str(script))} {shlex.quote(str(_dir() / 'relais.sock'))}"
        code, out = run(tmux_cmd("new-session", "-d", "-s", SESSION, "bash", "-lc", cmd), timeout=15)
        if code != 0:
            raise ApiError(_("Impossible de lancer l'aperçu : {error}", error=out), 502)
        for _i in range(50):
            time.sleep(0.1)
            s = _dial()
            if s:
                return s
    raise ApiError(_("Impossible de lancer l'aperçu : {error}", error="python3 ?"), 502)


def _tunnel(port):
    s = _relay()
    s.sendall(f"PORT {port}\n".encode())
    if s.recv(1) != b"+":
        s.close()
        raise ApiError(_("Rien ne répond sur le port {port} : le site est-il lancé ?", port=port), 502)
    s.settimeout(120)
    return s


def _ports():
    with _relay() as s:
        s.sendall(b"LISTE\n")
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    return json.loads(data or b"[]")


# --- aperçus ouverts ------------------------------------------------------------
def sources(slug):
    """Ce qui peut être affiché : les serveurs lancés depuis le dossier du projet, les autres, et ses pages toutes faites."""
    p = projects.project_dir(slug).resolve()
    error, here, others = "", [], []
    try:
        for x in _ports():
            cwd = Path(x["cwd"])
            (here if cwd == p or p in cwd.parents else others).append({"port": x["port"], "cmd": x["cmd"]})
    except (ApiError, OSError, ValueError) as e:
        error = str(e)
    folders = [f or "." for f in FOLDERS if (p / f / "index.html").is_file()]
    return {"here": here, "others": others, "folders": folders, "error": error}


def _login():
    return config.get("secret"), config.get("session_epoch")


def start(slug, port=None, folder=None):
    p = projects.project_dir(slug).resolve()
    x = {"slug": slug, "port": None, "root": None, "cookies": {}, "used": time.time(), "secret": _login()}
    if folder is not None:
        if folder not in [f or "." for f in FOLDERS] or not (p / folder / "index.html").is_file():
            raise ApiError(_("Ce dossier n'a pas de page index.html"), 404)
        x["root"] = (p / folder).resolve()
        if x["root"] != p and p not in x["root"].parents:
            raise ApiError(_("Ce dossier n'a pas de page index.html"), 404)
    else:
        if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
            raise ApiError(_("Port invalide"))
        _tunnel(port).close()
        x["port"] = port
    with _lock:
        now = time.time()
        for k in [k for k, v in _open.items() if now - v["used"] > TTL]:
            del _open[k]
        while len(_open) >= MAX_OPEN:
            del _open[min(_open, key=lambda k: _open[k]["used"])]
        token = secrets.token_urlsafe(24)
        _open[token] = x
    return {"url": f"/?{PARAM}={token}"}


def start_phone(slug, port=None, folder=None):
    """Aperçu lu par l'application (page()). Seulement un serveur lancé depuis ce projet, pas les autres services de la machine."""
    if folder is None and not _ours(slug, port):
        raise ApiError(_("Ce site n'est pas lancé depuis ce projet"), 403)
    token = start(slug, port, folder)["url"].partition("=")[2]
    _open[token]["phone"] = True
    return {"token": token}


def _ours(slug, port):
    """Le port est-il celui d'un serveur lancé depuis ce projet ? Jamais BlinkerCode lui-même, même lancé depuis un projet."""
    return port not in (int(os.environ.get("BLINKERCODE_PORT") or 8787), desk.port()) and port in [x["port"] for x in sources(slug)["here"]]


def close_phones():
    with _lock:
        for k in [k for k, v in _open.items() if v.get("phone")]:
            del _open[k]


def _find(token):
    x = _open.get(token)
    # Mot de passe changé ou appareils déconnectés : tout ce qui était ouvert se ferme, comme les sessions
    if not x or time.time() - x["used"] > TTL or x["secret"] != _login():
        return None
    x["used"] = time.time()
    return x


# --- requêtes -------------------------------------------------------------------
def split(raw):
    """(jeton, chemin et paramètres d'origine, page ?) si l'adresse est celle d'un aperçu, sinon None."""
    path, _s, query = raw.partition("?")
    if path.startswith(PREFIX):
        token, _s, rest = path[len(PREFIX):].partition("/")
        return token, "/" + rest + ("?" + query if query else ""), False
    if PARAM + "=" not in query:
        return None
    keep, token = [], None
    for part in query.split("&"):
        if part.startswith(PARAM + "="):
            token = part[len(PARAM) + 1:]
        else:
            keep.append(part)
    return (token, path + ("?" + "&".join(keep) if keep else ""), True) if token is not None else None


def serve(req, method):
    """Répond si l'adresse est celle d'un aperçu ; renvoie False sinon."""
    hit = split(req.path)
    if not hit:
        return False
    token, target, page = hit
    x = _find(token)
    try:
        if not x or x.get("phone"):
            raise ApiError(_("Cet aperçu est fermé : rouvre-le depuis BlinkerCode"), 404)
        if method == "OPTIONS" and req.headers.get("Access-Control-Request-Method"):
            _head(req, 204, [("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS"),
                             ("Access-Control-Allow-Headers", req.headers.get("Access-Control-Request-Headers") or "*"), ("Content-Length", "0")])
        elif x["root"]:
            _folder(req, x, token, target, page)
        elif (req.headers.get("Upgrade") or "").lower() == "websocket":
            _websocket(req, x, target)
        else:
            _proxy(req, x, token, method, target, page)
    except ApiError as e:
        body = f"<!doctype html><meta charset=utf-8><body style='font:16px system-ui;padding:32px;color:#555'>{_esc(str(e))}".encode()
        _head(req, e.status, [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))])
        if method != "HEAD":
            req.wfile.write(body)
    except (OSError, http.client.HTTPException):
        req.close_connection = True
    return True


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")


def _head(req, status, headers):
    req.send_response(status)
    for k, v in headers:
        req.send_header(k, v)
    # Une origine « sandbox » est opaque : sans ceci, elle ne pourrait pas charger ses propres modules et polices
    req.send_header("Access-Control-Allow-Origin", "*")
    req.send_header("Access-Control-Expose-Headers", "*")
    req.send_header("Content-Security-Policy", SANDBOX)
    req.send_header("Referrer-Policy", "no-referrer")  # l'adresse contient le jeton
    req.end_headers()


def _cookies(x, response):
    for line in response.headers.get_all("Set-Cookie") or []:
        try:
            for name, m in SimpleCookie(line).items():
                if m["max-age"] == "0" or not m.value:
                    x["cookies"].pop(name, None)
                elif len(x["cookies"]) < 60:
                    x["cookies"][name] = m.coded_value
        except CookieError:
            continue


def _proxy(req, x, token, method, target, page):
    length = req.body_length()
    if length > MAX_BODY:
        raise ApiError(_("Requête trop grosse"), 413)
    body = req.rfile.read(length) if length else None
    req._body_read = True
    origin = f"http://localhost:{x['port']}"
    # Jamais le cookie, l'origine ni l'adresse de BlinkerCode : seulement ceux du site
    headers = {k: v for k, v in req.headers.items()
               if k.lower() not in HOP | {"host", "cookie", "origin", "referer", "accept-encoding"} and not k.lower().startswith(("x-forwarded", "x-real", "x-helm", "cf-", "forwarded"))}
    headers.update({"Host": f"localhost:{x['port']}", "Accept-Encoding": "identity", "Connection": "close"})
    if req.headers.get("Origin"):
        headers["Origin"] = origin
    if x["cookies"]:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in x["cookies"].items())
    conn = http.client.HTTPConnection("localhost", x["port"], timeout=120)
    conn.sock = _tunnel(x["port"])
    try:
        conn.request(method, target, body, headers)
        r = conn.getresponse()
        _cookies(x, r)
        out = [(k, v) for k, v in r.getheaders() if k.lower() not in DROP and not k.lower().startswith("access-control-")]
        if r.headers.get("Location"):
            out.append(("Location", _location(r.headers["Location"], token, target, x["port"], page)))
        if method == "HEAD" or r.status in (204, 304):
            _head(req, r.status, out)
            return
        kind = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        coding = (r.headers.get("Content-Encoding") or "").lower()
        if _is_text(kind) and coding in ("", "identity", "gzip"):
            data = r.read(MAX_TEXT + 1)
            if len(data) > MAX_TEXT:
                raise ApiError(_("Fichier trop gros pour l'aperçu"), 502)
            if coding == "gzip":
                d = zlib.decompressobj(31)
                data = d.decompress(data, MAX_TEXT)
            data = rewrite(data, kind, token, target)
            out = [(k, v) for k, v in out if k.lower() not in ("etag", "last-modified", "content-type")]
            _head(req, r.status, [*out, ("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(data)))])
            req.wfile.write(data)
            return
        if coding and coding != "identity":
            out.append(("Content-Encoding", coding))
        req.close_connection = True
        size = r.headers.get("Content-Length")
        _head(req, r.status, [*out, *([("Content-Length", size)] if size else []), ("Connection", "close")])
        while chunk := r.read1(65536):
            req.wfile.write(chunk)
            req.wfile.flush()
    finally:
        conn.close()


def _location(to, token, target, port, page):
    u = urllib.parse.urlsplit(urllib.parse.urljoin(f"http://localhost:{port}{target}", to))
    if u.scheme != "http" or u.port != port or u.hostname not in ("localhost", "127.0.0.1"):
        return to
    if not page:
        return PREFIX + token + (u.path or "/") + ("?" + u.query if u.query else "")
    # « //ailleurs » en tête de chemin serait lu comme un autre site
    return "/" + u.path.lstrip("/") + "?" + (u.query + "&" if u.query else "") + f"{PARAM}={token}" + ("#" + u.fragment if u.fragment else "")


def _websocket(req, x, target):
    up = _tunnel(x["port"])
    req.close_connection = True
    try:
        lines = [f"GET {target} HTTP/1.1", f"Host: localhost:{x['port']}", "Upgrade: websocket", "Connection: Upgrade", f"Origin: http://localhost:{x['port']}"]
        lines += [f"{k}: {v}" for k, v in req.headers.items() if k.lower().startswith("sec-websocket-")]
        if x["cookies"]:
            lines.append("Cookie: " + "; ".join(f"{k}={v}" for k, v in x["cookies"].items()))
        up.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        down = req.connection
        while True:
            ready = select.select([up, down], [], [], 3600)[0]
            if not ready:
                return
            for s in ready:
                data = s.recv(65536)
                if not data:
                    return
                (down if s is up else up).sendall(data)
    finally:
        up.close()


def _site_file(root, target):
    """(fichier, type) pour une adresse d'un site tout fait."""
    rel = urllib.parse.unquote(target.partition("?")[0]).strip("/")
    if "\0" in rel:
        raise ApiError(_("Page introuvable"), 404)
    f = (root / rel).resolve()
    if f.is_dir():
        f = (f / "index.html").resolve()
    elif not f.exists() and "." not in rel.rpartition("/")[2]:
        f = next((c for c in (root / f"{rel}.html", root / "index.html") if c.is_file()), f).resolve()  # adresses sans .html, applis d'une page
    # Ni hors du dossier, ni les fichiers cachés (.env, .git…)
    if root not in f.parents or any(part.startswith(".") for part in f.relative_to(root).parts) or not f.is_file():
        raise ApiError(_("Page introuvable"), 404)
    return f, mimetypes.guess_type(f.name)[0] or "application/octet-stream"


def page(slug, token, target, accept=""):
    """(en-têtes, contenu) d'une page pour l'application, qui l'affiche à la racine d'un site à part : rien à réécrire.
    Lecture seulement ; les redirections sont suivies, sauf pour une page, dont l'adresse doit changer."""
    x = _find(token)
    if not x or x["slug"] != slug or not x.get("phone"):
        raise ApiError(_("Cet aperçu est fermé : rouvre-le depuis BlinkerCode"), 410)
    if not target.startswith("/") or any(ord(c) < 33 or ord(c) > 126 for c in target + accept.replace(" ", "")) or len(target) > 8000:
        raise ApiError(_("Page introuvable"), 400)
    if x["root"]:
        try:
            f, kind = _site_file(x["root"], target)
        except ApiError as e:
            return {"status": 404, "type": "text/plain"}, str(e).encode()
        return ({"status": 200, "type": kind}, f.read_bytes()) if f.stat().st_size <= MAX_PHONE else _too_big()
    if time.time() - x.get("seen", 0) > RECHECK:  # le site a pu s'arrêter, et son port être repris par un autre service
        if not _ours(slug, x["port"]):
            raise ApiError(_("Rien ne répond sur le port {port} : le site est-il lancé ?", port=x["port"]), 502)
        x["seen"] = time.time()
    for _i in range(6):
        conn = http.client.HTTPConnection("localhost", x["port"], timeout=60)
        conn.sock = _tunnel(x["port"])
        try:
            headers = {"Host": f"localhost:{x['port']}", "Accept": accept or "*/*", "Accept-Encoding": "identity", "Connection": "close"}
            if x["cookies"]:
                headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in x["cookies"].items())
            conn.request("GET", target, headers=headers)
            r = conn.getresponse()
            _cookies(x, r)
            to = r.headers.get("Location")
            if to and r.status in (301, 302, 303, 307, 308):
                u = urllib.parse.urlsplit(urllib.parse.urljoin(f"http://localhost:{x['port']}{target}", to))
                inside = u.scheme == "http" and u.port == x["port"] and u.hostname in ("localhost", "127.0.0.1")
                target = "/" + u.path.lstrip("/") + ("?" + u.query if u.query else "")
                if "text/html" in accept or not inside:
                    go = json.dumps(target + ("#" + u.fragment if u.fragment else "") if inside else u.geturl()).replace("<", "\\u003c")
                    return {"status": 200, "type": "text/html"}, f"<!doctype html><meta charset=utf-8><script>location.replace({go})</script>".encode()
                continue
            data = r.read(MAX_PHONE + 1)
            if len(data) > MAX_PHONE:
                return _too_big()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                data = zlib.decompressobj(31).decompress(data, MAX_PHONE)
            return {"status": r.status, "type": r.headers.get("Content-Type") or "application/octet-stream"}, data
        except http.client.HTTPException:
            raise ApiError(_("Rien ne répond sur le port {port} : le site est-il lancé ?", port=x["port"]), 502) from None
        finally:
            conn.close()
    return {"status": 508, "type": "text/plain"}, b"redirections"


def _too_big():
    return {"status": 413, "type": "text/plain; charset=utf-8"}, _("Fichier trop gros pour l'aperçu").encode()


def _folder(req, x, token, target, page):
    if req.command not in ("GET", "HEAD"):
        raise ApiError(_("Méthode non autorisée"), 405)
    f, kind = _site_file(x["root"], target)
    if _is_text(kind) and f.stat().st_size <= MAX_TEXT:
        data = rewrite(f.read_bytes(), kind, token, target)
        _head(req, 200, [("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store")])
        if req.command == "GET":
            req.wfile.write(data)
        return
    _head(req, 200, [("Content-Type", kind), ("Content-Length", str(f.stat().st_size)), ("Cache-Control", "no-store")])
    if req.command == "GET":
        with open(f, "rb") as fh:
            shutil.copyfileobj(fh, req.wfile)


# --- adresses réécrites -----------------------------------------------------------
HTML, CSS = ("text/html",), ("text/css",)
JS = ("text/javascript", "application/javascript", "application/x-javascript")
TAG = re.compile(r"<(script|link|img|source|video|audio|iframe|embed|track|input|use|image|object)\b[^>]*>", re.I)
ATTR = re.compile(r"""(\s(?:src|href|poster|data|xlink:href)\s*=\s*["']?)/(?![/"'\s>])""", re.I)
SRCSET = re.compile(r"""(\s(?:srcset|imagesrcset)\s*=\s*)("[^"]*"|'[^']*')""", re.I)
BASE = re.compile(r"""(<base\b[^>]*\shref\s*=\s*["']?)/(?!/)""", re.I)
CSS_URL = re.compile(r"""(url\(\s*["']?|@import\s+["'])/(?!/)""", re.I)
JS_IMPORT = re.compile(r"""(\b(?:from|import)\s*\(?\s*["'])/(?!/)""")
VITE_BASE = re.compile(r"""(const base(?:\$\d)? = )"/" \|\| "/";""")
INLINE = re.compile(r"(<(script|style)\b[^>]*>)(.*?)(</\2\s*>)", re.I | re.S)


def _is_text(kind):
    return kind in HTML + CSS + JS


def _js(text, root):
    return VITE_BASE.sub(lambda m: f'{m[1]}"{root}";', JS_IMPORT.sub(lambda m: m[1] + root, text))


def rewrite(data, kind, token, target):
    text, root = data.decode("utf-8", "surrogateescape"), f"{PREFIX}{token}/"
    if kind in CSS:
        text = CSS_URL.sub(lambda m: m[1] + root, text)
    elif kind in JS:
        text = _js(text, root)
    else:
        def tag(m):
            t = ATTR.sub(lambda a: a[1] + root, m[0])
            return SRCSET.sub(lambda a: a[1] + a[2][0] + re.sub(r"(^|,\s*)/(?!/)", lambda b: b[1] + root, a[2][1:-1]) + a[2][0], t)

        def inline(m):
            return m[1] + (_js(m[3], root) if m[2].lower() == "script" else CSS_URL.sub(lambda a: a[1] + root, m[3])) + m[4]
        text = INLINE.sub(inline, TAG.sub(tag, text))
        text, n = BASE.subn(lambda m: m[1] + root, text)
        head = f"<script>{SHIM.replace('__JETON__', token)}</script>"
        if not n and not re.search(r"<base\b", text, re.I):
            folder = target.partition("?")[0].rpartition("/")[0].strip("/")
            head = f'<base href="{_esc(root + (folder + "/" if folder else ""))}">' + head
        m = re.search(r"<head\b[^>]*>", text, re.I) or re.search(r"<html\b[^>]*>", text, re.I) or re.search(r"<!doctype[^>]*>", text, re.I)
        text = text[:m.end()] + head + text[m.end():] if m else head + text
    return text.encode("utf-8", "surrogateescape")


# Dans la page : adresses absolues, navigation et stockage, que l'isolement empêcherait de marcher
SHIM = r"""(()=>{const K='apercu',T='__JETON__',R='/apercu/'+T+'/',H=location.host;
const parse=u=>{try{return new URL(String(u),location.href)}catch{return null}};
const mine=u=>u&&/^(https?|wss?):$/.test(u.protocol)&&(u.host===H||/^(localhost|127\.0\.0\.1)$/.test(u.hostname));
const real=u=>u.pathname.startsWith(R)?u.pathname.slice(R.length-1):u.pathname;
const load=v=>{const s=String(v);if(!/^(\/(?!\/)|https?:|wss?:)/i.test(s))return v;const u=parse(s);if(!mine(u)||u.pathname.startsWith(R))return v;
 const q=new URLSearchParams(u.search);if(q.has(K)){q.delete(K);u.search=q}
 return (/^ws/.test(u.protocol)?(location.protocol==='https:'?'wss://':'ws://')+H:location.origin==='null'?location.protocol+'//'+H:location.origin)+R+u.pathname.slice(1)+u.search+u.hash};
const page=v=>{const u=parse(v);if(!mine(u))return null;const q=new URLSearchParams(u.search);q.set(K,T);return real(u)+'?'+q+u.hash};
const wrap=(o,k,f)=>{const g=o[k];if(g)o[k]=f(g)};
wrap(window,'fetch',g=>function(i,o){return g.call(this,i instanceof Request?new Request(load(i.url),i):load(i),o)});
wrap(XMLHttpRequest.prototype,'open',g=>function(m,u,...a){return g.call(this,m,load(u),...a)});
if(navigator.sendBeacon)wrap(Navigator.prototype,'sendBeacon',g=>function(u,d){return g.call(this,load(u),d)});
for(const k of['WebSocket','EventSource','Worker'])if(window[k]){const C=window[k];window[k]=class extends C{constructor(u,...a){super(load(u),...a)}}}
const set=(C,k)=>{const d=C&&Object.getOwnPropertyDescriptor(C.prototype,k);if(d&&d.set)Object.defineProperty(C.prototype,k,{...d,set(v){d.set.call(this,load(v))}})};
for(const C of[window.HTMLScriptElement,window.HTMLImageElement,window.HTMLIFrameElement,window.HTMLMediaElement,window.HTMLSourceElement])set(C,'src');
set(window.HTMLLinkElement,'href');
wrap(Element.prototype,'setAttribute',g=>function(k,v){return g.call(this,k,/^src$/i.test(k)||(/^href$/i.test(k)&&this.tagName==='LINK')?load(v):v)});
const store=()=>{const m=new Map();return new Proxy({getItem:k=>m.has(String(k))?m.get(String(k)):null,setItem:(k,v)=>{m.set(String(k),String(v))},removeItem:k=>{m.delete(String(k))},clear:()=>m.clear(),key:i=>[...m.keys()][i]??null},
 {get:(o,k)=>k==='length'?m.size:k in o?o[k]:m.get(k),set:(o,k,v)=>(m.set(String(k),String(v)),true),deleteProperty:(o,k)=>(m.delete(k),true),ownKeys:()=>[...m.keys()],has:(o,k)=>k in o||m.has(k),getOwnPropertyDescriptor:(o,k)=>m.has(k)?{value:m.get(k),configurable:true,enumerable:true,writable:true}:undefined})};
for(const k of['localStorage','sessionStorage']){const s=store();try{Object.defineProperty(window,k,{configurable:true,get:()=>s})}catch{}}
const jar=new Map();try{Object.defineProperty(document,'cookie',{configurable:true,get:()=>[...jar].map(x=>x.join('=')).join('; '),set:v=>{const[n,...r]=String(v).split(';')[0].split('=');jar.set(n.trim(),r.join('='))}})}catch{}
try{Object.defineProperty(navigator,'serviceWorker',{configurable:true,get:()=>({register:()=>new Promise(()=>{}),ready:new Promise(()=>{}),getRegistrations:async()=>[],addEventListener(){},removeEventListener(){},controller:null})})}catch{}
for(const k of['pushState','replaceState'])wrap(History.prototype,k,g=>function(s,t,u){if(u==null)return g.call(this,s,t);const p=page(u);if(!p)return g.call(this,s,t,u);
 try{return g.call(this,s,t,p)}catch{if(p.split(/[?#]/)[0]!==location.pathname)location[k==='pushState'?'assign':'replace'](p)}});
addEventListener('click',e=>{const a=e.target.closest?.('a[href]');if(!a||e.defaultPrevented||e.button||a.hasAttribute('download'))return;const h=a.getAttribute('href');
 if(h.startsWith('#')){e.preventDefault();location.hash=h;return}
 if(/^[a-z]+:/i.test(h)&&!/^https?:/i.test(h))return;const p=page(a.href);if(!p)return;e.preventDefault();if(e.ctrlKey||e.metaKey||a.target==='_blank')open(p,'_blank');else location.assign(p)});
addEventListener('submit',e=>{const f=e.target;if(e.defaultPrevented)return;const p=page(f.getAttribute('action')||location.href);if(!p)return;
 if((f.getAttribute('method')||'get').toLowerCase()==='get'){let i=f.querySelector('input[name='+K+']');if(!i){i=document.createElement('input');i.type='hidden';i.name=K;f.append(i)}i.value=T}f.setAttribute('action',p)});
__MONTRER__})()"""

# Entre la page affichée et BlinkerCode : recharger, dire si la page se met à jour seule, montrer un élément.
# Rien d'autre ne passe, et BlinkerCode traite ce qui en vient comme du texte quelconque.
SHOW = r"""if(parent!==window){const say=o=>parent.postMessage({blinkercode:1,...o},location.protocol+'//'+H);
let box=null,cur=null;const cut=(s,n)=>String(s||'').replace(/\s+/g,' ').trim().slice(0,n);
const css=e=>{const out=[];for(let x=e;x&&x.nodeType===1&&x!==document.documentElement&&out.length<6;x=x.parentElement){
 if(x.id&&!/\d{3,}/.test(x.id)){out.unshift('#'+CSS.escape(x.id));break}
 let s=x.tagName.toLowerCase()+[...x.classList].filter(c=>c.length<30).slice(0,2).map(c=>'.'+CSS.escape(c)).join('');
 const same=x.parentElement?[...x.parentElement.children].filter(y=>y.tagName===x.tagName):[];if(same.length>1)s+=':nth-of-type('+(same.indexOf(x)+1)+')';out.unshift(s)}return out.join(' > ')};
const file=e=>{for(let x=e;x;x=x.parentElement){const d=x.dataset||{};if(d.astroSourceFile)return d.astroSourceFile+':'+(d.astroSourceLoc||'');
 const v=x.__svelte_meta?.loc;if(v?.file)return v.file+':'+((v.line||0)+1);
 const u=x.__vueParentComponent?.type?.__file;if(u)return u;
 const k=Object.keys(x).find(k=>k.startsWith('__reactFiber$'));for(let f=k&&x[k],i=0;f&&i<12;f=f.return,i++)if(f._debugSource?.fileName)return f._debugSource.fileName+':'+f._debugSource.lineNumber}return ''};
const comp=e=>{for(let x=e;x;x=x.parentElement){const k=Object.keys(x).find(k=>k.startsWith('__reactFiber$'));for(let f=k&&x[k],i=0;f&&i<12;f=f.return,i++){const n=typeof f.type==='function'&&(f.type.displayName||f.type.name);if(n&&n.length>1)return n}if(k)return ''}return ''};
const aim=e=>{cur=e;if(!box){box=document.createElement('div');box.style.cssText='position:fixed;z-index:2147483647;pointer-events:none;border:2px solid #2f6fed;background:rgb(47 111 237/.15);border-radius:4px';document.documentElement.append(box)}
 const r=e.getBoundingClientRect();Object.assign(box.style,{left:r.left+'px',top:r.top+'px',width:r.width+'px',height:r.height+'px'})};
const stop=e=>{e.preventDefault();e.stopImmediatePropagation()};
const move=e=>{const x=document.elementFromPoint(e.clientX,e.clientY);if(x&&x!==document.documentElement)aim(x)};
const pick=e=>{stop(e);move(e);const x=cur;mode(false);if(!x)return;const c=x.cloneNode(false);for(const a of [...c.attributes])if(a.value.length>120)a.value=a.value.slice(0,120)+'…';
 say({type:'element',page:real(location),selector:css(x).slice(0,400),text:cut(x.innerText||x.alt||x.value,200),html:cut(c.outerHTML,400),file:cut(file(x),300),component:cut(comp(x),80)})};
const key=e=>{if(e.key==='Escape'){stop(e);mode(false);say({type:'annule'})}};
const L=[['pointermove',move],['click',pick],['pointerdown',stop],['mousedown',stop],['mouseup',stop],['pointerup',stop],['keydown',key]];
function mode(on){for(const[n,f]of L){window.removeEventListener(n,f,true);if(on)window.addEventListener(n,f,true)}document.documentElement.style.cursor=on?'crosshair':'';if(!on&&box){box.remove();box=null;cur=null}}
addEventListener('message',e=>{if(e.source!==parent||e.origin!==location.protocol+'//'+H)return;const m=e.data||{};if(m.blinkercode!==1)return;if(m.type==='recharger')location.reload();if(m.type==='montrer')mode(!!m.on)});
const W=window.WebSocket,hot=(u,p)=>/hmr|livereload|sockjs|browser-sync|turbopack|__parcel|\/_next\/|\/ws$/i.test(String(u).split('?')[0]+' '+(p||''));
window.WebSocket=class extends W{constructor(u,p){super(u,...(p===undefined?[]:[p]));if(hot(u,p))say({type:'direct'})}};
const E=window.EventSource;if(E)window.EventSource=class extends E{constructor(u,o){super(u,o);if(hot(u))say({type:'direct'})}};
say({type:'page',page:real(location)})}
"""
SHIM = SHIM.replace("__MONTRER__", SHOW)
