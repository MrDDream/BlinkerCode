// Conversation détachée : la même page que dans la grande fenêtre, seule, sans la barre latérale.
import { connectLive, onLink } from './live.js';
import { esc } from './load.js';
import { $ } from './ui/core.js';
import './ui/window.js';
import './ui/desk-links.js';
import { app } from './ui/desk.js';
import { agentDef, loadAgents } from './ui/agents.js';
import { lockedFirst } from './ui/desk-lock.js';
import { setDefaultModeCache } from './ui/launch.js';
import { loadPersonal } from './ui/personal.js';
import { loadRights } from './ui/rights.js';
import { route } from './ui/router.js';
import { followTitles, loadHistory, loadProjIndex } from './ui/shell.js';

const shut = () => app('POST', 'window', { do: 'close' }).catch(() => {});
let on = false;
async function boot() {
  let s;
  try { s = await app('GET', 'state'); } catch (e) { $('#app').innerHTML = `<p class="notice err">${esc(e.message)}</p>`; return; }
  if (on) return;
  if (s.locked) { lockedFirst(boot, true); return; }
  if (!s.paired || s.code) { shut(); return; }
  on = true;
  connectLive(true);
  $('#app').innerHTML = '<div class="content" id="content"><main class="main" id="main"><div class="skeleton"><span class="spin"></span></div></main></div>';
  loadPersonal().catch(() => { /* sans épingles */ });
  // Les droits décident du terminal : attendus un instant, comme dans la grande fenêtre
  await Promise.all([Promise.race([loadRights(), new Promise((ok) => setTimeout(ok, 1500))]), loadAgents().catch(() => {}), loadProjIndex(true)]);
  const mode = agentDef('claude')?.default_mode;
  if (mode) setDefaultModeCache(mode);
  route();
  loadHistory();
  followTitles();
  let was = '';
  onLink((l) => {
    if (['gone', 'unpaired', 'pending'].includes(l.link)) shut();
    if (l.link === 'up' && was === 'down') { loadProjIndex(true); loadHistory(); loadRights(); }
    was = l.link;
  });
  setInterval(() => { if (!document.hidden) loadRights(); }, 60000);
}
// Thème ou langue changés dans la grande fenêtre
addEventListener('storage', (e) => { if (['blinkercode.theme', 'blinkercode.oled', 'blinkercode.lang'].includes(e.key)) location.reload(); });
boot();
