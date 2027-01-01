// Page Accueil.
import { digestBlock, drawHomeDigest } from './digest.js';
import { esc } from '../load.js';
import { fmtPct, t, tp } from '../i18n.js';
import { liveState, onLive } from '../live.js';
import { keep, kept } from './drafts.js';
import { $, $$, ago, api, confirmBox, DEPLOY, enc, every, fail, ic, isStale, onLeave, overview, routeGen, setHTML, since, toast } from './core.js';
import { modeIcon, modeLabel } from './status.js';
import { AGENT_LABELS } from './names.js';
import {
  agentStartMode, agentId, agentLogo, agentModels, agentModes, agentPref, agentShort,
  availableAgents, deployStatus, loadAgents, modelLabel, modelPref, pickModel, setModelPref, setModePref, localMark } from './agents.js';
import { agentRows, duoIcon, indexProjects, liveAgents, loadProjIndex, projIndex } from './shell.js';
import { refreshOverview } from './direct.js';
import { bind, route } from './router.js';
import { versusDialog } from './versus.js';
import { homeDialog } from './custom.js';
import { loadPersonal, personal, pinRows, snippets } from './personal.js';
import { menu, pickProject } from './menus.js';
import { wireSlash } from './slash.js';
import { delegationDialog, deployApp, newAgent, withTrust } from './launch.js';
import { brQ, claudeHash, FREE, openTask, projectIcon, sessionActs, taskRows } from './common.js';

/* ------------------------------------------------------------------- accueil */
/* Question d'un agent (menu lu dans son terminal) : texte complet et réponses en boutons */
const chatUrl = (r) => `/api/projects/${enc(r.slug)}/chat${brQ(r.branch, r.agent)}`;
export const askData = (m, r) => `data-slug="${esc(r.slug)}" data-branch="${esc(r.branch || '')}" data-agent="${agentId(r.agent)}" data-menu="${esc(m.id)}"`;
// Texte à lire en entier avant de répondre : s'il dépasse son cadre, c'est écrit (une fin cachée peut être la partie dangereuse)
const askText = (text) => {
  const lines = text.split('\n'), rows = lines.reduce((n, l) => n + Math.max(1, Math.ceil(l.length / 40)), 0);
  return `<pre class="ask-q" tabindex="0">${esc(text)}</pre>${rows > 14 ? `<p class="ask-long">${ic('chevronDown', 16, 2)}${tp(lines.length, 'Texte long : fais défiler le cadre pour tout lire avant de répondre.', 'Texte long ({n} lignes) : fais défiler le cadre pour tout lire avant de répondre.')}</p>` : ''}`;
};
export function menuCard(m, r) {
  // Un plan se lit avant d’être approuvé : dans la conversation
  if (m.plan) return `<p>${t('Un plan est à approuver.')}</p><div class="ask-opts"><a class="btn primary" href="${claudeHash(r.slug, r.branch, r.agent)}">${t('Lire le plan')}</a></div>`;
  const da = askData(m, r);
  // Question incomplète (début sorti de l’écran, commande raccourcie) : le serveur ne donne aucun choix à valider
  return `${m.question ? askText(m.question) : ''}
    <div class="ask-opts">${m.options.map((o, i) => `<button type="button" class="btn ${i ? '' : 'primary'}" data-act="menu-answer" ${da} data-i="${i}">${esc(o)}</button>`).join('')}</div>`;
}
export async function answerMenu(el) {
  const d = el.dataset, box = el.closest('.ask-opts');
  for (const b of $$('button', box)) b.disabled = true;
  try {
    const st = await api('POST', `/api/projects/${enc(d.slug)}/chat/answer${brQ(d.branch || null, d.agent)}`, { menu: d.menu, option: +d.i });
    toast(t('Réponse envoyée'));
    return st;
  } catch (e) { fail(e); for (const b of $$('button', box)) b.disabled = false; return null; }
}
/* Questions à choix d'un agent, une par une comme dans l'app Claude. Les réponses en cours et la question affichée survivent
   aux mises à jour de la conversation. */
export const formDrafts = new Map();
export function formCard(f, name) {
  const n = f.questions.length, step = f.step?.length ? f.step : null, total = step ? step[1] : n;
  const more = !!step && step[0] < step[1];
  return `<form class="aform${f.reply ? '' : ' wait'}" data-id="${esc(f.id)}" ${more ? 'data-more="1"' : ''}><header>
      ${n > 1 ? `<button type="button" class="btn icon sm" data-form="prev" aria-label="${t('Précédente')}">${ic('chevron', 20, 2)}</button>` : ''}
      <span class="aform-n" aria-live="polite" ${step ? '' : 'data-count="1"'}>${total > 1 ? t('{n} sur {total}', { n: step ? step[0] : 1, total }) : t('{agent} te demande', { agent: name })}</span>
      ${n > 1 ? `<button type="button" class="btn icon sm" data-form="next" aria-label="${t('Suivante')}">${ic('chevron', 20, 2)}</button>` : ''}
      <span class="spacer"></span>${f.reply ? '' : `<button type="button" class="btn ghost sm" data-act="aview" data-v="term">${t('Terminal')}</button><button type="button" class="btn icon sm" data-form="close" aria-label="${t('Annuler la question')}" title="${t('Annuler la question')}">${ic('x', 20, 2)}</button>`}</header>
    ${f.questions.map((q, i) => { const kind = q.multi ? 'checkbox' : 'radio'; return `<fieldset ${i ? 'hidden' : ''}><legend>${esc(q.question)}</legend>${q.options.map((o, k) => `<label class="aopt"><input type="${kind}" name="q${i}" value="${k}"><span><b>${esc(o.label)}</b>${o.description ? `<small>${esc(o.description)}</small>` : ''}${o.preview ? `<pre>${esc(o.preview)}</pre>` : ''}</span></label>`).join('')}
      <label class="aopt"><input type="${kind}" name="q${i}" value="text"><input type="text" name="t${i}" maxlength="1000" autocomplete="off" placeholder="${t('Autre chose')}" aria-label="${t('Autre chose')}"></label>
      ${q.multi ? '<p class="aform-c" aria-live="polite"></p>' : ''}</fieldset>`; }).join('')}
    <footer>${n > 1 ? `<button type="button" class="btn" data-form="skip">${t('Passer')}</button>` : ''}<button type="submit" class="btn primary"></button></footer></form>`;
}
// Affiche la question en cours, son compteur et les boutons utilisables
function drawForm(el, at) {
  const sets = $$('fieldset', el), n = sets.length, last = at === n - 1, answers = formAnswers(el), a = answers[at];
  el.dataset.at = at;
  sets.forEach((x, i) => { x.hidden = i !== at; });
  const label = $('.aform-n', el), count = $('.aform-c', sets[at]), c = a.options.length + (a.text ? 1 : 0);
  if (label.dataset.count && n > 1) label.textContent = t('{n} sur {total}', { n: at + 1, total: n });
  if (count) count.textContent = tp(c, '{n} sélectionnée', '{n} sélectionnées');
  const btn = (k) => $(`[data-form="${k}"]`, el), some = answers.some((x) => x.options.length || x.text);
  if (n > 1) { btn('prev').disabled = !at; btn('next').disabled = last; btn('skip').disabled = last && !answers.slice(0, -1).some((x) => x.options.length || x.text); }
  const go = $('[type="submit"]', el);
  go.textContent = !last || el.dataset.more ? t('Suivant') : t('Envoyer');
  go.disabled = !c || (last && !some);
}
export function fillForm(el) {
  if (!el) return;
  const d = formDrafts.get(el.dataset.id);
  if (d) for (const x of el.elements) { if (x.type === 'text') x.value = d.data.get(x.name)?.[0] || ''; else if (x.name) x.checked = (d.data.get(x.name) || []).includes(x.value); }
  drawForm(el, d?.at || 0);
}
export function saveForm(el, target, at = +el.dataset.at || 0) {
  // Écrire dans « Autre chose » le choisit
  if (target?.type === 'text') target.previousElementSibling.checked = !!target.value.trim();
  const data = new Map();
  for (const [k, v] of new FormData(el)) data.set(k, [...(data.get(k) || []), v]);
  formDrafts.clear(); formDrafts.set(el.dataset.id, { data, at });
  drawForm(el, at);
}
export function formAnswers(el) {
  return $$('fieldset', el).map((_, i) => {
    const on = $$(`[name="q${i}"]:checked`, el).map((x) => x.value);
    return { options: on.filter((v) => v !== 'text').map(Number), text: on.includes('text') ? el.elements[`t${i}`].value.trim() : '' };
  });
}
export const growArea = (ta, max = 240) => { ta.style.height = 'auto'; ta.style.height = `${Math.min(max, ta.scrollHeight)}px`; };
// Entrée envoie, Maj + Entrée va à la ligne ; au doigt, Entrée va toujours à la ligne
export const sendKey = (e) => e.key === 'Enter' && !e.shiftKey && !e.isComposing && matchMedia('(pointer: fine)').matches;

export async function viewDashboard(main) {
  const gen = routeGen;
  if (!overview) await refreshOverview();
  if (isStale(gen)) return;
  let projects = null;
  main.innerHTML = `<div class="home">
    <header class="home-top"><div class="row nowrap"><h1 class="grow">${t('Sur quoi on travaille ?')}</h1><button type="button" class="btn icon" data-act="home-edit" aria-label="${t('Personnaliser l’accueil')}" title="${t('Personnaliser l’accueil')}">${ic('sliders', 20, 2)}</button></div>
      <form class="composer" id="hc">
        <label class="sr" for="hc-text">${t('Ta demande')}</label>
        <textarea id="hc-text" rows="2" placeholder="${t('Décris une tâche : l’agent travaille seul et te prévient à la fin')}"></textarea>
        <div class="composer-bar"><button type="button" class="btn icon cadd" data-act="hc-snips" aria-label="${t('Messages enregistrés')}" title="${t('Messages enregistrés')}">${ic('archive', 20, 2)}</button><button type="button" class="cchip" data-act="hc-project" aria-haspopup="menu" id="hc-p"></button><button type="button" class="cchip" data-act="hc-agent" aria-haspopup="menu" id="hc-a"></button><button type="button" class="cchip quiet" data-act="hc-mode" aria-haspopup="menu" id="hc-m"></button><button type="button" class="cchip quiet" data-act="hc-model" aria-haspopup="menu" id="hc-o" title="${t('Modèle')}"></button>
          <span class="grow"></span><button class="btn icon csend" aria-label="${t('Confier la tâche')}" title="${t('Confier la tâche')}">${ic('arrowUp', 20, 2.2)}</button></div>
      </form></header>
    <div class="home-cols" id="home-blocks"></div></div>`;
  // Blocs choisis et rangés par la personne (Personnaliser)
  const BLOCKS = {
    agents: `<section class="card home-agents" aria-labelledby="hag-t"><div class="card-head"><h2 id="hag-t">${t('Agents en cours')}</h2><button type="button" class="btn sm ghost" data-act="home-agent">${ic('plus', 16, 2)}${t('Ouvrir un agent')}</button></div><div id="home-agents"></div></section>`,
    digest: digestBlock(),
    todo: `<section class="card" aria-labelledby="todo-t"><div class="card-head"><h2 id="todo-t">${t('À traiter')}</h2></div>
        <div id="todo"><div class="skeleton"><span class="spin"></span></div></div></section>`,
    tasks: `<section class="card" aria-labelledby="tasks-t"><div class="card-head"><h2 id="tasks-t">${t('Tâches de fond')}</h2><button class="btn sm ghost" data-act="tasks-clear" id="tasks-clear" hidden>${t('Effacer les terminées')}</button></div>
        <div id="tasks"><div class="skeleton"><span class="spin"></span></div></div></section>`,
    pins: `<section class="card" aria-labelledby="pins-t"><div class="card-head"><h2 id="pins-t">${t('Conversations épinglées')}</h2></div><div id="home-pins"></div></section>`,
    recent: `<section class="card" aria-labelledby="rec-t">
      <div class="card-head"><h2 id="rec-t">${t('Projets récents')}</h2><a class="btn sm ghost" href="#/projets">${t('Tout voir')}</a></div>
      <div id="rec" class="rec-row"><div class="skeleton"><span class="spin"></span></div></div>
    </section>`,
  };
  const drawPinned = () => { if ($('#home-pins')) setHTML($('#home-pins'), pinRows() || `<div class="empty small">${t('Aucune. Épingle une conversation depuis l’historique d’un projet.')}</div>`); };
  await loadPersonal().catch(() => { /* ordre par défaut */ });
  if (isStale(gen)) return;
  const blocks = (personal().home.length ? personal().home : Object.keys(BLOCKS).map((id) => ({ id, on: id !== 'pins', wide: id === 'agents' || id === 'recent' }))).filter((b) => b.on && BLOCKS[b.id]);
  $('#home-blocks').innerHTML = blocks.map((b) => `<div class="hcell ${b.wide ? 'wide' : ''}">${BLOCKS[b.id]}</div>`).join('');
  drawPinned();
  if (blocks.some((b) => b.id === 'digest')) drawHomeDigest();
  const homeKey = JSON.stringify(personal().home);
  const onPersonal = () => { if (JSON.stringify(personal().home) !== homeKey) route(); else drawPinned(); };
  document.addEventListener('personal', onPersonal);
  onLeave(() => document.removeEventListener('personal', onPersonal));

  /* --- nouvelle tâche --- */
  const C = { slug: null, agent: null, mode: null, model: '' };
  try { C.slug = localStorage.getItem('blinkercode.lastp'); } catch (_) { /* rien */ }
  const cProject = () => (C.slug === FREE ? { slug: FREE, name: t('Sans projet') } : projects?.find((p) => p.slug === C.slug));
  const drawComposer = () => {
    if (!$('#hc-p') || !projects) return;
    if (!cProject()) C.slug = [...projects].sort((a, b) => b.last_activity - a.last_activity)[0]?.slug || null;
    const p = cProject(), list = availableAgents();
    // Aucune IA installée : on garde l'agent affiché, sinon chaque dessin en demande un autre, sans fin
    if (!C.agent || (list.length && !list.includes(C.agent))) { const pref = C.slug ? agentPref(C.slug) : 'claude'; C.agent = list.includes(pref) ? pref : list[0] || 'claude'; C.mode = null; C.model = modelPref(C.agent); }
    const down = ic('chevronDown', 16, 2);
    setHTML($('#hc-p'), p ? `${projectIcon(p)}<span class="ellipsis">${esc(p.name)}</span>${down}` : t('Aucun projet'));
    setHTML($('#hc-a'), `${agentLogo(C.agent, 18)}${agentShort(C.agent)}${down}`);
    setHTML($('#hc-m'), `${C.mode ? ic(modeIcon(C.mode), 18, 2) : ''}<span class="ellipsis">${esc(C.mode ? modeLabel(C.mode, C.agent) : '…')}</span>${down}`);
    $('#hc-o').hidden = !agentModels(C.agent).length;
    setHTML($('#hc-o'), `${localMark(C.model)}<span class="ellipsis">${esc(C.model ? modelLabel(C.agent, C.model) : t('Modèle'))}</span>${down}`);
    if (!C.mode) { const a = C.agent; agentStartMode(a).then((m) => { if (C.agent === a && !C.mode) { C.mode = m; drawComposer(); } }); }
  };
  loadAgents().then(drawComposer);
  const area = $('#hc-text');
  area.value = kept('home').text; growArea(area);
  area.oninput = () => { keep('home', area.value); growArea(area); };
  area.onkeydown = (e) => { if (sendKey(e)) { e.preventDefault(); $('#hc').requestSubmit(); } };
  wireSlash(area, () => C.slug && C.agent && { slug: C.slug, agent: C.agent, stage: 'task' });
  $('#hc').onsubmit = async (e) => {
    e.preventDefault();
    const prompt = area.value.trim(), btn = $('.csend', e.target);
    if (!prompt) { area.focus(); return; }
    if (!C.slug) { location.hash = '#/nouveau'; return; }
    btn.disabled = true;
    try {
      await withTrust((trust) => api('POST', `/api/projects/${enc(C.slug)}/tasks`, { prompt, mode: C.mode || undefined, trust, agent: C.agent, model: C.model }));
      area.value = ''; keep('home', ''); growArea(area);
      try { localStorage.setItem('blinkercode.lastp', C.slug); } catch (_) { /* rien */ }
      toast(t('Tâche confiée à {agent} : tu seras prévenu à la fin', { agent: agentShort(C.agent) }));
      loadTasks();
    } catch (err) { if (!err.quiet) fail(err); }
    btn.disabled = false;
  };

  /* --- à traiter --- */
  // Agents qui attendent : la question complète est lue dans leur terminal
  const asks = new Map();
  const loadAsks = () => {
    const wait = (liveState()?.repos || []).filter((r) => r.claude && r.status === 'waiting');
    const keys = new Set(wait.map((r) => r.key || r.slug));
    for (const k of asks.keys()) if (!keys.has(k)) asks.delete(k);
    for (const r of wait.slice(0, 6)) {
      const k = r.key || r.slug, sig = `${r.question}|${r.since}`;
      if (asks.get(k)?.sig === sig) continue;
      asks.set(k, { sig, menu: asks.get(k)?.menu || null });
      api('GET', chatUrl(r)).then((c) => { if (asks.get(k)?.sig === sig) { asks.set(k, { sig, menu: c.form ? null : c.menu }); draw(); } }).catch(() => {});
    }
  };
  const askCard = (slug, agent, title, sub, body) => `<div class="ask">
      <div class="row nowrap">${duoIcon(slug, agent)}<span class="two"><span>${esc(title)}</span><span class="sub">${esc(sub)}</span></span></div>${body}</div>`;
  const todos = () => {
    const ask = [], out = [];
    for (const d of liveState()?.delegations || []) {
      if (d.status === 'pending') {
        ask.push(askCard(d.slug, d.source, d.name, t('{agent} veut déléguer à {target}', { agent: agentShort(d.source), target: agentShort(d.agent) }),
          `<pre class="ask-q">${esc(d.prompt.length > 600 ? `${d.prompt.slice(0, 600)}…` : d.prompt)}</pre><div class="ask-opts"><button type="button" class="btn primary" data-act="delegation" data-id="${esc(d.id)}">${t('Examiner')}</button></div>`));
      }
    }
    for (const r of liveState()?.repos || []) {
      if (!r.claude || r.status !== 'waiting') continue;
      const m = asks.get(r.key || r.slug)?.menu, link = `<a class="btn ghost" href="${claudeHash(r.slug, r.branch, r.agent)}">${t('Voir la conversation')}</a>`;
      const v = { agent: agentShort(r.agent), time: r.since ? since(r.since) : '' };
      ask.push(askCard(r.slug, r.agent, projIndex.get(r.slug)?.name || r.name, r.since ? t('{agent} attend ta réponse depuis {time}', v) : t('{agent} attend ta réponse', v),
        `${m ? menuCard(m, r) : r.question ? askText(r.question) : ''}<div class="ask-more">${link}</div>`));
    }
    for (const tk of liveState()?.tasks || []) {
      if (tk.status === 'error' && tk.finished && tk.agent && Date.now() / 1000 - tk.finished < 86400) {
        out.push({ slug: tk.slug, err: true, title: tk.name, text: t('Tâche en échec : {prompt}', { prompt: tk.prompt.split('\n')[0].slice(0, 80) }), acts: `<button class="btn" data-act="task" data-id="${esc(tk.id)}">${t('Voir')}</button>` });
      }
    }
    for (const v of versus) {
      if (!v.closed) out.push({ slug: v.slug, title: v.name, text: v.kind === 'fix' ? (v.running ? t('Correction du déploiement en cours') : t('Correction prête : à relire')) : v.running ? t('Comparaison de {n} IA en cours', { n: v.agents.length }) : t('Comparaison prête : choisis une version'), acts: `<a class="btn" href="#/comparer/${v.id}">${t('Voir')}</a>` });
    }
    const s = overview?.stats;
    if (s && s.disk_used / s.disk_total > 0.9) out.push({ err: true, title: t('Disque presque plein'), text: t('{pct} utilisés', { pct: fmtPct((100 * s.disk_used) / s.disk_total) }), acts: `<a class="btn" href="#/serveur">${t('Voir')}</a>` });
    if (s && s.mem_used / s.mem_total > 0.9) out.push({ err: true, title: t('Mémoire presque pleine'), text: t('{pct} utilisés', { pct: fmtPct((100 * s.mem_used) / s.mem_total) }), acts: `<a class="btn" href="#/serveur">${t('Voir')}</a>` });
    for (const p of projects || []) {
      const c = p.claude, a = `data-slug="${esc(p.slug)}"`, h = `#/projets/${enc(p.slug)}`;
      if (c.running && c.phase === 'question') {
        ask.push(askCard(p.slug, 'claude', p.name, t('{agent} attend ta réponse', { agent: 'Claude' }), `<pre class="ask-q">${esc(c.question)}</pre>
          <div class="ask-opts"><button class="btn primary" data-act="answer" ${a} data-q="${esc(c.question)}" data-v="y">${t('Oui')}</button><button class="btn" data-act="answer" ${a} data-q="${esc(c.question)}" data-v="n">${t('Non')}</button></div>`));
      } else if (c.running && c.phase === 'exited') {
        out.push({ slug: p.slug, err: true, title: p.name, text: t('La session Claude s’est arrêtée'), acts: `<a class="btn" href="${h}/claude">${t('Voir')}</a>` });
      }
      const d = deployStatus(p.app);
      if (p.app && d.dot === 'err') {
        out.push({ slug: p.slug, err: true, title: p.name, text: t('{status} sur {tool}', { status: d.short, tool: DEPLOY.name }), acts: `<button class="btn" data-act="deploy" data-uuid="${esc(p.app_id)}" data-name="${esc(p.name)}">${t('Redéployer')}</button>` });
      }
    }
    // Fichiers non validés : les projets touchés le plus récemment d'abord
    for (const p of [...(projects || [])].filter((x) => x.git?.changes).sort((a, b) => b.last_activity - a.last_activity)) {
      out.push({ slug: p.slug, title: p.name, text: tp(p.git.changes, '{n} fichier modifié, pas encore validé', '{n} fichiers modifiés, pas encore validés'), acts: `<a class="btn" href="#/projets/${enc(p.slug)}/git">${t('Relire')}</a>` });
    }
    return { ask, out };
  };
  let versus = [];
  const loadVersus = () => api('GET', '/api/versus').then((l) => { versus = l; draw(); }).catch(() => {});
  loadVersus(); every(15000, loadVersus);
  let allTodo = false;
  const draw = () => {
    if (!$('#home-blocks') || !projects) return;
    drawComposer();
    const { ask, out } = todos(), shown = allTodo ? out : out.slice(0, 5);
    if ($('#todo')) setHTML($('#todo'), ask.join('') + shown.map((x) => `<div class="list-row">${x.slug ? projectIcon(projIndex.get(x.slug) || { slug: x.slug, icon: 0 }) : `<span class="picon">${ic('server', 20, 2)}</span>`}
        <div class="two"><span class="ellipsis">${esc(x.title)}</span><span class="sub ${x.err ? 'c-err' : ''}">${esc(x.text)}</span></div>${x.acts}</div>`).join('')
      + (out.length > shown.length ? `<button type="button" class="btn sm ghost more" data-act="todo-all">${tp(out.length - shown.length, 'Voir {n} autre', 'Voir les {n} autres')}</button>` : '')
      || `<div class="empty-ok">${ic('check', 18, 2)}${t('Rien à traiter : tout est à jour.')}</div>`);
    const ag = liveAgents();
    if ($('#home-agents')) setHTML($('#home-agents'), ag.length ? `<div class="ag-tiles">${agentRows(ag)}</div>` : `<div class="empty">${t('Aucun agent ouvert.')}</div>`);
    const recent = [...projects].sort((a, b) => b.last_activity - a.last_activity).slice(0, 4);
    if ($('#rec')) setHTML($('#rec'), recent.length ? recent.map((p) => `<a class="rec-tile plain" href="#/projets/${enc(p.slug)}" title="${esc(p.name)}">
        ${projectIcon(p)}<span class="two" style="min-width:0"><span class="ellipsis">${esc(p.name)}</span><span class="sub ellipsis">${ago(p.last_activity)}</span></span></a>`).join('')
      : `<div class="empty small">${t('Aucun projet.')} <a href="#/nouveau">${t('Crée le premier')}</a>.</div>`);
  };
  const loadProjects = async () => { try { projects = await api('GET', '/api/projects'); indexProjects(projects); draw(); } catch (e) { fail(e); } };
  /* --- tâches de fond (tous projets) --- */
  let tasks = [], allTasks = false;
  const drawTasks = () => {
    if (!$('#tasks')) return;
    $('#tasks-clear').hidden = !tasks.some((x) => x.status !== 'running');
    const shown = allTasks ? tasks : tasks.slice(0, 5);
    setHTML($('#tasks'), taskRows(shown, { project: true, actions: true })
      + (tasks.length > shown.length ? `<button type="button" class="btn sm ghost more" data-act="tasks-all">${tp(tasks.length - shown.length, 'Voir {n} autre', 'Voir les {n} autres')}</button>` : '')
      || `<div class="empty small">${t('Aucune tâche pour l’instant. Décris-en une en haut de la page.')}</div>`);
  };
  const loadTasks = async () => { try { tasks = await api('GET', '/api/tasks?limit=40'); tasks.sort((a, b) => (b.status === 'running') - (a.status === 'running') || b.started - a.started); drawTasks(); } catch (_) { /* rien */ } };
  const onTasksChanged = () => loadTasks();
  document.addEventListener('tasks-changed', onTasksChanged);
  onLeave(() => document.removeEventListener('tasks-changed', onTasksChanged));
  loadTasks();
  const reload = () => { refreshOverview(); loadProjects(); };
  bind(main, {
    ...sessionActs(reload),
    'menu-answer': async (el) => { if (await answerMenu(el)) { asks.clear(); setTimeout(reload, 800); } },
    'home-edit': homeDialog,
    'home-agent': () => newAgent(),
    'hc-snips': () => snippets(area),
    'hc-project': (el) => pickProject(el, projects || [], C.slug, (slug) => { C.slug = slug; C.agent = null; drawComposer(); area.focus(); }, true),
    'hc-agent': async (el) => { await loadAgents(); menu(el, [...availableAgents().map((a) => ({ label: AGENT_LABELS[a], lead: agentLogo(a, 18), run: () => { C.agent = a; C.mode = null; C.model = modelPref(a); drawComposer(); area.focus(); } })),
      C.slug && C.slug !== FREE && availableAgents().length > 1 && { label: t('Comparer plusieurs IA'), icon: 'columns', run: () => versusDialog(C.slug, area.value.trim(), () => { area.value = ''; }) }]); },
    'hc-model': (el) => pickModel(el, C.agent, C.model, (m) => { C.model = m; setModelPref(C.agent, m); drawComposer(); area.focus(); }),
    'hc-mode': (el) => menu(el, agentModes(C.agent).map((m) => ({ label: m.label, icon: modeIcon(m.id), checked: m.id === C.mode, run: () => { C.mode = m.id; setModePref(C.agent, m.id); drawComposer(); area.focus(); } }))),
    deploy: (el) => deployApp(el.dataset.uuid, el.dataset.name),
    task: (el) => openTask(el.dataset.id),
    delegation: (el) => delegationDialog(el.dataset.id),
    'todo-all': () => { allTodo = true; draw(); },
    'tasks-all': () => { allTasks = true; drawTasks(); },
    'task-retry': async (el) => {
      el.disabled = true;
      try { await withTrust((trust) => api('POST', `/api/tasks/${enc(el.dataset.id)}/retry`, { trust })); toast(t('Tâche relancée')); loadTasks(); } catch (e) { if (!e.quiet) fail(e); el.disabled = false; }
    },
    'tasks-clear': async () => {
      if (!await confirmBox(t('Effacer les tâches terminées ?'), t('Les tâches terminées et en échec disparaissent avec leur journal. Les tâches en cours restent.'), t('Effacer'))) return;
      try { const r = await api('DELETE', '/api/tasks?done=1'); toast(tp(r.deleted, '{n} tâche effacée', '{n} tâches effacées')); loadTasks(); } catch (e) { fail(e); }
    },
  });
  const onOv = () => draw();
  document.addEventListener('overview', onOv);
  onLeave(() => document.removeEventListener('overview', onOv));
  // Direct : on redessine quand une session ou une tâche change, et on recharge les projets
  // (leurs pastilles dépendent de l’état des sessions).
  let liveKey = '';
  onLeave(onLive((st) => {
    loadAsks();
    const k = JSON.stringify([st.sessions.map((x) => [x.slug, x.phase, x.question]), (st.repos || []).map((x) => [x.key, x.claude, x.status, x.question, x.rc]), st.tasks.map((x) => [x.id, x.status]), (st.delegations || []).map((x) => [x.id, x.status])]);
    if (k !== liveKey) { const first = !liveKey; liveKey = k; draw(); if (!first) { loadProjects(); loadTasks(); } }
  }));
  loadAsks();
  loadProjIndex().then(drawTasks);
  draw();
  refreshOverview();
  await loadProjects();
  every(30000, loadProjects);
  if (matchMedia('(pointer: fine)').matches) area.focus({ preventScroll: true });
}
