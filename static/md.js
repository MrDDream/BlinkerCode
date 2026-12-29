// Rendu Markdown (marked) nettoyé par DOMPurify : un README ne peut pas exécuter de script dans BlinkerCode.
import { CDN, loadScript } from './load.js';

let ctx = { base: '', dir: '' };

// Chemin relatif au fichier Markdown -> URL de téléchargement dans le projet (les URL absolues restent telles quelles)
const dec = (x) => { try { return decodeURIComponent(x); } catch (_) { return x; } };
function local(src) {
  if (!src || /^(https?:|data:|blob:|\/|#)/i.test(src)) return src;
  const parts = (ctx.dir ? `${ctx.dir}/${src}` : src).split(/[?#]/)[0].split('/');
  const out = [];
  for (const p of parts) { if (p === '..') out.pop(); else if (p && p !== '.') out.push(p); }
  return `${ctx.base}/download?inline=1&path=${encodeURIComponent(dec(out.join('/')))}`;
}
// Image servie par BlinkerCode lui-même. L'adresse est lue comme le navigateur la lira : « /\\ailleurs.com » ou « /<tabulation>/ailleurs.com »
// mènent à un autre site malgré leur début.
function own(src) {
  try { const u = new URL(src, location.href); return ['data:', 'blob:'].includes(u.protocol) || (src.startsWith('/') && u.origin === location.origin); } catch (_) { return false; }
}
let ready = null;

function libs() {
  if (!ready) {
    ready = Promise.all([loadScript(`${CDN}marked@18.4.4/lib/marked.umd.js`), loadScript(`${CDN}dompurify@3.5.2/dist/purify.min.js`)])
      .then(() => {
        window.DOMPurify.addHook('afterSanitizeAttributes', (node) => {
          if (node.tagName === 'A' && node.getAttribute('href')) {
            const href = node.getAttribute('href');
            if (!href.startsWith('#')) { node.setAttribute('target', '_blank'); node.setAttribute('rel', 'noopener noreferrer'); }
          }
          // Le titre d'un document est une partie de la page : un seul titre principal pour les lecteurs d'écran
          if (node.tagName === 'H1') { node.setAttribute('role', 'heading'); node.setAttribute('aria-level', '2'); }
          // Réponse d'une IA (pas un fichier du projet) : une image distante partirait la chercher sans rien demander, avec ce que
          // son adresse contient. Elle devient un lien.
          if (node.tagName === 'IMG' && !ctx.base && !own(node.getAttribute('src') || '')) {
            const a = document.createElement('a'), src = node.getAttribute('src') || '';
            node.removeAttribute('src');
            a.textContent = node.getAttribute('alt') || src;
            if (/^https?:/i.test(src)) { a.href = src; a.target = '_blank'; a.rel = 'noopener noreferrer'; }
            node.replaceWith(a);
            return;
          }
          // Images relatives (src, et srcset de <img> / <source>) : servies depuis le dossier du projet
          if ((node.tagName === 'IMG' || node.tagName === 'SOURCE') && ctx.base) {
            const src = node.getAttribute('src') || '';
            if (src) node.setAttribute('src', local(src));
            const set = node.getAttribute('srcset');
            if (set) node.setAttribute('srcset', set.split(',').map((part) => { const [u, ...rest] = part.trim().split(/\s+/); return [local(u), ...rest].join(' '); }).join(', '));
            if (node.tagName === 'IMG') node.setAttribute('loading', 'lazy');
          }
          // <picture> clair / sombre (README GitHub) : on suit le thème de BlinkerCode, pas celui du système
          if (node.tagName === 'SOURCE' && /prefers-color-scheme/i.test(node.getAttribute('media') || '')) {
            const want = /prefers-color-scheme:\s*dark/i.test(node.getAttribute('media')) ? 'dark' : 'light';
            node.setAttribute('media', document.documentElement.dataset.theme === want ? 'all' : 'not all');
          }
        });
      })
      .catch((e) => { ready = null; throw e; });
  }
  return ready;
}

/** Renvoie le HTML (sûr) du Markdown. `base` = /api/projects/<slug>, `path` = chemin du fichier. */
export async function renderMarkdown(text, { base = '', path = '' } = {}) {
  await libs();
  ctx = { base, dir: path.split('/').slice(0, -1).join('/') };
  const html = window.marked.parse(text || '', { gfm: true, breaks: false });
  // Ni attributs data-* (ils piloteraient les actions de l'appli), ni id/name bruts (ils masqueraient ses éléments)
  const remote = base ? [] : ['svg', 'math', 'picture', 'source', 'video', 'audio'];  // autres façons de charger une image
  return window.DOMPurify.sanitize(html, { FORBID_TAGS: ['style', 'form', 'input', 'button', ...remote], FORBID_ATTR: ['style', ...(base ? [] : ['srcset', 'background', 'poster'])],
    ALLOW_DATA_ATTR: false, SANITIZE_NAMED_PROPS: true });
}

export const isMarkdown = (path) => /\.(md|markdown|mdx)$/i.test(path || '');
