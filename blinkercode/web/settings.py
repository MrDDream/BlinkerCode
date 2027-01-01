"""Routes : réglages, notifications, comptes Git."""
import os
import re
from pathlib import Path

from .. import access, agents, claude, config, delegate, deployer, forges, localai, notify, oidc, totp, usage
from ..i18n import _
from ..util import ApiError, log_activity
from .account import _avatar_version, clean_name, system_user
from .auth import begin_attempt, end_attempt, make_token, revoke_sessions
from .routing import route


@route("POST", r"/api/notify/test")
def r_notify_test(req, m):
    err = notify.send("BlinkerCode", _("Les notifications fonctionnent."), click=notify.public_url(), wait=True)
    if err:
        raise ApiError(err, 502)
    return {"ok": True}


# Comptes Git liés (GitHub, GitLab, Gitea, Forgejo, Codeberg)
@route("GET", r"/api/forges")
def r_forges(req, m):
    return forges.list_public()


@route("POST", r"/api/forges")
def r_forge_add(req, m):
    d = req.json()
    f = forges.add(d.get("kind", ""), d.get("url", ""), d.get("token", ""), d.get("access") or "write")
    log_activity(_("Compte {forge} « {user} » lié", forge=forges.KINDS[f["kind"]][2], user=f["user"]), "git")
    return f


@route("DELETE", r"/api/forges/(?P<id>[0-9a-f]{8})")
def r_forge_del(req, m):
    forges.remove(m["id"])
    return {"ok": True}


@route("GET", r"/api/forges/(?P<id>[0-9a-f]{8})/repos")
def r_forge_repos(req, m):
    return forges.repos(m["id"], fresh=req.q("fresh") == "1")


SETTING_KEYS = ("projects_root", "coolify_url", "coolify_public_url", "coolify_project_uuid",
                "coolify_server_uuid", "coolify_environment", "domain_suffix", "default_mode", "claude_bin",
                "dokploy_url", "dokploy_public_url", "dokploy_project_id", "dokploy_environment_id",
                "dokploy_server_id",
                "ntfy_url", "public_url", "notify_service", "gotify_url",
                "local_ai_url", "default_agent", "language", "display_name",
                *(k for a in agents.others() for k in (a.bin_key, a.mode_key)))


@route("GET", r"/api/settings")
def r_settings(req, m):
    out = {k: config.get(k) for k in SETTING_KEYS}
    out["coolify_token_set"] = bool(config.get("coolify_token"))
    out["dokploy_token_set"] = bool(config.get("dokploy_token"))
    out["deploy_provider"] = deployer.provider_id()
    out["local_ai_key_set"] = bool(config.get("local_ai_key"))
    out["ntfy_token_set"] = bool(config.get("ntfy_token"))
    out["gotify_token_set"] = bool(config.get("gotify_token"))
    out["discord_webhook_set"] = bool(config.get("discord_webhook"))
    out["notify_service"] = notify.service() or "off"
    out["password_from_env"] = bool(os.environ.get("BLINKERCODE_PASSWORD"))
    out["totp"] = totp.status()
    out["notify_done"] = config.get("notify_done") is not False
    out["notify_server"] = config.get("notify_server") is not False
    out["notify_quota"] = config.get("notify_quota") is not False
    out["usage_every"] = usage.every()
    out["modes"] = sorted(claude.MODES)
    for a in agents.others():  # codex_usage_every, codex_default_mode, codex_modes…
        out[a.usage_key] = usage.every(a.usage_key)
        out[a.mode_key] = a.default_mode()
        out[a.id + "_modes"] = [x["id"] for x in a._MODES]
    out["agy_delegate"] = delegate.agy_added()
    out["agents_delegate"] = config.get("agents_delegate") is not False
    out["language"] = config.get("language") or "en"
    out["display_name"] = config.get("display_name") or ""
    out["system_user"] = system_user()
    out["avatar"] = _avatar_version()
    out["update_check"] = config.get("update_check") is not False
    out["agents"] = agents.public_info()
    out["access"] = config.get("access") or {}
    for k in ("oidc_issuer", "oidc_client_id", "oidc_allowed_emails", "oidc_group", "oidc_label"):
        out[k] = config.get(k) or ""
    out["oidc_client_secret_set"] = bool(config.get("oidc_client_secret"))
    out["oidc"] = oidc.status()
    out["oidc_redirect"] = req.oidc_redirect()
    out["access_info"] = access.summary()
    return out


@route("GET", r"/api/local-ai")
def r_local_ai(req, m):
    return localai.status()


@route("GET", r"/api/access/whoami")
def r_whoami(req, m):
    """Ce que voit le serveur pour cette requête (aide à régler l'accès par domaine)."""
    ev = req.access
    cfg = access.current()
    return {"direct": req.client_address[0], "forwarded_for": req.headers.get("X-Forwarded-For") or "",
            "real_ip": req.headers.get("X-Real-Ip") or "", "host": req.headers.get("Host") or "",
            "proto": req.headers.get("X-Forwarded-Proto") or "", "ip": ev["ip"], "rule": ev["rule"],
            "via_proxy": ev["via_proxy"],
            "source": "settings" if cfg else ("env" if access.ENV_NETS else "open")}


@route("PUT", r"/api/settings")
def r_settings_put(req, m):
    d = req.json()
    if d.get("new_password"):  # vérifié avant d'enregistrer quoi que ce soit
        if os.environ.get("BLINKERCODE_PASSWORD"):
            raise ApiError(_("Le mot de passe est fixé par BLINKERCODE_PASSWORD"))
        handle = begin_attempt(req.client_ip())
        if not handle:
            raise ApiError(_("Trop de tentatives, réessaie dans quelques minutes"), 429)
        if not isinstance(d.get("current_password"), str) or not config.check_password(d["current_password"]):
            raise ApiError(_("Mot de passe actuel incorrect"), 403)
        end_attempt(handle)
        if len(d["new_password"]) < 8:
            raise ApiError(_("8 caractères minimum"))
    vals = {k: str(d[k]).strip() for k in SETTING_KEYS if k in d}
    if "default_mode" in vals and vals["default_mode"] not in claude.MODES:
        raise ApiError(_("Mode inconnu"))
    if "default_agent" in vals and vals["default_agent"] not in ("", *agents.AGENTS):
        raise ApiError(_("Agent inconnu"))
    for a in agents.others():
        if a.mode_key in vals and vals[a.mode_key] not in a.mode_ids():
            raise ApiError(_("Mode inconnu"))
    if "language" in vals and vals["language"] not in config.LANGUAGES:
        raise ApiError(_("Langue inconnue"))
    if "display_name" in vals:
        vals["display_name"] = clean_name(vals["display_name"])
    if "agents_delegate" in d:
        vals["agents_delegate"] = bool(d["agents_delegate"])
    if "update_check" in d:
        vals["update_check"] = bool(d["update_check"])
    if "projects_root" in vals and vals["projects_root"]:
        root = Path(vals["projects_root"]).expanduser()
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ApiError(_("Impossible d'utiliser {path} : {error}", path=root, error=e.strerror)) from None
        if not os.access(root, os.W_OK):
            raise ApiError(_("Pas de droit d'écriture sur {path}", path=root))
    if "local_ai_url" in vals:
        vals["local_ai_url"] = localai.clean_url(vals["local_ai_url"])
    if d.get("local_ai_key"):
        vals["local_ai_key"] = "".join(str(d["local_ai_key"]).split())[:500]
    if d.get("clear_local_ai_key") or vals.get("local_ai_url") == "":
        vals["local_ai_key"] = ""
    if d.get("coolify_token"):
        vals["coolify_token"] = d["coolify_token"].strip()
    if d.get("clear_coolify_token"):
        vals["coolify_token"] = ""
    if d.get("dokploy_token"):
        vals["dokploy_token"] = str(d["dokploy_token"]).strip()
    if d.get("clear_dokploy_token"):
        vals["dokploy_token"] = ""
    if "deploy_provider" in d:
        if d["deploy_provider"] not in ("", *deployer.MODULES):
            raise ApiError(_("Outil de déploiement inconnu"))
        vals["deploy_provider"] = d["deploy_provider"]
    for k in ("coolify_url", "dokploy_url", "coolify_public_url", "dokploy_public_url"):
        if vals.get(k) and not re.match(r"^https?://[^\s]+$", vals[k]):
            raise ApiError(_("Adresse attendue sous la forme http(s)://…"))
    if d.get("ntfy_token"):
        vals["ntfy_token"] = d["ntfy_token"].strip()
    if d.get("clear_ntfy_token"):
        vals["ntfy_token"] = ""
    for key in ("gotify_token", "discord_webhook"):
        if d.get(key):
            vals[key] = d[key].strip()
        if d.get("clear_" + key):
            vals[key] = ""
    for key in ("notify_done", "notify_server", "notify_quota"):
        if key in d:
            vals[key] = bool(d[key])
    for key in ("usage_every", *(a.usage_key for a in agents.others())):
        if key in d:
            try:
                vals[key] = int(d[key])
            except (TypeError, ValueError):
                raise ApiError(_("Délai d'actualisation invalide")) from None
            if vals[key] not in usage.USAGE_EVERY:
                raise ApiError(_("Délai d'actualisation invalide"))
    if "notify_service" in vals and vals["notify_service"] not in (*notify.SERVICES, "off"):
        raise ApiError(_("Service de notification inconnu"))
    try:
        if vals.get("ntfy_url"):
            notify._split(vals["ntfy_url"])
        if vals.get("gotify_url"):
            vals["gotify_url"] = notify.check_gotify(vals["gotify_url"])
        if vals.get("discord_webhook"):
            notify.check_discord(vals["discord_webhook"])
    except ValueError as e:
        raise ApiError(str(e)) from None
    if vals.get("public_url") and not re.match(r"^https?://[^\s/]+(:\d+)?/?$", vals["public_url"]):
        raise ApiError(_("Adresse de BlinkerCode attendue sous la forme http://192.168.1.10:8787"))
    revoke_after = False
    oidc_keys = ("oidc_issuer", "oidc_client_id", "oidc_allowed_emails", "oidc_group", "oidc_label")
    if any(k in d for k in oidc_keys) or d.get("oidc_client_secret") or "oidc_enabled" in d:
        for k in oidc_keys:
            if k in d:
                vals[k] = str(d[k] or "").strip()[:2000]
        if vals.get("oidc_issuer"):
            vals["oidc_issuer"] = oidc.check_issuer(vals["oidc_issuer"])
        if d.get("oidc_client_secret"):
            vals["oidc_client_secret"] = str(d["oidc_client_secret"]).strip()
        if d.get("clear_oidc_client_secret"):
            vals["oidc_client_secret"] = ""
        # Nouveau fournisseur ou nouveau client : il faut refaire un test avant d'imposer l'OIDC
        if any(k in vals and vals[k] != (config.get(k) or "") for k in ("oidc_issuer", "oidc_client_id", "oidc_client_secret")):
            vals["oidc_tested"] = False
            vals["oidc_enabled"] = False
        if "oidc_enabled" in d:
            want = bool(d["oidc_enabled"])
            if want and not (vals.get("oidc_tested", config.get("oidc_tested"))):
                raise ApiError(_("Teste d'abord la connexion OIDC : tant qu'elle n'a pas réussi, le mot de passe reste actif"))
            if want and not ((vals.get("oidc_allowed_emails", config.get("oidc_allowed_emails")) or "").strip()
                             or (vals.get("oidc_group", config.get("oidc_group")) or "").strip()):
                raise ApiError(_("Indique au moins une adresse e-mail ou un groupe autorisé"))
            vals["oidc_enabled"] = want
        if any(k in vals and vals[k] != config.get(k) for k in ("oidc_enabled", "oidc_allowed_emails", "oidc_group",
                                                                  "oidc_issuer", "oidc_client_id")):
            revoke_after = True
    if "access" in d:
        cfg = access.clean(d["access"])
        if access.active(cfg) and os.environ.get("BLINKERCODE_ACCESS_RESET") != "1":
            ev = access.evaluate(req.client_address[0], req.headers, cfg)
            if not ev["allowed"]:
                raise ApiError(_("Ce réglage te couperait l'accès (ton adresse vue : {ip}, {rule}). "
                                 "Ajoute ton réseau ou ton IP avant d'enregistrer.", ip=ev["ip"], rule=ev["rule"].lower()))
        vals["access"] = cfg
    config.update(**vals)
    deployer.invalidate()
    if revoke_after:  # qui peut se connecter a changé : les sessions existantes ne valent plus
        revoke_sessions(req)
    if d.get("new_password"):
        config.set_password(d["new_password"])
        req.extra_headers.append(("Set-Cookie", req.cookie_header(make_token())))
    return {"ok": True}
