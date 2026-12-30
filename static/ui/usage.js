// Page Historique d'utilisation : jetons par jour ou semaine, IA, projet et modèle.
import { esc } from '../load.js';
import { fmtNum, LOCALE, t } from '../i18n.js';
import { $, api, enc, every, ic, isStale, onLeave, routeGen, setHTML } from './core.js';
import { agentLogo, agentShort } from './agents.js';
import { loadProjIndex, projIndex } from './shell.js';
import { bind } from './router.js';
import { fmtTok, pageHeader, projectIcon } from './common.js';

const ORDER = ['claude', 'codex'];
const RANGES = () => [[7, t('{n} derniers jours', { n: 7 })], [30, t('{n} derniers jours', { n: 30 })], [90, t('{n} derniers jours', { n: 90 })], [365, t('12 derniers mois')]];
// Relire le cache coûte dix fois moins et gonfle les totaux : compté à part
const fresh = (v) => (v ? v[0] + v[1] + v[3] : 0);
const sum = (rows, f) => rows.reduce((a, b) => a + f(b), 0);
const nice = (max) => { const p = 10 ** Math.floor(Math.log10(max || 1)); return [1, 2, 2.5, 5, 10].map((k) => k * p).find((v) => v >= max) || max; };
const dayText = (d, o = { weekday: 'short', day: 'numeric', month: 'short' }) => new Date(`${d}T12:00`).toLocaleDateString(LOCALE, o);

// Logo seul ; le nom reste au survol et pour les lecteurs d'écran
export const named = (a, size) => `<span class="row nowrap" title="${agentShort(a)}">${agentLogo(a, size)}<span class="sr">${agentShort(a)}</span></span>`;
export const tabs = (list, on, label, act = 'utab') => `<div class="tktabs" role="tablist" aria-label="${label}">${list.map(([id, l]) => `<button type="button" role="tab" data-act="${act}" data-t="${id}" aria-selected="${id === on}">${l}</button>`).join('')}</div>`;

function bars(series, agents, width, per) {
  const W = Math.max(280, width), H = 220, top = 12, bottom = 26, left = 44, right = 4;
  const max = nice(Math.max(1, ...series.map((s) => sum(agents, (a) => fresh(s.agents[a])))));
  const step = (W - left - right) / series.length, w = Math.min(24, Math.max(2, step - 2)), y = (v) => top + (1 - v / max) * (H - top - bottom);
  const grid = [0, 0.5, 1].map((k) => `<line x1="${left}" x2="${W - right}" y1="${y(max * k)}" y2="${y(max * k)}" class="ch-grid"/><text x="${left - 8}" y="${y(max * k) + 4}" text-anchor="end">${fmtTok(max * k)}</text>`).join('');
  const every_ = Math.ceil(series.length / Math.max(2, Math.floor((W - left) / 74)));
  const cols = series.map((s, i) => {
    const x = left + i * step + (step - w) / 2, on = agents.filter((a) => fresh(s.agents[a]));
    let at = 0;
    const rects = on.map((a, k) => {
      const v = fresh(s.agents[a]), y0 = y(at), y1 = y(at + v), h = Math.max(1, y0 - y1 - (k ? 2 : 0)), r = k === on.length - 1 ? Math.min(4, w / 2, h) : 0;
      at += v;
      return `<path class="tk-${a}" d="M${x},${y1 + h}V${y1 + r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 + r}V${y1 + h}Z"/>`;
    }).join('');
    const label = i % every_ === 0 && x + 30 < W ? `<text x="${x + w / 2}" y="${H - 8}" text-anchor="middle">${esc(dayText(s.day, { day: 'numeric', month: 'short' }))}</text>` : '';
    return `<g data-i="${i}">${rects}${label}<rect class="hit" x="${left + i * step}" y="${top}" width="${step}" height="${H - top - bottom}"/></g>`;
  }).join('');
  return `<svg class="tkchart" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${per === 'week' ? t('Jetons par semaine et par IA') : t('Jetons par jour et par IA')}">${grid}${cols}</svg><div class="tktip" hidden></div>`;
}

export async function viewUsage(main) {
  const gen = routeGen;
  let days = 30, per = 'day', data = null, only = '', view = '';
  try { const s = JSON.parse(localStorage.getItem('blinkercode.usage') || '{}'); if (RANGES().some((r) => r[0] === s.days)) days = s.days; if (s.per === 'week') per = 'week'; } catch (_) { /* défaut */ }
  main.innerHTML = `${pageHeader(t('Utilisation'), t('Jetons comptés dans les conversations de Claude et Codex gardées sur ce serveur. Antigravity ne donne pas les siens.'), `<div class="row" style="gap:8px">
      <label class="rangesel">${ic('calendar', 18, 2)}<span class="sr">${t('Période')}</span><select data-act="days">${RANGES().map(([v, l]) => `<option value="${v}" ${v === days ? 'selected' : ''}>${l}</option>`).join('')}</select>${ic('chevronDown', 16, 2)}</label>
      <label class="rangesel"><span class="sr">${t('Regrouper')}</span><select data-act="per"><option value="day">${t('Par jour')}</option><option value="week" ${per === 'week' ? 'selected' : ''}>${t('Par semaine')}</option></select>${ic('chevronDown', 16, 2)}</label></div>`)}
    <div id="tk" class="stack" style="gap:24px"><div class="skeleton"><span class="spin"></span></div></div>`;
  const chart = () => {
    const box = $('#tk-c');
    if (!box) return;
    const agents = ORDER.filter((a) => data.total[a] && (!only || a === only));
    box.innerHTML = bars(data.series, agents, box.clientWidth, per);
    const tip = $('.tktip', box);
    const show = (g) => {
      const s = data.series[+g.dataset.i], b = $('.hit', g).getBoundingClientRect(), o = box.getBoundingClientRect();
      tip.innerHTML = `<b>${esc(per === 'week' ? t('Semaine du {day}', { day: dayText(s.day, { day: 'numeric', month: 'long' }) }) : dayText(s.day))}</b>${agents.map((a) => `<span><i class="tk-${a}"></i>${named(a, 16)}<b>${fmtTok(fresh(s.agents[a]))}</b></span>`).join('')}`;
      tip.hidden = false;
      tip.style.left = `${Math.min(Math.max(0, b.left - o.left + b.width / 2 - tip.offsetWidth / 2), o.width - tip.offsetWidth)}px`;
    };
    box.onpointermove = box.onpointerdown = (e) => { const g = e.target.closest('g[data-i]'); if (g) show(g); else tip.hidden = true; };
    box.onpointerleave = () => { tip.hidden = true; };
  };
  const draw = () => {
    const all = ORDER.filter((a) => data.total[a]), on = (a) => !only || a === only;
    if (!all.length) { setHTML($('#tk'), `<div class="empty">${data.scanning ? t('Première lecture des conversations…') : t('Aucun échange sur cette période.')}</div>`); return; }
    const tot = all.filter(on).map((a) => data.total[a]), col = (i) => sum(tot, (v) => v[i]);
    const group = (rows, key) => { const m = new Map(); for (const r of rows.filter((x) => on(x.agent))) { const k = key(r), c = m.get(k) || { ...r, v: 0 }; c.v += fresh(r.tokens); m.set(k, c); } return [...m.values()].filter((x) => x.v).sort((a, b) => b.v - a.v); };
    const proj = group(data.projects, (r) => r.slug), models = group(data.models, (r) => `${r.agent}|${r.model}`);
    const bar = (v, max, cls) => `<span class="tkbar"><i class="${cls}" style="width:${Math.max(1, (100 * v) / max)}%"></i></span>`;
    setHTML($('#tk'), `<div class="kpis">${[[t('Jetons neufs'), col(0) + col(1) + col(3), t('envoyés et écrits, hors relecture')], [t('Écrits par l’IA'), col(3), ''], [t('Relus du cache'), col(2), t('comptent peu dans les limites')]]
      .map(([l, v, s]) => `<div class="kpi"><span>${l}</span><b>${fmtTok(v)}</b><small>${s}</small></div>`).join('')}</div>
      <div class="row tkhead">${tabs([['', per === 'week' ? t('Par semaine') : t('Par jour')], ['p', t('Projets')], ['m', t('Modèles')]], view, t('Détail des jetons'))}
        ${all.length > 1 ? `<div class="row tkleg" style="gap:8px">${all.map((a) => `<button type="button" class="cchip" data-act="only" data-a="${a}" aria-pressed="${only === a}" aria-label="${agentShort(a)}" title="${agentShort(a)}"><i class="tk-${a}"></i>${agentLogo(a, 20)}</button>`).join('')}</div>` : ''}</div>
      <section class="card card-pad stack" role="tabpanel">${view === 'p' ? proj.slice(0, 20).map((p) => `<div class="tkrow">${p.slug ? projectIcon(projIndex.get(p.slug) || { slug: p.slug, icon: 0 }) : `<span class="picon">${ic('folder', 20, 2)}</span>`}
          <span class="two" style="min-width:0;flex:1"><span class="row nowrap" style="justify-content:space-between">${projIndex.get(p.slug) ? `<a class="ellipsis" href="#/projets/${enc(p.slug)}">${esc(p.name)}</a>` : `<span class="ellipsis">${esc(p.name || t('Hors des projets'))}</span>`}<b>${fmtTok(p.v)}</b></span>${bar(p.v, proj[0].v, 'tk-one')}</span></div>`).join('')
        : view === 'm' ? models.map((m) => `<div class="tkrow"><span class="picon" title="${agentShort(m.agent)}">${agentLogo(m.agent, 20)}<span class="sr">${agentShort(m.agent)}</span></span><span class="two" style="min-width:0;flex:1"><span class="row nowrap" style="justify-content:space-between"><span class="ellipsis">${esc(m.model || t('Inconnu'))}</span><b>${fmtTok(m.v)}</b></span>${bar(m.v, models[0].v, `tk-${m.agent}`)}</span></div>`).join('')
        : `<div id="tk-c"></div>
        <details><summary>${t('Voir en tableau')}</summary><div class="tbl-wrap"><table class="tktab"><thead><tr><th>${per === 'week' ? t('Semaine') : t('Jour')}</th>${all.filter(on).map((a) => `<th>${named(a, 18)}</th>`).join('')}</tr></thead>
          <tbody>${[...data.series].reverse().filter((s) => Object.keys(s.agents).length).map((s) => `<tr><td>${esc(dayText(s.day))}</td>${all.filter(on).map((a) => `<td>${fmtNum(fresh(s.agents[a]))}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`}</section>`);
    chart();
  };
  const load = async () => {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    const d = await api('GET', `/api/usage/history?days=${days}&per=${per}&tz=${enc(tz)}`);
    if (isStale(gen)) return;
    const same = data && JSON.stringify({ ...d, scanning: 0 }) === JSON.stringify({ ...data, scanning: 0 }) && !$('#tk .empty, #tk .skeleton');
    data = d;
    if (!same) draw();
    if (d.scanning) setTimeout(() => { if (!isStale(gen)) load().catch(() => {}); }, 2000);
  };
  const keep = () => { try { localStorage.setItem('blinkercode.usage', JSON.stringify({ days, per })); } catch (_) { /* rien */ } load(); };
  bind(main, {
    days: (el) => { days = +el.value; keep(); },
    per: (el) => { per = el.value; keep(); },
    utab: (el) => { view = el.dataset.t; draw(); $(`[data-act=utab][data-t="${view}"]`, main)?.focus(); },
    only: (el) => { only = only === el.dataset.a ? '' : el.dataset.a; draw(); },
  });
  let rsz = 0;
  const onResize = () => { clearTimeout(rsz); rsz = setTimeout(() => data && chart(), 150); };
  window.addEventListener('resize', onResize);
  onLeave(() => window.removeEventListener('resize', onResize));
  await loadProjIndex();
  await load();
  every(120000, () => load().catch(() => {}));
}
