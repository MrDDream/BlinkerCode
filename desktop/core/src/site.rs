//! Aperçu du site d'un projet, affiché dans un cadre à une autre adresse que l'interface : la page ne peut ni lire
//! BlinkerCode, ni le commander. Chaque fichier est demandé au serveur par une requête signée, en lecture seulement.
use std::collections::HashMap;
use std::sync::Mutex;

use http::Method;
use serde::Deserialize;
use sha2::{Digest, Sha256};
use tokio::sync::Semaphore;

use crate::Error;
use crate::client::Client;

/// Ajouté aux pages : l'adresse affichée est annoncée à l'interface, et un lien qui sort du site lui est confié (elle l'ouvre dans le navigateur).
const HELPER: &str = "<script>(()=>{const say=(m)=>parent.postMessage({blinkercode:1,...m},'*');\
const at=()=>say({at:location.pathname+location.search+location.hash,title:document.title});\
for(const n of ['pushState','replaceState']){const f=history[n];history[n]=function(){const r=f.apply(this,arguments);at();return r}}\
addEventListener('popstate',at);addEventListener('hashchange',at);addEventListener('DOMContentLoaded',at);\
addEventListener('click',(e)=>{const a=e.target.closest&&e.target.closest('a[href]');if(!a||e.defaultPrevented)return;const u=new URL(a.href,location.href);\
if(!/^https?:$/.test(u.protocol)&&u.protocol!==location.protocol)return;\
if(u.host!==location.host){e.preventDefault();say({open:u.href})}else if(a.target&&a.target!=='_self'){e.preventDefault();location.href=u.href}});})()</script>";

#[derive(Deserialize)]
struct Head {
    status: u16,
    #[serde(rename = "type")]
    kind: String,
}

pub struct Page {
    pub status: u16,
    pub kind: String,
    pub body: Vec<u8>,
}

pub struct Sites {
    /// Adresse du cadre, « {} » : numéro du site.
    pattern: String,
    open: Mutex<HashMap<String, (String, String)>>,
    few: Semaphore,
}

impl Sites {
    pub fn new(pattern: &str) -> Self {
        Self { pattern: pattern.into(), open: Mutex::default(), few: Semaphore::new(8) }
    }

    /// Ouvre l'aperçu d'un projet : son adresse. Une par projet, imprévisible, pour que chacun garde ses propres données.
    pub fn show(&self, device: &str, slug: &str, token: &str) -> String {
        let id: String = Sha256::digest(format!("{device}\n{slug}")).iter().take(10).map(|b| format!("{b:02x}")).collect();
        let url = self.pattern.replace("{}", &id);
        self.open.lock().expect("sites").insert(id, (slug.into(), token.into()));
        url
    }

    pub fn clear(&self) {
        self.open.lock().expect("sites").clear();
    }

    /// `host` : celui de l'adresse demandée ; `target` : chemin et paramètres d'origine.
    pub async fn page(&self, client: &Client, method: &Method, host: &str, target: &str, accept: &str) -> Page {
        let plain = |status: u16, text: String| Page { status, kind: "text/plain; charset=utf-8".into(), body: text.into_bytes() };
        if method != Method::GET && method != Method::HEAD { return plain(501, String::new()); }
        let id = host.split('.').next().unwrap_or_default();
        let Some((slug, token)) = self.open.lock().expect("sites").get(id).cloned() else { return plain(410, String::new()) };
        let accept: String = accept.chars().filter(|c| (' '..='~').contains(c)).take(300).collect();
        let query = url::form_urlencoded::Serializer::new(String::new())
            .append_pair("t", &token).append_pair("path", target).append_pair("accept", &accept).finish();
        let _turn = self.few.acquire().await.expect("file");
        let got = async {
            let r = client.api(Method::GET, &format!("/api/projects/{slug}/site/page?{query}"), Vec::new(), None).await?;
            Ok::<_, Error>(r.bytes().await?.to_vec())
        }.await;
        let data = match got {
            Ok(d) => d,
            Err(Error::Status { code, message, .. }) => return plain(if (400..600).contains(&code) { code } else { 502 }, message),
            Err(Error::Net(why)) => return plain(503, why),
            Err(_) => return plain(502, String::new()),
        };
        // Première ligne : statut et type ; ensuite, le contenu
        let cut = data.iter().position(|b| *b == b'\n').unwrap_or(data.len());
        let Ok(head) = serde_json::from_slice::<Head>(&data[..cut]) else { return plain(502, String::new()) };
        let mut body = data.get(cut + 1..).unwrap_or_default().to_vec();
        if head.kind.to_ascii_lowercase().starts_with("text/html") && accept.contains("text/html") { help(&mut body); }
        let status = if (200..300).contains(&head.status) || (400..600).contains(&head.status) { head.status } else { 502 };
        Page { status, kind: head.kind, body }
    }
}

/// Glisse HELPER au début de la page, sans la faire passer en mode de compatibilité (rien avant « <!doctype> »).
fn help(body: &mut Vec<u8>) {
    let start = String::from_utf8_lossy(&body[..body.len().min(4096)]).to_ascii_lowercase();
    let after = |tag: &str| start.match_indices(tag).find(|(i, _)| start[i + tag.len()..].starts_with(['>', ' ', '\n', '\r', '\t']))
        .and_then(|(i, _)| start[i..].find('>').map(|n| i + n + 1));
    // Un caractère abîmé à la conversion décalerait la position : on ne s'en sert que si le début est du texte simple
    let at = after("<head").or_else(|| after("<html")).or_else(|| after("<!doctype")).filter(|n| body[..*n].is_ascii());
    let at = at.unwrap_or(0);
    body.splice(at..at, HELPER.bytes());
}

#[cfg(test)]
mod tests {
    use super::*;

    fn helped(s: &str) -> String {
        let mut b = s.as_bytes().to_vec();
        help(&mut b);
        String::from_utf8(b).unwrap().replace(HELPER, "[+]")
    }

    #[test]
    fn helper_goes_after_the_first_tag() {
        assert_eq!(helped("<!DOCTYPE html><html lang=fr><HEAD class='a'><title>x"), "<!DOCTYPE html><html lang=fr><HEAD class='a'>[+]<title>x");
        assert_eq!(helped("<!doctype html><header>é"), "<!doctype html>[+]<header>é");
        assert_eq!(helped("bonjour"), "[+]bonjour");
        assert_eq!(helped(""), "[+]");
    }

    #[test]
    fn one_address_per_project() {
        let s = Sites::new("http://x.{}.localhost");
        let (a, b) = (s.show("d", "atlas", "t1"), s.show("d", "meteo", "t2"));
        assert_ne!(a, b);
        assert_eq!(a, s.show("d", "atlas", "t3"));
        assert_ne!(a, s.show("e", "atlas", "t3"));
        assert_eq!(s.open.lock().unwrap().len(), 3);
    }
}
