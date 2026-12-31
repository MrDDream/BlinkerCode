// Petite fenêtre du raccourci clavier : une demande à une IA, sans quitter ce qu'on fait.
import { connectLive, onLink, onLive } from './live.js';
import { t } from './i18n.js';
import { esc } from './load.js';
import { $, fail, ic, setHTML, toast } from './ui/core.js';
import { app, LINUX } from './ui/desk.js';
import { agentDef, agentShort, loadAgents } from './ui/agents.js';
import { composerActs, composerHtml, drawComposer, pick, recall, wireComposer } from './ui/desk-home.js';
import { lockedFirst } from './ui/desk-lock.js';
import { queuedOf } from './ui/desk-queue.js';
import { setDefaultModeCache } from './ui/launch.js';
import { openPop } from './ui/menus.js';
import { bind } from './ui/router.js';
import { duoIcon, liveAgents, loadProjIndex } from './ui/shell.js';

const CAMERA = '<svg class="i" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><circle cx="12" cy="12" r="3"/></svg>';
const win = (what) => app('POST', 'window', { do: what }).catch(() => {});
const box = $('#quick');
let sent = null, on = false;

function draw() {
  // Une conversation d'une branche s'ouvre dans la grande fenêtre : la zone de saisie n'écrit que dans la principale
  const list = liveAgents().filter((a) => !a.branch).slice(0, 12);
  setHTML($('#q-live'), list.length ? `<h2>${t('Ou continue une conversation ouverte')}</h2>${list.map((a) => `<button type="button" class="ag-row ${a.dot}" data-act="q-pick" data-slug="${esc(a.slug)}" data-agent="${a.agent}">${duoIcon(a.slug, a.agent)}<span class="two"><span class="ellipsis">${esc(a.name)}</span><span class="sub ellipsis">${esc([a.project, agentShort(a.agent), a.text].filter(Boolean).join(' · '))}</span></span><span class="dot ${a.dot}" aria-hidden="true"></span></button>`).join('')}` : '');
}
async function boot() {
  const s = await app('GET', 'state').catch(() => null);
  if (!s || on) return;
  if (s.locked) { lockedFirst(boot, true); return; }
  if (!s.paired || s.code) return; // l'application ouvre la grande fenêtre à la place
  on = true;
  connectLive(true);
  await Promise.all([loadAgents(), loadProjIndex(true)]);
  const mode = agentDef('claude')?.default_mode;
  if (mode) setDefaultModeCache(mode);
  box.innerHTML = `<header class="q-top"><b>${t('Nouvelle demande')}</b><span class="grow"></span><button type="button" class="btn sm ghost" data-act="q-main">${t('Ouvrir BlinkerCode')}</button><button type="button" class="btn icon sm" data-act="q-close" aria-label="${t('Fermer')}" title="${t('Fermer')} (${t('Échap')})">${ic('x', 18, 2)}</button></header>
    <main id="main">${composerHtml(`<button type="button" class="btn icon cadd" data-act="q-shot" aria-label="${t('Joindre une capture de l’écran')}" title="${LINUX ? t('Joindre une capture de l’écran') : t('Joindre une capture de l’écran. Pour une partie seulement : Windows + Maj + S, puis Ctrl + V ici.')}">${CAMERA}</button>`)}<section id="q-live" class="q-live"></section></main>`;
  const { ta, addFiles } = wireComposer((key, slug, agent) => { sent = { key, slug, agent }; win('quick-hide'); drawComposer(); ta.value = ''; ta.dispatchEvent(new Event('input')); });
  bind(box, {
    ...composerActs(ta, true),
    'q-close': () => win('quick-hide'),
    'q-main': () => { win('quick-hide'); win('main'); },
    'q-pick': (el) => { pick(el.dataset.slug, el.dataset.agent); ta.focus(); },
    'q-shot': async (el) => {
      el.disabled = true;
      try {
        const r = await fetch('/app/shot', { method: 'POST', headers: { 'X-BlinkerCode': '1', 'Content-Type': 'application/json' }, body: '{}' });
        if (!r.ok) throw new Error(t('La capture de l’écran a échoué.'));
        addFiles([new File([await r.arrayBuffer()], `${t('capture')}.png`, { type: 'image/png' })]);
      } catch (e) { fail(e); }
      el.disabled = false;
      ta.focus();
    },
  });
  onLive(draw);
  document.addEventListener('desk-projects', () => { drawComposer(); draw(); });
  draw();
  ta.focus();
}
// Un message refusé après coup revient ici, avec la fenêtre
document.addEventListener('desk-queue', (e) => {
  if (!sent || e.detail !== sent.key || queuedOf(sent.key)) return;
  const back = recall(sent.key);
  if (back) { win('quick-show'); toast(t('Message non envoyé, le voici de nouveau.'), true); }
  sent = null;
});
onLink((l) => { if (on && ['gone', 'unpaired', 'pending'].includes(l.link)) { win('quick-hide'); location.reload(); } });
addEventListener('focus', () => { if (on) { loadProjIndex(); drawComposer(); $('#new-text')?.focus(); } else boot(); });
addEventListener('keydown', (e) => { if (e.key === 'Escape' && !openPop && !$('dialog[open]')) win('quick-hide'); }, true);
// Thème ou langue changés dans la grande fenêtre
addEventListener('storage', (e) => { if (['blinkercode.theme', 'blinkercode.oled', 'blinkercode.lang'].includes(e.key)) location.reload(); });
// Windows déplace la fenêtre lui-même (« app-region ») ; ailleurs, on le lui demande
if (!CSS.supports('app-region', 'drag') && !CSS.supports('-webkit-app-region', 'drag')) box.addEventListener('mousedown', (e) => { if (!e.button && e.target.closest('.q-top') && !e.target.closest('button')) win('quick-drag'); });
boot();
