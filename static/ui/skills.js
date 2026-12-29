// Page Skills.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, enc, fail, ic, isStale, routeGen, setHTML, toast } from './core.js';
import { loadProjIndex, projIndex } from './shell.js';
import { bind } from './router.js';
import { menu } from './menus.js';
import { norm } from './palette.js';
import { pageHeader, projectIcon } from './common.js';

import { formDialog } from './dialogs.js';

/* ------------------------------------------------------------------ skills */
// Projets à cocher (skills) : recherche au-dessus dès qu'il y en a beaucoup
const projectChecks = (sel) => `${projIndex.size > 8 ? `<label class="fpop-search">${ic('search', 18, 2)}<span class="sr">${t('Rechercher un projet')}</span><input type="search" data-pq placeholder="${t('Rechercher un projet')}…"></label>` : ''}
  <div class="pchecks">${[...projIndex.values()].sort((a, b) => a.name.localeCompare(b.name)).map((p) => `<label data-v="${esc(norm(`${p.name} ${p.slug}`))}">${projectIcon(p)}<span class="ellipsis">${esc(p.name)}</span><input type="checkbox" class="chk" name="project" value="${esc(p.slug)}" ${sel.includes(p.slug) ? 'checked' : ''}></label>`).join('') || `<p class="small muted">${t('Aucun projet.')}</p>`}</div>`;
function skillDialog(sk, done) {
  const f = formDialog(`<h2>${sk ? t('Modifier le skill') : t('Nouveau skill')}</h2>
    <label class="field"><span>${t('Nom')}</span><input name="name" required maxlength="64" value="${esc(sk?.name || '')}" placeholder="revue-de-code"></label>
    <label class="field"><span>${t('Quand l’utiliser')}</span><textarea name="description" rows="2" required maxlength="1000" placeholder="${t('Ex. : quand on demande de relire du code ou une branche')}">${esc(sk?.description || '')}</textarea><span class="hint">${t('L’agent lit cette phrase pour décider de charger le skill.')}</span></label>
    <label class="field"><span>${t('Consignes')}</span><textarea name="body" rows="10" required class="mono" placeholder="${t('Les étapes à suivre, les règles à respecter, les commandes utiles…')}">${esc(sk?.body || '')}</textarea></label>
    <label class="check"><span><b>${t('Tous les projets')}</b><small>${t('Y compris les prochains et les conversations sans projet.')}</small></span><input type="checkbox" role="switch" class="switch" name="all" ${sk?.all ? 'checked' : ''}></label>
    <div class="stack" style="gap:8px" id="sk-p" ${sk?.all ? 'hidden' : ''}><span class="flabel">${t('Projets')}</span>${projectChecks(sk?.projects || [])}</div>`,
  async (x) => {
    const body = { name: x.elements.name.value, description: x.description.value, body: x.body.value, all: x.all.checked, projects: $$('[name=project]:checked', x).map((c) => c.value) };
    await api(sk ? 'PUT' : 'POST', sk ? `/api/skills/${enc(sk.name)}` : '/api/skills', body);
    toast(t('Skill enregistré'));
    done();
  });
  f.all.onchange = () => { $('#sk-p', f).hidden = f.all.checked; };
  const q = $('[data-pq]', f);
  if (q) q.oninput = () => { for (const l of $$('.pchecks label', f)) l.hidden = !l.dataset.v.includes(norm(q.value.trim())); };
}
export async function viewSkills(main) {
  const gen = routeGen;
  await loadProjIndex();
  if (isStale(gen)) return;
  main.innerHTML = `${pageHeader(t('Skills'), t('Des consignes écrites une fois, que Claude, Codex et Antigravity chargent d’eux-mêmes quand la tâche s’y prête.'), `<button class="btn primary" data-act="new">${ic('plus', 18, 2)}${t('Nouveau skill')}</button>`)}
    <section class="card" id="skills"><div class="skeleton"><span class="spin"></span></div></section>`;
  let list = [];
  const load = async () => {
    try { list = await api('GET', '/api/skills'); } catch (e) { fail(e); return; }
    setHTML($('#skills'), list.map((x) => `<div class="srow"><span class="picon">${ic('skill', 20, 2)}</span><button type="button" class="srow-t asbtn" data-act="edit" data-id="${esc(x.name)}"><b>${esc(x.name)}</b><span class="trow-l">${esc(x.description)}</span>
        <span class="srow-p">${x.all ? `<span class="tchip accent">${t('Tous les projets')}</span>` : x.projects.length ? x.projects.slice(0, 6).map((p) => `<span class="tchip">${esc(projIndex.get(p)?.name || p)}</span>`).join('') + (x.projects.length > 6 ? `<span class="tchip">+${x.projects.length - 6}</span>` : '') : `<span class="tchip warn">${t('Rattaché à aucun projet')}</span>`}</span></button>
        <button type="button" class="btn icon" data-act="more" data-id="${esc(x.name)}" aria-haspopup="menu" aria-label="${t('Actions')}">${ic('dotsV', 20, 2)}</button></div>`).join('')
      || `<div class="empty stack" style="align-items:center;gap:14px">${ic('skill', 40, 1.6)}<b>${t('Aucun skill pour l’instant.')}</b><span class="muted">${t('Exemple : ta façon de relire du code, de rédiger un commit ou de publier une version.')}</span><button class="btn primary" data-act="new">${t('Créer un skill')}</button></div>`);
  };
  const find = (el) => list.find((x) => x.name === el.dataset.id);
  bind(main, {
    new: () => skillDialog(null, load),
    edit: (el) => skillDialog(find(el), load),
    more: (el) => { const x = find(el); menu(el, [{ label: t('Modifier'), icon: 'edit', run: () => skillDialog(x, load) }, { label: t('Supprimer'), icon: 'trash', run: async () => {
      if (!await confirmBox(t('Supprimer ce skill ?'), t('{name} sera aussi retiré des projets où il est rattaché.', { name: x.name }), t('Supprimer'))) return;
      try { await api('DELETE', `/api/skills/${enc(x.name)}`); toast(t('Skill supprimé')); load(); } catch (e) { fail(e); }
    } }]); },
  });
  load();
}
