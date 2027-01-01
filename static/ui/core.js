// Outils communs, boîtes de dialogue et état partagé.
import { ICONSET } from '../icons.js';
import { ago as i18nAgo, fmtBytes as i18nBytes, fmtNum, syncLang, t } from '../i18n.js';
import { esc } from '../load.js';
import { renderLogin } from './login.js';

/* ------------------------------------------------------------------ outils */
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const enc = encodeURIComponent;

const ICONS = {
  arrowLeft: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  message: '<path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-5 4v-4a2 2 0 0 1-2-2z"/>',
  menu: '<path d="M5 8h14M5 14h9"/>',
  split: '<path d="M12 20v-7M12 13L6 7M12 13l6-6M6 11V7h4M14 7h4v4"/>',
  arrowUp: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  logo: '<path d="M4 17l6-5-6-5"/><path d="M12 19h8"/>',
  grid: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  folderOpen: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H7.5a2 2 0 0 0-1.9 1.4L3 19z"/><path d="M3 19l2.6-7.6A2 2 0 0 1 7.5 10H21l-2.6 7.6A2 2 0 0 1 16.5 19z"/>',
  folderPlus: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10v6M9 13h6"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  filePlus: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 11v6M9 14h6"/>',
  broom: '<path d="M20 4l-7.5 7.5"/><path d="M10.4 10.6l3 3a1.5 1.5 0 0 1 0 2.1L12 17.1c-1.6 1.6-3.6 2.9-5.8 3.6L3 21.6l.9-3.2c.7-2.2 2-4.2 3.6-5.8l1.4-1.4a1.5 1.5 0 0 1 2.1 0z"/><path d="M6.5 17.5l2-2M9 19.5l1.5-1.5"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8"/>',
  upload: '<path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M4 20h16"/>',
  download: '<path d="M12 4v12"/><path d="M7 11l5 5 5-5"/><path d="M4 20h16"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18z"/>',
  filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
  sliders: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  play: '<path d="M7 5l12 7-12 7z"/>',
  branch: '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="7" r="2"/><path d="M6 7v10"/><path d="M18 9c0 5-6 4-11 8"/>',
  chevron: '<path d="M9 6l6 6-6 6"/>',
  chevronDown: '<path d="M6 9l6 6 6-6"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6"/><path d="M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12"/><path d="M9 7V4h6v3"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
  term: '<path d="M4 17l6-5-6-5"/><path d="M12 19h8"/>',
  logout: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4"/><path d="M10 17l5-5-5-5M15 12H4"/>',
  check: '<path d="M5 12l5 5 9-10"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  dotsV: '<circle cx="12" cy="5.5" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="12" cy="18.5" r="1.4"/>',
  dots: '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
  chevronUp: '<path d="M6 15l6-6 6 6"/>',
  home: '<path d="M4 10.5 12 4l8 6.5V20h-5v-6H9v6H4z"/>',
  code: '<path d="M8 9l-4 3 4 3M16 9l4 3-4 3M14 5l-4 14"/>',
  db: '<path d="M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 2-.9 2-2 0-.5-.2-1-.5-1.3-.3-.4-.5-.8-.5-1.3 0-1.1.9-2 2-2h2.4A4.6 4.6 0 0 0 22 9.8C22 6 17.5 3 12 3zM7.5 12h.01M9 7.5h.01M15 7.5h.01"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  task: '<path d="M10 6h10M10 12h10M10 18h10"/><path d="M3.5 6l1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5M3.5 18l1.5 1.5 2.5-2.5"/>',
  undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  keyboard: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="2"/><path d="M21 15l-5-5L5 21"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  phone: '<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  send: '<path d="M4 12l16-8-6 16-2.5-6.5z"/><path d="M11.5 13.5L20 4"/>',
  qr: '<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><path d="M14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2"/>',
};
/* Icônes Lucide (icons.js, généré par tools/fetch_icons.py), ICONS en secours. */
export function ic(name, size = 18, sw = 1.8) {
  const e = Object.hasOwn(ICONSET, name) ? ICONSET[name] : null;
  const sz = Number(size) || 18, w0 = Number(sw) || 1.8;
  const head = `<svg class="i" width="${sz}" height="${sz}"`;
  if (!e) return `${head} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w0}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${Object.hasOwn(ICONS, name) ? ICONS[name] : ''}</svg>`;
  return `${head} viewBox="${e.v}" fill="none" stroke="currentColor" stroke-width="${Math.min(2, Math.max(1.25, w0 * 0.8)).toFixed(2)}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${e.d}</svg>`;
}
// Formats selon la langue (i18n.js) : mêmes noms qu'avant pour le reste de l'interface
export const fmtBytes = (n) => i18nBytes(n);
// Gigaoctets sans l'unité (ex. « 3,2 » / « 3.2 ») : l'unité vient avec le texte traduit
export const fmtGo = (n) => { const d = n < 10 * 1024 ** 3 ? 1 : 0; return fmtNum(n / 1024 ** 3, { minimumFractionDigits: d, maximumFractionDigits: d }); };
export function ago(ts) { return i18nAgo(ts); }
// Heures et minutes : « 2 h 05 » / « 2h 05m »
export const fmtHM = (s) => t('{h} h {m}', { h: Math.floor(s / 3600), m: String(Math.round((s % 3600) / 60)).padStart(2, '0') });
export const since = (ts) => {
  const s = Date.now() / 1000 - ts;
  if (s < 3600) return t('{n} min', { n: Math.max(1, Math.round(s / 60)) });
  return fmtHM(s);
};

/* Message temporaire. `actions` : { label, run } ou liste (ex. Annuler, Oui / Non). */
export function toast(msg, isErr = false, actions = null) {
  const el = document.createElement('div');
  el.className = 'toast' + (isErr ? ' err' : '');
  const text = document.createElement('span');
  text.className = 'grow';
  text.textContent = msg;
  el.append(text);
  const list = [].concat(actions || []);
  if (list.length) {
    el.classList.add('has-act');
    const row = document.createElement('div');
    row.className = 'row nowrap';
    row.style.gap = '6px';
    for (const a of list) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn sm';
      b.textContent = a.label;
      b.onclick = () => { el.remove(); a.run(); };
      row.append(b);
    }
    el.append(row);
  }
  $('#toasts').append(el);
  setTimeout(() => el.remove(), list.length ? 12000 : isErr ? 8000 : 3500);
}

class HttpError extends Error { constructor(msg, status, data = {}) { super(msg); this.status = status; this.data = data; } }

export async function api(method, path, body, raw = false) {
  const opts = { method, headers: { 'X-BlinkerCode': '1' } };
  if (body instanceof Blob || body instanceof ArrayBuffer) {
    opts.body = body;
  } else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(path, opts);
  if (r.status === 401 && path !== '/api/login') {
    renderLogin();
    throw new HttpError(t('Connexion requise'), 401);
  }
  const data = raw ? r : await r.json().catch(() => ({}));
  if (!r.ok) throw new HttpError(data.error || t('Erreur {status}', { status: r.status }), r.status, data);
  // Langue choisie sur le serveur (réglage du compte) : appliquée au démarrage
  if (path === '/api/me' && method === 'GET' && data?.language) syncLang(data.language);
  return data;
}
export const fail = (e) => { if (e.status !== 401 && !e.quiet) toast(e.message, true); };

/* --- boîtes de dialogue ---------------------------------------------------- */
export function ask({ title, label, value = '', placeholder = '', okLabel = t('Valider'), danger = false, text = '', type = 'text', inputmode = '', empty = false }) {
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.innerHTML = `<form method="dialog">
      <h2>${esc(title)}</h2>
      ${text ? `<p class="muted">${esc(text)}</p>` : ''}
      ${label ? `<label class="field"><span>${esc(label)}</span><input name="v" type="${type}" value="${esc(value)}" placeholder="${esc(placeholder)}" autocomplete="${type === 'password' ? 'current-password' : 'off'}"${inputmode ? ` inputmode="${inputmode}"` : ''}></label>` : ''}
      <div class="row" style="justify-content:flex-end">
        <button type="button" class="btn ghost" data-close>${t('Annuler')}</button>
        <button class="btn ${danger ? 'danger' : 'primary'}" value="ok">${esc(okLabel)}</button>
      </div></form>`;
    document.body.append(d);
    $('[data-close]', d).onclick = () => d.close('cancel');
    d.addEventListener('close', () => {
      const v = d.returnValue === 'ok' ? (label ? $('input', d).value.trim() : true) : null;
      d.remove();
      resolve(v || (empty && v === '' ? '' : null));
    });
    d.showModal();
    const inp = $('input', d);
    if (inp) { inp.focus(); inp.select(); }
  });
}
export const confirmBox = (title, text, okLabel = t('Confirmer')) => ask({ title, text, okLabel, danger: true });

/* ------------------------------------------------------------- état global */
export const THEMES = [['auto', t('Automatique')], ['dark', t('Sombre')], ['light', t('Clair')]];
export let themePref = 'auto';
try { themePref = localStorage.getItem('blinkercode.theme') || 'auto'; } catch (_) { /* défaut */ }
const lightQuery = window.matchMedia('(prefers-color-scheme: light)');
export function applyTheme(pref = themePref) {
  themePref = pref;
  const mode = pref === 'auto' ? (lightQuery.matches ? 'light' : 'dark') : pref;
  document.documentElement.dataset.theme = mode;
  requestAnimationFrame(() => $('meta[name=theme-color]')?.setAttribute('content', getComputedStyle(document.documentElement).getPropertyValue('--m-surface').trim() || '#0E1513'));
  try { localStorage.setItem('blinkercode.theme', pref); } catch (_) { /* rien */ }
}
lightQuery.addEventListener?.('change', () => { if (themePref === 'auto') applyTheme('auto'); });
applyTheme();

export let cleanups = [];
export let routeGen = 0;
export const isStale = (g) => g !== routeGen;
export const setHTML = (el, h) => { if (el && el._h !== h) { el.innerHTML = h; el._h = h; } };
export const onLeave = (fn) => cleanups.push(fn);
export function every(ms, fn) {
  const id = setInterval(() => { if (!document.hidden) fn(); }, ms);
  onLeave(() => clearInterval(id));
}
export let overview = null;
// Outil de déploiement (Coolify, Dokploy ou aucun) : mémorisé pour dessiner le menu sans attendre le serveur
export let DEPLOY = { provider: '', name: '', url: '', configured: false, features: {} };
export const DN = () => esc(DEPLOY.name || t('l’outil de déploiement'));
export function applyDeployNav() {
  const a = $('.nav a[href="#/deploiements"]');
  if (a) a.hidden = !DEPLOY.provider;
}
// Lien web seulement pour http(s) (une valeur venue d'une API tierce pourrait être « javascript:… »)
export const webUrl = (u) => { const s = String(u || '').trim(); return /^https?:\/\/[^\s"'<>]+$/i.test(s) ? s : ''; };
export const domainChip = (f) => (webUrl(f) ? `<a class="chip sm" href="${esc(webUrl(f))}" target="_blank" rel="noopener">${ic('globe', 14, 2)}${esc(f.trim().replace(/^https?:\/\//, ''))}</a>` : `<span class="chip sm">${esc(f)}</span>`);
// Nom et adresse de l'outil : seulement des valeurs connues (le cache du navigateur pourrait être modifié)
const DEPLOY_NAMES = { coolify: 'Coolify', dokploy: 'Dokploy' };
function cleanDeploy(d) {
  const provider = Object.hasOwn(DEPLOY_NAMES, d?.provider) ? d.provider : '';
  return { provider, name: DEPLOY_NAMES[provider] || '', url: webUrl(d?.url), configured: !!d?.configured, features: { ...(d?.features || {}) } };
}
export function setDeploy(d) {
  if (!d) return;
  d = cleanDeploy(d);
  const changed = d.provider !== DEPLOY.provider || d.configured !== DEPLOY.configured || d.name !== DEPLOY.name;
  DEPLOY = { ...DEPLOY, ...d, features: d.features || {} };
  try { localStorage.setItem('blinkercode.deploy', JSON.stringify(DEPLOY)); } catch (_) { /* rien */ }
  applyDeployNav();
  return changed;
}
try { DEPLOY = cleanDeploy(JSON.parse(localStorage.getItem('blinkercode.deploy') || '{}')); } catch (_) { /* défaut */ }

// Un module ne peut pas modifier la variable d’un autre : il passe par ces fonctions
export const setCleanups = (v) => { cleanups = v; };
export const setOverview = (v) => { overview = v; };
export const setRouteGen = (v) => { routeGen = v; };
