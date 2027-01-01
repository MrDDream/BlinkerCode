//! Lien d'association affiché par BlinkerCode : adresse de la passerelle et secret à usage unique (jamais envoyé).
use std::net::{IpAddr, Ipv4Addr};

use url::{Host, Url};

use crate::LinkError;

#[derive(Clone)]
pub struct PairLink {
    /// Passerelle, ou première adresse d'administration.
    pub server: Url,
    pub secret: [u8; 20],
    pub desk: Option<Desk>,
}

/// Entrée d'administration d'un serveur : chiffrée, sur le réseau local, un VPN ou un tunnel.
#[derive(Clone)]
pub struct Desk {
    pub urls: Vec<Url>,
    pub print: [u8; 32],
    /// Passerelle du même serveur, joignable de partout, avec les droits d'un téléphone.
    pub gate: Option<Url>,
}

impl PairLink {
    pub fn parse(text: &str) -> Result<Self, LinkError> {
        let uri = Url::parse(text.trim()).map_err(|_| LinkError::Invalid)?;
        let desk = match uri.host_str() {
            Some("pair") => false,
            Some("desk") => true,
            _ => return Err(LinkError::Invalid),
        };
        if uri.scheme() != "blinkercode" { return Err(LinkError::Invalid); }
        let get = |k: &str| uri.query_pairs().find(|(n, _)| n == k).map(|(_, v)| v.into_owned()).unwrap_or_default();
        let secret = base32(&get("s")).and_then(|b| b.try_into().ok()).ok_or(LinkError::Invalid)?;
        if !desk && !get("fp").is_empty() { return Err(LinkError::Phone); }
        if !desk { return Ok(Self { server: parse_server(&get("url"))?, secret, desk: None }); }
        let urls = uri.query_pairs().filter(|(n, _)| n == "url").take(8).map(|(_, v)| parse_desk(&v)).collect::<Option<Vec<_>>>().ok_or(LinkError::Invalid)?;
        let print = parse_print(&get("fp")).ok_or(LinkError::Invalid)?;
        Ok(Self { server: urls.first().ok_or(LinkError::Invalid)?.clone(), secret, desk: Some(Desk { urls, print, gate: parse_server(&get("gate")).ok() }) })
    }

    /// Réseau local ou VPN, sans HTTPS : possible, mais à signaler.
    pub fn cleartext(&self) -> bool {
        self.shown().scheme() == "http"
    }

    /// Adresse à montrer : le domaine de la passerelle, plus parlant que l'adresse IP de l'entrée directe.
    pub fn shown(&self) -> &Url {
        self.desk.as_ref().and_then(|d| d.gate.as_ref()).unwrap_or(&self.server)
    }
}

/// Adresse de base du serveur. HTTP seulement sur un réseau privé.
pub fn parse_server(text: &str) -> Result<Url, LinkError> {
    let mut u = Url::parse(text.trim()).map_err(|_| LinkError::Invalid)?;
    let host = u.host().ok_or(LinkError::Invalid)?;
    match u.scheme() {
        "https" => {}
        "http" if private(&host) => {}
        "http" => return Err(LinkError::Cleartext),
        _ => return Err(LinkError::Invalid),
    }
    u.set_path("/");
    u.set_query(None);
    u.set_fragment(None);
    u.set_username("").and(u.set_password(None)).map_err(|()| LinkError::Invalid)?;
    Ok(u)
}

/// Adresse d'administration : toujours chiffrée, jamais une adresse d'Internet.
pub fn parse_desk(text: &str) -> Option<Url> {
    let u = parse_server(text).ok()?;
    let open = match u.host()? { Host::Domain(_) => true, ip => private(&ip) };
    (u.scheme() == "https" && open).then_some(u)
}

pub fn parse_print(hex: &str) -> Option<[u8; 32]> {
    if hex.len() != 64 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) { return None; }
    let v: Vec<u8> = (0..32).map(|i| u8::from_str_radix(&hex[2 * i..2 * i + 2], 16)).collect::<Result<_, _>>().ok()?;
    v.try_into().ok()
}

/// Réseau local ou VPN (NetBird, Tailscale) : HTTP y est acceptable.
fn private(host: &Host<&str>) -> bool {
    match host {
        Host::Ipv4(a) => private_v4(*a),
        Host::Ipv6(a) => match a.to_ipv4_mapped() {
            Some(v4) => private_v4(v4),
            None => a.is_loopback() || a.is_unique_local() || a.is_unicast_link_local(),
        },
        Host::Domain(d) => {
            let d = d.to_ascii_lowercase();
            let d = d.trim_end_matches('.');
            !d.contains('.') || [".local", ".lan", ".home.arpa", ".ts.net", ".netbird.cloud"].iter().any(|s| d.ends_with(s))
        }
    }
}

fn private_v4(a: Ipv4Addr) -> bool {
    let [x, y, ..] = a.octets();
    a.is_private() || a.is_loopback() || (x == 100 && (64..128).contains(&y))
}

pub fn is_private_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(a) => private(&Host::Ipv4(a)),
        IpAddr::V6(a) => private(&Host::Ipv6(a)),
    }
}

pub fn base32(text: &str) -> Option<Vec<u8>> {
    let (mut out, mut buffer, mut bits) = (Vec::new(), 0u32, 0);
    for c in text.trim_end_matches('=').bytes() {
        let v = match c.to_ascii_uppercase() {
            c @ b'A'..=b'Z' => c - b'A',
            c @ b'2'..=b'7' => c - b'2' + 26,
            _ => return None,
        };
        buffer = buffer << 5 | u32::from(v);
        bits += 5;
        if bits >= 8 {
            bits -= 8;
            out.push((buffer >> bits) as u8);
            buffer &= (1 << bits) - 1;
        }
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    const S: &str = "AAAQEAYEAUDAOCAJBIFQYDIOB4IBCEQT"; // 0, 1, 2 … 19

    #[test]
    fn link() {
        let l = PairLink::parse(&format!(" blinkercode://pair?url=https%3A%2F%2Fcode.example.com&s={S}\n")).unwrap();
        assert_eq!(l.server.as_str(), "https://code.example.com/");
        assert_eq!(l.secret.to_vec(), (0..20).collect::<Vec<u8>>());
        assert!(!l.cleartext());
        for bad in ["", "coucou", "https://code.example.com", &format!("blinkercode://pair?url=https://a.example&s={}", &S[1..]),
            &format!("blinkercode://autre?url=https://a.example&s={S}"), &format!("blinkercode://pair?url=ftp://a.example&s={S}"),
            &format!("blinkercode://pair?s={S}"), &format!("blinkercode://pair?url=file:///etc/passwd&s={S}")] {
            assert_eq!(PairLink::parse(bad).err(), Some(LinkError::Invalid), "{bad}");
        }
    }

    #[test]
    fn desk_link() {
        let fp = "ab".repeat(32);
        let l = PairLink::parse(&format!("blinkercode://desk?url=https%3A%2F%2F192.168.1.4%3A8787&url=https%3A%2F%2F100.64.0.2%3A8787&s={S}&fp={fp}")).unwrap();
        let d = l.desk.unwrap();
        assert_eq!((d.urls.len(), d.urls[1].as_str(), d.print), (2, "https://100.64.0.2:8787/", [0xab; 32]));
        assert_eq!((l.server.as_str(), d.gate), ("https://192.168.1.4:8787/", None));
        for (gate, shown) in [("https%3A%2F%2Fcode.example.com", "https://code.example.com/"), ("http%3A%2F%2Fcode.example.com", "https://192.168.1.4:8787/"), ("pirate", "https://192.168.1.4:8787/")] {
            let l = PairLink::parse(&format!("blinkercode://desk?gate={gate}&url=https%3A%2F%2F192.168.1.4%3A8787&s={S}&fp={fp}")).unwrap();
            assert_eq!((l.shown().as_str(), l.server.as_str()), (shown, "https://192.168.1.4:8787/"));
        }
        assert_eq!(PairLink::parse(&format!("blinkercode://pair?url=https%3A%2F%2F192.168.1.4%3A8787&s={S}&fp={fp}")).err(), Some(LinkError::Phone));
        for bad in [format!("url=http://192.168.1.4&s={S}&fp={fp}"), format!("url=https://8.8.8.8&s={S}&fp={fp}"), format!("s={S}&fp={fp}"), format!("url=https://192.168.1.4&s={S}"),
            format!("url=https://192.168.1.4&url=https://1.2.3.4&s={S}&fp={fp}"), format!("url=https://192.168.1.4&s={S}&fp={}", &fp[1..]), format!("url=https://192.168.1.4&s={S}&fp={}é", &fp[2..])] {
            assert_eq!(PairLink::parse(&format!("blinkercode://desk?{bad}")).err(), Some(LinkError::Invalid), "{bad}");
        }
    }

    #[test]
    fn http_only_on_private_networks() {
        for ok in ["http://192.168.1.4:8788", "http://10.0.0.1", "http://100.64.0.1:8788", "http://127.0.0.1", "http://serveur:8788", "http://nas.lan",
            "http://[fd00::1]:8788", "http://box.tail1234.ts.net", "https://1.2.3.4"] {
            assert!(parse_server(ok).is_ok(), "{ok}");
        }
        for no in ["http://1.2.3.4", "http://code.example.com", "http://100.128.0.1", "http://172.32.0.1", "http://[2001:db8::1]", "http://192.168.1.4.example.com",
            "http://faux-ts.net.example.com", "http://[::ffff:8.8.8.8]", "http://3232235777.example"] {
            assert_eq!(parse_server(no).err(), Some(LinkError::Cleartext), "{no}");
        }
        let clean = parse_server("https://moi:secret@code.example.com/chemin?x=1#y").unwrap();
        assert_eq!(clean.as_str(), "https://code.example.com/");
    }
}
