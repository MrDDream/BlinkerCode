//! Réglages gardés sur le PC : le serveur associé et l'identifiant de l'appareil. Aucune clé ici (voir identity.rs).
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct Settings {
    /// Passerelle mobile ; vide : ce serveur n'en a pas.
    pub server: String,
    /// Administration directe : adresses, essayées dans l'ordre, et empreinte du certificat. Vide : PC relié comme un téléphone.
    pub desk: Vec<String>,
    pub print: String,
    /// Tunnel SSH vers l'entrée d'administration, essayé en premier.
    pub ssh: Option<crate::tunnel::Ssh>,
    pub device: String,
    /// Code à comparer, tant que l'appareil n'est pas validé dans BlinkerCode.
    pub code: String,
    pub name: String,
    /// Fermer la fenêtre laisse l'application près de l'horloge.
    pub tray: bool,
    pub autostart: bool,
    pub alerts: bool,
    /// Raccourci de la petite fenêtre, « Ctrl+Alt+B » ; vide : aucun.
    pub shortcut: String,
    /// Linux, Wayland : la personne a demandé le raccourci au bureau, qui a dit oui.
    pub granted: bool,
    /// Windows Hello, ou le mot de passe de la session sous Linux, demandé à l'ouverture.
    pub lock: bool,
    /// Langue des notifications et du menu de l'icône, celle de l'interface.
    pub lang: String,
    /// La première fermeture a été expliquée.
    pub told: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Self { server: String::new(), desk: Vec::new(), print: String::new(), ssh: None, device: String::new(), code: String::new(), name: String::new(), tray: true, autostart: false, alerts: true,
            shortcut: "Ctrl+Alt+B".into(), granted: false, lock: false, lang: String::new(), told: false }
    }
}

pub struct Store {
    file: PathBuf,
    now: Mutex<Settings>,
}

impl Store {
    pub fn open(dir: &Path) -> Self {
        let file = dir.join("settings.json");
        let now = std::fs::read(&file).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        Self { file, now: Mutex::new(now) }
    }

    pub fn get(&self) -> Settings {
        self.now.lock().unwrap().clone()
    }

    pub fn change(&self, f: impl FnOnce(&mut Settings)) -> std::io::Result<()> {
        let mut now = self.now.lock().unwrap();
        let mut next = now.clone();
        f(&mut next);
        if next == *now { return Ok(()); }
        write(&self.file, &serde_json::to_vec_pretty(&next)?)?;
        *now = next;
        Ok(())
    }
}

/// Écrit à côté puis remplace : un arrêt brutal laisse l'ancien contenu entier.
pub fn write(file: &Path, data: &[u8]) -> std::io::Result<()> {
    let dir = file.parent().expect("dossier");
    std::fs::create_dir_all(dir)?;
    let tmp = file.with_extension(format!("{}.tmp", crate::identity::hex(&crate::identity::random::<4>())));
    let mut o = std::fs::OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut o, 0o600);
    let done = o.open(&tmp).and_then(|mut f| { f.write_all(data)?; f.sync_all() }).and_then(|()| std::fs::rename(&tmp, file));
    if done.is_err() { let _ = std::fs::remove_file(&tmp); }
    done
}
