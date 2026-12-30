//! Fichier reçu d'une conversation, enregistré dans le dossier Téléchargements. Le nom vient du serveur : il ne choisit ni dossier,
//! ni nom réservé de Windows, et ne remplace jamais un fichier existant.
use std::fs::{File, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};

const RESERVED: &[&str] = &["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"];

/// Nom sans dossier ni caractère refusé par Windows, extension conservée.
pub fn clean(name: &str) -> String {
    let bad = |c: char| c.is_control() || "<>:\"/\\|?*".contains(c)
        || matches!(c, '\u{200b}'..='\u{200f}' | '\u{202a}'..='\u{202e}' | '\u{2060}'..='\u{2069}' | '\u{feff}'); // sens d'écriture : « fdp.exe » lu « exe.pdf »
    let s: String = name.chars().map(|c| if bad(c) { '_' } else { c }).collect();
    let s = s.trim().trim_end_matches(['.', ' ']).trim_start_matches('.');
    let (stem, ext) = match s.rsplit_once('.') {
        Some((a, b)) if !a.is_empty() && b.chars().count() <= 12 => (a, format!(".{b}")),
        _ => (s, String::new()),
    };
    let stem: String = stem.chars().take(120).collect();
    let stem = stem.trim_end();
    let first = stem.split('.').next().unwrap_or_default().trim_end().to_uppercase();
    let device = RESERVED.contains(&first.as_str())
        || (first.chars().count() == 4 && (first.starts_with("COM") || first.starts_with("LPT")) && first.chars().last().is_some_and(|c| c.is_numeric()));
    if stem.is_empty() { format!("fichier{ext}") } else if device { format!("_{stem}{ext}") } else { format!("{stem}{ext}") }
}

/// Crée « nom.ext », sinon « nom (2).ext »…
fn create(dir: &Path, name: &str) -> io::Result<(File, PathBuf)> {
    let (stem, ext) = name.rsplit_once('.').map_or((name, String::new()), |(a, b)| (a, format!(".{b}")));
    for n in 1..1000 {
        let path = dir.join(if n == 1 { name.to_owned() } else { format!("{stem} ({n}){ext}") });
        match OpenOptions::new().write(true).create_new(true).open(&path) {
            Ok(f) => return Ok((f, path)),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e),
        }
    }
    Err(io::ErrorKind::AlreadyExists.into())
}

/// Marque « vient d'Internet » : Windows et Office prennent alors leurs précautions à l'ouverture.
#[cfg(windows)]
fn mark(path: &Path) {
    let mut s = path.as_os_str().to_owned();
    s.push(":Zone.Identifier");
    let _ = std::fs::write(s, "[ZoneTransfer]\r\nZoneId=3\r\n");
}
#[cfg(not(windows))]
fn mark(_: &Path) {}

/// Fichier en cours d'écriture : effacé s'il n'est pas terminé.
pub struct Saving { file: Option<File>, path: PathBuf }

impl Saving {
    pub fn new(dir: &Path, name: &str) -> io::Result<Self> {
        std::fs::create_dir_all(dir)?;
        let (file, path) = create(dir, &clean(name))?;
        mark(&path);
        Ok(Self { file: Some(file), path })
    }
    pub fn write(&mut self, data: &[u8]) -> io::Result<()> {
        self.file.as_mut().expect("ouvert").write_all(data)
    }
    pub fn done(mut self) -> io::Result<PathBuf> {
        self.file.as_mut().expect("ouvert").flush()?;
        self.file = None;
        Ok(self.path.clone())
    }
}

impl Drop for Saving {
    fn drop(&mut self) {
        if self.file.take().is_some() { let _ = std::fs::remove_file(&self.path); }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names() {
        for (a, b) in [("rapport été.pdf", "rapport été.pdf"), ("../../a/b.txt", "_.._a_b.txt"), ("C:\\x\\y.exe", "C__x_y.exe"), ("con.txt", "_con.txt"), ("COM1", "_COM1"), ("com¹.txt", "_com¹.txt"),
            ("NUL.tar.gz", "_NUL.tar.gz"), ("a.txt:Zone.Identifier", "a.txt_Zone.Identifier"), ("fin. . ", "fin"), ("", "fichier"), ("...", "fichier"), (".env", "env"), ("a\u{202e}fdp.exe", "a_fdp.exe"),
            ("a\nb.txt", "a_b.txt"), ("console.log", "console.log")] {
            assert_eq!(clean(a), b, "{a:?}");
        }
        let long = clean(&format!("{}.pdf", "é".repeat(500)));
        assert!(long.ends_with(".pdf") && long.chars().count() == 124);
    }

    #[test]
    fn never_replaces() {
        let dir = std::env::temp_dir().join(format!("bc-save-{}", std::process::id()));
        for want in ["a.txt", "a (2).txt"] {
            let mut s = Saving::new(&dir, "a.txt").unwrap();
            s.write(b"x").unwrap();
            assert_eq!(s.done().unwrap(), dir.join(want));
        }
        drop(Saving::new(&dir, "coupe.bin").unwrap());
        assert!(!dir.join("coupe.bin").exists());
        std::fs::remove_dir_all(dir).unwrap();
    }
}
