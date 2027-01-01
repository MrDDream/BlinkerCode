#!/usr/bin/env python3
"""Assemble l'interface du client de bureau dans dist/ : celle du web (static/), avec les fichiers de ui/ par-dessus.

    python3 tools/assemble.py [dossier]

Échoue si un module demande un nom qu'un autre ne donne plus : c'est ce qui casserait quand l'interface web change."""
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
STATIC = HERE.parent / "static"
UI = HERE / "ui"
ROOT = {"index.html", "app.js", "live.js", "desk.css", "desk-init.js", "quick.html", "quick.js", "talk.html", "talk.js"}  # à la racine ; les autres dans ui/
SKIP = {"sw.js", "offline.html", "apple-touch-icon.png", "icone-192.png", "icone-512.png", "icone-masquable-512.png"}  # propres au navigateur
# Fonctions que le web garde pour lui et dont le bureau se sert
EXPOSE = {"ui/common.js": ["feedHtml"]}
# Entrée envoie toujours : un PC a un clavier, même si Windows annonce un écran tactile
CHANGE = {# Recherche et raccourcis : les pages et les actions qui existent dans ce client
          "ui/palette.js": [("const SHORTCUTS = [", """const SHORTCUTS = [
  ['Ctrl N', t('Nouvelle conversation')],
  ['Ctrl K', t('Rechercher, aller n’importe où, lancer une action')],
  ['Ctrl J', t('Ouvrir ou fermer le panneau du projet')],
  [t('g puis a / p / s'), t('Accueil, Projets, Agents')],
  [t('g puis d / r'), t('Déploiements, Paramètres')],
  [t('Entrée'), t('Envoyer')],
  [t('Maj Entrée'), t('Aller à la ligne')],
  [t('Échap'), t('Fermer')],
  ['?', t('Afficher cette aide')],
];
const _WEB = ["""), ("s: '#/agents', t: '#/terminal', d: '#/deploiements', v: '#/serveur',", "s: '#/agents', d: '#/deploiements',"),
                            ("      ...THEMES.map(", "      { label: t('Comparaisons'), hint: t('Page'), icon: 'columns', run: go('#/comparaisons') },\n      { label: t('Résumé du jour'), hint: t('Page'), icon: 'calendar', run: go('#/resume') },\n      ...THEMES.map("),
                            ("import { liveAgents, NAV, projIndex } from './shell.js';", "import { liveAgents, navOf, pastHash, projIndex } from './shell.js';\nimport { can } from './rights.js';"),
                            ("const pages = NAV.filter(", "const pages = navOf().filter("),
                            ("t('Historique d’utilisation')", "t('Utilisation')"),
                            ("import { deployApp, launchClaude } from './launch.js';", "import { deployApp } from './launch.js';\nimport { startNew } from './desk-home.js';"),
                            ("run: () => launchClaude(p.slug, name, 'claude', true)", "run: () => startNew({ slug: p.slug, agent: 'claude' })"),
                            ("run: () => launchClaude(p.slug, name, a, true)", "run: () => startNew({ slug: p.slug, agent: a })"),
                            ("      out.push({ label: t('Confier une tâche à une IA · {name}', { name }), hint: aiAgents().map(agentShort).join(' / '), icon: 'task', run: go(`${h}/claude`) });\n", ""),
                            ("      if (p.app_id) out.push({ label: t('Logs", "      if (p.app_id && can('edit') && can('deploy')) out.push({ label: t('Logs"),
                            ("openTranscript(`/api/projects/${enc(c.slug)}`, c.id, c.agent)", "{ location.hash = pastHash(c); }"), ("import { claudeHash, openTranscript } from", "import { claudeHash } from")],
          "ui/settings-index.js": [("[...profile(), ...account(), ...server()]", "[...appItems(), ...(can('settings') ? [...account(), ...server()] : [])]"), ("import { STABS } from './settings.js';", "import { STABS } from './settings.js';\nimport { appItems } from './desk-find.js';\nimport { can } from './rights.js';"),
                                   (", [t('Clés d’accès'), 'passkey']", ""), (", [t('Connexion OIDC'), 'OpenID SSO']", "")],
          # Conversations passées : ouvertes dans la fenêtre ; une nouvelle part de l'accueil
          "ui/sessions.js": [("import { newAgent } from './launch.js';", "import { startNew } from './desk-home.js';"), ("free: () => newAgent(),", "free: () => startNew(),"), ("t('Ouvrir un agent')", "t('Nouvelle conversation')"),
                             ("openTranscript(`/api/projects/${enc(el.dataset.slug)}`, el.dataset.id, el.dataset.agent)", "{ location.hash = `#/conversation/${enc(el.dataset.slug)}/${enc(el.dataset.id)}?agent=${agentId(el.dataset.agent)}`; }")],
          # Section en plus dans la barre : les conversations passées
          "ui/custom.js": [("import { NAV, navId,", "import { navOf, navId,"), ("nav = new Map(NAV.map(", "nav = new Map(navOf().map("),
                           ("'s-quota': [t('Quotas utilisés'), 'chart'] };", "'s-past': [t('Conversations passées'), 'message'], 's-quota': [t('Quotas utilisés'), 'chart'] };")],
          # Jetons : la page du web, dont le titre devient celui d'une partie de la page (desk-usage.js)
          "ui/usage.js": [("export async function viewUsage(main) {", "export async function viewTokens(main) {"), ("${pageHeader(t('Utilisation'), t('Jetons", "${pageHeader(t('Historique des jetons'), t('Jetons")],
          # Un appareil sait si un outil de déploiement répond, pas lequel (shell.js)
          "ui/core.js": [("const DEPLOY_NAMES = { coolify: 'Coolify', dokploy: 'Dokploy' };", "const DEPLOY_NAMES = { coolify: 'Coolify', dokploy: 'Dokploy', autre: '' };")],
          # Images d'un document du projet : la route ouverte aux appareils
          "md.js": [("/download?inline=1&path=${encodeURIComponent(dec(out.join('/')))}", "/file?raw=1&path=${encodeURIComponent(dec(out.join('/')))}")],
          # Menu d'un projet : ni corbeille, ni nettoyage, ni terminal d'ici
          "ui/projects.js": [("{ label: openAiLabel(), icon: 'spark', run: () => openAi(p.slug, p.name) },", "{ label: t('Nouvelle conversation'), icon: 'plus', run: () => startNew({ slug: p.slug }) },"),
                             ("{ label: t('Déployer sur {tool}', { tool: DEPLOY.name }), icon: 'upload', run: () => deployApp(p.app_id, p.name).then(reload) }", "{ label: t('Déploiements'), icon: 'upload', run: () => p.app && appDialog(p.app, reload) }"),
                             ("    { label: t('Nettoyer…'), icon: 'broom',", "    can('edit') && { label: t('Nettoyer…'), icon: 'broom',"),
                             ("    { label: t('Supprimer le projet…'), icon: 'trash',", "    can('edit') && { label: t('Supprimer le projet…'), icon: 'trash',"),
                             ("import { norm } from './palette.js';", "import { norm } from './palette.js';\nimport { appDialog } from './desk-deploys.js';\nimport { startNew } from './desk-home.js';\nimport { can } from './rights.js';")],
          # Page complète d'un projet, quand ce PC peut le modifier : les conversations d'abord, l'aperçu du site et les versions du client
          "ui/project.js": [("await api('GET', `${P}/file?path=", "await api('GET', `${P}/file?full=1&path="),
                            ("const TABS = [['apercu', () => t('Aperçu'), 'eye'], ['claude', () => t('Agents'), 'spark'], ", "const TABS = [['talks', () => t('Conversations'), 'message'], "),
                            ("['git', () => 'Git', 'branch'], ", "['git', () => 'Git', 'branch'], ['site', () => t('Aperçu du site'), 'globe'], ['versions', () => t('Versions'), 'undo'], "),
                            ("TABS.some((t) => t[0] === tab) ? tab : 'apercu'", "TABS.some((x) => x[0] === tab) && (tab !== 'deploiement' || can('deploy')) ? tab : 'talks'"),
                            ("id !== 'deploiement' || DEPLOY.provider)", "id !== 'deploiement' || (DEPLOY.provider && can('deploy')))"),
                            ("  function setTab(tab) {\n    if (S.left) return;\n", "  function setTab(tab) {\n    if (S.left) return;\n    if (tab === 'claude') { location.hash = claudeHash(slug, S.br, S.agent); return; }\n"),
                            ("tab === 'claude' ? claudeHash(slug, S.br, S.agent) : `#/projets/${enc(slug)}/${tab}`", "`#/projets/${enc(slug)}${tab === 'talks' ? '' : `/${tab}`}`"),
                            ("    if (S.tab === 'apercu') drawOverview();\n", "    if (S.part) { S.part.stop?.(); S.part = null; }\n    if (S.tab === 'talks') drawTalks();\n    else if (S.tab === 'site' || S.tab === 'versions') { $('#pane').innerHTML = `<div class=\"part dpj-part\"></div>`; S.part = PARTS().find((x) => x[0] === S.tab)[3]($('#pane > .part'), slug, {}); }\n"),
                            ("  /* --- aperçu --- */\n", "  function drawTalks() { setHTML($('#pane'), `<div class=\"dpj-home\">${talksHtml(slug)}</div>`); }\n  const redo = () => { if (!S.left && S.tab === 'talks') drawTalks(); };\n  for (const n of ['desk-history', 'desk-projects']) document.addEventListener(n, redo);\n  onLeave(() => { S.part?.stop?.(); for (const n of ['desk-history', 'desk-projects']) document.removeEventListener(n, redo); });\n  /* --- aperçu --- */\n"),
                            ("`<button type=\"button\" class=\"btn icon\" data-act=\"site\" aria-label=\"${t('Voir le site')}\" title=\"${t('Voir le site')}\">${ic('globe', 20, 2)}</button>`", "`<button type=\"button\" class=\"btn icon\" data-act=\"new\" aria-label=\"${t('Nouvelle conversation')}\" title=\"${t('Nouvelle conversation')}\">${ic('plus', 20, 2)}</button>`"),
                            ("    site: () => { location.hash = `#/site/${enc(slug)}`; },\n", "    new: () => startNew({ slug }),\n    app: () => { const a = projIndex.get(slug)?.app; if (a) appDialog(a); },\n"),
                            ("      { label: S.drawer ?", "      can('terminal') && { label: S.drawer ?"),
                            ("      { label: t('Commandes favorites…'),", "      can('terminal') && { label: t('Commandes favorites…'),"),
                            ("(e.key === '`' || e.code === 'Backquote')) {", "(e.key === '`' || e.code === 'Backquote') && can('terminal')) {"),
                            ("i = '123456'.indexOf(ev.detail.key)", "i = '1234567'.indexOf(ev.detail.key)"),
                            ("  api('GET', '/api/forges').then(", "  if (can('settings')) api('GET', '/api/forges').then("),
                            ("import { settingsPart } from './project-settings.js';", "import { settingsPart } from './project-settings.js';\nimport { appDialog } from './desk-deploys.js';\nimport { startNew } from './desk-home.js';\nimport { PARTS } from './desk-parts.js';\nimport { talksHtml } from './desk-projects.js';\nimport { can } from './rights.js';\nimport { projIndex } from './shell.js';")],
          "ui/project-files.js": [("<iframe class=\"pdf\" title=\"${esc(S.sel)}\" src=\"${url}\"></iframe>", "<div class=\"empty\">${t('Pas d’aperçu pour ce type de fichier : télécharge-le pour l’ouvrir.')}</div>"),
                                  ("`${P}/tree?path=${enc(path)}`", "`${P}/tree?full=1&path=${enc(path)}`"), ("f = await api('GET', `${P}/file?path=${enc(path)}`)", "f = await api('GET', `${P}/file?full=1&path=${enc(path)}`)"),
                                  ("location.href = `${P}/download?path=${enc(S.sel)}`;", "saveUrl(`${P}/download?path=${enc(S.sel)}`, S.sel.split('/').pop()).then((r) => toast(t('{name} est dans tes Téléchargements', { name: r.name })), fail);"),
                                  ("import { copyText, menu } from './menus.js';", "import { copyText, menu } from './menus.js';\nimport { saveUrl } from './desk.js';")],
          "ui/pwa.js": [("if ('serviceWorker' in navigator && window.isSecureContext) {", "if (false) { // l'application n'a pas de page hors connexion à garder")],
          "ui/term.js": [("new EventSource(", "new Stream("), ("EventSource.CLOSED", "2"), ("import { api } from './core.js';", "import { api } from './core.js';\nimport { Stream } from './desk.js';")],
          # Réglages du serveur et compte : le titre et les onglets sont ceux de desk-admin.js. Sans ce qui n'a de sens que dans un navigateur
          "ui/settings.js": [("  drawBrowserNotif();\n  /* --- comptes Git --- */", "  $('#browser-notif').remove();\n  $('#oidc').remove();\n  /* --- comptes Git --- */"),
                             ("value=\"${esc(s.public_url || location.origin)}\" placeholder=\"${esc(location.origin)}\"", "value=\"${esc(s.public_url || '')}\" placeholder=\"https://\"")],
          "ui/backup.js": [("  const a = document.createElement('a');\n  a.href = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));\n  a.download = r.name;\n  a.click();\n  setTimeout(() => URL.revokeObjectURL(a.href), 10000);\n", "  saveBytes(r.name, bytes).then((x) => toast(t('{name} est dans tes Téléchargements', { name: x.name })), fail);\n"),
                           ("import { confirmFields, formDialog } from './dialogs.js';", "import { confirmFields, formDialog } from './dialogs.js';\nimport { saveBytes } from './desk.js';"),
                           ("    toast(t('Sauvegarde téléchargée'));\n", "")],
          "ui/points.js": [("export async function pointsDialog(slug, branch, done = () => {}) {", "export async function pointsDialog(slug, branch, done = () => {}, first = '') {"),
                           ("  list();\n  d.showModal();", "  list();\n  if (first && data.points.some((p) => p.id === first)) await detail(first);\n  d.showModal();")],
          # Une commande planifiée ne se crée ni ne se modifie d'un appareil : le terminal lui reste fermé
          "ui/account.js": [("      <nav class=\"stabs\" aria-label=\"${t('Mon compte')}\">${[[", "      ${false && [["), ("</a>`).join('')}</nav>\n      <div class=\"spanes\">", "</a>`).join('') || ''}\n      <div class=\"spanes\">"),
                            ("        <section class=\"card form-section\"><h2>${t('Application web')}</h2><div id=\"pwa-box\" class=\"pwa-box\"></div></section>` : `", "        ` : `"),
                            ("        <section class=\"card form-section\" id=\"pkeys\"></section>\n", "")],
          "ui/schedules.js": [("import { loadProjIndex, projIndex } from './shell.js';", "import { loadProjIndex, projIndex } from './shell.js';\nimport { can } from './rights.js';"), ("const kinds = [['prompt', t('Consigne à un agent'), 'spark'], ['command', t('Commande'), 'term']];", "const kinds = can('terminal') ? [['prompt', t('Consigne à un agent'), 'spark'], ['command', t('Commande'), 'term']] : [];"),
                              ("async function scheduleDialog(x, done) {", "async function scheduleDialog(x, done) {\n  if (x?.kind === 'command' && !can('terminal')) { toast(t('Une commande planifiée ne se modifie que dans l’interface web.'), true); return; }"),
                              ("t('Une consigne ou une commande lancée à l’heure dite, sur un projet ou au global.')", "t('Une consigne donnée à une IA à l’heure dite, sur un projet ou au global.')")],
          # Résumé du jour : ses réglages s'ouvrent ici, une conversation s'ouvre dans la fenêtre, et « Résumer maintenant » reste au web
          "ui/digest.js": [("set: () => { setSettingsTab('notif'); try { localStorage.setItem('blinkercode.stab', 'notif'); } catch (_) { /* rien */ } },", """set: (_el, e) => {
      e.preventDefault();
      const d = document.createElement('dialog');
      d.innerHTML = `<div class="stack" style="gap:16px"><div data-box></div><div class="row" style="justify-content:flex-end"><button type="button" class="btn" data-x>${t('Fermer')}</button></div></div>`;
      d.onclick = (x) => { if (x.target === d || x.target.closest('[data-x], a')) d.close(); };
      d.addEventListener('close', async () => { d.remove(); try { r = await api('GET', '/api/digest'); if (!isStale(gen)) draw(); } catch (_) { /* au prochain passage */ } });
      document.body.append(d);
      d.showModal();
      bindDigest($('[data-box]', d));
    },"""),
                           ("openTranscript(`/api/projects/${enc(slug)}`, id, agent);", "location.hash = `#/conversation/${enc(slug)}/${enc(id)}?agent=${agent || 'claude'}`;"),
                           ("x.kind === 'schedule' ? '#/planifiees' : '#/serveur'", "x.kind === 'schedule' ? '#/planifiees' : '#/'")],
          "ui/home.js": [(" && matchMedia('(pointer: fine)').matches;", ";")],
          # D'un appareil, le serveur prend des listes entières, pas « pin » ou « snippet » : relues juste avant d'être changées
          "ui/personal.js": [("return apply(await api('PUT', '/api/personal', patch));", "if (patch.home || patch.side) return keep(patch); return apply(await api('PUT', '/api/personal', whole(await api('GET', '/api/personal'), patch)));"),
                             ("?.on ?? id !== 'agents';", "?.on ?? true;"),
                             ("  P = { side: [], ...d };", "  P = { side: [], ...d, ...layout(d) };"),
                             ("let ready = null;", """let ready = null;
// Accueil et barre latérale : ceux du web au départ, puis rangés pour ce PC (le serveur ne laisse pas un appareil changer ceux du web)
const mine = (k) => { try { const l = JSON.parse(localStorage.getItem(`blinkercode.desk.${k}`)); return Array.isArray(l) ? l.filter((b) => typeof b?.id === 'string') : null; } catch (_) { return null; } };
const layout = (d) => {
  const out = {};
  for (const k of ['home', 'side']) {
    const web = [...(d[k] || []).map((b) => (k === 'side' && b.id === 'agents' ? { ...b, on: true } : b)), ...(k === 'side' ? [{ id: 's-past', on: true }] : [])], l = mine(k);
    out[k] = l ? [...l.filter((b) => web.some((w) => w.id === b.id)), ...web.filter((w) => !l.some((b) => b.id === w.id))] : web;
  }
  return out;
};
const keep = (x) => {
  for (const k of ['home', 'side']) if (x[k]) { try { localStorage.setItem(`blinkercode.desk.${k}`, JSON.stringify(x[k])); } catch (_) { /* jusqu'à la fermeture */ } }
  return apply({ ...P, ...x });
};
const whole = (now, x) => {
  const other = (y) => now.pins.filter((p) => p.agent !== y.agent || p.id !== y.id);
  if (x.pin) return { pins: [...other(x.pin), x.pin] };
  if (x.unpin) return { pins: other(x.unpin) };
  if (x.snippet !== undefined) return { snippets: [...now.snippets, x.snippet] };
  return x.forget !== undefined ? { snippets: now.snippets.filter((s) => s !== x.forget) } : x;
};""")]}
# Réglages du serveur : une page à part de ceux de l'application
MOVED = ("#/parametres", "#/parametres/serveur")
IMPORT = re.compile(r"^\s*(?:import|export)\s*(?:\{([^}]*)\}\s*from\s*)?'(\.[^']+)'", re.M)
STR = re.compile(r"""\bt[p]?\(\s*(?:[\w.]+\s*,\s*)?'((?:[^'\\]|\\.)*)'(?:\s*,\s*'((?:[^'\\]|\\.)*)')?""")


def exports(text):
    out = set(re.findall(r"^export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+([\w$]+)", text, re.M))
    for m in re.findall(r"^export\s+(?:const|let)\s+([^;]+);", text, re.M):
        out |= set(re.findall(r"(?:^|,\s*)([\w$]+)\s*=", m))
    for m in re.findall(r"^export\s*\{([^}]*)\}", text, re.M):
        out |= {x.split(" as ")[-1].strip() for x in m.split(",") if x.strip()}
    return out


def assemble(out):
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(STATIC, out, ignore=lambda _d, names: [n for n in names if n in SKIP])
    for f in UI.iterdir():
        if f.name != "en.json":
            shutil.copyfile(f, out / f.name if f.name in ROOT else out / "ui" / f.name)
    for name, funcs in EXPOSE.items():
        f = out / name
        text = f.read_text()
        for x in funcs:
            assert re.search(rf"^(?:async )?function {x}\b", text, re.M), f"{name} : {x} a disparu"
        f.write_text(text + f"\nexport {{ {', '.join(funcs)} }};\n")
    for name, changes in CHANGE.items():
        f = out / name
        text = f.read_text()
        for a, b in changes:
            assert text.count(a) == 1, f"{name} : « {a} » a changé"
            text = text.replace(a, b)
        f.write_text(text)
    for f in (out / "ui").glob("*.js"):
        if not (UI / f.name).exists():
            f.write_text(f.read_text().replace(*MOVED))
    # Textes propres au bureau, à côté de ceux du web
    f = out / "locales" / "en.json"
    words, own = json.loads(f.read_text()), json.loads((UI / "en.json").read_text())
    bad = [f"en.json : « {k} » existe déjà dans l'interface web" for k in own if k in words]
    f.write_text(json.dumps({**words, **own}, ensure_ascii=False, sort_keys=True, indent=1) + "\n")
    used = set()
    for text in [f.read_text() for f in UI.glob("*.js")] + [b for changes in CHANGE.values() for _a, b in changes]:
        for m in STR.finditer(text):
            used |= {re.sub(r"\\(.)", r"\1", x) for x in m.groups() if x}
    bad += [f"sans traduction : « {k} »" for k in sorted(used) if k not in words and k not in own]
    bad += [f"traduction inutile : « {k} »" for k in own if k not in used]
    # Seuls les modules atteints depuis une des pages partent dans l'application
    todo, seen = [out / "app.js", out / "quick.js", out / "talk.js"], set()
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        text = f.read_text()
        for names, path in IMPORT.findall(text) + [("", p) for p in re.findall(r"import\('(\.[^']+)'\)", text)]:
            dep = (f.parent / path).resolve()
            if not dep.is_file():
                bad.append(f"{f.relative_to(out)} : {path} introuvable")
                continue
            have = exports(dep.read_text())
            bad += [f"{f.relative_to(out)} : {dep.name} ne donne pas « {n} »" for n in (x.split(" as ")[0].strip() for x in names.split(",")) if n and n not in have]
            todo.append(dep)
    for f in [*out.glob("*.js"), *(out / "ui").glob("*.js")]:
        if f not in seen and f.name not in ("theme-init.js", "desk-init.js"):
            f.unlink()
    return bad, seen


if __name__ == "__main__":
    dest = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "dist"
    problems, modules = assemble(dest)
    print("\n".join(problems) or f"dist : {len(modules)} modules, {sum(f.stat().st_size for f in dest.rglob('*') if f.is_file()) // 1024} Ko")
    sys.exit(bool(problems))
