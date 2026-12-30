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
