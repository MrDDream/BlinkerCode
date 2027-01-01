// Cadre du client de bureau : la barre latérale du web (pages, agents, épingles, quotas, compte), avec l'état de la liaison. Remplace static/ui/shell.js, dont il garde les noms partagés.
import { fmtPct, t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { connectLive, liveState, onLink, onLive } from '../live.js';
import { $, $$, ago, api, applyDeployNav, ask, DEPLOY, enc, fail, ic, overview, setDeploy, setHTML, since, toast } from './core.js';
import { AGENT_IDS } from './names.js';
import { agentDef, agentId, agentLogo, agentShort, deployStatus, loadAgents } from './agents.js';
import { brQ, claudeHash, projectIcon } from './common.js';
import { openPalette } from './palette.js';
import { checkUpdate, drawUpdate } from './desk-update.js';
import { archived, drawPins, loadPersonal, personal, sideList, sideOn } from './personal.js';
import { loadUsages, USAGE, usageOn, usageTitle, usageTop } from './direct.js';
import { openPop } from './menus.js';
import { setDefaultModeCache } from './launch.js';
import { accountMenu, drawMe, loadMe } from './desk-account.js';
import { startNew } from './desk-home.js';
import { loadPast, pastButton, pastPref } from './past.js';
import { sshLink } from './desk-ssh.js';
import { can, isAdmin, loadRights } from './rights.js';
import { refreshOverview } from './direct.js';

// [lien, icône, nom, test de la route]
export const NAV = [
  ['#/', 'home', t('Accueil'), /^#\/?$/],
  ['#/projets', 'folder', t('Projets'), /^#\/(projets|nouveau)/],
  ['#/skills', 'skill', t('Skills'), /^#\/skills/],
  ['#/planifiees', 'calendar', t('Tâches planifiées'), /^#\/planifiees/],
  ['#/agents', 'spark', t('Agents'), /^#\/(agents|conversation|compar)/],
  ['#/deploiements', 'upload', t('Déploiements'), /^#\/deploiements/],
  ['#/serveur', 'server', t('Serveur'), /^#\/serveur/, 'edit'],
  ['#/terminal', 'term', t('Terminal'), /^#\/terminal/, 'terminal'],
  ['#/parametres', 'sliders', t('Paramètres'), /^#\/(parametres|compte)/],
];
/** Pages que ce PC peut ouvrir en ce moment. */
export const navOf = () => NAV.filter((n) => !n[4] || can(n[4]));
export const navId = (href) => href.slice(2) || 'home';

let history = null, past = null, first = null;
function sideMenu(open) {
  document.documentElement.classList.toggle('side-open', open);
  if (open) $('.side a')?.focus({ preventScroll: true });
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') sideMenu(false); });
export const firstHistory = () => first;
export const pastTitle = (id) => (history || []).find((c) => c.id === id)?.title || '';

export function renderShell() {
  $('#app').innerHTML = `<div class="shell">
    <aside class="side">
      <div class="side-top"><a class="brand" href="#/" aria-label="${t('BlinkerCode, accueil')}"><span class="brand-logo"><svg viewBox="12 14 80 72" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"/><path class="brand-dot" d="M74 68h18v18H74z"/></svg></span><span class="brand-name">BlinkerCode</span></a>
        <button type="button" class="btn icon side-mini" data-side="mini"></button></div>
      <button type="button" class="side-search" data-side="search" title="${t('Rechercher')}">${ic('search', 18, 2)}<span class="grow">${t('Rechercher')}</span><kbd>Ctrl K</kbd></button>
      <nav class="nav" aria-label="${t('Navigation principale')}"></nav>
      <div class="side-mid"><section class="side-agents" id="side-agents" aria-label="${t('Agents en cours')}"></section>
        <section class="side-agents side-pins" id="side-pins" aria-label="${t('Épinglées')}" hidden></section>
        <section class="side-agents" id="side-past" aria-label="${t('Conversations passées')}" hidden></section></div>
      <div class="side-foot">
        <div id="side-update" role="status"></div>
        <div class="side-quota" id="side-quota"></div>
        <div class="side-user"><button type="button" class="side-me" id="desk-me" data-side="me" aria-haspopup="menu" title="${t('Mon compte')}"><span class="side-av" id="side-av" aria-hidden="true"></span>
            <span class="two"><span class="ellipsis" id="side-name"></span><span class="sub desk-link" id="desk-link" role="status"></span></span></button>
          <a class="btn icon" href="#/parametres" aria-label="${t('Paramètres')}" title="${t('Paramètres')}">${ic('sliders', 20, 2)}</a></div>
      </div>
    </aside>
    <div class="side-veil" data-side="close"></div>
    <header class="mobar"><button type="button" class="btn icon" data-side="open" aria-label="${t('Ouvrir le menu')}">${ic('menu', 22, 2)}</button><span class="grow">BlinkerCode</span></header>
    <div class="content" id="content"><main class="main" id="main"></main></div>
  </div>`;
  // Fenêtre étroite : la barre devient un panneau
  $('.shell').onclick = (e) => {
    const b = e.target.closest('[data-side]'), act = { search: openPalette, free: () => startNew(), mini: () => setMini(!sideMini()), me: () => accountMenu(b), open: () => sideMenu(true), close: () => sideMenu(false) }[b?.dataset.side];
    if (b && b.dataset.side !== 'open' && b.dataset.side !== 'me') sideMenu(false);
    if (act) act(); else if (e.target.closest('.side a[href]')) sideMenu(false);
  };
  history = null;
  setMini(sideMini());
  drawNav();
  drawSide();
  drawPins();
  loadPersonal().catch(() => { /* sans épingles */ });
  // Un appareil ne lit pas les réglages du serveur : le mode par défaut vient de la liste des IA
  loadAgents().then(() => { const m = agentDef('claude')?.default_mode; if (m) setDefaultModeCache(m); USAGE.claude.url = '/api/agents/claude/usage'; loadUsages(); });
  loadProjIndex();
  drawMe();
  loadMe();
  first = loadHistory();
  loadDeploy();
  connectLive();
  drawUpdate();
  if (window.__desk) return;
  window.__desk = true;
  followTitles();
  checkUpdate();
  onLive(() => { drawSide(); loadProjIndex(); });
  let was = '';
  onLink((l) => { drawLink(l); if (l.link === 'up' && was === 'down') { loadProjIndex(true); loadHistory(); loadMe(); loadRights(); } was = l.link; });
  setInterval(() => { if (!document.hidden && $('#side-agents')) { loadHistory(); loadRights(); } }, 60000);
  setInterval(() => { if (!document.hidden && $('#side-agents')) { loadUsages(); loadMe(); loadDeploy(); } }, 300000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && $('#side-agents')) loadHistory(); });
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'n' && $('#side-agents') && !$('dialog[open]')) { e.preventDefault(); sideMenu(false); startNew(); }
  });
}

/* --- liaison avec le serveur --- */
function drawLink(l) {
  document.documentElement.dataset.link = l.link;
  const ssh = sshLink(l);
  const [dot, text] = ssh ? ['err', ssh] : { up: ['ok', ''], wait: ['', t('Connexion…')], down: ['err', t('Hors ligne, nouvel essai…')] }[l.link] || ['warn', t('Ce PC n’est plus associé')];
  // Relié : rien à dire. Sinon, l'état est écrit sous le nom, et marqué sur la photo
  setHTML($('#desk-link'), text && `<span class="dot ${dot}" aria-hidden="true"></span><span class="ellipsis">${text}</span>`);
  $('#side-av')?.classList.toggle('cut', !!text && l.link !== 'wait');
  if (['gone', 'unpaired', 'pending'].includes(l.link) && $('#side-agents')) import('./login.js').then((m) => m.renderLogin());
}

/* --- projets : icône et nom (la liste des sessions ne les donne pas) --- */
export let projIndex = new Map(), projIndexAt = 0;
export function indexProjects(list) {
  projIndex = new Map(list.map((p) => [p.slug, p]));
  projIndexAt = Date.now();
  drawSide();
  drawPins();
  document.dispatchEvent(new CustomEvent('desk-projects'));
}
let projIndexing = null;  // demande en cours : la page qui arrive pendant ce temps l'attend aussi, au lieu d'une liste vide
export function loadProjIndex(force = false) {
  if (!force && Date.now() - projIndexAt < 55000) return projIndexing || Promise.resolve();
  projIndexAt = Date.now();
  const p = projIndexing = api('GET', '/api/projects').then(indexProjects).catch(() => { projIndexAt = 0; }).finally(() => { if (projIndexing === p) projIndexing = null; });
  return p;
}
export const setProjIndexAt = (v) => { projIndexAt = v; };

/* --- conversations --- */
let histAsk = 0;
export async function loadHistory() {
  // Toutes : les titres des agents ouverts ; filtrées : la liste de la barre
  const ask = ++histAsk;
  try {
    const shown = loadPast(), all = pastPref().slug || pastPref().arch || personal().archived?.length !== 0 ? api('GET', '/api/claude/history?limit=60').then((l) => l.filter((c) => c.prompts > 0)) : shown;
    const [h, p] = await Promise.all([all, shown]);
    if (ask !== histAsk) return;  // le filtre a changé entre-temps : la réponse suivante est la bonne
    [history, past] = [h, p];
  } catch (_) { if (ask !== histAsk) return; /* sinon, au prochain passage */ }
  drawSide();
  document.dispatchEvent(new CustomEvent('desk-history'));
}
/** Conversation qui vient de commencer : son titre est dans l'historique. */
export function followTitles() {
  let ids = '';
  onLive((st) => {
    const now = (st.repos || []).map((r) => (r.id && !pastTitle(r.id) ? `${r.id} ${r.status}` : '')).join();
    if (now !== ids) { ids = now; if (now.replaceAll(',', '')) loadHistory(); }
  });
}
// Coolify ou Dokploy : un appareil ne sait pas lequel, seulement s'il répond
async function loadDeploy() {
  if (isAdmin()) { await refreshOverview(); drawNav(); return; } // il dit lequel
  let on = DEPLOY.provider;
  try { await api('GET', '/api/deploy/apps'); on = 'autre'; } catch (e) { if (e.status === 400 || e.status === 404) on = ''; }
  if (setDeploy({ provider: on, configured: !!on })) { drawNav(); drawSide(); }
}
/** Conversations d'un projet : ouvertes, puis passées. */
export function talksOf(slug) {
  const live = liveAgents().filter((a) => a.slug === slug), open = new Set(live.filter((a) => a.id).map((a) => `${a.agent} ${a.id}`));
  const past = (history || []).filter((c) => c.slug === slug && !archived(c) && !open.has(`${agentId(c.agent)} ${c.id}`));
  return (live.length ? `<h2>${t('En cours')}</h2>${agentRows(live)}` : '') + (past.length ? `<h2>${t('Conversations passées')}</h2>${past.map(pastRow).join('')}` : '');
}
export function agentLine(r) {
  if (!r.claude) return { rank: 3, dot: '', text: t('Arrêté') };
  if (r.status === 'waiting') return { rank: 0, dot: 'warn', text: t('Attend ta réponse') };
  if (r.status === 'busy') return { rank: 1, dot: 'accent', text: r.since ? t('Travaille depuis {time}', { time: since(r.since) }) : t('Travaille…') };
  return { rank: 2, dot: '', text: r.since ? t('Prêt · {ago}', { ago: ago(r.since) }) : t('Prêt') };
}
export function liveAgents(st = liveState() || overview) {
  return (st?.repos || []).map((r) => ({ r, title: r.title || '', said: r.title || pastTitle(r.id) })).map(({ r, title, said }) => ({ slug: r.slug, id: r.id || '', name: said || projIndex.get(r.slug)?.name || r.name, project: said ? projIndex.get(r.slug)?.name || r.slug : '', title, live: true,
    branch: r.branch, agent: agentId(r.agent), question: r.status === 'waiting' ? r.question || '' : '', since: r.since || 0, href: claudeHash(r.slug, r.branch, r.agent), ...agentLine(r) })).sort((a, b) => a.rank - b.rank);
}
export const duoIcon = (slug, agent) => `<span class="duo">${projectIcon(projIndex.get(slug) || { slug, icon: 0 })}<span class="duo-a">${agentLogo(agent, 13)}</span></span>`;
export const renAttr = (slug, agent, branch, id, title) => `data-ren="${esc(JSON.stringify({ slug, agent, branch: branch || null, id, title }))}"`;
export async function renameChat(x) {
  const v = await ask({ title: t('Renommer la conversation'), label: t('Nom'), value: x.title, text: t('Laisse vide pour revenir au nom automatique.'), okLabel: t('Renommer'), empty: true });
  if (v == null) return;
  try {
    const r = await api('POST', `/api/projects/${enc(x.slug)}/chat/title${brQ(x.branch, x.agent)}`, { id: x.id, title: v });
    if (!x.id) for (const s of liveState()?.repos || []) if (s.slug === x.slug && agentId(s.agent) === x.agent && (s.branch || null) === x.branch) s.title = r.title;
    drawSide();
    await loadHistory();
  } catch (e) { fail(e); }
}
document.addEventListener('contextmenu', (e) => {
  const el = e.target.closest?.('[data-ren]');
  if (el) { e.preventDefault(); renameChat(JSON.parse(el.dataset.ren)); return; }
  // Le menu du navigateur (recharger, inspecter…) n'a pas sa place ici, sauf pour copier et coller
  if (!e.target.closest?.('input, textarea, [contenteditable]') && getSelection().isCollapsed) e.preventDefault();
});
export const agentRows = (list) => list.map((a) => `<a class="ag-row ${a.dot}" href="${a.href}" title="${esc([a.name, a.text].join(' · '))}" ${a.live ? renAttr(a.slug, a.agent, a.branch, '', a.title) : ''}>${duoIcon(a.slug, a.agent)}<span class="two"><span class="ellipsis">${esc(a.name)}</span><span class="sub ellipsis">${esc([a.project, a.branch, a.text].filter(Boolean).join(' · '))}</span>${a.question ? `<span class="desk-ask">${esc(a.question.trim().replace(/\s+/g, ' '))}</span>` : ''}</span><span class="sr">${agentShort(a.agent)}</span><span class="dot ${a.dot}" aria-hidden="true"></span></a>`).join('');

export const pastHash = (c) => `#/conversation/${enc(c.slug)}/${enc(c.id)}?agent=${agentId(c.agent)}`;
const pastRow = (c) => `<a class="ag-row" href="${pastHash(c)}" title="${esc(c.title)}" ${renAttr(c.slug, agentId(c.agent), null, c.id, c.title)}>${duoIcon(c.slug, c.agent)}<span class="two"><span class="ellipsis">${esc(c.title)}</span><span class="sub ellipsis">${esc(c.project)}${c.mtime ? ` · ${ago(c.mtime)}` : ''}</span></span><span class="sr">${agentShort(c.agent)}</span></a>`;

// Menus choisis et rangés par la personne, les mêmes que sur le web
function drawNav() {
  const box = $('.side .nav');
  if (!box) return;
  const at = (n) => { const i = sideList().findIndex((b) => b.id === navId(n[0])); return i < 0 ? 99 : i; };
  setHTML(box, navOf().filter((n) => n[0] !== '#/parametres' && sideOn(navId(n[0]))).sort((a, b) => at(a) - at(b)).map(([href, icon, label]) => `<a href="${href}" title="${label}"><span class="ic">${ic(icon, 22, 2)}</span><span class="label-l">${label}</span>${href === '#/deploiements' ? '<span class="side-flag" id="nav-down" hidden></span>' : ''}</a>`).join(''));
  markNav();
  applyDeployNav();
  $('#side-agents').hidden = !sideOn('s-agents');
  $('#side-quota').hidden = !sideOn('s-quota');
  drawPast();
}
export function drawSide() {
  const box = $('#side-agents');
  if (!box) return;
  const list = liveAgents();
  setHTML(box, `<h2><a href="#/agents" title="${t('Agents')}">${t('Agents en cours')}</a><button type="button" class="btn icon sm" data-side="free" aria-label="${t('Nouvelle conversation')}" title="${t('Nouvelle conversation')} (Ctrl N)">${ic('plus', 18, 2)}</button></h2>${list.length ? agentRows(list) : `<p class="side-none">${t('Aucun agent ouvert.')}</p>`}`);
  const down = [...projIndex.values()].filter((p) => p.app && deployStatus(p.app).dot === 'err').length, flag = $('#nav-down');
  if (flag) { flag.hidden = !down || !DEPLOY.provider; flag.textContent = tp(down, '{n} arrêté', '{n} arrêtés'); }
  drawPast();
  markNav();
}
/** Conversations terminées, de la plus récente à la plus ancienne ; les ouvertes et les épinglées sont déjà au-dessus. */
function drawPast() {
  const box = $('#side-past');
  if (!box) return;
  const above = new Set([...liveAgents().filter((a) => a.id).map((a) => `${a.agent} ${a.id}`), ...(sideOn('s-pins') ? personal().pins : []).map((p) => `${p.agent} ${p.id}`)]);
  const { n, name, arch } = pastPref(), title = [arch && t('Archives'), name].filter(Boolean).join(' · '), list = (past || []).filter((c) => !above.has(`${agentId(c.agent)} ${c.id}`)).slice(0, n);
  box.hidden = !sideOn('s-past') || !(list.length || title);
  if (!box.hidden) setHTML(box, `<h2><a href="#/agents" title="${t('Agents')}">${title ? esc(title) : t('Conversations passées')}</a>${pastButton()}</h2>${list.map(pastRow).join('') || `<p class="side-none">${arch ? t('Aucune conversation archivée.') : t('Aucune autre conversation dans ce projet.')}</p>`}`);
}
export function drawQuota() {
  const box = $('#side-quota');
  if (!box) return;
  const list = AGENT_IDS.filter((a) => usageOn(a) && usageTop(a, USAGE[a].data)), anchor = openPop?._anchor?.dataset.usage;
  setHTML(box, list.length ? `<span class="small muted">${t('Quotas utilisés')}</span><div class="side-qs">${list.map((a) => {
    const l = usageTop(a, USAGE[a].data), v = Math.max(0, Math.min(100, l.used));
    return `<button type="button" data-usage="${a}" aria-haspopup="dialog" title="${usageTitle(a)}" aria-label="${t('{title} · {label} : {pct}', { title: usageTitle(a), label: esc(l.label), pct: fmtPct(l.used) })}"><span class="row nowrap">${agentLogo(a, 15)}<b>${fmtPct(l.used)}</b></span><span class="side-bar ${v >= 90 ? 'err' : v >= 70 ? 'warn' : ''}"><i style="width:${v}%"></i></span></button>`;
  }).join('')}</div>` : '');
  if (anchor) openPop._anchor = $(`[data-usage="${anchor}"]`, box) || openPop._anchor;
}
export function markNav(hash = location.hash || '#/') {
  for (const a of $$('.side a[href]')) {
    const item = NAV.find((n) => n[0] === a.getAttribute('href'));
    if (item && a.closest('.nav, .side-user') ? item[3].test(hash) : a.classList.contains('ag-row') && a.getAttribute('href') === hash) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
}
document.addEventListener('past-pref', () => { if ($('#side-past')) { drawPast(); loadHistory(); } });
document.addEventListener('personal', () => { drawNav(); drawSide(); });
document.addEventListener('desk-rights', (e) => {
  if (!$('#side-agents')) return;
  drawNav(); loadDeploy(); loadProjIndex(true);
  if (e.detail.more && isAdmin()) toast(t('Ce PC administre maintenant le serveur'), false, can('settings') ? { label: t('Ouvrir les réglages'), run: () => { location.hash = '#/parametres/serveur'; } } : null);
});
// Une épingle ouvre la conversation dans la fenêtre, pas dans une boîte de lecture
document.addEventListener('click', (e) => {
  const b = e.target.closest?.('[data-pin-open]');
  if (!b) return;
  e.stopPropagation();
  sideMenu(false);
  location.hash = pastHash(JSON.parse(b.dataset.pinOpen));
}, true);

// Barre réduite aux icônes : propre à ce PC (posée avant l'affichage par theme-init.js)
export const sideMini = () => document.documentElement.dataset.side === 'mini';
export function setMini(on) {
  if (on) document.documentElement.dataset.side = 'mini'; else delete document.documentElement.dataset.side;
  try { if (on) localStorage.setItem('blinkercode.side', 'mini'); else localStorage.removeItem('blinkercode.side'); } catch (_) { /* rien */ }
  const b = $('.side-mini'), l = on ? t('Agrandir la barre latérale') : t('Réduire la barre latérale');
  if (b) { setHTML(b, ic(on ? 'panelOpen' : 'panelClose', 20, 2)); b.title = l; b.setAttribute('aria-label', l); b.setAttribute('aria-expanded', String(!on)); }
}

/* --- attendus par les modules du web, sans objet ici --- */
export const checkVersion = async () => {};
export { setAccount as setMe } from './desk-account.js';
// Photo recadrée en carré et réduite ici : rien d'inutile n'est envoyé (ni position GPS, ni original)
export async function squareImage(file, side = 256) {
  const img = await createImageBitmap(file), n = Math.min(img.width, img.height);
  const c = document.createElement('canvas');
  c.width = c.height = side;
  const g = c.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.drawImage(img, (img.width - n) / 2, (img.height - n) / 2, n, n, 0, 0, side, side);
  return new Promise((ok, no) => c.toBlob((b) => (b ? ok(b) : no(new Error('toBlob'))), 'image/webp', 0.9));
}
