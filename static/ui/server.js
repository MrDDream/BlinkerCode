// Page Serveur.
import { fmtNum, t, tp } from '../i18n.js';
import { areaChart } from '../chart.js';
import { esc } from '../load.js';
import { onLive } from '../live.js';
import { $, ago, api, confirmBox, DEPLOY, DN, enc, every, fail, fmtBytes, fmtGo, ic, isStale, onLeave, routeGen, setHTML, toast } from './core.js';
import { deployStatus } from './agents.js';
import { bind } from './router.js';
import { pageHeader } from './common.js';

/* ------------------------------------------------------------------ serveur */
export async function viewServer(main) {
  const gen = routeGen;
  const RANGES = [[1, t('{n} h', { n: 1 })], [6, t('{n} h', { n: 6 })], [12, t('{n} h', { n: 12 })], [24, t('{n} h', { n: 24 })], [72, t('{n} j', { n: 3 })], [168, t('{n} j', { n: 7 })], [336, t('{n} j', { n: 14 })], [720, t('{n} j', { n: 30 })]];
  let hours = 24;
  try { hours = +localStorage.getItem('blinkercode.range') || 24; } catch (_) { /* défaut */ }
  if (!RANGES.some((r) => r[0] === hours)) hours = 24;
  main.innerHTML = `${pageHeader(t('Serveur'), DEPLOY.provider ? t('Moyennes de charge jusqu’à 30 jours, ressources {name} et corbeille.', { name: DN() }) : t('Moyennes de charge jusqu’à 30 jours et corbeille.'),
    `<label class="rangesel">${ic('clock', 18, 2)}<span class="sr">${t('Période')}</span><select id="ranges" data-act="range">
      <optgroup label="${t('Heures')}">${[[1, t('Dernière heure')], [6, t('{n} dernières heures', { n: 6 })], [12, t('{n} dernières heures', { n: 12 })], [24, t('{n} dernières heures', { n: 24 })]].map(([h, l]) => `<option value="${h}">${l}</option>`).join('')}</optgroup>
      <optgroup label="${t('Jours')}">${[[72, t('{n} derniers jours', { n: 3 })], [168, t('{n} derniers jours', { n: 7 })], [336, t('{n} derniers jours', { n: 14 })], [720, t('{n} derniers jours', { n: 30 })]].map(([h, l]) => `<option value="${h}">${l}</option>`).join('')}</optgroup>
    </select>${ic('chevronDown', 16, 2)}</label>`)}
    <div class="kpis" id="kpis"></div>
    <div class="split">
      <section class="card card-pad stack"><div class="row" style="justify-content:space-between;align-items:baseline"><h2>${t('Processeur')}</h2><span style="font-size:24px;line-height:32px" id="now-cpu" title="${t('En ce moment')}"></span></div><div id="ch-cpu"></div></section>
      <section class="card card-pad stack"><div class="row" style="justify-content:space-between;align-items:baseline"><h2>${t('Mémoire')}</h2><span style="font-size:24px;line-height:32px" id="now-mem" title="${t('En ce moment')}"></span></div><div id="ch-mem"></div></section>
    </div>
    ${DEPLOY.provider ? `<section class="card" style="overflow:hidden;padding-bottom:8px"><div class="card-head"><h2>${t('Ressources {name}', { name: DN() })}</h2><button class="btn" data-act="res-refresh">${ic('refresh', 18, 2)}${t('Actualiser')}</button></div><div id="res"><div class="skeleton"><span class="spin"></span></div></div></section>` : ''}
    <section class="card" style="overflow:hidden;padding-bottom:8px"><div class="card-head"><h2>${t('Corbeille')}</h2><span class="row" id="trash-act"></span></div><div id="trash"><div class="skeleton"><span class="spin"></span></div></div></section>`;
  const pct = (v) => (v === null || v === undefined ? '—' : t('{n} %', { n: fmtNum(Math.round(v * 10) / 10) }));
  let lastMetrics = null;
  // Courbes à la largeur réelle des cartes : redessinées quand la fenêtre change de taille
  const drawGraphs = () => {
    const m = lastMetrics;
    if (!m || !$('#ch-cpu')) return;
    const gap = Math.max(300, ((hours * 3600) / 180) * 2.5);
    const to = Date.now() / 1000, from = to - hours * 3600;
    const opts = (box, label, i, j) => areaChart(m.points.map((p) => [p[0], p[i]]), { label, gap, caption: false, from, to,
      width: box.clientWidth, height: box.clientWidth < 420 ? 160 : 190, peaks: hours > 1 ? m.points.map((p) => [p[0], p[j]]) : null });
    setHTML($('#ch-cpu'), opts($('#ch-cpu'), t('Processeur'), 1, 4));
    setHTML($('#ch-mem'), opts($('#ch-mem'), t('Mémoire'), 2, 5));
  };
  let rsz = 0;
  const onResize = () => { clearTimeout(rsz); rsz = setTimeout(drawGraphs, 150); };
  window.addEventListener('resize', onResize);
  onLeave(() => window.removeEventListener('resize', onResize));
  const drawCharts = async () => {
    if ($('#ranges')) $('#ranges').value = String(hours);
    let m;
    try { m = await api('GET', `/api/metrics?hours=${hours}`); } catch (_) { return; }
    if (isStale(gen)) return;
    lastMetrics = m;
    drawGraphs();
    const s = m.summary;
    const range = RANGES.find((r) => r[0] === hours)[1];
    setHTML($('#kpis'), s ? [
      [t('Processeur moyen'), pct(s.cpu), t('sur {range}', { range })], [t('Pic processeur'), pct(s.cpu_max), t('moyenne minute la plus haute')],
      [t('Mémoire moyenne'), pct(s.mem), t('sur {range}', { range })], [t('Pic mémoire'), pct(s.mem_max), t('moyenne minute la plus haute')],
      [t('Disque'), pct(s.disk), s.disk === null ? t('mesuré depuis cette mise à jour') : t('moyenne sur {range}', { range })],
    ].map(([l, v, sub]) => `<div class="kpi"><span>${l}</span><b>${v}</b><small>${sub}</small></div>`).join('')
      : `<div class="empty small">${t('Pas encore de mesures sur cette période : une par minute, l’historique se remplit tout seul.')}</div>`);
  };
  const drawRes = async (fresh = false) => {
    if (!$('#res')) return;
    let list;
    try { list = await api('GET', `/api/deploy/resources${fresh ? '?fresh=1' : ''}`); } catch (e) {
      if (!isStale(gen)) setHTML($('#res'), `<div class="empty small">${esc(e.message)} · <a href="#/parametres">${t('Paramètres')}</a></div>`);
      return;
    }
    if (isStale(gen)) return;
    const TYPES = { application: t('Application'), service: t('Service'), 'standalone-postgresql': 'PostgreSQL', 'standalone-mysql': 'MySQL', 'standalone-mariadb': 'MariaDB', 'standalone-redis': 'Redis', 'standalone-mongodb': 'MongoDB' };
    setHTML($('#res'), list.length ? list.map((r) => {
      const d = deployStatus(r);
      return `<div class="list-row"><span class="lead sq" aria-hidden="true">${ic(r.type === 'application' ? 'code' : r.type === 'service' ? 'server' : 'db', 20, 2)}</span><span class="two"><span class="ellipsis">${esc(r.name)}</span><span class="sub">${esc(TYPES[r.type] || r.type)}</span></span><span class="pill ${d.dot}"><span class="dot"></span>${esc(d.short)}</span></div>`;
    }).join('') : `<div class="empty small">${t('Aucune ressource dans {name}.', { name: DN() })}</div>`);
  };
  const drawTrash = async () => {
    let items;
    try { items = await api('GET', '/api/trash'); } catch (e) { fail(e); return; }
    if (isStale(gen)) return;
    const total = items.reduce((a, b) => a + b.size, 0);
    $('#trash-act').innerHTML = items.length ? `<span class="muted">${tp(items.length, '{n} élément', '{n} éléments')} · ${fmtBytes(total)} · ${t('vidée après 30 jours')}</span><button class="btn danger" data-act="trash-empty">${t('Vider la corbeille')}</button>` : '';
    setHTML($('#trash'), items.length ? items.map((it) => `<div class="list-row" style="flex-wrap:wrap"><span class="lead sq" aria-hidden="true">${ic(it.dir ? 'folder' : 'file', 20, 2)}</span>
      <span class="two" style="flex:1 1 260px"><span class="mono ellipsis" style="font-size:14px">${it.project ? t('Projet {name}', { name: esc(it.meta?.name || it.slug) }) : `${esc(it.slug)}/${esc(it.path)}`}</span><span class="sub">${t('supprimé {ago}', { ago: ago(it.deleted) })} · ${fmtBytes(it.size)}</span></span>
      <button class="btn tonal" data-act="restore" data-id="${esc(it.id)}">${ic('undo', 18, 2)}${t('Restaurer')}</button>
      <button class="btn icon" data-act="purge" data-id="${esc(it.id)}" aria-label="${t('Supprimer définitivement')}">${ic('trash', 20, 2)}</button></div>`).join('')
      : `<div class="empty-ok small">${ic('check', 16, 2)}${t('La corbeille est vide.')}</div>`);
  };
  onLeave(onLive((st) => {
    if (!st.health?.mem_total) return;
    $('#now-cpu') && ($('#now-cpu').textContent = t('{n} %', { n: Math.round(st.health.cpu) }));
    $('#now-mem') && ($('#now-mem').textContent = `${t('{n} %', { n: Math.round((100 * st.health.mem_used) / st.health.mem_total) })} · ${t('{used} / {total} Go', { used: fmtGo(st.health.mem_used), total: fmtGo(st.health.mem_total) })}`);
  }));
  bind(main, {
    range: (el) => { hours = +el.value; try { localStorage.setItem('blinkercode.range', hours); } catch (_) { /* rien */ } drawCharts(); },
    'res-refresh': () => drawRes(true),
    restore: async (el) => { try { const r = await api('POST', `/api/trash/${enc(el.dataset.id)}/restore`); toast(t('Restauré : {path}', { path: `${r.slug}/${r.path}` })); drawTrash(); } catch (e) { fail(e); } },
    purge: async (el) => { if (!await confirmBox(t('Supprimer définitivement ?'), t('Cet élément ne pourra plus être restauré.'), t('Supprimer'))) return; try { await api('DELETE', `/api/trash/${enc(el.dataset.id)}`); drawTrash(); } catch (e) { fail(e); } },
    'trash-empty': async () => { if (!await confirmBox(t('Vider la corbeille ?'), t('Tous les éléments seront supprimés définitivement.'), t('Vider'))) return; try { await api('DELETE', '/api/trash'); toast(t('Corbeille vidée')); drawTrash(); } catch (e) { fail(e); } },
  });
  await Promise.all([drawCharts(), drawRes(), drawTrash()]);
  every(60000, drawCharts);
}
