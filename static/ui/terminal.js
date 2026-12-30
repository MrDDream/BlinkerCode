// Page Terminal.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, api, confirmBox, enc, every, fail, ic, isStale, onLeave, routeGen, setHTML, toast } from './core.js';
import { mountTerminal, TERM_FONT } from './term.js';
import { AGENT_IDS } from './names.js';
import { agentId, agentOn, agentShort, isOther, loadAgents } from './agents.js';
import { bind } from './router.js';
import { copyText, menu } from './menus.js';
import { pageHeader } from './common.js';

/* ------------------------------------------------------------------ terminal */
export async function viewTerminal(main) {
  const rgen = routeGen;
  const [projects] = await Promise.all([api('GET', '/api/projects').catch(() => []), loadAgents()]);
  if (isStale(rgen)) return;
  let list = [], current = null, dispose = null, gen = 0, left = false;
  try { current = localStorage.getItem('blinkercode.term') || null; } catch (_) { /* rien */ }
  main.innerHTML = `${pageHeader(t('Terminal'), t('Sessions tmux persistantes : ferme la page, elles continuent de tourner.'))}
    <section class="twin" id="twin" aria-label="${t('Terminal')}">
      <div class="twin-bar">
        <div class="ttabs" role="group" aria-label="${t('Sessions ouvertes')}" id="ttabs"></div>
        <button type="button" class="twin-btn" data-act="new" aria-haspopup="menu" aria-label="${t('Nouveau terminal')}" title="${t('Nouveau terminal')}">${ic('plus', 18, 2)}</button>
        <span class="grow"></span>
        <button type="button" class="twin-btn" data-act="font" data-d="-1" aria-label="A− · ${t('Texte plus petit')}" title="${t('Texte plus petit')}">A−</button>
        <span class="twin-size" id="tfont"></span>
        <button type="button" class="twin-btn" data-act="font" data-d="1" aria-label="A+ · ${t('Texte plus grand')}" title="${t('Texte plus grand')}">A+</button>
        <button type="button" class="twin-btn" data-act="attach" aria-label="${t('Copier la commande pour s’attacher en SSH')}" title="${t('Copier la commande pour s’attacher en SSH')}">${ic('copy', 16, 2)}</button>
        <button type="button" class="twin-btn" data-act="full" aria-label="${t('Plein écran')}" title="${t('Plein écran')}">${ic('external', 16, 2)}</button>
      </div>
      <div class="termbox twin-body" id="termbox"></div>
    </section>`;
  $('#tfont').textContent = TERM_FONT();
  const pname = (slug) => projects.find((p) => p.slug === slug)?.name || slug;
  const claudeLogo = '<img class="tlogo" src="/logos/claude.svg" alt="" width="16" height="16">';
  const otherLogo = (a) => `<img class="tlogo alogo-${agentId(a)}" src="/logos/${agentId(a)}.svg" alt="" width="16" height="16">`;
  const pIcon = (slug) => { const p = projects.find((x) => x.slug === slug); return p?.icon ? `<img class="tlogo" src="/api/projects/${enc(slug)}/icon?v=${p.icon}" alt="" width="16" height="16">` : ic('folder', 16, 2); };
  const label = (x) => {
    if (x.kind === 'repo') return { icon: x.claude ? (isOther(x.agent) ? otherLogo(x.agent) : claudeLogo) : pIcon(x.slug), text: pname(x.slug), sub: x.claude ? agentShort(x.agent) : 'shell' };
    if (x.kind === 'remote') return { icon: claudeLogo, text: pname(x.slug), sub: 'Remote Control' };
    const n = x.name.match(/-(\d+)$/)?.[1];
    const base = x.name.startsWith('blinkercode-serveur') ? t('Serveur') : x.slug ? pname(x.slug) : x.name;
    return { icon: x.slug ? pIcon(x.slug) : ic('server', 16, 2), text: base, sub: n ? `#${n}` : (x.name.startsWith('blinkercode-') ? '' : x.name) };
  };
  const draw = () => {
    setHTML($('#ttabs'), list.length ? list.map((tm) => {
      const l = label(tm);
      return `<div class="ttab${tm.name === current ? ' on' : ''}" title="${t('Session tmux « {name} »', { name: esc(tm.name) })} · ${esc(tm.path)}">
        <button type="button" class="go" aria-pressed="${tm.name === current}" data-act="pick" data-n="${esc(tm.name)}">${l.icon}${esc(l.text)}${l.sub ? `<span class="sub">${esc(l.sub)}</span>` : ''}</button>
        <button type="button" class="x" data-act="close" data-n="${esc(tm.name)}" aria-label="${t('Fermer {name}', { name: esc(l.text) })}">${ic('x', 16, 2)}</button></div>`;
    }).join('') : `<span class="twin-empty">${t('Aucune session')}</span>`);
  };
  const load = async () => {
    try { list = await api('GET', '/api/terminals'); } catch (_) { return; }
    if (!left) draw();
  };
  const remember = (n) => { current = n; try { localStorage.setItem('blinkercode.term', n); } catch (_) { /* rien */ } };
  const open = async (opts) => {
    const g = ++gen;
    if (dispose) { dispose(); dispose = null; }
    const d = await mountTerminal($('#termbox'), opts.target, opts.slug || null, {
      name: opts.name || null, agent: opts.agent || null,
      onOpen: (r) => { if (g === gen) { remember(r.name); load(); } },
    });
    if (left || g !== gen) d(); else dispose = d;
  };
  const showEmpty = () => {
    if (dispose) { dispose(); dispose = null; }
    gen++;
    current = null;
    $('#termbox').innerHTML = `<div class="empty stack" style="align-items:center;justify-content:center;gap:14px;height:100%;color:#A9B4B0">${t('Aucun terminal ouvert.')}<button class="btn primary" data-act="new-server">${ic('plus', 18, 2)}${t('Ouvrir un shell sur le serveur')}</button></div>`;
    draw();
  };
  const newMenu = (anchor) => menu(anchor, [
    { label: t('Shell sur le serveur (~)'), icon: 'server', run: () => open({ target: 'new' }) },
    ...projects.map((p) => ({ label: t('Shell dans {name}', { name: p.name }), icon: 'folder', run: () => open({ target: 'new', slug: p.slug }) })),
    ...projects.map((p) => ({ label: t('Claude dans {name}', { name: p.name }), icon: 'spark', run: () => open({ target: 'repo', slug: p.slug }) })),
    ...AGENT_IDS.filter((a) => isOther(a) && agentOn(a)).flatMap((a) => projects.map((p) => ({ label: t('{agent} dans {name}', { agent: agentShort(a), name: p.name }), icon: 'term', run: () => open({ target: 'repo', slug: p.slug, agent: a }) }))),
  ]);
  bind(main, {
    pick: (el) => { if (el.dataset.n !== current) { remember(el.dataset.n); draw(); open({ target: 'session', name: el.dataset.n }); } },
    close: async (el) => {
      const n = el.dataset.n, tm = list.find((x) => x.name === n);
      if (!await confirmBox(t('Fermer le terminal « {name} » ?', { name: n }), tm?.claude ? (isOther(tm.agent) ? t('{agent} tourne dans cette session : il sera arrêté.', { agent: agentShort(tm.agent) }) : t('Claude tourne dans cette session : il sera arrêté.')) : t('Les programmes qui tournent dedans seront arrêtés.'), t('Fermer'))) return;
      if (n === current) { if (dispose) { dispose(); dispose = null; } gen++; }
      try { await api('DELETE', `/api/terminals/${enc(n)}`); toast(t('Terminal fermé')); } catch (e) { fail(e); }
      await load();
      if (n === current) {
        const next = list[0];
        if (next) { remember(next.name); draw(); open({ target: 'session', name: next.name }); } else showEmpty();
      }
    },
    new: (el) => newMenu(el),
    'new-server': () => open({ target: 'new' }),
    font: (el) => {
      const n = Math.min(22, Math.max(10, TERM_FONT() + +el.dataset.d));
      try { localStorage.setItem('blinkercode.termFont', n); } catch (_) { /* rien */ }
      $('#tfont').textContent = n;
      dispose?.setFont?.(n);
    },
    attach: () => { if (current) copyText(`tmux -S ~/.config/blinkercode/tmux.sock attach -t ${current}`, t('Commande copiée : à lancer en SSH sur le serveur')); },
    full: () => {
      const w = $('#twin');
      if (document.fullscreenElement) document.exitFullscreen?.(); else w.requestFullscreen?.().catch(() => toast(t('Plein écran indisponible'), true));
    },
  });
  onLeave(() => { left = true; gen++; if (dispose) dispose(); });
  await load();
  if (left) return;
  if (current && list.some((x) => x.name === current)) open({ target: 'session', name: current });
  else if (list.length) { const first = list.find((x) => x.kind === 'shell') || list[0]; remember(first.name); draw(); open({ target: 'session', name: first.name }); }
  else open({ target: 'server' });
  every(10000, load);
}
