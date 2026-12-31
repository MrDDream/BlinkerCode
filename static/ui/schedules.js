// Page Tâches planifiées.
import { LOCALE, t } from '../i18n.js';
import { esc } from '../load.js';
import { onLive } from '../live.js';
import { $, $$, ago, api, confirmBox, fail, ic, isStale, onLeave, routeGen, setHTML, toast } from './core.js';
import { AGENT_LABELS } from './names.js';
import { agentDefaultMode, agentModes, availableAgents, fillModel, loadAgents, MODEL_FIELDS, readModel } from './agents.js';
import { loadProjIndex, projIndex } from './shell.js';
import { bind } from './router.js';
import { menu } from './menus.js';
import { withTrust } from './launch.js';
import { FREE, openTask, pageHeader, quickFilter, taskChip, taskIcon, wireFilter } from './common.js';
import { formDialog } from './dialogs.js';

/* ------------------------------------------------------------------ tâches planifiées */
const weekday = (i, w = 'long') => new Date(2024, 0, 1 + i).toLocaleDateString(LOCALE, { weekday: w }); // 1er janvier 2024 : un lundi
const timeText = (v) => { const [h, m] = v.split(':'); return new Date(2024, 0, 1, +h, +m).toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' }); };
function whenText(w) {
  if (w.type === 'once') return t('Le {date}', { date: new Date(w.at).toLocaleString(LOCALE, { dateStyle: 'medium', timeStyle: 'short' }) });
  if (w.type === 'interval') return w.minutes % 60 ? t('Toutes les {n} min', { n: w.minutes }) : w.minutes === 60 ? t('Toutes les heures') : t('Toutes les {n} h', { n: w.minutes / 60 });
  const time = timeText(w.time);
  if (w.type === 'daily') return t('Tous les jours à {time}', { time });
  if (w.type === 'monthly') return t('Le {day} de chaque mois à {time}', { day: w.day, time });
  if (w.days.length === 5 && !w.days.includes(5) && !w.days.includes(6)) return t('Du lundi au vendredi à {time}', { time });
  return t('{days} à {time}', { days: w.days.map((d) => weekday(d, w.days.length > 1 ? 'short' : 'long')).join(', '), time });
}
const nextText = (ts) => new Date(ts * 1000).toLocaleString(LOCALE, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
async function scheduleDialog(x, done) {
  await Promise.all([loadAgents(), loadProjIndex()]);
  const list = availableAgents(), pad = (n) => String(n).padStart(2, '0'), soon = new Date(Date.now() + 3600e3);
  const w = x?.when || { type: 'daily', time: '09:00' };
  const at = w.at || `${soon.getFullYear()}-${pad(soon.getMonth() + 1)}-${pad(soon.getDate())}T${pad(soon.getHours())}:00`;
  const agent = x?.agent || list[0] || 'claude';
  const kinds = [['prompt', t('Consigne à un agent'), 'spark'], ['command', t('Commande'), 'term']];
  const types = [['once', t('Une fois')], ['interval', t('À intervalle régulier')], ['daily', t('Tous les jours')], ['weekly', t('Certains jours')], ['monthly', t('Tous les mois')]];
  const every = [15, 30, 60, 120, 180, 360, 720];
  if (w.type === 'interval' && !every.includes(w.minutes)) every.push(w.minutes);
  let kind = x?.kind || 'prompt';
  const f = formDialog(`<h2>${x ? t('Modifier la tâche planifiée') : t('Nouvelle tâche planifiée')}</h2>
    <div class="fd-cols"><div class="fd-col">
    <div class="seg sm" role="group" aria-label="${t('Type')}" id="sc-k">${kinds.map(([k, l, i]) => `<button type="button" class="ico" data-k="${k}">${ic(i, 18, 2)}${l}</button>`).join('')}</div>
    <label class="field"><span>${t('Nom')}</span><input name="title" maxlength="120" value="${esc(x?.title || '')}" placeholder="${t('Facultatif')}"></label>
    <label class="field fill"><span id="sc-l"></span><textarea name="text" rows="5" required>${esc(x?.text || '')}</textarea></label></div>
    <div class="fd-col">
    <label class="field"><span>${t('Projet')}</span><select name="slug"><option value="">${t('Global, sans projet')}</option>${[...projIndex.values()].sort((a, b) => a.name.localeCompare(b.name)).map((p) => `<option value="${esc(p.slug)}" ${p.slug === x?.slug ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select><span class="hint" id="sc-h"></span></label>
    <div class="fgrid" id="sc-a"><label class="field"><span>${t('Agent')}</span><select name="agent">${list.map((a) => `<option value="${a}" ${a === agent ? 'selected' : ''}>${AGENT_LABELS[a]}</option>`).join('')}</select></label>
      <label class="field"><span>${t('Permissions')}</span><select name="mode"></select></label>${MODEL_FIELDS()}</div>
    <div class="fgrid"><label class="field"><span>${t('Quand')}</span><select name="type">${types.map(([v, l]) => `<option value="${v}" ${v === w.type ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="field" data-w="once"><span>${t('Date et heure')}</span><input type="datetime-local" name="at" value="${at}"></label>
      <label class="field" data-w="interval"><span>${t('Fréquence')}</span><select name="minutes">${every.map((n) => `<option value="${n}" ${n === (w.minutes || 60) ? 'selected' : ''}>${whenText({ type: 'interval', minutes: n })}</option>`).join('')}</select></label>
      <label class="field" data-w="monthly"><span>${t('Jour du mois')}</span><input type="number" name="day" min="1" max="31" value="${w.day || 1}"></label>
      <label class="field" data-w="daily weekly monthly"><span>${t('Heure')}</span><input type="time" name="time" value="${w.time || '09:00'}"></label></div>
    <div class="days" data-w="weekly" role="group" aria-label="${t('Jours')}">${[0, 1, 2, 3, 4, 5, 6].map((i) => `<label><input type="checkbox" name="days" value="${i}" ${(w.days || [0, 1, 2, 3, 4]).includes(i) ? 'checked' : ''}><span title="${esc(weekday(i))}">${esc(weekday(i, 'short'))}</span></label>`).join('')}</div></div></div>`,
  async (y) => {
    const type = y.elements.type.value;
    const when = { type, ...(type === 'once' ? { at: y.at.value } : type === 'interval' ? { minutes: +y.minutes.value } : { time: y.time.value }),
      ...(type === 'weekly' ? { days: $$('[name=days]:checked', y).map((c) => +c.value) } : type === 'monthly' ? { day: +y.day.value } : {}) };
    const body = { kind, title: y.elements.title.value, text: y.text.value, slug: y.slug.value, when, tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
      // Une tâche en pause le reste quand on la modifie, sauf si on lui donne une nouvelle date
      ...(!x || (type === 'once' && when.at !== x.when.at) ? { enabled: true } : {}),
      ...(kind === 'prompt' ? { agent: y.agent.value, mode: y.mode.value, model: readModel(y) } : {}) };
    await withTrust((trust) => api(x ? 'PATCH' : 'POST', x ? `/api/schedules/${x.id}` : '/api/schedules', { ...body, trust }));
    toast(t('Tâche planifiée enregistrée'));
    done();
  }, undefined, 'wide');
  const sync = () => {
    for (const b of $$('#sc-k button', f)) b.setAttribute('aria-pressed', String(b.dataset.k === kind));
    for (const el of $$('[data-w]', f)) el.hidden = !el.dataset.w.split(' ').includes(f.elements.type.value);
    $('#sc-a', f).hidden = kind !== 'prompt';
    $('#sc-l', f).textContent = kind === 'prompt' ? t('Consigne') : t('Commande');
    f.text.classList.toggle('mono', kind === 'command');
    f.text.placeholder = kind === 'prompt' ? t('Ex. : résume les changements de la semaine et liste ce qui reste à faire') : 'docker image prune -f';
    $('#sc-h', f).textContent = f.slug.value ? '' : kind === 'prompt' ? t('L’agent travaille dans le dossier des conversations sans projet.') : t('La commande tourne dans le dossier personnel du serveur.');
  };
  const modes = async () => {
    const a = f.agent.value, same = x?.agent === a, m = same ? x.mode : await agentDefaultMode(a);
    if (f.agent.value !== a) return;
    f.mode.innerHTML = agentModes(a).map((o) => `<option value="${esc(o.id)}" ${o.id === m ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
    fillModel(f, a, same ? x.model : '');
  };
  $('#sc-k', f).onclick = (e) => { const b = e.target.closest('[data-k]'); if (b) { kind = b.dataset.k; sync(); } };
  f.onchange = (e) => { if (e.target.name === 'agent') modes(); sync(); };
  sync();
  modes();
}
export async function viewSchedules(main) {
  const gen = routeGen;
  await Promise.all([loadAgents(), loadProjIndex()]);
  if (isStale(gen)) return;
  main.innerHTML = `${pageHeader(t('Tâches planifiées'), t('Une consigne ou une commande lancée à l’heure dite, sur un projet ou au global.'), `<button class="btn primary" data-act="new">${ic('plus', 18, 2)}${t('Nouvelle tâche planifiée')}</button>`)}
    ${quickFilter(t('Filtrer les tâches planifiées'), t('Nom, consigne ou projet'), [['', t('Toutes')], ['on', t('Actives')], ['off', t('En pause')], ['bad', t('En échec')]])}
    <section class="card" id="scheds"><div class="skeleton"><span class="spin"></span></div></section>`;
  let list = [];
  const load = async () => {
    try { list = await api('GET', '/api/schedules'); } catch (e) { fail(e); return; }
    draw();
  };
  const PICK = { on: (x) => x.enabled, off: (x) => !x.enabled, bad: (x) => x.runs[0]?.status === 'error' || x.missing };
  const draw = () => {
    if (!$('#scheds')) return;
    const shown = list.filter((x) => (!filter.pick || PICK[filter.pick](x)) && filter.has(x.title, x.text, x.slug ? x.name_project : t('Global'), x.agent ? AGENT_LABELS[x.agent] : t('Commande')));
    filter.show(list.length > 1);
    if (list.length && !shown.length) { setHTML($('#scheds'), `<p class="empty small">${t('Rien ne correspond à ce filtre.')}</p>`); return; }
    setHTML($('#scheds'), shown.map((x) => {
      const last = x.runs[0];
      return `<div class="srow ${x.enabled ? '' : 'off'}">${taskIcon({ slug: x.slug || FREE, agent: x.agent })}
        <button type="button" class="srow-t asbtn" data-act="edit" data-id="${x.id}"><b>${esc(x.title)}</b>
          <span class="trow-s">${esc([x.slug ? x.name_project : t('Global'), whenText(x.when)].join(' · '))}</span>
          <span class="trow-s next">${ic('clock', 14, 2.2)}${x.missing ? t('Le projet n’existe plus') : x.next ? t('Prochain lancement : {date}', { date: esc(nextText(x.next)) }) : x.when.type === 'once' && x.runs.length ? t('Déjà lancée') : t('En pause')}</span></button>
        ${last ? `<button type="button" class="asbtn srow-l" ${last.task ? `data-act="task" data-id="${esc(last.task)}"` : 'disabled'} title="${esc(last.last || '')}">${taskChip(last)}<span class="small muted">${ago(last.at)}</span></button>` : ''}
        <input type="checkbox" role="switch" class="switch" data-act="toggle" data-id="${x.id}" ${x.enabled ? 'checked' : ''} aria-label="${t('Activer {name}', { name: esc(x.title) })}">
        <button type="button" class="btn icon" data-act="more" data-id="${x.id}" aria-haspopup="menu" aria-label="${t('Actions')}">${ic('dotsV', 20, 2)}</button></div>`;
    }).join('')
      || `<div class="empty stack" style="align-items:center;gap:14px">${ic('calendar', 40, 1.6)}<b>${t('Rien de planifié pour l’instant.')}</b><span class="muted">${t('Exemple : un résumé des changements chaque lundi, ou une sauvegarde chaque nuit.')}</span><button class="btn primary" data-act="new">${t('Planifier une tâche')}</button></div>`);
  };
  const filter = wireFilter(main, draw);
  const find = (el) => list.find((x) => x.id === el.dataset.id);
  const run = async (x) => { try { await api('POST', `/api/schedules/${x.id}/run`); toast(t('Tâche lancée')); } catch (e) { fail(e); } load(); };
  bind(main, {
    new: () => scheduleDialog(null, load),
    edit: (el) => scheduleDialog(find(el), load),
    task: (el) => openTask(el.dataset.id),
    toggle: async (el) => { try { await api('PATCH', `/api/schedules/${el.dataset.id}`, { enabled: el.checked }); } catch (e) { fail(e); } load(); },
    more: (el) => { const x = find(el); menu(el, [{ label: t('Lancer maintenant'), icon: 'play', run: () => run(x) }, { label: t('Modifier'), icon: 'edit', run: () => scheduleDialog(x, load) },
      ...x.runs.filter((r) => r.task).slice(0, 4).map((r) => ({ label: t('Exécution du {date}', { date: nextText(r.at) }), icon: r.status === 'ok' ? 'check' : r.status === 'error' ? 'x' : 'clock', run: () => openTask(r.task) })),
      { label: t('Supprimer'), icon: 'trash', run: async () => {
        if (!await confirmBox(t('Supprimer cette tâche planifiée ?'), x.title, t('Supprimer'))) return;
        try { await api('DELETE', `/api/schedules/${x.id}`); toast(t('Tâche planifiée supprimée')); load(); } catch (e) { fail(e); }
      } }]); },
  });
  await load();
  const timer = setInterval(() => { if (!document.hidden && !$('dialog[open]')) load(); }, 15000);
  onLeave(() => clearInterval(timer));
  let key = '';
  onLeave(onLive((st) => { const k = st.tasks.map((x) => x.id + x.status).join(); if (key && k !== key) load(); key = k; }));
}
