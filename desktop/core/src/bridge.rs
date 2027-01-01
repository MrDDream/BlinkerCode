//! Ce que l'interface demande : ses fichiers, « /api/… » (signé puis envoyé à la passerelle) et « /app/… » (le PC lui-même).
//! La même fonction sert la fenêtre (protocole privé de Tauri) et Chrome pendant les essais.
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use http::{Method, Request, Response, StatusCode, header};
use serde_json::{Value, json};
use tokio::sync::watch;

use crate::alerts::{Alerts, Note, page, tag};
use crate::client::{Client, Way};
use crate::link::PairLink;
use crate::live::Live;
use crate::save::Saving;
use crate::site::Sites;
use crate::store::Settings;
use crate::term::Terms;
use crate::tunnel::{Answers, Secret, Ssh};
use crate::{Error, LinkError};

/// Comme l'interface web : aucun script extérieur. Le seul cadre permis est celui de l'aperçu d'un site (site.rs).
const CSP: &str = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data: blob: https:; \
    connect-src 'self'; object-src 'none'; frame-src {site}; frame-ancestors 'none'; base-uri 'none'; form-action 'none'";
/// Réponse du serveur ouverte seule (logo SVG d'un projet…) : jamais une page de l'application.
const INERT: &str = "default-src 'none'; style-src 'unsafe-inline'; sandbox";

/// Fenêtre d'où vient une demande : posée par l'application, jamais par la page.
#[derive(Clone)]
pub struct Caller(pub String);
pub const MAIN: &str = "main";
/// Début du nom d'une fenêtre qui ne montre qu'une conversation, et leur nombre au plus.
pub const TALK: &str = "talk-";
const TALKS: usize = 8;

/// Conversation : projet, branche (vide : la principale), IA.
type Talk = (String, String, String);

/// Ce que seule l'application peut faire.
pub trait Host: Send + Sync {
    /// Fichier de l'interface et son type.
    fn asset(&self, path: &str) -> Option<(Vec<u8>, &'static str)>;
    /// Ouvre une adresse http(s) dans le navigateur.
    fn browse(&self, url: &str) -> Result<(), String>;
    /// Montre une notification, à la place de celle qui a la même étiquette.
    fn notify(&self, n: &Note);
    fn dismiss(&self, tag: &str);
    /// Fenêtre qui a le clavier.
    fn focused(&self) -> Option<String>;
    /// Ouvre une fenêtre qui ne montre que cette page.
    fn detach(&self, label: &str, page: &str) -> Result<(), String>;
    /// La ramène devant, la ferme, la nomme dans la barre des tâches.
    fn raise(&self, label: &str);
    fn close(&self, label: &str);
    fn title(&self, label: &str, text: &str);
    /// Rend effectifs les choix de la personne ; une erreur les annule.
    fn apply(&self, before: &Settings, after: &Settings) -> Result<(), String>;
    /// Ce que l'interface doit savoir du système : Windows Hello (« ready », « absent », « unknown »), notifications coupées, raccourci déjà pris.
    fn status(&self) -> Value;
    /// Demande à Windows de vérifier que c'est bien la personne. Bloque jusqu'à sa réponse.
    fn verify(&self) -> Result<bool, String>;
    /// Image de l'écran, en PNG, sans la petite fenêtre. Bloque un instant.
    fn shot(&self) -> Result<Vec<u8>, String>;
    /// Nom du PC et système, montrés dans BlinkerCode.
    fn machine(&self) -> (String, String);
    /// L'interface nomme alors les réglages de Linux, et cache ce qui n'y existe pas encore.
    fn linux(&self) -> bool { self.machine().1.starts_with("Linux") }
    fn copy(&self, text: &str) -> Result<(), String>;
    /// Boutons dessinés par l'interface, pour la fenêtre `from` : « minimize », « maximize », « close », « drag » ; « state » ne change rien. Vrai si agrandie.
    /// Petite fenêtre : « quick-hide », « quick-show », « quick-drag » ; « main » montre la grande.
    fn window(&self, from: &str, act: &str) -> Result<bool, String>;
    /// Ce qui installe l'application sur ce PC. Rien : elle n'a pas été installée par un paquet, et ne se met pas à jour.
    fn kind(&self) -> Option<crate::update::Kind>;
    /// Installe ce fichier, déjà contrôlé, puis ferme l'application, qui se rouvre. Peut attendre un mot de passe ; « refused » : la personne a dit non.
    fn install(&self, file: &Path, o: &crate::update::Offer) -> Result<(), String>;
    /// Clé publique des mises à jour.
    fn update_key(&self) -> String { crate::update::KEY.into() }
    /// Dossier Téléchargements.
    fn downloads(&self) -> Result<PathBuf, String>;
    /// Montre un fichier dans l'explorateur, sans l'ouvrir.
    fn reveal(&self, path: &Path) -> Result<(), String>;
}

pub struct Bridge {
    pub client: Arc<Client>,
    pub live: Arc<Live>,
    pub host: Arc<dyn Host>,
    pub alerts: Alerts,
    /// Association ou réglage changé.
    pub changed: watch::Sender<u64>,
    /// Origine de la page, la seule qui puisse demander quelque chose.
    origin: String,
    csp: String,
    sites: Sites,
    terms: Terms,
    /// Conversations détachées, par fenêtre. Rien : la fenêtre se ferme, son nom n'est pas encore libre.
    talks: Mutex<BTreeMap<String, Option<Talk>>>,
    /// Fichiers enregistrés depuis l'ouverture : les seuls que l'interface puisse montrer.
    saved: Mutex<Vec<PathBuf>>,
}

type Reply = Response<Vec<u8>>;

fn reply(status: u16, kind: &str, body: Vec<u8>) -> Reply {
    Response::builder().status(status).header(header::CONTENT_TYPE, kind).header(header::CACHE_CONTROL, "no-store")
        .header(header::X_CONTENT_TYPE_OPTIONS, "nosniff").header(header::CONTENT_SECURITY_POLICY, INERT)
        .header(header::REFERRER_POLICY, "no-referrer").body(body).expect("réponse")
}

fn ok(v: &Value) -> Reply {
    reply(200, "application/json", v.to_string().into_bytes())
}

/// `code` : raison connue de l'interface, qui l'écrit dans la langue choisie.
fn failure(e: &Error) -> Reply {
    let (status, code, message) = match e {
        Error::Status { code, message, gone } => (*code, if *gone { "gone" } else { "" }, message.clone()),
        Error::Net(why) => (503, "offline", why.clone()),
        Error::Unpaired => (401, "unpaired", String::new()),
        Error::Pending => (401, "pending", String::new()),
        Error::Closed => (404, "closed", String::new()),
        Error::Link(LinkError::Invalid) => (400, "link", String::new()),
        Error::Link(LinkError::Cleartext) => (400, "cleartext", String::new()),
        Error::Link(LinkError::Phone) => (400, "phone", String::new()),
        Error::Key(why) => (500, "key", why.clone()),
        Error::Host(why) => (500, "host", why.clone()),
        Error::Ssh(s) => return reply(409, "application/json", json!({ "error": s.text, "code": format!("ssh-{}", s.kind) }).to_string().into_bytes()),
    };
    // Une redirection ou un statut sans corps n'a pas de sens ici
    let status = if (400..600).contains(&status) { status } else { 502 };
    reply(status, "application/json", json!({ "error": message, "code": code }).to_string().into_bytes())
}

impl Bridge {
    /// `site` : adresse d'un aperçu (« {} » : son numéro) ; `frames` : les mêmes, comme les écrit une règle CSP.
    pub fn new(client: Arc<Client>, live: Arc<Live>, host: Arc<dyn Host>, origin: &str, site: &str, frames: &str) -> Self {
        let s = client.store.get();
        live.lock(s.lock);
        live.always(s.tray);
        Self { client, live, host, alerts: Alerts::default(), changed: watch::Sender::new(0), origin: origin.into(), csp: CSP.replace("{site}", frames), sites: Sites::new(site), terms: Terms::default(), talks: Mutex::default(), saved: Mutex::default() }
    }

    pub fn locked(&self) -> bool {
        self.live.peek().locked
    }

    /// Verrouille, si la personne a choisi Windows Hello.
    pub fn lock(&self) {
        if self.client.store.get().lock { self.live.lock(true); }
    }

    pub fn french(&self) -> bool {
        self.client.store.get().lang != "en"
    }

    /// Change la liste des conversations détachées, et le dit aux fenêtres.
    fn talks<T>(&self, f: impl FnOnce(&mut BTreeMap<String, Option<Talk>>) -> T) -> T {
        let mut all = self.talks.lock().expect("liste");
        let before = all.clone();
        let out = f(&mut all);
        if *all != before { self.live.talks(all.values().flatten().map(|(s, b, a)| json!({ "slug": s, "branch": b, "agent": a })).collect()); }
        out
    }

    fn window_of(&self, t: &Talk) -> Option<String> {
        self.talks.lock().expect("liste").iter().find(|(_, x)| x.as_ref() == Some(t)).map(|(l, _)| l.clone())
    }

    /// Montre la fenêtre de cette conversation ; faux si elle n'est pas détachée.
    pub fn raise(&self, slug: &str, branch: &str, agent: &str) -> bool {
        let label = self.window_of(&(slug.into(), branch.into(), agent.into()));
        if let Some(l) = &label { self.host.raise(l); }
        label.is_some()
    }

    /// La fenêtre d'une conversation n'existe plus.
    pub fn closed(&self, label: &str) {
        self.alerts.at(label, String::new());
        self.talks(|all| all.remove(label));
    }

    /// Nouvelle association, ou plus aucune : le direct et les alertes repartent de zéro.
    fn again(&self) {
        self.terms.clear();
        self.live.restart();
        self.changed.send_modify(|n| *n += 1);
    }

    /// Ce que demande la page d'un aperçu. Rien d'autre que le site n'est joignable par là.
    pub async fn site(&self, r: Request<Vec<u8>>) -> Reply {
        if self.locked() { return reply(403, "text/plain", Vec::new()); }
        let head = |n: header::HeaderName| r.headers().get(n).and_then(|v| v.to_str().ok()).unwrap_or_default();
        let host = r.uri().host().unwrap_or_else(|| head(header::HOST));
        let target = r.uri().path_and_query().map_or("/", |p| p.as_str());
        let p = self.sites.page(&self.client, r.method(), host, target, head(header::ACCEPT)).await;
        let kind = http::HeaderValue::from_str(&p.kind).unwrap_or(http::HeaderValue::from_static("application/octet-stream"));
        Response::builder().status(p.status).header(header::CONTENT_TYPE, kind).header(header::CACHE_CONTROL, "no-store")
            .header(header::REFERRER_POLICY, "same-origin").body(if r.method() == Method::HEAD { Vec::new() } else { p.body }).expect("réponse")
    }

    pub async fn handle(&self, r: Request<Vec<u8>>) -> Reply {
        let (parts, body) = r.into_parts();
        let path = parts.uri.path();
        let target = parts.uri.path_and_query().map_or(path, |p| p.as_str());
        let head = |n: &str| parts.headers.get(n).and_then(|v| v.to_str().ok());
        let own = |n: &str| head(n).is_none_or(|o| o == self.origin);
        if !path.starts_with("/api/") && !path.starts_with("/app/") {
            return if parts.method == Method::GET { self.asset(path) } else { reply(405, "text/plain", Vec::new()) };
        }
        // Une autre page (aperçu d'un site, par exemple) ne peut ni poser cet en-tête, ni se faire passer pour l'interface
        if !own("origin") || head("sec-fetch-site").is_some_and(|s| matches!(s, "cross-site" | "same-site")) || (parts.method != Method::GET && head("x-blinkercode") != Some("1")) {
            return reply(403, "text/plain", Vec::new());
        }
        // Verrouillée : l'interface ne reçoit que de quoi demander le déverrouillage
        if self.locked() && !matches!(path, "/app/state" | "/app/live" | "/app/unlock" | "/app/window") {
            return reply(423, "application/json", json!({ "error": "", "code": "locked" }).to_string().into_bytes());
        }
        let done = if path.starts_with("/api/") { self.api(parts.method.clone(), target, head("content-type"), body).await }
            else { self.app(parts.extensions.get::<Caller>().map_or(MAIN, |c| &c.0), &parts.method, path, parts.uri.query().unwrap_or_default(), &body).await };
        done.unwrap_or_else(|e| failure(&e))
    }

    fn asset(&self, path: &str) -> Reply {
        let name = if path == "/" { "index.html" } else { path.trim_start_matches('/') };
        let Some((data, kind)) = self.host.asset(name) else { return reply(404, "text/plain", Vec::new()) };
        let data = if name.ends_with(".html") && self.host.linux() { String::from_utf8_lossy(&data).replacen("<html ", "<html data-os=\"linux\" ", 1).into_bytes() } else { data };
        let mut r = reply(200, kind, data);
        r.headers_mut().insert(header::CONTENT_SECURITY_POLICY, self.csp.parse().expect("CSP"));
        r
    }

    async fn api(&self, method: Method, target: &str, kind: Option<&str>, body: Vec<u8>) -> Result<Reply, Error> {
        let r = self.client.api(method, target, body, kind).await?;
        let (status, headers) = (r.status(), r.headers().clone());
        let mut out = Response::builder().status(status).header(header::CONTENT_SECURITY_POLICY, INERT)
            .header(header::X_CONTENT_TYPE_OPTIONS, "nosniff").header(header::REFERRER_POLICY, "no-referrer");
        for h in [header::CONTENT_TYPE, header::CONTENT_DISPOSITION, header::CACHE_CONTROL] {
            let Some(v) = headers.get(&h) else { continue };
            // Même origine que l'interface : un fichier de projet ne doit pas pouvoir lui servir de script ni de style
            let code = h == header::CONTENT_TYPE && v.to_str().is_ok_and(|v| { let v = v.to_ascii_lowercase(); ["javascript", "ecmascript", "jscript", "livescript", "css", "wasm"].iter().any(|x| v.contains(x)) });
            out = if code { out.header(h, "text/plain; charset=utf-8") } else { out.header(h, v) };
        }
        Ok(out.body(r.bytes().await?.to_vec()).expect("réponse"))
    }

    async fn app(&self, from: &str, method: &Method, path: &str, query: &str, body: &[u8]) -> Result<Reply, Error> {
        let data: Value = serde_json::from_slice(body).unwrap_or(Value::Null);
        let text = |k: &str| data[k].as_str().unwrap_or_default().trim().to_owned();
        let link = || PairLink::parse(&text("link")).map_err(Error::Link);
        let done = |r: Result<(), String>| match r {
            Ok(()) => ok(&json!({ "ok": true })),
            Err(e) => reply(500, "application/json", json!({ "error": e, "code": "host" }).to_string().into_bytes()),
        };
        Ok(match (method.as_str(), path) {
            ("GET", "/app/state") => ok(&self.state()),
            // À part de l'état : peut demander à la personne d'ouvrir son trousseau
            ("GET", "/app/seals") => ok(&json!({ "seals": self.client.seals() })),
            ("GET", "/app/live") => {
                let after = query.split('&').find_map(|p| p.strip_prefix("after=")).and_then(|n| n.parse().ok()).unwrap_or(0);
                let now = self.live.next(after, Duration::from_secs(25)).await;
                // La petite fenêtre suit aussi le direct, mais n'ouvre pas de page
                let mut out = now.json();
                if query.contains("&side") { out["go"] = Value::Null; } else if let (Some(g), false) = (&now.go, now.locked) { self.live.went(g.0); }
                ok(&out)
            }
            ("GET", "/app/term") => {
                let get = |k: &str| query.split('&').find_map(|p| p.strip_prefix(k)?.strip_prefix('=')).unwrap_or_default();
                ok(&self.terms.next(&self.client, get("id"), get("after").parse().unwrap_or(0), Duration::from_secs(25)).await?)
            }
            ("POST", "/app/link") => {
                let l = link()?;
                ok(&json!({ "server": l.shown().as_str(), "gate": l.desk.as_ref().is_some_and(|d| d.gate.is_some()), "cleartext": l.cleartext(), "admin": l.desk.is_some(),
                    // Joignable seulement de lui-même : il faut un tunnel
                    "alone": l.desk.as_ref().is_some_and(|d| d.urls.iter().all(|u| u.host_str().is_some_and(|h| h == "localhost" || h.trim_matches(['[', ']']).parse::<std::net::IpAddr>().is_ok_and(|a| a.is_loopback())))) }))
            }
            ("POST", "/app/pair") => {
                let l = link()?;
                let (name, model) = self.host.machine();
                let through = if l.desk.is_some() && data["ssh"].is_object() { Some((ssh(&data["ssh"], None)?, answers(&data["ssh"]), data["ssh"]["keep"] == true)) } else { None };
                let asked: String = text("name").chars().filter(|c| !c.is_control()).take(60).collect();
                let code = self.client.pair(&l, if asked.is_empty() { &name } else { &asked }, &model, through).await?;
                self.again();
                ok(&json!({ "code": code }))
            }
            // Sans « host » : le même tunnel qu'avant, avec de nouvelles réponses
            ("POST", "/app/ssh") => {
                let old = self.client.store.get().ssh;
                self.client.tunnel_on(ssh(&data, old)?, &answers(&data), data["keep"].as_bool()).await?;
                self.again();
                ok(&json!({ "ok": true }))
            }
            ("POST", "/app/ssh-off") => {
                self.client.tunnel_off().await?;
                self.again();
                ok(&json!({ "ok": true }))
            }
            ("POST", "/app/approved") => {
                let yes = match self.client.approved().await {
                    Err(e @ Error::Status { gone: true, .. }) => { self.client.forget().await?; self.again(); return Err(e); }
                    r => r?,
                };
                if yes { self.again(); }
                ok(&json!({ "approved": yes }))
            }
            ("POST", "/app/unpair") => {
                // Le PC oublie toujours le serveur ; `told` dit si le serveur, lui, a pu être prévenu
                let told = match self.client.unpair().await {
                    Ok(()) | Err(Error::Status { gone: true, .. }) => true,
                    Err(e @ Error::Key(_)) => return Err(e),
                    Err(_) => false,
                };
                self.sites.clear();
                self.again();
                ok(&json!({ "told": told }))
            }
            ("POST", "/app/browse") => {
                let u = text("url");
                match url::Url::parse(&u) {
                    Ok(x) if matches!(x.scheme(), "http" | "https") && x.has_host() => done(self.host.browse(x.as_str())),
                    _ => reply(StatusCode::BAD_REQUEST.as_u16(), "text/plain", Vec::new()),
                }
            }
            ("POST", "/app/site") => {
                let (slug, token) = (text("slug"), text("token"));
                if slug.is_empty() || token.is_empty() || !slug.chars().all(|c| c.is_ascii_alphanumeric() || "._-".contains(c)) { return Err(Error::Closed); }
                ok(&json!({ "url": self.sites.show(&self.client.store.get().device, &slug, &token) }))
            }
            ("POST", "/app/save") => self.save(&text("url"), &text("name")).await?,
            // Contenu que l'interface a déjà (sauvegarde chiffrée)
            ("POST", "/app/keep") => {
                let name = url::form_urlencoded::parse(query.as_bytes()).find(|(k, _)| k == "name").map(|(_, v)| v.into_owned()).unwrap_or_default();
                match self.host.downloads().and_then(|d| Saving::new(&d, &name).and_then(|mut f| { f.write(body)?; f.done() }).map_err(|e| e.to_string())) {
                    Ok(p) => ok(&self.kept(p)),
                    Err(e) => reply(500, "application/json", json!({ "error": e, "code": "disk" }).to_string().into_bytes()),
                }
            }
            ("POST", "/app/reveal") => {
                let path = data["id"].as_u64().and_then(|n| self.saved.lock().expect("liste").get(n as usize).cloned());
                match path { Some(p) => done(self.host.reveal(&p)), None => return Err(Error::Closed) }
            }
            ("GET", "/app/prefs") => ok(&self.prefs()),
            ("POST", "/app/prefs") => self.choose(&data).await?,
            // Conversation à l'écran : ses notifications n'ont plus lieu d'être
            ("POST", "/app/where") => {
                self.alerts.at(from, if text("slug").is_empty() { String::new() } else { tag(&text("slug"), &text("branch"), &text("agent")) });
                if self.host.focused().as_deref() == Some(from) { self.alerts.seen(self, from); }
                // Une fenêtre détachée peut passer à une autre conversation (relais à une autre IA)
                if let (true, Some(t)) = (from.starts_with(TALK), talk(&data)) { self.talks(|all| if let Some(Some(x)) = all.get_mut(from) { *x = t; }); }
                ok(&json!({ "ok": true }))
            }
            ("POST", "/app/detach") => {
                let t = talk(&data).ok_or(Error::Closed)?;
                if self.raise(&t.0, &t.1, &t.2) { return Ok(ok(&json!({ "ok": true }))); }
                let at = page(&t.0, &t.1, &t.2);
                let free = self.talks(|all| {
                    let l = (1..=TALKS).map(|n| format!("{TALK}{n}")).find(|l| !all.contains_key(l))?;
                    all.insert(l.clone(), Some(t));
                    Some(l)
                });
                let Some(label) = free else { return Ok(reply(409, "application/json", json!({ "error": "", "code": "talks" }).to_string().into_bytes())) };
                let r = self.host.detach(&label, &at);
                if r.is_err() { self.closed(&label); }
                done(r)
            }
            // Ramène une conversation détachée dans la grande fenêtre
            ("POST", "/app/attach") => {
                let t = talk(&data).ok_or(Error::Closed)?;
                if let Some(l) = self.window_of(&t) {
                    self.talks(|all| all.insert(l.clone(), None));
                    self.host.close(&l);
                }
                self.live.go(&page(&t.0, &t.1, &t.2));
                done(self.host.window(MAIN, "main").map(|_| ()))
            }
            // Autre page demandée depuis une fenêtre détachée : elle s'ouvre dans la grande
            ("POST", "/app/show") => {
                let to = text("page");
                if !to.starts_with("#/") || to.len() > 2000 { return Err(Error::Closed); }
                self.live.go(&to);
                done(self.host.window(MAIN, "main").map(|_| ()))
            }
            ("POST", "/app/title") => {
                if from.starts_with(TALK) { self.host.title(from, &text("text").chars().filter(|c| !c.is_control()).take(120).collect::<String>()); }
                ok(&json!({ "ok": true }))
            }
            ("POST", "/app/unlock") => {
                // Windows Hello retiré du PC depuis : plus rien à demander, comme sur le téléphone
                let yes = !self.locked() || self.host.status()["hello"] == "absent" || self.verified().await?;
                if yes { self.live.lock(false); }
                ok(&json!({ "unlocked": yes }))
            }
            ("POST", "/app/shot") => {
                let host = self.host.clone();
                match tokio::task::spawn_blocking(move || host.shot()).await.unwrap_or_else(|e| Err(e.to_string())) {
                    Ok(png) => reply(200, "image/png", png),
                    Err(e) => done(Err(e)),
                }
            }
            ("POST", "/app/window") => match self.host.window(from, &text("do")) {
                Ok(maximized) => ok(&json!({ "maximized": maximized })),
                Err(e) => done(Err(e)),
            },
            ("GET", "/app/diagnostic") => ok(&json!({ "text": self.diagnostic() })),
            ("POST", "/app/update") => self.update(data["install"] == true).await?,
            ("POST", "/app/copy") => done(self.host.copy(data["text"].as_str().unwrap_or_default())),
            _ => return Err(Error::Closed),
        })
    }

    /// Nouvelle version proposée par le serveur ; `install` : la télécharge, la contrôle et la lance.
    async fn update(&self, install: bool) -> Result<Reply, Error> {
        let Some(kind) = self.host.kind() else { return Ok(ok(&json!({ "version": "", "pending": false }))) };
        let v = match self.client.json(kind.card()).await {
            Err(Error::Status { code: 403 | 404, .. }) => Value::Null, // serveur plus ancien
            r => r?,
        };
        let new = crate::update::offer(kind, &v, &self.host.update_key(), env!("CARGO_PKG_VERSION"));
        let Some(o) = new else { return Ok(ok(&json!({ "version": "", "pending": v["pending"] == true }))) };
        if install {
            let Some(file) = crate::update::fetch(&self.client, &o).await? else {
                return Ok(reply(502, "application/json", json!({ "error": "", "code": "update" }).to_string().into_bytes()));
            };
            let (host, given) = (self.host.clone(), o.clone());
            match tokio::task::spawn_blocking(move || host.install(&file, &given)).await.unwrap_or_else(|e| Err(e.to_string())) {
                Ok(()) => {}
                Err(e) if e == "refused" => return Ok(ok(&json!({ "version": o.version, "size": o.size, "refused": true }))),
                Err(e) => return Ok(reply(500, "application/json", json!({ "error": e, "code": "install" }).to_string().into_bytes())),
            }
        }
        Ok(ok(&json!({ "version": o.version, "size": o.size })))
    }

    /// Télécharge une réponse de « /api/… » au fur et à mesure, sans la garder en mémoire.
    async fn save(&self, target: &str, name: &str) -> Result<Reply, Error> {
        if !target.starts_with("/api/") { return Err(Error::Closed); }
        let disk = |e: String| reply(500, "application/json", json!({ "error": e, "code": "disk" }).to_string().into_bytes());
        let mut r = self.client.api(Method::GET, target, Vec::new(), None).await?;
        let mut f = match self.host.downloads().and_then(|d| Saving::new(&d, name).map_err(|e| e.to_string())) {
            Ok(f) => f,
            Err(e) => return Ok(disk(e)),
        };
        while let Some(part) = r.chunk().await? {
            if let Err(e) = f.write(&part) { return Ok(disk(e.to_string())); }
        }
        let path = match f.done() { Ok(p) => p, Err(e) => return Ok(disk(e.to_string())) };
        Ok(ok(&self.kept(path)))
    }

    /// Retient un fichier enregistré, pour pouvoir le montrer.
    fn kept(&self, path: PathBuf) -> Value {
        let shown = path.file_name().unwrap_or_default().to_string_lossy().into_owned();
        let mut all = self.saved.lock().expect("liste");
        all.push(path);
        json!({ "name": shown, "id": all.len() - 1 })
    }

    async fn verified(&self) -> Result<bool, Error> {
        let host = self.host.clone();
        tokio::task::spawn_blocking(move || host.verify()).await.unwrap_or_else(|e| Err(e.to_string())).map_err(Error::Host)
    }

    fn prefs(&self) -> Value {
        let s = self.client.store.get();
        json!({ "tray": s.tray, "autostart": s.autostart, "alerts": s.alerts, "shortcut": s.shortcut, "granted": s.granted, "lock": s.lock, "system": self.host.status() })
    }

    /// Réglages de ce PC. Ce que Windows refuse n'est pas gardé.
    async fn choose(&self, d: &Value) -> Result<Reply, Error> {
        let before = self.client.store.get();
        let mut s = before.clone();
        for (k, v) in [("tray", &mut s.tray), ("autostart", &mut s.autostart), ("alerts", &mut s.alerts), ("granted", &mut s.granted), ("lock", &mut s.lock)] {
            if let Some(on) = d[k].as_bool() { *v = on; }
        }
        if let Some(l) = d["lang"].as_str() { s.lang = if l == "en" { "en" } else { "fr" }.into(); }
        if let Some(k) = d["shortcut"].as_str() {
            if !k.is_empty() && !shortcut_ok(k) { return Ok(reply(400, "application/json", json!({ "error": "", "code": "shortcut" }).to_string().into_bytes())); }
            s.shortcut = k.into();
        }
        // Mettre ou retirer le verrou : seulement par la personne elle-même
        if s.lock != before.lock && !((!s.lock && self.host.status()["hello"] == "absent") || self.verified().await?) { return Ok(ok(&self.prefs())); }
        if s == before { return Ok(ok(&self.prefs())); }
        if let Err(e) = self.host.apply(&before, &s) {
            return Ok(reply(409, "application/json", json!({ "error": e, "code": if s.shortcut != before.shortcut { "taken" } else { "host" } }).to_string().into_bytes()));
        }
        self.client.store.change(|now| {
            (now.tray, now.autostart, now.alerts, now.lock) = (s.tray, s.autostart, s.alerts, s.lock);
            (now.lang, now.shortcut, now.granted) = (s.lang.clone(), s.shortcut.clone(), s.granted);
        }).map_err(|e| Error::Key(format!("settings: {}", e.kind())))?;
        self.live.always(s.tray);
        if !s.alerts { self.alerts.clear(self); }
        self.changed.send_modify(|n| *n += 1);
        Ok(ok(&self.prefs()))
    }

    fn state(&self) -> Value {
        if self.locked() { return json!({ "paired": true, "locked": true }); }
        let s = self.client.store.get();
        let (machine, system) = self.host.machine();
        json!({ "paired": !s.device.is_empty(), "code": s.code, // Le domaine d'abord ; « direct » : l'adresse qui répond sur le réseau ou le VPN
            "server": if s.server.is_empty() { s.desk.first().map_or("", String::as_str) } else { &s.server }, "direct": s.desk.first().filter(|_| !s.server.is_empty() && self.client.way() == Some(Way::Desk)), "desk": !s.desk.is_empty(),
            "ssh": s.ssh.as_ref().map(|c| json!({ "host": c.host, "user": c.user, "port": c.port, "key": c.key, "kept": !c.kept.is_empty(), "open": self.client.tunnel.is_open(),
                "stop": self.client.tunnel.stop().map(|s| json!({ "code": format!("ssh-{}", s.kind), "error": s.text })) })),
            "way": self.client.way().map(|w| if w == Way::Desk { "desk" } else { "gate" }), "gateway": !s.server.is_empty(), "name": s.name, "machine": machine, "system": system,
            "version": env!("CARGO_PKG_VERSION"), "keyring": if self.host.linux() && !s.device.is_empty() { self.client.key_kind() } else { "" } })
    }

    /// À coller dans un message : ni adresse, ni identifiant, ni contenu.
    pub fn diagnostic(&self) -> String {
        let s = self.client.store.get();
        let live = self.live.peek();
        let (_, system) = self.host.machine();
        let state = if s.device.is_empty() { "none" } else if s.code.is_empty() { "paired" } else { "pending" };
        format!("BlinkerCode Desktop {}\nSystem: {system}\nDevice: {state}, key: {}\nServer: {}\nLive: {} {}\nTray: {}, start: {}, alerts: {}, shortcut: {}, lock: {}\nHost: {}\n", env!("CARGO_PKG_VERSION"),
            self.client.key_kind(), match self.client.way() { Some(Way::Desk) => "desk", _ => s.server.split(':').next().unwrap_or_default() }, live.link, live.why,
            s.tray, s.autostart, s.alerts, s.shortcut, s.lock, self.host.status()) + &s.ssh.as_ref().map(|_| format!("SSH: {}\n", self.client.tunnel.stop().map_or("ok", |s| s.kind))).unwrap_or_default()
    }
}

/// Conversation nommée par l'interface ; rien si elle ne peut pas exister.
fn talk(v: &Value) -> Option<Talk> {
    let get = |k: &str| v[k].as_str().unwrap_or_default().to_owned();
    let (slug, branch, agent) = (get("slug"), get("branch"), get("agent"));
    let good = !slug.is_empty() && slug.len() <= 200 && slug.chars().all(|c| c.is_ascii_alphanumeric() || "._-".contains(c))
        && branch.len() <= 250 && !branch.contains(char::is_control) && (1..=20).contains(&agent.len()) && agent.bytes().all(|b| b.is_ascii_lowercase());
    good.then_some((slug, branch, agent))
}

fn answers(v: &Value) -> Answers {
    let get = |k: &str| v[k].as_str().filter(|s| !s.is_empty() && s.len() <= 1024 && !s.contains(['\n', '\r', '\0'])).map(str::to_owned);
    Answers { secret: Secret { password: get("password").unwrap_or_default(), passphrase: get("passphrase").unwrap_or_default() }, code: get("code"), accept: get("accept") }
}

fn ssh(v: &Value, old: Option<Ssh>) -> Result<Ssh, Error> {
    let get = |k: &str| v[k].as_str().unwrap_or_default().trim().to_owned();
    if v["host"].is_null() && let Some(o) = old { return Ok(o); }
    let port = v["port"].as_u64().unwrap_or(22).try_into().unwrap_or(0);
    Ssh::new(&get("host"), &get("user"), port, &get("key")).ok_or_else(|| Error::Ssh(crate::tunnel::Stop { kind: "form", text: String::new() }))
}

/// Deux touches de contrôle au moins (une seule suffit avec F1 à F24) : « Ctrl+C » pour tout Windows empêcherait de copier.
pub fn shortcut_ok(k: &str) -> bool {
    let mut parts: Vec<&str> = k.split('+').collect();
    let key = parts.pop().unwrap_or_default();
    let mods = ["Ctrl", "Alt", "Shift", "Super"];
    let sorted = parts.iter().map(|p| mods.iter().position(|m| m == p)).collect::<Option<Vec<_>>>().is_some_and(|l| l.windows(2).all(|w| w[0] < w[1]));
    let f = key.strip_prefix('F').and_then(|n| n.parse::<u8>().ok()).is_some_and(|n| (1..=24).contains(&n));
    let plain = key == "Space" || (key.len() == 1 && key.bytes().all(|b| b.is_ascii_uppercase() || b.is_ascii_digit()));
    sorted && ((f && !parts.is_empty()) || (plain && parts.len() >= 2 && parts != ["Shift", "Super"]))
}

/// Type d'un fichier de l'interface, d'après son nom.
pub fn kind(path: &str) -> &'static str {
    match path.rsplit('.').next().unwrap_or_default() {
        "html" => "text/html; charset=utf-8",
        "js" | "mjs" => "text/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "json" => "application/json",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "woff2" => "font/woff2",
        "ttf" => "font/ttf",
        "txt" => "text/plain; charset=utf-8",
        _ => "application/octet-stream",
    }
}

#[cfg(test)]
mod tests {
    use super::{shortcut_ok, talk};

    #[test]
    fn talks() {
        let t = |s: &str, b: serde_json::Value, a: &str| talk(&serde_json::json!({ "slug": s, "branch": b, "agent": a }));
        assert_eq!(t("atlas", serde_json::Value::Null, "claude"), Some(("atlas".into(), String::new(), "claude".into())));
        assert!(t("atlas", "essai/é & x".into(), "codex").is_some());
        for (s, b, a) in [("", "", "claude"), ("a/b", "", "claude"), ("a#b", "", "claude"), ("atlas", "", ""), ("atlas", "", "Claude"), ("atlas", "a\nb", "claude"), ("atlas", "", "x&y")] { assert!(t(s, b.into(), a).is_none(), "{s} {b} {a}"); }
    }

    #[test]
    fn shortcuts() {
        for k in ["Ctrl+Alt+B", "Ctrl+Shift+Space", "Alt+F9", "Ctrl+Alt+Shift+Super+0"] { assert!(shortcut_ok(k), "{k}"); }
        for k in ["Ctrl+C", "B", "F5", "Alt+Ctrl+B", "Ctrl+Ctrl+B", "Ctrl+Alt+", "Ctrl+Alt+é", "Ctrl+Alt+F25", "Ctrl+Alt+b", "Meta+Alt+B", ""] { assert!(!shortcut_ok(k), "{k}"); }
    }
}
