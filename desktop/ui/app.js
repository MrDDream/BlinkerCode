// BlinkerCode, client de bureau. Même code que l'interface web (static/), avec un autre cadre : voir tools/assemble.py.
import './ui/core.js';
import './ui/window.js';
import './ui/shell.js';
import './ui/router.js';
import { boot } from './ui/pair.js';
import { app, saveUrl } from './ui/desk.js';
import { fail, toast } from './ui/core.js';
import { t } from './i18n.js';

/** Fichier d'une conversation : enregistré par l'application dans le dossier Téléchargements. */
async function save(a) {
  const u = new URL(a.href, location.href), name = a.getAttribute('download') || a.querySelector('.ellipsis')?.textContent || t('fichier');
  a.setAttribute('aria-busy', 'true');
  try {
    const r = await saveUrl(u.pathname + u.search, name);
    toast(t('{name} est dans tes Téléchargements', { name: r.name }), false, { label: t('Ouvrir le dossier'), run: () => app('POST', 'reveal', { id: r.id }).catch(fail) });
  } catch (e) { fail(e); }
  a.removeAttribute('aria-busy');
}

// Un lien vers un site s'ouvre dans le navigateur, jamais dans la fenêtre de l'application
document.addEventListener('click', (e) => {
  const a = e.target.closest?.('a[href]');
  if (!a || (a.dataset.zoom && !e.ctrlKey)) return; // une image s'ouvre en grand (ui/common.js)
  const u = new URL(a.href, location.href);
  if (u.origin === location.origin && u.pathname.startsWith('/api/')) { e.preventDefault(); e.stopPropagation(); if (!a.hasAttribute('aria-busy')) save(a); return; }
  if (u.origin === location.origin && a.target !== '_blank') return;
  e.preventDefault();
  if (/^https?:$/.test(u.protocol) && u.origin !== location.origin) app('POST', 'browse', { url: u.href }).catch(() => {});
}, true);
// Même chose quand une page l'ouvre elle-même : la fenêtre n'en ouvre jamais d'autre
window.open = (url) => { const u = new URL(url, location.href); if (/^https?:$/.test(u.protocol) && u.origin !== location.origin) app('POST', 'browse', { url: u.href }).catch(() => {}); return null; };
// Un fichier lâché à côté d'une zone prévue ouvrirait le fichier à la place de l'application
for (const n of ['dragover', 'drop']) window.addEventListener(n, (e) => { if (!e.defaultPrevented) { e.preventDefault(); e.dataTransfer.dropEffect = 'none'; } });

boot();
