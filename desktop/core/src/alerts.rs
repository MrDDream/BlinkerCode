//! Alertes de BlinkerCode : une requête reste ouverte (GET /api/alerts), rien ne passe par un service extérieur.
//! Mêmes règles que l'application Android (Alerts.kt) ; `blinkercode/alerts.py` décide de ce qui mérite d'être dit.
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use reqwest::Method;
use serde_json::{Value, json};
use tokio::time::sleep;

use crate::bridge::Bridge;
use crate::client::Client;
use crate::identity::{hex, random, sha256};
use crate::{Error, Result};

const WAIT: u64 = 50; // s : au-delà, un proxy pourrait couper

#[derive(Debug, Clone, Default, PartialEq)]
pub struct Alert {
    pub key: String,
    /// question, done, failed, quota, quota_reset ou clear.
    pub kind: String,
    pub slug: String,
    pub agent: String,
    pub branch: String,
    pub name: String,
    pub open: String,
    pub text: String,
    pub title: String,
    /// IA à qui une autre veut déléguer.
    pub delegate: String,
    pub used: i64,
    /// Question à laquelle on peut répondre d'ici : son numéro et ses choix.
    pub menu: Option<(String, Vec<String>)>,
}

/// Notification prête à montrer.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Note {
    pub tag: String,
    pub title: String,
    pub text: String,
    /// Conversation, tâche ou limite concernée.
    pub name: String,
    /// (texte, ce qui revient à `Alerts::act`)
    pub buttons: Vec<(String, String)>,
    /// Champ de réponse : ce qui y est écrit tant qu'il est vide, et le texte du bouton.
    pub reply: Option<(String, String)>,
    pub long: bool,
}

/// Identifiant d'une conversation pour Windows : ni nom de projet, ni signe spécial.
pub fn tag(slug: &str, branch: &str, agent: &str) -> String {
    short_tag(&format!("{slug}|{branch}|{agent}"))
}

fn query(branch: &str, agent: &str) -> String {
    let mut q = url::form_urlencoded::Serializer::new(String::new());
    if !branch.is_empty() { q.append_pair("branch", branch); }
    if agent != "claude" { q.append_pair("agent", agent); }
    let q = q.finish();
    if q.is_empty() { q } else { format!("?{q}") }
}

/// Page d'une conversation. L'interface nomme « branche » ce que le serveur nomme « branch » (static/ui/common.js, claudeHash).
pub fn page(slug: &str, branch: &str, agent: &str) -> String {
    format!("#/projets/{slug}/claude{}", query(branch, agent).replacen("?branch=", "?branche=", 1))
}

fn short_tag(of: &str) -> String {
    hex(&sha256(of.as_bytes()))[..16].into()
}

fn label(agent: &str) -> &'static str {
    match agent { "codex" => "Codex", "antigravity" => "Antigravity", _ => "Claude" }
}

/// Une réponse qui refuse ou annule.
fn refusal(option: &str) -> bool {
    let o = option.trim().to_lowercase();
    ["no", "non", "deny", "reject", "cancel", "annuler", "refuser", "exit", "quit", "back"].iter()
        .any(|w| o.strip_prefix(w).is_some_and(|rest| !rest.starts_with(|c: char| c.is_alphanumeric() || c == '_')))
}

/// La première réponse qui accepte et la première qui refuse, jamais « toujours autoriser ».
fn quick(options: &[String]) -> Vec<usize> {
    [options.iter().position(|o| !refusal(o)), options.iter().position(|o| refusal(o))].into_iter().flatten().collect()
}

fn brief(option: &str) -> String {
    let head = option.split(',').next().unwrap_or_default().trim();
    if head.is_empty() { option } else { head }.chars().take(40).collect()
}

impl Alert {
    pub fn read(v: &Value) -> Self {
        let s = |k: &str| v[k].as_str().unwrap_or_default().to_owned();
        let menu = v["menu"]["id"].as_str().and_then(|id| {
            let options: Option<Vec<String>> = v["menu"]["options"].as_array()?.iter().map(|o| o.as_str().map(str::to_owned)).collect();
            Some((id.to_owned(), options?))
        });
        Self { key: s("key"), kind: s("kind"), slug: s("slug"), agent: s("agent"), branch: s("branch"), name: s("name"), open: s("open"), text: s("text"),
            title: s("title"), delegate: s("delegate"), used: v["used"].as_f64().unwrap_or(0.0) as i64, menu }
    }

    fn chat(&self) -> bool {
        self.open == "chat" && !self.slug.is_empty() && !self.key.starts_with("ask:")
    }

    pub fn tag(&self) -> String {
        if self.chat() { tag(&self.slug, &self.branch, &self.agent) } else { short_tag(&self.key) }
    }

    fn query(&self) -> String {
        query(&self.branch, &self.agent)
    }

    /// Page de l'interface où mène un clic.
    pub fn page(&self) -> String {
        if self.chat() { return page(&self.slug, &self.branch, &self.agent); }
        match self.open.split_once(':') {
            Some(("versus", id)) if id.chars().all(|c| c.is_ascii_hexdigit()) => format!("#/comparer/{id}"),
            _ if self.open == "usage" => "#/utilisation".into(),
            _ if self.open == "schedules" => "#/planifiees".into(),
            _ => "#/".into(),
        }
    }

    /// `private` : application verrouillée, le titre seulement.
    pub fn note(&self, fr: bool, private: bool) -> Note {
        let who = label(&self.agent);
        let say = |f: String, e: String| if fr { f } else { e };
        let title = if !self.title.is_empty() { self.title.clone() }
            else if !self.delegate.is_empty() { say(format!("{who} veut déléguer à {}", label(&self.delegate)), format!("{who} wants to delegate to {}", label(&self.delegate))) }
            else {
                match self.kind.as_str() {
                    "question" => say(format!("{who} attend ta réponse"), format!("{who} is waiting for your answer")),
                    "quota" => say(format!("{who} : {} % du quota utilisé", self.used), format!("{who}: {}% of the limit used", self.used)),
                    "quota_reset" => say(format!("{who} : quota réinitialisé"), format!("{who}: limit reset")),
                    "failed" => say("Tâche en échec".into(), "Task failed".into()),
                    _ if self.open != "chat" => say("Tâche terminée".into(), "Task finished".into()),
                    _ => say(format!("{who} a terminé"), format!("{who} is done")),
                }
            };
        let mut n = Note { tag: self.tag(), title, long: self.kind == "question", ..Default::default() };
        if private { return n; }
        (n.text, n.name) = (self.text.clone(), self.name.clone());
        if self.chat() {
            if let ("question", Some((_, options))) = (self.kind.as_str(), &self.menu) {
                n.buttons = quick(options).into_iter().map(|i| (brief(&options[i]), format!("o{i}"))).collect();
            }
            if self.kind == "done" { n.reply = Some((say(format!("Message pour {who}"), format!("Message to {who}")), say("Répondre".into(), "Reply".into()))); }
        }
        n
    }
}

/// Texte sûr dans un document XML : balises neutralisées, signes interdits retirés.
fn xml(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&apos;"),
            '\n' | '\t' => out.push(c),
            c if c < ' ' || ('\u{7f}'..='\u{9f}').contains(&c) || matches!(c, '\u{fffe}' | '\u{ffff}') => {}
            c => out.push(c),
        }
    }
    out
}

impl Note {
    /// Contenu d'une notification de Windows.
    pub fn xml(&self) -> String {
        let cut = |s: &str, n: usize| xml(&s.chars().take(n).collect::<String>());
        let mut out = format!(r#"<toast launch="open"{}><visual><binding template="ToastGeneric"><text>{}</text>"#, if self.long { r#" duration="long""# } else { "" }, cut(&self.title, 120));
        if !self.text.is_empty() { out += &format!("<text>{}</text>", cut(&self.text, 500)); }
        if !self.name.is_empty() { out += &format!(r#"<text placement="attribution">{}</text>"#, cut(&self.name, 80)); }
        out += "</binding></visual>";
        if self.reply.is_some() || !self.buttons.is_empty() {
            out += "<actions>";
            if let Some((hint, _)) = &self.reply { out += &format!(r#"<input id="text" type="text" placeHolderContent="{}"/>"#, xml(hint)); }
            for (text, arg) in &self.buttons { out += &format!(r#"<action content="{}" arguments="{}" activationType="foreground"/>"#, xml(text), xml(arg)); }
            if let Some((_, button)) = &self.reply { out += &format!(r#"<action content="{}" arguments="reply" hint-inputId="text" activationType="foreground"/>"#, xml(button)); }
            out += "</actions>";
        }
        out + "</toast>"
    }
}

#[derive(Default)]
pub struct Alerts {
    /// Notifications affichées : celle d'une conversation remplace la précédente.
    shown: Mutex<HashMap<String, Alert>>,
    /// Conversation à l'écran, par fenêtre : inutile d'en prévenir tant que cette fenêtre est devant.
    here: Mutex<HashMap<String, String>>,
}

impl Alerts {
    pub fn at(&self, window: &str, tag: String) {
        let mut here = self.here.lock().unwrap();
        if tag.is_empty() { here.remove(window); } else { here.insert(window.into(), tag); }
    }

    /// La fenêtre est devant : la notification de la conversation affichée n'a plus d'objet.
    pub fn seen(&self, bridge: &Bridge, window: &str) {
        let here = self.here.lock().unwrap().get(window).cloned().unwrap_or_default();
        if !here.is_empty() && self.shown.lock().unwrap().remove(&here).is_some() { bridge.host.dismiss(&here); }
    }

    /// `last` à garder pour la suite.
    async fn turn(&self, bridge: &Bridge, last: i64) -> Result<i64> {
        let page = bridge.client.json(&format!("/api/alerts?after={last}&wait={}", if last > 0 { WAIT } else { 0 })).await?;
        for a in page["alerts"].as_array().into_iter().flatten().map(Alert::read) { self.show(bridge, a); }
        Ok(page["last"].as_i64().unwrap_or(last).max(last))
    }

    fn show(&self, bridge: &Bridge, a: Alert) {
        if a.kind == "clear" {
            // L'alerte de départ peut manquer (session fermée) : on la retrouve par sa clé
            let gone: Vec<String> = { let mut m = self.shown.lock().unwrap(); let t: Vec<_> = m.iter().filter(|(_, x)| x.key == a.key).map(|(t, _)| t.clone()).collect(); for x in &t { m.remove(x); } t };
            for t in gone { bridge.host.dismiss(&t); }
            return;
        }
        let tag = a.tag();
        if a.chat() && !bridge.locked() && bridge.host.focused().is_some_and(|w| self.here.lock().unwrap().get(&w) == Some(&tag)) { return; }
        let note = a.note(bridge.french(), bridge.locked());
        self.shown.lock().unwrap().insert(tag, a);
        bridge.host.notify(&note);
    }

    /// Clic sur une notification (`arg` : « open », « o0 », « reply »…). Renvoie vrai s'il faut montrer la fenêtre.
    pub async fn act(&self, bridge: &Bridge, tag: &str, arg: &str, text: &str) -> bool {
        let Some(a) = self.shown.lock().unwrap().remove(tag) else { return true };
        let text = text.trim();
        let choice = arg.strip_prefix('o').and_then(|n| n.parse::<usize>().ok());
        if bridge.locked() || (choice.is_none() && (arg != "reply" || text.is_empty())) {
            if a.chat() && bridge.raise(&a.slug, &a.branch, &a.agent) { return false; }
            bridge.live.go(&a.page());
            return true;
        }
        let Err(e) = answer(&bridge.client, &a, choice, text).await else { return false };
        let fr = bridge.french();
        let why = match e {
            Error::Status { message, .. } if !message.is_empty() => message,
            _ if fr => "Serveur injoignable.".into(),
            _ => "Server unreachable.".into(),
        };
        bridge.host.notify(&Note { tag: tag.into(), title: if fr { "Réponse non envoyée" } else { "Answer not sent" }.into(), name: a.name.clone(),
            text: if text.is_empty() { why } else { format!("{why}\n« {text} »") }, long: true, ..Default::default() });
        self.shown.lock().unwrap().insert(tag.into(), Alert { menu: None, kind: "failed".into(), ..a });
        false
    }

    pub fn clear(&self, bridge: &Bridge) {
        for t in std::mem::take(&mut *self.shown.lock().unwrap()).into_keys() { bridge.host.dismiss(&t); }
    }
}

async fn answer(client: &Client, a: &Alert, choice: Option<usize>, text: &str) -> Result<()> {
    let (path, body) = match (choice, &a.menu) {
        (Some(i), Some((menu, _))) => ("answer", json!({ "menu": menu, "option": i })),
        (Some(_), None) => return Err(Error::Closed),
        // Même identifiant si la requête est refaite : l'IA ne reçoit le message qu'une fois
        (None, _) => ("send", json!({ "text": text, "files": [], "key": hex(&random::<16>()) })),
    };
    client.api(Method::POST, &format!("/api/projects/{}/chat/{path}{}", a.slug, a.query()), body.to_string().into_bytes(), None).await.map(|_| ())
}

/// Tourne tant que l'application est ouverte. Après une veille du PC, ce qui s'est passé entre-temps arrive d'un coup.
pub async fn run(bridge: Arc<Bridge>) {
    let mut changed = bridge.changed.subscribe();
    let (mut last, mut pause, mut device) = (0, 3, String::new());
    loop {
        changed.mark_unchanged();
        let s = bridge.client.store.get();
        if s.device != device {
            bridge.alerts.clear(&bridge);
            (last, pause, device) = (0, 3, s.device.clone());
        }
        if !s.alerts || s.device.is_empty() || !s.code.is_empty() {
            last = 0; // rien à rattraper : c'était voulu
            if changed.changed().await.is_err() { return; }
            continue;
        }
        let r = tokio::select! {
            r = bridge.alerts.turn(&bridge, last) => r,
            _ = changed.changed() => continue,
        };
        match r {
            Ok(n) => (last, pause) = (n, 3),
            Err(_) => {
                tokio::select! { () = sleep(Duration::from_secs(pause)) => {}, _ = changed.changed() => {} }
                pause = (pause * 2).min(60);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn alert(v: Value) -> Alert { Alert::read(&v) }

    #[test]
    fn answers_never_include_always() {
        let o = |l: &[&str]| l.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(quick(&o(&["Yes", "Yes, allow all edits during this session", "No, and tell Claude what to do"])), [0, 2]);
        assert_eq!(quick(&o(&["Note de version", "Non"])), [0, 1]);
        assert_eq!(quick(&o(&["Nothing", "Cancel"])), [0, 1]);
        assert_eq!(brief("No, and tell Claude what to do"), "No");
        assert_eq!(brief(", x"), ", x");
    }

    #[test]
    fn note_and_page() {
        let a = alert(json!({ "key": "k", "kind": "question", "slug": "atlas", "agent": "codex", "branch": "essai & x", "open": "chat", "name": "Atlas", "text": "On y va ?", "menu": { "id": "m1", "options": ["Yes", "No"] } }));
        let n = a.note(true, false);
        assert_eq!((n.title.as_str(), n.buttons.len(), n.reply.is_none()), ("Codex attend ta réponse", 2, true));
        assert_eq!(a.page(), "#/projets/atlas/claude?branche=essai+%26+x&agent=codex");
        assert_eq!(a.query(), "?branch=essai+%26+x&agent=codex");
        let hidden = a.note(false, true);
        assert_eq!((hidden.title.as_str(), hidden.text.as_str(), hidden.name.as_str(), hidden.buttons.len()), ("Codex is waiting for your answer", "", "", 0));
        assert_eq!(a.tag(), tag("atlas", "essai & x", "codex"));
        let v = alert(json!({ "key": "versus:ab12", "kind": "done", "slug": "atlas", "agent": "", "branch": null, "open": "versus:ab12", "title": "Comparaison terminée" }));
        assert_eq!((v.page().as_str(), v.note(true, false).reply), ("#/comparer/ab12", None));
        assert_eq!(alert(json!({ "key": "ask:1", "kind": "question", "slug": "atlas", "agent": "claude", "open": "chat", "delegate": "codex" })).page(), "#/");
        assert_eq!(alert(json!({ "open": "versus:x/../y" })).page(), "#/");
        assert_eq!(alert(json!({ "kind": "quota", "agent": "claude", "used": 91.6, "open": "usage" })).note(true, false).title, "Claude : 91 % du quota utilisé");
    }

    #[test]
    fn nothing_escapes_the_xml() {
        let n = Note { title: "</text><action/>".into(), text: "a & b \u{0} \u{1b}[31m \"x\" 'y' 😀".into(), name: "<b>".into(), buttons: vec![("\"/><x a=\"".into(), "o0".into())], ..Default::default() };
        let x = n.xml();
        assert!(!x.contains("<action/>") && !x.contains("<x ") && !x.contains("<b>") && !x.contains('\u{0}') && !x.contains('\u{1b}'), "{x}");
        assert!(x.contains("a &amp; b") && x.contains("😀") && x.contains("&quot;/&gt;&lt;x a=&quot;"), "{x}");
    }
}
