// En direct : santé, compteur, titre de l’onglet, alertes.
import { LOCALE, t } from '../i18n.js';
import { esc } from '../load.js';
import { liveState } from '../live.js';
import { $, ago, api, enc, fail, ic, overview, setDeploy, setOverview, toast } from './core.js';
import { AGENT_IDS } from './names.js';
import { agentDef, agentLogo, agentOn, agentShort, claudeOn, isOther } from './agents.js';
import { drawQuota, drawSide, loadProjIndex, setMe } from './shell.js';
import { openPop, popover } from './menus.js';
import { delegationDialog } from './launch.js';
import { claudeHash, fmtTok, openTask, resetText, usageBar } from './common.js';

/* --- direct : santé, compteur, titre de l’onglet, alertes --- */
// Favicon (le b et son point, voir tools/make_icons.py) avec une pastille quand quelque chose attend une réponse
const FAVICON = (badge) => `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><rect width="120" height="120" rx="28" fill="#141414"/><g transform="translate(10.08 12) scale(0.96)"><path fill="#FFFFFF" fill-rule="evenodd" d="M12 14h20v22h20l14 12v26L52 86H12zM32 53v16h10l4-4v-8l-4-4z"/><path fill="#FF6A3D" d="M74 68h18v18H74z"/></g>${badge ? '<circle cx="96" cy="24" r="22" fill="#F2B84B" stroke="#0E1014" stroke-width="5"/>' : ''}</svg>`)}`;

/* Quotas de chaque IA installée (barre latérale) : limite la plus proche, détail dans une petite fenêtre */
export const USAGE = Object.fromEntries(AGENT_IDS.map((a) => [a, { url: a === 'claude' ? '/api/claude/usage' : `/api/agents/${a}/usage`, data: null }]));
// « de Codex », « d’Antigravity » : une phrase par agent (élision en français)
export const usageTitle = (a) => ({ codex: t('Utilisation de Codex'), antigravity: t('Utilisation d’Antigravity') }[a] || t('Utilisation de Claude'));
// Seulement les IA installées qui donnent leurs limites (Claude tant que /api/agents n'a pas répondu)
export const usageOn = (a) => (a === 'claude' ? claudeOn() : agentOn(a) && agentDef(a)?.usage !== false);
// Limite affichée dans la barre latérale : session de 5 h pour Claude (sinon la plus entamée), la plus courte pour les autres
export function usageTop(a, u) {
  const L = u?.limits || [];
  if (!L.length) return null;
  if (a === 'claude') return L.find((l) => l.id === 'session') || L.reduce((m, l) => (l.used > (m?.used ?? -1) ? l : m), null);
  return L.reduce((m, l) => (!m || (l.window || Infinity) < (m.window || Infinity) ? l : m), null);
}
async function loadUsage(a) {
  if (!usageOn(a)) return;
  try { USAGE[a].data = await api('GET', USAGE[a].url); } catch (_) { return; }
  // Première lecture en cours sur le serveur (IA tout juste connectée) : quelques secondes, pas la prochaine visite
  const u = USAGE[a];
  clearTimeout(u.timer);
  u.tries = u.data.refreshing && !u.data.limits.length ? (u.tries || 0) + 1 : 0;
  if (u.tries && u.tries < 15) u.timer = setTimeout(() => loadUsage(a), 3000);
  drawQuota();
  if (openPop?._anchor?.dataset.usage === a) drawUsagePop(openPop, a);
}
export const loadUsages = () => AGENT_IDS.forEach(loadUsage);
function drawUsagePop(pop, a) {
  const u = USAGE[a].data;
  const box = $('.cpop-body', pop);
  if (!box) return;
  if (!u) { box.innerHTML = '<div class="skeleton"><span class="spin"></span></div>'; return; }
  // Rythme sur la limite la plus longue (semaine de Claude, semaine ou mois des autres)
  const long = a === 'claude' ? u.limits.find((l) => l.id === 'week') : u.limits.reduce((m, l) => (l.window && l.window >= 7 * 86400 && (!m || l.window > m.window) ? l : m), null);
  let pace = '';
  if (long?.resets_at && long.window) {
    const elapsed = 1 - (long.resets_at - Date.now() / 1000) / long.window;
    const day = new Date(long.resets_at * 1000).toLocaleDateString(LOCALE, long.window > 8 * 86400 ? { day: 'numeric', month: 'long' } : { weekday: 'long' });
    pace = long.used <= elapsed * 100 + 5
      ? `<p class="upace ok">${ic('check', 16, 2)}${t('Dans les temps jusqu’à {day}.', { day: esc(day) })}</p>`
      : `<p class="upace warn">${ic('clock', 16, 2)}${t('Plus rapide que le rythme : limite atteinte avant {day}.', { day: esc(day) })}</p>`;
  }
  const busy = (u.sessions || []).filter((x) => x.used != null);
  box.innerHTML = (u.plan ? `<span class="small muted">${t('Forfait {plan}', { plan: esc(u.plan.charAt(0).toUpperCase() + u.plan.slice(1)) })}</span>` : '')
    + (u.limits.length ? u.limits.map((l) => usageBar(l.label, l.used, resetText(l.resets_at))).join('') + pace
      : `<span class="small muted">${a === 'codex' ? t('Pas encore de chiffres : Codex les donne à chaque échange.') : u.error && isOther(a) ? esc(u.error) : t('Pas encore de chiffres : ils arrivent avec la prochaine lecture.')}</span>`)
    + (busy.length ? `<span class="ulabel" style="margin-top:4px">${t('Contexte des sessions ouvertes')}</span>${busy.map((x) => usageBar(x.project || t('Session'), x.used, x.tokens != null ? t('{used} sur {size} jetons', { used: fmtTok(x.tokens), size: fmtTok(x.size) }) : '', x.used >= 70 ? 'warn' : 'amber')).join('')}` : '');
  $('.cpop-upd', pop).textContent = u.refreshing ? t('Actualisation…') : u.updated ? t('Mis à jour {ago}', { ago: ago(u.updated) }) : '';
}
document.addEventListener('click', (e) => {
  const chip = e.target.closest?.('[data-usage]');
  if (!chip) return;
  const a = chip.dataset.usage;
  const pop = popover(chip, `<div class="cpop" role="dialog" aria-label="${usageTitle(a)}">
    <div class="cpop-head">${agentLogo(a, 20)}<b>${usageTitle(a)}</b><span class="cpop-upd small muted"></span></div>
    <div class="cpop-body stack"></div><a class="btn sm ghost" href="#/utilisation">${t('Voir l’historique')}</a></div>`);
  if (!pop) return;
  drawUsagePop(pop, a);
  loadUsage(a);
});
let lastBadge = null;
function setBadge(n) {
  document.title = n ? `(${n}) BlinkerCode` : 'BlinkerCode';
  if ((n > 0) === lastBadge) return;
  lastBadge = n > 0;
  const link = $('link[rel=icon]');
  if (link) link.href = n ? FAVICON(true) : '/favicon.svg';
}

function browserNotify(title, body, hash) {
  if (!('Notification' in window) || Notification.permission !== 'granted' || !document.hidden) return;
  try {
    const n = new Notification(title, { body, icon: '/favicon.svg', tag: hash });
    n.onclick = () => { window.focus(); location.hash = hash; n.close(); };
  } catch (_) { /* notifications indisponibles */ }
}

export async function answerClaude(slug, v, question) {
  try {
    await api('POST', `/api/projects/${enc(slug)}/claude/send`, { text: v, key: 'Enter', question });
    toast(v === 'y' ? t('Réponse « Oui » envoyée') : t('Réponse « Non » envoyée'));
    return true;
  } catch (e) { fail(e); return false; }
}

let livePrev = null;
export function onLiveGlobal(st) {
  drawSide();
  const c = $('#nav-count');
  const nses = st.sessions.length + (st.repos || []).filter((r) => r.claude).length;
  if (c) { c.hidden = !nses; c.textContent = nses; }
  const attention = st.sessions.filter((s) => s.phase === 'question' || s.phase === 'exited');
  setBadge(attention.length + (st.repos || []).filter((r) => isOther(r.agent) && r.claude && r.status === 'waiting').length);
  const cur = { d: new Set((st.delegations || []).map((d) => d.id)), s: Object.fromEntries(st.sessions.map((s) => [s.slug, s])), t: Object.fromEntries(st.tasks.map((t) => [t.id, t])), r: Object.fromEntries((st.repos || []).map((r) => [r.key || r.slug, r])) };
  if (livePrev) {
    for (const d of st.delegations || []) {
      if (d.status === 'pending' && !livePrev.d.has(d.id)) {
        const head = t('{name} · {agent} veut déléguer à {target}', { name: d.name, agent: agentShort(d.source), target: agentShort(d.agent) });
        toast(`${head}\n${d.prompt.slice(0, 160)}`, false, { label: t('Examiner'), run: () => delegationDialog(d.id) });
        browserNotify(head, d.prompt.slice(0, 160), '#/');
      }
    }
    for (const s of st.sessions) {
      const b = livePrev.s[s.slug];
      const hash = `#/projets/${enc(s.slug)}`;
      const here = location.hash === hash || location.hash.startsWith(`${hash}/`);
      if (s.phase === 'question' && (!b || b.phase !== 'question' || b.question !== s.question)) {
        if (!here) toast(`${t('{name} : Claude attend une réponse', { name: s.name })}\n${s.question}`, false, [{ label: t('Oui'), run: () => answerClaude(s.slug, 'y', s.question) }, { label: t('Non'), run: () => answerClaude(s.slug, 'n', s.question) }, { label: t('Voir'), run: () => { location.hash = `${hash}/claude`; } }]);
        browserNotify(t('{name} : Claude attend une réponse', { name: s.name }), s.question, `${hash}/claude`);
      } else if (s.phase === 'exited' && b && b.phase !== 'exited') {
        if (!here) toast(t('{name} : Claude s’est arrêté', { name: s.name }), true, { label: t('Voir'), run: () => { location.hash = `${hash}/claude`; } });
        browserNotify(t('{name} : Claude s’est arrêté', { name: s.name }), t('Code {code}', { code: s.exit_code }), `${hash}/claude`);
      }
    }
    for (const r of st.repos || []) {
      const b = livePrev.r?.[r.key || r.slug];
      const hash = claudeHash(r.slug, r.branch, r.agent);
      const who = agentShort(r.agent);
      if (b && b.status === 'busy' && r.status === 'idle' && r.claude) {
        if (!location.hash.startsWith(hash)) toast(t('{name} : {agent} a terminé', { name: r.name, agent: who }), false, { label: t('Voir'), run: () => { location.hash = hash; } });
        browserNotify(t('{name} : {agent} a terminé', { name: r.name, agent: who }), t('{agent} attend la suite.', { agent: who }), hash);
      }
      // Un autre agent que Claude attend une validation (commande, modification, confiance dans le dossier) :
      // réponse dans son terminal
      if (isOther(r.agent) && r.claude && r.status === 'waiting' && (!b || b.status !== 'waiting' || b.question !== r.question)) {
        if (!location.hash.startsWith(hash)) toast(`${t('{name} : {agent} attend ta validation', { name: r.name, agent: who })}${r.question ? `\n${r.question}` : ''}`, false, { label: t('Voir'), run: () => { location.hash = hash; } });
        browserNotify(t('{name} : {agent} attend ta validation', { name: r.name, agent: who }), r.question || t('Validation demandée'), hash);
      }
    }
    for (const tk of st.tasks) {
      const b = livePrev.t[tk.id];
      if (b && b.status === 'running' && tk.status !== 'running') {
        const ok = tk.status === 'ok';
        const hash = `#/projets/${enc(tk.slug)}/claude`;
        const head = ok ? t('{name} : tâche terminée', { name: tk.name }) : t('{name} : tâche en échec', { name: tk.name });
        toast(`${head}\n${tk.prompt.slice(0, 120)}`, !ok, { label: t('Voir'), run: () => { openTask(tk.id); } });
        browserNotify(head, tk.last || tk.prompt, hash);
      }
    }
  }
  livePrev = cur;
}

export async function refreshOverview() {
  try { setOverview(await api('GET', '/api/overview')); } catch (_) { return; }
  setDeploy(overview.deploy);
  setMe(overview.user, overview.avatar);
  const live = liveState();
  const n = (live?.sessions || overview.sessions).length + (live?.repos || overview.repos || []).filter((r) => r.claude).length;
  const c = $('#nav-count');
  if (c) { c.hidden = !n; c.textContent = n; }
  drawSide();
  loadProjIndex();
  document.dispatchEvent(new CustomEvent('overview'));
}

// Un module ne peut pas modifier la variable d’un autre : il passe par ces fonctions
export const setLivePrev = (v) => { livePrev = v; };
