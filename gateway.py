#!/usr/bin/env python3
"""Passerelle mobile de BlinkerCode : le seul service que l'application Android joint, par Internet (derrière un proxy
HTTPS), ou seulement par le réseau local ou un VPN (BLINKERCODE_GATEWAY_PRIVATE=1 : toute adresse publique est refusée).

    BLINKERCODE_MOBILE_SOCKET=/run/blinkercode/api.sock python3 gateway.py      # écoute sur 0.0.0.0:8788

Elle relaie quelques routes vers BlinkerCode par un socket Unix, et répond 404 à tout le reste. Elle ne connaît aucun
secret et ne décide pas qui entre : BlinkerCode vérifie la signature de chaque requête (blinkercode/devices.py)."""
import http.client
import ipaddress
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from blinkercode.mobile_routes import MAX_BODY, allowed


def env(key, default):  # HELMSHELL_… : passerelle installée avant le changement de nom
    return os.environ.get("BLINKERCODE_" + key) or os.environ.get("HELMSHELL_" + key) or default


SOCKET = env("MOBILE_SOCKET", "/run/blinkercode/api.sock")
PRIVATE = env("GATEWAY_PRIVATE", "") == "1"  # sans proxy devant : ni adresse publique, ni en-tête de proxy
RATE, BURST = 25, 100          # requêtes par seconde et par IP
MAX_CONNECTIONS, MAX_PER_IP = 200, 30
SEND = ("X-Helm-Session", "X-Helm-Time", "X-Helm-Nonce", "X-Helm-Sig", "Content-Type")
BACK = ("Content-Type", "Content-Length", "Content-Disposition", "Cache-Control", "X-Accel-Buffering")
TARGET_RE = re.compile(r"/m/[\x21-\x7e]*")


class Upstream(http.client.HTTPConnection):
    def __init__(self, timeout=90):
        super().__init__("blinkercode", timeout=timeout)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def client_ip(peer, forwarded):
    """Dernière adresse publique annoncée par les proxys (les précédentes sont falsifiables), sinon la plus proche."""
    hops = [h.strip() for h in (forwarded or "").split(",") if h.strip()][-10:]
    last = peer
    for hop in reversed(hops):
        try:
            ip = ipaddress.ip_address(hop)
        except ValueError:
            break
        last = str(ip)
        if ip.is_global:
            break
    return last


def public(ip):
    """Adresse d'Internet ? 100.64.0.0/10 (Tailscale, NetBird) n'en est pas une."""
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return True


_buckets, _open, _lock = {}, {}, threading.Lock()


def _key(ip):
    try:
        a = ipaddress.ip_address(ip)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if a.version == 6 else ip
    except ValueError:
        return ip


def take(ip):
    now = time.monotonic()
    with _lock:
        if len(_buckets) > 10_000:
            for k in [k for k, (_n, t) in _buckets.items() if now - t > 60]:
                del _buckets[k]
        n, t = _buckets.get(ip, (BURST, now))
        n = min(BURST, n + (now - t) * RATE)
        _buckets[ip] = (n - 1 if n >= 1 else n, now)
        return n >= 1


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "gateway", ""
    disable_nagle_algorithm = True  # sinon chaque réponse attend 40 ms
    timeout = 30

    def log_message(self, *args):
        pass

    def refuse(self, status):
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def relay(self):
        ip = self.client_address[0]
        if not PRIVATE:
            ip = client_ip(ip, ",".join(self.headers.get_all("X-Forwarded-For") or []))
        key = _key(ip)
        if not take(key):
            return self.refuse(429)
        length = (self.headers.get("Content-Length") or "0").strip()
        if (not TARGET_RE.fullmatch(self.path) or not allowed(self.command, self.path.split("?")[0])
                or self.headers.get("Transfer-Encoding")):
            return self.refuse(404)
        if not length.isdigit():
            return self.refuse(400)
        if int(length) > MAX_BODY:
            return self.refuse(413)
        with _lock:
            if _open.get(key, 0) >= MAX_PER_IP:
                busy = True
            else:
                busy = False
                _open[key] = _open.get(key, 0) + 1
        if busy:
            return self.refuse(429)
        try:
            self.forward(ip, int(length))
        finally:
            with _lock:
                _open[key] -= 1
                if not _open[key]:
                    del _open[key]

    def forward(self, ip, length):
        body = self.rfile.read(length) if length else b""
        if len(body) != length:
            self.close_connection = True
            return
        up, started = Upstream(270 if self.path.startswith("/m/api/alerts?") else 90), False  # alertes : attente voulue
        try:
            headers = {k: self.headers[k] for k in SEND if self.headers.get(k)}
            headers.update({"X-Helm-Ip": ip, "Content-Length": str(length)})
            up.request(self.command, self.path, body=body, headers=headers)
            r = up.getresponse()
            started = True
            self.send_response(r.status)
            for k in BACK:
                if r.headers.get(k):
                    self.send_header(k, r.headers[k])
            self.send_header("X-Content-Type-Options", "nosniff")
            if r.headers.get("Content-Length") is None:   # flux en direct : se termine avec la connexion
                self.close_connection = True
                self.send_header("Connection", "close")
            self.end_headers()
            while chunk := r.read1(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
        except (OSError, http.client.HTTPException):
            self.close_connection = True
            if not started:
                self.refuse(502)
        finally:
            up.close()

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = relay


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def handle_error(self, request, client_address):
        pass

    def process_request(self, request, client_address):
        if PRIVATE and public(client_address[0]):  # port redirigé depuis Internet par erreur
            self.shutdown_request(request)
        elif self.slots.acquire(blocking=False):
            super().process_request(request, client_address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


if __name__ == "__main__":
    host, port = env("GATEWAY_HOST", "0.0.0.0"), int(env("GATEWAY_PORT", "8788"))
    print(f"Passerelle mobile sur {host}:{port} → {SOCKET}", flush=True)
    try:
        Server((host, port), Handler).serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
