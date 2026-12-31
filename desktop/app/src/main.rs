//! Fenêtre de BlinkerCode. L'interface ne parle qu'au protocole privé « blinker » (voir core/src/bridge.rs) :
//! aucune commande Tauri n'est ouverte à la page (capabilities vides).
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use blinkercode_core::{alerts::{self, Note}, bridge::{Bridge, Caller, Host, MAIN, TALK, kind}, client::Client, live::Live, store::{Settings, Store}, update::{Kind, Offer}};
use serde_json::{Value, json};
use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent, Wry};
use tauri_plugin_global_shortcut::ShortcutState;

#[cfg(not(windows))]
mod install;
#[cfg(not(windows))]
mod linux;
#[cfg(not(windows))]
mod portal;
mod quick;
mod system;
mod tray;

const SCHEME: &str = "blinker";
/// Adresse de la page : WebView2 n'accepte pas de protocole privé, Tauri le présente comme un site local.
const ORIGIN: &str = if cfg!(windows) { "http://blinker.localhost" } else { "blinker://localhost" };
/// Aperçu d'un site : un autre protocole, donc une autre origine que l'interface (voir core/src/site.rs).
const SITE_SCHEME: &str = "blinkersite";
const SITE: &str = if cfg!(windows) { "http://blinkersite.{}.localhost" } else { "blinkersite://{}.localhost" };
/// Une règle CSP n'accepte de joker qu'en tête du nom.
const FRAMES: &str = if cfg!(windows) { "http://*.localhost" } else { "blinkersite:" };
const QUICK: &str = "quick";
/// Donné par Windows à l'ouverture de la session : l'application reste près de l'horloge.
const HIDDEN: &str = "--hidden";
/// Ouvre la petite fenêtre : pour un raccourci créé dans les réglages du bureau.
const NEW: &str = "--quick";
/// Preuve d'un clic, passée par un second lancement (linux.rs).
const TOKEN: &str = "--token=";
/// Verrou choisi, aucune fenêtre à l'écran depuis ce temps : Windows Hello est redemandé.
const AWAY: Duration = Duration::from_secs(5 * 60);

struct Desk {
    app: AppHandle,
    toasts: system::Toasts,
    /// Pourquoi le raccourci n'a pas pu être pris à l'ouverture.
    taken: Mutex<String>,
    /// Pourquoi la dernière notification n'a pas pu être montrée.
    silent: Mutex<String>,
}

impl Host for Desk {
    fn asset(&self, path: &str) -> Option<(Vec<u8>, &'static str)> {
        self.app.asset_resolver().get(path.to_owned()).filter(|_| !path.is_empty()).map(|a| (a.bytes, kind(path)))
    }
    fn browse(&self, url: &str) -> Result<(), String> {
        tauri_plugin_opener::open_url(url, None::<&str>).map_err(|e| e.to_string())
    }
    fn notify(&self, n: &Note) {
        let (app, tag) = (self.app.clone(), n.tag.clone());
        let fr = self.app.try_state::<Arc<Bridge>>().is_some_and(|b| b.french());
        let r = self.toasts.show(n, fr, move |arg, text| {
            let (app, tag) = (app.clone(), tag.clone());
            tauri::async_runtime::spawn(async move {
                let b = app.state::<Arc<Bridge>>().inner().clone();
                if b.alerts.act(&b, &tag, &arg, &text).await { show(&app); }
            });
        });
        *self.silent.lock().unwrap() = r.err().unwrap_or_default();
    }
    fn dismiss(&self, tag: &str) {
        self.toasts.dismiss(tag);
    }
    fn focused(&self) -> Option<String> {
        self.app.webview_windows().into_iter().find(|(_, w)| w.is_visible().unwrap_or(false) && w.is_focused().unwrap_or(false)).map(|(l, _)| l)
    }
    fn detach(&self, label: &str, page: &str) -> Result<(), String> {
        let (app, label, page) = (self.app.clone(), label.to_owned(), page.to_owned());
        // Comme la petite fenêtre : jamais depuis l'événement lui-même
        std::thread::spawn(move || if let Err(e) = talk(&app, &label, &page) {
            eprintln!("conversation détachée : {e}");
            app.state::<Arc<Bridge>>().closed(&label);
        });
        Ok(())
    }
    fn raise(&self, label: &str) {
        if let Some(w) = self.app.get_webview_window(label) { front(&w); }
    }
    fn close(&self, label: &str) {
        if let Some(w) = self.app.get_webview_window(label) { let _ = w.close(); }
    }
    fn title(&self, label: &str, text: &str) {
        if let Some(w) = self.app.get_webview_window(label) { let _ = w.set_title(if text.is_empty() { "BlinkerCode" } else { text }); }
    }
    fn apply(&self, before: &Settings, after: &Settings) -> Result<(), String> {
        if before.shortcut != after.shortcut {
            if let Err(e) = quick::shortcut(&self.app, &after.shortcut) {
                let _ = quick::shortcut(&self.app, &before.shortcut);
                return Err(e);
            }
            self.taken.lock().unwrap().clear();
        }
        if before.granted != after.granted { grant(&self.app, after)?; }
        if before.autostart != after.autostart { system::autostart(after.autostart)?; }
        tray::set(&self.app, after).map_err(|e| e.to_string())
    }
    fn status(&self) -> Value {
        json!({ "hello": system::hello().name(), "blocked": self.toasts.blocked(), "icons": system::icons(), "keys": system::keys(), "shortcut": *self.taken.lock().unwrap(), "toast": *self.silent.lock().unwrap() })
    }
    fn verify(&self) -> Result<bool, String> {
        let fr = self.app.state::<Arc<Bridge>>().french();
        let w = self.focused().and_then(|l| self.app.get_webview_window(&l)).or_else(|| self.app.get_webview_window(MAIN)).ok_or("window")?;
        #[cfg(windows)]
        let hwnd = w.hwnd().map_err(|e| e.to_string())?.0 as isize;
        #[cfg(not(windows))]
        let hwnd = { let _ = w; 0 };
        system::verify(hwnd, if fr { "BlinkerCode vérifie que c’est bien toi." } else { "BlinkerCode is checking that it is you." })
    }
    fn shot(&self) -> Result<Vec<u8>, String> {
        let w = self.app.get_webview_window(QUICK);
        if let Some(w) = &w { let _ = w.hide(); }
        std::thread::sleep(Duration::from_millis(250)); // le temps que Windows redessine ce qui était dessous
        let r = system::shot(&self.app);
        if let Some(w) = &w { let _ = w.show(); let _ = w.set_focus(); }
        r
    }
    fn machine(&self) -> (String, String) {
        (gethostname::gethostname().to_string_lossy().into_owned(), system::version())
    }
    fn window(&self, from: &str, act: &str) -> Result<bool, String> {
        if let Some(act) = act.strip_prefix("quick-") {
            let w = self.app.get_webview_window(QUICK).ok_or("window")?;
            return match act {
                "hide" => w.hide(),
                "show" => w.show().and_then(|()| w.set_focus()),
                "drag" => w.start_dragging(),
                _ => Ok(()),
            }.map(|()| false).map_err(|e| e.to_string());
        }
        if act == "main" { show(&self.app); }
        let w = self.app.get_webview_window(if act != "main" && from.starts_with(TALK) { from } else { MAIN }).ok_or("window")?;
        let big = w.is_maximized().unwrap_or(false);
        match act {
            "minimize" => w.minimize(),
            "maximize" if big => w.unmaximize(),
            "maximize" => w.maximize(),
            "close" => w.close(),
            "drag" => w.start_dragging(),
            _ => return Ok(big),
        }.map_err(|e| e.to_string())?;
        Ok(if act == "maximize" { !big } else { big })
    }
    fn kind(&self) -> Option<Kind> {
        system::kind()
    }
    fn install(&self, file: &std::path::Path, o: &Offer) -> Result<(), String> {
        system::install(file, o)?;
        let app = self.app.clone();
        std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(600)); // le temps de répondre à la page
            quit(&app);
        });
        Ok(())
    }
    fn downloads(&self) -> Result<std::path::PathBuf, String> {
        self.app.path().download_dir().map_err(|e| e.to_string())
    }
    fn reveal(&self, path: &std::path::Path) -> Result<(), String> {
        tauri_plugin_opener::reveal_item_in_dir(path).map_err(|e| e.to_string())
    }
    fn copy(&self, text: &str) -> Result<(), String> {
        arboard::Clipboard::new().and_then(|mut c| c.set_text(text)).map_err(|e| e.to_string())
    }
}

fn front(w: &WebviewWindow) {
    system::wake(w);
    let _ = w.unminimize();
    let _ = w.show();
    let _ = w.set_focus();
}

/// Ramène la fenêtre devant, même réduite ou fermée.
fn show(app: &AppHandle) {
    if let Some(w) = app.get_webview_window(MAIN) {
        front(&w);
        // Son bouton dans la barre des tâches est neuf : le point est à reposer
        if let Some(b) = app.try_state::<Arc<Bridge>>() { tray::count(app, b.live.peek().waiting()); }
    }
}

fn grant(app: &AppHandle, s: &Settings) -> Result<(), String> {
    let to = app.clone();
    system::grant(s.granted, &s.shortcut, s.lang != "en", move || quick::toggle(&to))
}

/// Un second lancement : ce qu'il demandait, dans l'application déjà ouverte.
fn again(app: &AppHandle, args: &[String]) {
    if let Some(t) = args.iter().find_map(|a| a.strip_prefix(TOKEN)) { system::token(t); }
    if args.iter().any(|a| a == NEW) { quick::toggle(app) } else { show(app) }
}

fn quit(app: &AppHandle) {
    let b = app.state::<Arc<Bridge>>();
    b.alerts.clear(&b); // un clic sur elles n'aurait plus d'effet
    app.exit(0);
}

/// Fermer la fenêtre : l'application reste près de l'horloge, ou s'arrête.
fn closing(app: &AppHandle) {
    let b = app.state::<Arc<Bridge>>();
    if !tray::there(app) { return quit(app); }
    if let Some(w) = app.get_webview_window(MAIN) { let _ = w.hide(); }
    if b.client.store.get().told { return; }
    let _ = b.client.store.change(|s| s.told = true);
    let fr = b.french();
    b.host.notify(&Note {
        tag: "tray".into(),
        title: if fr { "BlinkerCode reste ouvert" } else { "BlinkerCode is still running" }.into(),
        text: if fr { "Il attend près de l’horloge et te prévient quand une IA a besoin de toi. Pour l’arrêter : clic droit sur l’icône, puis Quitter." }
            else { "It waits next to the clock and tells you when an AI needs you. To stop it: right-click the icon, then Quit." }.into(),
        ..Default::default()
    });
}

/// Compte les demandes, et verrouille quand plus aucune fenêtre n'est à l'écran depuis un moment.
async fn watch(app: AppHandle, bridge: Arc<Bridge>) {
    let mut live = bridge.live.subscribe();
    let (mut was, mut seen) = (usize::MAX, Instant::now());
    loop {
        let n = live.borrow_and_update().waiting();
        if n != was {
            was = n;
            tray::count(&app, n);
        }
        let there = app.webview_windows().values().any(|w| w.is_visible().unwrap_or(false) && !w.is_minimized().unwrap_or(false));
        if there || bridge.locked() { seen = Instant::now(); } else if seen.elapsed() > AWAY { bridge.lock(); }
        let _ = tokio::time::timeout(Duration::from_secs(10), live.changed()).await;
        tokio::time::sleep(Duration::from_millis(300)).await;
    }
}

/// Fenêtre de l'interface, sans barre du système : la grande, ou une conversation détachée. `hidden` : prête, mais pas montrée.
fn window(app: &AppHandle, label: &str, page: &str, size: (f64, f64), least: (f64, f64), hidden: bool) -> Result<(), Box<dyn std::error::Error>> {
    let loaded = Arc::new(AtomicBool::new(false));
    let seen = loaded.clone();
    let builder: WebviewWindowBuilder<'_, Wry, AppHandle> = WebviewWindowBuilder::new(app, label, WebviewUrl::CustomProtocol(format!("{ORIGIN}/{page}").parse()?));
    let window = builder
        .title("BlinkerCode")
        .inner_size(size.0, size.1)
        .min_inner_size(least.0, least.1)
        .decorations(false) // boutons et déplacement : ui/window.js
        .shadow(true)
        .visible(false) // montrée une fois la page dessinée, sans éclair blanc
        .disable_drag_drop_handler() // les fichiers lâchés arrivent à la page
        // WebKit (essais sous Linux) demande aussi pour les cadres ; WebView2, seulement pour la fenêtre
        .on_navigation(|url| url.as_str().strip_prefix(ORIGIN).is_some_and(|r| r.starts_with('/')) || (cfg!(not(windows)) && url.scheme() == SITE_SCHEME))
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .on_page_load(move |w, p| if p.event() == PageLoadEvent::Finished {
            let first = !seen.swap(true, Ordering::Relaxed);
            let _ = w.set_decorations(false);
            if first && !hidden { let _ = w.show(); }
        })
        .build()?;
    // Page qui ne se charge pas : la fenêtre s'ouvre quand même, avec la barre du système pour pouvoir la fermer
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_secs(4)).await;
        if !loaded.load(Ordering::Relaxed) {
            let _ = window.set_decorations(true);
            if !hidden { let _ = window.show(); }
        }
    });
    Ok(())
}

/// Conversation dans sa propre fenêtre. Sa place est retenue : elle se rouvre sur l'écran où on l'avait mise.
fn talk(app: &AppHandle, label: &str, page: &str) -> Result<(), Box<dyn std::error::Error>> {
    window(app, label, &format!("talk.html{page}"), (760.0, 820.0), (420.0, 420.0), false)
}

fn setup(app: &mut tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    system::begin();
    let data = app.path().app_local_data_dir()?;
    std::fs::create_dir_all(&data)?;
    let client = Arc::new(Client::new(Arc::new(Store::open(&data)), system::identity(&data))?);
    let live = Arc::new(Live::default());
    let desk = Arc::new(Desk { app: app.handle().clone(), toasts: system::Toasts::new(&app.config().identifier), taken: Mutex::default(), silent: Mutex::default() });
    let bridge = Arc::new(Bridge::new(client.clone(), live.clone(), desk.clone(), ORIGIN, SITE, FRAMES));
    app.manage(bridge.clone());
    let chosen = client.store.get();
    if let Err(e) = quick::shortcut(app.handle(), &chosen.shortcut) { *desk.taken.lock().unwrap() = e; }
    if chosen.granted && system::wayland() { let (app, s) = (app.handle().clone(), chosen.clone()); std::thread::spawn(move || if let Err(e) = grant(&app, &s) { eprintln!("raccourci : {e}") }); }
    if chosen.autostart { let _ = system::autostart(true); } // le programme a pu changer de place
    // Sans icône, une fenêtre cachée serait introuvable
    let hidden = tray::set(app.handle(), &chosen).is_ok() && chosen.tray && std::env::args().any(|a| a == HIDDEN || a == NEW);
    tauri::async_runtime::spawn(async move { live.run(&client).await });
    tauri::async_runtime::spawn(alerts::run(bridge.clone()));
    tauri::async_runtime::spawn(watch(app.handle().clone(), bridge));

    window(app.handle(), MAIN, "", (1280.0, 820.0), (480.0, 480.0), hidden)?;
    // À l'ouverture de la session, la place des icônes arrive parfois après l'application. Toujours aucune : la fenêtre se montre
    let app = app.handle().clone();
    if std::env::args().any(|a| a == NEW) { quick::toggle(&app); }
    if hidden { std::thread::spawn(move || if !(0..20).any(|i| { if i > 0 { std::thread::sleep(Duration::from_secs(1)); } system::icons() }) { show(&app) }); }
    Ok(())
}

fn main() {
    // Lancé par ssh pour poser une question : aucune fenêtre
    if let Some(code) = blinkercode_core::tunnel::helper() { std::process::exit(code); }
    if let Some(code) = system::first() { std::process::exit(code); }
    system::relay();
    let done = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _| again(app, &args)))
        .plugin(tauri_plugin_global_shortcut::Builder::new().with_handler(|app, _, e| if e.state() == ShortcutState::Pressed { quick::toggle(app) }).build())
        .plugin(tauri_plugin_window_state::Builder::new().with_denylist(&[QUICK]).with_state_flags(
            tauri_plugin_window_state::StateFlags::SIZE | tauri_plugin_window_state::StateFlags::POSITION | tauri_plugin_window_state::StateFlags::MAXIMIZED).build())
        .on_window_event(|w, e| match e {
            WindowEvent::CloseRequested { api, .. } if !w.label().starts_with(TALK) => {
                api.prevent_close();
                if w.label() == MAIN { closing(w.app_handle()); } else { let _ = w.hide(); }
            }
            WindowEvent::Destroyed if w.label().starts_with(TALK) => if let Some(b) = w.try_state::<Arc<Bridge>>() { b.closed(w.label()); },
            WindowEvent::Focused(true) if w.label() != QUICK => {
                let (b, label) = (w.state::<Arc<Bridge>>().inner().clone(), w.label().to_owned());
                tauri::async_runtime::spawn(async move { b.alerts.seen(&b, &label) });
            }
            _ => {}
        })
        .register_asynchronous_uri_scheme_protocol(SCHEME, |ctx, mut request, responder| {
            let from = ctx.webview_label();
            if ![MAIN, QUICK].contains(&from) && !from.starts_with(TALK) {
                responder.respond(tauri::http::Response::builder().status(403).body(Vec::new()).expect("réponse"));
                return;
            }
            let Some(bridge) = ctx.app_handle().try_state::<Arc<Bridge>>().map(|b| b.inner().clone()) else { return };
            request.extensions_mut().insert(Caller(from.to_owned()));
            tauri::async_runtime::spawn(async move { responder.respond(bridge.handle(request).await) });
        })
        .register_asynchronous_uri_scheme_protocol(SITE_SCHEME, |ctx, request, responder| {
            let Some(bridge) = ctx.app_handle().try_state::<Arc<Bridge>>().map(|b| b.inner().clone()) else { return };
            tauri::async_runtime::spawn(async move { responder.respond(bridge.site(request).await) });
        })
        .setup(setup)
        .build(tauri::generate_context!());
    match done {
        // Seuls « Quitter » et la fermeture sans icône arrêtent l'application
        Ok(app) => app.run(|_, e| if let RunEvent::ExitRequested { code: None, api, .. } = e { api.prevent_exit() }),
        Err(e) => {
            system::fatal(&e.to_string());
            std::process::exit(1);
        }
    }
}
