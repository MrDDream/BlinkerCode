//! Serveur loué en ligne, sans VPN : le client ouvre lui-même un tunnel avec le programme `ssh` du système, puis parle à l'entrée
//! d'administration par là, avec le même certificat vérifié et les mêmes signatures. Aucun terminal : `ssh` pose ses questions
//! (empreinte du serveur, mot de passe) en lançant ce programme-ci, qui les rapporte à l'application ouverte (`helper`).
use std::collections::{HashSet, VecDeque};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde::{Deserialize, Serialize};
use tokio::io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader};
use tokio::net::{TcpListener, TcpStream};
use tokio::process::{Child, Command};
use tokio::time::{Instant, sleep, sleep_until, timeout};

use crate::identity::{hex, random};
use crate::{Error, Result};

const ASK: &str = "BLINKERCODE_ASK";
const LIMIT: Duration = Duration::from_secs(40);
const AGAIN: Duration = Duration::from_secs(5);

/// Par où passer. Rien de secret, sauf `kept` : mot de passe SSH chiffré par le système, si la personne a voulu le retenir.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Default)]
#[serde(default)]
pub struct Ssh {
    pub host: String,
    pub user: String,
    pub port: u16,
    /// Clé privée choisie ; vide : celles que `ssh` trouve tout seul.
    pub key: String,
    /// Port de BlinkerCode sur le serveur.
    pub remote: u16,
    pub kept: String,
}

impl Ssh {
    /// Rien ici ne doit pouvoir passer pour une option de `ssh`.
    pub fn new(host: &str, user: &str, port: u16, key: &str) -> Option<Self> {
        let plain = |s: &str, more: &str, max| !s.is_empty() && s.len() <= max && !s.starts_with('-') && s.chars().all(|c| c.is_ascii_alphanumeric() || more.contains(c));
        let host = host.strip_prefix('[').and_then(|h| h.strip_suffix(']')).unwrap_or(host);
        let fine = plain(host, ".:_-", 253) && plain(user, "._-", 64) && port > 0
            && (key.is_empty() || (Path::new(key).is_absolute() && !key.chars().any(|c| c.is_control() || "%\"$".contains(c))));
        fine.then(|| Self { host: host.into(), user: user.into(), port, key: key.into(), ..Default::default() })
    }
}

/// Pourquoi le tunnel n'est pas ouvert. `text` : ce qu'il faut montrer à la personne.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Stop { pub kind: &'static str, pub text: String }

impl Stop {
    fn new(kind: &'static str, text: impl Into<String>) -> Self { Self { kind, text: text.into() } }
    /// Inutile, et risqué, de réessayer sans la personne : un serveur bannit vite une adresse qui insiste.
    pub fn blocks(&self) -> bool { self.kind != "net" }
}

impl From<Stop> for Error {
    fn from(s: Stop) -> Self { Error::Ssh(s) }
}

/// Jamais l'un pour l'autre : la phrase secrète de la clé ne doit pas partir au serveur comme un mot de passe.
#[derive(Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Secret { pub password: String, pub passphrase: String }

impl Secret {
    pub fn is_empty(&self) -> bool { self.password.is_empty() && self.passphrase.is_empty() }
}

/// Réponses de la personne aux questions de `ssh`.
#[derive(Clone, Default)]
pub struct Answers {
    pub secret: Secret,
    /// Réponse à une autre question (code à usage unique).
    pub code: Option<String>,
    /// Empreinte du serveur que la personne vient de vérifier.
    pub accept: Option<String>,
}

pub struct Open {
    pub port: u16,
    child: Child,
    said: Arc<Mutex<VecDeque<String>>>,
    /// Ferme `ssh` avec l'application, même si elle s'arrête brutalement.
    #[cfg(windows)]
    _job: Option<job::Job>,
}

impl Open {
    /// Le serveur SSH a refusé de relier au port de BlinkerCode, ou rien n'y écoute.
    pub fn denied(&self) -> Option<Stop> {
        self.said.lock().expect("messages").iter().rev().find(|l| l.contains("open failed")).map(|l| Stop::new("forward", l.rsplit("open failed: ").next().unwrap_or(l)))
    }
    fn alive(&mut self) -> bool { matches!(self.child.try_wait(), Ok(None)) }
}

#[derive(Default)]
pub struct Tunnel {
    open: tokio::sync::Mutex<Option<Open>>,
    stop: Mutex<Option<(Stop, Instant)>>,
    /// Gardé tant que l'application tourne, pour rouvrir après une coupure.
    secret: Mutex<Secret>,
}

impl Tunnel {
    /// Port local du tunnel, rouvert s'il est tombé. `kept` : mot de passe retenu sur ce PC.
    pub async fn port(&self, cfg: &Ssh, kept: impl FnOnce() -> Option<Secret>) -> Result<u16> {
        let mut open = self.open.lock().await;
        if let Some(o) = open.as_mut() && o.alive() { return Ok(o.port); }
        *open = None;
        if let Some((s, at)) = &*self.stop.lock().expect("arrêt") && (s.blocks() || at.elapsed() < AGAIN) { return Err(s.clone().into()); }
        let known = self.secret.lock().expect("secret").clone();
        let secret = if known.is_empty() { kept().unwrap_or_default() } else { known };
        match start(cfg, &Answers { secret, ..Default::default() }).await {
            Ok(o) => { let port = o.port; *open = Some(o); self.blocked(None); Ok(port) }
            Err(e) => { if let Error::Ssh(s) = &e { self.blocked(Some(s.clone())); } Err(e) }
        }
    }

    /// Tunnel ouvert par la personne : remplace celui d'avant.
    pub async fn adopt(&self, new: Open, secret: Secret) {
        *self.open.lock().await = Some(new);
        *self.secret.lock().expect("secret") = secret;
        self.blocked(None);
    }

    pub async fn close(&self) {
        *self.open.lock().await = None;
        *self.secret.lock().expect("secret") = Secret::default();
        self.blocked(None);
    }

    pub fn blocked(&self, s: Option<Stop>) {
        *self.stop.lock().expect("arrêt") = s.map(|s| (s, Instant::now()));
    }

    pub fn stop(&self) -> Option<Stop> {
        self.stop.lock().expect("arrêt").as_ref().map(|(s, _)| s.clone())
    }

    pub fn known(&self) -> Option<Secret> {
        Some(self.secret.lock().expect("secret").clone()).filter(|s| !s.is_empty())
    }

    pub fn is_open(&self) -> bool {
        self.open.try_lock().is_ok_and(|mut o| o.as_mut().is_some_and(Open::alive))
    }

    pub async fn denied(&self) -> Option<Stop> {
        self.open.lock().await.as_ref().and_then(Open::denied)
    }
}

/// `ssh` du système, par son chemin complet : jamais un autre programme du même nom.
fn program() -> Option<PathBuf> {
    let p = if cfg!(windows) { PathBuf::from(std::env::var_os("SystemRoot")?).join("System32/OpenSSH/ssh.exe") } else { PathBuf::from("/usr/bin/ssh") };
    p.is_file().then_some(p)
}

pub async fn start(cfg: &Ssh, a: &Answers) -> Result<Open> {
    let io = |e: std::io::Error| Error::from(Stop::new("net", e.kind().to_string()));
    let program = program().ok_or_else(|| Stop::new("missing", ""))?;
    if !cfg.key.is_empty() && !Path::new(&cfg.key).is_file() { return Err(Stop::new("key", cfg.key.clone()).into()); }
    let asked = TcpListener::bind(("127.0.0.1", 0)).await.map_err(io)?;
    let token = hex(&random::<16>());
    let port = std::net::TcpListener::bind(("127.0.0.1", 0)).and_then(|l| l.local_addr()).map_err(io)?.port();
    let mut c = Command::new(program);
    c.args(["-N", "-T", "-a", "-x", "-L", &format!("127.0.0.1:{port}:127.0.0.1:{}", cfg.remote), "-p", &cfg.port.to_string(), "-l", &cfg.user]);
    // Passent avant la configuration SSH de la personne, dont le reste (alias, rebond, clés) sert normalement
    for o in ["ExitOnForwardFailure=yes", "StrictHostKeyChecking=ask", "NumberOfPasswordPrompts=1", "ConnectTimeout=12", "ConnectionAttempts=1", "ServerAliveInterval=15",
        "ServerAliveCountMax=3", "ControlMaster=no", "ControlPath=none", "PermitLocalCommand=no", "BatchMode=no", "LogLevel=INFO"] {
        c.args(["-o", o]);
    }
    if !cfg.key.is_empty() { c.args(["-i", &cfg.key, "-o", "IdentitiesOnly=yes"]); }
    c.args(["--", &cfg.host]);
    c.env("SSH_ASKPASS", std::env::current_exe().map_err(io)?).env("SSH_ASKPASS_REQUIRE", "force").env(ASK, format!("{}:{token}", asked.local_addr().map_err(io)?.port()));
    if std::env::var_os("DISPLAY").is_none() { c.env("DISPLAY", ":0"); } // les versions d'avant 8.4 ne demandent rien sans lui
    c.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::piped()).kill_on_drop(true);
    #[cfg(windows)]
    c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW : pas de console noire
    let mut child = c.spawn().map_err(io)?;
    #[cfg(windows)]
    let _job = child.raw_handle().and_then(job::Job::holding);
    let said = Arc::new(Mutex::new(VecDeque::new()));
    let (err, to) = (child.stderr.take().expect("stderr"), said.clone());
    let reading = tokio::spawn(async move {
        let mut lines = BufReader::new(err).split(b'\n');
        while let Ok(Some(l)) = lines.next_segment().await {
            let mut all = to.lock().expect("messages");
            if all.len() >= 40 { all.pop_front(); }
            all.push_back(String::from_utf8_lossy(&l).trim().chars().take(300).collect());
        }
    });
    let (end, mut done, mut next) = (Instant::now() + LIMIT, HashSet::new(), Duration::from_millis(300));
    loop {
        tokio::select! {
            q = asked.accept() => {
                let Ok((mut s, _)) = q else { continue };
                let Some(prompt) = heard(&mut s, &token).await else { continue };
                // Refusé ou sans réponse : `ssh` s'arrête ici, sans essai de plus chez le serveur
                let answer = reply(&prompt, a, &mut done)?;
                let _ = s.write_all(format!("+{answer}").as_bytes()).await;
                let _ = s.shutdown().await;
            }
            _ = child.wait() => {
                let _ = timeout(Duration::from_secs(1), reading).await;
                let lines: Vec<String> = said.lock().expect("messages").iter().cloned().collect();
                return Err(ended(&lines).into());
            }
            () = sleep(next) => {
                next = Duration::from_millis(150);
                // `ssh` n'écoute qu'une fois la personne reconnue par le serveur
                if TcpStream::connect(("127.0.0.1", port)).await.is_ok() && matches!(child.try_wait(), Ok(None)) {
                    return Ok(Open { port, child, said, #[cfg(windows)] _job });
                }
            }
            () = sleep_until(end) => return Err(Stop::new("net", "timeout").into()),
        }
    }
}

/// Question posée par `ssh`, seulement si elle vient bien du programme lancé par nous.
async fn heard(s: &mut TcpStream, token: &str) -> Option<String> {
    let mut all = Vec::new();
    timeout(Duration::from_secs(3), s.take(8192).read_to_end(&mut all)).await.ok()?.ok()?;
    let text = String::from_utf8_lossy(&all);
    let (t, prompt) = text.split_once('\n')?;
    (t == token).then(|| prompt.trim().to_owned())
}

fn reply(prompt: &str, a: &Answers, done: &mut HashSet<String>) -> std::result::Result<String, Stop> {
    let low = prompt.to_lowercase();
    if low.contains("authenticity of host") {
        let print = prompt.split(|c: char| c.is_whitespace()).find(|w| w.starts_with("SHA256:")).unwrap_or_default().trim_end_matches('.');
        let kind = prompt.split(" key fingerprint").next().and_then(|p| p.split_whitespace().last()).unwrap_or_default();
        return if !print.is_empty() && a.accept.as_deref() == Some(print) { Ok("yes".into()) } else { Err(Stop::new("host", format!("{kind} {print}"))) };
    }
    // Les questions du serveur commencent par « (utilisateur@serveur) » : celle-ci ne peut venir que de `ssh` lui-même
    let (kind, answer) = if low.starts_with("enter passphrase for key") { ("passphrase", Some(&a.secret.passphrase)) }
        else if low.contains("password") { ("password", Some(&a.secret.password)) } else { ("code", a.code.as_ref()) };
    let Some(answer) = answer.filter(|x| !x.is_empty()) else { return Err(Stop::new(kind, prompt.chars().take(200).collect::<String>())) };
    // Redemandé : la réponse était fausse
    if !done.insert(if kind == "passphrase" { low } else { kind.into() }) { return Err(Stop::new("refused", "")); }
    Ok(answer.clone())
}

fn ended(lines: &[String]) -> Stop {
    let has = |w: &str| lines.iter().any(|l| l.contains(w));
    if has("HOST IDENTIFICATION HAS CHANGED") { return Stop::new("changed", lines.iter().find(|l| l.starts_with("SHA256:")).map(|l| l.trim_end_matches('.')).unwrap_or_default()); }
    if has("Permission denied") || has("Too many authentication failures") { return Stop::new("refused", ""); }
    let last = lines.iter().rev().find(|l| !l.is_empty()).cloned().unwrap_or_default();
    Stop::new(if has("Bad configuration option") || has("Bad owner or permissions") || has("UNPROTECTED PRIVATE KEY") { "config" } else { "net" }, last)
}

/// Lancé par `ssh` avec sa question : la rapporte à l'application ouverte, puis écrit la réponse. À appeler avant toute autre chose.
pub fn helper() -> Option<i32> {
    let at = std::env::var(ASK).ok()?;
    let ask = || -> Option<String> {
        let (port, token) = at.split_once(':')?;
        let mut s = std::net::TcpStream::connect(("127.0.0.1", port.parse::<u16>().ok()?)).ok()?;
        s.write_all(format!("{token}\n{}", std::env::args().nth(1).unwrap_or_default()).as_bytes()).ok()?;
        s.shutdown(std::net::Shutdown::Write).ok()?;
        let mut answer = String::new();
        s.read_to_string(&mut answer).ok()?;
        answer.strip_prefix('+').map(str::to_owned)
    };
    Some(match ask() {
        Some(a) => i32::from(writeln!(std::io::stdout(), "{a}").is_err()),
        None => 1,
    })
}

#[cfg(windows)]
mod job {
    use std::os::windows::io::RawHandle;
    use windows::Win32::Foundation::{CloseHandle, HANDLE};
    use windows::Win32::System::JobObjects::*;

    /// Groupe de processus que Windows arrête dès que l'application n'existe plus.
    pub struct Job(HANDLE);
    unsafe impl Send for Job {}
    unsafe impl Sync for Job {}
    impl Drop for Job {
        fn drop(&mut self) { unsafe { let _ = CloseHandle(self.0); } }
    }
    impl Job {
        pub fn holding(child: RawHandle) -> Option<Self> {
            unsafe {
                let job = Self(CreateJobObjectW(None, None).ok()?);
                let mut info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                SetInformationJobObject(job.0, JobObjectExtendedLimitInformation, (&raw const info).cast(), size_of_val(&info) as u32).ok()?;
                AssignProcessToJobObject(job.0, HANDLE(child)).ok()?;
                Some(job)
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn never_an_option() {
        for (h, u, k) in [("-oProxyCommand=x", "alex", ""), ("srv", "-l", ""), ("a b", "alex", ""), ("srv;id", "alex", ""), ("", "alex", ""), ("srv", "", ""), ("srv", "a@b", ""), ("srv", "alex", "cle"), ("srv", "alex", "/a%h")] {
            assert!(Ssh::new(h, u, 22, k).is_none(), "{h} {u} {k}");
        }
        assert!(Ssh::new("srv", "alex", 0, "").is_none());
        for h in ["203.0.113.7", "vps.example.org", "[2001:db8::1]", "mon-alias"] { assert!(Ssh::new(h, "alex", 22, "").is_some(), "{h}"); }
    }

    #[test]
    fn prompts() {
        let host = "The authenticity of host '[h]:22 ([1.2.3.4]:22)' can't be established.\nED25519 key fingerprint is SHA256:abc+/D.\nThis key is not known by any other names.\nAre you sure you want to continue connecting (yes/no/[fingerprint])?";
        let mut done = HashSet::new();
        let a = |s: Option<&str>, c: Option<&str>, h: Option<&str>| Answers { secret: Secret { password: s.unwrap_or_default().into(), passphrase: s.map(|s| format!("cle-{s}")).unwrap_or_default() }, code: c.map(Into::into), accept: h.map(Into::into) };
        assert_eq!(reply(host, &a(None, None, None), &mut done), Err(Stop::new("host", "ED25519 SHA256:abc+/D")));
        assert_eq!(reply(host, &a(None, None, Some("SHA256:autre")), &mut done).unwrap_err().kind, "host");
        assert_eq!(reply(host, &a(None, None, Some("SHA256:abc+/D")), &mut done).unwrap(), "yes");
        assert_eq!(reply("(alex@h) Password: ", &a(None, None, None), &mut done).unwrap_err().kind, "password");
        assert_eq!(reply("(alex@h) Password: ", &a(Some("x"), None, None), &mut done).unwrap(), "x");
        assert_eq!(reply("alex@h's password: ", &a(Some("x"), None, None), &mut done).unwrap_err().kind, "refused");
        assert_eq!(reply("(alex@h) Verification code: ", &a(Some("x"), None, None), &mut done).unwrap_err().kind, "code");
        assert_eq!(reply("Enter passphrase for key '/k': ", &a(Some("x"), None, None), &mut done).unwrap(), "cle-x");
        // Un serveur qui imite la question de la clé n'obtient pas sa phrase secrète
        assert_eq!(reply("(alex@h) Enter passphrase for key '/k': ", &a(Some("x"), None, None), &mut done).unwrap_err().kind, "code");
        assert_eq!(reply("alex@h's password: ", &Answers { secret: Secret { passphrase: "x".into(), ..Default::default() }, ..Default::default() }, &mut HashSet::new()).unwrap_err().kind, "password");
    }
}
