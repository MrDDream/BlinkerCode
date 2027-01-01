// Agents de code : Claude, Codex, Antigravity.
import { AGENT_IDS, AGENT_LABELS } from './names.js';
import { LANG, t } from '../i18n.js';
import { esc } from '../load.js';
import { liveState } from '../live.js';
import { $, $$, ago, api, confirmBox, DEPLOY, enc, fail, ic, overview, toast } from './core.js';
import { MODES } from './status.js';
import { closePop, placePop, popover } from './menus.js';
import { defaultMode, launchClaude } from './launch.js';
import { claudeHash, repoStatus } from './common.js';

/* ---------------------------------------------------------- agents de code */
// Claude Code, Codex et Antigravity côte à côte : /api/agents dit lesquels sont installés, et leurs modes de permission.
// Claude Code est l'agent de référence (Remote Control, hooks) ; les autres ont leur état lu à l'écran du TUI.
export let agentsInfo = null;
let asking = null; // une seule demande quand plusieurs parties de la page l'attendent
export async function loadAgents(force = false) {
  if (!agentsInfo || force) {
    if (force || !asking) {
      const mine = api('GET', '/api/agents').then((r) => { agentsInfo = r; }, () => { agentsInfo = agentsInfo || { default_agent: 'claude', setting: '', agents: [] }; });
      asking = mine;
      mine.then(() => { if (asking === mine) asking = null; });
    }
    await asking;
  }
  return agentsInfo;
}
// Agents connus, dans l'ordre du serveur (noms affichés avant la réponse de /api/agents)
const AGENT_SHORT = { claude: 'Claude', codex: 'Codex', antigravity: 'Antigravity' };
export const agentId = (a) => (AGENT_IDS.includes(a) ? a : 'claude');
export const agentShort = (a) => AGENT_SHORT[agentId(a)];
// Agent autre que Claude Code : état (travaille, attend une validation) lu à l'écran du TUI
export const isOther = (a) => agentId(a) !== 'claude';
export const permTitle = (a) => ({ codex: t('Permissions de Codex'), antigravity: t('Permissions d’Antigravity') }[agentId(a)] || t('Permissions de Claude'));
// Logo d'un agent ; celui de Codex est noir : inversé en thème sombre (et sur les fonds de terminal, par le CSS)
export const agentLogo = (a, size = 18, cls = '') => `<img class="alogo alogo-${agentId(a)}${agentId(a) === 'codex' ? ' inv-dark' : ''}${cls ? ` ${cls}` : ''}" src="/logos/${agentId(a)}.svg" alt="" width="${size}" height="${size}">`;
// Modèle local : son nom dit qui l'a fait (« qwen3-coder:30b », « unsloth/Devstral-24B-GGUF »…). Le premier nom reconnu l'emporte
const MAKERS = [['qwen', /qwen|qwq|qvq/], ['mistral', /mi[sx]tral|devstral|codestral|magistral|ministral|pixtral/], ['deepseek', /deepseek/], ['gemma', /gemma/], ['openai', /gpt-?oss/],
  ['llama', /llama/], ['phi', /(?:^|[/_-])phi-?\d/], ['glm', /(?:^|[/_-])(?:chat)?glm/], ['kimi', /kimi/], ['granite', /granite/], ['nemotron', /nemotron/], ['cohere', /command-?[ar]|(?:^|[/_-])aya/], ['minimax', /minimax/]];
export const isLocal = (model) => String(model || '').startsWith('local/');
export function modelLogo(model, size = 18) {
  const name = String(model).replace(/^local\//, '').toLowerCase();
  const hit = MAKERS.map(([id, re]) => [id, name.search(re)]).filter((x) => x[1] >= 0).sort((a, b) => a[1] - b[1])[0]?.[0];
  return hit ? `<img class="mlogo${['openai', 'kimi'].includes(hit) ? ' inv-dark' : ''}" src="/logos/model/${hit}.svg" alt="" width="${size}" height="${size}">` : ic('server', size, 2);
}
/** Devant le nom d'un modèle choisi : son logo s'il tourne en local, rien sinon. */
export const localMark = (model, size = 16) => (isLocal(model) ? modelLogo(model, size) : '');
export const agentDef = (a) => (agentsInfo?.agents || []).find((x) => x.id === agentId(a)) || null;
export const agentOn = (a) => !!agentDef(a)?.available;
// Remote Control : Claude (claude.ai, app Claude) et Antigravity (antigravity.google.com) ; pas Codex
const RC_SITES = { claude: ['https://claude.ai/code', 'claude.ai'], antigravity: ['https://antigravity.google.com', 'antigravity.google.com'] };
export const rcOn = (a) => !!(agentDef(a)?.remote_control ?? RC_SITES[agentId(a)]);
export const rcSite = (a) => agentDef(a)?.rc_site || RC_SITES[agentId(a)]?.[1] || '';
export const rcWhere = (a) => (isOther(a) ? t('Aussi depuis {site}, sur le web ou le téléphone', { site: rcSite(a) }) : t('Aussi depuis l’app Claude ou claude.ai'));
export const rcOpened = (a, rc) => (isOther(a) ? (rc ? t('{agent} ouvert avec Remote Control', { agent: agentShort(a) }) : t('{agent} ouvert', { agent: agentShort(a) }))
  : rc ? t('Claude ouvert avec Remote Control') : t('Claude ouvert'));
export const availableAgents = () => (agentsInfo?.agents || []).filter((x) => x.available).map((x) => x.id);
export function agentModes(a) {
  const d = agentDef(a);
  if (d?.modes?.length) return d.modes.map((m) => ({ id: m.id, label: (LANG === 'fr' ? m.label_fr : m.label_en) || m.id, hint: (LANG === 'fr' ? m.hint_fr : m.hint_en) || '' }));
  return agentId(a) === 'claude' ? MODES : [];
}
// Modèles proposés par un agent ; '' = celui de l'agent
export const agentModels = (a) => agentDef(a)?.models || [];
// Un choix s'écrit « modèle@effort » ; sans modèle, c'est celui réglé dans l'agent ; sans effort, celui du modèle
const splitModel = (v) => { const [id, effort = ''] = String(v || '').split('@'); return { id, effort }; };
const joinModel = (id, effort) => (effort ? `${id}@${effort}` : id);
const EFFORT_NAMES = { none: () => t('Aucun effort'), low: () => t('Faible'), medium: () => t('Moyen'), high: () => t('Élevé'), xhigh: () => t('Très élevé'), max: () => t('Maximum'), ultra: () => 'Ultra' };
const effortName = (v) => (EFFORT_NAMES[v] ? EFFORT_NAMES[v]() : v);
const effortsOf = (a, id) => (id ? agentModels(a).find((m) => m.id === id)?.efforts : agentDef(a)?.efforts) || [];
const effortAuto = (a, id) => { const d = agentModels(a).find((m) => m.id === id)?.default_effort; return d ? t('Auto ({level})', { level: effortName(d).toLowerCase() }) : t('Auto'); };
const modelName = (a, id) => (id ? agentModels(a).find((m) => m.id === id)?.label || id : t('Modèle par défaut'));
export const modelLabel = (a, v) => { const { id, effort } = splitModel(v); return modelName(a, id) + (effort ? ` · ${effortName(effort)}` : ''); };
const modelKnown = (a, v) => { const { id, effort } = splitModel(v); return (!id || agentModels(a).some((m) => m.id === id)) && (!effort || effortsOf(a, id).includes(effort)); };
// Modèles rangés par famille quand l'agent en donne une
const modelGroups = (a) => { const g = new Map(); for (const m of agentModels(a)) { const k = m.group || ''; g.set(k, [...(g.get(k) || []), m]); } return [...g]; };
const latestName = (m) => (m.latest ? t('{model}, dernière version', { model: m.label }) : m.label);
// Nom d'une version dans sa famille : « 5.6 » plutôt que « Opus 5.6 »
const versionName = (m) => (m.latest ? t('Dernière') : m.group && m.label.startsWith(m.group) ? m.label.slice(m.group.length).trim() : m.label);
const newest = (l) => (l.find((m) => m.latest) || l[0]).id;
// Listes d'un formulaire : famille, version, puis effort (seulement s'il en propose). Sans familles : le modèle directement
export const MODEL_FIELDS = () => `<label class="field"><span>${t('Modèle')}</span><select name="family"></select></label><label class="field"><span>${t('Version')}</span><select name="model"></select></label><label class="field"><span>${t('Effort')}</span><select name="effort"></select></label>`;
export function fillModel(f, a, cur) {
  const now = splitModel(modelKnown(a, cur) ? cur : ''), m = f.elements.model, ef = f.elements.effort;
  const opt = (v, l, on) => `<option value="${esc(v)}" ${on ? 'selected' : ''}>${esc(l)}</option>`;
  const fam = f.elements.family, groups = new Map(modelGroups(a)), split = groups.size > 0 && !groups.has('');
  const versions = (id) => {
    const l = split ? groups.get(fam.value) || [] : agentModels(a);
    m.innerHTML = (l.length && split ? '' : opt('', t('Modèle par défaut'), !id)) + l.map((x) => opt(x.id, split ? versionName(x) : latestName(x), x.id === id)).join('');
    m.closest('.field').hidden = !l.length;
  };
  fam.innerHTML = opt('', t('Modèle par défaut'), !now.id) + [...groups].map(([g, l]) => opt(g, g, l.some((x) => x.id === now.id))).join('');
  fam.closest('.field').hidden = !split;
  $('span', m.closest('.field')).textContent = split ? t('Version') : t('Modèle');
  versions(now.id);
  const efforts = (keep) => { const l = effortsOf(a, m.value); ef.innerHTML = opt('', effortAuto(a, m.value), !keep) + l.map((x) => opt(x, effortName(x), x === keep)).join(''); ef.closest('.field').hidden = !l.length; };
  efforts(now.effort);
  m.onchange = () => efforts(ef.value);
  fam.onchange = () => { const l = groups.get(fam.value); versions(l ? newest(l) : ''); efforts(ef.value); };
}
export const readModel = (f) => (f.elements.model ? joinModel(f.elements.model.value, f.elements.effort.value) : '');
export const modelPref = (a) => { try { const v = localStorage.getItem(`blinkercode.model.${agentId(a)}`) || ''; return modelKnown(a, v) ? v : ''; } catch (_) { return ''; } };
export const setModelPref = (a, v) => { try { localStorage.setItem(`blinkercode.model.${agentId(a)}`, v || ''); } catch (_) { /* rien */ } };
// Modèle et effort choisis ensemble : dans une conversation ouverte, l'agent n'est relancé qu'une fois
// Modèle d'une session : le choix fait ici, complété par ce que l'agent annonce
export const liveModel = (a, c) => {
  const { id, effort } = splitModel(c.model), level = effort || c.effort;
  return (id ? modelName(a, id) : c.model_name || t('Modèle')) + (level ? ` · ${effortName(level)}` : '');
};
// Trois étapes, une à la fois : modèle, version, niveau. Un clic avance, le dernier choix valide ; une étape sans choix est sautée
export function pickModel(anchor, a, cur, run) {
  const now = splitModel(modelKnown(a, cur) ? cur : ''), groups = new Map(modelGroups(a)), split = groups.size > 0 && !groups.has('');
  const nowModel = agentModels(a).find((m) => m.id === now.id);
  let group = '', id = '';
  const row = (k, v, l, on, next = false, hint = '') => `<button type="button" class="fopt" role="radio" aria-checked="${on}" data-${k}="${esc(v)}">${k === 'v' ? localMark(v, 20) : ''}<span class="grow">${esc(l)}${hint ? `<small>${esc(hint)}</small>` : ''}</span>${on ? ic('check', 18, 2) : ''}${next ? ic('chevron', 16, 2) : ''}</button>`;
  const more = (x) => effortsOf(a, x).length > 0;
  const done = (v) => { closePop(); run(v); };
  const choose = (x) => { if (!more(x)) return done(x); id = x; draw(); };
  const pop = popover(anchor, '<div class="fpop ppop mpop"></div>', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const d = b.dataset;
    if ('back' in d) { if (id) { id = ''; if (groups.get(group)?.length === 1) group = ''; } else group = ''; draw(); }
    else if ('e' in d) done(joinModel(id, d.e));
    else if ('v' in d) (d.v ? choose(d.v) : done(''));
    else if ('g' in d) { group = d.g; const l = groups.get(group); if (l.length === 1) choose(l[0].id); else draw(); }
  });
  if (!pop) return;
  const draw = () => {
    const m = agentModels(a).find((x) => x.id === id);
    const [title, label, rows] = m
      ? [latestName(m), t('Effort'), [['', effortAuto(a, id)], ...effortsOf(a, id).map((x) => [x, effortName(x)])].map(([v, n]) => row('e', v, n, id === now.id && v === now.effort))]
      : group ? [group, t('Version'), groups.get(group).map((x) => row('v', x.id, versionName(x), x.id === now.id, more(x.id)))]
        : ['', t('Modèle'), [row('v', '', t('Modèle par défaut'), !now.id, false, t('Celui réglé dans l’agent')),
          ...(split ? [...groups.keys()].map((g) => row('g', g, g, nowModel?.group === g, true, nowModel?.group === g ? liveModel(a, { model: cur }) : '')) : agentModels(a).map((x) => row('v', x.id, x.label, x.id === now.id, more(x.id))))]];
    $('.mpop', pop).innerHTML = `${title ? `<div class="mpop-h"><button type="button" class="btn icon ghost sm" data-back aria-label="${t('Retour')}">${ic('arrowLeft', 18, 2)}</button><b>${esc(title)}</b><span class="small muted">${label}</span></div>` : ''}<div class="fpop-list" role="radiogroup" aria-label="${label}">${rows.join('')}</div>`;
    ($('[aria-checked="true"]', pop) || $('.fopt', pop)).focus({ preventScroll: true });
    $('[aria-checked="true"]', pop)?.scrollIntoView({ block: 'nearest' });
  };
  draw();
  placePop(pop);
  pop.onkeydown = (e) => {
    const l = $$('.fopt', pop), at = l.indexOf(document.activeElement);
    if (e.key === 'ArrowLeft' && $('[data-back]', pop)) { e.preventDefault(); $('[data-back]', pop).click(); return; }
    if (at < 0 || !['ArrowDown', 'ArrowUp'].includes(e.key)) return;
    e.preventDefault();
    l[Math.max(0, Math.min(l.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1)))].focus();
  };
}
// Dernière permission choisie au départ d'une conversation, gardée par IA sur cet appareil ; sans choix, celle des Paramètres
export const modePref = (a) => { try { const v = localStorage.getItem(`blinkercode.mode.${agentId(a)}`) || ''; return agentModes(a).some((m) => m.id === v) ? v : ''; } catch (_) { return ''; } };
export const setModePref = (a, v) => { try { localStorage.setItem(`blinkercode.mode.${agentId(a)}`, v || ''); } catch (_) { /* rien */ } };
export async function agentStartMode(a) { try { await loadAgents(); } catch (_) { /* celle d'origine */ } return modePref(a) || agentDefaultMode(a); }
export async function agentDefaultMode(a) { return agentId(a) === 'claude' ? defaultMode() : (agentDef(a)?.default_mode || 'auto'); }
// Dernier agent choisi dans l'onglet Agents d'un projet (mémorisé sur cet appareil)
export const agentPref = (slug) => { try { return agentId(localStorage.getItem(`blinkercode.agent.${slug}`)); } catch (_) { return 'claude'; } };
export const setAgentPref = (slug, a) => { try { localStorage.setItem(`blinkercode.agent.${slug}`, agentId(a)); } catch (_) { /* rien */ } };
// Session de cet agent ouverte pour ce projet (flux direct, sinon dernier aperçu)
export const agentSessionOf = (slug, a) => (liveState()?.repos || overview?.repos || []).some((r) => r.slug === slug && r.agent === a);
// Claude Code installé ? (vrai tant que /api/agents n'a pas répondu, comme avant)
export const claudeOn = () => (agentsInfo?.agents?.length ? !!agentDef('claude')?.available : true);
// IA installées sur le serveur (Claude Code, Codex, Antigravity) : chacune indépendante, elles cohabitent
export const aiAgents = () => { const l = availableAgents(); return l.length ? l : ['claude']; };
// Sessions d'IA ouvertes dans un projet (agent au premier plan de son terminal tmux)
export const agentReposOf = (slug) => (liveState()?.repos || overview?.repos || []).filter((r) => r.slug === slug && r.claude);
// Libellé du bouton d'ouverture : l'IA installée, ou « Ouvrir IA » quand plusieurs le sont (choix dans une fenêtre)
export const openAiLabel = (list = aiAgents()) => (list.length > 1 ? t('Ouvrir IA') : isOther(list[0]) ? t('Ouvrir {agent}', { agent: agentShort(list[0]) }) : t('Ouvrir Claude'));
// Fenêtre « Quelle IA ouvrir ? » : une tuile par IA installée, avec son état dans ce projet. Renvoie l'agent ou null.
export function chooseAgent(slug, name) {
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.className = 'agentdlg';
    const repos = agentReposOf(slug), pref = agentPref(slug);
    const tile = (a) => {
      const r = repos.find((x) => x.agent === a && !x.branch);
      return `<button type="button" class="agent-tile" data-agent="${a}">${agentLogo(a, 36)}<span class="two"><b>${AGENT_LABELS[a]}</b><span class="sub">${esc(r ? repoStatus(r).short : t('Pas ouvert dans ce projet'))}</span></span>${r ? `<span class="dot ${repoStatus(r).cls === 'warn' ? 'warn' : 'ok'}"></span>` : ''}</button>`;
    };
    d.innerHTML = `<div class="stack" style="gap:14px">
      <div class="row" style="justify-content:space-between;flex-wrap:nowrap"><h2 style="margin:0">${t('Quelle IA ouvrir ?')}</h2><button type="button" class="btn icon ghost" data-x aria-label="${t('Fermer')}">${ic('x', 16)}</button></div>
      <p class="small muted" style="margin:0">${t('Sur {name}. Chaque IA a son propre terminal, son historique et ses permissions.', { name: esc(name || slug) })}</p>
      <div class="agent-tiles">${aiAgents().map(tile).join('')}</div></div>`;
    document.body.append(d);
    let val = null;
    d.addEventListener('click', (e) => {
      const b = e.target.closest('[data-agent]');
      if (b) { val = b.dataset.agent; d.close(); } else if (e.target === d || e.target.closest('[data-x]')) d.close();
    });
    d.addEventListener('close', () => { d.remove(); resolve(val); });
    d.showModal();
    ($(`[data-agent="${pref}"]`, d) || $('[data-agent]', d))?.focus();
  });
}
// Ouvre une IA sur un projet depuis n'importe quelle page : choix si plusieurs sont installées, terminal si elle
// est déjà ouverte, sinon fenêtre de lancement
export async function openAi(slug, name) {
  await loadAgents();
  const list = aiAgents();
  const a = list.length > 1 ? await chooseAgent(slug, name) : list[0];
  if (!a) return false;
  if (agentReposOf(slug).some((r) => r.agent === a && !r.branch)) { setAgentPref(slug, a); location.hash = claudeHash(slug, null, a); return true; }
  return launchClaude(slug, name, a, true);
}

export function deployStatus(app) {
  if (!app) return { label: t('Pas de déploiement'), short: '—', dot: '', cls: 'c-muted' };
  const s = (app.status || '').toLowerCase();
  const mk = (short, dot, cls) => ({ label: `${short} · ${DEPLOY.name || t('Déploiement')}`, short, dot, cls });
  if (s.startsWith('running')) return s.includes('unhealthy') ? mk(t('Instable'), 'warn', 'c-warn') : mk(t('En ligne'), 'ok', 'c-ok');
  if (s.includes('starting') || s.includes('restarting')) return mk(t('Redémarrage'), 'warn', 'c-warn');
  if (s.includes('degraded')) return mk(t('Dégradé'), 'err', 'c-err');
  if (s.startsWith('exited')) return mk(t('Arrêté'), 'err', 'c-err');
  return mk(app.status || t('Inconnu'), '', 'c-muted');
}
// Pastille d'état d'une appli déployée (« running:unknown » → En ligne…)

export const isoAgo = (v) => (v ? ago(Date.parse(v) / 1000) : '');
export const ACT_DOT = { claude: 'ok', create: '', error: 'err', deploy: 'ok', git: 'accent', file: '', stop: 'warn', login: '', domain: 'accent' };

export async function startClaude(slug, mode, cont = false, spawn = null) {
  try {
    await api('POST', `/api/projects/${enc(slug)}/claude/start`, { mode, continue: cont, spawn });
    toast(t('Session Claude démarrée'));
    return true;
  } catch (e) { fail(e); return false; }
}
export async function stopClaude(slug) {
  if (!await confirmBox(t('Arrêter la session ?'), t('Claude sera interrompu et la session Remote Control fermée.'), t('Arrêter'))) return false;
  try { await api('POST', `/api/projects/${enc(slug)}/claude/stop`); toast(t('Session arrêtée')); return true; } catch (e) { fail(e); return false; }
}

// Un module ne peut pas modifier la variable d’un autre : il passe par ces fonctions
export const setAgentsInfo = (v) => { agentsInfo = v; };
