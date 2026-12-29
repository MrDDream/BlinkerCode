// Continuer une conversation avec une autre IA, surtout quand le quota de la première est presque épuisé.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, enc, ic, toast } from './core.js';
import { AGENT_LABELS } from './names.js';
import { agentLogo, agentShort, availableAgents, loadAgents } from './agents.js';
import { formDialog } from './dialogs.js';
import { claudeHash, resetText } from './common.js';
import { USAGE } from './direct.js';
import { setDraft } from './site.js';

const NEAR = 90; // %
/** Limite presque atteinte de cette IA, ou null. Celle d'un modèle précis ne compte que si c'est lui qui est utilisé. */
export function nearLimit(agent, model = '') {
  const now = Date.now() / 1000;
  return (USAGE[agent]?.data?.limits || []).filter((l) => l.used >= NEAR && (!l.resets_at || l.resets_at > now))
    .filter((l) => agent !== 'claude' || ['session', 'week'].includes(l.id) || model.toLowerCase().includes(l.id.replace(/^(week_|seven_day_)/, '').replace(/_/g, ' ')))
    .sort((a, b) => b.used - a.used)[0] || null;
}
const left = (a) => { const u = USAGE[a]?.data?.limits || []; return u.length ? Math.max(0, Math.round(100 - Math.max(...u.map((l) => l.used)))) : null; };

/** Choisir l'autre IA, relire le résumé, puis l'emmener dans sa conversation : c'est la personne qui l'envoie. */
export async function handoverDialog(slug, branch, from, sid = '') {
  await loadAgents();
  const list = availableAgents().filter((a) => a !== from).sort((a, b) => (left(b) ?? 50) - (left(a) ?? 50));
  if (!list.length) { toast(t('Aucune autre IA n’est installée'), true); return; }
  const r = await api('POST', `/api/projects/${enc(slug)}/chat/handover`, { branch, agent: from, id: sid });
  const f = formDialog(`<h2>${t('Continuer avec une autre IA')}</h2>
    <div class="ho-list" role="radiogroup" aria-label="${t('Agent')}">${list.map((a, i) => `<label class="ho-a"><input type="radio" name="agent" value="${a}" ${i ? '' : 'checked'}>${agentLogo(a, 24)}<span class="two"><b>${AGENT_LABELS[a]}</b>${left(a) == null ? '' : `<span class="sub">${t('{n} % de quota restant', { n: left(a) })}</span>`}</span></label>`).join('')}</div>
    <label class="field"><span>${t('Ce qui lui sera transmis')}</span><textarea name="text" rows="11" required>${esc(r.text)}</textarea><span class="hint">${t('Résumé tiré de la conversation, que tu peux modifier. La conversation complète est jointe en fichier.')}</span></label>
    <p class="hint">${t('{agent} reste ouvert : tu pourras y revenir. L’autre IA travaille dans le même dossier, évite de les faire travailler en même temps.', { agent: agentShort(from) })}</p>`, async (x) => {
    const to = $$('[name=agent]', x).find((y) => y.checked).value, q = to === 'claude' ? '' : `agent=${to}`;
    const p = `/api/projects/${enc(slug)}/claude/repo`, b = branch ? `branch=${enc(branch)}` : '', tail = [b, q].filter(Boolean).join('&');
    const st = await api('GET', `${p}${tail ? `?${tail}` : ''}`);
    if (!st.alive) await api('POST', `${p}/open${tail ? `?${tail}` : ''}`, { continue: false });
    setDraft(slug, x.text.value.trim(), [{ ...r.file, done: true }]);
    location.hash = claudeHash(slug, branch, to);
    toast(st.alive ? t('Relis puis envoie : {agent} avait déjà une conversation ouverte ici', { agent: agentShort(to) }) : t('Relis puis envoie le message à {agent}', { agent: agentShort(to) }));
  }, t('Continuer'));
  $('textarea', f).setSelectionRange(0, 0);
}

export const limitNote = (agent, l) => `<div class="notice warn ho-note"><span class="grow">${t('{agent} : {pct} % du quota utilisé', { agent: agentShort(agent), pct: Math.round(l.used) })} · ${esc(l.label)}${l.resets_at ? `<br><span class="small">${resetText(l.resets_at)}</span>` : ''}</span><button type="button" class="btn sm" data-act="handover">${t('Continuer avec une autre IA')}</button><button type="button" class="btn icon sm" data-act="ho-hide" data-k="${esc(`${agent}:${l.id}:${Math.round(l.resets_at || 0)}`)}" aria-label="${t('Masquer')}">${ic('x', 18, 2)}</button></div>`;
