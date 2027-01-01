//! Identité de l'appareil : une clé de signature P-256 et une clé partagée avec BlinkerCode. L'interface ne les voit jamais.
use hmac::{Hmac, KeyInit, Mac};
use sha2::{Digest, Sha256};

use crate::{Error, Result};

pub trait Identity: Send + Sync {
    /// Crée une clé neuve et renvoie la clé publique (« 04 » + x + y en hexadécimal).
    fn create(&self) -> Result<String>;
    fn remember(&self, shared: &[u8; 32]) -> Result<()>;
    /// Signature ECDSA P-256 / SHA-256, en DER.
    fn sign(&self, message: &[u8]) -> Result<Vec<u8>>;
    fn shared(&self) -> Result<[u8; 32]>;
    fn forget(&self);
    /// Chiffre pour la session de la personne sur ce PC, et l'inverse.
    fn seal(&self, clear: &[u8]) -> Result<Vec<u8>>;
    fn unseal(&self, data: &[u8]) -> Result<Vec<u8>>;
    /// Vrai si `seal` protège vraiment : sinon, aucun mot de passe n'est retenu.
    fn seals(&self) -> bool { true }
    /// Où la clé est gardée, pour le diagnostic.
    fn kind(&self) -> &'static str;
}

pub fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

pub fn sha256(b: &[u8]) -> [u8; 32] {
    Sha256::digest(b).into()
}

pub fn hmac(key: &[u8], parts: &[&str]) -> [u8; 32] {
    let mut m = Hmac::<Sha256>::new_from_slice(key).expect("HMAC accepte toute longueur de clé");
    m.update(parts.join("\n").as_bytes());
    m.finalize().into_bytes().into()
}

pub fn random<const N: usize>() -> [u8; N] {
    let mut b = [0; N];
    getrandom::fill(&mut b).expect("générateur aléatoire du système");
    b
}

/// r et s (32 octets chacun) → SEQUENCE { INTEGER r, INTEGER s }, la forme attendue par BlinkerCode.
#[cfg_attr(not(windows), allow(dead_code))]
fn der(raw: &[u8; 64]) -> Vec<u8> {
    let mut body = Vec::with_capacity(70);
    for half in raw.chunks(32) {
        let skip = half.iter().take_while(|b| **b == 0).count().min(31);
        let n = &half[skip..];
        let pad = usize::from(n[0] & 0x80 != 0);
        body.extend([0x02, (n.len() + pad) as u8]);
        body.extend(std::iter::repeat_n(0, pad));
        body.extend(n);
    }
    let mut out = vec![0x30, body.len() as u8];
    out.extend(body);
    out
}

#[cfg(windows)]
pub use cng::WindowsIdentity;

#[cfg(windows)]
mod cng {
    //! Windows : la clé de signature est créée par le système et n'en sort jamais, dans la puce TPM si elle existe. La clé
    //! partagée est chiffrée pour la session Windows de la personne (DPAPI).
    use std::path::PathBuf;

    use windows::Win32::Security::Cryptography::*;
    use windows::core::{PCWSTR, w};

    use super::*;

    const NAME: PCWSTR = w!("BlinkerCode.Desktop.Sign");

    pub struct WindowsIdentity {
        file: PathBuf,
    }

    struct Handle(NCRYPT_HANDLE);
    impl Drop for Handle {
        fn drop(&mut self) {
            unsafe { let _ = NCryptFreeObject(self.0); }
        }
    }

    fn fail(what: &str) -> impl Fn(windows::core::Error) -> Error + '_ {
        move |e| Error::Key(format!("{what} {:#010x}", e.code().0))
    }

    fn provider(name: PCWSTR) -> windows::core::Result<(NCRYPT_PROV_HANDLE, Handle)> {
        let mut p = NCRYPT_PROV_HANDLE::default();
        unsafe { NCryptOpenStorageProvider(&mut p, name, 0)? };
        Ok((p, Handle(NCRYPT_HANDLE(p.0))))
    }

    /// Le TPM d'abord ; il peut manquer, être désactivé ou refuser cette courbe.
    const PROVIDERS: [(PCWSTR, &str); 2] = [(MS_PLATFORM_CRYPTO_PROVIDER, "TPM"), (MS_KEY_STORAGE_PROVIDER, "Windows")];

    fn open() -> Option<(NCRYPT_KEY_HANDLE, [Handle; 2], &'static str)> {
        PROVIDERS.iter().find_map(|(name, kind)| {
            let (p, prov) = provider(*name).ok()?;
            let mut k = NCRYPT_KEY_HANDLE::default();
            unsafe { NCryptOpenKey(p, &mut k, NAME, CERT_KEY_SPEC(0), NCRYPT_SILENT_FLAG) }.ok()?;
            Some((k, [Handle(NCRYPT_HANDLE(k.0)), prov], *kind)) // la clé se ferme avant son fournisseur
        })
    }

    impl WindowsIdentity {
        /// `file` : clé partagée chiffrée.
        pub fn new(file: PathBuf) -> Self {
            Self { file }
        }

        fn try_create(name: PCWSTR) -> windows::core::Result<String> {
            let (p, _prov) = provider(name)?;
            let mut k = NCRYPT_KEY_HANDLE::default();
            unsafe { NCryptCreatePersistedKey(p, &mut k, BCRYPT_ECDSA_P256_ALGORITHM, NAME, CERT_KEY_SPEC(0), NCRYPT_OVERWRITE_KEY_FLAG)? };
            let _key = Handle(NCRYPT_HANDLE(k.0));
            // Sans règle d'export, une clé CNG ne peut pas être lue
            unsafe { NCryptFinalizeKey(k, NCRYPT_SILENT_FLAG)? };
            let (mut blob, mut len) = ([0u8; 256], 0u32);
            unsafe { NCryptExportKey(k, None, BCRYPT_ECCPUBLIC_BLOB, None, Some(&mut blob), &mut len, NCRYPT_SILENT_FLAG)? };
            // En-tête de 8 octets (type, taille), puis x et y
            if len != 72 || blob[4..8] != 32u32.to_le_bytes() {
                return Err(windows::Win32::Foundation::E_UNEXPECTED.into());
            }
            Ok(format!("04{}", hex(&blob[8..72])))
        }
    }

    impl Identity for WindowsIdentity {
        fn create(&self) -> Result<String> {
            self.forget();
            let mut last = None;
            for (name, _) in PROVIDERS {
                match Self::try_create(name) {
                    Ok(public) => {
                        // Une clé qui ne sait pas signer ne vaut rien : autant le savoir avant d'associer
                        match self.sign(b"essai") {
                            Ok(_) => return Ok(public),
                            Err(e) => last = Some(e),
                        }
                        self.forget();
                    }
                    Err(e) => last = Some(fail("create")(e)),
                }
            }
            Err(last.unwrap_or_else(|| Error::Key("create".into())))
        }

        fn remember(&self, shared: &[u8; 32]) -> Result<()> {
            crate::store::write(&self.file, &self.seal(shared)?).map_err(|e| Error::Key(e.to_string()))
        }

        fn seal(&self, clear: &[u8]) -> Result<Vec<u8>> {
            let mut clear = clear.to_vec();
            let input = CRYPT_INTEGER_BLOB { cbData: clear.len() as u32, pbData: clear.as_mut_ptr() };
            let mut out = CRYPT_INTEGER_BLOB::default();
            unsafe { CryptProtectData(&input, w!("BlinkerCode"), None, None, None, CRYPTPROTECT_UI_FORBIDDEN, &mut out) }.map_err(fail("protect"))?;
            Ok(take(out))
        }

        fn unseal(&self, data: &[u8]) -> Result<Vec<u8>> {
            let mut data = data.to_vec();
            let input = CRYPT_INTEGER_BLOB { cbData: data.len() as u32, pbData: data.as_mut_ptr() };
            let mut out = CRYPT_INTEGER_BLOB::default();
            unsafe { CryptUnprotectData(&input, None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, &mut out) }.map_err(fail("unprotect"))?;
            Ok(take(out))
        }

        fn sign(&self, message: &[u8]) -> Result<Vec<u8>> {
            let (k, _open, _) = open().ok_or_else(|| Error::Key("missing".into()))?;
            let (mut raw, mut len) = ([0u8; 64], 0u32);
            unsafe { NCryptSignHash(k, None, &sha256(message), Some(&mut raw), &mut len, NCRYPT_SILENT_FLAG) }.map_err(fail("sign"))?;
            if len != 64 { return Err(Error::Key("size".into())); }
            Ok(der(&raw))
        }

        fn shared(&self) -> Result<[u8; 32]> {
            let data = std::fs::read(&self.file).map_err(|e| Error::Key(e.kind().to_string()))?;
            self.unseal(&data)?.try_into().map_err(|_| Error::Key("size".into()))
        }

        fn forget(&self) {
            while let Some((k, [key, _prov], _)) = open() {
                // NCryptDeleteKey libère la clé, sauf en cas d'échec
                if unsafe { NCryptDeleteKey(k, NCRYPT_SILENT_FLAG.0) }.is_err() { break; }
                std::mem::forget(key);
            }
            let _ = std::fs::remove_file(&self.file);
        }

        fn kind(&self) -> &'static str {
            open().map_or("none", |(_, _, kind)| kind)
        }
    }

    /// Copie puis libère un bloc rendu par DPAPI.
    fn take(b: CRYPT_INTEGER_BLOB) -> Vec<u8> {
        unsafe {
            let v = std::slice::from_raw_parts(b.pbData, b.cbData as usize).to_vec();
            windows::Win32::Foundation::LocalFree(Some(windows::Win32::Foundation::HLOCAL(b.pbData.cast())));
            v
        }
    }
}

#[cfg(not(windows))]
pub use file::FileIdentity;

#[cfg(not(windows))]
mod file {
    //! Clés dans un fichier lisible par la personne seule : essais et développement sous Linux.
    use std::path::PathBuf;

    use p256::ecdsa::{Signature, SigningKey, signature::Signer};

    use super::*;

    pub struct FileIdentity {
        dir: PathBuf,
    }

    impl FileIdentity {
        pub fn new(dir: PathBuf) -> Self {
            Self { dir }
        }

        fn read(&self, name: &str) -> Result<[u8; 32]> {
            std::fs::read(self.dir.join(name)).ok().and_then(|b| b.try_into().ok()).ok_or_else(|| Error::Key("missing".into()))
        }

        fn key(&self) -> Result<SigningKey> {
            SigningKey::from_slice(&self.read("sign.key")?).map_err(|_| Error::Key("invalid".into()))
        }

        fn write(&self, name: &str, b: &[u8]) -> Result<()> {
            crate::store::write(&self.dir.join(name), b).map_err(|e| Error::Key(e.to_string()))
        }
    }

    impl Identity for FileIdentity {
        fn create(&self) -> Result<String> {
            self.forget();
            let (raw, key) = loop {
                let raw = random::<32>();
                if let Ok(k) = SigningKey::from_slice(&raw) { break (raw, k); }
            };
            self.write("sign.key", &raw)?;
            Ok(hex(key.verifying_key().to_sec1_point(false).as_bytes()))
        }

        fn remember(&self, shared: &[u8; 32]) -> Result<()> {
            self.write("shared.key", shared)
        }

        fn sign(&self, message: &[u8]) -> Result<Vec<u8>> {
            let s: Signature = self.key()?.sign(message);
            Ok(s.to_der().as_bytes().to_vec())
        }

        fn shared(&self) -> Result<[u8; 32]> {
            self.read("shared.key")
        }

        fn forget(&self) {
            for f in ["sign.key", "shared.key"] { let _ = std::fs::remove_file(self.dir.join(f)); }
        }

        // Le dossier n'est lisible que par la personne : rien de plus ici
        fn seal(&self, clear: &[u8]) -> Result<Vec<u8>> { Ok(clear.to_vec()) }
        fn unseal(&self, data: &[u8]) -> Result<Vec<u8>> { Ok(data.to_vec()) }

        fn kind(&self) -> &'static str {
            "file"
        }
    }
}

#[cfg(target_os = "linux")]
pub use keyring::KeyringIdentity;

#[cfg(target_os = "linux")]
mod keyring {
    //! Linux : les clés sont dans des fichiers chiffrés, dont la clé est dans le trousseau de la session (GNOME, KDE ou autre).
    //! Sans trousseau sur ce PC, elles restent dans des fichiers lisibles par la personne seule, et `seals` le dit.
    use std::collections::HashMap;
    use std::path::PathBuf;
    use std::sync::Mutex;

    use p256::ecdsa::{Signature, SigningKey, signature::Signer};
    use ring::aead::{AES_256_GCM, Aad, LessSafeKey, Nonce, UnboundKey};
    use secret_service::{EncryptionType, Error as Fault, blocking::SecretService};

    use super::*;

    const WHAT: [(&str, &str); 2] = [("application", "io.github.mrddream.blinkercode.desktop"), ("use", "keys")];
    const SIGN: &str = "sign";
    const SHARED: &str = "shared";
    const SECRET: &str = "secret";

    /// `None` : pas de trousseau sur ce PC. Une erreur : il est là, mais fermé, ou il a refusé.
    type Found = Result<Option<[u8; 32]>>;

    pub struct KeyringIdentity {
        dir: PathBuf,
        find: fn() -> Found,
        /// Demandée une seule fois : le trousseau peut poser une question à la personne.
        master: Mutex<Option<Option<[u8; 32]>>>,
    }

    /// Hors du moteur asynchrone, que la question du trousseau bloquerait.
    fn apart(f: fn() -> Found) -> Found {
        let run = || std::thread::spawn(f).join().unwrap_or_else(|_| Err(Error::Key("keyring".into())));
        match tokio::runtime::Handle::try_current() {
            Ok(h) if h.runtime_flavor() == tokio::runtime::RuntimeFlavor::MultiThread => tokio::task::block_in_place(run),
            _ => run(),
        }
    }

    fn session_keyring() -> Found {
        // Rien n'est encore demandé à la personne : sans réponse, il n'y a pas de trousseau
        let Ok(s) = SecretService::connect(EncryptionType::Dh) else { return Ok(None) };
        match ask(&s) {
            Ok(k) => Ok(Some(k)),
            Err(Fault::Unavailable | Fault::NoResult) => Ok(None),
            Err(e) => Err(Error::Key(format!("keyring: {e}"))),
        }
    }

    fn ask(s: &SecretService<'_>) -> std::result::Result<[u8; 32], Fault> {
        let c = s.get_default_collection()?; // jamais la collection « session », effacée à la déconnexion
        if c.is_locked()? { c.unlock()?; }
        let what = HashMap::from(WHAT);
        if let Some(i) = c.search_items(what.clone())?.first() {
            if i.is_locked()? { i.unlock()?; }
            if let Ok(k) = i.get_secret()?.try_into() { return Ok(k); }
        }
        let k = random::<32>();
        c.create_item("BlinkerCode", what, &k, true, "application/octet-stream")?;
        Ok(k)
    }

    impl KeyringIdentity {
        pub fn new(dir: PathBuf) -> Self {
            Self::with(dir, session_keyring)
        }

        fn with(dir: PathBuf, find: fn() -> Found) -> Self {
            Self { dir, find, master: Mutex::default() }
        }

        fn master(&self) -> Found {
            let mut m = self.master.lock().unwrap();
            if m.is_none() { *m = Some(apart(self.find)?); }
            Ok(m.unwrap())
        }

        fn cipher(k: &[u8; 32]) -> LessSafeKey {
            LessSafeKey::new(UnboundKey::new(&AES_256_GCM, k).expect("clé de 32 octets"))
        }

        /// `what` est lié au contenu : un fichier ne peut pas prendre la place d'un autre.
        fn lock(k: &[u8; 32], what: &str, clear: &[u8]) -> Vec<u8> {
            let nonce = random::<12>();
            let mut data = clear.to_vec();
            Self::cipher(k).seal_in_place_append_tag(Nonce::assume_unique_for_key(nonce), Aad::from(what), &mut data).expect("chiffrement");
            [&[1], &nonce[..], &data].concat()
        }

        fn unlock(k: &[u8; 32], what: &str, data: &[u8]) -> Result<Vec<u8>> {
            let bad = || Error::Key("sealed".into());
            let (Some((1, rest)), true) = (data.split_first().map(|(v, r)| (*v, r)), data.len() > 29) else { return Err(bad()) };
            let (nonce, body) = rest.split_at(12);
            let mut body = body.to_vec();
            Ok(Self::cipher(k).open_in_place(Nonce::try_assume_unique_for_key(nonce).map_err(|_| bad())?, Aad::from(what), &mut body).map_err(|_| bad())?.to_vec())
        }

        fn write(&self, what: &str, clear: &[u8; 32]) -> Result<()> {
            let (name, data) = match self.master()? {
                Some(k) => (format!("{what}.sealed"), Self::lock(&k, what, clear)),
                None => (format!("{what}.key"), clear.to_vec()),
            };
            crate::store::write(&self.dir.join(name), &data).map_err(|e| Error::Key(e.to_string()))
        }

        fn read(&self, what: &str) -> Result<[u8; 32]> {
            let clear = match std::fs::read(self.dir.join(format!("{what}.sealed"))) {
                Ok(data) => Self::unlock(&self.master()?.ok_or_else(|| Error::Key("keyring".into()))?, what, &data)?,
                Err(_) => std::fs::read(self.dir.join(format!("{what}.key"))).map_err(|_| Error::Key("missing".into()))?,
            };
            clear.try_into().map_err(|_| Error::Key("size".into()))
        }
    }

    impl Identity for KeyringIdentity {
        fn create(&self) -> Result<String> {
            self.master()?; // trousseau resté fermé : la clé d'avant est gardée
            self.forget();
            let (raw, key) = loop {
                let raw = random::<32>();
                if let Ok(k) = SigningKey::from_slice(&raw) { break (raw, k); }
            };
            self.write(SIGN, &raw)?;
            Ok(hex(key.verifying_key().to_sec1_point(false).as_bytes()))
        }

        fn remember(&self, shared: &[u8; 32]) -> Result<()> {
            self.write(SHARED, shared)
        }

        fn sign(&self, message: &[u8]) -> Result<Vec<u8>> {
            let s: Signature = SigningKey::from_slice(&self.read(SIGN)?).map_err(|_| Error::Key("invalid".into()))?.sign(message);
            Ok(s.to_der().as_bytes().to_vec())
        }

        fn shared(&self) -> Result<[u8; 32]> {
            self.read(SHARED)
        }

        /// La clé du trousseau reste : elle seule n'ouvre plus rien, et le mot de passe SSH retenu en dépend.
        fn forget(&self) {
            for what in [SIGN, SHARED] {
                for kind in ["sealed", "key"] { let _ = std::fs::remove_file(self.dir.join(format!("{what}.{kind}"))); }
            }
        }

        fn seal(&self, clear: &[u8]) -> Result<Vec<u8>> {
            Ok(Self::lock(&self.master()?.ok_or_else(|| Error::Key("keyring".into()))?, SECRET, clear))
        }

        fn unseal(&self, data: &[u8]) -> Result<Vec<u8>> {
            Self::unlock(&self.master()?.ok_or_else(|| Error::Key("keyring".into()))?, SECRET, data)
        }

        fn seals(&self) -> bool {
            matches!(self.master(), Ok(Some(_)))
        }

        fn kind(&self) -> &'static str {
            let there = |k: &str| self.dir.join(format!("{SIGN}.{k}")).exists();
            if there("sealed") { "keyring" } else if there("key") { "file" } else { "none" }
        }
    }

    #[cfg(test)]
    mod tests {
        use std::path::Path;
        use std::sync::atomic::{AtomicUsize, Ordering};

        use p256::ecdsa::{VerifyingKey, signature::Verifier};

        use super::*;

        fn folder(name: &str) -> PathBuf {
            let d = std::env::temp_dir().join(format!("blinkercode-{name}-{}", hex(&random::<4>())));
            std::fs::create_dir(&d).unwrap();
            d
        }

        fn works(id: &KeyringIdentity) {
            let public = id.create().unwrap();
            let raw = (0..public.len()).step_by(2).map(|i| u8::from_str_radix(&public[i..i + 2], 16).unwrap()).collect::<Vec<_>>();
            let sig = Signature::from_der(&id.sign(b"bonjour").unwrap()).unwrap();
            VerifyingKey::from_sec1_bytes(&raw).unwrap().verify(b"bonjour", &sig).unwrap();
            id.remember(&[9; 32]).unwrap();
            assert_eq!(id.shared().unwrap(), [9; 32]);
        }

        fn holds(dir: &Path, what: &[u8]) -> bool {
            std::fs::read_dir(dir).unwrap().any(|f| std::fs::read(f.unwrap().path()).unwrap().windows(what.len()).any(|w| w == what))
        }

        #[test]
        fn sealed_with_a_keyring() {
            static ASKED: AtomicUsize = AtomicUsize::new(0);
            let dir = folder("trousseau");
            let id = KeyringIdentity::with(dir.clone(), || { ASKED.fetch_add(1, Ordering::Relaxed); Ok(Some([7; 32])) });
            works(&id);
            assert_eq!((id.kind(), id.seals(), ASKED.load(Ordering::Relaxed)), ("keyring", true, 1), "une seule question");
            assert!(!holds(&dir, &[9; 32]), "clé partagée en clair");
            let s = id.seal(b"mot de passe").unwrap();
            assert_eq!(id.unseal(&s).unwrap(), b"mot de passe");
            assert_ne!(s, id.seal(b"mot de passe").unwrap());
            // Contenu changé, coupé, ou fichier mis à la place d'un autre
            for i in 0..s.len() { let mut b = s.clone(); b[i] ^= 1; assert!(id.unseal(&b).is_err(), "{i}"); }
            for n in 0..s.len() { assert!(id.unseal(&s[..n]).is_err(), "{n}"); }
            std::fs::copy(dir.join("shared.sealed"), dir.join("sign.sealed")).unwrap();
            assert!(id.sign(b"x").is_err());
            // Autre trousseau, ou trousseau disparu : rien ne s'ouvre, et rien n'est pris pour une clé en clair
            assert!(KeyringIdentity::with(dir.clone(), || Ok(Some([8; 32]))).shared().is_err());
            assert!(KeyringIdentity::with(dir.clone(), || Ok(None)).shared().is_err());
            id.forget();
            assert_eq!((id.kind(), std::fs::read_dir(&dir).unwrap().count()), ("none", 0));
            std::fs::remove_dir_all(dir).unwrap();
        }

        #[test]
        fn plain_without_one() {
            use std::os::unix::fs::PermissionsExt;
            let dir = folder("fichier");
            let id = KeyringIdentity::with(dir.clone(), || Ok(None));
            works(&id);
            assert_eq!((id.kind(), id.seals()), ("file", false));
            assert!(id.seal(b"mot de passe").is_err(), "aucun mot de passe retenu en clair");
            for f in std::fs::read_dir(&dir).unwrap() { assert_eq!(f.unwrap().metadata().unwrap().permissions().mode() & 0o777, 0o600); }
            std::fs::remove_dir_all(dir).unwrap();
        }

        #[test]
        fn closed_keyring_keeps_the_old_key() {
            static OPEN: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);
            let dir = folder("ferme");
            let find = || if OPEN.load(Ordering::Relaxed) { Ok(Some([7; 32])) } else { Err(Error::Key("keyring: Prompt".into())) };
            works(&KeyringIdentity::with(dir.clone(), find));
            OPEN.store(false, Ordering::Relaxed);
            let id = KeyringIdentity::with(dir.clone(), find);
            assert!(id.create().is_err() && id.shared().is_err() && !id.seals());
            OPEN.store(true, Ordering::Relaxed); // ouvert au second essai, sans relancer l'application
            assert_eq!(id.shared().unwrap(), [9; 32]);
            std::fs::remove_dir_all(dir).unwrap();
        }

        /// Avec un vrai trousseau, dans une session de messages à part : tools/essai_trousseau.sh
        #[tokio::test(flavor = "multi_thread")]
        #[ignore = "demande un trousseau"]
        async fn real_keyring() {
            let dir = folder("vrai");
            works(&KeyringIdentity::new(dir.clone()));
            let again = KeyringIdentity::new(dir.clone()); // application relancée
            assert_eq!((again.kind(), again.shared().unwrap()), ("keyring", [9; 32]));
            assert_eq!(again.unseal(&again.seal(b"x").unwrap()).unwrap(), b"x");
            std::fs::remove_dir_all(dir).unwrap();
        }

        #[test]
        #[ignore = "demande une session sans trousseau"]
        fn no_keyring() {
            assert!(matches!(session_keyring(), Ok(None)), "{:?}", session_keyring().err());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn der_like_the_library() {
        use p256::ecdsa::{Signature, SigningKey, signature::Signer};
        let k = SigningKey::from_slice(&[7; 32]).unwrap();
        for i in 0..2000u32 {
            let s: Signature = k.sign(&i.to_le_bytes());
            let raw: [u8; 64] = s.to_bytes().into();
            assert_eq!(der(&raw), s.to_der().as_bytes(), "{i}");
        }
        assert_eq!(der(&{ let mut r = [0; 64]; r[31] = 1; r[63] = 0x80; r }), [0x30, 7, 2, 1, 1, 2, 2, 0, 0x80]);
    }
}
