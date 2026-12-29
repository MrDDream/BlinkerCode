// Page Projets.
import { esc } from '../load.js';
import { cmp, LANG, t, tp } from '../i18n.js';
import { $, $$, ago, api, confirmBox, DEPLOY, DN, enc, every, fail, fmtBytes, fmtHM, ic, isStale, overview, routeGen, setHTML, toast } from './core.js';
import { sessionStatus } from './status.js';
import { AGENT_LABELS } from './names.js';
import { agentDef, agentLogo, agentReposOf, agentShort, agentsInfo, aiAgents, deployStatus, loadAgents, openAi, openAiLabel } from './agents.js';
import { agentLine, indexProjects } from './shell.js';
import { refreshOverview } from './direct.js';
import { bind } from './router.js';
import { closePop, copyText, menu, popover } from './menus.js';
import { deployApp, withTrust } from './launch.js';
import { norm } from './palette.js';
import { facets, KNOWN_TECHS, pageHeader, platformBadges, PLATFORMS, platIcon, projectIcon, techBadges, techIcon } from './common.js';

/* ------------------------------------------------------------------- projets */
function projectCard(p) {
  const d = deployStatus(p.app), g = p.git;
  return `<article class="project" data-act="go" data-slug="${esc(p.slug)}">
    <div class="top">
      <a class="ident plain" href="#/projets/${enc(p.slug)}" title="${esc(p.path)}">${projectIcon(p, 'lg')}<span class="stack" style="gap:4px;min-width:0">
        <h3 class="ellipsis">${esc(p.name)}</h3>
        <span class="row nowrap" style="gap:8px;min-width:0"><span class="small muted mono ellipsis">${esc(p.slug)}</span>${g ? `<span class="pill sm ${g.changes ? 'accent' : ''}" title="${g.changes ? tp(g.changes, '{n} fichier non validé', '{n} fichiers non validés') : t('Branche courante')}">${ic('branch', 12, 2)}<span class="mono">${esc(g.branch)}</span>${g.changes ? ` · ${g.changes}` : ''}</span>` : ''}</span></span></a>
      <button class="btn icon sm" data-act="pmenu" data-slug="${esc(p.slug)}" aria-label="${t('Actions pour {name}', { name: esc(p.name) })}">${ic('dotsV', 20)}</button>
    </div>
    ${p.description ? `<p class="desc">${esc(p.description)}</p>` : ''}
    ${facets(p)}
    <div class="foot"><span>${t('Modifié {ago}', { ago: ago(p.last_activity) })}${p.app ? ` · <span class="c-${d.dot === 'ok' ? 'ok' : d.dot === 'err' ? 'err' : 'warn'}">${t('{status} sur {tool}', { status: esc(d.short), tool: DN() })}</span>` : ''}</span>
      <span class="row nowrap" style="gap:6px">${p.size != null ? `<span class="pill sm psize" title="${t('Taille du dossier')}">${ic('folder', 13, 2)}${fmtBytes(p.size)}</span>` : ''}${ic('chevron', 18, 2)}</span></div>
  </article>`;
}

/* Supprimer un projet : le dossier local va à la corbeille (30 jours). Rien sur GitHub ni chez l'outil de déploiement. */
export async function deleteProject(p, after) {
  const linked = [p.remote || p.git ? t('son dépôt distant (GitHub…)') : '', p.app_id ? t('son application {tool}', { tool: DEPLOY.name }) : ''].filter(Boolean);
  const list = linked.join(` ${t('et')} `);
  const ok = await confirmBox(t('Supprimer le projet {name} ?', { name: p.name }),
    t('Le dossier {path} part dans la corbeille de BlinkerCode, restaurable 30 jours (page Serveur). Les sessions d’IA et les terminaux du projet sont fermés.', { path: p.path || p.slug })
    + (linked.length ? ` ${tp(linked.length, 'Rien n’est supprimé ailleurs : {list} n’est pas touché.', 'Rien n’est supprimé ailleurs : {list} ne sont pas touchés.', { list })}` : ''),
    t('Mettre à la corbeille'));
  if (!ok) return;
  try {
    const r = await api('DELETE', `/api/projects/${enc(p.slug)}`, { confirm: p.slug });
    toast(t('{name} mis à la corbeille', { name: p.name }), false, { label: t('Annuler'), run: async () => {
      try { await api('POST', `/api/trash/${enc(r.trash_id)}/restore`); toast(t('{name} restauré', { name: p.name })); location.hash = `#/projets/${enc(p.slug)}`; } catch (e) { fail(e); }
    } });
    after?.();
  } catch (e) { fail(e); }
}

/* Nettoyer un projet : tâche de fond confiée à une IA, Claude Code, Codex ou Antigravity (elle sait ce qui sert encore,
   contrairement à un script). Par défaut un rapport seulement ; sinon elle supprime ce qui est sûr et laisse les
   changements à valider. */
const CLEAN_REPORT_FR = `Fais l'inventaire de ce qui ne sert plus dans ce projet, sans rien modifier ni supprimer :
fichiers et dossiers générés (builds, caches, journaux, dépendances installées), fichiers temporaires ou de sauvegarde,
doublons, ressources et code jamais utilisés, anciens scripts, dépendances déclarées mais inutilisées.
Réponds en français avec une liste groupée par catégorie : chemin, taille approximative, pourquoi ça peut partir,
et le niveau de certitude. Termine par la place que ça libérerait au total.`;
const CLEAN_DO_FR = `Nettoie ce projet de ce qui ne sert plus.
Règles :
- Supprime seulement ce qui est sûr : fichiers et dossiers générés qui se recréent (builds, caches, journaux),
  fichiers temporaires ou de sauvegarde, et ce qui n'est clairement plus utilisé nulle part.
- Ne touche jamais aux fichiers .env, aux secrets, aux données, aux migrations, ni au dossier .git.
- Pour les fichiers suivis par Git, utilise git rm : la suppression reste visible et annulable. Ne fais aucun commit.
- Dans le doute, garde le fichier et cite-le dans le rapport.
Réponds en français : ce que tu as supprimé (avec la place libérée), puis ce que tu as gardé par prudence.`;
// Mêmes consignes en anglais (interface en anglais : l'IA répond en anglais)
const CLEAN_REPORT_EN = `Take stock of what is no longer needed in this project, without modifying or deleting anything:
generated files and folders (builds, caches, logs, installed dependencies), temporary or backup files,
duplicates, assets and code that are never used, old scripts, dependencies that are declared but unused.
Reply in English with a list grouped by category: path, approximate size, why it can go,
and how certain you are. End with the total space this would free.`;
const CLEAN_DO_EN = `Clean this project of what is no longer needed.
Rules:
- Only delete what is safe: generated files and folders that get recreated (builds, caches, logs),
  temporary or backup files, and anything that is clearly no longer used anywhere.
- Never touch .env files, secrets, data, migrations, or the .git folder.
- For files tracked by Git, use git rm: the deletion stays visible and can be undone. Do not commit anything.
- When in doubt, keep the file and mention it in the report.
Reply in English: what you deleted (with the space freed), then what you kept to be safe.`;
const CLEAN_REPORT = LANG === 'fr' ? CLEAN_REPORT_FR : CLEAN_REPORT_EN;
export const CLEAN_DO = LANG === 'fr' ? CLEAN_DO_FR : CLEAN_DO_EN;
// Suite de la consigne quand on valide un inventaire, et introduction des précisions de l'utilisateur
export const CLEAN_APPROVED = LANG === 'fr'
  ? 'Voici l’inventaire que tu as fait et que j’ai validé. Supprime uniquement ce qu’il présente comme sûr, après avoir vérifié que c’est toujours le cas :'
  : 'Here is the inventory you made, which I have approved. Delete only what it lists as safe, after checking that this is still the case:';
export const CLEAN_NOTE = LANG === 'fr' ? 'Précisions de ma part :' : 'Additional notes from me:';
// Nature d'une tâche (les anciennes n'avaient pas le champ : on reconnaît la consigne, dans l'une ou l'autre langue)
const startsAny = (s, list) => !!s && list.some((x) => s.startsWith(x.slice(0, 40)));
export const taskKind = (tk) => tk.kind || (startsAny(tk.prompt, [CLEAN_REPORT_FR, CLEAN_REPORT_EN]) ? 'clean-report' : startsAny(tk.prompt, [CLEAN_DO_FR, CLEAN_DO_EN]) ? 'clean' : '');
export const fmtDur = (s) => (s < 90 ? t('{n} s', { n: Math.round(s) }) : s < 5400 ? t('{n} min', { n: Math.round(s / 60) }) : fmtHM(s));
async function cleanProject(p) {
  await loadAgents();
  const list = aiAgents();
  let agent = list.includes(agentsInfo?.default_agent) ? agentsInfo.default_agent : list[0];
  const d = document.createElement('dialog');
  // Textes selon l'IA choisie, qui fait le tri
  const texts = (a) => {
    const v = { agent: agentShort(a) };
    return [t('{agent} parcourt le projet en tâche de fond pour repérer ce qui ne sert plus : builds, caches, fichiers temporaires, code ou ressources inutilisés. Tu es prévenu à la fin.', v),
      t('{agent} liste ce qui peut partir, sans rien supprimer.', v),
      t('{agent} supprime ce qui est sûr. Les fichiers suivis par Git restent récupérables, rien n’est validé ni poussé.', v)];
  };
  const [intro, rep, del] = texts(agent);
  d.innerHTML = `<form method="dialog">
    <h2 class="row" style="gap:10px">${ic('broom', 24, 2)}${t('Nettoyer {name}', { name: esc(p.name) })}</h2>
    ${list.length > 1 ? `<div class="seg sm cl-agents" role="group" aria-label="${t('IA')}" style="align-self:flex-start">${list.map((a) => `<button type="button" class="ico" data-agent="${a}" aria-pressed="${a === agent}">${agentLogo(a, 18)}${AGENT_LABELS[a]}</button>`).join('')}</div>` : ''}
    <p class="muted small cl-t0" style="margin:0">${intro}</p>
    <label class="rc-opt"><input type="radio" name="how" value="report" checked><span class="grow"><b>${t('Rapport seulement')}</b><small class="cl-t1">${rep}</small></span></label>
    <label class="rc-opt"><input type="radio" name="how" value="do"><span class="grow"><b>${t('Nettoyer')}</b><small class="cl-t2">${del}</small></span></label>
    <div class="row" style="justify-content:flex-end">
      <button type="button" class="btn ghost" data-close>${t('Annuler')}</button>
      <button class="btn primary" value="ok">${ic('broom', 18, 2)}${t('Lancer')}</button>
    </div></form>`;
  document.body.append(d);
  $('[data-close]', d).onclick = () => d.close('cancel');
  const seg = $('.cl-agents', d);
  if (seg) seg.onclick = (e) => {
    const b = e.target.closest('[data-agent]');
    if (!b) return;
    agent = b.dataset.agent;
    for (const x of $$('[data-agent]', seg)) x.setAttribute('aria-pressed', String(x === b));
    texts(agent).forEach((txt, i) => { $(`.cl-t${i}`, d).textContent = txt; });
  };
  const ok = await new Promise((res) => { d.addEventListener('close', () => res(d.returnValue === 'ok')); d.showModal(); });
  const how = $('input[name=how]:checked', d).value;
  d.remove();
  if (!ok) return;
  try {
    // Inventaire sans rien modifier : mode « lecture » de l'agent (plan d'abord pour Claude et Antigravity,
    // lecture seule pour Codex) ; nettoyage : mode automatique
    const reportMode = agentDef(agent)?.report_mode || (agent === 'codex' ? 'read-only' : 'plan');
    await withTrust((trust) => api('POST', `/api/projects/${enc(p.slug)}/tasks`, how === 'do' ? { prompt: CLEAN_DO, mode: 'auto', kind: 'clean', trust, agent } : { prompt: CLEAN_REPORT, mode: reportMode, kind: 'clean-report', trust, agent }));
    toast(how === 'do' ? t('Nettoyage de {name} lancé', { name: p.name }) : t('Inventaire de {name} lancé', { name: p.name }), false, { label: t('Voir'), run: () => { location.hash = `#/projets/${enc(p.slug)}/claude`; } });
  } catch (e) { fail(e); }
}

function projectMenu(anchor, p, reload) {
  const h = `#/projets/${enc(p.slug)}`;
  menu(anchor, [
    { label: t('Ouvrir'), icon: 'folderOpen', run: () => { location.hash = h; } },
    { label: openAiLabel(), icon: 'spark', run: () => openAi(p.slug, p.name) },
    p.claude.running ? { label: t('Voir la session Claude en arrière-plan'), icon: 'eye', run: () => { location.hash = `${h}/claude`; } } : null,
    { label: t('Fichiers'), icon: 'file', run: () => { location.hash = `${h}/fichiers`; } },
    p.git ? { label: 'Git', icon: 'branch', run: () => { location.hash = `${h}/git`; } } : null,
    p.app_id ? { label: t('Déployer sur {tool}', { tool: DEPLOY.name }), icon: 'upload', run: () => deployApp(p.app_id, p.name).then(reload) } : null,
    { label: t('Nettoyer…'), icon: 'broom', run: () => cleanProject(p) },
    { label: t('Copier le chemin'), icon: 'copy', run: () => copyText(p.path, t('Chemin copié')) },
    { label: t('Supprimer le projet…'), icon: 'trash', danger: true, run: () => deleteProject(p, reload) },
  ]);
}

export async function viewProjects(main) {
  const gen = routeGen;
  if (!overview) await refreshOverview();
  if (isStale(gen)) return;
  let all = [], query = '';
  let sort = { k: 'recent', dir: -1 };
  let view = 'list';
  // Filtres par plateforme et par techno (cases à cocher) : un projet passe s'il a l'une des valeurs cochées
  let fsel = { pf: [], tg: [] }, quick = '';
  try { view = localStorage.getItem('blinkercode.pview') || 'list'; } catch (_) { /* défaut : liste */ }
  try { fsel = { pf: [], tg: [], ...JSON.parse(localStorage.getItem('blinkercode.pfilters') || '{}') }; } catch (_) { /* aucun filtre */ }
  const saveF = () => { try { localStorage.setItem('blinkercode.pfilters', JSON.stringify(fsel)); } catch (_) { /* rien */ } };
  const FGROUPS = { pf: [t('Plateformes'), 'platforms', platIcon], tg: [t('Technos'), 'tags', techIcon] };
  const values = (k) => {
    const n = new Map();
    for (const p of all) for (const v of p[FGROUPS[k][1]] || []) if (k === 'pf' || !PLATFORMS.includes(v)) n.set(v, (n.get(v) || 0) + 1);
    const order = k === 'pf' ? PLATFORMS : KNOWN_TECHS;
    const rank = (v) => (order.includes(v) ? order.indexOf(v) : order.length);
    return [...n].sort((a, b) => rank(a[0]) - rank(b[0]) || cmp(a[0], b[0]));
  };
  main.innerHTML = `
    ${pageHeader(`${t('Projets')} <span class="h1-n" id="p-count"></span>`, '',
    `<a class="btn primary" href="#/nouveau">${ic('plus', 20, 2.2)}${t('Nouveau projet')}</a>`)}
    <div class="toolbar">
      <label class="searchbox">${ic('search', 20, 2)}<span class="sr">${t('Filtrer les projets')}</span><input type="search" id="q" placeholder="${t('Filtrer par nom ou techno')}"></label>
      <div class="row" role="group" aria-label="${t('Filtres')}" id="filters" style="gap:6px"></div>
      <div class="seg" role="group" aria-label="${t('Affichage')}" id="views"></div>
    </div>
    <div id="plist"><div class="skeleton"><span class="spin"></span></div></div>`;

  const sorted = (list) => [...list].sort((a, b) => (sort.k === 'name'
    ? cmp(a.name, b.name) * sort.dir
    : sort.k === 'size' ? ((a.size || 0) - (b.size || 0)) * sort.dir
      : (a.last_activity - b.last_activity) * sort.dir));
  const draw = () => {
    if (!$('#plist')) return;
    const none = !fsel.pf.length && !fsel.tg.length && !quick;
    const QUICK = [['agent', t('Avec un agent')], ...(DEPLOY.provider ? [['online', t('En ligne')]] : []), ['git', t('À valider')]];
    if (all.length) setHTML($('#p-count'), `<span aria-hidden="true">${all.length}</span><span class="sr">${tp(all.length, '{n} projet', '{n} projets')}</span>`);
    setHTML($('#filters'), `<button type="button" class="chip" data-act="f-all" aria-pressed="${none}">${t('Tous')}</button>`
      + QUICK.map(([k, l]) => `<button type="button" class="chip" data-act="f-quick" data-k="${k}" aria-pressed="${quick === k}">${l}</button>`).join('')
      + Object.entries(FGROUPS).map(([k, [l]]) => `<button type="button" class="chip fsel" data-act="f-open" data-k="${k}" aria-haspopup="true" aria-pressed="${!!fsel[k].length}">${l}${fsel[k].length ? ` · ${fsel[k].length === 1 ? esc(fsel[k][0]) : fsel[k].length}` : ''}${ic('chevronDown', 16, 2)}</button>`).join(''));
    setHTML($('#views'), [['grid', t('Cartes')], ['list', t('Liste')]].map(([id, l]) => `<button type="button" data-act="view" data-v="${id}" aria-pressed="${id === view}">${l}</button>`).join(''));
    const q = norm(query);
    const has = (p, k) => !fsel[k].length || fsel[k].some((v) => (p[FGROUPS[k][1]] || []).includes(v));
    const fits = { agent: (p) => p.claude.running || agentReposOf(p.slug).length, online: (p) => p.app && deployStatus(p.app).dot === 'ok', git: (p) => p.git?.changes };
    const list = sorted(all.filter((p) => has(p, 'pf') && has(p, 'tg') && (!quick || fits[quick](p))
      && (!q || norm(`${p.name} ${p.slug} ${p.tags.join(' ')}`).includes(q))));
    if (!list.length) {
      setHTML($('#plist'), `<div class="empty card">${all.length ? t('Aucun projet ne correspond.') : `${t('Aucun projet pour l’instant.')} <a href="#/nouveau">${t('Crée le premier')}</a>.`}</div>`);
      return;
    }
    if (view === 'grid') { setHTML($('#plist'), `<div class="projects">${list.map(projectCard).join('')}</div>`); return; }
    const arrow = (k) => (sort.k === k ? ic(sort.dir > 0 ? 'chevronUp' : 'chevronDown', 13, 2) : '');
    const sortAttr = (k) => (sort.k === k ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none');
    setHTML($('#plist'), `<div class="card" style="overflow:hidden"><div class="scrollx"><table class="table ptable">
      <thead><tr>
        <th aria-sort="${sortAttr('name')}"><button class="th" data-act="sort" data-k="name">${t('Nom')}${arrow('name')}</button></th>
        <th class="hide-md">${t('Plateformes')}</th><th class="hide-sm">${t('Technos')}</th><th class="hide-sm">${t('Branche')}</th><th>${t('Agents')}</th>${DEPLOY.provider ? `<th class="hide-sm">${t('En ligne')}</th>` : ''}
        <th class="hide-sm" aria-sort="${sortAttr('recent')}"><button class="th" data-act="sort" data-k="recent">${t('Modifié')}${arrow('recent')}</button></th>
        <th><span class="sr">${t('Actions')}</span></th>
      </tr></thead><tbody>
      ${list.map((p) => {
    const d = deployStatus(p.app), g = p.git;
    const ags = agentReposOf(p.slug).filter((r) => !r.branch), bg = p.claude.running && !ags.some((r) => r.agent === 'claude');
    return `<tr data-act="go" data-slug="${esc(p.slug)}">
          <td><span class="row nowrap" style="gap:14px">${projectIcon(p)}<span class="stack" style="gap:0;min-width:0"><a class="plain" href="#/projets/${enc(p.slug)}" title="${esc(p.path)}"><b>${esc(p.name)}</b></a>${p.description ? `<span class="muted ellipsis pdesc">${esc(p.description)}</span>` : ''}</span></span></td>
          <td class="hide-md"><span class="plats">${platformBadges(p.platforms || [])}</span></td>
          <td class="hide-sm"><span class="row nowrap techs" style="gap:10px">${techBadges(p.tags, 5)}</span></td>
          <td class="hide-sm">${g ? `<span class="p-br"><span class="mono ellipsis" title="${esc(g.branch)}">${esc(g.branch)}</span>${g.changes ? `<span class="small c-warn">${tp(g.changes, '{n} modifié', '{n} modifiés')}</span>` : ''}</span>` : `<span class="muted">${t('Sans Git')}</span>`}</td>
          <td>${ags.length || bg ? `<span class="row nowrap p-ags">${ags.map((r) => `<span title="${esc(`${agentShort(r.agent)} : ${agentLine(r).text}`)}">${agentLogo(r.agent, 22)}${agentLine(r).rank < 2 ? `<span class="dot ${agentLine(r).dot}"></span>` : ''}</span>`).join('')}${bg ? `<span title="${esc(sessionStatus(p.claude).short)}">${agentLogo('claude', 22)}<span class="dot ${sessionStatus(p.claude).dot}"></span></span>` : ''}</span>` : `<span class="muted">${t('Aucun')}</span>`}</td>
          ${DEPLOY.provider ? `<td class="hide-sm nowrap">${p.app ? `<span class="row nowrap ${d.dot === 'err' ? 'c-err' : ''}" style="gap:8px"><span class="dot ${d.dot}"></span>${esc(d.short)}</span>` : `<span class="row nowrap muted" style="gap:8px"><span class="dot"></span>${t('Local')}</span>`}</td>` : ''}
          <td class="hide-sm muted nowrap">${ago(p.last_activity)}</td>
          <td style="text-align:right"><button class="btn icon" data-act="pmenu" data-slug="${esc(p.slug)}" aria-label="${t('Actions pour {name}', { name: esc(p.name) })}">${ic('dotsV', 22)}</button></td>
        </tr>`;
  }).join('')}
      </tbody></table></div></div>`);
  };
  const load = async () => { try { all = await api('GET', '/api/projects'); indexProjects(all); draw(); } catch (e) { fail(e); } };
  bind(main, {
    'f-all': () => { fsel = { pf: [], tg: [] }; quick = ''; saveF(); draw(); },
    'f-quick': (el) => { quick = quick === el.dataset.k ? '' : el.dataset.k; draw(); },
    'f-open': (el) => {
      const k = el.dataset.k, [label, , icon] = FGROUPS[k];
      const vals = values(k);
      const one = k === 'pf' ? t('Rechercher une plateforme') : t('Rechercher une techno');
      const pop = popover(el, `<div class="fpop" role="group" aria-label="${label}">
        <div class="fpop-head"><b>${label}</b><span class="fpop-n small muted"></span></div>
        <label class="fpop-search">${ic('search', 18, 2)}<span class="sr">${one}</span><input type="search" placeholder="${one}…" autocomplete="off" spellcheck="false"></label>
        <div class="fpop-list">${vals.map(([v, n]) => `<label class="fopt" data-v="${esc(norm(v))}"><input type="checkbox" value="${esc(v)}" ${fsel[k].includes(v) ? 'checked' : ''}><span class="fbox" aria-hidden="true">${ic('check', 14, 3)}</span><span class="fic">${icon(v) || ic('code', 16, 2)}</span><span class="grow ellipsis">${esc(v)}</span><span class="fcount">${n}</span></label>`).join('')}
          <div class="fpop-empty small muted" ${vals.length ? 'hidden' : ''}>${vals.length ? t('Aucune correspondance') : t('Aucune pour l’instant')}</div></div>
        <div class="fpop-foot"><button type="button" class="btn sm ghost" data-clear>${t('Tout décocher')}</button><button type="button" class="btn sm tonal" data-done>${t('OK')}</button></div>
      </div>`, (e) => {
        if (e.target.closest('[data-clear]')) { for (const i of $$('.fopt input', pop)) i.checked = false; sync(); }
        if (e.target.closest('[data-done]')) closePop();
      });
      if (!pop) return;
      const inp = $('.fpop-search input', pop);
      const sync = () => {
        fsel[k] = $$('.fopt input:checked', pop).map((i) => i.value);
        const n = fsel[k].length;
        $('.fpop-n', pop).textContent = n ? tp(n, '{n} cochée', '{n} cochées') : t('Aucun filtre');
        $('[data-clear]', pop).disabled = !n;
        saveF(); draw();
      };
      const filter = () => {
        const q = norm(inp.value.trim());
        let shown = 0;
        for (const o of $$('.fopt', pop)) { const ok = !q || o.dataset.v.includes(q); o.hidden = !ok; shown += ok; }
        $('.fpop-empty', pop).hidden = shown > 0 || !vals.length;
      };
      pop.onchange = (e) => { if (e.target.closest('.fopt')) sync(); };
      inp.oninput = filter;
      // Entrée : coche (ou décoche) la première valeur affichée
      inp.onkeydown = (e) => {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        const first = $$('.fopt', pop).find((o) => !o.hidden);
        if (first) { const c = $('input', first); c.checked = !c.checked; sync(); inp.select(); }
      };
      $('.fpop-n', pop).textContent = fsel[k].length ? tp(fsel[k].length, '{n} cochée', '{n} cochées') : t('Aucun filtre');
      $('[data-clear]', pop).disabled = !fsel[k].length;
      // Liste ouverte sous la puce, alignée à gauche
      const r = el.getBoundingClientRect();
      pop.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - pop.offsetWidth - 8)) + window.scrollX}px`;
      if (matchMedia('(pointer: fine)').matches) inp.focus();
    },
    view: (el) => { view = el.dataset.v; try { localStorage.setItem('blinkercode.pview', view); } catch (_) { /* rien */ } draw(); },
    sort: (el) => { const k = el.dataset.k; sort = sort.k === k ? { k, dir: -sort.dir } : { k, dir: k === 'name' ? 1 : -1 }; draw(); },
    go: (el, e) => { if (!e.target.closest('a,button')) location.hash = `#/projets/${enc(el.dataset.slug)}`; },
    pmenu: (el) => { const p = all.find((x) => x.slug === el.dataset.slug); if (p) projectMenu(el, p, load); },
  });
  $('#q').oninput = (e) => { query = e.target.value; draw(); };
  await load();
  every(15000, load);
}
