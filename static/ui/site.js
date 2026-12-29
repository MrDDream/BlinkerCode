// Site d'un projet : son serveur de développement, sa page isolée de BlinkerCode (voir blinkercode/preview.py), et « montrer un élément ».
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, ask, confirmBox, enc, fail, ic, isStale, onLeave, routeGen, setHTML, toast } from './core.js';
import { loadProjIndex, projIndex } from './shell.js';
import { menu } from './menus.js';
import { bind } from './router.js';

const SIZES = () => [['desktop', t('Ordinateur')], ['tablet', t('Tablette')], ['phone', t('Téléphone')]];
const keyOf = (slug) => `blinkercode.site.${slug}`;
const draftKey = (slug) => `blinkercode.draft.${slug}`;
/** Message préparé sur une autre page, à reprendre dans la conversation (une seule fois), avec ses fichiers déjà envoyés. */
export function setDraft(slug, text, files = []) {
  try { sessionStorage.setItem(draftKey(slug), JSON.stringify({ text, files })); } catch (_) { /* rien */ }
}
export function takeDraft(slug) {
  try { const v = JSON.parse(sessionStorage.getItem(draftKey(slug))); sessionStorage.removeItem(draftKey(slug)); return v || { text: '', files: [] }; } catch (_) { return { text: '', files: [] }; }
}

// Ce qui vient de la page est du texte quelconque : une ligne, sans caractères de contrôle, longueur limitée
const clean = (v, n) => String(v ?? '').replace(/[\p{Cc}\p{Cf}\u2028\u2029]+/gu, ' ').replaceAll('`', '´').trim().slice(0, n);
function elementText(d, path) {
  const part = (label, v) => (v ? `\n- ${label} : ${v}` : '');
  const code = (v) => (v ? `\`${v}\`` : '');
  return `${t('Élément montré dans l’aperçu du site :')}${part(t('Page'), code(clean(d.page, 200)))}${part(t('Élément'), code(clean(d.selector, 400)))}${part(t('Composant'), code(clean(d.component, 80)))}${part(t('Fichier'), code(clean(path ? String(d.file ?? '').replace(`${path}/`, '') : d.file, 300)))}${part(t('Texte'), clean(d.text, 200))}${part('HTML', code(clean(d.html, 400)))}`;
}
function remarkDialog(d, path) {
  return new Promise((done) => {
    const box = document.createElement('dialog'), info = elementText(d, path);
    box.className = 'startdlg';
    box.innerHTML = `<form method="dialog"><h2>${t('Que veux-tu changer ?')}</h2>
      <label class="field"><span>${t('Remarque')}</span><textarea name="text" rows="3" required placeholder="${t('Ex. : ce bouton est trop petit sur téléphone')}"></textarea></label>
      <details class="pv-sent"><summary>${t('Ce qui sera joint au message')}</summary><pre>${esc(info)}</pre></details>
      <div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-close>${t('Annuler')}</button><button class="btn primary" value="ok">${t('Ajouter au message')}</button></div></form>`;
    document.body.append(box);
    $('[data-close]', box).onclick = () => box.close('');
    box.addEventListener('close', () => { const v = $('textarea', box).value.trim(); box.remove(); done(box.returnValue === 'ok' && v ? `${v}\n\n${info}` : ''); });
    box.showModal();
    $('textarea', box).focus();
  });
}

/** Affiche le site dans `root`. `onRemark(texte)` reçoit la remarque prête ; renvoie de quoi tout arrêter. */
export async function mountSite(root, slug, { head = '', onRemark }) {
  const P = `/api/projects/${enc(slug)}/site`;
  let src = { here: [], others: [], folders: [], commands: [], server: null, error: '' }, now = null, url = '', frame = null, gone = false, timer = null;
  let live = false, version = '', aiming = false, wanted = false, tries = 0;
  root.innerHTML = `<header class="site-bar">${head}
      <button type="button" class="cchip" data-pv="src" aria-haspopup="menu"></button><span class="grow"></span>
      <button type="button" class="btn icon" data-pv="aim" aria-pressed="false" aria-label="${t('Montrer un élément à l’IA')}" title="${t('Montrer un élément à l’IA')}">${ic('aim', 20, 2)}</button>
      <div class="seg sm site-w" role="group" aria-label="${t('Largeur')}">${SIZES().map(([k, l], i) => `<button type="button" data-pv="size" data-w="${k}" aria-pressed="${!i}" aria-label="${l}" title="${l}">${ic(k, 18, 2)}</button>`).join('')}</div>
      <button type="button" class="btn icon" data-pv="reload" aria-label="${t('Recharger')}" title="${t('Recharger')}">${ic('refresh', 20, 2)}</button><button type="button" class="btn icon" data-pv="out" aria-label="${t('Ouvrir dans un onglet')}" title="${t('Ouvrir dans un onglet')}">${ic('external', 20, 2)}</button><button type="button" class="btn icon site-stop" data-pv="stop" aria-label="${t('Arrêter le site')}" title="${t('Arrêter le site')}" hidden>${ic('stop', 18, 2)}</button></header>
    <div class="site-view" data-w="desktop"></div>`;
  const view = $('.site-view', root), btn = (k) => $(`[data-pv=${k}]`, root);
  const all = () => [...src.here.map((x) => ({ port: x.port, name: `localhost:${x.port}` })), ...src.folders.map((f) => ({ folder: f, name: f === '.' ? t('Fichiers du projet') : t('Dossier {name}', { name: f }) })), ...src.others.map((x) => ({ port: x.port, name: `localhost:${x.port}`, other: true }))];
  const same = (a, b) => a && b && a.port === b.port && a.folder === b.folder;
  const post = (m) => frame?.contentWindow?.postMessage({ blinkercode: 1, ...m }, '*'); // origine opaque : « * » est la seule cible possible
  const aim = (on) => { aiming = on; btn('aim').setAttribute('aria-pressed', String(on)); post({ type: 'montrer', on }); if (on) frame?.focus(); };
  const empty = () => {
    const s = src.server, cmds = src.commands || [];
    const out = s?.output ? `<pre class="site-log">${esc(s.output)}</pre>` : '';
    if (s?.running) return `<b class="row nowrap" style="gap:10px"><span class="spin"></span>${t('Le site démarre…')}</b>${out}<div class="row" style="gap:8px"><button type="button" class="btn" data-pv="stop">${t('Arrêter le site')}</button><a class="btn ghost" href="#/terminal">${t('Terminal')}</a></div>`;
    return `${src.error ? `<span class="c-err">${esc(src.error)}</span>` : ''}${s ? `<b>${t('Le site s’est arrêté')}</b>${out}` : `<b>${t('Aucun site en marche dans ce projet')}</b>`}
      ${cmds.length ? `<button type="button" class="btn primary site-go" data-pv="start" data-cmd="${esc(cmds[0])}">${ic('play', 18, 2)}${t('Lancer le site')}</button><code class="small muted">${esc(cmds[0])}</code>` : `<span class="muted">${t('BlinkerCode n’a pas trouvé comment le lancer : indique la commande.')}</span>`}
      <div class="row" style="gap:8px;justify-content:center"><button type="button" class="btn ${cmds.length ? 'ghost' : 'primary'}" data-pv="cmd" aria-haspopup="menu">${cmds.length ? t('Autre commande') : t('Indiquer la commande')}</button><button type="button" class="btn ghost" data-pv="again">${t('Chercher à nouveau')}</button></div>`;
  };
  const draw = () => {
    setHTML(btn('src'), `${ic(now?.folder ? 'folder' : 'globe', 18, 2)}<span class="ellipsis">${esc(now?.name || t('Choisir'))}</span>${ic('chevronDown', 16, 2)}`);
    for (const k of ['reload', 'out', 'aim']) btn(k).disabled = !url;
    $('header [data-pv=stop]', root).hidden = !src.server?.running;
    if (!url) setHTML(view, `<div class="empty stack">${empty()}</div>`);
  };
  const close = () => { now = null; url = ''; frame = null; view._h = null; view.replaceChildren(); };
  const show = async (x, quiet) => {
    try {
      const r = await api('POST', P, x.folder ? { folder: x.folder } : { port: x.port });
      if (gone) return false;
      now = x; url = r.url; live = false; version = ''; aiming = false; tries = 0;
      btn('aim').setAttribute('aria-pressed', 'false');
      try { localStorage.setItem(keyOf(slug), JSON.stringify({ port: x.port, folder: x.folder })); } catch (_) { /* rien */ }
      frame = document.createElement('iframe');
      // Sans « allow-same-origin » : la page affichée ne peut ni lire ni commander BlinkerCode
      frame.setAttribute('sandbox', 'allow-scripts allow-forms allow-popups allow-modals allow-downloads');
      frame.referrerPolicy = 'no-referrer';
      frame.title = t('Site du projet');
      frame.src = url;
      view._h = null;
      view.replaceChildren(frame);
      draw();
      return true;
    } catch (e) { if (!quiet) fail(e); if (!gone) draw(); return false; }
  };
  const look = async () => { try { const r = await api('GET', P); if (!gone) src = r; } catch (e) { if (!gone) fail(e); } };
  // Le serveur lancé d'ici d'abord, puis le dernier affiché, puis ce qui se présente. Des fichiers seuls : seulement si le projet
  // n'a pas de serveur à lancer (la page de départ d'une appli Vite ne marche pas sans lui)
  const auto = async (fresh) => {
    let last = null;
    try { last = JSON.parse(localStorage.getItem(keyOf(slug))); } catch (_) { /* rien */ }
    const list = all(), mine = src.server?.running ? (src.server.ports || []).map((p) => list.find((x) => x.port === p)).find(Boolean) : null;
    const x = mine || (fresh ? list.find((y) => y.port && !y.other) : list.find((y) => same(y, last || {})) || list.find((y) => y.port && !y.other) || (src.commands?.length ? null : list.find((y) => y.folder)));
    if (!x || !await show(x, fresh)) draw();
  };
  // Pendant le démarrage : on regarde chaque seconde si le site répond
  const wait = () => {
    clearTimeout(timer);
    if (gone || !wanted) return;
    timer = setTimeout(async () => {
      await look();
      if (gone || !wanted) return;
      if (src.server?.running) await auto(true);
      if (url || !src.server?.running) { wanted = false; draw(); } else wait();
    }, ++tries > 60 ? 4000 : 1000);
  };
  const start = async (cmd) => {
    try { const s = await api('POST', `${P}/server`, { cmd }); if (gone) return; src.server = s; close(); wanted = true; tries = 0; draw(); wait(); } catch (e) { fail(e); }
  };
  const askCmd = async () => {
    const cmd = await ask({ title: t('Lancer le site'), label: t('Commande, dans le dossier du projet'), value: src.commands?.[0] || '', placeholder: 'npm run dev', okLabel: t('Lancer') });
    if (cmd?.trim()) start(cmd.trim());
  };
  const acts = {
    src: async (el) => {
      await look();
      if (gone) return;
      menu(el, [...all().map((x) => ({ label: x.other ? t('{name} (autre dossier)', { name: x.name }) : x.name, icon: x.folder ? 'folder' : 'globe', checked: !!same(x, now), run: () => show(x) })),
        src.server?.running ? null : { label: t('Lancer le site'), icon: 'play', run: () => (src.commands?.length ? start(src.commands[0]) : askCmd()) },
        { label: t('Chercher à nouveau'), icon: 'refresh', run: async () => { await look(); if (!url && !gone) auto(); } }]);
    },
    size: (el) => { view.dataset.w = el.dataset.w; for (const b of $$('[data-pv=size]', root)) b.setAttribute('aria-pressed', String(b === el)); },
    reload: () => now && show(now),
    out: () => url && window.open(url, '_blank', 'noopener'),
    again: async () => { await look(); if (!gone) auto(); },
    start: (el) => start(el.dataset.cmd),
    cmd: (el) => { const more = (src.commands || []).slice(1); if (more.length) menu(el, [...more.map((c) => ({ label: c, icon: 'play', run: () => start(c) })), { label: t('Taper une commande…'), icon: 'term', run: askCmd }]); else askCmd(); },
    stop: async () => {
      if (!await confirmBox(t('Arrêter le site ?'), t('Son serveur de développement s’arrête. Tu pourras le relancer ici.'), t('Arrêter'))) return;
      wanted = false;
      try { await api('DELETE', `${P}/server`); toast(t('Site arrêté')); } catch (e) { fail(e); }
      await look();
      if (!gone) { close(); draw(); }
    },
    aim: () => aim(!aiming),
  };
  const onClick = (e) => { const el = e.target.closest('[data-pv]'); if (el && root.contains(el) && !el.disabled) { e.stopPropagation(); acts[el.dataset.pv](el); } };
  const onMessage = async (e) => {
    if (!frame || e.source !== frame.contentWindow || e.data?.blinkercode !== 1) return;
    const m = e.data;
    if (m.type === 'direct') live = true;               // la page se met à jour seule (Vite, Next…)
    else if (m.type === 'page') { if (aiming) aim(false); }
    else if (m.type === 'annule') aim(false);
    else if (m.type === 'element' && aiming) {           // seulement si tu viens de le demander
      aim(false);
      const text = await remarkDialog(m, src.path);
      if (text && !gone) onRemark(text);
    }
  };
  root.addEventListener('click', onClick);
  addEventListener('message', onMessage);
  // Sans mise à jour automatique : rechargée quand un fichier change
  let busy = false;
  const tick = setInterval(async () => {
    if (!url || live || busy || document.hidden || aiming || document.querySelector('dialog[open]')) return;
    busy = true;
    try {
      const at = url, v = (await api('GET', `${P}/version${now.folder ? `?folder=${enc(now.folder)}` : ''}`)).version;
      if (!gone && at === url) { if (version && v !== version) post({ type: 'recharger' }); version = v; }
    } catch (_) { /* au prochain passage */ }
    busy = false;
  }, 2500);
  draw();
  await look();
  if (!gone) { await auto(); if (!url && src.server?.running) { wanted = true; wait(); } }
  return () => { gone = true; clearTimeout(timer); clearInterval(tick); removeEventListener('message', onMessage); root.removeEventListener('click', onClick); };
}

export async function viewSite(main, slug) {
  const gen = routeGen;
  await loadProjIndex();
  if (isStale(gen)) return;
  main.innerHTML = '<div class="sitep"></div>';
  bind(main, {});
  let left = false, stop = null;
  onLeave(() => { left = true; stop?.(); });
  const back = t('Retour au projet');
  const end = await mountSite($('.sitep', main), slug, {
    head: `<a class="btn icon" href="#/projets/${enc(slug)}" aria-label="${back}" title="${back}"><span class="flipx">${ic('chevron', 20, 2)}</span></a><h1 class="ellipsis">${esc(projIndex.get(slug)?.name || slug)}</h1>`,
    onRemark: (text) => { setDraft(slug, text); location.hash = `#/projets/${enc(slug)}/claude`; },
  });
  if (left) end(); else stop = end;
}
