//! Nouvelle version de l'application, proposée par le serveur (`blinkercode/desktop_app.py`). Le serveur n'est qu'un relais :
//! rien n'est annoncé ni lancé sans la signature de BlinkerCode, qui porte sur le numéro et sur l'empreinte du fichier.
use std::fs::{File, OpenOptions};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

use base64::Engine;
use http::Method;
use ring::digest::{Context, SHA256};
use ring::signature::{ED25519, UnparsedPublicKey};
use serde_json::Value;

use crate::Error;
use crate::client::Client;

/// Clé publique. La clé privée reste chez l'auteur (`tools/signer.py`).
/// Une autre ne se met qu'à la compilation, pour essayer une vraie mise à jour (`tools/paquets.sh essai`).
pub const KEY: &str = match option_env!("BLINKERCODE_ESSAI_KEY") { Some(k) => k, None => "2c7a16598ea21727fb308a92656129830ebbefc7aa91deee3220fcd49ede4337" };
const MAX: u64 = 100 * 1024 * 1024;
const FOLDER: &str = "blinkercode-pc-maj-";

/// Ce qui installe l'application sur ce PC. Chacun a ses adresses sur le serveur, et sa première ligne signée : une fiche ne vaut que pour lui.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Kind { Exe, Deb, Rpm }
impl Kind {
    fn mark(self) -> &'static str { match self { Self::Exe => "BlinkerCode-Windows", Self::Deb => "BlinkerCode-Linux-deb", Self::Rpm => "BlinkerCode-Linux-rpm" } }
    pub fn card(self) -> &'static str { match self { Self::Exe => "/api/app/windows", Self::Deb => "/api/app/linux/deb", Self::Rpm => "/api/app/linux/rpm" } }
    pub fn file(self) -> &'static str { match self { Self::Exe => "/api/app/windows/exe", Self::Deb => "/api/app/linux/deb/file", Self::Rpm => "/api/app/linux/rpm/file" } }
    pub fn name(self, version: &str) -> String { match self { Self::Exe => format!("BlinkerCode-Windows-v{version}.exe"), Self::Deb => format!("BlinkerCode-Linux-v{version}.deb"), Self::Rpm => format!("BlinkerCode-Linux-v{version}.rpm") } }
}

#[derive(Debug, Clone, PartialEq)]
pub struct Offer { pub kind: Kind, pub version: String, pub size: u64, pub signature: String, sha256: String }

fn hex(b: &[u8]) -> String { b.iter().map(|x| format!("{x:02x}")).collect() }
fn bytes(s: &str) -> Vec<u8> { (0..s.len() / 2).filter_map(|i| u8::from_str_radix(s.get(i * 2..i * 2 + 2)?, 16).ok()).collect() }
fn number(v: &str) -> Option<[u32; 3]> {
    let n: Vec<u32> = v.split('.').map(|x| x.parse().ok().filter(|_| x.bytes().all(|b| b.is_ascii_digit()))).collect::<Option<_>>()?;
    n.try_into().ok()
}

/// Plus récent que `now`, et signé par nous pour ce type de fichier.
fn ours(kind: Kind, version: &str, sha256: &str, signature: &str, key: &str, now: &str) -> Option<()> {
    if number(version)? <= number(now)? { return None; }
    let sig = base64::engine::general_purpose::STANDARD.decode(signature).ok()?;
    UnparsedPublicKey::new(&ED25519, bytes(key)).verify(format!("{}\n{version}\n{sha256}\n", kind.mark()).as_bytes(), &sig).ok()
}

/// Le contenu de ce fichier, s'il est signé par nous et plus récent que `now`. Pour l'installation sous Linux : l'administrateur ne se fie
/// pas à un contrôle fait avant lui, dans un dossier que la personne peut modifier.
pub fn read(kind: Kind, path: &Path, version: &str, signature: &str, key: &str, now: &str) -> Option<Vec<u8>> {
    let mut data = Vec::new();
    File::open(path).ok()?.take(MAX + 1).read_to_end(&mut data).ok()?;
    if data.len() as u64 > MAX { return None; }
    let sum = hex(ring::digest::digest(&SHA256, &data).as_ref());
    ours(kind, version, &sum, signature, key, now).map(|()| data)
}

/// Ce que le serveur propose, si c'est signé par nous et plus récent que `now`.
pub fn offer(kind: Kind, v: &Value, key: &str, now: &str) -> Option<Offer> {
    let get = |k: &str| v[k].as_str().unwrap_or_default();
    let (version, sha256) = (get("version"), get("sha256"));
    ours(kind, version, sha256, get("signature"), key, now)?;
    let size = v["size"].as_u64().filter(|n| (1..=MAX).contains(n))?;
    Some(Offer { kind, version: version.into(), size, signature: get("signature").into(), sha256: sha256.into() })
}

/// Le fichier annoncé, dans un dossier neuf. `Ok(None)` : ce n'est pas lui, et il est effacé.
pub async fn fetch(client: &Client, o: &Offer) -> Result<Option<PathBuf>, Error> {
    let disk = |e: std::io::Error| Error::Host(e.to_string());
    let top = std::env::temp_dir();
    for old in std::fs::read_dir(&top).into_iter().flatten().flatten() { // ceux des mises à jour d'avant, pas d'un téléchargement en cours
        let done = || old.metadata().and_then(|m| m.modified()).is_ok_and(|t| t.elapsed().is_ok_and(|d| d.as_secs() > 3600));
        if old.file_name().to_string_lossy().starts_with(FOLDER) && done() { let _ = std::fs::remove_dir_all(old.path()); }
    }
    let mut salt = [0u8; 8];
    getrandom::fill(&mut salt).map_err(|e| Error::Host(e.to_string()))?;
    let dir = top.join(format!("{FOLDER}{}", hex(&salt)));
    std::fs::create_dir(&dir).map_err(disk)?;
    let path = dir.join(o.kind.name(&o.version));
    let r = write(client, o, &path).await;
    if !matches!(r, Ok(true)) { let _ = std::fs::remove_dir_all(&dir); }
    r.map(|good| good.then_some(path))
}

async fn write(client: &Client, o: &Offer, path: &Path) -> Result<bool, Error> {
    let disk = |e: std::io::Error| Error::Host(e.to_string());
    let mut r = client.api(Method::GET, o.kind.file(), Vec::new(), None).await?;
    let mut f: File = OpenOptions::new().write(true).create_new(true).open(path).map_err(disk)?;
    let (mut sum, mut got) = (Context::new(&SHA256), 0u64);
    while let Some(part) = r.chunk().await? {
        got += part.len() as u64;
        if got > o.size { return Ok(false); }
        sum.update(&part);
        f.write_all(&part).map_err(disk)?;
    }
    f.sync_all().map_err(disk)?;
    Ok(hex(sum.finish().as_ref()) == o.sha256)
}

#[cfg(test)]
mod tests {
    use super::*;
    use ring::signature::{Ed25519KeyPair, KeyPair};
    use serde_json::json;

    #[test]
    fn only_ours_and_newer() {
        let pair = Ed25519KeyPair::from_seed_unchecked(&[7; 32]).unwrap();
        let key = hex(pair.public_key().as_ref());
        let card = |v: &str| {
            let sha = "a".repeat(64);
            let sig = pair.sign(format!("BlinkerCode-Windows\n{v}\n{sha}\n").as_bytes());
            json!({ "version": v, "sha256": sha, "size": 10, "signature": base64::engine::general_purpose::STANDARD.encode(sig.as_ref()) })
        };
        assert_eq!(offer(Kind::Exe, &card("0.10.0"), &key, "0.9.9").unwrap().version, "0.10.0");
        for old in ["0.9.9", "0.9.8", "0.8.10"] { assert!(offer(Kind::Exe, &card(old), &key, "0.9.9").is_none(), "{old}"); }
        assert!(offer(Kind::Exe, &card("1.0.0"), KEY, "0.9.9").is_none(), "autre clé");
        // Numéro, empreinte, taille ou signature changés en route ; ancien installeur annoncé comme neuf
        for (k, v) in [("version", json!("9.0.0")), ("sha256", json!("b".repeat(64))), ("signature", json!("")), ("signature", json!("%")), ("size", json!(0)), ("size", json!(MAX + 1))] {
            let mut c = card("1.0.0");
            c[k] = v;
            assert!(offer(Kind::Exe, &c, &key, "0.9.9").is_none(), "{k}");
        }
        for bad in ["", "1", "1.0", "1.0.0.0", "1.0.0-rc", "+1.0.0", "1.0.x"] { assert!(offer(Kind::Exe, &card(bad), &key, "0.0.1").is_none(), "{bad}"); }
        assert!(offer(Kind::Exe, &json!({}), &key, "0.0.1").is_none());
        assert_eq!(bytes(KEY).len(), 32);
    }

    #[test]
    fn a_card_is_for_one_kind_of_file() {
        let pair = Ed25519KeyPair::from_seed_unchecked(&[7; 32]).unwrap();
        let key = hex(pair.public_key().as_ref());
        let dir = std::env::temp_dir().join(format!("blinkercode-fiche-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("x.deb");
        std::fs::write(&path, b"paquet").unwrap();
        let sha = hex(ring::digest::digest(&SHA256, b"paquet").as_ref());
        let all = [Kind::Exe, Kind::Deb, Kind::Rpm];
        for k in all {
            let sig = base64::engine::general_purpose::STANDARD.encode(pair.sign(format!("{}\n1.0.0\n{sha}\n", k.mark()).as_bytes()).as_ref());
            for other in all {
                assert_eq!(offer(other, &json!({ "version": "1.0.0", "sha256": sha, "size": 6, "signature": sig }), &key, "0.9.9").is_some(), k == other, "{k:?} {other:?}");
                assert_eq!(read(other, &path, "1.0.0", &sig, &key, "0.9.9").is_some(), k == other);
            }
            assert_eq!(read(k, &path, "1.0.0", &sig, &key, "0.9.9").unwrap(), b"paquet");
            assert!(read(k, &path, "1.0.0", &sig, &key, "1.0.0").is_none(), "déjà installée");
            assert!(read(k, &path, "1.0.1", &sig, &key, "0.9.9").is_none(), "autre numéro");
            assert!(read(k, &path, "1.0.0", &sig, KEY, "0.9.9").is_none(), "autre clé");
        }
        std::fs::write(&path, b"piege").unwrap();
        let sig = base64::engine::general_purpose::STANDARD.encode(pair.sign(format!("BlinkerCode-Linux-deb\n1.0.0\n{sha}\n").as_bytes()).as_ref());
        assert!(read(Kind::Deb, &path, "1.0.0", &sig, &key, "0.9.9").is_none(), "fichier échangé");
        std::fs::remove_dir_all(dir).unwrap();
    }
}
