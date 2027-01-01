// Préférences gardées sur le serveur : conversations épinglées ou archivées, messages enregistrés, blocs de l'accueil, barre latérale.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, enc, fail, ic, setHTML, toast } from './core.js';
import { duoIcon } from './shell.js';
import { agentId } from './agents.js';
import { openTranscript } from './common.js';
import { formDialog } from './dialogs.js';

let P = { pins: [], snippets: [], home: [], side: [] };
// Barre latérale : dernière version connue, pour ne pas la voir se réorganiser à chaque ouverture
try { P.side = (JSON.parse(localStorage.getItem('blinkercode.sidebar')) || []).filter((b) => typeof b?.id === 'string'); } catch (_) { /* celle d'origine */ }
export const sideList = () => P.side;
export const sideOn = (id) => P.side.find((b) => b.id === id)?.on ?? id !== 'agents';
let ready = null;
let raw = ''; // dernière réponse du serveur, telle quelle
export const personal = () => P;
const apply = (d) => {
  raw = JSON.stringify(d);
  P = { side: [], ...d };
  try { localStorage.setItem('blinkercode.sidebar', JSON.stringify(P.side)); } catch (_) { /* rien */ }
  drawPins();
  document.dispatchEvent(new Event('personal'));
  return P;
};
export const loadPersonal = () => (ready ??= api('GET', '/api/personal').then(apply).catch((e) => { ready = null; throw e; }));
/** Relues : un autre appareil a pu épingler ou archiver depuis. La page n'est redessinée que si quelque chose a changé. */
export async function freshPersonal() {
  if (!ready) return loadPersonal();
  const d = await api('GET', '/api/personal');
  return JSON.stringify(d) === raw ? P : apply(d);
}
export const savePersonal = async (patch) => { await loadPersonal(); return apply(await api('PUT', '/api/personal', patch)); };

/* --- épingles --- */
const pinned = (x) => P.pins.some((p) => p.agent === x.agent && p.id === x.id);
const pinTitle = (on) => (on ? t('Retirer l’épingle') : t('Épingler la conversation'));
export const pinButton = (x) => { const on = pinned(x); return `<button type="button" class="btn icon sm pinb" data-pin="${esc(JSON.stringify(x))}" aria-pressed="${on}" aria-label="${pinTitle(on)}" title="${pinTitle(on)}">${ic('pin', 16, 2)}</button>`; };
export const pinRows = () => P.pins.map((p) => `<div class="pinrow"><button type="button" class="ag-row" data-pin-open="${esc(JSON.stringify(p))}" title="${esc(p.title || t('Conversation'))}">${duoIcon(p.slug, p.agent)}<span class="two"><span class="ellipsis">${esc(p.title || t('Conversation'))}</span></span></button>${pinButton(p)}</div>`).join('');
export function drawPins() {
  const box = $('#side-pins');
  if (!box) return;
  box.hidden = !P.pins.length || !sideOn('s-pins');
  setHTML(box, P.pins.length ? `<h2><span>${t('Épinglées')}</span></h2>${pinRows()}` : '');
}
document.addEventListener('click', async (e) => {
  const open = e.target.closest?.('[data-pin-open]'), b = e.target.closest?.('[data-pin]');
  if (open) { const p = JSON.parse(open.dataset.pinOpen); openTranscript(`/api/projects/${enc(p.slug)}`, p.id, p.agent); return; }
  if (!b) return;
  const x = JSON.parse(b.dataset.pin);
  try {
    await loadPersonal();
    await savePersonal(pinned(x) ? { unpin: x } : { pin: x });
    for (const o of $$('[data-pin]')) { const on = pinned(JSON.parse(o.dataset.pin)); o.setAttribute('aria-pressed', String(on)); o.title = pinTitle(on); o.setAttribute('aria-label', o.title); }
  } catch (err) { fail(err); }
});

/* --- archives : rangées sur tous les appareils, jamais supprimées --- */
/** Faux avec un serveur d'avant les archives communes : rien n'est proposé. */
export const canArchive = () => Array.isArray(P.archived);
export const archived = (x) => !!P.archived?.some((p) => p.agent === agentId(x.agent) && p.id === x.id);
const archTitle = (on) => (on ? t('Sortir des archives') : t('Archiver la conversation'));
export const archiveButton = (x) => { const on = archived(x); return canArchive() ? `<button type="button" class="btn icon sm ghost" data-arch="${esc(JSON.stringify(x))}" aria-label="${archTitle(on)}" title="${archTitle(on)}">${ic(on ? 'undo' : 'archive', 16, 2)}</button>` : ''; };
/** Archive, ou sort des archives. */
export async function archive({ slug, agent, id, title }) {
  const x = { slug, agent: agentId(agent), id, title: title || '' }, on = !archived(x);
  await savePersonal(on ? { archive: x } : { unarchive: x });
  toast(on ? t('Conversation archivée') : t('Conversation sortie des archives'), false, { label: t('Annuler'), run: () => { if (archived(x) === on) archive(x).catch(fail); } });
  document.dispatchEvent(new Event('past-pref'));
}
document.addEventListener('click', async (e) => {
  const b = e.target.closest?.('[data-arch]');
  if (!b) return;
  b.disabled = true;
  try { await archive(JSON.parse(b.dataset.arch)); } catch (err) { fail(err); }
  b.disabled = false;
});

/* --- messages enregistrés --- */
export async function snippets(area) {
  try { await loadPersonal(); } catch (e) { fail(e); return; }
  const d = document.createElement('dialog');
  d.className = 'startdlg fdlg';
  const draw = () => {
    const now = area?.value.trim();
    d.innerHTML = `<div class="stack" style="gap:16px"><h2 style="margin:0">${t('Messages enregistrés')}</h2>
      ${P.snippets.length ? `<div class="snips">${P.snippets.map((s, i) => `<div class="pinrow"><button type="button" class="ag-row" data-use="${i}"><span class="snip">${esc(s)}</span></button><button type="button" class="btn icon sm" data-del="${i}" aria-label="${t('Supprimer')}" title="${t('Supprimer')}">${ic('trash', 16, 2)}</button></div>`).join('')}</div>`
    : `<p class="hint">${t('Garde ici les demandes que tu refais souvent, pour les reprendre en un clic.')}</p>`}
      <div class="row" style="gap:8px;justify-content:flex-end;flex-wrap:wrap"><button type="button" class="btn ghost" data-x>${t('Fermer')}</button>
        ${now && !P.snippets.includes(now) ? `<button type="button" class="btn" data-keep>${t('Enregistrer le message en cours')}</button>` : ''}<button type="button" class="btn primary" data-new>${ic('plus', 18, 2)}${t('Nouveau')}</button></div></div>`;
  };
  d.onclick = async (e) => {
    const b = e.target.closest('button');
    if (e.target === d || b?.dataset.x !== undefined) { d.close(); return; }
    if (!b) return;
    try {
      if (b.dataset.use) {
        d.close();
        const s = P.snippets[+b.dataset.use], cur = area.value.trimEnd();
        area.value = cur ? `${cur}\n${s}` : s;
        area.dispatchEvent(new Event('input', { bubbles: true }));
        area.focus();
      } else if (b.dataset.del) { await savePersonal({ forget: P.snippets[+b.dataset.del] }); draw(); }
      else if (b.dataset.keep !== undefined) { await savePersonal({ snippet: area.value.trim() }); toast(t('Message enregistré')); draw(); }
      else if (b.dataset.new !== undefined) {
        formDialog(`<h2>${t('Nouveau message enregistré')}</h2><label class="field"><span>${t('Message')}</span><textarea name="text" rows="6" required maxlength="8000"></textarea></label>`,
          async (f) => { await savePersonal({ snippet: f.text.value }); draw(); });
      }
    } catch (err) { fail(err); }
  };
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  draw();
  d.showModal();
}
