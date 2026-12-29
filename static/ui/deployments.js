// Page Déploiements.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, ask, confirmBox, DEPLOY, DN, enc, every, fail, ic, isStale, overview, routeGen, setHTML, toast, webUrl } from './core.js';
import { deployStatus, isoAgo } from './agents.js';
import { refreshOverview } from './direct.js';
import { bind } from './router.js';
import { menu } from './menus.js';
import { norm } from './palette.js';
import { pageHeader, projectIcon } from './common.js';
import { setSettingsTab } from './settings.js';

/* ------------------------------------------------------------- déploiements */
function deployMissing(main, title) {
  if (!DEPLOY.provider) {
    setSettingsTab('deploy'); try { localStorage.setItem('blinkercode.stab', 'deploy'); } catch (_) { /* rien */ }
    location.replace('#/parametres');
    return;
  }
  const link = `<a href="#/parametres">${t('Paramètres › Déploiement')}</a>`;
  const how = DEPLOY.provider === 'dokploy'
    ? t('Crée une clé d’API dans Dokploy ({path}) puis colle-la dans {link}.', { path: '<b>Settings › Profile › API/CLI</b>', link })
    : t('Crée un jeton d’API dans Coolify ({path}, permission {a} ou {b}) puis colle-le dans {link}.', { path: '<b>Keys &amp; Tokens</b> › API tokens', a: '<i>root</i>', b: '<i>write</i>', link });
  main.innerHTML = `${pageHeader(title, '')}<div class="notice">${t('{name} n’est pas encore relié.', { name: DN() })} ${how}</div>`;
}

const appLinks = (a) => (a.fqdn ? a.fqdn.split(',').map((f) => (webUrl(f) ? `<a href="${esc(webUrl(f))}" target="_blank" rel="noopener">${esc(f.trim().replace(/^https?:\/\//, ''))}</a>` : `<span>${esc(f)}</span>`)).join(' ') : `<span class="muted">${t('Aucun domaine')}</span>`);
const appIcon = (p) => (p ? projectIcon(p) : `<span class="picon">${ic('upload', 20, 2)}</span>`);
// Application à surveiller (arrêtée, dégradée, instable) : en haut de la page, avec ce qu'on peut faire
function appAlert(a, p) {
  const d = deployStatus(a), da = `data-uuid="${esc(a.uuid)}"`, stopped = /^exited|^stopped/i.test(a.status || '');
  return `<article class="appalert ${d.dot}" data-app="${esc(a.uuid)}">${appIcon(p)}
    <div class="two"><b>${stopped ? t('{name} est arrêté', { name: esc(a.name) }) : `${esc(a.name)} · ${esc(d.short)}`}</b><span class="sub">${appLinks(a)} · <span data-last="${esc(a.uuid)}">…</span></span></div>
    <div class="row app-acts">${stopped ? `<button class="btn primary" data-act="app-start" ${da}>${t('Démarrer')}</button>` : `<button class="btn primary" data-act="app-restart" ${da}>${t('Redémarrer')}</button>`}
      <button class="btn" data-act="deploy" ${da}>${t('Redéployer')}</button><button class="btn" data-act="app-logs" ${da}>${t('Voir les logs')}</button>
      <button class="btn icon" data-act="app-more" ${da} aria-label="${t('Plus d’actions pour {name}', { name: esc(a.name) })}">${ic('dotsV', 20)}</button></div></article>`;
}
function appRow(a, p) {
  const da = `data-uuid="${esc(a.uuid)}"`;
  return `<tr data-app="${esc(a.uuid)}"><td><span class="row nowrap" style="gap:14px">${appIcon(p)}<span class="stack" style="gap:0;min-width:0"><b class="ellipsis" title="${esc(a.source || '')}">${p ? `<a class="plain" href="#/projets/${enc(p.slug)}/deploiement">${esc(a.name)}</a>` : esc(a.name)}</b><span class="app-links">${appLinks(a)}</span></span></span></td>
    <td class="hide-sm"><span class="app-msg" data-last="${esc(a.uuid)}">…</span></td>
    <td class="hide-sm muted nowrap" data-when="${esc(a.uuid)}"></td>
    <td class="app-acts"><span class="row nowrap"><button class="btn" data-act="deploy" ${da}>${t('Déployer')}</button><button class="btn ghost" data-act="app-logs" ${da}>${t('Logs')}</button>
      <button class="btn icon" data-act="app-more" ${da} aria-label="${t('Plus d’actions pour {name}', { name: esc(a.name) })}">${ic('dotsV', 20)}</button></span></td></tr>`;
}
async function openAppHistory(a) {
  const d = document.createElement('dialog');
  d.className = 'wide';
  d.innerHTML = `<div class="stack" style="gap:12px"><div class="row" style="justify-content:space-between"><h2 style="margin:0">${t('Déploiements')} · ${esc(a.name)}</h2><button class="btn icon" data-x="close" aria-label="${t('Fermer')}">${ic('x', 20)}</button></div>
    <div id="ah"><div class="skeleton"><span class="spin"></span></div></div></div>`;
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => { if (e.target === d || e.target.closest('[data-x=close]')) d.close(); });
  d.showModal();
  const deps = await api('GET', `/api/deploy/apps/${enc(a.uuid)}/deployments`).catch(() => []);
  $('#ah', d).innerHTML = deps.length ? deps.map(depRow).join('') : `<div class="empty small">${t('Pas d’historique.')}</div>`;
}

const depRow = (x) => {
  const ok = /finished|success/i.test(x.status), bad = /fail|error|cancel/i.test(x.status);
  return `<div class="dep-row"><span class="dot ${ok ? 'ok' : bad ? 'err' : 'warn'}"></span><span class="ellipsis" style="flex:1;min-width:0">${esc(x.label || x.message || x.status)}</span><span class="pill sm ${ok ? 'ok' : bad ? 'err' : 'warn'}">${esc(x.status_label || x.status)}</span><span class="small muted nowrap">${isoAgo(x.created)}</span></div>`;
};

/* Domaines d'une appli déployée : URL complètes, séparées par des virgules ; redéploiement pour appliquer */
export function editDomains(a, suffix = '') {
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.innerHTML = `<form method="dialog" class="stack" style="gap:16px">
      <h2 style="margin:0">${t('Domaines')} · ${esc(a.name)}</h2>
      <label class="field"><span>${t('URL complètes (plusieurs séparées par des virgules)')}</span><input name="domains" class="mono" value="${esc(a.fqdn || '')}" placeholder="https://${esc(a.name || 'app')}.${esc(suffix || t('exemple.fr'))}" autocomplete="off" spellcheck="false">
        <span class="hint">${t('Le proxy de {name} sert ces adresses et crée leurs certificats HTTPS.', { name: DN() })} ${suffix ? t('Le DNS doit pointer vers le serveur (par ex. {pattern}).', { pattern: `*.${esc(suffix)}` }) : t('Le DNS doit pointer vers le serveur.')}</span></label>
      <label class="row small" style="gap:8px"><input type="checkbox" class="chk" name="redeploy" checked>${t('Redéployer pour appliquer')}</label>
      <div class="row" style="justify-content:flex-end;gap:8px"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn primary" value="ok">${ic('check', 18, 2)}${t('Enregistrer')}</button></div>
    </form>`;
    document.body.append(d);
    const f = $('form', d);
    $('[data-close]', d).onclick = () => d.close('cancel');
    f.onsubmit = async (e) => {
      e.preventDefault();
      const btn = $('button[value=ok]', d);
      btn.disabled = true;
      try {
        await api('POST', `/api/deploy/apps/${enc(a.uuid)}/domains`, { domains: f.domains.value.trim(), redeploy: f.redeploy.checked });
        toast(f.redeploy.checked ? t('Domaines enregistrés, redéploiement lancé') : t('Domaines enregistrés'));
        d.close('ok');
      } catch (err) { fail(err); btn.disabled = false; }
    };
    d.addEventListener('close', () => { const ok = d.returnValue === 'ok'; d.remove(); resolve(ok); });
    d.showModal();
    f.domains.focus();
  });
}

async function openAppLogs(a) {
  const d = document.createElement('dialog');
  d.className = 'wide';
  d.innerHTML = `<div class="stack" style="gap:12px">
    <div class="row" style="justify-content:space-between"><h2 style="margin:0">${t('Logs')} · ${esc(a.name)}</h2>
      <div class="row nowrap" style="gap:8px"><label class="row small nowrap" style="gap:6px"><input type="checkbox" class="chk" id="lg-follow" checked>${t('Suivre')}</label>
      <button class="btn icon" data-x="close" aria-label="${t('Fermer')}">${ic('x', 20)}</button></div></div>
    <pre class="journal big" id="lg-box" style="max-height:65vh;height:65vh">${t('Chargement…')}</pre></div>`;
  document.body.append(d);
  let timer = null;
  d.addEventListener('close', () => { clearInterval(timer); d.remove(); });
  d.addEventListener('click', (e) => { if (e.target === d || e.target.closest('[data-x=close]')) d.close(); });
  d.showModal();
  const box = $('#lg-box', d);
  const load = async () => {
    let txt;
    try { txt = (await api('GET', `/api/deploy/apps/${enc(a.uuid)}/logs?lines=400`)).logs || t('(aucun log)'); } catch (e) { txt = e.message; }
    const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 30 || box.textContent === t('Chargement…');
    if (box.textContent !== txt) box.textContent = txt;
    if (atEnd) box.scrollTop = box.scrollHeight;
  };
  await load();
  timer = setInterval(() => { if ($('#lg-follow', d)?.checked && !document.hidden) load(); }, 3000);
}

export async function viewDeployments(main) {
  const gen = routeGen;
  if (!overview) await refreshOverview();
  if (isStale(gen)) return;
  if (!overview?.deploy?.configured) return deployMissing(main, t('Déploiements'));
  let projects = await api('GET', '/api/projects').catch(() => []);
  const settings = await api('GET', '/api/settings').catch(() => ({}));
  if (isStale(gen)) return;
  let query = '';
  main.innerHTML = `${pageHeader(t('Déploiements'), `<span id="dep-sum">${t('Tes applications {name}', { name: DN() })}</span>`,
    `<button class="btn icon" data-act="reload" aria-label="${t('Actualiser')}" title="${t('Actualiser')}">${ic('refresh', 22)}</button>${DEPLOY.url ? `<a class="btn" href="${esc(DEPLOY.url)}" target="_blank" rel="noopener">${t('Ouvrir {name}', { name: DN() })}${ic('external', 18, 2)}</a>` : ''}`)}
    <div id="running"></div>
    <div id="alerts" class="stack"></div>
    <div class="toolbar" id="dbar" hidden><h2 class="grow">${t('En ligne')}</h2>
      <label class="searchbox">${ic('search', 20, 2)}<span class="sr">${t('Filtrer les applications')}</span><input type="search" id="dq" placeholder="${t('Filtrer par nom ou domaine')}" autocomplete="off"></label></div>
    <div id="apps"><div class="skeleton"><span class="spin"></span></div></div>`;
  let apps = [], keys = '';
  const last = new Map();
  const proj = (slug) => projects.find((p) => p.slug === slug);
  const bad = (a) => deployStatus(a).dot !== 'ok';
  const fillLast = () => {
    for (const el of $$('[data-last]', main)) { const x = last.get(el.dataset.last); if (x !== undefined) { el.textContent = x ? x.label || x.message || x.status_label || x.status : t('Jamais déployée'); el.title = el.textContent; } }
    for (const el of $$('[data-when]', main)) el.textContent = isoAgo(last.get(el.dataset.when)?.created);
  };
  const loadLast = async (a) => {
    const deps = await api('GET', `/api/deploy/apps/${enc(a.uuid)}/deployments`).catch(() => []);
    last.set(a.uuid, deps[0] || null);
    fillLast();
  };
  const draw = () => {
    const q = norm(query);
    const ok = apps.filter((a) => !bad(a) && (!q || norm(`${a.name} ${a.fqdn} ${a.source} ${proj(a.project)?.name || ''}`).includes(q)));
    setHTML($('#alerts'), apps.filter(bad).map((a) => appAlert(a, proj(a.project))).join(''));
    $('#dbar').hidden = !apps.some((a) => !bad(a));
    setHTML($('#apps'), !apps.length ? `<div class="empty card">${t('Aucune application dans {name}. Crée-en une depuis un nouveau projet (option « Créer l’application dans {name} »).', { name: DN() })}</div>`
      : ok.length ? `<div class="card" style="overflow:hidden"><table class="table apptable"><thead><tr><th>${t('Application')}</th><th class="hide-sm">${t('Dernier déploiement')}</th><th class="hide-sm">${t('Quand')}</th><th><span class="sr">${t('Actions')}</span></th></tr></thead><tbody>${ok.map((a) => appRow(a, proj(a.project))).join('')}</tbody></table></div>`
        : q ? `<div class="empty card">${t('Aucune application ne correspond.')}</div>` : '');
    fillLast();
  };
  $('#dq').oninput = (e) => { query = e.target.value; draw(); };
  const load = async (fresh) => {
    try {
      apps = await api('GET', `/api/deploy/apps${fresh ? '?fresh=1' : ''}`);
      if (isStale(gen)) return;
      const n = apps.filter(bad).length;
      $('#dep-sum').textContent = apps.length ? `${tp(apps.length, '{n} application sur {name}', '{n} applications sur {name}', { name: DEPLOY.name })}${n ? `, ${tp(n, 'dont {n} à surveiller', 'dont {n} à surveiller')}` : ''}` : t('Tes applications {name}', { name: DEPLOY.name });
      draw();
      const k = apps.map((a) => `${a.uuid}:${a.status}`).join('|');
      if (k !== keys) { keys = k; apps.forEach(loadLast); }
    } catch (e) { setHTML($('#apps'), `<div class="notice err">${esc(e.message)}</div>`); }
    try {
      const running = await api('GET', '/api/deploy/deployments');
      setHTML($('#running'), running.length ? `<div class="notice warn row" style="gap:10px"><span class="spin" style="color:var(--warn)"></span>${running.map((d) => t('{app} : {status}', { app: esc(d.app || t('Application')), status: esc(d.status === 'in_progress' ? t('déploiement en cours') : d.status === 'queued' ? t('en file d’attente') : d.status) })).join(' · ')}</div>` : '');
      if (running.length) apps.forEach(loadLast);
    } catch (_) { /* rien */ }
  };
  const act = async (uuid, action, msg) => {
    try { await api('POST', `/api/deploy/apps/${enc(uuid)}/${action}`); toast(msg); setTimeout(() => load(true), 1500); } catch (e) { fail(e); }
  };
  bind(main, {
    reload: () => load(true),
    deploy: async (el) => {
      el.disabled = true;
      try { await api('POST', '/api/deploy/deploy', { uuid: el.dataset.uuid }); toast(t('Déploiement lancé')); setTimeout(() => load(true), 1500); } catch (e) { fail(e); }
      el.disabled = false;
    },
    'app-start': (el) => act(el.dataset.uuid, 'start', t('Démarrage demandé')),
    'app-restart': (el) => act(el.dataset.uuid, 'restart', t('Redémarrage demandé')),
    'app-domains': async (el) => { const a = apps.find((x) => x.uuid === el.dataset.uuid); if (a && await editDomains(a, settings.domain_suffix)) setTimeout(() => load(true), 1200); },
    'app-logs': (el) => { const a = apps.find((x) => x.uuid === el.dataset.uuid); if (a) openAppLogs(a); },
    'app-more': (el) => {
      const a = apps.find((x) => x.uuid === el.dataset.uuid);
      if (!a) return;
      const stopped = /^exited|^stopped/i.test(a.status || '');
      menu(el, [
        { label: t('Déployer'), icon: 'upload', run: () => main.querySelector(`[data-act=deploy][data-uuid="${CSS.escape(a.uuid)}"]`)?.click() },
        { label: t('Logs'), icon: 'term', run: () => main.querySelector(`[data-act=app-logs][data-uuid="${CSS.escape(a.uuid)}"]`)?.click() },
        { label: t('Historique'), icon: 'clock', run: () => openAppHistory(a) },
        { label: t('Redémarrer'), icon: 'refresh', run: () => act(a.uuid, 'restart', t('Redémarrage demandé')) },
        stopped ? { label: t('Démarrer'), icon: 'play', run: () => act(a.uuid, 'start', t('Démarrage demandé')) }
          : { label: t('Arrêter'), icon: 'stop', danger: true, run: async () => { if (await confirmBox(t('Arrêter {name} ?', { name: a.name }), t('L’application ne répondra plus jusqu’à son prochain démarrage.'), t('Arrêter'))) act(a.uuid, 'stop', t('Arrêt demandé')); } },
        { label: t('Reconstruire sans cache'), icon: 'upload', run: async () => { try { await api('POST', '/api/deploy/deploy', { uuid: a.uuid, force: true }); toast(t('Reconstruction lancée')); setTimeout(() => load(true), 1500); } catch (e) { fail(e); } } },
        { label: t('Modifier les domaines'), icon: 'globe', run: async () => { if (await editDomains(a, settings.domain_suffix)) setTimeout(() => load(true), 1200); } },
        a.project ? { label: t('Voir le projet'), icon: 'folderOpen', run: () => { location.hash = `#/projets/${enc(a.project)}/deploiement`; } } : null,
        { label: t('Supprimer l’application…'), icon: 'trash', danger: true, run: async () => {
          const typed = await ask({ title: t('Supprimer {name} ?', { name: a.name }), text: t('L’application est supprimée de {name} avec ses conteneurs, ses volumes (données) et sa configuration. C’est définitif. Le dossier du projet dans BlinkerCode n’est pas touché.', { name: DEPLOY.name }), label: t('Tape « {name} » pour confirmer', { name: a.name }), okLabel: t('Supprimer'), danger: true });
          if (typed === null) return;
          if (typed !== a.name) { toast(t('Nom différent : rien n’a été supprimé'), true); return; }
          try { await api('DELETE', `/api/deploy/apps/${enc(a.uuid)}`, { confirm: a.uuid }); toast(t('{app} supprimée de {name}', { app: a.name, name: DEPLOY.name })); load(true); } catch (e) { fail(e); }
        } },
      ]);
    },
  });
  await load(false);
  every(8000, () => load(false));
}
