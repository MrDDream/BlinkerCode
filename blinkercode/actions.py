"""Résumé d'une action d'agent (outil) : nature, fichiers touchés, lignes ajoutées et retirées, intention.

Les trois agents nomment leurs outils différemment ; l'interface web et l'application regroupent les actions
d'après `kind` : edit, create, run, read, search, web, agent, other."""
import difflib
import re

from .i18n import _

KINDS = {
    "edit": {"edit", "multiedit", "notebookedit", "replace_file_content", "multi_replace_file_content", "edit_file", "apply_patch"},
    "create": {"write", "write_file", "write_to_file"},
    "run": {"bash", "bashoutput", "run_command", "exec", "exec_command", "shell", "local_shell_call", "command_status"},
    "read": {"read", "read_file", "view_file", "notebookread", "view_image"},
    "search": {"grep", "glob", "ls", "list_dir", "grep_search", "find_by_name", "codebase_search", "toolsearch"},
    "web": {"webfetch", "websearch", "search_web", "read_url_content", "web_search"},
    "agent": {"task", "agent"},
}
_BY_NAME = {n: k for k, names in KINDS.items() for n in names}
PATH_KEYS = ("file_path", "notebook_path", "targetfile", "absolutepath", "path", "file")
PATCH_FILE_RE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+)$", re.M)


def title(name):
    """Nom d'une action ; celles qui n'ont ni fichier ni commande à montrer auraient sinon un nom technique."""
    names = {"ExitPlanMode": _("Proposition d'un plan"), "EnterPlanMode": _("Passage en mode plan"), "AskUserQuestion": _("Question posée"),
             "ToolSearch": _("Recherche d'un outil")}
    return names.get(name) or name or ""


def kind_of(name):
    return _BY_NAME.get(str(name or "").lower(), "other")


def _lines(text):
    return len(str(text or "").splitlines())


def _diff(old, new):
    a, b = str(old or "").splitlines(), str(new or "").splitlines()
    if len(a) + len(b) > 1500:  # très gros remplacement : estimation, sans comparer ligne à ligne
        return len(b), len(a)
    add = dele = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            dele, add = dele + i2 - i1, add + j2 - j1
    return add, dele


def patch(text):
    """(fichiers, lignes ajoutées, retirées) d'un patch ou d'un diff unifié."""
    text = str(text or "")
    add = sum(1 for ln in text.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    dele = sum(1 for ln in text.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    return [m.group(2).strip() for m in PATCH_FILE_RE.finditer(text)], add, dele


def describe(name, inp):
    """{"kind", "add", "del", "desc", "paths"} ; les champs vides sont omis. (« files » désigne déjà, dans un message,
    les fichiers joints.)"""
    kind = kind_of(name)
    low = {str(k).lower(): v for k, v in inp.items()} if isinstance(inp, dict) else {}
    out = {"kind": kind}
    add = dele = 0
    files = [str(low[k]) for k in PATH_KEYS if isinstance(low.get(k), str) and low[k]][:1]
    if kind == "create":
        add = _lines(low.get("content") or low.get("codecontent"))
    elif kind == "edit":
        text = low.get("input") or low.get("patch")
        if isinstance(text, str) and "***" in text:
            files, add, dele = patch(text)
        else:
            pairs = low.get("edits") or low.get("replacementchunks")
            for p in pairs if isinstance(pairs, list) else [low]:
                p = {str(k).lower(): v for k, v in p.items()} if isinstance(p, dict) else {}
                a, d = _diff(p.get("old_string") or p.get("targetcontent"),
                             p.get("new_string") or p.get("replacementcontent") or p.get("new_source"))
                add, dele = add + a, dele + d
    if kind in ("edit", "create") and files:
        out["paths"] = [f[:400] for f in files[:20]]
    if add:
        out["add"] = add
    if dele:
        out["del"] = dele
    desc = low.get("description") or low.get("toolsummary") or low.get("toolaction")
    if isinstance(desc, str) and desc.strip():
        out["desc"] = desc.strip().replace("\n", " ")[:160]
    return out
