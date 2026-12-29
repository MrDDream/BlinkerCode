// Comptes Git.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, ask, fail, ic } from './core.js';
import { norm } from './palette.js';
import { setSettingsTab } from './settings.js';

/* ------------------------------------------------------------- comptes Git */
export const FORGES = [['github', 'GitHub', 'https://github.com'], ['gitlab', 'GitLab', 'https://gitlab.com'], ['codeberg', 'Codeberg', 'https://codeberg.org'], ['forgejo', 'Forgejo', ''], ['gitea', 'Gitea', '']];
export const forgeName = (k) => (FORGES.find((f) => f[0] === k) || [k, k])[1];
export const forgeLogo = (k, size = 20) => `<img class="svc-logo${k === 'github' ? ' inv-dark' : ''}" src="/logos/${k}.svg" alt="" width="${size}" height="${size}" style="width:${size}px;height:${size}px">`;
export const hostOf = (u) => { try { return new URL(u).host; } catch (_) { return u; } };

/* Dépôt distant : forge (pour le logo), « propriétaire/dépôt » et page web */
export function remoteInfo(url, accounts = []) {
  if (!url) return null;
  let host = '', path = '';
  const ssh = url.match(/^[\w.-]+@([^:]+):(.+)$/);
  try {
    if (ssh) { host = ssh[1]; path = ssh[2]; } else { const u = new URL(url); host = u.host; path = u.pathname; }
  } catch (_) { return { name: url, web: '', kind: null }; }
  path = path.replace(/^\/+/, '').replace(/\.git$/, '').replace(/\/+$/, '');
  const known = { 'github.com': 'github', 'gitlab.com': 'gitlab', 'codeberg.org': 'codeberg' };
  const kind = known[host.toLowerCase()] || accounts.find((a) => hostOf(a.url).toLowerCase() === host.toLowerCase())?.kind || null;
  return { name: path || host, host, web: `https://${host}/${path}`, kind };
}

/* Choisir un dépôt dans un compte lié. Renvoie { repo, account }, { url } (saisie à la main) ou null. */
export function importDialog({ title = t('Importer un dépôt'), allowUrl = false } = {}) {
  return new Promise(async (resolve) => {
    const d = document.createElement('dialog');
    d.className = 'wide';
    d.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
    document.body.append(d);
    let picked = null;
    d.addEventListener('close', () => { d.remove(); resolve(picked); });
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
    d.showModal();
    let accounts = [];
    try { accounts = await api('GET', '/api/forges'); } catch (e) { fail(e); }
    const head = `<div class="row" style="justify-content:space-between"><h2 style="margin:0">${esc(title)}</h2><div class="row nowrap" style="gap:8px">${allowUrl ? `<button type="button" class="btn ghost" data-x="url">${ic('edit', 18, 2)}${t('Saisir une adresse')}</button>` : ''}<button type="button" class="btn icon" data-x="close" aria-label="${t('Fermer')}">${ic('x', 20)}</button></div></div>`;
    if (!accounts.length) {
      d.innerHTML = `<div class="stack" style="gap:16px">${head}<div class="empty stack" style="align-items:center;gap:14px">${t('Aucun compte Git n’est lié à BlinkerCode.')}
        <span class="small muted">${t('GitHub, GitLab, Gitea, Forgejo ou Codeberg : ajoute-le dans Paramètres › Git avec un jeton d’accès.')}</span>
        <button type="button" class="btn primary" data-x="settings">${ic('branch', 18, 2)}${t('Lier un compte')}</button></div></div>`;
    } else {
      d.innerHTML = `<div class="stack imp" style="gap:12px">${head}
        <div class="row" style="gap:8px" role="group" aria-label="${t('Compte')}">${accounts.map((a, i) => `<button type="button" class="chip" data-acc="${i}" aria-pressed="${i === 0}">${forgeLogo(a.kind, 18)}${esc(a.user)}<span class="small muted">${esc(hostOf(a.url))}</span></button>`).join('')}</div>
        <div class="row" style="gap:8px"><label class="searchbox grow">${ic('search', 20, 2)}<span class="sr">${t('Chercher un dépôt')}</span><input type="search" id="imp-q" placeholder="${t('Chercher un dépôt')}" autocomplete="off"></label>
          <button type="button" class="btn icon" data-x="refresh" aria-label="${t('Actualiser la liste')}" title="${t('Actualiser')}">${ic('refresh', 20)}</button></div>
        <div class="imp-list" id="imp-list"><div class="skeleton"><span class="spin"></span></div></div></div>`;
    }
    const cache = new Map();
    let cur = 0, shown = [];
    const draw = () => {
      const list = cache.get(cur);
      const box = $('#imp-list', d);
      if (!box) return;
      if (!list) { box.innerHTML = '<div class="skeleton"><span class="spin"></span></div>'; return; }
      if (list.error) { box.innerHTML = `<div class="notice err">${esc(list.error)}</div>`; return; }
      const q = norm($('#imp-q', d).value);
      shown = list.filter((r) => !q || norm(`${r.full_name} ${r.description}`).includes(q)).slice(0, 200);
      box.innerHTML = shown.length ? shown.map((r, i) => `<button type="button" class="list-row imp-row" data-i="${i}">
          <span class="lead sq" aria-hidden="true">${ic(r.private ? 'lock' : 'branch', 20, 2)}</span>
          <span class="two" style="flex:1;min-width:0"><span class="ellipsis">${esc(r.full_name)}</span><span class="sub ellipsis">${esc(r.description || t('Pas de description'))}</span></span>
          <span class="row nowrap" style="gap:6px">${r.private ? `<span class="pill sm">${t('privé')}</span>` : ''}${r.fork ? `<span class="pill sm">${t('fork')}</span>` : ''}${r.archived ? `<span class="pill sm warn">${t('archivé')}</span>` : ''}${r.language ? `<span class="small muted hide-sm">${esc(r.language)}</span>` : ''}</span>
          <span class="small muted nowrap hide-sm">${r.updated ? ago(Date.parse(r.updated) / 1000) : ''}</span></button>`).join('')
        : `<div class="empty small">${list.length ? t('Aucun dépôt ne correspond.') : t('Aucun dépôt sur ce compte.')}</div>`;
    };
    const load = async (i, fresh = false) => {
      cur = i;
      if (fresh) cache.delete(i);
      draw();
      if (!cache.has(i)) {
        try { cache.set(i, await api('GET', `/api/forges/${accounts[i].id}/repos${fresh ? '?fresh=1' : ''}`)); } catch (e) { cache.set(i, { error: e.message }); }
        if (cur === i) draw();
      }
    };
    d.onclick = (e) => {
      if (e.target === d) { d.close(); return; }
      const b = e.target.closest('[data-x], [data-acc], [data-i]');
      if (!b) return;
      if (b.dataset.x === 'close') d.close();
      else if (b.dataset.x === 'url') {
        ask({ title: t('Adresse du dépôt'), label: t('URL HTTPS ou SSH'), placeholder: t('https://github.com/utilisateur/depot.git'), okLabel: t('Relier') })
          .then((url) => { if (url) { picked = { url }; d.close(); } });
      } else if (b.dataset.x === 'settings') { setSettingsTab('git'); try { localStorage.setItem('blinkercode.stab', 'git'); } catch (_) { /* rien */ } d.close(); location.hash = '#/parametres'; }
      else if (b.dataset.x === 'refresh') load(cur, true);
      else if (b.dataset.acc !== undefined) { $$('[data-acc]', d).forEach((x) => x.setAttribute('aria-pressed', String(x === b))); load(+b.dataset.acc); }
      else if (b.dataset.i !== undefined) { picked = { repo: shown[+b.dataset.i], account: accounts[cur] }; d.close(); }
    };
    if (accounts.length) {
      $('#imp-q', d).oninput = draw;
      $('#imp-q', d).focus();
      load(0);
    }
  });
}
