//! Ce qui dépend du système. Sous Linux, l'application sert seulement aux essais : de quoi suivre ce qui serait demandé à Windows.
use std::path::Path;
use std::sync::Arc;

use blinkercode_core::identity::Identity;

/// Windows Hello : prêt, absent de ce PC (ni code, ni empreinte, ni visage), ou sans réponse claire.
#[cfg_attr(not(windows), allow(dead_code))]
#[derive(Clone, Copy)]
pub enum Hello { Ready, Absent, Unknown }

impl Hello {
    pub fn name(self) -> &'static str {
        match self { Hello::Ready => "ready", Hello::Absent => "absent", Hello::Unknown => "unknown" }
    }
}

#[cfg(windows)]
pub use win::*;

#[cfg(windows)]
mod win {
    use std::collections::HashMap;
    use std::sync::Mutex;

    use blinkercode_core::alerts::Note;
    use windows::Data::Xml::Dom::XmlDocument;
    use windows::Foundation::{IPropertyValue, TypedEventHandler};
    use windows::Security::Credentials::UI::{UserConsentVerificationResult, UserConsentVerifier, UserConsentVerifierAvailability};
    use windows::UI::Notifications::{NotificationSetting, ToastActivatedEventArgs, ToastNotification, ToastNotificationManager};
    use windows::Win32::Foundation::{ERROR_FILE_NOT_FOUND, HWND, POINT};
    use windows::Win32::Graphics::Gdi::*;
    use windows::Win32::System::Registry::{HKEY_CURRENT_USER, REG_SZ, RegDeleteKeyValueW, RegSetKeyValueW};
    use windows::Win32::System::WinRT::IUserConsentVerifierInterop;
    use windows::Win32::UI::WindowsAndMessaging::{GetCursorPos, MB_ICONERROR, MessageBoxW};
    use windows::core::{HSTRING, IInspectable, Interface, PCWSTR, factory, w};
    use windows_future::IAsyncOperation;

    use super::*;

    pub fn identity(data: &Path) -> Arc<dyn Identity> {
        Arc::new(blinkercode_core::identity::WindowsIdentity::new(data.join("shared.key")))
    }

    pub fn version() -> String {
        let v = windows_version::OsVersion::current();
        format!("Windows {} ({})", if v.build >= 22000 { 11 } else { 10 }, v.build)
    }

    /// L'application n'a pas pu s'ouvrir : sans ce message, on ne verrait rien du tout.
    pub fn fatal(why: &str) {
        // SAFETY : les deux textes vivent pendant tout l'appel.
        unsafe { MessageBoxW(None, &HSTRING::from(why), w!("BlinkerCode"), MB_ICONERROR); }
    }

    /// Notifications. L'identifiant est celui du raccourci créé par l'installeur.
    pub struct Toasts {
        id: HSTRING,
        /// Gardées tant qu'elles sont affichées : un clic dans le centre de notifications arrive parfois bien plus tard.
        kept: Mutex<HashMap<String, ToastNotification>>,
    }

    const GROUP: &HSTRING = windows::core::h!("blinkercode");

    impl Toasts {
        pub fn new(id: &str) -> Self {
            let t = Self { id: id.into(), kept: Mutex::default() };
            t.clear(); // celles d'avant n'ont plus personne pour répondre à un clic
            t
        }

        /// `click` reçoit ce qui a été choisi et le texte écrit.
        pub fn show(&self, n: &Note, click: impl Fn(String, String) + Send + 'static) -> Result<(), String> {
            let run = || -> windows::core::Result<()> {
                let doc = XmlDocument::new()?;
                doc.LoadXml(&HSTRING::from(n.xml()))?;
                let t = ToastNotification::CreateToastNotification(&doc)?;
                t.SetTag(&HSTRING::from(&n.tag))?;
                t.SetGroup(GROUP)?;
                t.Activated(&TypedEventHandler::new(move |_, args: windows::core::Ref<'_, IInspectable>| {
                    let Ok(a) = args.ok().and_then(|a| a.cast::<ToastActivatedEventArgs>()) else { click("open".into(), String::new()); return Ok(()) };
                    let text = a.UserInput().and_then(|i| i.Lookup(windows::core::h!("text"))).and_then(|v| v.cast::<IPropertyValue>()).and_then(|v| v.GetString());
                    click(a.Arguments().map(|s| s.to_string()).unwrap_or_default(), text.map(|s| s.to_string()).unwrap_or_default());
                    Ok(())
                }))?;
                ToastNotificationManager::CreateToastNotifierWithId(&self.id)?.Show(&t)?;
                self.kept.lock().unwrap().insert(n.tag.clone(), t);
                Ok(())
            };
            run().map_err(|e| e.message())
        }

        pub fn dismiss(&self, tag: &str) {
            self.kept.lock().unwrap().remove(tag);
            let _ = ToastNotificationManager::History().and_then(|h| h.RemoveGroupedTagWithId(&HSTRING::from(tag), GROUP, &self.id));
        }

        pub fn clear(&self) {
            self.kept.lock().unwrap().clear();
            let _ = ToastNotificationManager::History().and_then(|h| h.ClearWithId(&self.id));
        }

        /// Coupées dans les paramètres de Windows, pour cette application ou pour toutes.
        pub fn blocked(&self) -> bool {
            ToastNotificationManager::CreateToastNotifierWithId(&self.id).and_then(|n| n.Setting()).is_ok_and(|s| s != NotificationSetting::Enabled)
        }
    }

    pub fn hello() -> Hello {
        match UserConsentVerifier::CheckAvailabilityAsync().and_then(|o| o.get()) {
            Ok(UserConsentVerifierAvailability::Available) => Hello::Ready,
            Ok(UserConsentVerifierAvailability::DeviceNotPresent | UserConsentVerifierAvailability::NotConfiguredForUser | UserConsentVerifierAvailability::DisabledByPolicy) => Hello::Absent,
            _ => Hello::Unknown,
        }
    }

    /// `window` : fenêtre au-dessus de laquelle Windows pose sa question. Bloque jusqu'à la réponse.
    pub fn verify(window: isize, text: &str) -> Result<bool, String> {
        let run = || -> windows::core::Result<bool> {
            let f = factory::<UserConsentVerifier, IUserConsentVerifierInterop>()?;
            // SAFETY : la fenêtre appartient à l'application, qui attend la réponse.
            let op: IAsyncOperation<UserConsentVerificationResult> = unsafe { f.RequestVerificationForWindowAsync(HWND(window as _), &HSTRING::from(text))? };
            Ok(op.get()? == UserConsentVerificationResult::Verified)
        };
        run().map_err(|e| format!("Windows Hello ({})", e.message()))
    }

    const RUN: PCWSTR = w!(r"Software\Microsoft\Windows\CurrentVersion\Run");
    const NAME: PCWSTR = w!("BlinkerCode");

    /// Démarrage avec la session, pour cette personne seulement.
    pub fn autostart(on: bool) -> Result<(), String> {
        // SAFETY : les textes vivent pendant tout l'appel, la taille est celle du texte et de son zéro final.
        let r = unsafe {
            if on {
                let exe = std::env::current_exe().map_err(|e| e.to_string())?;
                let line: Vec<u16> = format!("\"{}\" {}", exe.display(), crate::HIDDEN).encode_utf16().chain([0]).collect();
                RegSetKeyValueW(HKEY_CURRENT_USER, RUN, NAME, REG_SZ.0, Some(line.as_ptr().cast()), (line.len() * 2) as u32)
            } else {
                RegDeleteKeyValueW(HKEY_CURRENT_USER, RUN, NAME)
            }
        };
        if r == ERROR_FILE_NOT_FOUND { return Ok(()); }
        r.ok().map_err(|e| e.message())
    }

    /// Écran où se trouve la souris, en PNG.
    pub fn shot() -> Result<Vec<u8>, String> {
        // SAFETY : chaque objet GDI est rendu, et le tampon a la taille annoncée (4 octets par point, lignes de haut en bas).
        let (rgba, w, h) = unsafe {
            let mut at = POINT::default();
            let _ = GetCursorPos(&mut at);
            let mut info = MONITORINFO { cbSize: size_of::<MONITORINFO>() as u32, ..Default::default() };
            if !GetMonitorInfoW(MonitorFromPoint(at, MONITOR_DEFAULTTOPRIMARY), &mut info).as_bool() { return Err("GetMonitorInfo".into()); }
            let r = info.rcMonitor;
            let (w, h) = (r.right - r.left, r.bottom - r.top);
            let screen = GetDC(None);
            let dc = CreateCompatibleDC(Some(screen));
            let bmp = CreateCompatibleBitmap(screen, w, h);
            let old = SelectObject(dc, bmp.into());
            let copied = BitBlt(dc, 0, 0, w, h, Some(screen), r.left, r.top, SRCCOPY | CAPTUREBLT);
            SelectObject(dc, old);
            let mut head = BITMAPINFO { bmiHeader: BITMAPINFOHEADER { biSize: size_of::<BITMAPINFOHEADER>() as u32, biWidth: w, biHeight: -h, biPlanes: 1, biBitCount: 32, biCompression: BI_RGB.0, ..Default::default() }, ..Default::default() };
            let mut px = vec![0u8; w as usize * h as usize * 4];
            let lines = GetDIBits(dc, bmp, 0, h as u32, Some(px.as_mut_ptr().cast()), &mut head, DIB_RGB_COLORS);
            let _ = DeleteObject(bmp.into());
            let _ = DeleteDC(dc);
            ReleaseDC(None, screen);
            copied.map_err(|e| e.message())?;
            if lines != h { return Err("GetDIBits".into()); }
            (px, w as u32, h as u32)
        };
        let rgb: Vec<u8> = rgba.as_chunks::<4>().0.iter().flat_map(|p| [p[2], p[1], p[0]]).collect();
        let mut out = Vec::new();
        let mut e = png::Encoder::new(&mut out, w, h);
        e.set_color(png::ColorType::Rgb);
        e.set_depth(png::BitDepth::Eight);
        e.set_compression(png::Compression::Fast);
        e.write_header().and_then(|mut w| w.write_image_data(&rgb)).map_err(|e| e.to_string())?;
        Ok(out)
    }
}

#[cfg(not(windows))]
pub use other::*;

#[cfg(not(windows))]
mod other {
    use blinkercode_core::alerts::Note;

    use super::*;

    pub fn identity(data: &Path) -> Arc<dyn Identity> {
        Arc::new(blinkercode_core::identity::FileIdentity::new(data.to_owned()))
    }

    pub fn version() -> String {
        "Linux".into()
    }

    pub fn fatal(why: &str) {
        eprintln!("BlinkerCode : {why}");
    }

    pub struct Toasts;

    impl Toasts {
        pub fn new(_id: &str) -> Self {
            Self.clear();
            Self
        }
        pub fn show(&self, n: &Note, _click: impl Fn(String, String) + Send + 'static) -> Result<(), String> {
            eprintln!("notification {}", n.xml().replace('\n', " "));
            Ok(())
        }
        pub fn dismiss(&self, tag: &str) {
            eprintln!("notification retirée {tag}");
        }
        pub fn clear(&self) {}
        pub fn blocked(&self) -> bool {
            false
        }
    }

    pub fn hello() -> Hello {
        Hello::Ready
    }

    pub fn verify(_window: isize, text: &str) -> Result<bool, String> {
        eprintln!("vérification demandée : {text}");
        Ok(true)
    }

    pub fn autostart(on: bool) -> Result<(), String> {
        eprintln!("démarrage avec la session : {on}");
        Ok(())
    }

    pub fn shot() -> Result<Vec<u8>, String> {
        std::process::Command::new("import").args(["-window", "root", "png:-"]).output().map(|o| o.stdout).map_err(|e| e.to_string())
    }
}
