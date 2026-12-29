"""Ce que l'application et le web montrent d'une question lue au terminal : le plan à approuver, et les choix en français.

Seul l'affichage change : la réponse est toujours vérifiée sur le texte d'origine du terminal (chat.answer). Une phrase
inconnue reste telle quelle, on ne devine pas le sens d'un choix. Les agents écrivent en anglais : rien à traduire dans
cette langue, d'où l'absence de _() pour elles."""
import hashlib
import re
from pathlib import Path

from . import config
from .i18n import _, lang

PLAN_ASK = "Would you like to proceed?"
# Dernière ligne du plan : « ctrl+g to edit in Vim · ~/.claude/plans/mon-plan.md · esc to cancel », début du chemin coupé (« …plan.md ») si le terminal est étroit
PLAN_PATH_RE = re.compile(r"· (~/|/|…)(\S*\.md)\b")
CHANGE_RE = re.compile(r"Tell Claude what to change|No, keep planning")
MAX_PLAN = 200_000
KEYS_RE = re.compile(r"\s*\((?:shift\+tab|esc|[a-z])\)$")  # raccourci clavier rappelé après un choix


# Marques qui cachent ou inversent du texte : une commande à approuver ne doit pas se lire autrement qu'elle ne s'exécute.
# Les lettres liées par U+200C / U+200D (emojis, persan…) ne changent pas : seules celles collées à du texte latin sont montrées.
HIDDEN_RE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\u2800\u3164\ufeff\uffa0\U000e0000-\U000e01ef]|(?<=[ -~])(?<![#*0-9])[\ufe00-\ufe0f]|(?<=[ -~])[\u200c\u200d]|[\u200c\u200d](?=[ -~])")


def visible(text):
    """Texte où chaque caractère invisible est écrit : ⟨U+202E⟩."""
    return HIDDEN_RE.sub(lambda m: f"⟨U+{ord(m[0]):04X}⟩", text or "")


def partial():
    return _("Une partie de la question n'est pas visible ici : réponds dans le terminal.")


def _folder():
    return config.HOME / ".claude" / "plans"


def is_plan(agent, menu):
    # Question entière : dans une autre, la commande à approuver est au-dessus et pourrait citer cette phrase
    return bool(agent == "claude" and menu and menu["question"] == PLAN_ASK)


def plan_file(sid, screen):
    """Fichier du plan affiché, dans le dossier des plans de Claude et nulle part ailleurs. La conversation contient
    aussi un texte du plan, mais parfois celui d'avant la dernière modification : on ne s'y fie pas."""
    try:
        base = _folder().resolve()
        files = [f for f in base.glob("*.md") if f.is_file() and f.resolve().parent == base]
    except OSError:
        return None
    seen = PLAN_PATH_RE.findall("\n".join((screen or "").rstrip().splitlines()[-4:]))
    if seen:
        start, rest = seen[-1]
        if start != "…":  # ~/.claude peut être un lien vers un autre dossier
            path = Path("/" if start == "/" else config.HOME) / rest
            return next((f for f in files if f.name == path.name), None) if path.parent.resolve() == base else None
        found = [f for f in files if len(rest) >= 8 and f.name.endswith(rest.rsplit("/", 1)[-1])]
    else:
        found = [f for f in files if len(sid or "") >= 8 and f.name.endswith(f"-{sid}.md")]
    return found[0] if len(found) == 1 else None


def plan(sid, screen, menu):
    """{"text", "change"} : le plan entier (vide s'il n'a pas pu être lu) et le choix qui sert à demander autre chose."""
    f, text = plan_file(sid, screen), ""
    try:
        if f and f.stat().st_size <= MAX_PLAN:  # jamais un plan coupé présenté comme entier
            text = f.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        pass
    return {"text": visible(text), "change": next((i for i, o in enumerate(menu["options"]) if CHANGE_RE.fullmatch(o)), -1)}


def shown(agent, menu, sid="", screen=""):
    """Menu à présenter. Un plan modifié change d'identifiant : on n'approuve pas celui qu'on n'a pas vu."""
    if not menu:
        return menu
    if menu["question"].startswith("…"):  # incomplète : rien à valider à l'aveugle
        return dict(menu, question=f"{visible(question(menu['question']))}\n\n{partial()}", options=[])
    out = dict(menu, question=visible(question(menu["question"])), options=[visible(option(o)) for o in menu["options"]])
    if is_plan(agent, menu):
        out["plan"] = plan(sid, screen, menu)
        out["id"] = hashlib.sha256(f"{menu['id']}\0{out['plan']['text']}".encode()).hexdigest()[:16]
        if lang() == "fr" and out["plan"]["change"] >= 0:
            out["options"][out["plan"]["change"]] = "Continuer la planification"
    return out


_WHO = r"(Claude|Codex|Antigravity|Gemini)"
_ALWAYS = r"Yes, and always allow (?:in this conversation )?"
_QUESTIONS = [(re.compile(a), b) for a, b in (
    (r"(?:Do you want to|Would you like to) (?:proceed|continue)\?", "Veux-tu continuer ?"),
    (r"Do you want to create (.+)\?", r"Créer \1 ?"),
    (r"Do you want to overwrite (.+)\?", r"Remplacer \1 ?"),
    (r"Do you want to make this edit to (.+)\?", r"Modifier \1 ?"),
    (r"Do you want to allow Claude to fetch this content\?", "Autoriser Claude à lire cette page ?"),
    (r"(?:Do you want to allow|Allow) this connection\?", "Autoriser cette connexion ?"),
    (r"Do you want to approve network access to (.+)\?", r"Autoriser l'accès réseau à \1 ?"),
    (r"Would you like to run the following command\?", "Lancer cette commande ?"),
    (r"Would you like to make the following edits\?", "Faire ces modifications ?"),
    (r"Would you like to grant these permissions\?", "Accorder ces autorisations ?"),
    (r"Run this command\?", "Lancer cette commande ?"),
    (r"Accept this file edit\?", "Accepter cette modification ?"),
    (r"Allow calling this tool\?", "Autoriser cet outil ?"),
    (r"Trust this folder\?", "Faire confiance à ce dossier ?"),
    (r"Do you trust the contents of this project\?", "Fais-tu confiance au contenu de ce projet ?"),
    (r"Files here can run code without asking\.(?: Learn more)?", "Les fichiers de ce dossier pourront lancer du code sans demander."),
    (r"Bash command", "Commande Bash"), (r"Edit file", "Modification d'un fichier"), (r"Create file", "Création d'un fichier"),
    (r"Overwrite file", "Remplacement d'un fichier"),
)]
_OPTIONS = [(re.compile(a), b) for a, b in (
    (r"Yes", "Oui"), (r"No", "Non"), (r"Yes, (?:proceed|continue)", "Oui, continuer"),
    # Plan
    (r"Yes, and use auto mode", "Approuver et passer en mode Auto"),
    (r"Yes, (?:and )?auto-accept edits", "Approuver et accepter les modifications"),
    (r"Yes, (?:and )?manually approve edits", "Approuver et valider chaque modification"),
    (r"Yes, clear context(?: \((\d+)% used\))? and use auto mode", "Approuver, vider le contexte et passer en mode Auto"),
    (r"Yes, clear context(?: \((\d+)% used\))? and auto-accept edits", "Approuver, vider le contexte et accepter les modifications"),
    (r"Tell Claude what to change", "Dire à Claude quoi changer"), (r"No, keep planning", "Non, continuer la planification"),
    # Commandes et fichiers
    (r"Yes, and switch to auto mode(?: · auto mode handles these prompts for you)?", "Oui, et passer en mode Auto, qui répondra à ces demandes à ta place"),
    (r"Yes, and switch to accept edits \(auto-approve file edits and common file commands\) for this session",
     "Oui, et accepter les modifications et les commandes courantes sur les fichiers pendant cette session"),
    (r"Yes, allow all edits during this session", "Oui, et accepter toutes les modifications pendant cette session"),
    (r"Yes, and don't ask again for this command in this session", "Oui, et ne plus demander pour cette commande pendant cette session"),
    (r"Yes, and don't ask again for these files", "Oui, et ne plus demander pour ces fichiers"),
    (r"Yes, and don't ask again for this tool in this project", "Oui, et ne plus demander pour cet outil dans ce projet"),
    (r"Yes, and don't ask again for commands that start with (.+)", r"Oui, et ne plus demander pour les commandes qui commencent par \1"),
    (r"Yes, and don't ask again for (.+) commands in (.+)", r"Oui, et ne plus demander pour les commandes \1 dans \2"),
    (r"Yes, and don't ask again for (.+) commands", r"Oui, et ne plus demander pour les commandes \1"),
    (r"Yes, and don't ask again", "Oui, et ne plus demander"),
    (_ALWAYS + r"for commands that start with (.+?)(?: \(Persist to (.+)\))?", "Oui, et toujours autoriser les commandes qui commencent par {0}{1}"),
    (r"Yes, (?:just this once|allow once)", "Oui, cette fois seulement"),
    (r"Yes, (?:allow )?for this session", "Oui, pendant cette session"),
    (r"Yes, allow for this conversation", "Oui, pendant cette conversation"),
    (r"Yes, allow for this task", "Oui, pendant cette tâche"),
    (r"Yes, (?:allow (?:access|creation|tool call)|grant permission)", "Oui, autoriser"),
    (r"Yes, accept this change", "Oui, accepter cette modification"), (r"No, reject this change", "Non, refuser cette modification"),
    (r"No, (?:deny|deny access|deny creation|deny tool call|deny permission)", "Non, refuser"),
    (r"No, continue without (?:running it|permissions)", "Non, continuer sans"),
    (r"No, and tell " + _WHO + r" what to do differently", r"Non, et dire à \1 quoi faire autrement"),
    # Confiance
    (r"Yes, I trust this folder", "Oui, je fais confiance à ce dossier"), (r"No, exit", "Non, quitter"),
)]


def _translate(text, table):
    for rx, fr in table:
        m = rx.fullmatch(text)
        if m and "{0}" in fr:
            return fr.format(m[1], f" (enregistré dans {m[2]})" if m[2] else "")
        if m:
            return m.expand(fr)
    return None


def option(text):
    """Choix en français s'il est connu, sinon tel quel."""
    return (_translate(KEYS_RE.sub("", text).strip().replace("’", "'"), _OPTIONS) or text) if lang() == "fr" else text


def question(text):
    """Question en français. Seules les lignes de l'agent sont traduites : au milieu, c'est la commande ou le fichier."""
    if lang() != "fr" or not text:
        return text
    lines = text.split("\n")
    own = range(len(lines)) if lines[0] == "Trust this folder?" else {0, 1, len(lines) - 1}
    return "\n".join((_translate(x, _QUESTIONS) or x) if i in own else x for i, x in enumerate(lines))
