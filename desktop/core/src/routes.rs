//! Routes que la passerelle mobile ouvre (copie de `blinkercode/mobile_routes.py`, comparée par tools/essai_noyau.py).
//! Le serveur décide de toute façon ; ce filtre évite d'envoyer une demande perdue d'avance.
use std::sync::LazyLock;

use regex::Regex;

const P: &str = r"/api/projects/[A-Za-z0-9][A-Za-z0-9._-]*";

/// (méthode, chemin). `{P}` : un projet.
pub const API: &[(&str, &str)] = &[
    ("GET", r"/api/(?:projects|agents|events|alerts|delegations|search|app)"),
    ("(?:GET|PUT)", r"/api/me(?:/avatar)?"),
    ("DELETE", r"/api/me/avatar"),
    ("POST", r"/api/projects"),
    ("GET", r"/api/claude/history"),
    ("GET", r"/api/app/(?:apk|windows|windows/exe|linux/(?:deb|rpm)(?:/file)?)"),
    ("GET", r"{P}/git(?:/diff)?"),
    ("POST", r"{P}/git/(?:commit|suggest)"),
    ("GET", r"/api/deploy/(?:apps|deployments)"),
    ("GET", r"/api/deploy/apps/[\w-]+/(?:deployments|logs)"),
    ("POST", r"/api/deploy/deploy"),
    ("POST", r"/api/deploy/apps/[\w-]+/restart"),
    ("GET", r"/api/agents/[a-z]+/usage"),
    ("GET", r"/api/usage/history"),
    ("GET", r"/api/tasks/[0-9]{10}-[a-z0-9]{6}"),
    ("(?:GET|POST)", r"/api/(?:skills|schedules)"),
    ("(?:PUT|DELETE)", r"/api/skills/[a-z0-9-]{1,64}"),
    ("POST", r"/api/skills/import"),
    ("(?:PATCH|DELETE)", r"/api/schedules/[0-9a-f]{12}"),
    ("POST", r"/api/schedules/[0-9a-f]{12}/run"),
    ("GET", r"{P}/agents/history/[\w-]+"),
    ("GET", r"{P}/icon"),
    ("GET", r"{P}/chat"),
    ("GET", r"{P}/chat/files?"),
    ("GET", r"{P}/chat/commands"),
    ("POST", r"{P}/chat/(?:answer|form|send|model|title)"),
    ("GET", r"{P}/claude/repo"),
    ("POST", r"{P}/claude/repo/(?:open|send|resume|kill)"),
    ("POST", r"{P}/attachments"),
    ("(?:GET|PUT|DELETE)", r"/api/attachments/[0-9a-f]{16}"),
    ("POST", r"{P}/delegations"),
    ("(?:GET|PUT)", r"/api/personal"),
    ("(?:GET|PUT)", r"/api/digest"),
    ("POST", r"{P}/chat/handover"),
    ("GET", r"{P}/points"),
    ("(?:GET|POST)", r"{P}/points/\d{13}"),
    ("GET", r"/api/versus"),
    ("POST", r"{P}/versus"),
    ("(?:GET|DELETE)", r"/api/versus/[0-9a-f]{10}"),
    ("GET", r"/api/versus/[0-9a-f]{10}/diff"),
    ("POST", r"/api/versus/[0-9a-f]{10}/keep"),
    ("GET", r"{P}/(?:tree|file)"),
    ("(?:GET|POST)", r"{P}/site"),
    ("GET", r"{P}/site/page"),
    ("(?:POST|DELETE)", r"{P}/site/server"),
    ("POST", r"/api/delegations/[0-9a-f]{16}/(?:approve|refuse|stop)"),
];

static RX: LazyLock<Vec<(Regex, Regex)>> = LazyLock::new(|| {
    let full = |s: &str| Regex::new(&format!("^(?:{})$", s.replace("{P}", P))).expect("route");
    API.iter().map(|(m, p)| (full(m), full(p))).collect()
});

pub fn allowed(method: &str, path: &str) -> bool {
    RX.iter().any(|(m, p)| m.is_match(method) && p.is_match(path))
}

/// Le serveur peut y passer du temps (IA, Git, outil de déploiement) : un peu moins que la passerelle.
pub fn slow(method: &str, path: &str) -> bool {
    path == "/api/search" || path.ends_with("/site/page")
        || (method == "POST" && (path == "/api/projects" || path == "/api/deploy/deploy"
            || ["/restart", "/git/commit", "/git/suggest", "/chat/handover", "/versus", "/keep"].iter().any(|s| path.ends_with(s))
            || path.contains("/points/")))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn same_as_the_gateway() {
        for (m, p) in [("GET", "/api/projects"), ("GET", "/api/projects/mon.projet-1/chat"), ("POST", "/api/projects/a/chat/send"), ("PUT", "/api/personal"),
            ("DELETE", "/api/attachments/0123456789abcdef")] {
            assert!(allowed(m, p), "{m} {p}");
        }
        for (m, p) in [("PUT", "/api/settings"), ("GET", "/api/settings"), ("POST", "/api/term"), ("DELETE", "/api/projects/a"), ("PUT", "/api/projects/a/file"),
            ("GET", "/api/projects/../settings"), ("GET", "/api/projects/a/chat\n"), ("GET", "/api/projects\n"), ("GET", "/m/api/projects"), ("get", "/api/projects"),
            ("GET", "/api/projects/.git/chat"), ("GET", "/api/projects/a%2f/chat")] {
            assert!(!allowed(m, p), "{m} {p:?}");
        }
    }
}
