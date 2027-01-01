//! Ce qui dépend du système, sous Linux. Tout passe par le bus de la session (D-Bus), comme le fait chaque bureau : GNOME, KDE, Xfce…
//! Un bureau n'a pas forcément tout : sans service de notifications ou sans place pour les icônes, l'application le dit et continue.
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

use blinkercode_core::{alerts::Note, identity::{Identity, KeyringIdentity}};
use tauri::WebviewWindow;
use zbus::blocking::{Connection, MessageIterator, Proxy, connection};
use zbus::zvariant::Value;
use zbus::{MatchRule, message::Type};

use gtk::gdk;
use gtk::prelude::*;

use crate::portal;
use crate::system::Hello;

/// Nom du fichier .desktop posé par le paquet (tauri.linux.conf.json, productName) : le bureau y lit l'icône et le nom.
pub const APP: &str = "blinkercode-desktop";
const ICON: &str = "BlinkerCode";
const NOTES: (&str, &str) = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications");
const TRAY: (&str, &str) = ("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher");
/// Notifications dont on attend encore un clic : elles restent souvent longtemps dans l'historique du bureau.
const KEPT: usize = 60;

pub fn identity(data: &Path) -> Arc<dyn Identity> {
    Arc::new(KeyringIdentity::new(data.to_owned()))
}

pub fn version() -> String {
    let name = std::fs::read_to_string("/etc/os-release").unwrap_or_default().lines()
        .find_map(|l| l.strip_prefix("PRETTY_NAME=").map(|v| v.trim_matches('"').to_owned()));
    name.map_or("Linux".into(), |n| format!("Linux ({n})"))
}

pub fn fatal(why: &str) {
    eprintln!("BlinkerCode : {why}");
}

// --- Bus de la session

/// Un appel bloquant n'a pas le droit de tourner dans le fil d'une tâche : il a le sien, et on l'attend.
pub fn apart<T: Send>(f: impl FnOnce() -> T + Send) -> T {
    std::thread::scope(|s| s.spawn(f).join().expect("bus"))
}

/// Une seule connexion : les clics arrivent à celle qui a montré la notification.
pub fn bus() -> zbus::Result<Connection> {
    static BUS: Mutex<Option<Connection>> = Mutex::new(None);
    let mut kept = BUS.lock().unwrap();
    if let Some(c) = &*kept { return Ok(c.clone()); }
    let c = connection::Builder::session()?.method_timeout(Duration::from_secs(5)).build()?;
    Ok(kept.insert(c).clone())
}

// --- Notifications

type Click = Box<dyn Fn(String, String) + Send>;
struct Shown { id: u32, tag: String, click: Click }

#[derive(Default)]
pub struct Toasts {
    shown: Arc<Mutex<Vec<Shown>>>,
    listening: Mutex<bool>,
}

/// Texte sûr : signes invisibles retirés, balises neutralisées quand le bureau en lit.
fn plain(text: &str, max: usize, markup: bool) -> String {
    let mut out = String::new();
    for c in text.chars().filter(|c| *c == '\n' || !c.is_control()).take(max) {
        match c {
            '&' if markup => out.push_str("&amp;"),
            '<' if markup => out.push_str("&lt;"),
            '>' if markup => out.push_str("&gt;"),
            c => out.push(c),
        }
    }
    out
}

/// Boutons au format du bureau : nom, texte, nom, texte… Sans champ de réponse chez lui, « Répondre » ouvre la conversation.
fn actions(n: &Note, fr: bool, inline: bool) -> Vec<&str> {
    // Clic sur la notification elle-même ; quelques bureaux (Xfce) en font un bouton de plus
    let mut out = vec!["default", if fr { "Ouvrir" } else { "Open" }];
    for (text, arg) in &n.buttons { out.extend([arg.as_str(), text.as_str()]); }
    if let Some((_, button)) = &n.reply { out.extend([if inline { "inline-reply" } else { "reply" }, button.as_str()]); }
    out
}

impl Toasts {
    pub fn new(_id: &str) -> Self {
        Self::default()
    }

    /// `click` reçoit ce qui a été choisi et le texte écrit.
    pub fn show(&self, n: &Note, fr: bool, click: impl Fn(String, String) + Send + 'static) -> Result<(), String> {
        apart(|| self.send(n, fr, Box::new(click))).map_err(|e| e.to_string())
    }

    fn send(&self, n: &Note, fr: bool, click: Click) -> zbus::Result<()> {
        let c = bus()?;
        self.listen(&c)?;
        let p = Proxy::new(&c, NOTES.0, NOTES.1, NOTES.0)?;
        let can: Vec<String> = p.call("GetCapabilities", &())?;
        let can = |k: &str| can.iter().any(|c| c == k);
        let text = [&n.name, &n.text].into_iter().filter(|t| !t.is_empty()).map(|t| plain(t, 500, can("body-markup"))).collect::<Vec<_>>().join(" · ");
        let mut hints = HashMap::from([("desktop-entry", Value::from(APP))]);
        if let Some((hint, button)) = &n.reply {
            hints.insert("x-kde-reply-placeholder-text", Value::from(hint.as_str()));
            hints.insert("x-kde-reply-submit-button-text", Value::from(button.as_str()));
        }
        let old = self.shown.lock().unwrap().iter().find(|s| s.tag == n.tag).map_or(0, |s| s.id);
        let buttons = if can("actions") { actions(n, fr, can("inline-reply")) } else { Vec::new() };
        let id: u32 = p.call("Notify", &("BlinkerCode", old, ICON, plain(&n.title, 120, false), text, buttons, hints, if n.long { 25_000i32 } else { -1 }))?;
        let mut shown = self.shown.lock().unwrap();
        shown.retain(|s| s.tag != n.tag && s.id != id);
        shown.push(Shown { id, tag: n.tag.clone(), click });
        if shown.len() > KEPT { shown.remove(0); }
        Ok(())
    }

    /// Écoute les clics, dans un fil à part, tant que la connexion tient.
    fn listen(&self, c: &Connection) -> zbus::Result<()> {
        let mut on = self.listening.lock().unwrap();
        if *on { return Ok(()); }
        let rule = MatchRule::builder().msg_type(Type::Signal).interface(NOTES.0)?.path(NOTES.1)?.build();
        let (signals, shown) = (MessageIterator::for_match_rule(rule, c, None)?, self.shown.clone());
        std::thread::spawn(move || {
            for m in signals.flatten() {
                let (head, body) = (m.header(), m.body());
                let take = |id: u32| { let mut s = shown.lock().unwrap(); s.iter().position(|s| s.id == id).map(|i| s.remove(i)) };
                match head.member().map(|m| m.as_str()) {
                    // Arrive juste avant le clic : ce qui autorise la fenêtre à passer devant, sous Wayland
                    Some("ActivationToken") => if let Ok((id, token)) = body.deserialize::<(u32, String)>()
                        && shown.lock().unwrap().iter().any(|s| s.id == id) { self::token(&token); },
                    Some("ActionInvoked") => if let Ok((id, what)) = body.deserialize::<(u32, String)>() && let Some(s) = take(id) {
                        (s.click)(if what == "default" || what == "inline-reply" { "open".into() } else { what }, String::new());
                    },
                    Some("NotificationReplied") => if let Ok((id, text)) = body.deserialize::<(u32, String)>() && let Some(s) = take(id) {
                        (s.click)("reply".into(), text);
                    },
                    // 1 : le temps d'affichage est passé, mais elle reste cliquable dans l'historique du bureau
                    Some("NotificationClosed") => if let Ok((id, why)) = body.deserialize::<(u32, u32)>() && why != 1 { take(id); },
                    _ => {}
                }
            }
        });
        *on = true;
        Ok(())
    }

    fn close(ids: &[u32]) {
        if ids.is_empty() { return; }
        apart(|| if let Ok(p) = bus().and_then(|c| Proxy::new(&c, NOTES.0, NOTES.1, NOTES.0)) {
            for id in ids { let _ = p.call::<_, _, ()>("CloseNotification", id); }
        });
    }

    fn drain(&self, which: impl Fn(&Shown) -> bool) -> Vec<u32> {
        let mut s = self.shown.lock().unwrap();
        let ids = s.iter().filter(|s| which(s)).map(|s| s.id).collect();
        s.retain(|s| !which(s));
        ids
    }

    pub fn dismiss(&self, tag: &str) {
        Self::close(&self.drain(|s| s.tag == tag));
    }

    /// Aucun service de notifications dans cette session. Celles coupées dans les réglages du bureau ne se voient pas d'ici.
    pub fn blocked(&self) -> bool {
        apart(|| bus().and_then(|c| Proxy::new(&c, NOTES.0, NOTES.1, NOTES.0)?.call::<_, _, Vec<String>>("GetCapabilities", &())).is_err())
    }
}

// --- Fenêtre, icône, compteur

static TOKEN: Mutex<Option<(String, Instant)>> = Mutex::new(None);

pub fn token(t: &str) {
    *TOKEN.lock().unwrap() = Some((t.into(), Instant::now()));
}

/// Avant de ramener une fenêtre devant : donne au bureau la preuve qu'un clic l'a demandé. Sans elle, Wayland la laisse derrière.
pub fn wake(w: &WebviewWindow) {
    let Some((token, _)) = TOKEN.lock().unwrap().take().filter(|(_, at)| at.elapsed() < Duration::from_secs(10)) else { return };
    let win = w.clone();
    let _ = w.run_on_main_thread(move || if let Ok(g) = win.gtk_window() { g.set_startup_id(&token) });
}

/// Le bureau montre-t-il les icônes des applications ? GNOME seul, non : il lui faut l'extension AppIndicator, présente dans Ubuntu.
pub fn icons() -> bool {
    apart(|| bus().and_then(|c| Proxy::new(&c, TRAY.0, TRAY.1, TRAY.0)?.get_property("IsStatusNotifierHostRegistered")).unwrap_or(false))
}

/// Nombre posé sur l'icône du dock ou de la barre des tâches (Ubuntu, KDE). Les autres bureaux l'ignorent.
pub fn count(n: usize) {
    apart(|| if let Ok(c) = bus() {
        let what = HashMap::from([("count", Value::from(n as i64)), ("count-visible", Value::from(n > 0))]);
        let _ = c.emit_signal(None::<&str>, "/com/canonical/unity/launcherentry/blinkercode", "com.canonical.Unity.LauncherEntry", "Update", &(format!("application://{APP}.desktop"), what));
    });
}

// --- Verrou : polkit, comme pour installer un paquet, mais avec le mot de passe de la personne (ou son empreinte)

const LOCK: &str = "io.github.mrddream.blinkercode.unlock"; // linux/io.github.mrddream.blinkercode.policy, posé par le paquet
const POLKIT: (&str, &str, &str) = ("org.freedesktop.PolicyKit1", "/org/freedesktop/PolicyKit1/Authority", "org.freedesktop.PolicyKit1.Authority");

type Action = (String, String, String, String, String, String, u32, u32, u32, HashMap<String, String>);

/// Prêt si polkit connaît notre action. Un service qui ne répond pas n'est pas « absent » : le verrou s'ouvrirait tout seul.
pub fn hello() -> Hello {
    static READY: OnceLock<()> = OnceLock::new();
    if READY.get().is_some() { return Hello::Ready; }
    let all = apart(|| connection::Builder::system()?.method_timeout(Duration::from_secs(5)).build()
        .and_then(|c| Proxy::new(&c, POLKIT.0, POLKIT.1, POLKIT.2)?.call::<_, _, Vec<Action>>("EnumerateActions", &"")));
    match all {
        Ok(all) if all.iter().any(|a| a.0 == LOCK) => { let _ = READY.set(()); Hello::Ready }
        Ok(_) => Hello::Absent,
        Err(e) => { eprintln!("polkit : {e}"); Hello::Unknown }
    }
}

/// Le bureau pose la question lui-même. Bloque jusqu'à la réponse.
pub fn verify(_window: isize, _text: &str) -> Result<bool, String> {
    apart(|| {
        let c = connection::Builder::system()?.method_timeout(Duration::from_secs(180)).build()?;
        let me = c.unique_name().map(|n| n.to_string()).unwrap_or_default();
        let who = ("system-bus-name", HashMap::from([("name", Value::from(me))]));
        let (yes, _, _): (bool, bool, HashMap<String, String>) = Proxy::new(&c, POLKIT.0, POLKIT.1, POLKIT.2)?
            .call("CheckAuthorization", &(who, LOCK, HashMap::<&str, &str>::new(), 1u32, ""))?;
        Ok(yes)
    }).map_err(|e: zbus::Error| format!("polkit ({e})"))
}

// --- Démarrage avec la session

/// Chemin d'un programme dans une ligne « Exec » : entre guillemets, avec ses signes spéciaux protégés deux fois (le fichier, puis la ligne).
fn exec(exe: &str) -> String {
    let mut out = String::from("\"");
    for c in exe.chars() {
        match c {
            '"' | '`' | '$' => { out.push_str(r"\\"); out.push(c); }
            '\\' => out.push_str(r"\\\\"),
            '%' => out.push_str("%%"),
            c => out.push(c),
        }
    }
    out + "\""
}

fn autostart_in(dir: PathBuf, exe: &str, on: bool) -> std::io::Result<()> {
    let file = dir.join("blinkercode.desktop");
    if !on {
        return std::fs::remove_file(file).or_else(|e| if e.kind() == std::io::ErrorKind::NotFound { Ok(()) } else { Err(e) });
    }
    let line = format!("Exec={} {}", exec(exe), crate::HIDDEN);
    // Déjà là : ce que la personne y a changé depuis son bureau reste
    if std::fs::read_to_string(&file).is_ok_and(|t| t.lines().any(|l| l == line)) { return Ok(()); }
    std::fs::create_dir_all(&dir)?;
    std::fs::write(file, format!("[Desktop Entry]\nType=Application\nName=BlinkerCode\nIcon={ICON}\n{line}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n"))
}

/// Pour cette personne seulement.
pub fn autostart(on: bool) -> Result<(), String> {
    let dir = std::env::var_os("XDG_CONFIG_HOME").map(PathBuf::from).filter(|p| p.is_absolute())
        .or_else(|| std::env::var_os("HOME").map(|h| Path::new(&h).join(".config"))).ok_or("HOME")?;
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    autostart_in(dir.join("autostart"), exe.to_str().ok_or("exe")?, on).map_err(|e| e.to_string())
}

// --- Écran et raccourci : par X11 quand c'est lui, sinon par les portails

/// Décidé par GTK à l'ouverture. À appeler depuis le fil principal.
pub fn begin() {
    let _ = WAYLAND.set(gdk::Display::default().is_some_and(|d| d.type_().name().contains("Wayland")));
}
static WAYLAND: OnceLock<bool> = OnceLock::new();
pub fn wayland() -> bool {
    WAYLAND.get().copied().unwrap_or(false)
}

/// Raccourci tenu par le bureau : ce qu'il en dit. Rien sous X11, où l'application prend ses touches elle-même.
pub fn keys() -> serde_json::Value {
    if !wayland() { return serde_json::Value::Null; }
    let (state, text) = portal::keys();
    serde_json::json!({ "state": state, "text": text })
}

pub fn grant(on: bool, keys: &str, fr: bool, press: impl Fn() + Send + 'static) -> Result<(), String> {
    if !on || !wayland() { portal::release(); return Ok(()); }
    portal::bind(if keys.is_empty() { "Ctrl+Alt+B" } else { keys }, if fr { "Nouvelle demande" } else { "New request" }, press)
}

/// Écran où se trouve la souris, en PNG.
pub fn shot(app: &tauri::AppHandle) -> Result<Vec<u8>, String> {
    if wayland() { return portal::shot(); }
    let (tx, rx) = std::sync::mpsc::channel();
    app.run_on_main_thread(move || {
        let run = || {
            let d = gdk::Display::default()?;
            let (screen, x, y) = d.default_seat()?.pointer()?.position();
            let at = d.monitor_at_point(x, y)?.geometry();
            screen.root_window()?.pixbuf(at.x(), at.y(), at.width(), at.height())?.save_to_bufferv("png", &[]).ok()
        };
        let _ = tx.send(run());
    }).map_err(|e| e.to_string())?;
    rx.recv_timeout(Duration::from_secs(10)).ok().flatten().ok_or("screen".into())
}

/// Un second lancement ne fait que réveiller le premier : il lui passe la preuve du clic reçue du bureau, pour que la fenêtre vienne devant.
pub fn relay() {
    use std::os::unix::process::CommandExt;
    let Some(t) = ["XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID"].iter().find_map(|k| std::env::var(k).ok().filter(|v| !v.is_empty())) else { return };
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    if args.iter().any(|a| a.to_string_lossy().starts_with(crate::TOKEN)) { return; }
    if let Ok(exe) = std::env::current_exe() { let _ = std::process::Command::new(exe).args(args).arg(format!("{}{t}", crate::TOKEN)).exec(); }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn notes() {
        assert_eq!(plain("a <b>&\u{1b}[31m\u{0}\nc", 500, true), "a &lt;b&gt;&amp;[31m\nc");
        assert_eq!(plain("a <b>", 3, false), "a <");
        let n = Note { buttons: vec![("Oui".into(), "o0".into())], reply: Some(("Message".into(), "Répondre".into())), ..Default::default() };
        assert_eq!(actions(&n, true, true), ["default", "Ouvrir", "o0", "Oui", "inline-reply", "Répondre"]);
        assert_eq!(actions(&n, false, false)[4], "reply");
    }

    #[test]
    fn starts_with_the_session() {
        let dir = std::env::temp_dir().join(format!("bc-auto-{}", std::process::id()));
        let (file, read) = (dir.join("blinkercode.desktop"), |f: &Path| std::fs::read_to_string(f).unwrap());
        autostart_in(dir.clone(), "/usr/bin/BlinkerCode", true).unwrap();
        assert!(read(&file).contains("\nExec=\"/usr/bin/BlinkerCode\" --hidden\n"));
        // Coupé depuis le bureau : pas remis en marche à l'ouverture suivante ; programme déplacé : remis
        std::fs::write(&file, read(&file).replace("enabled=true", "enabled=false")).unwrap();
        autostart_in(dir.clone(), "/usr/bin/BlinkerCode", true).unwrap();
        assert!(read(&file).contains("enabled=false"));
        autostart_in(dir.clone(), "/opt/a b/$x%", true).unwrap();
        assert!(read(&file).contains("Exec=\"/opt/a b/\\\\$x%%\" --hidden"), "{}", read(&file));
        for _ in 0..2 { autostart_in(dir.clone(), "", false).unwrap(); }
        assert!(!file.exists());
        std::fs::remove_dir(dir).unwrap();
    }
}
