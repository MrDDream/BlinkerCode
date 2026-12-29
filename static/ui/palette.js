// Palette Ctrl K et raccourcis clavier.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, api, applyTheme, DEPLOY, enc, ic, THEMES } from './core.js';
import { AGENT_IDS } from './names.js';
import { agentOn, agentReposOf, agentShort, aiAgents, claudeOn, isOther, loadAgents } from './agents.js';
import { NAV } from './shell.js';
import { closePop } from './menus.js';
import { deployApp, launchClaude } from './launch.js';
import { claudeHash, openTranscript } from './common.js';

/* ------------------------------------------------------------ palette Ctrl K */
export const norm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
export async function openPalette() {
  if ($('#palette')) return;
  closePop();
  const d = document.createElement('dialog');
  d.id = 'palette';
  d.className = 'palette';
  d.innerHTML = `<div class="pal-in">${ic('search', 18)}<input id="pal-q" placeholder="${t('Rechercher un projet, une page, une action')}" autocomplete="off" aria-label="${t('Commande')}" aria-controls="pal-list"></div>
    <ul id="pal-list" role="listbox" aria-label="${t('Résultats')}"></ul>
    <div class="pal-foot small muted"><span><kbd>↑</kbd><kbd>↓</kbd> ${t('choisir')}</span><span><kbd>${t('Entrée')}</kbd> ${t('valider')}</span><span><kbd>${t('Échap')}</kbd> ${t('fermer')}</span></div>`;
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  d.showModal();
  let projects = [], items = [], sel = 0;
  const go = (h) => () => { location.hash = h; };
  const pages = NAV.filter(([href]) => href !== '#/deploiements' || DEPLOY.provider).map(([href, icon, label]) => ({ label, hint: t('Page'), icon, run: go(href), base: true }))
    .concat([
      { label: t('Nouveau projet'), hint: t('Action'), icon: 'plus', run: go('#/nouveau'), base: true },
      { label: t('Historique d’utilisation'), hint: t('Page'), icon: 'chart', run: go('#/utilisation') },
      { label: t('Raccourcis clavier'), hint: t('Aide'), icon: 'keyboard', run: showShortcuts },
      ...THEMES.map(([id, l]) => ({ label: t('Thème : {name}', { name: l }), hint: t('Mon compte'), icon: 'eye', run: () => applyTheme(id) })),
      { label: t('Profil'), hint: t('Mon compte'), icon: 'edit', run: go('#/compte/profil') },
      { label: t('Connexion et sécurité'), hint: t('Mon compte'), icon: 'shield', run: go('#/compte/securite') },
      { label: t('Appareils'), hint: t('Mon compte'), icon: 'phone', run: go('#/compte/appareils') },
    ]);
  const build = () => {
    const out = [];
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
    return out.concat(pages);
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
        said = r.found.slice(0, 8); saidFor = q; draw();
      } catch (_) { /* pages et projets seulement */ }
    }, 350);
  };
  const draw = () => {
    const words = norm(inp.value).split(/\s+/).filter(Boolean);
    const all = build();
    items = (words.length ? all.filter((it) => words.every((w) => norm(`${it.label} ${it.hint}`).includes(w))) : all.filter((it) => it.base)).slice(0, 12);
    const q = inp.value.trim();
    if (saidFor && q.startsWith(saidFor)) items = items.slice(0, said.length ? 6 : 12).concat(said.map((c) => ({ label: c.title, sub: c.snippet, hint: c.project, icon: 'message', run: () => openTranscript(`/api/projects/${enc(c.slug)}`, c.id, c.agent) })));
    sel = Math.min(sel, Math.max(0, items.length - 1));
    list.innerHTML = items.length
      ? items.map((it, i) => `<li role="option" id="pal-${i}" aria-selected="${i === sel}" data-i="${i}">${ic(it.icon, 16)}<span class="grow two"><span class="ellipsis">${esc(it.label)}</span>${it.sub ? `<span class="small muted ellipsis">${esc(it.sub)}</span>` : ''}</span><span class="small muted">${esc(it.hint)}</span></li>`).join('')
      : `<li class="muted" aria-disabled="true">${t('Aucun résultat')}</li>`;
    inp.setAttribute('aria-activedescendant', items.length ? `pal-${sel}` : '');
    $('[aria-selected=true]', list)?.scrollIntoView({ block: 'nearest' });
  };
  const run = (i) => { const it = items[i]; if (!it) return; d.close(); it.run(); };
  inp.oninput = () => { sel = 0; draw(); lookup(); };
  inp.onkeydown = (e) => {
    const n = Math.max(items.length, 1);
    if (e.key === 'ArrowDown') { e.preventDefault(); sel = (sel + 1) % n; draw(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); sel = (sel - 1 + n) % n; draw(); }
    else if (e.key === 'Enter') { e.preventDefault(); run(sel); }
  };
  list.onclick = (e) => { const li = e.target.closest('[data-i]'); if (li) run(+li.dataset.i); };
  draw();
  inp.focus();
  try { [projects] = await Promise.all([api('GET', '/api/projects'), loadAgents()]); if (d.open) draw(); } catch (_) { /* pages seules */ }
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
