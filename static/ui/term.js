// Terminal dans la page (xterm).
import { CDN, loadScript, loadStyle } from '../load.js';
import { t } from '../i18n.js';
import { api } from './core.js';

/* -------------------------------------------------------------- terminal */
export const TERM_FONT = () => { try { return Math.min(22, Math.max(10, +localStorage.getItem('blinkercode.termFont') || 13)); } catch (_) { return 13; } };
export async function mountTerminal(box, target, slug, { name = null, onOpen = null, onEnter = null, branch = null, agent = null } = {}) {
  loadStyle(CDN + '@xterm/xterm@6.0.0/css/xterm.css');
  await loadScript(CDN + '@xterm/xterm@6.0.0/lib/xterm.js');
  await loadScript(CDN + '@xterm/addon-fit@0.11.0/lib/addon-fit.js');
  // Police chargée avant de mesurer les cellules (au plus 1,5 s d'attente)
  try {
    await Promise.race([Promise.all([document.fonts.load("13px 'Roboto Mono'"), document.fonts.load("13px 'Symbols Nerd Font Mono'", '\ue0b0')]),
      new Promise((r) => setTimeout(r, 2500))]);
  } catch (_) { /* police de secours */ }
  box.innerHTML = '';
  const term = new window.Terminal({
    // Symboles Powerline / Nerd Font (thèmes zsh agnoster, powerlevel10k, starship…) en secours de Roboto Mono
    fontFamily: "'Roboto Mono', 'Symbols Nerd Font Mono', ui-monospace, monospace", fontSize: TERM_FONT(), cursorBlink: true, scrollback: 5000,
    // Liens OSC 8 du terminal : seulement http(s), dans un nouvel onglet (jamais d'autre schéma)
    linkHandler: { activate: (e, uri) => { if (/^https?:\/\//i.test(uri)) window.open(uri, '_blank', 'noopener'); }, allowNonHttpProtocols: false },
    theme: { background: '#0E1513', foreground: '#DDE4E1', cursor: getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#8AA4FF', selectionBackground: '#2F3647',
      green: '#7BE3A3', yellow: '#F2B84B', red: '#F07A6A', blue: '#8AA4FF', magenta: '#C79BFF', cyan: '#5BD6B0',
      scrollbarSliderBackground: '#33403C', scrollbarSliderHoverBackground: '#46554F', scrollbarSliderActiveBackground: '#5A6B64', overviewRulerBorder: '#0E1513' },
    overviewRuler: { width: 8 },  // largeur de la barre de défilement
  });
  const fit = new window.FitAddon.FitAddon();
  term.loadAddon(fit);
  term.open(box);
  try { fit.fit(); } catch (_) { /* boîte encore cachée */ }
  const note = (text, color = 90) => term.write(`\r\n\x1b[${color}m${text}\x1b[0m\r\n`);
  let dead = false, gone = false, retry = null;
  let id, es;
  const open = async () => {
    const r = await api('POST', '/api/term', { target, slug, name, branch, ...(agent ? { agent } : {}), cols: term.cols, rows: term.rows });
    if (gone) { api('DELETE', `/api/term/${r.id}`).catch(() => {}); return r; }
    id = r.id;
    if (r.name) { target = 'session'; name = r.name; }  // ensuite : la même session, jamais une nouvelle
    es = new EventSource(`/api/term/${id}/stream`);
    es.onmessage = (ev) => term.write(Uint8Array.from(atob(ev.data), (c) => c.charCodeAt(0)));
    es.addEventListener('exit', () => { es.close(); dead = true; note(t('[terminal fermé]')); onEnter?.(); });
    // Le serveur a redémarré : il ne connaît plus ce terminal, mais la session tmux continue. On s'y rattache.
    es.onerror = () => { if (es.readyState === EventSource.CLOSED && !dead) { dead = true; note(t('[connexion perdue, nouvel essai…]'), 33); again(0); } };
    return r;
  };
  const again = (n) => {
    retry = setTimeout(async () => {
      if (gone) return;
      try { await open(); dead = false; term.reset(); refit(); } catch (e) {
        if (e.status === 401) return;
        if (n < 40 && e.status !== 404) again(n + 1); else note(t('[terminal fermé]'));
      }
    }, Math.min(8000, 1500 + n * 500));
  };
  try {
    const r = await open();
    if (onOpen) onOpen(r);
  } catch (e) {
    term.write(`\x1b[31m${e.message}\x1b[0m\r\n`);
    return () => term.dispose();
  }
  let queue = Promise.resolve(), buf = '', timer = null;
  term.onData((d) => {
    if (dead) return;
    buf += d;
    if (onEnter && /[\r\x03\x04]/.test(d)) onEnter(); // de quoi quitter le programme : la page va voir s'il tourne encore
    if (!timer) timer = setTimeout(() => {
      const data = buf; buf = ''; timer = null;
      queue = queue.then(() => api('POST', `/api/term/${id}/input`, { data }).catch(() => {}));
    }, 4);
  });
  let lastSize = '';
  const ro = new ResizeObserver(() => {
    try { fit.fit(); } catch (_) { return; }
    const s = `${term.cols}x${term.rows}`;
    if (s !== lastSize && !dead) { lastSize = s; api('POST', `/api/term/${id}/resize`, { cols: term.cols, rows: term.rows }).catch(() => {}); }
  });
  ro.observe(box);
  // La police (Roboto Mono) peut arriver après l'ouverture : on recalcule la taille quand elle est là,
  // sinon la dernière ligne (barre de tmux) déborde du cadre.
  const refit = () => { if (dead) return; try { fit.fit(); } catch (_) { return; } const sz = `${term.cols}x${term.rows}`; if (sz !== lastSize) { lastSize = sz; api('POST', `/api/term/${id}/resize`, { cols: term.cols, rows: term.rows }).catch(() => {}); } };
  setTimeout(refit, 400);
  term.focus();
  const cleanup = () => {
    gone = true; clearTimeout(retry);
    ro.disconnect(); es.close(); term.dispose();
    api('DELETE', `/api/term/${id}`).catch(() => {});
  };
  // Réglages à chaud depuis la page Terminal
  cleanup.setFont = (n) => { term.options.fontSize = n; refit(); };
  cleanup.focus = () => term.focus();
  return cleanup;
}
