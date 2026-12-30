//! Terminaux du serveur : l'application garde le flux ouvert et rend à l'interface ce qui arrive (le protocole de la fenêtre ne sait pas diffuser).
use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use futures_util::StreamExt;
use reqwest::Method;
use serde_json::{Value, json};
use tokio::sync::watch;
use tokio::time::{Instant, timeout};

use crate::client::Client;
use crate::{Error, Result};

const FORGOTTEN: Duration = Duration::from_secs(60); // page fermée sans prévenir
const FULL: usize = 4 << 20; // l'interface ne suit plus : on cesse de lire, le serveur attend
const LINE: usize = 8 << 20;

#[derive(Default)]
struct Out {
    /// Numéro du premier morceau gardé.
    first: u64,
    parts: VecDeque<String>,
    size: usize,
    /// « exit » : le terminal est fermé ; « lost » : la connexion est perdue.
    end: Option<&'static str>,
}

struct Term { out: watch::Sender<Out>, asked: Mutex<Instant> }

#[derive(Default)]
pub struct Terms { all: Mutex<HashMap<String, Arc<Term>>> }

impl Terms {
    /// Morceaux arrivés depuis `after` (0 : ouvre le flux), dès qu'il y en a. Les précédents sont oubliés.
    pub async fn next(&self, client: &Arc<Client>, id: &str, after: u64, wait: Duration) -> Result<Value> {
        if id.is_empty() || id.len() > 64 || !id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_') { return Err(Error::Closed); }
        let t = {
            let mut all = self.all.lock().expect("terminaux");
            all.retain(|_, t| t.asked.lock().expect("heure").elapsed() < FORGOTTEN);
            match all.get(id) {
                Some(t) => t.clone(),
                None if after > 0 => return Err(Error::Closed),
                None => {
                    let t = Arc::new(Term { out: watch::Sender::new(Out::default()), asked: Mutex::new(Instant::now()) });
                    all.insert(id.into(), t.clone());
                    let (client, id, to) = (client.clone(), id.to_owned(), t.clone());
                    tokio::spawn(async move {
                        let end = if matches!(feed(&client, &id, &to).await, Ok(true)) { "exit" } else { "lost" };
                        to.out.send_modify(|o| o.end = Some(end));
                    });
                    t
                }
            }
        };
        *t.asked.lock().expect("heure") = Instant::now();
        t.out.send_if_modified(|o| {
            let mut gone = false;
            while o.first < after && let Some(p) = o.parts.pop_front() { o.first += 1; o.size -= p.len(); gone = true; }
            gone
        });
        let mut rx = t.out.subscribe();
        let _ = timeout(wait, rx.wait_for(|o| !o.parts.is_empty() || o.end.is_some())).await;
        *t.asked.lock().expect("heure") = Instant::now();
        let o = rx.borrow();
        if o.end.is_some() { self.all.lock().expect("terminaux").remove(id); }
        Ok(json!({ "v": o.first + o.parts.len() as u64, "data": o.parts, "end": o.end }))
    }

    pub fn clear(&self) {
        self.all.lock().expect("terminaux").clear();
    }
}

/// Vrai si le serveur a dit que le terminal est fermé.
async fn feed(client: &Client, id: &str, t: &Term) -> Result<bool> {
    let mut body = client.api(Method::GET, &format!("/api/term/{id}/stream"), Vec::new(), None).await?.bytes_stream();
    let mut line = Vec::new();
    let mut exit = false;
    let mut rx = t.out.subscribe();
    loop {
        if t.asked.lock().expect("heure").elapsed() > FORGOTTEN { return Ok(false); }
        if rx.borrow_and_update().size > FULL { let _ = timeout(FORGOTTEN, rx.wait_for(|o| o.size < FULL / 2)).await; continue; }
        let chunk = match timeout(FORGOTTEN, body.next()).await {
            Ok(Some(c)) => c?,
            Ok(None) => return Ok(exit),
            Err(_) => continue, // un terminal peut rester muet
        };
        for part in chunk.split_inclusive(|b| *b == b'\n') {
            if line.len() + part.len() > LINE { return Err(Error::Net("too long".into())); }
            line.extend_from_slice(part);
            if line.last() != Some(&b'\n') { continue; }
            let text = std::str::from_utf8(&line).unwrap_or_default().trim_end();
            if text.strip_prefix("event:").is_some_and(|e| e.trim() == "exit") { exit = true; }
            if let Some(data) = text.strip_prefix("data:").map(str::trim) && !exit && !data.is_empty() {
                t.out.send_modify(|o| { o.size += data.len(); o.parts.push_back(data.into()); });
            }
            line.clear();
        }
        if exit { return Ok(true); }
    }
}
