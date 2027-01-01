//! Icône près de l'horloge : un point quand une demande attend, et un menu court.
use std::sync::Arc;

use blinkercode_core::{bridge::Bridge, store::Settings};
use tauri::image::Image;
use tauri::menu::{MenuBuilder, MenuItemBuilder};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, Wry};

use crate::{MAIN, quick, quit, show, system};

const ID: &str = "tray";
const ICON: Image<'static> = tauri::include_image!("icons/32x32.png");

/// Icône de l'application avec un point orange en haut à droite.
fn dotted() -> Image<'static> {
    let (w, h) = (ICON.width() as i32, ICON.height() as i32);
    let mut px = ICON.rgba().to_vec();
    let (cx, cy, r) = (w as f32 - 8.0, 7.5, 6.5);
    for y in 0..h {
        for x in 0..w {
            let d = ((x as f32 + 0.5 - cx).powi(2) + (y as f32 + 0.5 - cy).powi(2)).sqrt();
            let p = &mut px[((y * w + x) * 4) as usize..][..4];
            if d < r + 1.5 { p.copy_from_slice(&[0, 0, 0, 0]); } // liseré : le point se détache
            if d < r { p.copy_from_slice(&[0xFF, 0x6A, 0x3D, (255.0 * (r - d).min(1.0)) as u8]); }
        }
    }
    Image::new_owned(px, w as u32, h as u32)
}

/// Point seul, posé sur le bouton de la barre des tâches.
fn dot() -> Image<'static> {
    let px = (0..16 * 16).flat_map(|i| {
        let d = (((i % 16) as f32 - 7.5).powi(2) + ((i / 16) as f32 - 7.5).powi(2)).sqrt();
        [0xFF, 0x6A, 0x3D, (255.0 * (7.5 - d).clamp(0.0, 1.0)) as u8]
    }).collect();
    Image::new_owned(px, 16, 16)
}

fn menu(app: &AppHandle, s: &Settings) -> tauri::Result<tauri::menu::Menu<Wry>> {
    let fr = s.lang != "en";
    let item = |id: &str, f: &str, e: &str| MenuItemBuilder::with_id(id, if fr { f } else { e }).build(app);
    let new = if s.shortcut.is_empty() { String::new() } else if cfg!(windows) { format!("\t{}", s.shortcut) } else { format!(" ({})", s.shortcut) };
    let mut m = MenuBuilder::new(app).item(&item("open", "Ouvrir BlinkerCode", "Open BlinkerCode")?)
        .item(&item("quick", &format!("Nouvelle demande{new}"), &format!("New request{new}"))?);
    if s.lock { m = m.item(&item("lock", "Verrouiller", "Lock")?); }
    m.separator().item(&item("quit", "Quitter", "Quit")?).build()
}

/// Pose, met à jour ou retire l'icône selon les réglages.
pub fn set(app: &AppHandle, s: &Settings) -> tauri::Result<()> {
    if !s.tray {
        app.remove_tray_by_id(ID);
        return Ok(());
    }
    if let Some(t) = app.tray_by_id(ID) { return t.set_menu(Some(menu(app, s)?)); }
    TrayIconBuilder::with_id(ID).icon(ICON).tooltip("BlinkerCode").menu(&menu(app, s)?).show_menu_on_left_click(false)
        .on_menu_event(|app, e| match e.id().as_ref() {
            "open" => show(app),
            "quick" => quick::toggle(app),
            "lock" => app.state::<Arc<Bridge>>().lock(),
            "quit" => quit(app),
            _ => {}
        })
        .on_tray_icon_event(|t, e| if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e { show(t.app_handle()) })
        .build(app)?;
    count(app, app.state::<Arc<Bridge>>().live.peek().waiting());
    Ok(())
}

/// L'icône est-elle vraiment à l'écran ? Sans elle, une fenêtre cachée serait introuvable.
pub fn there(app: &AppHandle) -> bool {
    app.tray_by_id(ID).is_some() && system::icons()
}

/// Nombre de demandes qui attendent une réponse.
pub fn count(app: &AppHandle, n: usize) {
    if let Some(t) = app.tray_by_id(ID) {
        let fr = app.state::<Arc<Bridge>>().french();
        let _ = t.set_icon(Some(if n > 0 { dotted() } else { ICON }));
        let _ = t.set_tooltip(Some(match (n, fr) {
            (0, _) => "BlinkerCode".into(),
            (1, true) => "BlinkerCode · 1 demande t’attend".into(),
            (n, true) => format!("BlinkerCode · {n} demandes t’attendent"),
            (n, false) => format!("BlinkerCode · {n} waiting for you"),
        }));
    }
    #[cfg(windows)]
    if let Some(w) = app.get_webview_window(MAIN) { let _ = w.set_overlay_icon((n > 0).then(dot)); }
    #[cfg(not(windows))]
    { let _ = (dot, MAIN); system::count(n); }
}
