//! Mise à jour sous Linux. L'application appartient à l'administrateur : `pkexec` demande le mot de passe, puis relance ce même programme avec
//! `--install`. C'est lui, une fois administrateur, qui copie le fichier hors de portée, contrôle sa signature, puis le donne au gestionnaire de paquets.
use std::io::Write;
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::sync::OnceLock;
use std::time::Duration;

use blinkercode_core::update::{self, Kind, Offer};

const INSTALL: &str = "--install";
/// Rouverte par la version d'avant : attend qu'elle soit fermée.
const AFTER: &str = "--after=";

/// Le programme installé. Demandé avant toute mise à jour : ensuite, le fichier en cours n'est plus celui-là.
fn own() -> Option<&'static PathBuf> {
    static OWN: OnceLock<Option<PathBuf>> = OnceLock::new();
    OWN.get_or_init(|| std::env::current_exe().ok()).as_ref()
}

/// Le paquet dont vient ce programme. Rien s'il a été copié ou compilé à la main.
pub fn kind() -> Option<Kind> {
    static KIND: OnceLock<Option<Kind>> = OnceLock::new();
    *KIND.get_or_init(|| {
        let exe = own()?;
        let owns = |tool: &str, flag: &str| Command::new(tool).arg(flag).arg(exe).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).status().is_ok_and(|s| s.success());
        if owns("/usr/bin/dpkg-query", "-S") { Some(Kind::Deb) } else if owns("/usr/bin/rpm", "-qf") { Some(Kind::Rpm) } else { None }
    })
}

/// La fin de ce qu'un programme a dit, pour le montrer.
fn said(o: &Output) -> String {
    let text = String::from_utf8_lossy(if o.stderr.trim_ascii().is_empty() { &o.stdout } else { &o.stderr }).trim().to_owned();
    let last: Vec<&str> = text.lines().rev().take(3).collect();
    last.into_iter().rev().collect::<Vec<_>>().join(" ").chars().take(400).collect()
}

/// Installe, puis prépare la réouverture. Attend la réponse de la personne et la fin de l'installation.
pub fn install(file: &Path, o: &Offer) -> Result<(), String> {
    let exe = own().ok_or("exe")?;
    let done = Command::new("pkexec").arg(exe).arg(INSTALL).arg(file).arg(&o.version).arg(&o.signature).stdin(Stdio::null()).output().map_err(|e| format!("pkexec : {e}"))?;
    if let Some(dir) = file.parent() { let _ = std::fs::remove_dir_all(dir); }
    match done.status.code() {
        Some(0) => {}
        Some(126) => return Err("refused".into()),
        _ => return Err(said(&done)),
    }
    Command::new(exe).arg(format!("{AFTER}{}", std::process::id())).spawn().map(|_| ()).map_err(|e| e.to_string())
}

/// À appeler en premier. Vrai travail de l'administrateur, sans fenêtre : le code de sortie. Sinon, attend au besoin la version d'avant.
pub fn first() -> Option<i32> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|a| a == INSTALL) {
        return Some(match args.get(1..) {
            Some([file, version, signature]) => match admin(Path::new(file), version, signature) { Ok(()) => 0, Err(e) => { eprintln!("{e}"); 1 } },
            _ => 2,
        });
    }
    if let Some(pid) = args.iter().find_map(|a| a.strip_prefix(AFTER)?.parse::<u32>().ok()) {
        for _ in 0..150 {
            if !Path::new(&format!("/proc/{pid}")).exists() { break; }
            std::thread::sleep(Duration::from_millis(100));
        }
    }
    None
}

fn admin(file: &Path, version: &str, signature: &str) -> Result<(), String> {
    let text = |e: std::io::Error| e.to_string();
    if std::fs::metadata("/proc/self").map_err(text)?.uid() != 0 { return Err("administrateur".into()); }
    let kind = kind().ok_or("paquet")?;
    let data = update::read(kind, file, version, signature, update::KEY, env!("CARGO_PKG_VERSION")).ok_or("signature")?;
    // /run n'est modifiable que par l'administrateur : le fichier contrôlé est bien celui qui s'installe
    let dir = PathBuf::from(format!("/run/blinkercode-{}", std::process::id()));
    std::fs::DirBuilder::new().mode(0o755).create(&dir).map_err(text)?;
    let run = || {
        let path = dir.join(kind.name(version));
        std::fs::File::create_new(&path).and_then(|mut f| f.write_all(&data)).map_err(text)?;
        let there = |p: &str| Path::new(p).exists();
        let mut c = match kind {
            Kind::Deb => { let mut c = Command::new("/usr/bin/apt-get"); c.args(["-y", "-q", "-o", "DPkg::Lock::Timeout=120", "-o", "Dpkg::Use-Pty=0", "install"]); c }
            _ if there("/usr/bin/dnf") => { let mut c = Command::new("/usr/bin/dnf"); c.args(["-y", "-q", "--setopt=localpkg_gpgcheck=0", "install"]); c }
            _ if there("/usr/bin/zypper") => { let mut c = Command::new("/usr/bin/zypper"); c.args(["--non-interactive", "--no-gpg-checks", "install"]); c }
            _ => { let mut c = Command::new("/usr/bin/rpm"); c.arg("-U"); c }
        };
        let o = c.arg(&path).env("DEBIAN_FRONTEND", "noninteractive").env("NEEDRESTART_SUSPEND", "1").env("LC_ALL", "C.UTF-8").stdin(Stdio::null()).output().map_err(text)?;
        if o.status.success() { Ok(()) } else { Err(said(&o)) }
    };
    let r = run();
    let _ = std::fs::remove_dir_all(&dir);
    r
}
