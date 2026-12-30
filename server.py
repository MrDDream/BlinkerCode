#!/usr/bin/env python3
"""BlinkerCode — serveur web (bibliothèque standard Python uniquement).

    python3 server.py            # écoute sur 0.0.0.0:8787
    BLINKERCODE_PORT=9000 python3 server.py
"""
import gzip
import hashlib
import io
import json
import mimetypes
import os
import re
import socket
import ssl
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from blinkercode import backup as backup_file
from blinkercode import access, claude, config, ctl, delegate, desk, devices, events, gateway_setup, installer, legacy, mobile_app, notify, oidc, passkeys, preview, projects, routine, schedules, selfupdate, totp, usage, watchdog
from blinkercode.i18n import _, lang
from blinkercode.mobile_routes import MAX_BODY, PUBLIC, allowed, api_path
from blinkercode.util import ApiError, from_phone, log_activity, log_login
from blinkercode.web.auth import COOKIE, OLD_COOKIE, SESSION_DAYS, begin_attempt, end_attempt, make_token, note_failure, session_of, token_exp, too_many_failures
from blinkercode.web.routing import ROUTES, STATIC
# Chaque module inscrit ses routes en se chargeant
from blinkercode.web import account, backup, live, files, git, agents, automation, mobile, terminals, deploy, settings, setup, desk as desk_routes, routine as routine_routes  # noqa: F401

# Bibliothèques servies par BlinkerCode (static/vendor) : aucun script externe autorisé.
CSP = ("default-src 'self'; script-src 'self'; worker-src 'self'; "
       "style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data: blob: https:; connect-src 'self'; "
       "object-src 'none'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


# --- Serveur HTTP ---------------------------------------------------------------

_static, _static_lock = {}, threading.Lock()


def static_file(f, gz):
    """(contenu, étiquette, compressé ?) d'un fichier de l'interface. Le résultat compressé est gardé en mémoire tant que
    le fichier ne change pas : le navigateur ne retélécharge que ce qui a changé, et en bien moins lourd."""
    st = f.stat()
    gz = gz and f.suffix in (".js", ".css", ".json", ".svg", ".html", ".webmanifest") and 1000 < st.st_size < 2_000_000
    key, version = str(f), (st.st_mtime_ns, st.st_size)
    if gz:
        with _static_lock:
            hit = _static.get(key)
        if hit and hit[0] == version:
            return hit[1:]
    body = f.read_bytes()
    tag = '"' + hashlib.sha256(body).hexdigest()[:20] + ("-gz" if gz else "") + '"'
    if not gz:
        return body, tag, False
    out = gzip.compress(body, 6, mtime=0), tag, True
    with _static_lock:
        _static[key] = (version, *out)
    return out


class Handler(BaseHTTPRequestHandler):
    disable_nagle_algorithm = True  # sinon chaque réponse attend 40 ms : en-tête et contenu partent en deux fois
    app = False     # une application (téléphone ou PC), pas un navigateur
    mobile = False  # droits réduits du téléphone : requêtes relayées par la passerelle
    protocol_version = "HTTP/1.1"
    server_version = "BlinkerCode"
    timeout = 30  # socket : une connexion muette (slowloris) libère son thread au bout de 30 s

    def log_message(self, fmt, *args):
        if os.environ.get("BLINKERCODE_DEBUG"):
            super().log_message(fmt, *args)

    def may(self, right):
        """Droit de l'appareil qui demande (devices.py). Un navigateur connecté les a tous."""
        return True

    # utilitaires
    def q(self, key):
        return self._query.get(key, [""])[0]

    def number(self, key, default=0, low=0, high=1_000_000):
        """Nombre entier de l'adresse, ramené entre `low` et `high` ; 400 si ce n'en est pas un."""
        raw = self.q(key)
        if not raw:
            return default
        if not re.fullmatch(r"-?[0-9]{1,18}", raw):
            raise ApiError(_("Nombre invalide dans l'adresse"))
        return max(low, min(int(raw), high))

    def body_length(self):
        """Taille annoncée du corps : entier positif, sinon 400 (un -1 ferait lire la socket jusqu'au bout)."""
        raw = (self.headers.get("Content-Length") or "0").strip()
        if not raw.isdigit():
            self.close_connection = True
            raise ApiError(_("Content-Length invalide"), 400)
        self._body_read = True
        return int(raw)

    def json(self, limit=5_000_000):
        length = self.body_length()
        if not length:
            return {}
        if length > limit:
            raise ApiError(_("Requête trop grosse"), 413)
        try:
            data = json.loads(self.rfile.read(length))
        except ValueError:
            raise ApiError(_("JSON invalide")) from None
        if not isinstance(data, dict):
            raise ApiError(_("JSON invalide"))
        return data

    def cookie_header(self, token):
        secure = "; Secure" if access.secure_proxy(self.headers, self.access) else ""
        return f"{COOKIE}={token}; Path=/; Max-Age={SESSION_DAYS * 86400}; HttpOnly; SameSite=Strict{secure}"

    def client_ip(self):
        return self.access["ip"]

    def still_allowed(self):
        """Pour les flux longs : l'accès vaut-il encore ? (tous les appareils déconnectés, réseau retiré, téléphone révoqué)"""
        return not desk.web.shut and access.evaluate(self.client_address[0], self.headers)["allowed"] and self.authed()

    def own_header(self):  # le second : page restée ouverte pendant le changement de nom
        return "1" in (self.headers.get("X-BlinkerCode"), self.headers.get("X-Helmshell"))

    def authed(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            exp = token_exp(v) if k in (COOKIE, OLD_COOKIE) else None
            if exp:
                # Session glissante : renouvelée au plus une fois par jour d'utilisation
                if exp - time.time() < (SESSION_DAYS - 1) * 86400 and not any(h == "Set-Cookie" for h, _ in self.extra_headers):
                    self.extra_headers.append(("Set-Cookie", self.cookie_header(make_token(session_of(v)))))
                return True
        return False

    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in self.extra_headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_manifest(self):
        """Manifeste de l'application web, dans la langue réglée (sans connexion, comme les fichiers statiques)."""
        icon = [{"src": "/icone-192.png", "sizes": "192x192"}]
        manifest = {
            "id": "/",
            "name": "BlinkerCode",
            "short_name": "BlinkerCode",
            "description": _("Pilote ton serveur : projets, sessions Claude, Git, terminal et déploiements"),
            "lang": lang(),
            "dir": "ltr",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "orientation": "any",
            "background_color": "#F4FBF8",
            "theme_color": "#F4FBF8",
            "categories": ["developer", "productivity", "utilities"],
            "icons": [
                {"src": "/icone-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                {"src": "/icone-masquable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
                {"src": "/logo.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
            ],
            "shortcuts": [
                {"name": _("Projets"), "url": "/#/projets", "icons": icon},
                {"name": _("Sessions Claude"), "short_name": _("Sessions"), "url": "/#/sessions", "icons": icon},
                {"name": _("Terminal"), "url": "/#/terminal", "icons": icon},
                {"name": _("Nouveau projet"), "url": "/#/nouveau", "icons": icon},
            ],
        }
        body = json.dumps(manifest, ensure_ascii=False, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/manifest+json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path):
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (STATIC / rel).resolve()
        if STATIC not in f.parents or not f.is_file():
            f = STATIC / "index.html"  # routes côté client
        ctype = ("application/manifest+json" if f.suffix == ".webmanifest"
                 else mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        if ctype.startswith("text/") or ctype in ("application/javascript", "text/javascript"):
            ctype += "; charset=utf-8"
        body, tag, packed = static_file(f, "gzip" in (self.headers.get("Accept-Encoding") or ""))
        same = tag in (self.headers.get("If-None-Match") or "")
        self.send_response(304 if same else 200)
        if not same:
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if packed:
                self.send_header("Content-Encoding", "gzip")
        self.send_header("ETag", tag)
        self.send_header("Vary", "Accept-Encoding")
        # Polices et logos : noms figés, gardés en cache (la police de symboles fait 2 Mo)
        immutable = any(f.is_relative_to(STATIC / d) for d in ("fonts", "logos", "vendor"))  # chemins versionnés
        self.send_header("Cache-Control", "public, max-age=2592000, immutable" if immutable else "no-cache")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if not same:
            self.wfile.write(body)

    # dispatch
    def handle_any(self, method):
        self.extra_headers = []
        url = urllib.parse.urlsplit(self.path)
        self._query = urllib.parse.parse_qs(url.query)
        path = url.path
        self._body_read = False
        # Corps « chunked » non géré : refusé, et la connexion fermée (pas de désynchronisation possible)
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            body = (_("Transfer-Encoding non pris en charge") + "\n").encode()
            self.send_response(400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        if not access.host_allowed(self.headers):
            self.close_connection = True
            body = (_("Nom d'hôte non reconnu par BlinkerCode. Ouvre-le par son adresse IP, par le domaine déclaré "
                      "dans Paramètres › Sécurité, ou ajoute ce nom à BLINKERCODE_ALLOWED_HOSTS.") + "\n").encode()
            self.send_response(421)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        try:
            self._dispatch(method, path)
        finally:
            # Corps annoncé mais pas lu (requête refusée avant) : on ferme plutôt que de le lire
            # comme une nouvelle requête sur la même connexion.
            if not self._body_read and (self.headers.get("Content-Length") or "0").strip() not in ("", "0"):
                self.close_connection = True

    def _dispatch(self, method, path):
        self.access = access.evaluate(self.client_address[0], self.headers)
        if desk.web.shut:  # interface web fermée : les connexions gardées ouvertes se ferment aussi
            self.close_connection = True
            return
        if not self.access["allowed"]:
            body = (_("BlinkerCode n'est pas accessible depuis cette adresse.") + "\n").encode()
            self.send_response(403)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # Site d'un projet affiché dans BlinkerCode : son jeton suffit, jamais le cookie (la page est isolée)
        if preview.serve(self, method):
            return
        try:
            if path == "/hook/answer" and method == "POST":
                return self.hook_answer()
            if path == "/hook/answer" and method == "GET":
                return self.hook_page()
            if path in ("/auth/oidc/start", "/auth/oidc/callback") and method == "GET":
                return self.oidc_start() if path.endswith("start") else self.oidc_callback()
            if path == "/api/auth-info" and method == "GET":
                return self.send_json({"password": not oidc.only(),
                                       "passkey": not oidc.only() and passkeys.usable(self.headers.get("Host")),
                                       "oidc": {"label": oidc.label()} if oidc.available() else None,
                                       "language": config.get("language") or "en"})
            if path == "/manifest.webmanifest" and method == "GET":
                return self.send_manifest()
            if not path.startswith("/api/"):
                if method != "GET":
                    raise ApiError(_("Méthode non autorisée"), 405)
                return self.send_static(path)
            if path == "/api/login" and method == "POST":
                return self.login()
            if path in ("/api/passkey/options", "/api/passkey/login") and method == "POST":
                if not self.own_header():
                    raise ApiError(_("En-tête X-BlinkerCode manquant"), 403)
                return self.passkey_login(path.endswith("login"))
            if not self.authed():
                raise ApiError(_("Connexion requise"), 401)
            # Protection CSRF : un formulaire d'un autre site ne peut pas poser cet en-tête.
            if method != "GET" and not self.own_header():
                raise ApiError(_("En-tête X-BlinkerCode manquant"), 403)
            self.call_route(method, path)
        except ApiError as e:
            self.send_json({"error": str(e)}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            try:
                self.send_json({"error": _("Erreur interne du serveur (détail dans son journal)")}, 500)
            except OSError:
                pass

    def call_route(self, method, path):
        from_phone(self.mobile)
        for m_, rx, fn in ROUTES:
            if m_ != method:
                continue
            match = rx.match(path)
            if match:
                result = fn(self, match)
                if result is not Ellipsis:
                    self.send_json(result if result is not None else {"ok": True})
                return
        raise ApiError(_("Route inconnue"), 404)

    def oidc_redirect(self):
        base = (config.get("public_url") or "").strip().rstrip("/")
        if not base:
            scheme = "https" if access.secure_proxy(self.headers, self.access) else "http"
            base = f"{scheme}://{self.headers.get('Host') or 'localhost:8787'}"
        return base + "/auth/oidc/callback"

    def redirect(self, location, cookies=()):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self.end_headers()

    def _cookie(self, name):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return ""

    def oidc_start(self):
        test = self.q("test") == "1"
        if test and not self.authed():
            return self.send_page(_("Connexion requise"), _("Connecte-toi à BlinkerCode avant de tester l'OIDC."), status=401)
        if too_many_failures(self.client_ip()):
            return self.send_page(_("Trop de tentatives"), _("Réessaie dans quelques minutes."), status=429)
        try:
            url, state = oidc.start(self.oidc_redirect(), test=test, ip=self.client_ip())
        except ApiError as e:
            return self.send_page(_("Connexion impossible"), str(e), status=e.status)
        secure = "; Secure" if access.secure_proxy(self.headers, self.access) else ""
        self.redirect(url, [f"blinkercode_oidc={state}; Path=/auth/oidc; Max-Age={oidc.STATE_TTL}; HttpOnly; SameSite=Lax{secure}"])

    def oidc_callback(self):
        ip = self.client_ip()
        clear = "blinkercode_oidc=; Path=/auth/oidc; Max-Age=0; HttpOnly; SameSite=Lax"
        if too_many_failures(ip):
            return self.send_page(_("Trop de tentatives"), _("Réessaie dans quelques minutes."), status=429)
        if self.q("error"):
            # Message fixe : le texte renvoyé par le fournisseur n'est pas affiché tel quel
            return self.send_page(_("Connexion annulée"), _("Le fournisseur d'identité a refusé ou annulé la connexion."), status=400)
        try:
            res = oidc.finish(self.q("state"), self._cookie("blinkercode_oidc"), self.q("code"))
        except ApiError as e:
            note_failure(ip)
            log_login(_("Connexion OIDC refusée depuis {ip} : {error}", ip=ip, error=e))
            return self.send_page(_("Connexion refusée"), str(e), status=e.status)
        if res["test"]:
            config.update(oidc_tested=True)
            log_activity(_("Test OIDC réussi ({email})", email=res["email"]), "login")
            return self.send_page(_("Test réussi"), _("Connecté en tant que {email}.\n"
                                                  "Tu peux fermer cet onglet et revenir aux Paramètres de BlinkerCode.",
                                                  email=res["email"]))
        log_activity(_("Connexion OIDC de {email} depuis {ip}", email=res["email"], ip=ip), "login")
        log_login(_("Connexion OIDC de {email} depuis {ip}", email=res["email"], ip=ip))
        self.redirect("/#/", [clear, self.cookie_header(make_token())])

    def login(self):
        ip = self.client_ip()
        if oidc.only():
            raise ApiError(_("Connexion par mot de passe désactivée : utilise le bouton de connexion OIDC"), 403)
        data = self.json()
        handle = begin_attempt(ip)
        if not handle:
            raise ApiError(_("Trop de tentatives, réessaie dans quelques minutes"), 429)
        password = data.get("password")
        if not isinstance(password, str) or not config.check_password(password):
            log_login(_("Échec de connexion (mot de passe) depuis {ip}", ip=ip))
            time.sleep(1)
            raise ApiError(_("Mot de passe incorrect"), 403)
        if totp.enabled():
            code = str(data.get("code") or "").strip()
            if not code:  # mot de passe bon : on demande maintenant le code
                end_attempt(handle)
                return self.send_json({"error": _("Code de double authentification requis"), "totp": True}, 401)
            if not totp.verify(code):
                log_login(_("Échec de connexion (code 2FA) depuis {ip}", ip=ip))
                time.sleep(1)
                return self.send_json({"error": _("Code incorrect ou déjà utilisé"), "totp": True}, 403)
        end_attempt(handle)
        self.logged_in(_("Connexion à BlinkerCode depuis {ip}", ip=ip), _("Connexion depuis {ip}", ip=ip))

    def logged_in(self, activity, line):
        self.extra_headers.append(("Set-Cookie", self.cookie_header(make_token())))
        log_activity(activity, "login")
        log_login(line)
        self.send_json({"ok": True})

    def passkey_login(self, answer):
        """Connexion par clé d'accès : un défi, puis la réponse signée par l'appareil."""
        ip, host = self.client_ip(), self.headers.get("Host")
        if oidc.only():  # ce réglage veut que l'OIDC soit le seul chemin
            raise ApiError(_("Connexion désactivée : utilise le bouton de connexion OIDC"), 403)
        if not answer:
            if too_many_failures(ip):
                raise ApiError(_("Trop de tentatives, réessaie dans quelques minutes"), 429)
            return self.send_json(passkeys.login_options(host))
        data = self.json(100_000)
        handle = begin_attempt(ip)
        if not handle:
            raise ApiError(_("Trop de tentatives, réessaie dans quelques minutes"), 429)
        name = passkeys.login(host, data)
        if name is None:
            log_login(_("Échec de connexion (clé d'accès) depuis {ip}", ip=ip))
            raise ApiError(_("Clé d'accès refusée"), 403)
        end_attempt(handle)
        line = _("Connexion avec la clé d'accès « {name} » depuis {ip}", name=name, ip=ip)
        self.logged_in(line, line)

    def send_page(self, title, text, form=False, status=200):
        """Petite page autonome (liens Oui / Non de Gotify et Discord)."""
        e = lambda x: str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
        button = (f'<form method="post"><button>{e(_("Envoyer la réponse"))}</button></form>' if form else "")
        body = f"""<!doctype html><html lang="{lang()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BlinkerCode</title><style>body{{font:16px/1.5 system-ui,sans-serif;background:#F4FBF8;color:#161D1B;display:grid;place-items:center;min-height:90vh;margin:0;padding:16px}}
main{{max-width:460px;background:#fff;border-radius:24px;padding:28px;box-shadow:0 2px 8px #0002}}h1{{font-size:22px;margin:0 0 8px}}
p{{margin:0 0 20px;white-space:pre-wrap}}button{{font:inherit;font-weight:500;border:0;border-radius:20px;padding:10px 24px;background:#006A60;color:#fff;cursor:pointer}}</style></head>
<body><main><h1>{e(title)}</h1><p>{e(text)}</p>{button}</main></body></html>""".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def hook_page(self):
        """Ouvrir un lien Oui / Non (Gotify, Discord) n'envoie rien : la page demande de confirmer."""
        data = notify.read_token(self.q("t"))
        if not data or data.get("v") not in ("y", "n"):
            return self.send_page(_("Lien expiré"), _("Ce lien n'est plus valable (10 minutes). Réponds depuis BlinkerCode."), status=403)
        meta = config.project_meta(data.get("slug", ""))
        st = claude.state(data.get("slug", ""), light=True) if projects.SLUG_RE.match(data.get("slug", "")) else {}
        if st.get("phase") != "question" or events.question_hash(st.get("question")) != data.get("q"):
            return self.send_page(_("Plus de question"), _("Claude n'attend plus cette réponse."), status=409)
        answer = _("Oui") if data["v"] == "y" else _("Non")
        self.send_page(_("Répondre « {answer} » à Claude", answer=answer), f"{meta.get('name') or data['slug']}\n{st.get('question')}", form=True)

    def hook_answer(self):
        """Réponse Oui/Non envoyée depuis une notification (bouton ntfy, ou page de confirmation)."""
        if (self.headers.get("Content-Type") or "").startswith("application/x-www-form-urlencoded"):
            try:
                self._hook_answer()
            except ApiError as err:
                return self.send_page(_("Réponse non envoyée"), str(err), status=err.status)
            return self.send_page(_("Réponse envoyée"), _("Claude a reçu ta réponse. Tu peux fermer cette page."))
        self._hook_answer()
        self.send_json({"ok": True})

    def _hook_answer(self):
        data = notify.read_token(self.q("t"))
        if not data or data.get("v") not in ("y", "n"):
            raise ApiError(_("Lien expiré ou invalide"), 403)
        st = claude.state(data.get("slug", ""), light=True) if projects.SLUG_RE.match(data.get("slug", "")) else {}
        if (st.get("phase") != "question" or events.question_hash(st.get("question")) != data.get("q")
                or st.get("started") != data.get("st")):
            raise ApiError(_("Cette question n'attend plus de réponse"), 409)
        if not notify.consume(data):
            raise ApiError(_("Ce lien a déjà servi"), 409)
        claude.send(data["slug"], data["v"], "Enter")
        log_activity(_("Réponse « Oui » envoyée depuis une notification") if data["v"] == "y"
                     else _("Réponse « Non » envoyée depuis une notification"), "claude", data["slug"])

    def do_GET(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")

    def do_PUT(self):
        self.handle_any("PUT")

    def do_PATCH(self):
        self.handle_any("PATCH")

    def do_DELETE(self):
        self.handle_any("DELETE")

    def _preview_only(self):
        if preview.split(self.path):
            self.handle_any(self.command)
        else:
            self.close_connection = True
            self.send_error(501)

    do_HEAD = do_OPTIONS = _preview_only


class MobileHandler(Handler):
    """Requêtes de l'application mobile, relayées par la passerelle sur un socket Unix. Aucun cookie, aucun mot de
    passe : chaque requête est signée par un appareil validé (blinkercode/devices.py)."""
    app = mobile = True
    desk = False    # un PC, par l'entrée directe
    disable_nagle_algorithm = False  # socket Unix : le réglage n'existe pas

    def may(self, right):
        rights = self.device.get("rights") or ()
        return right in rights or (right == "files" and self.desk and "edit" in rights)

    def check(self, method, path):
        """Droits propres à l'entrée, une fois l'appareil reconnu."""

    def caller(self):
        self.close_connection = True
        ip = (self.headers.get("X-Helm-Ip") or "?")[:45]
        return {"allowed": True, "ip": ip, "rule": "mobile", "via_proxy": True}

    def permitted(self, method, path):
        return allowed(method, path)

    def max_body(self):
        return MAX_BODY

    def open_session(self, data, ip):
        return devices.open_session(data, ip)

    def _dispatch(self, method, path):
        self.access = self.caller()
        ip = self.access["ip"]
        self.session = None
        stream = self.rfile
        try:
            if not devices.enabled(self.desk) or not self.permitted(method, path):
                raise ApiError("404", 404)
            length = self.body_length()
            if length > self.max_body():
                self.close_connection = True
                raise ApiError(_("Requête trop grosse"), 413)
            body = stream.read(length)
            self.rfile = io.BytesIO(body)
            if (method, path) in PUBLIC:
                data = self.json()
                if path == "/m/challenge":
                    return self.send_json(devices.challenge())
                return self.send_json(devices.pair(data, ip, self.desk) if path == "/m/pair" else self.open_session(data, ip))
            self.session, self.device = devices.authenticate(self.headers, method, self.path, body, self.desk)
            if path == "/m/device":
                devices.revoke(self.device["id"])
                return self.send_json({"ok": True})
            self.check(method, api_path(path))
            self.call_route(method, api_path(path))
        except ApiError as e:
            self.send_json({"error": str(e), **getattr(e, "more", {})}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                self.send_json({"error": _("Erreur interne du serveur (détail dans son journal)")}, 500)
            except OSError:
                pass
        finally:
            self.rfile = stream

    def still_allowed(self):
        return devices.still_valid(self.session)


FORWARDED = ("Forwarded", "X-Forwarded-For", "X-Real-Ip", "Cf-Connecting-Ip", "Via")


class DeskHandler(MobileHandler):
    """Requêtes arrivées par l'entrée directe (blinkercode/desk.py), avec les mêmes signatures.

    - Un PC : les routes de l'interface web selon ses droits. Les actions sensibles demandent le mot de passe, comme sur le web.
    - Un téléphone, qui s'annonce : exactement ce que la passerelle lui laisserait. L'annonce ne donne rien : chaque sorte
      d'appareil a ses signatures et ses sessions."""
    disable_nagle_algorithm = True

    def _dispatch(self, method, path):
        phone = self.headers.get("X-Helm-App") == "phone"
        self.mobile, self.desk = phone, not phone
        # Entrée fermée : l'application doit la voir comme un serveur injoignable. Et rien ne passe par un proxy, qui
        # cacherait une adresse d'Internet derrière la sienne.
        if desk.desk.shut or not (desk.phones() if phone else devices.enabled(True)) or any(h in self.headers for h in FORWARDED):
            self.close_connection = True
            return
        super()._dispatch(method, path)

    def caller(self):
        return {"allowed": True, "ip": self.client_address[0], "rule": "desk", "via_proxy": False}

    def permitted(self, method, path):
        if self.mobile:
            return allowed(method, path)
        return (method, path) in PUBLIC or (method, path) == ("DELETE", "/m/device") or bool(api_path(path))

    def check(self, method, path):
        if self.mobile:
            return
        right = desk.needed(method, path)
        if right and not self.may(right):
            raise ApiError(_("Ce PC n'a pas ce droit : il se donne dans Mon compte › Appareils"), 403)
        self.mobile = not self.may("terminal")  # sans terminal, les limites du téléphone : ni mode sans garde-fou, ni commande

    def max_body(self):  # gros envoi (sauvegarde) : lu seulement pour une session ouverte
        return DESK_MAX_BODY if self.desk and devices.still_valid(self.headers.get("X-Helm-Session") or "") else MAX_BODY

    def open_session(self, data, ip):
        return desk.session(data, ip, self.desk)


class CtlHandler(Handler):
    """Commande « blinkercode », lancée sur le serveur par la personne à qui ces fichiers appartiennent (blinkercode/ctl.py)."""
    disable_nagle_algorithm = False

    def _dispatch(self, method, path):
        self.close_connection = True
        try:
            if method != "POST":
                raise ApiError("404", 404)
            self.send_json(ctl.call(path.strip("/"), self.json(100_000)) or {"ok": True})
        except ApiError as e:
            self.send_json({"error": str(e)}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self.send_json({"error": _("Erreur interne du serveur (détail dans son journal)")}, 500)


DESK_MAX_BODY = backup_file.MAX + 100_000
MAX_CONNECTIONS = 256


class Server(ThreadingHTTPServer):
    """Un thread par connexion, mais pas plus de MAX_CONNECTIONS à la fois (les suivantes sont fermées)."""
    daemon_threads = True
    allow_reuse_address = True
    _slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # page fermée en pleine réponse : rien à signaler
            super().handle_error(request, client_address)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


class MobileServer(Server):
    address_family = socket.AF_UNIX
    _slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def server_bind(self):
        self.socket.bind(self.server_address)
        self.server_name, self.server_port = "mobile", 0

    def get_request(self):
        return self.socket.accept()[0], ("mobile", 0)


class PortServer(Server):
    """Un port, une ou deux entrées : la page web en HTTP, et l'entrée directe des applications, chiffrée (blinkercode/desk.py).

    Une connexion chiffrée commence toujours par l'octet 0x16, une requête HTTP jamais : regardé sans être lu, dans le fil
    de la connexion. Une entrée fermée ne répond rien."""
    _direct = threading.BoundedSemaphore(64)

    def __init__(self, address):
        self.web, self.tls = False, None
        super().__init__(address, Handler)

    def finish_request(self, request, client_address):
        try:
            request.settimeout(Handler.timeout)
            first = request.recv(1, socket.MSG_PEEK)
        except OSError:  # muette, ou déjà partie
            return
        if first == b"\x16":
            if self.tls and desk.reachable(client_address[0]) and self._direct.acquire(blocking=False):
                try:
                    self.direct(request, client_address)
                finally:
                    self._direct.release()
        elif first and self.web:
            super().finish_request(request, client_address)

    def direct(self, request, client_address):
        try:
            request.settimeout(10)
            conn = self.tls.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError):  # pas notre application, ou certificat refusé en face
            return
        try:
            DeskHandler(conn, client_address, self)
        finally:
            try:  # fin annoncée : sans elle, un flux terminé passerait pour une coupure
                conn.settimeout(1)
                conn.unwrap()
            except (ssl.SSLError, OSError, ValueError):
                pass
            conn.close()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ssl.SSLError):
            super().handle_error(request, client_address)


_ports, _ports_lock = {}, threading.Lock()


class Door:
    """Une entrée ouverte sur un port. Le port s'ouvre avec la première, et se ferme avec la dernière."""

    def __init__(self, address, tls=None):
        self.address, self.tls = address, tls
        with _ports_lock:
            srv = _ports.get(address)
            if not srv:
                srv = _ports[address] = PortServer(address)
                threading.Thread(target=srv.serve_forever, daemon=True, name=f"blinkercode-{address[1]}").start()
            if tls:
                srv.tls = tls
            else:
                srv.web = True

    def close(self):
        with _ports_lock:
            srv = _ports[self.address]
            if self.tls:
                srv.tls = None
            else:
                srv.web = False
            if not srv.web and not srv.tls:
                del _ports[self.address]
                srv.shutdown()
                srv.server_close()


def start_ctl():
    """Socket de la commande « blinkercode », dans le dossier des réglages : lisible seulement par leur propriétaire."""
    path = ctl.SOCKET
    try:
        path.unlink(missing_ok=True)
        srv = MobileServer(str(path), CtlHandler)
        os.chmod(path, 0o600)
    except OSError as e:
        print(_("Commande « blinkercode » indisponible : {error}", error=e), flush=True)
        return
    threading.Thread(target=srv.serve_forever, daemon=True, name="blinkercode-ctl").start()


def start_mobile():
    """Socket lu par la passerelle (gateway.py), dans un dossier à part : c'est tout ce qu'elle voit de BlinkerCode."""
    path = config.DATA_DIR / "mobile" / "api.sock"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        path.unlink(missing_ok=True)
        srv = MobileServer(str(path), MobileHandler)
        os.chmod(path, 0o600)
    except OSError as e:
        print(_("Accès mobile indisponible : {error}", error=e), flush=True)
        return
    threading.Thread(target=srv.serve_forever, daemon=True, name="blinkercode-mobile").start()


def main():
    host = os.environ.get("BLINKERCODE_HOST", "0.0.0.0")
    port = int(os.environ.get("BLINKERCODE_PORT", "8787"))
    created = config.ensure_initialized()
    projects.root()
    desk.web.make = lambda: Door((host, port))
    desk.desk.make = lambda: Door((desk.bind(), desk.port()), desk.tls())
    with_web = config.get("web_enabled") is not False
    if with_web:
        print(_("BlinkerCode écoute sur http://{host}:{port}  ·  projets : {root}", host=host, port=port,
                root=config.get("projects_root")), flush=True)
    else:
        print(_("BlinkerCode démarre sans interface web  ·  projets : {root}", root=config.get("projects_root")), flush=True)
    if os.environ.get("BLINKERCODE_ACCESS_RESET") == "1":
        print(_("BLINKERCODE_ACCESS_RESET=1 : le réglage d'accès réseau est ignoré"), flush=True)
    elif access.current():
        print(_("Accès limité par le réglage « Accès réseau » (Paramètres › Sécurité)"), flush=True)
    elif access.ENV_NETS:
        print(_("Accès limité à : {networks}", networks=", ".join(map(str, access.ENV_NETS))), flush=True)
    if os.environ.get("BLINKERCODE_TMUX_SOCKET"):
        print(_("tmux de l'hôte : {socket}", socket=os.environ["BLINKERCODE_TMUX_SOCKET"]), flush=True)
    if created:  # jamais en clair dans les journaux (Docker, Coolify) : seulement le fichier, lisible par toi seul
        print(_("Mot de passe initial écrit dans {path} (supprimé dès que tu changes le mot de passe)",
                path=config.DATA_DIR / "mot-de-passe-initial.txt"), flush=True)
    legacy.rename_sessions()
    events.start()
    usage.start_loop()
    schedules.start()
    watchdog.start()
    routine.start()
    delegate.serve()
    start_mobile()
    start_ctl()
    gateway_setup.refresh()
    installer.watch()  # installation en cours pendant un redémarrage
    mobile_app.refresh()
    if with_web:
        desk.web.start()  # port déjà pris : BlinkerCode s'arrête, comme toujours
    desk.start()
    selfupdate.started()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
