// BlinkerCode — interface web (JS natif, sans étape de build). Une page ou un sujet par fichier, dans ui/.
import './ui/core.js';
import './ui/shell.js';
import { route, start } from './ui/router.js';
import './ui/term.js';
import './ui/status.js';
import './ui/agents.js';
import './ui/login.js';
import './ui/direct.js';
import './ui/menus.js';
import './ui/launch.js';
import './ui/palette.js';
import './ui/common.js';
import './ui/home.js';
import './ui/projects.js';
import './ui/project.js';
import './ui/forges.js';
import './ui/new.js';
import './ui/sessions.js';
import './ui/skills.js';
import './ui/schedules.js';
import './ui/terminal.js';
import './ui/deployments.js';
import './ui/server.js';
import './ui/settings.js';
import './ui/account.js';
import './ui/pwa.js';

/* -------------------------------------------------------------------- départ */
window.addEventListener('hashchange', route);
(async () => {
  try {
    await start();
  } catch (_) { /* renderLogin déjà appelé sur 401 */ }
})();
