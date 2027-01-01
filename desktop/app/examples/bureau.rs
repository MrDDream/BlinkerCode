//! Faux bureau Linux pour les essais (tools/essai_fenetre.py) : notifications, place des icônes et compteur du dock, sur le bus de la session.
//! Il écrit ce qu'il reçoit, une ligne à la fois, et obéit aux lignes ajoutées au fichier donné : « clic o0 », « réponse bonjour », « ferme », « icône », « menu quit ».
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use zbus::blocking::{MessageIterator, Proxy, connection};
use zbus::zvariant::{OwnedValue, Value};
use zbus::{MatchRule, interface, message::Type};

struct Notes(Arc<Mutex<u32>>);

#[interface(name = "org.freedesktop.Notifications")]
impl Notes {
    fn get_capabilities(&self) -> Vec<&str> { vec!["actions", "body", "body-markup", "inline-reply"] }
    fn get_server_information(&self) -> (&str, &str, &str, &str) { ("bureau", "essai", "1", "1.2") }
    #[allow(clippy::too_many_arguments)]
    fn notify(&self, _app: &str, old: u32, _icon: &str, title: &str, text: &str, actions: Vec<String>, hints: HashMap<String, OwnedValue>, _wait: i32) -> u32 {
        let mut n = self.0.lock().unwrap();
        *n += 1;
        let id = if old > 0 { old } else { *n };
        println!("notification {id} [{title}] [{}] {actions:?} {}", text.replace('\n', " / "), hints.get("desktop-entry").is_some());
        *n = id.max(*n);
        id
    }
    fn close_notification(&self, id: u32) { println!("retirée {id}"); }
}

struct Icons(Arc<Mutex<String>>);

#[interface(name = "org.kde.StatusNotifierWatcher")]
impl Icons {
    fn register_status_notifier_item(&self, #[zbus(header)] h: zbus::message::Header<'_>, service: &str) {
        *self.0.lock().unwrap() = if service.starts_with('/') { h.sender().map(|s| s.to_string()).unwrap_or_default() } else { service.into() };
        println!("icône posée");
    }
    fn register_status_notifier_host(&self, _service: &str) {}
    #[zbus(property)]
    fn is_status_notifier_host_registered(&self) -> bool { true }
    #[zbus(property)]
    fn registered_status_notifier_items(&self) -> Vec<String> { vec![self.0.lock().unwrap().clone()] }
    #[zbus(property)]
    fn protocol_version(&self) -> i32 { 0 }
}

type Row = (i32, HashMap<String, OwnedValue>, Vec<OwnedValue>);

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let orders = std::env::args().nth(1).ok_or("fichier des ordres")?;
    let (last, icon) = (Arc::new(Mutex::new(0)), Arc::new(Mutex::new(String::new())));
    let c = connection::Builder::session()?.name("org.freedesktop.Notifications")?.name("org.kde.StatusNotifierWatcher")?
        .serve_at("/org/freedesktop/Notifications", Notes(last.clone()))?.serve_at("/StatusNotifierWatcher", Icons(icon.clone()))?.build()?;
    let rule = MatchRule::builder().msg_type(Type::Signal).interface("com.canonical.Unity.LauncherEntry")?.build();
    let counts = MessageIterator::for_match_rule(rule, &c, None)?;
    std::thread::spawn(move || for m in counts.flatten() {
        if let Ok((_, what)) = m.body().deserialize::<(String, HashMap<String, Value<'_>>)>() { println!("compteur {:?}", what.get("count")); }
    });
    println!("prêt");
    let mut done = 0;
    loop {
        std::thread::sleep(Duration::from_millis(100));
        let text = std::fs::read_to_string(&orders).unwrap_or_default();
        for line in text.lines().skip(done) {
            done += 1;
            let (what, arg) = line.split_once(' ').unwrap_or((line, ""));
            let id = *last.lock().unwrap();
            let tell = |name: &str, body: &(u32, &str)| c.emit_signal(None::<&str>, "/org/freedesktop/Notifications", "org.freedesktop.Notifications", name, body);
            let to = icon.lock().unwrap().clone();
            match what {
                "clic" => { tell("ActivationToken", &(id, "jeton"))?; tell("ActionInvoked", &(id, arg))?; }
                "réponse" => tell("NotificationReplied", &(id, arg))?,
                "ferme" => c.emit_signal(None::<&str>, "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "NotificationClosed", &(id, 2u32))?,
                "icône" => Proxy::new(&c, to, "/StatusNotifierItem", "org.kde.StatusNotifierItem")?.call::<_, _, ()>("Activate", &(0, 0))?,
                "menu" => {
                    let p = Proxy::new(&c, to, "/MenuBar", "com.canonical.dbusmenu")?;
                    let (_, (_, _, rows)): (u32, Row) = p.call("GetLayout", &(0, -1, Vec::<String>::new()))?;
                    for r in rows {
                        let (id, props, _): Row = r.try_into()?;
                        let label = props.get("label").and_then(|v| v.downcast_ref::<&str>().ok()).unwrap_or("-");
                        println!("menu {id} {label}");
                        if !arg.is_empty() && label.replace('_', "").starts_with(arg) { p.call::<_, _, ()>("Event", &(id, "clicked", Value::from(0), 0u32))?; }
                    }
                }
                _ => println!("ordre inconnu : {line}"),
            }
        }
    }
}
