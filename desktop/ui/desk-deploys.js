// Déploiements (Coolify ou Dokploy) : suivre, redéployer, redémarrer, lire les journaux. Le reste demande l'interface web.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, api, confirmBox, domainChip, enc, every, fail, ic, isStale, routeGen, setHTML, toast } from './core.js';
import { deployStatus, isoAgo } from './agents.js';
import { pageHeader, projectIcon } from './common.js';
import { norm } from './palette.js';
import { bind } from './router.js';
import { projIndex } from './shell.js';

const doing = (d) => ['in_progress', 'queued', 'running'].includes(d.status);
const tone = (s) => (['finished', 'done', 'success'].includes(s) ? 'c-ok' : ['failed', 'error'].includes(s) ? 'c-err' : 'muted');

/** Une application : son état, ses déploiements, ses journaux. */
export function appDialog(a, onChange = () => {}) {
  const d = document.createElement('dialog'), base = `/api/deploy/apps/${enc(a.uuid)}`;
  let list = null, logs = null, follow = true, timer = 0, alive = true;
  d.className = 'wide';
  const draw = () => {
    const s = deployStatus(a), box = $('.journal', d), end = !box || box.scrollHeight - box.scrollTop - box.clientHeight < 30, top = box?.scrollTop;
    setHTML(d, `<div class="tdlg"><header class="tdlg-h"><span class="dot ${s.dot}"></span><div class="two"><h2>${esc(a.name)}</h2><span class="sub">${esc([s.short, a.source].filter(Boolean).join(' · '))}</span></div><button type="button" class="btn icon" data-x="close" aria-label="${t('Fermer')}">${ic('x', 20, 2)}</button></header><div class="dep-in">
      <div class="row" style="gap:8px"><button type="button" class="btn primary" data-x="deploy">${ic('upload', 18, 2)}${t('Redéployer')}</button><button type="button" class="btn" data-x="restart">${ic('refresh', 18, 2)}${t('Redémarrer')}</button><span class="grow"></span>
        <div class="seg sm" role="group" aria-label="${t('Affichage')}"><button type="button" data-x="list" aria-pressed="${logs === null}">${t('Déploiements')}</button><button type="button" data-x="logs" aria-pressed="${logs !== null}">${t('Logs')}</button></div></div>
      ${a.fqdn ? `<div class="row" style="gap:6px">${String(a.fqdn).split(',').map(domainChip).join('')}</div>` : ''}
      ${logs !== null ? `<pre class="journal big" tabindex="0">${esc(logs || t('Chargement…'))}</pre>` : list === null ? '<div class="skeleton"><span class="spin"></span></div>'
    : list.map((x) => `<div class="trow"><span class="two grow"><span class="ellipsis">${esc(x.label || x.commit || t('Déploiement'))}</span><span class="sub">${esc([x.commit, isoAgo(x.created)].filter(Boolean).join(' · '))}</span></span><span class="small ${tone(x.status)}">${doing(x) ? '<span class="spin sm"></span> ' : ''}${esc(x.status_label || x.status)}</span></div>`).join('') || `<div class="empty small">${t('Aucun déploiement.')}</div>`}</div></div>`);
    const now = $('.journal', d);
    if (now) now.scrollTop = end ? now.scrollHeight : top;
  };
  const load = async () => {
    clearTimeout(timer);
    try {
      if (logs !== null) logs = (await api('GET', `${base}/logs?lines=400`)).logs || t('(aucun log)');
      else {
        const was = list?.some(doing);
        list = await api('GET', `${base}/deployments`);
        if (was && !list.some(doing)) onChange();
      }
    } catch (e) { if (logs !== null) logs = e.message; else { list ||= []; fail(e); } }
    if (!alive) return;
    follow = logs !== null || list.some(doing);
    draw();
    if (follow) timer = setTimeout(load, 4000);
  };
  d.onclick = async (e) => {
    const x = e.target.closest('[data-x]')?.dataset.x;
    if (e.target === d || x === 'close') { d.close(); return; }
    if (x === 'list' || x === 'logs') { logs = x === 'logs' ? '' : null; draw(); load(); return; }
    if (x !== 'deploy' && x !== 'restart') return;
    const again = x === 'restart';
    if (!await confirmBox(again ? t('Redémarrer {name} ?', { name: a.name }) : t('Redéployer {name} ?', { name: a.name }), again ? t('L’application sera coupée quelques instants.') : t('Une nouvelle version est construite à partir du dépôt, puis remplace celle en ligne.'), again ? t('Redémarrer') : t('Redéployer'))) return;
    try {
      if (again) await api('POST', `${base}/restart`); else await api('POST', '/api/deploy/deploy', { uuid: a.uuid });
      toast(again ? t('Redémarrage demandé') : t('Déploiement lancé'));
      logs = null; draw();
      setTimeout(() => { if (alive) load(); onChange(); }, 1500);
    } catch (err) { fail(err); }
  };
  d.addEventListener('close', () => { alive = false; clearTimeout(timer); d.remove(); });
  document.body.append(d);
  draw();
  d.showModal();
  load();
}

export async function viewDeploys(main) {
  const g = routeGen;
  main.innerHTML = `${pageHeader(t('Déploiements'), '<span id="dep-sum"></span>', `<button type="button" class="btn icon" data-act="reload" aria-label="${t('Actualiser')}" title="${t('Actualiser')}">${ic('refresh', 22)}</button>`)}
    <div class="toolbar" id="dbar" hidden><label class="searchbox">${ic('search', 20, 2)}<span class="sr">${t('Filtrer les applications')}</span><input type="search" id="dq" placeholder="${t('Filtrer par nom ou domaine')}" autocomplete="off"></label></div>
    <section class="card dep-list" id="apps"><div class="skeleton"><span class="spin"></span></div></section>`;
  let apps = [], q = '';
  const draw = () => {
    const bad = (a) => deployStatus(a).dot !== 'ok', n = apps.filter(bad).length;
    $('#dep-sum').textContent = apps.length ? `${tp(apps.length, '{n} application', '{n} applications')}${n ? `, ${tp(n, 'dont {n} à surveiller', 'dont {n} à surveiller')}` : ''}` : '';
    $('#dbar').hidden = apps.length < 6;
    const list = apps.filter((a) => !q || norm(`${a.name} ${a.fqdn} ${a.source} ${projIndex.get(a.project)?.name || ''}`).includes(q)).sort((a, b) => bad(b) - bad(a) || a.name.localeCompare(b.name));
    setHTML($('#apps'), list.map((a) => { const s = deployStatus(a), p = projIndex.get(a.project); return `<button type="button" class="ag-row" data-act="app" data-id="${esc(a.uuid)}">${p ? projectIcon(p) : `<span class="picon">${ic('globe', 20, 2)}</span>`}<span class="two"><span class="ellipsis">${esc(a.name)}</span><span class="sub ellipsis">${esc([p?.name, a.fqdn || a.source].filter(Boolean).join(' · '))}</span></span><span class="row nowrap small ${s.cls}" style="gap:8px;flex:none"><span class="dot ${s.dot}"></span>${esc(s.short)}</span></button>`; }).join('')
      || `<div class="empty">${apps.length ? t('Aucune application ne correspond.') : t('Aucune application.')}</div>`);
  };
  const load = async (fresh) => {
    try { const l = await api('GET', `/api/deploy/apps${fresh ? '?fresh=1' : ''}`); if (isStale(g)) return; apps = l; draw(); } catch (e) { if (!isStale(g) && !apps.length) setHTML($('#apps'), `<div class="empty">${esc(e.message)}</div>`); }
  };
  $('#dq').oninput = (e) => { q = norm(e.target.value.trim()); draw(); };
  bind(main, { reload: () => load(true), app: (el) => { const a = apps.find((x) => x.uuid === el.dataset.id); if (a) appDialog(a, () => { if (!isStale(g)) load(true); }); } });
  await load();
  every(10000, () => load());
}
