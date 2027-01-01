"""Routes : fichiers joints, délégations, appareils, passerelle, application mobile."""
from .. import attachments, delegate, desk, desktop_app, devices, gateway_setup, mobile_app
from ..i18n import _
from ..util import ApiError
from .agents import send_open
from .routing import S, SAFE_INLINE, route


# Fichiers joints aux messages : création, morceaux (reprise à `offset`), aperçu
@route("POST", r"/api/projects/" + S + r"/attachments")
def r_attachment_create(req, m):
    d = req.json()
    return attachments.create(m["slug"], d.get("name"), d.get("size"), req.q("branch") or None)


@route("PUT", r"/api/attachments/(?P<id>[0-9a-f]{16})")
def r_attachment_write(req, m):
    length = req.body_length()
    if length > attachments.MAX_CHUNK or not req.q("offset").isdigit():
        raise ApiError(_("Morceau de fichier invalide"), 413 if length > attachments.MAX_CHUNK else 400)
    return attachments.write(m["id"], req.number("offset", high=2**62), req.rfile.read(length))


@route("GET", r"/api/attachments/(?P<id>[0-9a-f]{16})")
def r_attachment(req, m):
    image = attachments.embedded_content(m["id"])
    if image:
        req.send_response(200)
        req.send_header("Content-Type", image[0])
        req.send_header("Content-Length", str(len(image[1])))
        req.send_header("Content-Disposition", "inline")
        req.send_header("X-Content-Type-Options", "nosniff")
        req.send_header("Cache-Control", "private, max-age=86400")
        req.end_headers()
        req.wfile.write(image[1])
        return Ellipsis
    given = attachments.open_given(m["id"])
    if given:
        return send_open(req, *given)
    if req.q("status"):
        return attachments.status(m["id"])
    info, f = attachments.content(m["id"])
    inline = info["type"] in SAFE_INLINE and info["type"] != "image/svg+xml"
    req.send_response(200)
    req.send_header("Content-Type", info["type"] if inline else "application/octet-stream")
    req.send_header("Content-Length", str(f.stat().st_size))
    req.send_header("Content-Disposition", "inline" if inline else "attachment")
    req.send_header("X-Content-Type-Options", "nosniff")
    req.send_header("Cache-Control", "private, max-age=86400")
    req.end_headers()
    with open(f, "rb") as h:
        while chunk := h.read(262_144):
            req.wfile.write(chunk)
    return Ellipsis


@route("DELETE", r"/api/attachments/(?P<id>[0-9a-f]{16})")
def r_attachment_delete(req, m):
    attachments.delete(m["id"])


# Délégation d'une sous-tâche à un autre agent
@route("GET", r"/api/delegations")
def r_delegations(req, m):
    return delegate.listing()


@route("POST", r"/api/projects/" + S + r"/delegations")
def r_delegation_create(req, m):
    d = req.json()
    return delegate.create(m["slug"], str(d.get("agent") or ""), d.get("prompt"), str(d.get("mode") or ""), d.get("isolated") is True,
                           req.q("branch") or None, str(d.get("source") or "claude"), trust=d.get("trust") is True, model=d.get("model"))


@route("POST", r"/api/delegations/(?P<id>[0-9a-f]{16})/(?P<act>approve|refuse|stop)")
def r_delegation_act(req, m):
    d = req.json()
    if m["act"] == "approve":
        isolated = d.get("isolated")
        return delegate.approve(m["id"], str(d.get("mode") or ""), isolated if isinstance(isolated, bool) else None,
                                d.get("trust") is True)
    return delegate.refuse(m["id"]) if m["act"] == "refuse" else delegate.stop(m["id"])


@route("POST", r"/api/agents/antigravity/delegate")
def r_agy_delegate(req, m):
    delegate.agy_configure(req.json().get("on") is True)


# Appareils mobiles (gérés depuis l'interface web seulement : ces routes ne sont pas ouvertes à la passerelle)
@route("GET", r"/api/devices")
def r_devices(req, m):
    return devices.public()


@route("PUT", r"/api/devices")
def r_devices_put(req, m):
    d = req.json()
    gateway_setup.switch(d.get("enabled") is True, d.get("url"))
    mobile_app.refresh()
    return devices.public()


@route("GET", r"/api/gateway")
def r_gateway(req, m):
    return gateway_setup.info()


@route("POST", r"/api/gateway")
def r_gateway_install(req, m):
    return gateway_setup.install(req.json())


@route("DELETE", r"/api/gateway")
def r_gateway_remove(req, m):
    return gateway_setup.remove()


@route("GET", r"/api/gateway/networks")
def r_gateway_networks(req, m):
    return gateway_setup.networks()


@route("GET", r"/api/gateway/check")
def r_gateway_check(req, m):
    return gateway_setup.check()


@route("POST", r"/api/devices/pair")
def r_devices_pair(req, m):
    return desk.pair_phone()


@route("DELETE", r"/api/devices/pair")
def r_devices_pair_cancel(req, m):
    devices.cancel_pairing()


@route("POST", r"/api/devices/(?P<id>[0-9a-f]{16})/(?P<act>approve|refuse)")
def r_device_decide(req, m):
    devices.decide(m["id"], m["act"] == "approve", req.json().get("rights"))
    return devices.public()


@route("PATCH", r"/api/devices/(?P<id>[0-9a-f]{16})")
def r_device_rename(req, m):
    devices.rename(m["id"], req.json().get("name"))
    return devices.public()


@route("DELETE", r"/api/devices/(?P<id>[0-9a-f]{16})")
def r_device_revoke(req, m):
    devices.revoke(m["id"])
    return devices.public()


# Application Android : version disponible sur ce serveur, puis le fichier
@route("GET", r"/api/app")
def r_app(req, m):
    mobile_app.refresh()
    return mobile_app.info()


# Application Windows : pareil ; elle contrôle elle-même la signature
@route("GET", r"/api/app/windows")
def r_app_windows(req, m):
    desktop_app.refresh()
    return desktop_app.info()


@route("GET", r"/api/app/windows/exe")
def r_app_windows_exe(req, m):
    card, f = desktop_app.latest()
    if not card:
        raise ApiError(_("Fichier introuvable"), 404)
    return send_open(req, f.name, "application/octet-stream", open(f, "rb"))


@route("GET", r"/api/app/linux/(deb|rpm)")
def r_app_linux(req, m):
    desktop_app.refresh(m.group(1))
    return desktop_app.info(m.group(1))


@route("GET", r"/api/app/linux/(deb|rpm)/file")
def r_app_linux_file(req, m):
    card, f = desktop_app.latest(m.group(1))
    if not card:
        raise ApiError(_("Fichier introuvable"), 404)
    return send_open(req, f.name, "application/octet-stream", open(f, "rb"))


@route("GET", r"/api/app/apk")
def r_app_apk(req, m):
    version, f = mobile_app.latest()
    if not f:
        raise ApiError(_("Fichier introuvable"), 404)
    return send_open(req, f"BlinkerCode-{version}.apk", "application/vnd.android.package-archive", open(f, "rb"))
