// Paramètres : cette application, puis ce qui se règle sur le serveur (les pages du web, sans leur titre).
import { t } from '../i18n.js';
import { $, ic } from './core.js';
import { pageHeader } from './common.js';
import { can } from './rights.js';
import { viewAccount } from './account.js';
import { viewDesk } from './desk-settings.js';
import { viewSettings } from './settings.js';

const TABS = () => [['#/parametres', t('Cette application'), 'monitor'], ['#/parametres/serveur', t('Serveur'), 'server'], ['#/compte/securite', t('Connexion'), 'shield'], ['#/compte/appareils', t('Appareils'), 'phone']];

function page(main, href, view) {
  if (!can('settings')) return view(main);
  main.classList.add('desk-admin');
  main.innerHTML = `${pageHeader(t('Paramètres'), '')}<nav class="desk-tabs" aria-label="${t('Paramètres')}">${TABS().map(([h, l, i]) => `<a href="${h}" ${h === href ? 'aria-current="page"' : ''}>${ic(i, 18, 2)}<span>${l}</span></a>`).join('')}</nav>
    <div id="desk-sub"><div class="skeleton"><span class="spin"></span></div></div>`;
  return view($('#desk-sub', main));
}
export const viewApp = (main) => page(main, '#/parametres', viewDesk);
export const viewServerSettings = (main) => page(main, '#/parametres/serveur', viewSettings);
export const viewMe = (main, tab) => page(main, `#/compte/${tab}`, (box) => viewAccount(box, tab));
