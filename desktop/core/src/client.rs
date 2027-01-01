//! Accès à BlinkerCode par son entrée d'administration quand elle est joignable, sinon par la passerelle mobile. L'appareil ouvre une session en signant un défi, puis signe chaque requête :
//! ce qui passe par le réseau ne permet pas d'agir à sa place.
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base64::{Engine, engine::general_purpose::STANDARD};
use reqwest::{Method, Response, header::CONTENT_TYPE};
use serde_json::{Value, json};
use tokio::sync::Mutex;
use url::Url;

use crate::identity::{Identity, hex, hmac, random, sha256};
use crate::link::{PairLink, parse_desk, parse_print, parse_server};
use crate::store::{Settings, Store};
use crate::tunnel::{self, Answers, Secret, Ssh, Stop, Tunnel};
use crate::{Error, Result, pin, routes};

/// Par où passe la session : l'entrée d'administration (chiffrée, droits du PC) ou la passerelle (droits du téléphone).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Way { Desk, Gate }

/// Début des textes signés et de la clé de session : ce qui est signé pour une entrée ne vaut rien à l'autre.
impl Way {
    fn label(self) -> &'static str {
        match self { Way::Desk => "blinkercode-desk", Way::Gate => "helmshell" }
    }

    fn part(self) -> &'static str {
        match self { Way::Desk => "desk-session", Way::Gate => "session" }
    }
}

struct Auth {
    id: String,
    key: [u8; 32],
    /// Heure du serveur moins celle du PC, en millisecondes : une horloge déréglée n'empêche pas de signer.
    offset: i64,
    way: Way,
    base: Url,
    http: reqwest::Client,
}

pub struct Client {
    http: reqwest::Client,
    /// Connexions à l'entrée d'administration, pour une empreinte donnée.
    pinned: std::sync::Mutex<Option<(String, reqwest::Client)>>,
    pub store: Arc<Store>,
    identity: Arc<dyn Identity>,
    auth: Mutex<Option<Arc<Auth>>>,
    way: std::sync::Mutex<Option<Way>>,
    /// L'entrée d'administration répond de nouveau (`near`), et la dernière fois qu'on l'a cherchée.
    near: Arc<AtomicBool>,
    /// La passerelle vient d'apprendre à ce PC par où passe l'administration.
    told: AtomicBool,
    looked: std::sync::Mutex<Instant>,
    pub tunnel: Arc<Tunnel>,
}

const LOOK: Duration = Duration::from_secs(45);

fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_millis() as i64)
}

fn builder() -> reqwest::ClientBuilder {
    reqwest::Client::builder().redirect(reqwest::redirect::Policy::none()) // rien ne part vers une autre adresse que celle du lien
        .user_agent(concat!("BlinkerCode-Desktop/", env!("CARGO_PKG_VERSION")))
}

fn disk(e: std::io::Error) -> Error {
    Error::Key(format!("settings: {}", e.kind()))
}

impl Client {
    pub fn new(store: Arc<Store>, identity: Arc<dyn Identity>) -> Result<Self> {
        #[allow(deprecated)] // « ring » se compile pour Windows depuis Linux sans autre outil
        let _ = rustls::crypto::ring::default_provider().install_default(); // déjà fait : rien à refaire
        Ok(Self { http: builder().connect_timeout(Duration::from_secs(8)).build()?, pinned: Default::default(), store, identity, auth: Mutex::new(None), way: Default::default(),
            near: Default::default(), told: Default::default(), looked: std::sync::Mutex::new(Instant::now()), tunnel: Default::default() })
    }

    /// Chemin de la dernière session ouverte.
    pub fn way(&self) -> Option<Way> {
        *self.way.lock().expect("chemin")
    }

    /// Connexions qui n'acceptent que ce certificat, sans passer par un proxy : l'adresse est sur le réseau local ou le VPN.
    fn pinned(&self, print: &str) -> Result<reqwest::Client> {
        let mut now = self.pinned.lock().expect("connexions");
        if let Some((_, c)) = now.as_ref().filter(|(p, _)| p == print) { return Ok(c.clone()); }
        let bytes = parse_print(print).ok_or(Error::Unpaired)?;
        let c = builder().connect_timeout(Duration::from_secs(3)).no_proxy().https_only(true).tls_backend_preconfigured(pin::config(bytes)).build()?;
        *now = Some((print.into(), c.clone()));
        Ok(c)
    }

    pub fn seals(&self) -> bool {
        self.identity.seals()
    }

    pub fn key_kind(&self) -> &'static str {
        self.identity.kind()
    }

    // --- Appareil

    /// Demande l'ajout de ce PC. Renvoie le code à comparer avec celui affiché dans BlinkerCode.
    /// Déjà relié : l'ancienne association n'est défaite qu'une fois le nouveau serveur joint. `ssh` : par un tunnel, avec les réponses de la personne.
    pub async fn pair(&self, link: &PairLink, name: &str, model: &str, ssh: Option<(Ssh, Answers, bool)>) -> Result<String> {
        let mut through = None;
        let (http, server, print) = match &link.desk {
            None => (self.http.clone(), link.server.clone(), String::new()),
            Some(d) if ssh.is_some() => {
                let (mut cfg, a, keep) = ssh.expect("tunnel");
                cfg.remote = d.urls[0].port_or_known_default().unwrap_or(443);
                let (print, open) = (hex(&d.print), tunnel::start(&cfg, &a).await?);
                let (http, base) = (self.pinned(&print)?, local(open.port));
                self.crossed(&http, &base, &open).await?;
                if keep { cfg.kept = self.sealed(&a)?; }
                through = Some((cfg, open, a.secret));
                (http, base, print)
            }
            Some(d) => {
                let print = hex(&d.print);
                let http = self.pinned(&print)?;
                let mut found = Err(Error::Net("connect".into()));
                for u in &d.urls {
                    found = self.plain(&http, u, "m/challenge", &json!({})).await.map(|_| u.clone());
                    if found.is_ok() { break; }
                }
                match (&found, &d.gate) {
                    // Hors du réseau et du VPN : par la passerelle
                    (Err(Error::Net(_)), Some(g)) => {
                        self.plain(&self.http, g, "m/challenge", &json!({})).await?;
                        (self.http.clone(), g.clone(), print)
                    }
                    _ => (http, found?, print),
                }
            }
        };
        if !self.store.get().device.is_empty() {
            let _ = tokio::time::timeout(Duration::from_secs(8), self.send(Method::DELETE, "/m/device", Vec::new(), None)).await;
        }
        let mut auth = self.auth.lock().await;
        *auth = None;
        self.clear()?;
        self.tunnel.close().await;
        let ssh = match through {
            Some((cfg, open, secret)) => { self.tunnel.adopt(open, secret).await; Some(cfg) }
            None => None,
        };
        let public = self.identity.create()?;
        // La preuve dit de quel lien il s'agit, quel que soit le chemin
        let kind = if link.desk.is_some() { Way::Desk } else { Way::Gate };
        let body = json!({ "pub": public, "name": name, "model": model,
            "mac": hex(&hmac(&link.secret, &[&format!("{}-pair", kind.label()), &public, name, model])) });
        let reply = match self.plain(&http, &server, "m/pair", &body).await {
            Ok(r) => r,
            Err(e) => { self.identity.forget(); self.tunnel.close().await; return Err(e); }
        };
        let id = reply["id"].as_str().filter(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_hexdigit()))
            .ok_or_else(|| Error::Net("reply".into()))?;
        self.identity.remember(&hmac(&link.secret, &["helmshell-key", &public]))?;
        let n = hmac(&link.secret, &["helmshell-code", &public]);
        let n = n[..6].iter().fold(0u64, |a, b| a << 8 | u64::from(*b)) % 1_000_000;
        let code = format!("{n:06}");
        self.store.change(|s| {
            match &link.desk {
                None => s.server = link.server.to_string(),
                Some(d) => { s.desk = d.urls.iter().map(Url::to_string).collect(); s.print = print; s.ssh = ssh; s.server = d.gate.as_ref().map(Url::to_string).unwrap_or_default(); }
            }
            s.device = id.into(); s.code = code.clone(); s.name = name.into();
        }).map_err(disk)?;
        Ok(code)
    }

    /// Vrai si BlinkerCode a validé l'appareil ; erreur `gone` s'il l'a refusé.
    pub async fn approved(&self) -> Result<bool> {
        match self.session().await {
            Ok(_) => { self.store.change(|s| s.code.clear()).map_err(disk)?; Ok(true) }
            Err(Error::Pending) => Ok(false),
            Err(e) => Err(e),
        }
    }

    /// Retire ce PC de BlinkerCode, puis oublie le serveur. Injoignable : l'appareil reste affiché là-bas, à retirer à la main.
    pub async fn unpair(&self) -> Result<()> {
        let done = self.send(Method::DELETE, "/m/device", Vec::new(), None).await.map(|_| ());
        self.forget().await?;
        done
    }

    pub async fn forget(&self) -> Result<()> {
        *self.auth.lock().await = None;
        self.tunnel.close().await;
        self.clear()
    }

    fn clear(&self) -> Result<()> {
        self.identity.forget();
        *self.way.lock().expect("chemin") = None;
        self.store.change(|s| { s.server.clear(); s.desk.clear(); s.print.clear(); s.ssh = None; s.device.clear(); s.code.clear(); s.lock = false; }).map_err(disk)
    }

    /// Session ouverte, ou une nouvelle. Retrait prouvé par BlinkerCode : ce PC oublie le serveur et ses clés.
    async fn session(&self) -> Result<Arc<Auth>> {
        let mut auth = self.auth.lock().await;
        if let Some(a) = &*auth {
            if a.way == Way::Desk { return Ok(a.clone()); }
            if !self.near.swap(false, Ordering::Relaxed) { self.look(); return Ok(a.clone()); }
        }
        *auth = None;
        let r = self.open().await;
        if matches!(r, Err(Error::Status { gone: true, .. })) { self.tunnel.close().await; self.clear()?; }
        let a = Arc::new(r?);
        *self.way.lock().expect("chemin") = Some(a.way);
        *self.looked.lock().expect("heure") = Instant::now();
        *auth = Some(a.clone());
        Ok(a)
    }

    /// Par la passerelle : cherche de temps en temps l'entrée d'administration, sans faire attendre personne.
    fn look(&self) {
        let s = self.store.get();
        if s.desk.is_empty() { return; }
        {
            let mut last = self.looked.lock().expect("heure");
            if last.elapsed() < LOOK { return; }
            *last = Instant::now();
        }
        let (Ok(http), near, tunnel, kept) = (self.pinned(&s.print), self.near.clone(), self.tunnel.clone(), self.kept(&s)) else { return };
        tokio::spawn(async move {
            if let Some(cfg) = &s.ssh && tunnel.port(cfg, || kept).await.is_ok() { near.store(true, Ordering::Relaxed); return; }
            for u in s.desk.iter().filter_map(|u| parse_desk(u)?.join("m/challenge").ok()) {
                if http.post(u).body("{}").timeout(Duration::from_secs(6)).send().await.is_ok_and(|r| r.status().is_success()) { near.store(true, Ordering::Relaxed); return; }
            }
        });
    }

    async fn open(&self) -> Result<Auth> {
        let s = self.store.get();
        if s.device.is_empty() { return Err(Error::Unpaired); }
        let last = match self.open_desk().await {
            // Injoignable, ou plus aucun droit d'administration : la passerelle peut encore servir
            Err(e @ (Error::Unpaired | Error::Net(_) | Error::Ssh(_) | Error::Status { code: 403 | 404 | 500.., .. })) => e,
            r => return r,
        };
        let Ok(u) = Url::parse(&s.server) else { return Err(last) };
        let gate = match self.enter(Way::Gate, &self.http, u, &s.device).await {
            Err(Error::Net(_)) if matches!(last, Error::Ssh(_)) => return Err(last), // ce que la personne peut débloquer
            r => r?,
        };
        if self.told.swap(false, Ordering::Relaxed) && let Ok(a) = self.open_desk().await { return Ok(a); }
        Ok(gate)
    }

    async fn open_desk(&self) -> Result<Auth> {
        let s = self.store.get();
        let mut last = Error::Unpaired;
        if s.desk.is_empty() { return Err(last); }
        let http = self.pinned(&s.print)?;
        // Le tunnel d'abord : c'est la personne qui l'a demandé
        let mut stop = None;
        if let Some(cfg) = &s.ssh {
            let r = match self.tunnel.port(cfg, || self.kept(&s)).await {
                Ok(port) => self.enter(Way::Desk, &http, local(port), &s.device).await,
                Err(e) => Err(e),
            };
            match r {
                Err(Error::Net(why)) => stop = Some(self.tunnel.denied().await.map_or(Error::Net(why), Error::Ssh)),
                Err(e @ (Error::Ssh(_) | Error::Status { code: 403 | 404 | 500.., .. })) => stop = Some(e),
                r => return r,
            }
        }
        for u in s.desk.iter().filter_map(|u| parse_desk(u)) {
            match self.enter(Way::Desk, &http, u, &s.device).await {
                Err(e @ (Error::Net(_) | Error::Status { code: 403 | 404 | 500.., .. })) => last = e,
                r => return r,
            }
        }
        Err(stop.unwrap_or(last))
    }

    // --- Tunnel SSH

    /// Ouvre un tunnel pour ce PC déjà relié, et le garde s'il mène bien à ce serveur-là.
    pub async fn tunnel_on(&self, mut cfg: Ssh, a: &Answers, keep: Option<bool>) -> Result<()> {
        let s = self.store.get();
        let Some(u) = s.desk.first().and_then(|u| parse_desk(u)) else { return Err(Error::Closed) };
        cfg.remote = u.port_or_known_default().unwrap_or(443);
        // Un mot de passe retenu ne part que vers le serveur pour lequel il l'a été
        let same = s.ssh.as_ref().is_some_and(|o| (&o.host, &o.user, o.port, &o.key) == (&cfg.host, &cfg.user, cfg.port, &cfg.key));
        let mut a = a.clone();
        if same && let Some(k) = self.tunnel.known().or_else(|| self.kept(&s)) {
            if a.secret.password.is_empty() { a.secret.password = k.password; }
            if a.secret.passphrase.is_empty() { a.secret.passphrase = k.passphrase; }
        }
        let open = match tunnel::start(&cfg, &a).await {
            Ok(o) => o,
            Err(e) => { if let (true, Error::Ssh(stop)) = (same, &e) { self.tunnel.blocked(Some(stop.clone())); } return Err(e); }
        };
        self.crossed(&self.pinned(&s.print)?, &local(open.port), &open).await?;
        cfg.kept = match keep {
            Some(true) => self.sealed(&a)?,
            None if same => s.ssh.map(|o| o.kept).unwrap_or_default(),
            _ => String::new(),
        };
        self.tunnel.adopt(open, a.secret).await;
        self.store.change(|s| s.ssh = Some(cfg)).map_err(disk)?;
        *self.auth.lock().await = None;
        Ok(())
    }

    pub async fn tunnel_off(&self) -> Result<()> {
        self.store.change(|s| s.ssh = None).map_err(disk)?;
        self.tunnel.close().await;
        *self.auth.lock().await = None;
        Ok(())
    }

    /// Au bout du tunnel, c'est bien le BlinkerCode attendu qui répond.
    async fn crossed(&self, http: &reqwest::Client, base: &Url, open: &tunnel::Open) -> Result<()> {
        match tokio::time::timeout(Duration::from_secs(15), self.plain(http, base, "m/challenge", &json!({}))).await {
            Ok(Ok(_)) => Ok(()),
            Ok(Err(Error::Net(_))) | Err(_) => Err(open.denied().unwrap_or(Stop { kind: "other", text: String::new() }).into()),
            Ok(Err(e)) => Err(e),
        }
    }

    fn sealed(&self, a: &Answers) -> Result<String> {
        if a.secret.is_empty() { return Ok(String::new()); }
        Ok(hex(&self.identity.seal(&serde_json::to_vec(&a.secret).expect("texte"))?))
    }

    fn kept(&self, s: &Settings) -> Option<Secret> {
        let k = &s.ssh.as_ref()?.kept;
        if k.is_empty() || k.len() % 2 > 0 { return None; }
        let data = (0..k.len()).step_by(2).map(|i| u8::from_str_radix(k.get(i..i + 2)?, 16).ok()).collect::<Option<Vec<_>>>()?;
        serde_json::from_slice(&self.identity.unseal(&data).ok()?).ok()
    }

    async fn enter(&self, way: Way, http: &reqwest::Client, server: Url, device: &str) -> Result<Auth> {
        let c = self.plain(http, &server, "m/challenge", &json!({})).await?;
        let (Some(nonce), Some(time)) = (c["nonce"].as_str(), c["time"].as_i64()) else { return Err(Error::Net("reply".into())) };
        let offset = time - now();
        let sig = self.identity.sign(format!("{}-session\n{device}\n{nonce}", way.label()).as_bytes())?;
        let r = self.plain(http, &server, "m/session", &json!({ "id": device, "nonce": nonce, "sig": STANDARD.encode(sig) })).await?;
        let Some(id) = r["session"].as_str().filter(|s| !s.is_empty()) else { return Err(Error::Pending) };
        if way == Way::Desk { self.addresses(&server, &r)?; } else { self.offered(nonce, &r["admin"])?; }
        Ok(Auth { id: id.into(), key: hmac(&self.identity.shared()?, &[way.part(), nonce]), offset, way, base: server, http: http.clone() })
    }

    /// Administration donnée à ce PC depuis le serveur : adresses et empreinte du certificat. Seul le serveur connaît la clé qui
    /// les signe ; la passerelle, ou un proxy, ne peut donc pas envoyer ce PC ailleurs.
    fn offered(&self, nonce: &str, a: &Value) -> Result<()> {
        let list = |k: &str| a[k].as_array().into_iter().flatten().filter_map(|u| u.as_str().map(str::to_owned)).collect::<Vec<_>>();
        let (urls, print) = (list("desk"), a["fp"].as_str().unwrap_or_default().to_owned());
        if urls.is_empty() || urls.len() > 8 || parse_print(&print).is_none() { return Ok(()); }
        let mut parts = vec!["desk-offer", nonce, &print];
        parts.extend(urls.iter().map(String::as_str));
        if a["mac"].as_str() != Some(&hex(&hmac(&self.identity.shared()?, &parts))) { return Ok(()); }
        let Some(desk) = urls.iter().map(|u| parse_desk(u).map(|u| u.to_string())).collect::<Option<Vec<_>>>() else { return Ok(()) };
        let s = self.store.get();
        if s.print == print && desk.iter().all(|u| s.desk.contains(u)) { return Ok(()); }
        self.store.change(|s| {
            // Même certificat : les adresses déjà connues restent (un tunnel n'est connu que de ce PC)
            let mut all = desk;
            if s.print == print { for u in &s.desk { if !all.contains(u) { all.push(u.clone()); } } }
            all.truncate(12);
            s.desk = all; s.print = print;
        }).map_err(disk)?;
        self.told.store(true, Ordering::Relaxed);
        Ok(())
    }

    /// Le serveur dit par où le joindre la prochaine fois : ses adresses ont pu changer, et la passerelle ouvrir ou fermer.
    fn addresses(&self, used: &Url, r: &Value) -> Result<()> {
        let desk: Vec<String> = r["desk"].as_array().into_iter().flatten().filter_map(|u| parse_desk(u.as_str()?)).map(|u| u.to_string()).take(8).collect();
        let gate = r["gateway"].as_str().map(|g| parse_server(g).map(|u| u.to_string()).unwrap_or_default());
        self.store.change(|s| {
            // Celles du lien restent : un tunnel n'est connu que de ce PC
            for u in desk { if !s.desk.contains(&u) { s.desk.push(u); } }
            // Celle qui a répondu sera essayée en premier
            if let Some(i) = s.desk.iter().position(|u| u == used.as_str()) { s.desk[..=i].rotate_right(1); }
            s.desk.truncate(12);
            if let Some(g) = gate { s.server = g; }
        }).map_err(disk)
    }

    // --- Requêtes

    /// Requête d'avant la session : rien de secret ne s'y trouve.
    async fn plain(&self, http: &reqwest::Client, server: &Url, path: &str, body: &Value) -> Result<Value> {
        let url = server.join(path).map_err(|_| Error::Unpaired)?;
        let r = http.post(url).header(CONTENT_TYPE, "application/json").body(body.to_string()).timeout(Duration::from_secs(40)).send().await?;
        let r = self.checked(r).await?;
        serde_json::from_slice(&r.bytes().await?).map_err(|_| Error::Net("reply".into()))
    }

    /// Réponse réussie, ou l'erreur que BlinkerCode a écrite.
    async fn checked(&self, r: Response) -> Result<Response> {
        if r.status().is_success() { return Ok(r); }
        let code = r.status().as_u16();
        let v: Value = serde_json::from_slice(&r.bytes().await.unwrap_or_default()).unwrap_or(Value::Null);
        let gone = code == 401 && v["gone"].as_str().is_some_and(|proof| {
            self.identity.shared().is_ok_and(|k| hex(&hmac(&k, &["gone"])) == proof)
        });
        Err(Error::Status { code, message: v["error"].as_str().unwrap_or_default().into(), gone })
    }

    /// Requête vers « /api/… », signée. Renvoie la réponse sans l'avoir lue.
    pub async fn api(&self, method: Method, target: &str, body: Vec<u8>, content_type: Option<&str>) -> Result<Response> {
        let path = target.split('?').next().unwrap_or_default();
        // Sans administration possible, ce que la passerelle refuserait ne part pas (sinon : selon le chemin trouvé, dans `send`)
        if !path.starts_with("/api/") || (self.store.get().desk.is_empty() && !routes::allowed(method.as_str(), path)) { return Err(Error::Closed); }
        self.send(method, &format!("/m{target}"), body, content_type).await
    }

    pub async fn json(&self, target: &str) -> Result<Value> {
        let r = self.api(Method::GET, target, Vec::new(), None).await?;
        serde_json::from_slice(&r.bytes().await?).map_err(|_| Error::Net("reply".into()))
    }

    async fn send(&self, method: Method, target: &str, body: Vec<u8>, content_type: Option<&str>) -> Result<Response> {
        let mut url = Url::parse("https://serveur/").expect("adresse");
        let (path, query) = target.split_once('?').map_or((target, None), |(p, q)| (p, Some(q)));
        url.set_path(path);
        url.set_query(query);
        // Ce qui est signé est ce qui part : l'adresse une fois mise en forme
        let sent = url.query().map_or_else(|| url.path().to_owned(), |q| format!("{}?{q}", url.path()));
        if url.path() != path { return Err(Error::Closed); }
        let digest = hex(&sha256(&body));
        // Session expirée : rouverte une fois (un refus 401 n'a rien exécuté, on peut renvoyer)
        for last in [false, true] {
            let a = self.session().await?;
            if a.way == Way::Gate && path.strip_prefix("/m").is_some_and(|p| p.starts_with("/api/") && !routes::allowed(method.as_str(), p)) { return Err(Error::Closed); }
            let mut to = a.base.clone();
            to.set_path(url.path());
            to.set_query(url.query());
            let time = (now() + a.offset).to_string();
            let nonce = hex(&random::<16>());
            let sig = hex(&hmac(&a.key, &[method.as_str(), &sent, &time, &nonce, &digest]));
            let mut q = a.http.request(method.clone(), to).header("X-Helm-Session", &a.id).header("X-Helm-Time", time)
                .header("X-Helm-Nonce", nonce).header("X-Helm-Sig", sig);
            if method != Method::GET {
                q = q.header(CONTENT_TYPE, content_type.unwrap_or("application/json")).body(body.clone());
            }
            if let Some(t) = patience(&method, path, query) { q = q.timeout(t); }
            let drop = async || {
                let mut now = self.auth.lock().await;
                if now.as_ref().is_some_and(|x| Arc::ptr_eq(x, &a)) { *now = None; }
            };
            let r = match q.send().await {
                Ok(r) => r,
                Err(e) => {
                    // Réseau quitté : l'autre chemin répond peut-être. Rien n'est parti si la connexion ne s'est pas faite.
                    let again = e.is_connect() || (method == Method::GET && !e.is_timeout());
                    if a.way == Way::Desk { drop().await; if again && !last { continue; } }
                    return Err(e.into());
                }
            };
            match self.checked(r).await {
                Err(Error::Status { code: 401, .. }) if !last => drop().await,
                r => return r,
            }
        }
        unreachable!()
    }
}

fn local(port: u16) -> Url {
    Url::parse(&format!("https://127.0.0.1:{port}/")).expect("adresse")
}

/// Temps laissé à une requête entière. Aucune limite pour ce qui reste ouvert ou peut être gros : la lecture s'en charge.
fn patience(method: &Method, path: &str, query: Option<&str>) -> Option<Duration> {
    let api = path.strip_prefix("/m").unwrap_or(path);
    if api == "/api/events" || (api.starts_with("/api/term/") && api.ends_with("/stream")) || (method == Method::GET && (api.starts_with("/api/attachments/") || ["/api/app/windows/exe", "/api/app/linux/deb/file", "/api/app/linux/rpm/file"].contains(&api))) { return None; }
    if api == "/api/alerts" {
        let wait = query.and_then(|q| q.split('&').find_map(|p| p.strip_prefix("wait="))).and_then(|w| w.parse().ok()).unwrap_or(0);
        return Some(Duration::from_secs(wait + 25));
    }
    Some(Duration::from_secs(if routes::slow(method.as_str(), api) || !routes::allowed(method.as_str(), api) { 85 } else { 40 }))
}
