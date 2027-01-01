// Accueil : écrire à une IA, puis les blocs du web, choisis et rangés par la personne (custom.js).
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { liveState, onLive } from '../live.js';
import { $, ago, api, DEPLOY, enc, every, fail, ic, isStale, onLeave, routeGen, setHTML, since } from './core.js';
import { modeIcon, modeLabel } from './status.js';
import { AGENT_LABELS } from './names.js';
import {
  agentStartMode, agentLogo, agentModels, agentModes, agentPref, agentShort, availableAgents, deployStatus, loadAgents, modelLabel, modelPref, pickModel, setAgentPref, setModelPref, setModePref, localMark } from './agents.js';
import { brQ, claudeHash, FREE, openTask, projectIcon, taskRows } from './common.js';
import { answerMenu, growArea, menuCard, sendKey } from './home.js';
import { homeDialog } from './custom.js';
import { delegationDialog, deployApp } from './launch.js';
import { menu, pickProject } from './menus.js';
import { wireSlash } from './slash.js';
import { loadPersonal, personal, pinRows, snippets } from './personal.js';
import { bind, route } from './router.js';
import { chatKey, queueMessage, sendFile, takeBack } from './desk-queue.js';
import { keep, kept } from './drafts.js';
import { digestBlock, drawHomeDigest } from './digest.js';
import { versusDialog } from './versus.js';
import { agentRows, duoIcon, liveAgents, loadProjIndex, projIndex } from './shell.js';

/* Demande en cours d'écriture : gardée quand on change de page */
const C = { slug: null, agent: null, mode: null, model: '', restart: false, text: '', files: [] };
const DRAFT = document.getElementById('quick') ? 'rapide' : 'accueil'; // chaque fenêtre garde le sien
C.text = kept(DRAFT).text;
try { C.slug = localStorage.getItem('blinkercode.lastp'); } catch (_) { /* rien */ }
/** Nouvelle conversation, depuis n'importe où ; `o` : projet, IA, et s'il faut fermer celle qui est ouverte. */
export function startNew(o = {}) {
  if (o.slug) Object.assign(C, { slug: o.slug, agent: o.agent || null, mode: null, model: o.agent ? modelPref(o.agent) : '', restart: !!o.restart });
  if (/^#?\/?$/.test(location.hash)) { drawComposer(); $('#new-text')?.focus(); } else location.hash = '#/';
}
const projects = () => [...projIndex.values()].filter((p) => p.slug !== FREE);
const project = () => (C.slug === FREE ? { slug: FREE, name: t('Sans projet') } : projIndex.get(C.slug));
const opened = () => liveAgents().find((a) => a.slug === C.slug && a.agent === C.agent && !a.branch);

// Une image jointe se voit avant de partir
const views = new WeakMap();
const seen = (f) => { if (/^image\/(png|jpeg|webp|gif)$/.test(f.type) && !views.has(f)) views.set(f, URL.createObjectURL(f)); return views.get(f); };
export function drawComposer() {
  if (!$('#new')) return;
  if (!project()) C.slug = projects().sort((a, b) => b.last_activity - a.last_activity)[0]?.slug || FREE;
  const list = availableAgents(), down = ic('chevronDown', 16, 2), p = project();
  if (!C.agent || (list.length && !list.includes(C.agent))) { const pref = agentPref(C.slug); C.agent = list.includes(pref) ? pref : list[0] || 'claude'; C.mode = null; C.model = modelPref(C.agent); }
  const name = agentShort(C.agent), open = opened();
  if (!open) C.restart = false;
  setHTML($('#new-p'), `${projectIcon(p)}<span class="ellipsis">${esc(p.name)}</span>${down}`);
  setHTML($('#new-a'), `${agentLogo(C.agent, 18)}${name}${down}`);
  // Conversation déjà ouverte : elle garde son mode et son modèle
  const fresh = !open || C.restart;
  $('#new-m').hidden = !fresh;
  $('#new-o').hidden = !fresh || !agentModels(C.agent).length;
  setHTML($('#new-m'), `${C.mode ? ic(modeIcon(C.mode), 18, 2) : ''}<span class="ellipsis">${esc(C.mode ? modeLabel(C.mode, C.agent) : '…')}</span>${down}`);
  setHTML($('#new-o'), `${localMark(C.model)}<span class="ellipsis">${esc(C.model ? modelLabel(C.agent, C.model) : t('Modèle'))}</span>${down}`);
  if (!C.mode) { const a = C.agent; agentStartMode(a).then((m) => { if (C.agent === a && !C.mode) { C.mode = m; drawComposer(); } }); }
  setHTML($('#new-open'), open ? `<label class="check"><span><b>${t('Repartir d’une nouvelle conversation')}</b><small>${C.restart ? t('Celle qui est ouverte sera fermée. Tu la retrouveras dans la liste.') : t('{agent} est déjà ouvert dans {name} : ton message ira dans cette conversation.', { agent: name, name: esc(p.name) })}</small></span><input type="checkbox" role="switch" class="switch" data-act="new-restart" ${C.restart ? 'checked' : ''}></label>` : '');
  setHTML($('#new-files'), C.files.map((f, i) => `<span class="fchip ${seen(f) ? 'pic' : ''}">${seen(f) ? `<img src="${seen(f)}" alt="${esc(f.name)}" title="${esc(f.name)}">` : `${ic('file', 18, 2)}<span class="ellipsis" title="${esc(f.name)}">${esc(f.name)}</span>`}<button type="button" data-act="new-file-del" data-i="${i}" aria-label="${t('Retirer {name}', { name: esc(f.name) })}">${ic('x', 14, 2.4)}</button></span>`).join(''));
}
function addFiles(list) {
  C.files.push(...[...list].slice(0, 10 - C.files.length));
  drawComposer();
}

async function launch(form, done) {
  const text = C.text.trim(), b = $('.csend', form), box = $('#new-text');
  if (!text && !C.files.length) { box.focus(); return; }
  if (!availableAgents().length) { fail(new Error(t('Aucune IA n’est installée sur le serveur.'))); return; }
  const { slug, agent, mode, model, restart } = C, base = `/api/projects/${enc(slug)}/claude/repo`, q = brQ(null, agent);
  b.disabled = true; box.disabled = true;
  setHTML(b, '<span class="spin sm"></span>');
  try {
    const files = [];
    for (const f of C.files) files.push(await sendFile(slug, f));
    const st = await api('GET', `${base}${q}`);
    if (st.alive && restart) await api('POST', `${base}/kill${q}`);
    if (!st.alive || restart) await api('POST', `${base}/open${q}`, { mode: mode || undefined, continue: false, model });
    setAgentPref(slug, agent);
    try { localStorage.setItem('blinkercode.lastp', slug); } catch (_) { /* rien */ }
    Object.assign(C, { text: '', files: [], restart: false }); keep(DRAFT, '');
    queueMessage(slug, null, agent, text, files);
    done(chatKey(slug, null, agent), slug, agent);
  } catch (e) { fail(e); }
  if (!$('#new') || !b.isConnected) return;
  b.disabled = false; box.disabled = false;
  setHTML(b, ic('arrowUp', 20, 2.2));
}

/** `more` : boutons en plus, à côté de « Ajouter ». */
export const composerHtml = (more = '') => `<form class="composer" id="new">
      <div class="chat-files" id="new-files"></div>
      <label class="sr" for="new-text">${t('Ta demande')}</label>
      <textarea id="new-text" rows="2" placeholder="${t('Pose une question ou décris ce que tu veux faire')}">${esc(C.text)}</textarea>
      <div class="composer-bar"><button type="button" class="btn icon cadd" data-act="new-add" aria-haspopup="menu" aria-label="${t('Ajouter')}" title="${t('Ajouter')}">${ic('plus', 20, 2)}</button><input type="file" id="new-input" multiple hidden>${more}
        <button type="button" class="cchip" data-act="new-project" aria-haspopup="menu" id="new-p"></button><button type="button" class="cchip" data-act="new-agent" aria-haspopup="menu" id="new-a"></button>
        <button type="button" class="cchip quiet" data-act="new-mode" aria-haspopup="menu" id="new-m"></button><button type="button" class="cchip quiet" data-act="new-model" aria-haspopup="menu" id="new-o" title="${t('Modèle')}"></button>
        <span class="grow"></span><button class="btn icon csend" aria-label="${t('Envoyer')}" title="${t('Envoyer')}">${ic('arrowUp', 20, 2.2)}</button></div>
      <div id="new-open"></div></form>`;
/** `done(clé, projet, IA)` : la conversation est ouverte et le message part. */
export function wireComposer(done) {
  const ta = $('#new-text'), form = $('#new');
  drawComposer();
  growArea(ta);
  ta.oninput = () => { C.text = ta.value; keep(DRAFT, C.text); growArea(ta); };
  ta.onkeydown = (e) => { if (sendKey(e)) { e.preventDefault(); form.requestSubmit(); } };
  wireSlash(ta, () => C.slug && C.agent && { slug: C.slug, agent: C.agent, stage: 'new' });
  ta.onpaste = (e) => { const fs = [...(e.clipboardData?.files || [])]; if (fs.length) { e.preventDefault(); addFiles(fs); } };
  form.ondragover = (e) => { if (e.dataTransfer?.types?.includes('Files')) { e.preventDefault(); form.classList.add('drop'); } };
  form.ondragleave = (e) => { if (!form.contains(e.relatedTarget)) form.classList.remove('drop'); };
  form.ondrop = (e) => { form.classList.remove('drop'); if (e.dataTransfer?.files?.length) { e.preventDefault(); addFiles(e.dataTransfer.files); } };
  $('#new-input').onchange = (e) => { addFiles(e.target.files); e.target.value = ''; };
  form.onsubmit = (e) => { e.preventDefault(); e.stopPropagation(); launch(form, done); };
  return { ta, form, addFiles };
}
/** `small` : petite fenêtre, sans ce qui ouvre une autre page. */
export const composerActs = (ta, small = false) => ({
    'new-add': (el) => menu(el, [{ label: t('Joindre des fichiers'), icon: 'upload', run: () => $('#new-input').click() }, { label: t('Messages enregistrés'), icon: 'archive', run: () => snippets(ta) },
      !small && C.slug !== FREE && projIndex.get(C.slug)?.git && availableAgents().length > 1 && { label: t('Comparer plusieurs IA'), icon: 'columns', run: () => versusDialog(C.slug, ta.value, () => { C.text = ''; keep(DRAFT, ''); }) }]),
    'new-file-del': (el) => { C.files.splice(+el.dataset.i, 1); drawComposer(); },
    'new-restart': (el) => { C.restart = el.checked; drawComposer(); $('[data-act=new-restart]')?.focus(); },
    'new-project': (el) => pickProject(el, projects(), C.slug, (slug) => { C.slug = slug; C.agent = null; drawComposer(); ta.focus(); }, true),
    'new-agent': (el) => menu(el, availableAgents().map((a) => ({ label: AGENT_LABELS[a], lead: agentLogo(a, 18), checked: a === C.agent, run: () => { C.agent = a; C.mode = null; C.model = modelPref(a); drawComposer(); ta.focus(); } }))),
    'new-mode': (el) => menu(el, agentModes(C.agent).map((m) => ({ label: m.label, icon: modeIcon(m.id), checked: m.id === C.mode, run: () => { C.mode = m.id; setModePref(C.agent, m.id); drawComposer(); ta.focus(); } }))),
    'new-model': (el) => pickModel(el, C.agent, C.model, (m) => { C.model = m; setModelPref(C.agent, m); drawComposer(); ta.focus(); }),
});
/** Vise la conversation ouverte d'un projet. */
export function pick(slug, agent) { Object.assign(C, { slug, agent, mode: null, model: modelPref(agent), restart: false }); drawComposer(); }
/** Reprend dans la zone de saisie un message que le serveur a refusé. */
export function recall(key) {
  const ta = $('#new-text'), d = ta ? takeBack(key) : { text: '' };
  if (!d.text) return false;
  C.text = ta.value = [d.text, C.text].filter(Boolean).join('\n\n');
  keep(DRAFT, C.text); growArea(ta);
  return true;
}

/* --- demandes qui attendent --- */
const askCard = (slug, agent, title, sub, body) => `<div class="ask"><div class="row nowrap">${duoIcon(slug, agent)}<span class="two"><span class="ellipsis">${esc(title)}</span><span class="sub">${esc(sub)}</span></span></div>${body}</div>`;

const head = (id, title, more = '') => `<div class="card-head"><h2 id="${id}">${title}</h2>${more}</div>`;
const BLOCKS = {
  agents: () => `<section class="card home-agents" aria-labelledby="hag-t">${head('hag-t', t('Agents en cours'), `<a class="btn sm ghost" href="#/agents">${t('Tout voir')}</a>`)}<div id="home-agents"></div></section>`,
  digest: digestBlock,
  todo: () => `<section class="card" aria-labelledby="todo-t">${head('todo-t', t('À traiter'))}<div id="todo"></div></section>`,
  tasks: () => `<section class="card" aria-labelledby="tasks-t">${head('tasks-t', t('Tâches de fond'))}<div id="tasks"></div></section>`,
  pins: () => `<section class="card" aria-labelledby="pins-t">${head('pins-t', t('Conversations épinglées'))}<div id="home-pins"></div></section>`,
  recent: () => `<section class="card" aria-labelledby="rec-t">${head('rec-t', t('Projets récents'), `<a class="btn sm ghost" href="#/projets">${t('Tout voir')}</a>`)}<div id="rec" class="rec-row"></div></section>`,
};
const put = (sel, html) => { const el = $(sel); if (el) setHTML(el, html); };

export async function viewHome(main) {
  const g = routeGen;
  await Promise.all([loadAgents(), loadProjIndex(), loadPersonal().catch(() => { /* ordre par défaut */ })]);
  if (isStale(g)) return;
  const mine = JSON.stringify(personal().home);
  const blocks = (personal().home.length ? personal().home : Object.keys(BLOCKS).map((id) => ({ id, on: id !== 'pins', wide: id === 'agents' || id === 'recent' }))).filter((b) => b.on && BLOCKS[b.id]);
  main.innerHTML = `<div class="home">
    <header class="home-top"><div class="row nowrap"><h1 class="grow">${t('Sur quoi on travaille ?')}</h1><button type="button" class="btn icon" data-act="home-edit" aria-label="${t('Personnaliser l’accueil')}" title="${t('Personnaliser l’accueil')}">${ic('sliders', 20, 2)}</button></div>
    ${composerHtml()}</header>
    <div class="home-cols" id="home-blocks">${blocks.map((b) => `<div class="hcell ${b.wide ? 'wide' : ''}">${BLOCKS[b.id]()}</div>`).join('')}</div></div>`;
  if ($('#home-digest')) drawHomeDigest();
  const { ta, form } = wireComposer((_key, slug, agent) => { location.hash = claudeHash(slug, null, agent); }), menus = new Map();

  let versus = [], allTodo = false;
  const row = (x) => `<div class="list-row">${projectIcon(projIndex.get(x.slug) || { slug: x.slug, icon: 0 })}<div class="two"><span class="ellipsis">${esc(x.title)}</span><span class="sub ${x.err ? 'c-err' : ''}">${esc(x.text)}</span></div>${x.act}</div>`;
  /** Ce qui attend une réponse, puis ce qui demande un geste. */
  const todos = () => {
    const st = liveState(), asks = [], out = [];
    for (const d of st?.delegations || []) if (d.status === 'pending') asks.push(askCard(d.slug, d.source, d.name, t('{agent} veut déléguer à {target}', { agent: agentShort(d.source), target: agentShort(d.agent) }), `<pre class="ask-q">${esc(d.prompt.length > 600 ? `${d.prompt.slice(0, 600)}…` : d.prompt)}</pre><div class="ask-opts"><button type="button" class="btn primary" data-act="delegation" data-id="${esc(d.id)}">${t('Examiner')}</button></div>`));
    for (const a of liveAgents().filter((x) => x.rank === 0)) {
      const c = menus.get(a.href)?.chat, link = `<a class="btn ${c?.form ? 'primary' : 'ghost'}" href="${a.href}">${c?.form ? t('Répondre aux questions') : t('Voir la conversation')}</a>`, v = { agent: agentShort(a.agent), time: a.since ? since(a.since) : '' };
      asks.push(askCard(a.slug, a.agent, a.name, a.since ? t('{agent} attend ta réponse depuis {time}', v) : t('{agent} attend ta réponse', v), `${c?.menu && !c.form ? menuCard(c.menu, a) : a.question ? `<pre class="ask-q">${esc(a.question)}</pre>` : ''}<div class="ask-more">${link}</div>`));
    }
    for (const x of st?.tasks || []) if (x.status === 'error' && x.finished && x.agent && Date.now() / 1000 - x.finished < 86400) out.push({ slug: x.slug, err: true, title: x.name, text: t('Tâche en échec : {prompt}', { prompt: x.prompt.split('\n')[0].slice(0, 80) }), act: `<button type="button" class="btn" data-act="task" data-id="${esc(x.id)}">${t('Voir')}</button>` });
    for (const v of versus) if (!v.closed) out.push({ slug: v.slug, title: v.name, text: v.kind === 'fix' ? (v.running ? t('Correction du déploiement en cours') : t('Correction prête : à relire')) : v.running ? t('Comparaison de {n} IA en cours', { n: v.agents.length }) : t('Comparaison prête : choisis une version'), act: `<a class="btn" href="#/comparer/${esc(v.id)}">${t('Voir')}</a>` });
    for (const p of projects()) if (p.app && deployStatus(p.app).dot === 'err') out.push({ slug: p.slug, err: true, title: p.name, text: DEPLOY.name ? t('{status} sur {tool}', { status: deployStatus(p.app).short, tool: DEPLOY.name }) : deployStatus(p.app).short, act: `<button type="button" class="btn" data-act="deploy" data-uuid="${esc(p.app_id)}" data-name="${esc(p.name)}">${t('Redéployer')}</button>` });
    // Fichiers non validés : les projets touchés le plus récemment d'abord
    for (const p of recent().filter((x) => x.git?.changes)) out.push({ slug: p.slug, title: p.name, text: tp(p.git.changes, '{n} fichier modifié, pas encore validé', '{n} fichiers modifiés, pas encore validés'), act: `<a class="btn" href="#/projets/${enc(p.slug)}/git">${t('Relire')}</a>` });
    return { asks, out };
  };
  const recent = () => projects().sort((a, b) => b.last_activity - a.last_activity);
  const draw = () => {
    if (isStale(g)) return;
    const { asks, out } = todos(), shown = allTodo ? out : out.slice(0, 5), live = liveAgents();
    put('#todo', asks.join('') + shown.map(row).join('') + (out.length > shown.length ? `<button type="button" class="btn sm ghost more" data-act="todo-all">${tp(out.length - shown.length, 'Voir {n} autre', 'Voir les {n} autres')}</button>` : '')
      || `<div class="empty-ok">${ic('check', 18, 2)}${t('Rien à traiter : tout est à jour.')}</div>`);
    put('#home-agents', live.length ? `<div class="ag-tiles">${agentRows(live)}</div>` : `<div class="empty">${t('Aucun agent ouvert.')}</div>`);
    const tasks = (liveState()?.tasks || []).filter((x) => x.status === 'running' || Date.now() / 1000 - (x.finished || 0) < 86400).slice(0, 5);
    put('#tasks', taskRows(tasks, { project: true }) || `<div class="empty small">${t('Aucune tâche depuis hier.')}</div>`);
    put('#home-pins', pinRows() || `<div class="empty small">${t('Aucune. Épingle une conversation avec la punaise, en haut à droite.')}</div>`);
    put('#rec', recent().slice(0, 4).map((p) => `<a class="rec-tile plain" href="#/projets/${enc(p.slug)}" title="${esc(p.name)}">${projectIcon(p)}<span class="two" style="min-width:0"><span class="ellipsis">${esc(p.name)}</span><span class="sub ellipsis">${ago(p.last_activity)}</span></span></a>`).join('')
      || `<div class="empty small">${t('Aucun projet.')} <a href="#/nouveau">${t('Crée le premier')}</a>.</div>`);
  };
  // La question complète et ses choix sont lus dans la conversation
  const load = () => {
    const wait = liveAgents().filter((a) => a.rank === 0), keys = new Set(wait.map((a) => a.href));
    for (const k of menus.keys()) if (!keys.has(k)) menus.delete(k);
    for (const a of wait.slice(0, 6)) {
      const sig = `${a.question}|${a.text}`;
      if (menus.get(a.href)?.sig === sig) continue;
      menus.set(a.href, { sig, chat: menus.get(a.href)?.chat });
      api('GET', `/api/projects/${enc(a.slug)}/chat${brQ(a.branch, a.agent)}`).then((chat) => { if (menus.get(a.href)?.sig === sig) { menus.set(a.href, { sig, chat }); draw(); } }).catch(() => {});
    }
  };
  bind(main, {
    'home-edit': homeDialog,
    'todo-all': () => { allTodo = true; draw(); },
    deploy: (el) => deployApp(el.dataset.uuid, el.dataset.name),
    'menu-answer': async (el) => { if (await answerMenu(el)) { menus.clear(); setTimeout(() => { load(); draw(); }, 800); } },
    delegation: (el) => delegationDialog(el.dataset.id),
    task: (el) => openTask(el.dataset.id),
    ...composerActs(ta),
  });
  onLeave(onLive(() => { load(); drawComposer(); draw(); }));
  const again = () => { drawComposer(); draw(); }, onPersonal = () => { if (JSON.stringify(personal().home) !== mine) route(); else draw(); };
  document.addEventListener('desk-projects', again); document.addEventListener('personal', onPersonal);
  onLeave(() => { document.removeEventListener('desk-projects', again); document.removeEventListener('personal', onPersonal); });
  const loadVersus = () => api('GET', '/api/versus').then((l) => { versus = l; draw(); }).catch(() => {});
  loadVersus(); every(15000, loadVersus);
  draw();
  ta.focus({ preventScroll: true });
}
