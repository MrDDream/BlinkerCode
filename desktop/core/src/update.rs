//! Nouvelle version de l'application, proposée par le serveur (`blinkercode/desktop_app.py`). Le serveur n'est qu'un relais :
//! rien n'est annoncé ni lancé sans la signature de BlinkerCode, qui porte sur le numéro et sur l'empreinte du fichier.
use std::fs::{File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

use base64::Engine;
use http::Method;
use ring::digest::{Context, SHA256};
use ring::signature::{ED25519, UnparsedPublicKey};
use serde_json::Value;

use crate::Error;
use crate::client::Client;

/// Clé publique. La clé privée reste chez l'auteur (`tools/signer.py`).
pub const KEY: &str = "2c7a16598ea21727fb308a92656129830ebbefc7aa91deee3220fcd49ede4337";
const MAX: u64 = 100 * 1024 * 1024;
const FOLDER: &str = "blinkercode-maj-";

#[derive(Debug, Clone, PartialEq)]
pub struct Offer { pub version: String, pub size: u64, sha256: String }

fn hex(b: &[u8]) -> String { b.iter().map(|x| format!("{x:02x}")).collect() }
fn bytes(s: &str) -> Vec<u8> { (0..s.len() / 2).filter_map(|i| u8::from_str_radix(s.get(i * 2..i * 2 + 2)?, 16).ok()).collect() }
fn number(v: &str) -> Option<[u32; 3]> {
    let n: Vec<u32> = v.split('.').map(|x| x.parse().ok().filter(|_| x.bytes().all(|b| b.is_ascii_digit()))).collect::<Option<_>>()?;
    n.try_into().ok()
}

/// Ce que le serveur propose, si c'est signé par nous et plus récent que `now`.
pub fn offer(v: &Value, key: &str, now: &str) -> Option<Offer> {
    let get = |k: &str| v[k].as_str().unwrap_or_default();
    let (version, sha256) = (get("version"), get("sha256"));
    if number(version)? <= number(now)? { return None; }
    let sig = base64::engine::general_purpose::STANDARD.decode(get("signature")).ok()?;
    UnparsedPublicKey::new(&ED25519, bytes(key)).verify(format!("BlinkerCode-Windows\n{version}\n{sha256}\n").as_bytes(), &sig).ok()?;
    let size = v["size"].as_u64().filter(|n| (1..=MAX).contains(n))?;
    Some(Offer { version: version.into(), size, sha256: sha256.into() })
}

/// Le fichier annoncé, dans un dossier neuf. `Ok(None)` : ce n'est pas lui, et il est effacé.
pub async fn fetch(client: &Client, o: &Offer) -> Result<Option<PathBuf>, Error> {
    let disk = |e: std::io::Error| Error::Host(e.to_string());
    let top = std::env::temp_dir();
    for old in std::fs::read_dir(&top).into_iter().flatten().flatten() { // ceux des mises à jour d'avant
        if old.file_name().to_string_lossy().starts_with(FOLDER) { let _ = std::fs::remove_dir_all(old.path()); }
    }
    let mut salt = [0u8; 8];
    getrandom::fill(&mut salt).map_err(|e| Error::Host(e.to_string()))?;
    let dir = top.join(format!("{FOLDER}{}", hex(&salt)));
    std::fs::create_dir(&dir).map_err(disk)?;
    let path = dir.join(format!("BlinkerCode-Windows-v{}.exe", o.version));
    let r = write(client, o, &path).await;
    if !matches!(r, Ok(true)) { let _ = std::fs::remove_dir_all(&dir); }
    r.map(|good| good.then_some(path))
}

async fn write(client: &Client, o: &Offer, path: &Path) -> Result<bool, Error> {
    let disk = |e: std::io::Error| Error::Host(e.to_string());
    let mut r = client.api(Method::GET, "/api/app/windows/exe", Vec::new(), None).await?;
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
        assert_eq!(offer(&card("0.10.0"), &key, "0.9.9").unwrap().version, "0.10.0");
        for old in ["0.9.9", "0.9.8", "0.8.10"] { assert!(offer(&card(old), &key, "0.9.9").is_none(), "{old}"); }
        assert!(offer(&card("1.0.0"), KEY, "0.9.9").is_none(), "autre clé");
        // Numéro, empreinte, taille ou signature changés en route ; ancien installeur annoncé comme neuf
        for (k, v) in [("version", json!("9.0.0")), ("sha256", json!("b".repeat(64))), ("signature", json!("")), ("signature", json!("%")), ("size", json!(0)), ("size", json!(MAX + 1))] {
            let mut c = card("1.0.0");
            c[k] = v;
            assert!(offer(&c, &key, "0.9.9").is_none(), "{k}");
        }
        for bad in ["", "1", "1.0", "1.0.0.0", "1.0.0-rc", "+1.0.0", "1.0.x"] { assert!(offer(&card(bad), &key, "0.0.1").is_none(), "{bad}"); }
        assert!(offer(&json!({}), &key, "0.0.1").is_none());
        assert_eq!(bytes(KEY).len(), 32);
    }
}
