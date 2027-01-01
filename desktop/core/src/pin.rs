//! Entrée d'administration : le serveur est reconnu à l'empreinte de son certificat, donnée par le lien d'association.
//! Ni autorité, ni nom, ni date : seul ce certificat-là convient, et il doit prouver qu'il a sa clé (TLS 1.3).
use std::sync::Arc;

use rustls::client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier};
use rustls::crypto::{CryptoProvider, ring, verify_tls13_signature};
use rustls::pki_types::{CertificateDer, ServerName, UnixTime};
use rustls::{CertificateError, ClientConfig, DigitallySignedStruct, Error, PeerIncompatible, SignatureScheme};

use crate::identity::sha256;

#[derive(Debug)]
struct Pinned {
    print: [u8; 32],
    crypto: Arc<CryptoProvider>,
}

impl ServerCertVerifier for Pinned {
    fn verify_server_cert(&self, cert: &CertificateDer<'_>, _: &[CertificateDer<'_>], _: &ServerName<'_>, _: &[u8], _: UnixTime) -> Result<ServerCertVerified, Error> {
        if sha256(cert) == self.print { Ok(ServerCertVerified::assertion()) } else { Err(Error::InvalidCertificate(CertificateError::ApplicationVerificationFailure)) }
    }

    fn verify_tls12_signature(&self, _: &[u8], _: &CertificateDer<'_>, _: &DigitallySignedStruct) -> Result<HandshakeSignatureValid, Error> {
        Err(Error::PeerIncompatible(PeerIncompatible::ServerDoesNotSupportTls12Or13))
    }

    fn verify_tls13_signature(&self, message: &[u8], cert: &CertificateDer<'_>, dss: &DigitallySignedStruct) -> Result<HandshakeSignatureValid, Error> {
        verify_tls13_signature(message, cert, dss, &self.crypto.signature_verification_algorithms)
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.crypto.signature_verification_algorithms.supported_schemes()
    }
}

pub fn config(print: [u8; 32]) -> ClientConfig {
    #[allow(deprecated)] // comme client.rs
    let crypto = Arc::new(ring::default_provider());
    ClientConfig::builder_with_provider(crypto.clone()).with_protocol_versions(&[&rustls::version::TLS13]).expect("TLS 1.3")
        .dangerous().with_custom_certificate_verifier(Arc::new(Pinned { print, crypto })).with_no_client_auth()
}
