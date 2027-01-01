// Lancement d’un agent.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, confirmBox, enc, fail, ic, toast } from './core.js';
import { norm } from './palette.js';
import { modeIcon } from './status.js';
import { AGENT_LABELS } from './names.js';
import {
  agentDef, agentId, agentLogo, agentModes, agentPref, agentReposOf, agentSessionOf, agentShort, availableAgents, fillModel, loadAgents,
  MODEL_FIELDS, modelPref, modePref, permTitle, rcOn, rcOpened, rcWhere, readModel, setAgentPref, setModelPref, setModePref,
} from './agents.js';
import { brQ, claudeHash, FREE, projectIcon } from './common.js';
import { closeOutside } from './dialogs.js';

/* ------------------------------------------------------- lancement de Claude */
let defaultModeCache = null;
export async function defaultMode() {
  if (!defaultModeCache) { try { defaultModeCache = (await api('GET', '/api/settings')).default_mode; } catch (_) { /* défaut */ } }
  return defaultModeCache || 'acceptEdits';
}
// opts.open : ouverture dans le terminal du projet (tmux), avec le choix de l'agent (opts.agent : choix initial)
// et la case Remote Control (agents qui l'ont : Claude, Antigravity). Sans : session Claude en arrière-plan (`claude remote-control`),
// avec l'option des copies de travail. opts.pick : liste des projets, à choisir dans la fenêtre (opts.slug : choix initial).
export function startDialog(name, mode, canWorktree = false, opts = {}) {
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.className = `startdlg sd ${opts.pick ? 'sd-pick' : ''}`;
    const choices = opts.open && !opts.lock ? availableAgents() : [];
    let agent = opts.open ? agentId(opts.agent) : 'claude', slug = opts.slug;
    if (choices.length && !choices.includes(agent)) agent = choices[0];
    const projects = opts.pick ? [{ slug: FREE, name: t('Sans projet') }, ...opts.pick] : [];
    const modeFor = (a) => (opts.open && modePref(a)) || (a === 'claude' ? mode : (agentDef(a)?.default_mode || 'auto'));
    const title = () => (slug === FREE ? t('Lancer {agent} sans projet', { agent: agentShort(agent) })
      : t('Lancer {agent} sur {name}', { agent: agentShort(agent), name: esc(opts.pick ? projects.find((p) => p.slug === slug)?.name : name) }));
    const modesHtml = (a) => `<legend>${permTitle(a)}</legend>
        ${agentModes(a).map((m) => `<label class="mode" title="${esc(m.hint)}"><input type="radio" name="mode" value="${esc(m.id)}" ${m.id === modeFor(a) ? 'checked' : ''}>${ic(modeIcon(m.id), 20, 2)}<span><b>${esc(m.label)}</b><small>${esc(m.hint)}</small></span></label>`).join('')}`;
    // Options en tuiles à cocher (pas d'interrupteurs), permissions en grille compacte : tout tient sans défiler
    const tile = (n, icon, ttl, sub, on, attrs = '') => `<label class="otile" ${attrs}><input type="checkbox" name="${n}" ${on ? 'checked' : ''}>
        <span class="otile-ic">${ic(icon, 20, 2)}</span><span class="otile-t"><b>${ttl}</b><small>${sub}</small></span><span class="otile-ck" aria-hidden="true">${ic('check', 14, 3)}</span></label>`;
    d.innerHTML = `<form method="dialog">
      <div class="sd-h"><h2 id="sd-title" class="grow">${title()}</h2><button type="button" class="btn icon" data-close aria-label="${t('Fermer')}" title="${t('Fermer')}">${ic('x', 20, 2)}</button></div>
      <div class="sd-cols">
      ${opts.pick ? `<div class="sd-proj"><label class="searchbox">${ic('search', 18, 2)}<span class="sr">${t('Rechercher un projet')}</span><input type="search" placeholder="${t('Rechercher un projet')}…" autocomplete="off" spellcheck="false"></label>
        <div class="sd-list" role="radiogroup" aria-label="${t('Projet')}">${projects.map((p) => `<button type="button" class="sd-p" role="radio" data-slug="${esc(p.slug)}" data-v="${esc(norm(`${p.name} ${p.slug}`))}">${projectIcon(p)}<span class="two"><span class="ellipsis">${esc(p.name)}</span><span class="sub ellipsis" data-sub="${esc(p.slug)}"></span></span></button>`).join('')}<p class="hint" hidden>${t('Aucun projet ne correspond.')}</p></div>
        <button type="button" class="btn" data-new>${ic('plus', 18, 2)}${t('Nouveau projet')}</button></div>` : ''}
      <div class="sd-main">
      ${choices.length > 1 ? `<div class="sd-agents" role="group" aria-label="${t('Agent')}">${choices.map((a) => `<button type="button" class="sd-a" data-agent="${a}" aria-pressed="${a === agent}">${agentLogo(a, 24)}<span>${AGENT_LABELS[a]}</span></button>`).join('')}</div>` : ''}
      <div class="notice" id="sd-open" hidden></div>
      <div class="sd-opts">
      <div class="otiles">
        ${tile('cont', 'undo', t('Reprendre la dernière session'), t('Sinon, une nouvelle conversation'), opts.cont !== false)}
        ${opts.open ? tile('rc', 'phone', 'Remote Control', rcWhere(agent), !!opts.rc, `id="sd-rc" ${rcOn(agent) ? '' : 'hidden'}`) : ''}
      </div>
      <fieldset class="modes grid">${modesHtml(agent)}</fieldset>
      ${opts.open ? `<div class="fgrid">${MODEL_FIELDS()}</div>` : ''}
      ${canWorktree && !opts.open ? `<label class="row small" style="gap:8px;flex-wrap:nowrap;align-items:flex-start"><input type="checkbox" name="wt" style="accent-color:var(--accent);width:16px;height:16px;margin-top:2px"><span>${t('Une copie de travail (worktree Git) par conversation')}<br><span class="muted">${t('Plusieurs conversations ouvertes depuis claude.ai travaillent en parallèle sans se marcher dessus.')}</span></span></label>` : ''}
      </div></div></div>
      <div class="row sd-f"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn primary" value="ok" id="sd-go"></button></div>
    </form>`;
    document.body.append(d);
    closeOutside(d);
    const f = $('form', d);
    if (opts.open) fillModel(f, agent, modelPref(agent));
    // Déjà ouvert dans ce projet : on y va, sans rien relancer
    const opened = () => !!opts.pick && agentSessionOf(slug, agent);
    const draw = () => {
      $('#sd-title', d).innerHTML = title();
      for (const x of $$('.sd-a', d)) x.setAttribute('aria-pressed', String(x.dataset.agent === agent));
      for (const x of $$('.sd-p', d)) x.setAttribute('aria-checked', String(x.dataset.slug === slug));
      const on = opened();
      $('.sd-opts', d).hidden = on;
      $('#sd-open', d).hidden = !on;
      if (on) $('#sd-open', d).textContent = t('{agent} est déjà ouvert ici : tu retrouveras la conversation en cours.', { agent: agentShort(agent) });
      $('#sd-go', d).innerHTML = on ? t('Ouvrir la conversation') : `${ic('play', 15, 2)}${t('Lancer')}`;
    };
    for (const el of $$('[data-sub]', d)) {
      const live = agentReposOf(el.dataset.sub).filter((r) => !r.branch).map((r) => agentShort(r.agent)), p = projects.find((x) => x.slug === el.dataset.sub);
      el.textContent = live.length ? t('Ouvert : {list}', { list: live.join(', ') }) : p.slug === FREE ? t('Une conversation libre') : p.last_activity ? ago(p.last_activity) : '';
    }
    draw();
    d.addEventListener('click', (e) => {
      const a = e.target.closest('.sd-a'), p = e.target.closest('.sd-p');
      if (e.target.closest('[data-close]')) d.close('cancel');
      if (e.target.closest('[data-new]')) { d.close('cancel'); location.hash = '#/nouveau'; }
      if (p) { slug = p.dataset.slug; draw(); }
      if (!a || a.dataset.agent === agent) return;
      agent = a.dataset.agent;
      $('.modes', d).innerHTML = modesHtml(agent);
      const rc = $('#sd-rc', d);
      if (opts.open) fillModel(f, agent, modelPref(agent));
      if (rc) { rc.hidden = !rcOn(agent); $('.otile-t small', rc).textContent = rcWhere(agent); }
      draw();
    });
    const find = $('.sd-proj input', d);
    if (find) {
      find.oninput = () => {
        const q = norm(find.value.trim());
        for (const x of $$('.sd-p', d)) x.hidden = !x.dataset.v.includes(q);
        $('.sd-list > .hint', d).hidden = $$('.sd-p:not([hidden])', d).length > 0;
      };
      // Entrée dans la recherche : choisit le premier projet trouvé
      find.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); $('.sd-p:not([hidden])', d)?.click(); } };
    }
    const list = $('.sd-list', d);
    if (list) list.onkeydown = (e) => {
      const k = { ArrowDown: 1, ArrowUp: -1 }[e.key], l = $$('.sd-p:not([hidden])', d), to = k && l[l.indexOf(document.activeElement) + k];
      if (to) { e.preventDefault(); to.focus(); to.click(); }
    };
    d.addEventListener('close', () => {
      const r = d.returnValue === 'ok' ? { slug, agent, already: opened(), mode: f.mode?.value || modeFor(agent), cont: f.cont.checked, spawn: f.wt?.checked ? 'worktree' : null, rc: rcOn(agent) && !!f.rc?.checked, model: readModel(f) } : null;
      if (r && opts.open && !r.already) { setModelPref(agent, r.model); setModePref(agent, r.mode); }
      d.remove();
      resolve(r);
    });
    d.showModal();
    if (opts.pick) { const on = $('.sd-p[aria-checked="true"]', d); on?.scrollIntoView({ block: 'nearest' }); on?.focus(); } else $('input[name=mode]:checked', d)?.focus();
  });
}
// « Reprendre la dernière conversation » : coché par défaut, mémorisé sur cet appareil
export const contPref = () => { try { return localStorage.getItem('blinkercode.cont') !== '0'; } catch (_) { return true; } };
// Tâche de fond : si le dépôt a sa propre configuration Claude, on demande une fois si on lui fait confiance
export async function withTrust(call) {
  try { return await call(false); } catch (e) {
    if (e.status !== 428) throw e;
    if (!await confirmBox(t('Faire confiance à ce dépôt ?'), e.message, t('Je fais confiance'))) throw Object.assign(new Error(t('Tâche annulée')), { quiet: true });
    return call(true);
  }
}
// Demande de délégation faite par un agent : consigne complète, permissions, dossier, puis accord ou refus
export async function delegationDialog(id) {
  await loadAgents();
  let x;
  try { x = (await api('GET', '/api/delegations')).find((d) => d.id === id); } catch (e) { fail(e); return; }
  if (!x || x.status !== 'pending') { toast(t('Cette demande n’attend plus de réponse')); return; }
  const d = document.createElement('dialog');
  d.className = 'startdlg';
  d.innerHTML = `<form method="dialog">
    <h2>${t('{agent} veut déléguer à {target}', { agent: agentShort(x.source), target: agentShort(x.agent) })}</h2>
    <p class="muted small" style="margin:0">${esc(x.name)}${x.branch ? ` · ${esc(x.branch)}` : ''}</p>
    <pre class="mono small" style="white-space:pre-wrap;max-height:40vh;overflow:auto;margin:0">${esc(x.prompt)}</pre>
    <fieldset class="modes grid"><legend>${permTitle(x.agent)}</legend>${x.modes.map((m) => `<label class="mode" title="${esc(m.hint)}"><input type="radio" name="mode" value="${esc(m.id)}" ${m.id === x.mode ? 'checked' : ''}>${ic(modeIcon(m.id), 20, 2)}<span><b>${esc(m.label)}</b><small>${esc(m.hint)}</small></span></label>`).join('')}</fieldset>
    <label class="check"><span><b>${t('Copie isolée')}</b><small>${t('Nouvelle branche à partir du dernier commit : le dossier du projet n’est pas touché.')}</small></span><input type="checkbox" role="switch" class="switch" name="isolated" ${x.isolated ? 'checked' : ''}></label>
    <div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-close>${t('Plus tard')}</button><button class="btn" value="no">${t('Refuser')}</button><button class="btn primary" value="ok">${t('Lancer')}</button></div></form>`;
  document.body.append(d);
  $('[data-close]', d).onclick = () => d.close('');
  d.addEventListener('close', async () => {
    const f = $('form', d), v = d.returnValue;
    const body = { mode: f.mode.value, isolated: f.isolated.checked };
    d.remove();
    try {
      if (v === 'ok') { await withTrust((trust) => api('POST', `/api/delegations/${enc(id)}/approve`, { ...body, trust })); toast(t('Sous-tâche lancée')); }
      if (v === 'no') { await api('POST', `/api/delegations/${enc(id)}/refuse`, {}); toast(t('Demande refusée')); }
    } catch (e) { fail(e); }
  });
  d.showModal();
}
// Ouvre un agent (Claude par défaut, ou `agent`) dans le terminal tmux d'un projet, après le dialogue de lancement
export async function launchClaude(slug, name, agent = 'claude', lock = false) {
  await loadAgents();
  return openStarted(slug, await startDialog(name || slug, await defaultMode(), false, { open: true, agent, lock, cont: contPref() }));
}
// Depuis n'importe où : un projet (ou aucun), une IA, et c'est ouvert
export async function newAgent() {
  let projects;
  try { [projects] = await Promise.all([api('GET', '/api/projects'), loadAgents()]); } catch (e) { fail(e); return false; }
  projects.sort((a, b) => b.last_activity - a.last_activity);
  const slug = projects[0]?.slug || FREE;
  const r = await startDialog('', await defaultMode(), false, { open: true, agent: agentPref(slug), cont: contPref(), pick: projects, slug });
  return openStarted(r?.slug, r);
}
async function openStarted(slug, r) {
  if (!r) return false;
  if (!r.already) {
    try {
      await api('POST', `/api/projects/${enc(slug)}/claude/repo/open${brQ(null, r.agent)}`, { mode: r.mode, continue: r.cont, rc: r.rc, model: r.model });
    } catch (e) { fail(e); return false; }
    toast(rcOpened(r.agent, r.rc));
  }
  setAgentPref(slug, r.agent);
  location.hash = claudeHash(slug, null, r.agent);
  return true;
}
export async function deployApp(uuid, name) {
  try { await api('POST', '/api/deploy/deploy', { uuid }); toast(t('Déploiement de {name} lancé', { name })); } catch (e) { fail(e); }
}

// Un module ne peut pas modifier la variable d’un autre : il passe par ces fonctions
export const setDefaultModeCache = (v) => { defaultModeCache = v; };
