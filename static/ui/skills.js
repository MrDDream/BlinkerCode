// Page Skills.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, enc, fail, ic, isStale, routeGen, setHTML, toast } from './core.js';
import { loadProjIndex, projIndex } from './shell.js';
import { bind } from './router.js';
import { menu } from './menus.js';
import { norm } from './palette.js';
import { pageHeader, projectIcon, quickFilter, wireFilter } from './common.js';
import { agentLogo, agentShort } from './agents.js';
import { AGENT_IDS } from './names.js';

import { formDialog } from './dialogs.js';

/* ------------------------------------------------------------------ skills */
// Projets à cocher (skills) : recherche au-dessus dès qu'il y en a beaucoup
const projectChecks = (sel) => `<div class="fd-lh"><span class="flabel">${t('Projets')}</span>${projIndex.size > 8 ? `<label class="fpop-search">${ic('search', 18, 2)}<span class="sr">${t('Rechercher un projet')}</span><input type="search" data-pq placeholder="${t('Rechercher un projet')}…"></label>` : ''}</div>
  <div class="pchecks">${[...projIndex.values()].sort((a, b) => a.name.localeCompare(b.name)).map((p) => `<label data-v="${esc(norm(`${p.name} ${p.slug}`))}">${projectIcon(p)}<span class="ellipsis">${esc(p.name)}</span><input type="checkbox" class="chk" name="project" value="${esc(p.slug)}" ${sel.includes(p.slug) ? 'checked' : ''}></label>`).join('') || `<p class="small muted">${t('Aucun projet.')}</p>`}</div>`;
// À qui le skill est réservé : rien de coché = toutes les IA
const agentChecks = (sel) => `<div class="stack" style="gap:8px"><span class="flabel">${t('IA qui l’utilisent')}</span><div class="ag-pick" role="group" aria-label="${t('IA qui l’utilisent')}">${AGENT_IDS.map((a) => `<label><input type="checkbox" name="agent" value="${a}" ${!sel.length || sel.includes(a) ? 'checked' : ''}><span title="${esc(agentShort(a))}">${agentLogo(a, 24)}<span class="sr">${esc(agentShort(a))}</span></span></label>`).join('')}</div></div>`;
const picked = (f, name) => $$(`[name=${name}]:checked`, f).map((c) => c.value);
export const agentMarks = (list) => (list?.length ? `<span class="tchip ag-only" title="${esc(t('Réservé à {agents}', { agents: list.map(agentShort).join(', ') }))}">${list.map((a) => agentLogo(a, 18)).join('')}<span class="sr">${esc(list.map(agentShort).join(', '))}</span></span>` : '');
function wireScope(f) {
  f.all.onchange = () => { $('#sk-p', f).hidden = f.all.checked; };
  const q = $('[data-pq]', f);
  if (q) q.oninput = () => { for (const l of $$('.pchecks label', f)) l.hidden = !l.dataset.v.includes(norm(q.value.trim())); };
}
const scope = (sk) => `${agentChecks(sk?.agents || [])}
  <label class="check"><span><b>${t('Tous les projets')}</b><small>${t('Y compris les prochains et les conversations sans projet.')}</small></span><input type="checkbox" role="switch" class="switch" name="all" ${sk?.all ? 'checked' : ''}></label>
  <div class="fd-list" id="sk-p" ${sk?.all ? 'hidden' : ''}>${projectChecks(sk?.projects || [])}</div>`;
function scopeValue(f) {
  const agents = picked(f, 'agent');
  if (!agents.length) throw new Error(t('Choisis au moins une IA'));
  return { all: f.all.checked, projects: picked(f, 'project'), agents };
}
function skillDialog(sk, done) {
  const f = formDialog(`<h2>${sk ? t('Modifier le skill') : t('Nouveau skill')}</h2>
    <div class="fd-cols"><div class="fd-col">
      <label class="field"><span>${t('Nom')}</span><input name="name" required maxlength="64" value="${esc(sk?.name || '')}" placeholder="revue-de-code"></label>
      <label class="field"><span>${t('Quand l’utiliser')}</span><textarea name="description" rows="2" required maxlength="1000" placeholder="${t('Ex. : quand on demande de relire du code ou une branche')}">${esc(sk?.description || '')}</textarea><span class="hint">${t('L’agent lit cette phrase pour décider de charger le skill.')}</span></label>
      ${scope(sk)}</div>
    <div class="fd-col"><label class="field fill"><span>${t('Consignes')}</span><textarea name="body" rows="10" required class="mono" placeholder="${t('Les étapes à suivre, les règles à respecter, les commandes utiles…')}">${esc(sk?.body || '')}</textarea></label>
      ${sk ? manual(sk) : ''}${sk?.source ? `<span class="hint">${t('Importé de {url}', { url: esc(sk.source.url.replace(/^https?:\/\//, '')) })}</span>` : ''}
      ${sk?.files?.length ? `<details class="sk-files"><summary>${tp(sk.files.length, '{n} fichier joint', '{n} fichiers joints')}</summary><div class="mono">${sk.files.map((x) => `<span>${esc(x)}</span>`).join('')}</div></details>` : ''}</div></div>`,
  async (x) => {
    const body = { name: x.elements.name.value, description: x.description.value, body: x.body.value, ...scopeValue(x) };
    await api(sk ? 'PUT' : 'POST', sk ? `/api/skills/${enc(sk.name)}` : '/api/skills', body);
    toast(t('Skill enregistré'));
    done();
  }, undefined, 'wide');
  wireScope(f);
}
const manual = (s) => (s.options?.['disable-model-invocation'] ? `<span class="hint">${t('À appeler par son nom : son auteur ne veut pas que l’IA le charge d’elle-même.')}</span>` : '');
// Import : l'adresse d'abord, puis ce que contient le dépôt, à lire et à cocher
function importDialog(done) {
  const f = formDialog(`<h2>${t('Importer depuis un dépôt')}</h2>
    <label class="field"><span>${t('Adresse du dépôt, ou commandes d’installation')}</span><textarea name="text" rows="4" required class="mono" placeholder="https://github.com/anthropics/skills&#10;claude plugin install nom@catalogue&#10;codex plugin marketplace add compte/depot" autocapitalize="off" spellcheck="false"></textarea><span class="hint">${t('Colle les lignes que donne l’auteur : « claude plugin install », « codex plugin add », « npx skills add »… Elles ne sont pas lancées, BlinkerCode y lit seulement où sont les skills. Un dépôt privé est lu avec le compte lié dans Paramètres › Git.')}</span></label>`,
  async (x) => {
    pickImport(await api('POST', '/api/skills/import', { text: x.elements.text.value }), done);
  }, t('Voir les skills'));
  f.elements.text.focus();
}
function pickImport(r, done) {
  const ok = (s) => !s.error && s.known !== 'other';
  // Un plugin demandé par son nom, ou un seul skill : tout est coché d'avance
  const all = r.plugin || r.skills.filter(ok).length === 1;
  const f = formDialog(`<h2>${t('Skills du dépôt')}</h2>
    <div class="notice warn">${t('Un skill dit à l’IA quoi faire, et ses fichiers peuvent être lancés. Lis-le avant de l’importer, comme un programme venu d’ailleurs.')}${r.plugin ? ` ${t('D’un plugin, seuls les skills sont repris, pas ses hooks ni ses serveurs MCP.')}` : ''}</div>
    <div class="fd-cols"><div class="fd-col">
      ${r.skills.length > 2 ? `<div class="fd-lh"><span class="flabel" id="im-n"></span><span class="grow"></span><button type="button" class="btn sm" id="im-all"></button></div>` : ''}
      <div class="im-list" tabindex="-1">${r.skills.map((s, i) => `<div class="im-row" data-i="${i}"><input type="checkbox" class="chk" name="pick" value="${i}" aria-label="${esc(s.name || s.path)}" ${ok(s) ? (all || s.known === 'same' ? 'checked' : '') : 'disabled'}><button type="button" class="asbtn two" data-i="${i}"><b>${esc(s.name || s.path)}</b><span class="sub">${esc(s.error || (s.known === 'other' ? t('Un autre skill porte déjà ce nom') : s.description))}</span></button>${s.known === 'same' ? `<span class="tchip accent">${t('À mettre à jour')}</span>` : ''}</div>`).join('')}</div>
      ${scope({ all: false, agents: r.agents })}</div>
    <div class="fd-col im-view" tabindex="0"></div></div>`,
  async (x) => {
    const picks = picked(x, 'pick').map((i) => (({ url, branch, commit, path }) => ({ url, branch, commit, path }))(r.skills[i]));
    if (!picks.length) throw new Error(t('Coche au moins un skill'));
    const d = await api('POST', '/api/skills/import', { picks, ...scopeValue(x) });
    toast(tp(d.imported.length, '{n} skill importé', '{n} skills importés'));
    done();
  }, t('Importer'), 'wide');
  const show = (i) => {
    const s = r.skills[i];
    for (const el of $$('.im-row', f)) el.classList.toggle('on', el.dataset.i === String(i));
    $('.im-view', f).innerHTML = `<b>${esc(s.name || s.path)}</b><p class="small muted">${esc(s.description)}</p>
      ${s.known === 'same' ? `<p class="small">${t('Déjà importé : ses consignes et ses fichiers seront remplacés, ses projets et ses IA gardés.')}</p>` : ''}
      ${manual(s)}${s.files.length ? `<details class="sk-files" open><summary>${tp(s.files.length, '{n} fichier joint', '{n} fichiers joints')}</summary><div class="mono">${s.files.map((x) => `<span>${esc(x)}</span>`).join('')}</div></details>` : ''}<pre>${esc(s.body)}</pre>`;
    $('.im-view', f).scrollTop = 0;
  };
  $('.im-list', f).onclick = (e) => { const b = e.target.closest('[data-i]'); if (b) show(+b.dataset.i); };
  const boxes = $$('[name=pick]:enabled', f), count = () => {
    const n = picked(f, 'pick').length;
    if (!$('#im-n', f)) return;
    $('#im-n', f).textContent = tp(n, '{n} skill choisi', '{n} skills choisis');
    $('#im-all', f).textContent = n === boxes.length ? t('Tout décocher') : t('Tout cocher');
  };
  if ($('#im-all', f)) $('#im-all', f).onclick = () => { const on = picked(f, 'pick').length < boxes.length; for (const b of boxes) b.checked = on; count(); };
  $('.im-list', f).onchange = count;
  count();
  show(Math.max(0, r.skills.findIndex(ok)));
  wireScope(f);
}
export async function viewSkills(main) {
  const gen = routeGen;
  await loadProjIndex();
  if (isStale(gen)) return;
  main.innerHTML = `${pageHeader(t('Skills'), t('Des consignes écrites une fois, que Claude, Codex et Antigravity chargent d’eux-mêmes quand la tâche s’y prête.'), `<span class="row"><button class="btn" data-act="import">${ic('download', 18, 2)}${t('Importer')}</button><button class="btn primary" data-act="new">${ic('plus', 18, 2)}${t('Nouveau skill')}</button></span>`)}
    ${quickFilter(t('Filtrer les skills'), t('Nom, usage ou projet'), [['', t('Tous')], ...AGENT_IDS.map((a) => [a, agentShort(a), agentLogo(a, 18)])])}
    <section class="card" id="skills"><div class="skeleton"><span class="spin"></span></div></section>`;
  let list = [];
  const load = async () => {
    try { list = await api('GET', '/api/skills'); } catch (e) { fail(e); return; }
    draw();
  };
  const draw = () => {
    if (!$('#skills')) return;
    const shown = list.filter((x) => (!filter.pick || !x.agents.length || x.agents.includes(filter.pick)) && filter.has(x.name, x.description, ...x.projects.map((p) => projIndex.get(p)?.name || p)));
    filter.show(list.length > 1);
    if (list.length && !shown.length) { setHTML($('#skills'), `<p class="empty small">${t('Rien ne correspond à ce filtre.')}</p>`); return; }
    setHTML($('#skills'), shown.map((x) => `<div class="srow"><span class="picon">${ic('skill', 20, 2)}</span><button type="button" class="srow-t asbtn" data-act="edit" data-id="${esc(x.name)}"><b>${esc(x.name)}</b><span class="trow-l">${esc(x.description)}</span>
        <span class="srow-p">${agentMarks(x.agents)}${x.all ? `<span class="tchip accent">${t('Tous les projets')}</span>` : x.projects.length ? x.projects.slice(0, 6).map((p) => `<span class="tchip">${esc(projIndex.get(p)?.name || p)}</span>`).join('') + (x.projects.length > 6 ? `<span class="tchip">+${x.projects.length - 6}</span>` : '') : `<span class="tchip warn">${t('Rattaché à aucun projet')}</span>`}</span></button>
        <button type="button" class="btn icon" data-act="more" data-id="${esc(x.name)}" aria-haspopup="menu" aria-label="${t('Actions')}">${ic('dotsV', 20, 2)}</button></div>`).join('')
      || `<div class="empty stack" style="align-items:center;gap:14px">${ic('skill', 40, 1.6)}<b>${t('Aucun skill pour l’instant.')}</b><span class="muted">${t('Exemple : ta façon de relire du code, de rédiger un commit ou de publier une version.')}</span><button class="btn primary" data-act="new">${t('Créer un skill')}</button></div>`);
  };
  const filter = wireFilter(main, draw);
  const find = (el) => list.find((x) => x.name === el.dataset.id);
  const updateFrom = async (src) => {
    toast(t('Lecture du dépôt…'));
    try { pickImport(await api('POST', '/api/skills/import', { source: src }), load); } catch (e) { fail(e); }
  };
  bind(main, {
    new: () => skillDialog(null, load),
    import: () => importDialog(load),
    edit: (el) => skillDialog(find(el), load),
    more: (el) => { const x = find(el); menu(el, [{ label: t('Modifier'), icon: 'edit', run: () => skillDialog(x, load) }, ...(x.source ? [{ label: t('Mettre à jour depuis le dépôt'), icon: 'refresh', run: () => updateFrom(x.source) }] : []), { label: t('Supprimer'), icon: 'trash', run: async () => {
      if (!await confirmBox(t('Supprimer ce skill ?'), t('{name} sera aussi retiré des projets où il est rattaché.', { name: x.name }), t('Supprimer'))) return;
      try { await api('DELETE', `/api/skills/${enc(x.name)}`); toast(t('Skill supprimé')); load(); } catch (e) { fail(e); }
    } }]); },
  });
  load();
}
