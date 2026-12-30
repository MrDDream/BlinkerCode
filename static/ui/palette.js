// Palette Ctrl K et raccourcis clavier.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, ago, api, applyTheme, DEPLOY, enc, ic, THEMES } from './core.js';
import { AGENT_IDS } from './names.js';
import { agentId, agentLogo, agentOn, agentReposOf, agentShort, aiAgents, claudeOn, isOther, loadAgents } from './agents.js';
import { liveAgents, NAV, projIndex } from './shell.js';
import { closePop } from './menus.js';
import { deployApp, launchClaude } from './launch.js';
import { claudeHash, openTranscript } from './common.js';
import { settingItems } from './settings-index.js';

/* ------------------------------------------------------------ palette Ctrl K */
export const norm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
// Filtres rapides, dans l'ordre d'affichage des groupes ; « page » n'a pas de filtre à lui
const GROUPS = () => [['live', t('En cours'), 'spark'], ['past', t('Conversations'), 'message'], ['proj', t('Projets'), 'folder'], ['page', t('Pages et actions')], ['set', t('Paramètres'), 'sliders']];
const MOST = { live: 5, past: 4, proj: 6, page: 9, set: 5 };  // par groupe, sans filtre
export async function openPalette() {
  if ($('#palette')) return;
  closePop();
  const d = document.createElement('dialog'), groups = GROUPS(), kinds = [['', t('Tout')], ...groups.filter((g) => g[2])];
  d.id = 'palette';
  d.className = 'palette';
  d.innerHTML = `<div class="pal-in">${ic('search', 18)}<input id="pal-q" role="combobox" aria-expanded="true" aria-autocomplete="list" placeholder="${t('Rechercher une conversation, un projet, un réglage')}" autocomplete="off" aria-label="${t('Rechercher')}" aria-controls="pal-list"></div>
    <div class="pal-kinds" role="group" aria-label="${t('Filtrer')}">${kinds.map(([k, l, i]) => `<button type="button" tabindex="-1" data-k="${k}" aria-pressed="${!k}">${i ? ic(i, 16, 2) : ''}${l}</button>`).join('')}</div>
    <ul id="pal-list" role="listbox" aria-label="${t('Résultats')}"></ul>
    <div class="pal-foot small muted"><span><kbd>↑</kbd><kbd>↓</kbd> ${t('choisir')}</span><span><kbd>Tab</kbd> ${t('changer de filtre')}</span><span><kbd>${t('Entrée')}</kbd> ${t('valider')}</span><span><kbd>${t('Échap')}</kbd> ${t('fermer')}</span></div>`;
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  d.showModal();
  let projects = [], past = [], items = [], sel = 0, kind = '';
  const go = (h) => () => { location.hash = h; };
  const openPast = (c) => openTranscript(`/api/projects/${enc(c.slug)}`, c.id, c.agent);
  const pages = NAV.filter(([href]) => href !== '#/deploiements' || DEPLOY.provider).map(([href, icon, label]) => ({ label, hint: t('Page'), icon, run: go(href), base: true }))
    .concat([
      { label: t('Nouveau projet'), hint: t('Action'), icon: 'plus', run: go('#/nouveau'), base: true },
      { label: t('Historique d’utilisation'), hint: t('Page'), icon: 'chart', run: go('#/utilisation') },
      { label: t('Raccourcis clavier'), hint: t('Aide'), icon: 'keyboard', run: showShortcuts },
      ...THEMES.map(([id, l]) => ({ label: t('Thème : {name}', { name: l }), hint: t('Action'), icon: 'eye', run: () => applyTheme(id) })),
    ]).map((x) => ({ ...x, group: 'page' }));
  const settings = settingItems();
  const build = () => {
    const out = [], live = liveAgents(), open = new Set(live.map((a) => `${a.agent} ${a.id || ''}`));
    for (const a of live) out.push({ label: a.name, sub: a.text, hint: a.project || projIndex.get(a.slug)?.name || a.slug, more: agentShort(a.agent), pic: agentLogo(a.agent, 18), dot: a.dot, group: 'live', run: go(a.href), base: true });
    for (const c of past) if (!open.has(`${agentId(c.agent)} ${c.id}`)) out.push({ id: c.id, label: c.title, sub: ago(c.mtime), hint: c.project, more: agentShort(c.agent), pic: agentLogo(c.agent, 18), group: 'past', run: () => openPast(c), base: true });
    const from = out.length;
    for (const p of projects) {
      const h = `#/projets/${enc(p.slug)}`;
      const name = p.name;
      out.push({ label: name, hint: t('Projet'), icon: 'folder', run: go(h), base: true });
      // Une entrée par IA installée (ou déjà ouverte) : sa session, sinon son lancement
      const open = agentReposOf(p.slug).filter((r) => !r.branch).map((r) => r.agent);
      if (p.claude.running || open.includes('claude')) out.push({ label: t('Session Claude · {name}', { name }), hint: 'Claude', icon: 'spark', run: go(open.includes('claude') ? claudeHash(p.slug, null, 'claude') : `${h}/claude`) });
      else if (claudeOn()) out.push({ label: t('Lancer Claude sur {name}', { name }), hint: 'Claude', icon: 'spark', run: () => launchClaude(p.slug, name, 'claude', true) });
      for (const a of AGENT_IDS.filter(isOther)) {
        const agent = agentShort(a);
        if (open.includes(a)) out.push({ label: t('Session {agent} · {name}', { agent, name }), hint: agent, icon: 'term', run: go(claudeHash(p.slug, null, a)) });
        else if (agentOn(a)) out.push({ label: t('Lancer {agent} sur {name}', { agent, name }), hint: agent, icon: 'term', run: () => launchClaude(p.slug, name, a, true) });
      }
      out.push({ label: t('Fichiers de {name}', { name }), hint: t('Fichiers'), icon: 'file', run: go(`${h}/fichiers`) });
      out.push({ label: t('Confier une tâche à une IA · {name}', { name }), hint: aiAgents().map(agentShort).join(' / '), icon: 'task', run: go(`${h}/claude`) });
      if (p.app_id) out.push({ label: t('Logs et variables de {name}', { name }), hint: DEPLOY.name, icon: 'upload', run: go(`${h}/deploiement`) });
      if (p.git?.changes) out.push({ label: t('Valider les modifications de {name}', { name }), hint: 'Git', icon: 'branch', run: go(`${h}/git`) });
      if (p.app_id) out.push({ label: t('Déployer {name}', { name }), hint: DEPLOY.name, icon: 'upload', run: () => deployApp(p.app_id, name) });
    }
    for (const x of out.slice(from)) x.group = 'proj';
    return out.concat(pages, settings);
  };
  const list = $('#pal-list', d), inp = $('#pal-q', d);
  // Messages des conversations : cherchés sur le serveur, après une courte pause dans la frappe
  let said = [], saidFor = '', wait = 0;
  const lookup = () => {
    const q = inp.value.trim();
    clearTimeout(wait);
    if (q.length < 3) { said = []; saidFor = ''; return; }
    wait = setTimeout(async () => {
      try {
        const r = await api('GET', `/api/search?q=${enc(q)}`);
        if (!d.open || inp.value.trim() !== q) return;
        said = r.found; saidFor = q; draw();
      } catch (_) { /* titres seulement */ }
    }, 350);
  };
  // Le mieux placé : le titre commence par ce qui est tapé, puis un de ses mots, puis le reste
  const rank = (it, q) => { const l = norm(it.label); return l.startsWith(q) ? 0 : l.includes(` ${q}`) ? 1 : 2; };
  const draw = () => {
    const q = norm(inp.value).trim(), words = q.split(/\s+/).filter(Boolean);
    let all = build().filter((it) => !kind || it.group === kind);
    if (words.length) all = all.filter((it) => words.every((w) => norm(`${it.label} ${it.hint} ${it.more || ''}`).includes(w))).map((it) => [rank(it, q), it]).sort((a, b) => a[0] - b[0]).map(([r, it]) => ({ ...it, r }));
    else if (kind !== 'set') all = all.filter((it) => it.base);
    else all = all.map((it) => ({ ...it }));
    if (saidFor && inp.value.trim().startsWith(saidFor) && (!kind || kind === 'past')) {
      const had = new Set(all.map((it) => it.id));
      all = all.concat(said.filter((c) => !had.has(c.id)).map((c) => ({ label: c.title, sub: c.snippet, hint: c.project, pic: agentLogo(c.agent, 18), group: 'past', r: 2, run: () => openPast(c) })));
    }
    const shown = groups.map(([g, l]) => [l, all.filter((it) => it.group === g).slice(0, kind ? 60 : words.length || g !== 'set' ? MOST[g] + (g === 'past' && words.length ? 4 : 0) : 0)]).filter((x) => x[1].length);
    if (words.length) shown.sort((a, b) => Math.min(...a[1].map((x) => x.r)) - Math.min(...b[1].map((x) => x.r)));
    items = shown.flatMap((x) => x[1]);
    sel = Math.min(sel, Math.max(0, items.length - 1));
    let i = 0;
    list.innerHTML = items.length
      ? shown.map(([l, rows]) => `${kind ? '' : `<li class="pal-h" role="presentation">${l}</li>`}${rows.map((it) => `<li role="option" id="pal-${i}" aria-selected="${i === sel}" data-i="${i++}">${it.pic || ic(it.icon, 18, 2)}<span class="grow two"><span class="ellipsis">${esc(it.label)}</span>${it.sub ? `<span class="small muted ellipsis">${it.dot ? `<span class="dot ${it.dot}"></span> ` : ''}${esc(it.sub)}</span>` : ''}</span><span class="small muted pal-hint ellipsis">${esc(it.hint)}</span></li>`).join('')}`).join('')
      : `<li class="muted" aria-disabled="true">${kind === 'live' && !words.length ? t('Aucun agent ouvert.') : t('Aucun résultat')}</li>`;
    inp.setAttribute('aria-activedescendant', items.length ? `pal-${sel}` : '');
    if (sel) $('[aria-selected=true]', list)?.scrollIntoView({ block: 'nearest' }); else list.scrollTop = 0;
  };
  const run = (i) => { const it = items[i]; if (!it) return; d.close(); it.run(); };
  const pick = (k) => {
    kind = k; sel = 0;
    for (const b of d.querySelectorAll('[data-k]')) b.setAttribute('aria-pressed', String(b.dataset.k === k));
    $(`[data-k="${k}"]`, d).scrollIntoView({ block: 'nearest', inline: 'nearest' });
    draw(); inp.focus();
  };
  inp.oninput = () => { sel = 0; draw(); lookup(); };
  inp.onkeydown = (e) => {
    const n = Math.max(items.length, 1);
    if (e.key === 'ArrowDown') { e.preventDefault(); sel = (sel + 1) % n; draw(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); sel = (sel - 1 + n) % n; draw(); }
    else if (e.key === 'Enter') { e.preventDefault(); run(sel); }
    else if (e.key === 'Tab') { e.preventDefault(); const at = kinds.findIndex((k) => k[0] === kind); pick(kinds[(at + (e.shiftKey ? kinds.length - 1 : 1)) % kinds.length][0]); }
  };
  list.onclick = (e) => { const li = e.target.closest('[data-i]'); if (li) run(+li.dataset.i); };
  $('.pal-kinds', d).onclick = (e) => { const b = e.target.closest('[data-k]'); if (b) pick(b.dataset.k); };
  draw();
  inp.focus();
  const got = (p, set) => p.then((r) => { set(r); if (d.open) draw(); }, () => { /* le reste de la liste sert quand même */ });
  got(Promise.all([api('GET', '/api/projects'), loadAgents()]), ([r]) => { projects = r; });
  got(api('GET', '/api/claude/history?limit=60'), (r) => { past = r.filter((c) => c.prompts > 0); });
}
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && $('#main') && !e.target.closest?.('.xterm') && !document.querySelector('dialog[open]')) {
    e.preventDefault();
    openPalette();
  }
});

/* ------------------------------------------------------------ raccourcis clavier */
const GO = { a: '#/', p: '#/projets', s: '#/agents', t: '#/terminal', d: '#/deploiements', v: '#/serveur', r: '#/parametres' };
const SHORTCUTS = [
  ['Ctrl K', t('Rechercher, aller n’importe où, lancer une action')],
  [t('g puis a / p / s / t'), t('Accueil, Projets, Agents, Terminal')],
  [t('g puis d / v / r'), t('Déploiements, Serveur, Paramètres')],
  [t('1 à 6'), t('Onglets d’un projet (Aperçu, Agents, Fichiers, Git, Déploiement, Réglages)')],
  ['Ctrl P', t('Ouvrir un fichier du projet par son nom')],
  [t('Ctrl Maj F'), t('Rechercher dans tout le projet')],
  ['Ctrl `', t('Ouvrir ou fermer le terminal du projet')],
  ['Ctrl S', t('Enregistrer le fichier (dans l’éditeur)')],
  ['Ctrl F · Ctrl H', t('Chercher · remplacer dans le fichier ouvert')],
  ['?', t('Afficher cette aide')],
];
export function showShortcuts() {
  if ($('#shortcuts')) return;
  const d = document.createElement('dialog');
  d.id = 'shortcuts';
  d.innerHTML = `<form method="dialog"><h2>${t('Raccourcis clavier')}</h2>
    <table class="table keys">${SHORTCUTS.map(([k, txt]) => `<tr><td class="nowrap">${k.split(' ').map((x) => (/^(puis|à|then|to|·|\/)$/.test(x) ? ` ${x} ` : `<kbd>${esc(x)}</kbd>`)).join('')}</td><td>${esc(txt)}</td></tr>`).join('')}</table>
    <div class="row" style="justify-content:flex-end"><button class="btn primary">${t('Fermer')}</button></div></form>`;
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.showModal();
}
let gAt = 0;
const typing = (t) => t?.closest?.('input, textarea, select, [contenteditable], .xterm, .cm-editor');
document.addEventListener('keydown', (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || typing(e.target) || document.querySelector('dialog[open]') || !$('#main')) return;
  if (e.key === '?') { e.preventDefault(); showShortcuts(); return; }
  if (gAt && Date.now() - gAt < 1200) {
    gAt = 0;
    if (GO[e.key]) { e.preventDefault(); location.hash = GO[e.key]; }
    return;
  }
  if (e.key === 'g') { gAt = Date.now(); return; }
  document.dispatchEvent(new CustomEvent('blinkercode-key', { detail: e }));
});
