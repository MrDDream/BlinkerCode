//! État en direct (Server-Sent Events) gardé tant que l'interface le demande, et ce que l'application veut lui dire.
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use futures_util::StreamExt;
use reqwest::Method;
use serde_json::{Value, value::RawValue};
use tokio::sync::watch;
use tokio::time::{Instant, sleep, timeout};

use crate::client::Client;
use crate::{Error, Result};

const FORGOTTEN: Duration = Duration::from_secs(60); // interface fermée ou cachée : la connexion s'arrête
const SILENCE: Duration = Duration::from_secs(45); // le serveur écrit plus souvent que ça
const LINE: usize = 8 << 20;

#[derive(Clone, Default)]
pub struct Snapshot {
    /// Change à chaque nouveauté : l'interface attend le suivant.
    pub v: u64,
    pub state: Option<Arc<RawValue>>,
    /// `wait`, `up`, `down`, `pending`, `gone` ou `unpaired`.
    pub link: &'static str,
    pub why: String,
    /// Page à ouvrir (clic sur une notification) et son numéro.
    pub go: Option<(u64, String)>,
    /// Conversations détachées, chacune dans sa fenêtre : la grande ne les montre pas en double.
    pub talks: Arc<Vec<Value>>,
    /// Application verrouillée : rien de ce qui vient du serveur n'est donné à l'interface.
    pub locked: bool,
}

pub struct Live {
    tx: watch::Sender<Snapshot>,
    asked: Mutex<Option<Instant>>,
    /// Icône près de l'horloge : elle compte les demandes même fenêtre fermée.
    always: AtomicBool,
    wake: tokio::sync::Notify,
    again: watch::Sender<u64>,
}

impl Default for Live {
    fn default() -> Self {
        Self { tx: watch::Sender::new(Snapshot { link: "wait", ..Default::default() }), asked: Mutex::new(None), always: AtomicBool::new(false), wake: Default::default(), again: watch::Sender::new(0) }
    }
}

impl Live {
    fn put(&self, f: impl FnOnce(&mut Snapshot)) {
        self.tx.send_modify(|s| { f(s); s.v += 1; });
    }

    fn link(&self, link: &'static str, why: &str) {
        self.tx.send_if_modified(|s| {
            if s.link == link && s.why == why { return false; }
            (s.link, s.why) = (link, why.into());
            if link == "gone" || link == "unpaired" { s.state = None; }
            s.v += 1;
            true
        });
    }

    /// Ouvre une page de l'interface.
    pub fn go(&self, hash: &str) {
        self.put(|s| s.go = Some((s.v + 1, hash.into())));
    }

    /// L'interface a reçu la page à ouvrir : la recharger ne doit pas y ramener.
    pub fn went(&self, n: u64) {
        self.tx.send_if_modified(|s| { if s.go.as_ref().is_some_and(|g| g.0 == n) { s.go = None; } false });
    }

    pub fn talks(&self, list: Vec<Value>) {
        self.put(|s| s.talks = Arc::new(list));
    }

    pub fn lock(&self, on: bool) {
        if self.peek().locked != on { self.put(|s| s.locked = on); }
    }

    pub fn always(&self, on: bool) {
        self.always.store(on, Ordering::Relaxed);
        self.wake.notify_one();
    }

    pub fn subscribe(&self) -> watch::Receiver<Snapshot> {
        self.tx.subscribe()
    }

    /// Serveur associé, retiré ou changé : on repart de zéro.
    pub fn restart(&self) {
        self.put(|s| { s.state = None; s.link = "wait"; s.why.clear(); });
        self.again.send_modify(|n| *n += 1);
        self.wake.notify_one();
    }

    /// Dernier état, dès qu'il est plus récent que `after`.
    pub async fn next(&self, after: u64, wait: Duration) -> Snapshot {
        *self.asked.lock().unwrap() = Some(Instant::now());
        self.wake.notify_one();
        let mut rx = self.tx.subscribe();
        let _ = timeout(wait, rx.wait_for(|s| s.v > after)).await;
        *self.asked.lock().unwrap() = Some(Instant::now());
        rx.borrow().clone()
    }

    pub fn peek(&self) -> Snapshot {
        self.tx.borrow().clone()
    }

    fn wanted(&self) -> bool {
        self.always.load(Ordering::Relaxed) || self.asked.lock().unwrap().is_some_and(|t| t.elapsed() < FORGOTTEN)
    }

    pub async fn run(&self, client: &Client) {
        let mut pause = 1;
        let mut again = self.again.subscribe();
        loop {
            again.mark_unchanged();
            while !self.wanted() { self.wake.notified().await; }
            let ended = tokio::select! {
                r = self.follow(client) => r,
                _ = again.changed() => { pause = 1; continue; }
            };
            if self.peek().link == "up" { pause = 1; } // la liaison marchait : on réessaie vite
            match ended {
                Ok(()) => continue, // plus personne ne regarde
                Err(Error::Unpaired) => self.link("unpaired", ""),
                Err(Error::Pending) => self.link("pending", ""),
                Err(Error::Status { gone: true, .. }) => self.link("gone", ""),
                Err(e) => self.link("down", &e.to_string()),
            }
            tokio::select! {
                () = sleep(Duration::from_secs(pause)) => {}
                _ = again.changed() => { pause = 1; continue; }
            }
            pause = (pause * 2).min(30);
        }
    }

    async fn follow(&self, client: &Client) -> Result<()> {
        let r = client.api(Method::GET, "/api/events", Vec::new(), None).await?;
        self.link("up", "");
        let mut body = r.bytes_stream();
        let mut line = Vec::new();
        loop {
            let chunk = match timeout(SILENCE, body.next()).await {
                Ok(Some(c)) => c?,
                Ok(None) => return Err(Error::Net("closed".into())),
                Err(_) => return Err(Error::Net("silent".into())),
            };
            for part in chunk.split_inclusive(|b| *b == b'\n') {
                if line.len() + part.len() > LINE { return Err(Error::Net("too long".into())); }
                line.extend_from_slice(part);
                if line.last() != Some(&b'\n') { continue; }
                if let Some(data) = line.strip_prefix(b"data:")
                    && let Ok(state) = serde_json::from_slice::<Box<RawValue>>(data)
                {
                    self.put(|s| s.state = Some(state.into()));
                }
                line.clear();
            }
            if !self.wanted() { return Ok(()); }
        }
    }
}

impl Snapshot {
    /// Demandes qui attendent une réponse : questions d'une IA et délégations à approuver.
    pub fn waiting(&self) -> usize {
        #[derive(serde::Deserialize, Default)]
        struct Row { #[serde(default)] status: Option<String> }
        #[derive(serde::Deserialize, Default)]
        #[serde(default)]
        struct State { repos: Vec<Row>, delegations: Vec<Row> }
        let s: State = self.state.as_ref().and_then(|s| serde_json::from_str(s.get()).ok()).unwrap_or_default();
        let n = |l: &[Row], w: &str| l.iter().filter(|r| r.status.as_deref() == Some(w)).count();
        n(&s.repos, "waiting") + n(&s.delegations, "pending")
    }

    pub fn json(&self) -> Value {
        if self.locked { return serde_json::json!({ "v": self.v, "link": "wait", "why": "", "locked": true }); }
        serde_json::json!({ "v": self.v, "link": self.link, "why": self.why, "go": self.go, "talks": *self.talks,
            "state": self.state.as_ref().and_then(|s| serde_json::from_str::<Value>(s.get()).ok()) })
    }
}
