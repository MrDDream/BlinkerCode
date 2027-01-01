//! Noyau du client de bureau de BlinkerCode, sans fenêtre : association, sessions signées, requêtes, direct, alertes.
//! Le même dialogue que l'application Android (android/…/data/Api.kt) ; la référence est `blinkercode/devices.py`.
pub mod alerts;
pub mod bridge;
pub mod client;
pub mod identity;
pub mod link;
pub mod live;
mod pin;
pub mod routes;
pub mod save;
pub mod site;
pub mod store;
pub mod term;
pub mod tunnel;
pub mod update;

use std::fmt;

/// `Status.gone` : BlinkerCode a prouvé qu'il a retiré ou refusé cet appareil.
#[derive(Debug, Clone)]
pub enum Error {
    /// Serveur injoignable, ou connexion coupée. Le texte dit pourquoi, sans l'adresse.
    Net(String),
    Status { code: u16, message: String, gone: bool },
    /// Aucun serveur associé.
    Unpaired,
    /// Associé, mais pas encore validé dans BlinkerCode.
    Pending,
    /// Route que la passerelle n'ouvre pas : elle ne part même pas.
    Closed,
    Link(LinkError),
    /// Clé de l'appareil illisible ou refusée par le système.
    Key(String),
    /// Le tunnel SSH ne s'ouvre pas.
    Ssh(tunnel::Stop),
    /// Windows a refusé, avec sa raison.
    Host(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LinkError {
    /// Pas un lien d'association de BlinkerCode.
    Invalid,
    /// HTTP vers une adresse d'Internet : tout serait lisible en route.
    Cleartext,
    /// Lien d'un téléphone, par l'entrée directe : un PC a le sien.
    Phone,
}

pub type Result<T> = std::result::Result<T, Error>;

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Net(why) => write!(f, "net: {why}"),
            Error::Status { code, message, .. } => write!(f, "HTTP {code}: {message}"),
            Error::Unpaired => f.write_str("unpaired"),
            Error::Pending => f.write_str("pending"),
            Error::Closed => f.write_str("closed route"),
            Error::Link(e) => write!(f, "link: {e:?}"),
            Error::Key(why) => write!(f, "key: {why}"),
            // Sans le texte de ssh : il contient l'adresse du serveur, et ceci peut finir dans un diagnostic partagé
            Error::Ssh(s) => write!(f, "ssh: {}", s.kind),
            Error::Host(why) => write!(f, "host: {why}"),
        }
    }
}

impl std::error::Error for Error {}

/// Erreur réseau sans l'adresse du serveur : ce texte peut finir dans un diagnostic partagé.
impl From<reqwest::Error> for Error {
    fn from(e: reqwest::Error) -> Self {
        let e = e.without_url();
        let kind = if e.is_timeout() { "timeout" } else if e.is_connect() { "connect" } else { "transfer" };
        let mut last: &dyn std::error::Error = &e;
        while let Some(next) = last.source() {
            last = next;
        }
        Error::Net(format!("{kind}: {last}"))
    }
}
