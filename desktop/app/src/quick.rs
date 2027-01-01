//! Petite fenêtre ouverte par le raccourci clavier : une demande, sans quitter ce qu'on fait.
use std::str::FromStr;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use blinkercode_core::bridge::Bridge;
use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{AppHandle, LogicalSize, Manager, PhysicalPosition, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut};

use crate::{ORIGIN, QUICK, show, system};

const SIZE: LogicalSize<f64> = LogicalSize::new(700.0, 500.0);

/// Enregistre le raccourci auprès du système ; vide : aucun. Une erreur : un autre programme s'en sert.
pub fn shortcut(app: &AppHandle, keys: &str) -> Result<(), String> {
    let g = app.global_shortcut();
    let _ = g.unregister_all();
    // Sous Wayland, c'est le bureau qui donne les touches (portal.rs)
    if keys.is_empty() || system::wayland() { return Ok(()); }
    g.register(Shortcut::from_str(keys).map_err(|e| e.to_string())?).map_err(|e| e.to_string())
}

/// Au centre de l'écran où se trouve la souris, un peu au-dessus du milieu.
fn place(w: &WebviewWindow) {
    let at = w.cursor_position().unwrap_or_default();
    let Some(m) = w.monitor_from_point(at.x, at.y).ok().flatten().or_else(|| w.primary_monitor().ok().flatten()) else { return };
    let (size, area) = (SIZE.to_physical::<f64>(m.scale_factor()), m.work_area());
    let (w_, h_) = (f64::from(area.size.width), f64::from(area.size.height));
    let _ = w.set_position(PhysicalPosition::new(f64::from(area.position.x) + (w_ - size.width) / 2.0, f64::from(area.position.y) + ((h_ - size.height) * 0.35).max(0.0)));
}

fn front(w: &WebviewWindow) {
    system::wake(w);
    place(w);
    let _ = w.show();
    let _ = w.set_focus();
    // Fenêtre tout juste créée : le système peut ignorer la première demande, et on doit pouvoir écrire aussitôt
    let w = w.clone();
    std::thread::spawn(move || for wait in [80, 200, 400] {
        std::thread::sleep(Duration::from_millis(wait));
        if !w.is_visible().unwrap_or(false) || w.is_focused().unwrap_or(false) { break; }
        let _ = w.set_focus();
    });
}

pub fn toggle(app: &AppHandle) {
    let bridge = app.state::<Arc<Bridge>>();
    let s = bridge.client.store.get();
    // Rien à demander tant qu'aucun serveur n'est associé
    if s.device.is_empty() || !s.code.is_empty() { return show(app); }
    match app.get_webview_window(QUICK) {
        Some(w) if w.is_visible().unwrap_or(false) && w.is_focused().unwrap_or(false) => { let _ = w.hide(); }
        Some(w) => front(&w),
        // Créer une fenêtre depuis l'événement lui-même bloquerait WebView2
        None => { let app = app.clone(); std::thread::spawn(move || if let Err(e) = open(&app) { eprintln!("petite fenêtre : {e}") }); }
    }
}

fn open(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let shown = AtomicBool::new(false);
    WebviewWindowBuilder::new(app, QUICK, WebviewUrl::CustomProtocol(format!("{ORIGIN}/quick.html").parse()?))
        .title(if app.state::<Arc<Bridge>>().french() { "BlinkerCode, nouvelle demande" } else { "BlinkerCode, new request" })
        .inner_size(SIZE.width, SIZE.height)
        .resizable(false)
        .decorations(false)
        .shadow(true)
        .always_on_top(true)
        .skip_taskbar(true)
        .visible(false)
        .disable_drag_drop_handler()
        .on_navigation(|url| url.as_str().strip_prefix(ORIGIN).is_some_and(|r| r.starts_with('/')))
        .on_new_window(|_, _| NewWindowResponse::Deny)
        // La page se recharge aussi d'elle-même (thème, langue) : elle ne doit pas ramener la fenêtre
        .on_page_load(move |w, p| if p.event() == PageLoadEvent::Finished && !shown.swap(true, Ordering::Relaxed) { front(&w); })
        .build()?;
    Ok(())
}
