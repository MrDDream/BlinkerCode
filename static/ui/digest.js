// Résumé du jour : réglages, bloc de l'accueil et page des résumés gardés (voir blinkercode/digest.py).
import { LOCALE, t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, enc, fail, ic, isStale, routeGen, setHTML, toast } from './core.js';
import { agentLogo, agentShort } from './agents.js';
import { bind } from './router.js';
import { setSettingsTab } from './settings.js';
import { claudeHash, openTask, openTranscript, pageHeader, resetText } from './common.js';

const day = (ts) => new Date(ts * 1000).toLocaleString(LOCALE, { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
const PARTS = () => [['done', t('Ce que les IA ont fait')], ['waiting', t('Ce qui t’attend')], ['failed', t('Les échecs')], ['quota', t('Les quotas bientôt atteints')]];
const lead = (a) => (a ? agentLogo(a, 18) : ic('server', 18, 2));

/** Contenu d'un résumé. `short` : l'essentiel, pour l'accueil. */
function digestHtml(d, short = false) {
  const row = (icon, title, sub, act, cls = '') => `<div class="dg-row ${cls}"><span class="dg-ic">${icon}</span><div class="two"><span class="ellipsis">${esc(title)}</span>${sub ? `<span class="sub">${esc(sub)}</span>` : ''}</div>${act || ''}</div>`;
  const see = (href) => `<a class="btn sm ghost" href="${esc(href)}">${t('Voir')}</a>`;
  const sec = (title, rows) => (rows.length ? `<section class="dg-sec"><h3>${title}</h3>${rows.join('')}</section>` : '');
  const out = [
    sec(t('Ce qui t’attend'), d.waiting.map((x) => row(lead(x.agent), x.name, x.text || t('Attend ta réponse'), see(x.kind === 'versus' ? `#/comparer/${x.id}` : x.kind === 'delegate' ? '#/' : claudeHash(x.slug, x.branch, x.agent))))),
    sec(t('Échecs'), d.failed.map((x) => row(ic('x', 18, 2), x.name, x.text, x.kind === 'task' ? `<button type="button" class="btn sm ghost" data-dg-task="${esc(x.id)}">${t('Voir')}</button>` : see(x.kind === 'schedule' ? '#/planifiees' : '#/serveur'), 'err'))),
    sec(t('Quotas'), d.quota.map((x) => row(lead(x.agent), `${agentShort(x.agent)} · ${x.used} %`, [x.label, resetText(x.resets)].filter(Boolean).join(' · ')))),
  ];
  if (short) {
    const talks = d.done.reduce((n, r) => n + r.conversations.length, 0), ran = d.done.reduce((n, r) => n + r.tasks.length, 0), commits = d.done.reduce((n, r) => n + r.commits, 0);
    const sum = [talks && tp(talks, '{n} conversation', '{n} conversations'), ran && tp(ran, '{n} tâche finie', '{n} tâches finies'), commits && tp(commits, '{n} commit', '{n} commits')].filter(Boolean).join(' · ');
    out.unshift(d.done.length ? `<section class="dg-sec">${d.done.slice(0, 4).map((r) => row(ic('folder', 18, 2), r.name, [...r.conversations, ...r.tasks].map((x) => x.title).slice(0, 2).join(' ; ') || tp(r.commits, '{n} commit', '{n} commits'), see(`#/projets/${enc(r.slug)}`))).join('')}<span class="small muted">${sum}</span></section>` : '');
  } else {
    out.push(sec(t('Ce que les IA ont fait'), d.done.map((r) => `<div class="dg-proj"><h4><a href="#/projets/${enc(r.slug)}">${esc(r.name)}</a>${r.commits ? `<span class="small muted">${tp(r.commits, '{n} commit', '{n} commits')}</span>` : ''}</h4>
      ${r.conversations.map((c) => row(lead(c.agent), c.title, c.last, `<button type="button" class="btn sm ghost" data-dg-talk="${esc(JSON.stringify([r.slug, c.id, c.agent]))}">${t('Lire')}</button>`)).join('')}
      ${r.tasks.map((c) => row(lead(c.agent), c.title, c.last, `<button type="button" class="btn sm ghost" data-dg-task="${esc(c.id)}">${t('Voir')}</button>`)).join('')}</div>`)));
  }
  return out.join('') || `<div class="empty small">${t('Rien de nouveau.')}</div>`;
}
document.addEventListener('click', (e) => {
  const task = e.target.closest?.('[data-dg-task]'), talk = e.target.closest?.('[data-dg-talk]');
  if (task) openTask(task.dataset.dgTask);
  else if (talk) { const [slug, id, agent] = JSON.parse(talk.dataset.dgTalk); openTranscript(`/api/projects/${enc(slug)}`, id, agent); }
});

/* --- accueil --- */
export const digestBlock = () => `<section class="card" aria-labelledby="dg-t" id="home-digest" hidden><div class="card-head"><h2 id="dg-t">${t('Résumé du jour')}</h2><a class="btn sm ghost" href="#/resume">${t('Tout voir')}</a></div><div id="dg-body"></div></section>`;
export async function drawHomeDigest() {
  let r;
  try { r = await api('GET', '/api/digest?last=1'); } catch (_) { return; }
  const box = $('#home-digest'), d = r.items[0];
  if (!box) return;
  box.hidden = !r.settings.on || !d || Date.now() / 1000 - d.to > 3 * 86400;
  if (!box.hidden) setHTML($('#dg-body'), `<span class="small muted">${esc(day(d.to))}</span>${digestHtml(d, true)}`);
}

/* --- page --- */
export async function viewDigest(main) {
  const gen = routeGen;
  let r = await api('GET', '/api/digest');
  if (isStale(gen)) return;
  const draw = () => {
    const s = r.settings;
    main.innerHTML = `${pageHeader(t('Résumé du jour'), s.on ? (r.next ? t('Prochain résumé : {date}', { date: esc(day(r.next)) }) : '') : t('Le résumé automatique est désactivé.'), `<a class="btn" href="#/parametres" data-act="set">${ic('sliders', 18, 2)}${t('Régler')}</a><button type="button" class="btn primary" data-act="now">${ic('refresh', 18, 2)}${t('Résumer maintenant')}</button>`)}
      <div class="dg-list">${r.items.length ? r.items.map((d, i) => `<details class="card dg" ${i ? '' : 'open'}><summary><b>${esc(day(d.to))}</b>${ic('chevronDown', 18, 2)}</summary>${digestHtml(d)}</details>`).join('')
    : `<div class="empty">${t('Aucun résumé pour l’instant.')}</div>`}</div>`;
  };
  bind(main, {
    set: () => { setSettingsTab('notif'); try { localStorage.setItem('blinkercode.stab', 'notif'); } catch (_) { /* rien */ } },
    now: async (el) => { el.disabled = true; try { r = await api('POST', '/api/digest'); if (!isStale(gen)) draw(); } catch (e) { fail(e); el.disabled = false; } },
  });
  draw();
}

/* --- réglages --- */
export async function bindDigest(box) {
  let r;
  try { r = await api('GET', '/api/digest'); } catch (e) { box.innerHTML = ''; fail(e); return; }
  // Lundi d'abord : 0 = lundi, comme sur le serveur
  const names = Array.from({ length: 7 }, (_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(LOCALE, { weekday: 'short' }));
  const draw = () => {
    const s = r.settings;
    box.innerHTML = `<label class="check"><span><b>${t('Résumé du jour')}</b><small>${t('Ce que les IA ont fait, ce qui t’attend et ce qui a échoué, chaque jour à l’heure choisie. Aucune IA n’est sollicitée.')}</small></span><input type="checkbox" role="switch" class="switch" data-dg="on" ${s.on ? 'checked' : ''}></label>
      <div class="stack dg-set" ${s.on ? '' : 'hidden'}>
        <div class="row" style="gap:16px;align-items:flex-end"><label class="field" style="flex:none"><span>${t('Heure')}</span><input type="time" data-dg="time" value="${esc(s.time)}" required></label>
          <div class="field"><span>${t('Jours')}</span><div class="row dg-days" role="group" aria-label="${t('Jours')}" style="gap:4px">${names.map((n, i) => `<button type="button" class="cchip" data-dg-day="${i}" aria-pressed="${s.days.includes(i)}">${esc(n)}</button>`).join('')}</div></div></div>
        <fieldset class="dg-parts"><legend>${t('Contenu')}</legend>${PARTS().map(([id, l]) => `<label class="row nowrap"><input type="checkbox" class="chk" data-dg-part="${id}" ${s.parts.includes(id) ? 'checked' : ''}>${l}</label>`).join('')}</fieldset>
        <label class="check"><span><b>${t('M’envoyer le résumé')}</b><small>${t('Sur le service de notification et les téléphones reliés. Sinon, il reste sur l’accueil.')}</small></span><input type="checkbox" role="switch" class="switch" data-dg="notify" ${s.notify ? 'checked' : ''}></label>
        <label class="check"><span><b>${t('Même quand il ne s’est rien passé')}</b></span><input type="checkbox" role="switch" class="switch" data-dg="empty" ${s.empty ? 'checked' : ''}></label>
        <a class="btn" href="#/resume" style="align-self:flex-start">${t('Voir les résumés')}</a></div>`;
  };
  const save = async (patch) => {
    try { r = await api('PUT', '/api/digest', { ...patch, tz: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC' }); toast(t('Enregistré')); } catch (e) { fail(e); }
    if (box.isConnected) draw();
  };
  box.onchange = (e) => {
    e.stopPropagation();
    const k = e.target.dataset.dg;
    if (k) { if (k !== 'time' || e.target.value) save({ [k]: k === 'time' ? e.target.value : e.target.checked }); } else if (e.target.dataset.dgPart) save({ parts: $$('[data-dg-part]:checked', box).map((x) => x.dataset.dgPart) });
  };
  box.onclick = (e) => {
    const b = e.target.closest('[data-dg-day]');
    if (!b) return;
    const i = +b.dataset.dgDay, days = r.settings.days;
    save({ days: days.includes(i) ? days.filter((x) => x !== i) : [...days, i] });
  };
  draw();
}
