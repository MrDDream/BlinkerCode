// Page Agents.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { onLive } from '../live.js';
import { $, ago, api, enc, fail, ic, onLeave, setHTML } from './core.js';
import { agentId, agentShort, setAgentPref } from './agents.js';
import { agentRows, duoIcon, liveAgents, loadProjIndex, renameChat, renAttr } from './shell.js';
import { bind } from './router.js';
import { newAgent } from './launch.js';
import { norm } from './palette.js';
import { loadPast, pastButton, pastPref, showArchives } from './past.js';
import { archiveButton, canArchive } from './personal.js';
import { brQ, claudeHash, openTranscript, pageHeader } from './common.js';

/* -------------------------------------------------------------------- agents */
export async function viewAgents(main) {
  main.innerHTML = `${pageHeader(t('Agents'), t('Ceux qui sont ouverts, et les conversations passées de tous les projets.'), `<button class="btn primary" data-act="free">${ic('plus', 18, 2)}${t('Ouvrir un agent')}</button>`)}
    <section class="card agents-open" aria-labelledby="ag-t"><div class="card-head"><h2 id="ag-t">${t('En cours')}</h2></div><div id="ag-list" class="ag-list"></div></section>
    <section class="card" style="overflow:hidden;padding-bottom:8px"><div class="card-head"><h2 id="hist-t">${t('Conversations passées')}</h2>
      <div class="hist-head"><label class="searchbox sm">${ic('search', 18, 2)}<span class="sr">${t('Filtrer les conversations')}</span><input type="search" id="hq" placeholder="${t('Filtrer')}"></label><span id="hist-f">${pastButton()}</span></div></div>
      <div id="hist"><div class="skeleton"><span class="spin"></span></div></div><div class="row hist-foot"><button type="button" class="btn sm ghost" data-act="h-arch" id="hist-a" hidden></button></div></section>`;
  const drawOpen = () => {
    const list = liveAgents();
    setHTML($('#ag-list'), list.length ? agentRows(list) : `<div class="empty">${t('Aucun agent ouvert. Choisis un {link} pour en lancer un.', { link: `<a href="#/projets">${t('projet')}</a>` })}</div>`);
  };
  let hist = [], hq = '';
  const drawHistory = () => {
    const q = norm(hq.trim());
    const list = hist.filter((c) => !q || norm(`${c.title} ${c.project} ${agentShort(c.agent)}`).includes(q)).slice(0, pastPref().n);
    const da = (c) => `data-slug="${esc(c.slug)}" data-id="${esc(c.id)}" data-agent="${agentId(c.agent)}"`;
    setHTML($('#hist'), list.length ? list.map((c) => `<div class="list-row">${duoIcon(c.slug, c.agent)}
        <button type="button" class="two asbtn" data-act="h-read" ${da(c)}><span class="ellipsis">${esc(c.title)}</span><span class="sub ellipsis">${esc(c.project)}${c.mtime ? ` · ${ago(c.mtime)}` : ''}</span></button>
        <button class="btn sm icon ghost" data-act="h-rename" ${renAttr(c.slug, agentId(c.agent), null, c.id, c.title)} aria-label="${t('Renommer')}" title="${t('Renommer')}">${ic('edit', 16, 2)}</button>
        ${archiveButton({ slug: c.slug, agent: agentId(c.agent), id: c.id, title: c.title })}
        <button class="btn sm" data-act="h-resume" ${da(c)} aria-label="${t('Reprendre')}">${ic('play', 16, 2)}<span class="hide-sm">${t('Reprendre')}</span></button></div>`).join('')
      : `<div class="empty small">${hist.length ? t('Aucune conversation ne correspond.') : pastPref().arch ? t('Aucune conversation archivée.') : t('Aucune conversation enregistrée.')}</div>`);
    $('#hist-t').textContent = pastPref().arch ? t('Archives') : t('Conversations passées');
    $('#hist-a').hidden = !canArchive();
    $('#hist-a').textContent = pastPref().arch ? t('Retour aux conversations') : t('Voir les archives');
  };
  $('#hq').oninput = (e) => { hq = e.target.value; drawHistory(); };
  bind(main, {
    'h-arch': () => showArchives(!pastPref().arch),
    free: () => newAgent(),
    'h-rename': async (el) => { const x = JSON.parse(el.dataset.ren); await renameChat(x); try { hist = await loadPast(); drawHistory(); } catch (e) { fail(e); } },
    'h-read': (el) => openTranscript(`/api/projects/${enc(el.dataset.slug)}`, el.dataset.id, el.dataset.agent),
    'h-resume': async (el) => {
      el.disabled = true;
      try {
        const ag = agentId(el.dataset.agent);
        await api('POST', `/api/projects/${enc(el.dataset.slug)}/claude/repo/resume${brQ(null, ag)}`, { id: el.dataset.id });
        setAgentPref(el.dataset.slug, ag);
        location.hash = claudeHash(el.dataset.slug, null, ag);
      } catch (e) { fail(e); el.disabled = false; }
    },
  });
  drawOpen();
  loadProjIndex().then(() => { if (hist.length) drawHistory(); });
  onLeave(onLive(drawOpen));
  document.addEventListener('overview', drawOpen);
  onLeave(() => document.removeEventListener('overview', drawOpen));
  let asked = 0;
  const reload = async () => { const n = ++asked; setHTML($('#hist-f'), pastButton()); try { const l = await loadPast(); if (n !== asked) return; hist = l; drawHistory(); } catch (e) { fail(e); } };
  document.addEventListener('past-pref', reload);
  onLeave(() => document.removeEventListener('past-pref', reload));
  try { hist = await loadPast(); } catch (e) { setHTML($('#hist'), `<div class="empty small">${esc(e.message)}</div>`); return; }
  drawHistory();
}
