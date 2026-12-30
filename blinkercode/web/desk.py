"""Routes : administration depuis un PC, et interface web ouverte ou non. Aucune n'est ouverte à la passerelle mobile."""
from .. import desk, devices, preview
from .auth import confirm
from .routing import route


@route("GET", r"/api/desk")
def r_desk(req, m):
    return desk.info()


@route("PUT", r"/api/desk")
def r_desk_put(req, m):
    d = req.json()
    confirm(req, d)
    return desk.configure(d.get("enabled") is True, d.get("hosts"))


@route("POST", r"/api/desk/pair")
def r_desk_pair(req, m):
    d = req.json()
    confirm(req, d)  # ce lien donne la main sur le serveur : une session laissée ouverte ne suffit pas
    return desk.pair(d.get("rights"), d.get("start") is True)


@route("PUT", r"/api/desk/web")
def r_desk_web(req, m):
    d = req.json()
    confirm(req, d)
    return desk.set_web(d.get("on") is True)


@route("GET", r"/api/device")
def r_device(req, m):
    """L'appareil qui demande : son nom et ses droits. Un navigateur les a tous."""
    d = getattr(req, "device", None)
    return {"id": d["id"], "name": d["name"], "rights": d.get("rights") or []} if d else {"id": "", "name": "", "rights": list(devices.RIGHTS)}


@route("PUT", r"/api/devices/(?P<id>[0-9a-f]{16})/rights")
def r_device_rights(req, m):
    d = req.json()
    if devices.gains(m["id"], d.get("rights")):  # retirer un droit, ou régler un téléphone, ne demande rien de plus
        confirm(req, d)
    desk.set_rights(m["id"], d.get("rights"))
    preview.close_phones()
    return devices.public()
