//! L'interface dans un navigateur, avec le vrai noyau : essais sous Linux et captures d'écran. Jamais livré.
//!   cargo run --example dev -- <données> <interface assemblée> <port> <port des aperçus de sites>
use std::path::PathBuf;
use std::sync::Arc;

use blinkercode_core::{alerts::{self, Note}, bridge::{Bridge, Caller, Host}, client::Client, identity::FileIdentity, live::Live, store::{Settings, Store}, update::{Kind, Offer}};
use serde_json::{Value, json};

struct Dev { dist: PathBuf, log: PathBuf }

impl Dev {
    fn has(&self, name: &str) -> bool { self.log.with_file_name(name).exists() }
    fn note(&self, what: &str) -> Result<(), String> {
        use std::io::Write;
        std::fs::OpenOptions::new().create(true).append(true).open(&self.log).and_then(|mut f| writeln!(f, "{what}")).map_err(|e| e.to_string())
    }
}

impl Host for Dev {
    fn asset(&self, path: &str) -> Option<(Vec<u8>, &'static str)> {
        if path.split('/').any(|p| p == "..") { return None; }
        Some((std::fs::read(self.dist.join(path)).ok()?, blinkercode_core::bridge::kind(path)))
    }
    fn browse(&self, url: &str) -> Result<(), String> { self.note(&format!("browse {url}")) }
    fn notify(&self, n: &Note) { let _ = self.note(&format!("notify {}", json!({ "tag": n.tag, "title": n.title, "text": n.text, "name": n.name, "buttons": n.buttons, "reply": n.reply.is_some() }))); }
    fn dismiss(&self, tag: &str) { let _ = self.note(&format!("dismiss {tag}")); }
    // Des fichiers posés par l'essai tiennent lieu de système
    fn focused(&self) -> Option<String> { std::fs::read_to_string(self.log.with_file_name("devant")).ok().map(|s| if s.trim().is_empty() { "main".into() } else { s.trim().into() }) }
    fn detach(&self, label: &str, page: &str) -> Result<(), String> { self.note(&format!("detach {label} {page}")) }
    fn raise(&self, label: &str) { let _ = self.note(&format!("raise {label}")); }
    fn close(&self, label: &str) { let _ = self.note(&format!("close {label}")); }
    fn title(&self, label: &str, text: &str) { let _ = self.note(&format!("title {label} {text}")); }
    fn apply(&self, _before: &Settings, s: &Settings) -> Result<(), String> { if s.shortcut == "Ctrl+Alt+X" { Err("pris".into()) } else { self.note(&format!("apply {} {} {}", s.tray, s.autostart, s.shortcut)) } }
    fn status(&self) -> Value { json!({ "hello": if self.has("sans-hello") { "absent" } else { "ready" }, "blocked": false, "icons": !self.has("sans-icones"), "shortcut": "", "keys": std::fs::read_to_string(self.log.with_file_name("raccourci")).ok().and_then(|t| serde_json::from_str::<Value>(&t).ok()) }) }
    fn verify(&self) -> Result<bool, String> { self.note("verify")?; Ok(!self.has("refuse")) }
    fn shot(&self) -> Result<Vec<u8>, String> { self.note("shot")?; std::fs::read(self.log.with_file_name("ecran.png")).map_err(|e| e.to_string()) }
    fn machine(&self) -> (String, String) { ("PC-Essai".into(), if self.has("linux") { "Linux (Ubuntu 26.04)" } else { "Windows 11" }.into()) }
    fn window(&self, from: &str, act: &str) -> Result<bool, String> { if act != "state" { self.note(&if from == "main" { format!("window {act}") } else { format!("window {from} {act}") })?; } Ok(false) }
    fn copy(&self, text: &str) -> Result<(), String> { self.note(&format!("copy {text}")) }
    fn kind(&self) -> Option<Kind> { Some(match std::fs::read_to_string(self.log.with_file_name("paquet")) { Ok(k) if k == "deb" => Kind::Deb, Ok(k) if k == "rpm" => Kind::Rpm, Ok(_) => return None, Err(_) => Kind::Exe }) }
    fn install(&self, exe: &std::path::Path, _o: &Offer) -> Result<(), String> {
        if let Ok(why) = std::fs::read_to_string(self.log.with_file_name("install-refus")) { return Err(why); }
        let said = std::fs::read_to_string(exe).map_err(|e| e.to_string());
        if let Some(dir) = exe.parent() { let _ = std::fs::remove_dir_all(dir); }
        self.note(&format!("install {} {}", exe.file_name().unwrap().to_string_lossy(), said?.trim()))
    }
    fn update_key(&self) -> String { std::fs::read_to_string(self.log.with_file_name("cle-maj")).unwrap_or_else(|_| blinkercode_core::update::KEY.into()) }
    fn downloads(&self) -> Result<PathBuf, String> { Ok(self.log.with_file_name("Telechargements")) }
    fn reveal(&self, path: &std::path::Path) -> Result<(), String> { self.note(&format!("reveal {}", path.file_name().unwrap().to_string_lossy())) }
}

fn main() {
    if let Some(code) = blinkercode_core::tunnel::helper() { std::process::exit(code); }
    let a: Vec<String> = std::env::args().collect();
    let (data, dist, port, sites) = (PathBuf::from(&a[1]), PathBuf::from(&a[2]), a[3].clone(), a[4].clone());
    let rt = tokio::runtime::Runtime::new().unwrap();
    let client = Arc::new(Client::new(Arc::new(Store::open(&data)), Arc::new(FileIdentity::new(data.clone()))).unwrap());
    let live = Arc::new(Live::default());
    let origin = format!("http://127.0.0.1:{port}");
    let bridge = Arc::new(Bridge::new(client.clone(), live.clone(), Arc::new(Dev { dist, log: data.join("host.log") }), &origin,
        &format!("http://{{}}.localhost:{sites}"), &format!("http://*.localhost:{sites}")));
    rt.spawn(async move { live.run(&client).await });
    rt.spawn(alerts::run(bridge.clone()));
    println!("{origin}");
    let other = (bridge.clone(), rt.handle().clone());
    std::thread::spawn(move || serve(&sites, &other.1, other.0, true));
    serve(&port, rt.handle(), bridge, false);
}

fn serve(port: &str, rt: &tokio::runtime::Handle, bridge: Arc<Bridge>, site: bool) {
    let server = tiny_http::Server::http(format!("127.0.0.1:{port}")).unwrap();
    for mut q in server.incoming_requests() {
        let (bridge, h) = (bridge.clone(), rt.clone());
        std::thread::spawn(move || {
            let mut r = http::Request::builder().method(q.method().as_str()).uri(q.url());
            for x in q.headers() { r = r.header(x.field.as_str().as_str(), x.value.as_str()); }
            let mut body = Vec::new();
            let _ = q.as_reader().read_to_end(&mut body);
            // Ce que ferait Windows : clic sur une notification, fenêtre cachée trop longtemps
            if !site && q.url().starts_with("/essai/") {
                let v: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
                let s = |k: &str| v[k].as_str().unwrap_or_default();
                if q.url() == "/essai/fermee" { bridge.closed(s("label")); let _ = q.respond(tiny_http::Response::from_string("{}")); return; }
                let shown = if q.url() == "/essai/clic" { h.block_on(bridge.alerts.act(&bridge, s("tag"), s("arg"), s("text"))) } else { bridge.lock(); bridge.locked() };
                let _ = q.respond(tiny_http::Response::from_string(json!({ "shown": shown, "waiting": bridge.live.peek().waiting() }).to_string()));
                return;
            }
            // Fenêtre d'où vient la demande : dite ici par l'essai, par l'application sous Windows
            let from = q.headers().iter().find(|h| h.field.equiv("X-Essai-Fenetre")).map(|h| h.value.to_string());
            let mut r = r.body(body).unwrap();
            if let Some(l) = from { r.extensions_mut().insert(Caller(l)); }
            let out = h.block_on(async { if site { bridge.site(r).await } else { bridge.handle(r).await } });
            let mut back = tiny_http::Response::from_data(out.body().clone()).with_status_code(out.status().as_u16());
            for (k, v) in out.headers() { back.add_header(tiny_http::Header::from_bytes(k.as_str(), v.as_bytes()).unwrap()); }
            let _ = q.respond(back);
        });
    }
}
