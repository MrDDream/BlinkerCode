// Coque : navigation, barre latérale, version.
import { fmtPct, t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { connectLive, liveState, onLive } from '../live.js';
import { renderMarkdown } from '../md.js';
import { $, $$, ago, api, applyDeployNav, ask, DEPLOY, enc, fail, ic, overview, setHTML, since, toast, webUrl } from './core.js';
import { AGENT_IDS } from './names.js';
import { agentId, agentLogo, agentShort, deployStatus, loadAgents } from './agents.js';
import { renderLogin } from './login.js';
import { forgetAll } from './drafts.js';
import { loadUsages, onLiveGlobal, refreshOverview, USAGE, usageOn, usageTitle, usageTop } from './direct.js';
import { closePop, copyText, menu, openPop } from './menus.js';
import { newAgent } from './launch.js';
import { openPalette, showShortcuts } from './palette.js';
import { brQ, claudeHash, projectIcon } from './common.js';
import { installApp, installPrompt } from './pwa.js';
import { drawPins, loadPersonal, sideList, sideOn } from './personal.js';
import { sideDialog } from './custom.js';

/* ------------------------------------------------------------------ coque */
// [lien, icône, nom complet, test de la route, libellé court du rail]
export const NAV = [
  ['#/', 'home', t('Accueil'), /^#\/?$/, t('Accueil')],
  ['#/projets', 'folder', t('Projets'), /^#\/(projets|nouveau)/, t('Projets')],
  ['#/skills', 'skill', t('Skills'), /^#\/skills/, t('Skills')],
  ['#/planifiees', 'calendar', t('Tâches planifiées'), /^#\/planifiees/, t('Tâches planifiées')],
  ['#/agents', 'spark', t('Agents'), /^#\/(agents|sessions)/, t('Agents')],
  ['#/deploiements', 'upload', t('Déploiements'), /^#\/deploiements/, t('Déploiem.')],
  ['#/serveur', 'server', t('Serveur'), /^#\/serveur/, t('Serveur')],
  ['#/terminal', 'term', t('Terminal'), /^#\/terminal/, t('Terminal')],
  ['#/parametres', 'sliders', t('Paramètres'), /^#\/parametres/, t('Paramètres')],
];
// Barre du bas sur téléphone (style BlinkerCode) ; le reste est dans le panneau latéral
const MNAV = ['#/', '#/agents', '#/projets', '#/deploiements'];

export function renderShell() {
  $('#app').innerHTML = `<div class="shell">
    <aside class="side">
      <div class="side-top"><a class="brand" href="#/" aria-label="${t('BlinkerCode, accueil')}"><span class="brand-logo"><svg viewBox="12 14 80 72" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"/><path class="brand-dot" d="M74 68h18v18H74z"/></svg></span><span class="brand-name">BlinkerCode</span></a>
        <button type="button" class="btn icon side-mini" data-side="mini"></button></div>
      <button type="button" class="side-search" data-side="search" title="${t('Rechercher')}">${ic('search', 18, 2)}<span class="grow">${t('Rechercher')}</span><kbd>Ctrl K</kbd></button>
      <nav class="nav" aria-label="${t('Navigation principale')}"></nav>
      <section class="side-agents" id="side-agents" aria-label="${t('Agents en cours')}"></section>
      <section class="side-agents side-pins" id="side-pins" aria-label="${t('Épinglées')}" hidden></section>
      <div class="side-foot">
        <div class="side-quota" id="side-quota"></div>
        <div class="side-user"><button type="button" class="side-me" data-side="me" aria-haspopup="menu" title="${t('Mon compte')}"><span class="side-av" id="side-av">${avatarHtml()}</span><span class="ellipsis" id="side-name">${esc(window.__user || t('Compte'))}</span></button>
          <a class="btn icon" href="#/parametres" aria-label="${t('Paramètres du serveur')}" title="${t('Paramètres du serveur')}">${ic('sliders', 20, 2)}</a></div>
      </div>
    </aside>
    <div class="side-veil" data-side="close"></div>
    <header class="mobar"><button type="button" class="btn icon" data-side="open" aria-label="${t('Ouvrir le menu')}">${ic('menu', 22, 2)}</button><span class="grow ellipsis" id="mobar-t"></span><button type="button" class="btn icon" data-side="search" aria-label="${t('Rechercher')}">${ic('search', 20, 2)}</button></header>
    <div class="content" id="content">
      <main class="main" id="main"></main>
      <footer class="appfoot" id="appfoot"></footer>
    </div>
    <nav class="mnav" aria-label="${t('Navigation principale')}">${MNAV.map((h) => { const n = NAV.find((x) => x[0] === h); return `<a href="${h}" aria-label="${n[2]}"><span class="ic">${ic(n[1], 22, 2)}${h === '#/agents' ? '<span class="dot warn" id="mnav-wait" hidden></span>' : ''}</span></a>`; }).join('')}</nav>
  </div>`;
  // Barre latérale (style BlinkerCode) : recherche, compte, panneau sur téléphone
  $('.shell').addEventListener('click', (e) => {
    const b = e.target.closest('[data-side]');
    if (b && b.closest('.side, .side-veil, .mobar')) {
      if (b.dataset.side === 'search') { sideMenu(false); openPalette(); } else if (b.dataset.side === 'free') { sideMenu(false); newAgent(); } else if (b.dataset.side === 'mini') setMini(!sideMini()); else if (b.dataset.side === 'me') accountMenu(b); else sideMenu(b.dataset.side === 'open');
    } else if (e.target.closest('.side a')) sideMenu(false);
  });
  setMini(sideMini());
  drawNav();
  drawSide();
  loadPersonal().catch(() => { /* sans épingles */ });
  drawPins();
  $('#appfoot').onclick = (e) => { if (e.target.closest('[data-x=update]')) openUpdate(); };
  drawFooter();
  checkVersion();
  if (!window.__verTimer) window.__verTimer = setInterval(() => checkVersion(), 6 * 3600 * 1000);
  loadAgents().then(loadUsages);
  applyDeployNav();
  loadUsages();
  if (!window.__useTimer) window.__useTimer = setInterval(() => { if (!document.hidden && $('#main')) loadUsages(); }, 120000);
  refreshOverview();
  if (!window.__ovTimer) window.__ovTimer = setInterval(() => { if (!document.hidden && $('#main')) refreshOverview(); }, 60000);
  connectLive();
  if (!window.__liveGlobal) window.__liveGlobal = onLive(onLiveGlobal);
}
// Menus choisis et rangés par la personne ; « Paramètres » reste en bas, à côté du compte
export const navId = (href) => href.slice(2) || 'home';
function drawNav() {
  const box = $('.side .nav');
  if (!box) return;
  const at = (n) => { const i = sideList().findIndex((b) => b.id === navId(n[0])); return i < 0 ? 99 : i; };
  setHTML(box, NAV.filter((n) => n[0] !== '#/parametres' && sideOn(navId(n[0]))).sort((a, b) => at(a) - at(b)).map(([href, icon, label, , short]) => `<a href="${href}" title="${label}"><span class="ic">${ic(icon, 22, 2)}${href === '#/agents' ? '<span class="count" id="nav-count" hidden></span>' : ''}</span><span class="label">${short}</span><span class="label-l">${label}</span>${href === '#/deploiements' ? '<span class="side-flag" id="nav-down" hidden></span>' : ''}</a>`).join(''));
  markNav();
  applyDeployNav();
  $('#side-agents').hidden = !sideOn('s-agents');
  $('#side-quota').hidden = !sideOn('s-quota');
}
export function markNav(hash = location.hash || '#/') {
  for (const a of $$('.nav a, .mnav a')) {
    const item = NAV.find((n) => n[0] === a.getAttribute('href'));
    if (item && item[3].test(hash)) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
}
document.addEventListener('personal', () => { drawNav(); drawSide(); });
// Barre réduite aux icônes : propre à cet appareil (posée avant l'affichage par theme-init.js)
export const sideMini = () => document.documentElement.dataset.side === 'mini';
export function setMini(on) {
  if (on) document.documentElement.dataset.side = 'mini'; else delete document.documentElement.dataset.side;
  try { if (on) localStorage.setItem('blinkercode.side', 'mini'); else localStorage.removeItem('blinkercode.side'); } catch (_) { /* rien */ }
  const b = $('.side-mini'), l = on ? t('Agrandir la barre latérale') : t('Réduire la barre latérale');
  if (b) { setHTML(b, ic(on ? 'panelOpen' : 'panelClose', 20, 2)); b.title = l; b.setAttribute('aria-label', l); b.setAttribute('aria-expanded', String(!on)); }
}
// Pseudo et photo de la personne connectée (barre latérale, page du compte)
const avatarHtml = () => (window.__avatar ? `<img src="/api/me/avatar?v=${window.__avatar}" alt="">` : esc((window.__user || 'A').slice(0, 1).toUpperCase()));
export function setMe(user, avatar) {
  if (user) window.__user = user;
  window.__avatar = Number(avatar) || 0;
  for (const el of $$('#side-av, #me-av')) setHTML(el, avatarHtml());
  if ($('#side-name') && window.__user) $('#side-name').textContent = window.__user;
}
// Photo recadrée en carré et réduite dans le navigateur : rien d'inutile n'est envoyé (ni position GPS, ni original)
export async function squareImage(file, side = 256) {
  const img = await createImageBitmap(file), n = Math.min(img.width, img.height);
  const c = document.createElement('canvas');
  c.width = c.height = side;
  const g = c.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.drawImage(img, (img.width - n) / 2, (img.height - n) / 2, n, n, 0, 0, side, side);
  return new Promise((ok, no) => c.toBlob((b) => (b ? ok(b) : no(new Error('toBlob'))), 'image/webp', 0.9));
}
function accountMenu(el) {
  const go = (h) => () => { location.hash = h; };
  menu(el, [
    { label: t('Personnaliser la barre latérale'), icon: 'columns', run: sideDialog },
    { label: t('Raccourcis clavier'), icon: 'keyboard', run: showShortcuts },
    installPrompt ? { label: t('Installer l’application'), icon: 'download', run: installApp } : null,
    versionInfo?.available ? { label: t('{v} disponible', { v: `v${versionInfo.latest}` }), icon: 'download', dot: true, run: openUpdate } : null,
    { label: t('Paramètres'), icon: 'sliders', run: go('#/compte') },
    { label: t('Se déconnecter'), icon: 'logout', run: async () => { await api('POST', '/api/logout').catch(() => {}); forgetAll(); renderLogin(); } },
  ]);
}

/* --- barre latérale : agents en cours, quotas, applications arrêtées --- */
function sideMenu(open) {
  document.documentElement.classList.toggle('side-open', open);
  if (open) $('.side a')?.focus({ preventScroll: true });
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && document.documentElement.classList.contains('side-open')) sideMenu(false); });
// Icône et nom des projets (la liste des sessions ne les donne pas) : relus avec l'aperçu général, pas plus d'une fois par minute
export let projIndex = new Map(), projIndexAt = 0;
export function indexProjects(list) {
  projIndex = new Map(list.map((p) => [p.slug, p]));
  projIndexAt = Date.now();
  drawSide();
}
let projIndexing = null;  // demande en cours : la page qui arrive pendant ce temps l'attend aussi, au lieu d'une liste vide
export function loadProjIndex() {
  if (Date.now() - projIndexAt < 55000) return projIndexing || Promise.resolve();
  projIndexAt = Date.now();
  projIndexing = api('GET', '/api/projects').then(indexProjects).catch(() => { projIndexAt = 0; }).finally(() => { projIndexing = null; });
  return projIndexing;
}
// État d'un agent en une phrase ; rang : celui qui attend une réponse d'abord, puis ceux qui travaillent
export function agentLine(r) {
  if (!r.claude) return { rank: 3, dot: '', text: t('Arrêté') };
  if (r.status === 'waiting') return { rank: 0, dot: 'warn', text: t('Attend ta réponse') };
  if (r.status === 'busy') return { rank: 1, dot: 'accent', text: r.since ? t('Travaille depuis {time}', { time: since(r.since) }) : t('Travaille…') };
  return { rank: 2, dot: '', text: r.since ? t('Prêt · {ago}', { ago: ago(r.since) }) : t('Prêt') };
}
// Sessions de terminal et sessions Remote Control en arrière-plan, dans une même liste
export function liveAgents(st = liveState() || overview) {
  const out = (st?.repos || []).map((r) => ({ slug: r.slug, name: r.title || projIndex.get(r.slug)?.name || r.name, project: r.title ? projIndex.get(r.slug)?.name || r.slug : '', title: r.title || '', live: true, branch: r.branch, agent: agentId(r.agent), href: claudeHash(r.slug, r.branch, r.agent), ...agentLine(r) }));
  for (const s of st?.sessions || []) {
    const ph = s.phase;
    out.push({ slug: s.slug, name: s.name, agent: 'claude', href: `#/projets/${enc(s.slug)}/claude`,
      ...(ph === 'question' ? { rank: 0, dot: 'warn', text: t('Attend ta réponse') } : ph === 'exited' ? { rank: 0, dot: 'err', text: t('S’est arrêté') } : { rank: 2, dot: '', text: t('En arrière-plan') }) });
  }
  return out.sort((a, b) => a.rank - b.rank);
}
export const duoIcon = (slug, agent) => `<span class="duo">${projectIcon(projIndex.get(slug) || { slug, icon: 0 })}<span class="duo-a">${agentLogo(agent, 13)}</span></span>`;
export const renAttr = (slug, agent, branch, id, title) => `data-ren="${esc(JSON.stringify({ slug, agent, branch: branch || null, id, title }))}"`;
// Clic droit (ou appui long) sur une conversation : la renommer
export async function renameChat(x) {
  const v = await ask({ title: t('Renommer la conversation'), label: t('Nom'), value: x.title, text: t('Laisse vide pour revenir au nom automatique.'), okLabel: t('Renommer'), empty: true });
  if (v == null) return;
  try {
    const r = await api('POST', `/api/projects/${enc(x.slug)}/chat/title${brQ(x.branch, x.agent)}`, { id: x.id, title: v });
    if (!x.id) for (const st of [liveState(), overview]) for (const s of st?.repos || []) if (s.slug === x.slug && agentId(s.agent) === x.agent && (s.branch || null) === x.branch) s.title = r.title;
    drawSide();
  } catch (e) { fail(e); }
}
document.addEventListener('contextmenu', (e) => {
  const el = e.target.closest?.('[data-ren]');
  if (el) { e.preventDefault(); renameChat(JSON.parse(el.dataset.ren)); }
});
export const agentRows = (list) => list.map((a) => `<a class="ag-row ${a.dot}" href="${a.href}" title="${esc([a.name, a.text].join(' · '))}" ${a.live ? renAttr(a.slug, a.agent, a.branch, '', a.title) : ''}>${duoIcon(a.slug, a.agent)}<span class="two"><span class="ellipsis">${esc(a.name)}</span><span class="sub ellipsis">${esc([a.project, a.branch, a.text].filter(Boolean).join(' · '))}</span></span><span class="sr">${agentShort(a.agent)}</span><span class="dot ${a.dot}" aria-hidden="true"></span></a>`).join('');
export function drawSide() {
  const box = $('#side-agents');
  if (!box) return;
  const list = liveAgents();
  setHTML(box, `<h2><a href="#/agents" title="${t('Agents')}">${t('Agents en cours')}</a><button type="button" class="btn icon sm" data-side="free" aria-label="${t('Ouvrir un agent')}" title="${t('Ouvrir un agent')}">${ic('plus', 18, 2)}</button></h2>${list.length ? agentRows(list) : `<p class="side-none">${t('Aucun agent ouvert.')}</p>`}`);
  const wait = $('#mnav-wait');
  if (wait) wait.hidden = !list.some((a) => a.rank === 0);
  const down = [...projIndex.values()].filter((p) => p.app && deployStatus(p.app).dot === 'err').length, flag = $('#nav-down');
  if (flag) { flag.hidden = !down || !DEPLOY.provider; flag.textContent = tp(down, '{n} arrêté', '{n} arrêtés'); }
}
export function drawQuota() {
  const box = $('#side-quota');
  if (!box) return;
  const list = AGENT_IDS.filter((a) => usageOn(a) && usageTop(a, USAGE[a].data));
  const anchor = openPop?._anchor?.dataset.usage;
  setHTML(box, list.length ? `<span class="small muted">${t('Quotas utilisés')}</span><div class="side-qs">${list.map((a) => {
    const l = usageTop(a, USAGE[a].data), v = Math.max(0, Math.min(100, l.used));
    return `<button type="button" data-usage="${a}" aria-haspopup="dialog" title="${usageTitle(a)}" aria-label="${t('{title} · {label} : {pct}', { title: usageTitle(a), label: esc(l.label), pct: fmtPct(l.used) })}"><span class="row nowrap">${agentLogo(a, 15)}<b>${fmtPct(l.used)}</b></span><span class="side-bar ${v >= 90 ? 'err' : v >= 75 ? 'warn' : ''}"><i style="width:${v}%"></i></span></button>`;
  }).join('')}</div>` : '');
  if (anchor) openPop._anchor = $(`[data-usage="${anchor}"]`, box) || openPop._anchor;
}

/* --- version de BlinkerCode, lien GitHub, mises à jour --- */
const REPO_URL = 'https://github.com/MrDDream/BlinkerCode';
let versionInfo = null;
// /api/version : version installée et dernière version publiée (vérifiée côté serveur au plus une fois par jour)
export async function checkVersion(force = false) {
  try { versionInfo = await api('GET', `/api/version${force ? '?force=1' : ''}`); } catch (_) { return; }
  drawFooter();
}
// Pied de page discret, en bas à droite de chaque page (dans le flux, sous le contenu)
function drawFooter() {
  const f = $('#appfoot');
  if (!f) return;
  const v = versionInfo, up = !!(v?.available && v.latest);
  setHTML(f, `${up ? `<button type="button" class="pill accent upd-pill" data-x="update">${ic('download', 14, 2)}${esc(t('{v} disponible', { v: `v${v.latest}` }))}</button>` : ''}
    <a class="gh-link" href="${REPO_URL}" target="_blank" rel="noopener" title="${t('BlinkerCode sur GitHub')}"><img class="inv-dark" src="/logos/github.svg" alt="" width="16" height="16"><span>MrDDream/BlinkerCode</span>${v?.version ? `<span class="mono gh-ver">v${esc(v.version)}</span>` : ''}</a>`);
  const av = $('#side-av');
  if (av) av.classList.toggle('has-update', up);
}
// Commande de mise à jour selon l'installation (Git, Docker, autre)
const UPDATE_CMDS = {
  git: 'cd ~/blinkercode && git pull && systemctl --user restart blinkercode',
  docker: 'docker compose -f deploy/docker-compose.yml pull && docker compose -f deploy/docker-compose.yml up -d',
  other: 'curl -fsSL https://raw.githubusercontent.com/MrDDream/BlinkerCode/main/install.sh | bash',
};
const updateError = (job) => ({
  local: t('Le dossier de BlinkerCode a été modifié sur le serveur : la mise à jour ne peut pas s’appliquer toute seule.'),
  download: t('Le téléchargement a échoué. Vérifie la connexion du serveur, puis réessaie.'),
  code: t('La nouvelle version ne peut pas tourner sur ce serveur. Rien n’a changé.'),
  docker: t('Docker n’a pas répondu comme prévu.'),
  env: t('Le fichier de réglages de Docker Compose est introuvable.'),
  image: t('L’image Docker utilisée n’est pas celle de cette version. Vérifie la version choisie dans les réglages du service.'),
  coolify: t('Coolify n’a pas terminé la mise à jour. Regarde le service dans Coolify.'),
  'rolled-back': t('La nouvelle version n’a pas démarré : celle d’avant est revenue.'),
  down: t('BlinkerCode n’a pas redémarré comme prévu. Regarde le détail sur le serveur.'),
}[job.error] || t('La mise à jour s’est arrêtée. Le détail dit pourquoi.'));
async function openUpdate() {
  const v = versionInfo;
  if (!v?.latest) return;
  closePop();
  const kind = Object.hasOwn(UPDATE_CMDS, v.kind) ? v.kind : 'other';
  const cmd = v.unit === 'helmshell' && kind === 'git' ? UPDATE_CMDS.git.replaceAll('blinkercode', 'helmshell') : UPDATE_CMDS[kind];   // installé sous l'ancien nom
  const how = { git: t('Installation depuis Git : sur le serveur, dans le dossier de BlinkerCode ({path} par défaut).', { path: '<span class="mono">~/blinkercode</span>' }),
    docker: t('Installation Docker : sur le serveur, depuis le dossier du dépôt BlinkerCode.'),
    other: t('Sur le serveur, relance l’installateur : il met BlinkerCode à jour en gardant tes réglages.') }[kind];
  const d = document.createElement('dialog');
  d.className = 'wide';
  d.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.showModal();
  let notes = '';
  if (v.notes) { try { notes = await renderMarkdown(v.notes); } catch (_) { notes = `<p class="plain-text">${esc(v.notes)}</p>`; } }
  let plan = {};
  try { plan = await api('GET', '/api/update'); } catch (_) { /* la commande à copier reste proposée */ }
  const url = webUrl(v.url) || `${REPO_URL}/releases`;
  d.innerHTML = `<div class="stack upd-dlg" style="gap:14px">
    <div class="row" style="justify-content:space-between;flex-wrap:nowrap"><h2 style="margin:0">${esc(t('BlinkerCode {v} est disponible', { v: `v${v.latest}` }))}</h2><button class="btn icon ghost" data-x="close" aria-label="${t('Fermer')}">${ic('x', 16)}</button></div>
    <p class="small muted" style="margin:0">${esc(t('Version installée : {v}', { v: `v${v.current}` }))}</p>
    ${notes ? `<div class="md upd-notes">${notes}</div>` : `<p class="small muted" style="margin:0">${t('Pas de notes de version.')}</p>`}
    <h3 style="margin:0">${t('Mettre à jour')}</h3>
    <div class="stack upd-job" style="gap:12px" aria-live="polite"></div>
    <div class="stack upd-hand" style="gap:12px"><p class="small" style="margin:0">${how}</p>
    <div class="upd-cmd"><code class="mono">${esc(cmd)}</code><button type="button" class="btn icon sm" data-x="copy" aria-label="${t('Copier la commande')}" title="${t('Copier la commande')}">${ic('copy', 16, 2)}</button></div></div>
    <div class="row" style="justify-content:flex-end"><a class="btn" href="${esc(url)}" target="_blank" rel="noopener">${ic('external', 16, 2)}${t('Voir la version sur GitHub')}</a><button class="btn" data-x="close">${t('Fermer')}</button></div></div>`;
  const box = $('.upd-job', d), hand = $('.upd-hand', d);
  const draw = (job) => {
    if (job?.state === 'failed' && job.target !== v.latest) job = null;   // échec d'une version précédente
    const live = job?.state === 'running', failed = job?.state === 'failed';
    hand.hidden = !!plan.how && !failed;
    setHTML(box, live ? `<p class="row nowrap" style="margin:0;gap:10px"><span class="spin"></span><b>${{ install: t('Installation…'), restart: t('Redémarrage de BlinkerCode…'), rollback: t('La nouvelle version ne démarre pas : retour à la version d’avant…') }[job.step] || t('Téléchargement…')}</b></p><p class="small muted" style="margin:0">${t('Cette page se recharge toute seule à la fin. Les agents et les terminaux continuent.')}</p>`
      : `${failed ? `<p class="small c-err" style="margin:0">${esc(updateError(job))}</p>${job.log ? `<details class="small"><summary>${t('Détail')}</summary><pre class="mono upd-log">${esc(job.log)}</pre></details>` : ''}` : ''}
        ${plan.how ? `<div><button type="button" class="btn primary" data-x="go">${ic('download', 16, 2)}${failed ? t('Réessayer') : t('Installer la version {v}', { v: esc(v.latest) })}</button></div>${failed ? '' : `<p class="small muted" style="margin:0">${plan.how === 'coolify' ? t('BlinkerCode redémarre, en général en moins d’une minute. Les agents et les terminaux continuent. Si la nouvelle version ne démarre pas, choisis la version d’avant dans la configuration du service, dans Coolify.') : t('BlinkerCode redémarre, en général en moins d’une minute. Les agents et les terminaux continuent. Si la nouvelle version ne démarre pas, celle d’avant revient.')}</p>`}`
      : { docker: `<p class="small" style="margin:0">${t('Ton compte sur le serveur ne peut pas utiliser Docker sans sudo : lance la commande toi-même.')}</p>`, coolify: `<p class="small" style="margin:0">${t('BlinkerCode tourne dans Coolify. Relie Coolify dans Paramètres › Déploiement pour mettre à jour d’ici, ou redéploie le service depuis Coolify.')}</p>`, dokploy: `<p class="small" style="margin:0">${t('BlinkerCode tourne dans Dokploy : redéploie le service depuis Dokploy.')}</p>` }[plan.why] || ''}`);
    if (plan.why === 'coolify' || plan.why === 'dokploy') hand.hidden = true;
  };
  // Le serveur redémarre pendant le suivi : ses absences sont normales
  const follow = async () => {
    for (let quiet = 0; d.isConnected && quiet < 200;) {
      await new Promise((r) => { setTimeout(r, 1500); });
      let job;
      try { ({ job } = await api('GET', '/api/update')); quiet = 0; } catch (_) { quiet++; continue; }
      if (job?.state === 'done') { toast(t('BlinkerCode est à jour')); location.reload(); return; }
      draw(job);
      if (job?.state !== 'running') return;
    }
  };
  draw(plan.job);
  if (plan.job?.state === 'running') follow();
  const go = async (b) => {
    b.disabled = true;
    try { draw((await api('POST', '/api/update')).job); follow(); } catch (e) { b.disabled = false; toast(e.message, true); }
  };
  d.onclick = (e) => {
    if (e.target === d) { d.close(); return; }
    const b = e.target.closest('[data-x]');
    if (!b || b.closest('.md')) return;
    if (b.dataset.x === 'close') d.close();
    if (b.dataset.x === 'go') go(b);
    if (b.dataset.x === 'copy') copyText(cmd, t('Commande copiée'));
  };
}

// Un module ne peut pas modifier la variable d’un autre : il passe par ces fonctions
export const setProjIndexAt = (v) => { projIndexAt = v; };
