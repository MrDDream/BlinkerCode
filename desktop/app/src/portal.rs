//! Portails du bureau (xdg-desktop-portal) : sous Wayland, une application ne prend ni touches ni image de l'écran d'elle-même. Elle les
//! demande au bureau, qui interroge la personne. Tous les bureaux n'offrent pas tout : le raccourci demande GNOME 48 ou KDE Plasma 5.27.
use std::collections::HashMap;
use std::sync::Mutex;
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::mpsc::{Sender, channel};
use std::time::Duration;

use zbus::blocking::{Connection, MessageIterator, Proxy};
use zbus::zvariant::{OwnedObjectPath, OwnedValue, Value};
use zbus::{MatchRule, message::Type};

use crate::linux::{APP, apart, bus, token};

const DEST: &str = "org.freedesktop.portal.Desktop";
const PATH: &str = "/org/freedesktop/portal/desktop";
const KEYS: &str = "org.freedesktop.portal.GlobalShortcuts";
const SHOT: &str = "org.freedesktop.portal.Screenshot";
/// Le temps de lire la question du bureau et d'y répondre.
const PERSON: Duration = Duration::from_secs(120);

type Options<'a> = HashMap<&'a str, Value<'a>>;
type Results = HashMap<String, OwnedValue>;
type Press = Box<dyn Fn() + Send>;

#[derive(Default)]
struct State {
    on: bool,
    waiting: Option<HashMap<String, Sender<(u32, Results)>>>,
    /// Raccourci accordé : sa session, et les touches telles que le bureau les nomme.
    keys: Option<(OwnedObjectPath, String)>,
    press: Option<Press>,
}

static STATE: Mutex<State> = Mutex::new(State { on: false, waiting: None, keys: None, press: None });

fn start() -> zbus::Result<Connection> {
    let c = bus()?;
    let mut s = STATE.lock().unwrap();
    if s.on { return Ok(c); }
    // Dit au bureau quelle application parle, avant toute demande. Un portail plus ancien le devine, ou l'ignore
    let _ = Proxy::new(&c, DEST, PATH, "org.freedesktop.host.portal.Registry")?.call::<_, _, ()>("Register", &(APP, Options::new()));
    let signals = MessageIterator::for_match_rule(MatchRule::builder().msg_type(Type::Signal).sender(DEST)?.build(), &c, None)?;
    std::thread::spawn(move || for m in signals.flatten() {
        let (head, body) = (m.header(), m.body());
        match head.member().map(|m| m.as_str()) {
            Some("Response") => if let (Some(path), Ok(r)) = (head.path(), body.deserialize::<(u32, Results)>())
                && let Some(tx) = STATE.lock().unwrap().waiting.as_mut().and_then(|w| w.remove(path.as_str())) { let _ = tx.send(r); },
            Some("Activated") => if let Ok((session, _id, _at, more)) = body.deserialize::<(OwnedObjectPath, String, u64, Results)>() {
                if let Some(t) = more.get("activation_token").and_then(|t| t.downcast_ref::<&str>().ok()) { token(t); }
                let s = STATE.lock().unwrap();
                if let (true, Some(press)) = (s.keys.as_ref().is_some_and(|k| k.0 == session), &s.press) { press(); }
            },
            _ => {}
        }
    });
    s.on = true;
    Ok(c)
}

/// Une demande, et la réponse de la personne ou du bureau. « refused » : elle a dit non.
fn ask(iface: &str, wait: Duration, send: impl FnOnce(&Proxy<'_>, Options<'_>) -> zbus::Result<OwnedObjectPath>) -> Result<Results, String> {
    static N: AtomicU32 = AtomicU32::new(0);
    let c = start().map_err(|e| e.to_string())?;
    let mark = format!("blinkercode{}", N.fetch_add(1, Ordering::Relaxed));
    let me = c.unique_name().map(|n| n.trim_start_matches(':').replace('.', "_")).unwrap_or_default();
    let (path, (tx, rx)) = (format!("{PATH}/request/{me}/{mark}"), channel());
    let forget = |p: &str| { if let Some(w) = STATE.lock().unwrap().waiting.as_mut() { w.remove(p); } };
    // Écoutée avant d'être posée : la réponse peut arriver tout de suite
    STATE.lock().unwrap().waiting.get_or_insert_default().insert(path.clone(), tx);
    let sent = Proxy::new(&c, DEST, PATH, iface).and_then(|p| send(&p, HashMap::from([("handle_token", Value::from(mark.as_str()))])));
    let r = match sent {
        Ok(_) => rx.recv_timeout(wait).map_err(|e| e.to_string()),
        Err(e) => Err(e.to_string()),
    };
    forget(&path);
    match r? {
        (0, r) => Ok(r),
        (1, _) => Err("refused".into()),
        (n, _) => Err(format!("portal {n}")),
    }
}

fn version(iface: &str) -> u32 {
    apart(|| start().and_then(|c| Proxy::new(&c, DEST, PATH, iface)?.get_property("version")).unwrap_or(0))
}

/// « Ctrl+Alt+B » dans l'écriture des portails : « CTRL+ALT+b ».
fn trigger(keys: &str) -> String {
    let mut parts: Vec<String> = keys.split('+').map(str::to_owned).collect();
    if let Some(last) = parts.pop() {
        for p in &mut parts { *p = if p == "Super" { "LOGO".into() } else { p.to_uppercase() }; }
        parts.push(if last.len() == 1 || last == "Space" { last.to_lowercase() } else { last });
    }
    parts.join("+")
}

/// Ce que le bureau dit des touches : GNOME écrit « Press <Control><Alt>b », KDE « Ctrl+Alt+B ».
fn readable(text: &str) -> String {
    let Some((_, keys)) = text.split_once('<') else { return text.into() };
    let mut parts: Vec<String> = keys.split(['<', '>']).filter(|p| !p.is_empty()).map(|p| match p { "Control" | "Primary" => "Ctrl".into(), p => p.to_owned() }).collect();
    if let Some(k) = parts.last_mut().filter(|k| k.chars().count() == 1) { *k = k.to_uppercase(); }
    parts.join("+")
}

/// Demande le raccourci. Le bureau garde l'accord : il n'interroge plus la personne aux ouvertures suivantes.
pub fn bind(keys: &str, what: &str, press: impl Fn() + Send + 'static) -> Result<(), String> {
    apart(|| {
        release();
        let r = ask(KEYS, Duration::from_secs(20), |p, mut o| {
            o.insert("session_handle_token", Value::from("blinkercode"));
            p.call("CreateSession", &(o,))
        })?;
        let session = r.get("session_handle").and_then(|v| v.downcast_ref::<&str>().ok().map(str::to_owned)).ok_or("session")?;
        let session = OwnedObjectPath::try_from(session).map_err(|e| e.to_string())?;
        let want = vec![("quick", Options::from([("description", Value::from(what)), ("preferred_trigger", Value::from(trigger(keys)))]))];
        let r = ask(KEYS, PERSON, |p, o| p.call("BindShortcuts", &(&session, want, "", o)));
        let text = r.map(|r| r.get("shortcuts").and_then(|v| Vec::<(String, Results)>::try_from(v.try_clone().ok()?).ok()).unwrap_or_default().into_iter()
            .find(|(id, _)| id == "quick").map(|(_, o)| o.get("trigger_description").and_then(|t| t.downcast_ref::<&str>().ok()).unwrap_or_default().to_owned()));
        let mut s = STATE.lock().unwrap();
        s.keys = Some((session, String::new()));
        match text {
            Ok(Some(t)) => {
                s.keys.as_mut().expect("session").1 = readable(&t);
                s.press = Some(Box::new(press));
                Ok(())
            }
            other => {
                drop(s);
                release();
                Err(other.err().unwrap_or("refused".into()))
            }
        }
    })
}

/// Rend le raccourci : ces touches retournent aux autres programmes.
pub fn release() {
    let old = { let mut s = STATE.lock().unwrap(); s.press = None; s.keys.take() };
    if let Some((session, _)) = old {
        apart(|| { let _ = bus().and_then(|c| Proxy::new(&c, DEST, session, "org.freedesktop.portal.Session")?.call::<_, _, ()>("Close", &())); });
    }
}

/// « none » : ce bureau ne sait pas en donner ; « off » ; « on », avec les touches choisies.
pub fn keys() -> (&'static str, String) {
    if let Some((_, text)) = &STATE.lock().unwrap().keys { return ("on", text.clone()); }
    (if version(KEYS) == 0 { "none" } else { "off" }, String::new())
}

/// Image de l'écran, en PNG. Le portail l'écrit dans un fichier, souvent parmi les images de la personne : elle ne l'a pas demandé, il est retiré.
pub fn shot() -> Result<Vec<u8>, String> {
    let r = apart(|| ask(SHOT, PERSON, |p, mut o| {
        o.insert("interactive", Value::from(false));
        p.call("Screenshot", &("", o))
    }))?;
    let uri = r.get("uri").and_then(|v| v.downcast_ref::<&str>().ok()).ok_or("uri")?;
    let file = tauri::Url::parse(uri).ok().and_then(|u| u.to_file_path().ok()).ok_or("uri")?;
    let png = std::fs::read(&file).map_err(|e| e.to_string())?;
    let _ = std::fs::remove_file(file);
    Ok(png)
}

#[cfg(test)]
mod tests {
    #[test]
    fn triggers() {
        for (a, b) in [("Ctrl+Alt+B", "CTRL+ALT+b"), ("Shift+Super+Space", "SHIFT+LOGO+space"), ("Ctrl+F12", "CTRL+F12"), ("Ctrl+Alt+1", "CTRL+ALT+1")] { assert_eq!(super::trigger(a), b); }
        for (a, b) in [("Press <Control><Alt>b", "Ctrl+Alt+B"), ("Appuyer sur <Shift><Super>F5", "Shift+Super+F5"), ("Ctrl+Alt+B", "Ctrl+Alt+B"), ("", "")] { assert_eq!(super::readable(a), b); }
    }
}
