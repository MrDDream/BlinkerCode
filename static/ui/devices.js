// Appareils reliés : une seule liste, chacun avec l'icône de sa sorte et ses droits. Page « Mon compte › Appareils ».
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, ask, confirmBox, enc, fail, ic, toast } from './core.js';
import { copyText, drawQr, menu } from './menus.js';
import { confirmFields, formDialog } from './dialogs.js';

const PHONE = ['files', 'preview'];
export const RIGHT_ICON = { files: 'file', preview: 'eye', edit: 'code', deploy: 'upload', terminal: 'term', settings: 'sliders' };
// Fonction : textes traduits à l'affichage
export const RIGHTS = () => ({
  files: [t('Lire les fichiers'), t('Parcourir et lire les fichiers des projets. Les fichiers de secrets (.env, clés) restent fermés.')],
  preview: [t('Aperçu des sites'), t('Afficher le site d’un projet, le lancer et l’arrêter.')],
  edit: [t('Modifier les projets'), t('Fichiers, Git, branches, création et suppression de projets.')],
  deploy: [t('Déploiements complets'), t('Variables, domaines, arrêt et suppression. Sans ce droit : suivre et relancer seulement.')],
  terminal: [t('Terminal'), t('Lancer n’importe quelle commande sur le serveur.')],
  settings: [t('Réglages du serveur'), t('Tout régler : mot de passe, double authentification, comptes, mises à jour et droits des appareils.')],
});
const boxes = (keys, on) => `<div class="stack rights" style="gap:0">${keys.map((k) => { const [l, h] = RIGHTS()[k]; return `<label class="check">${ic(RIGHT_ICON[k], 20, 2)}<span><b>${l}</b><small>${h}</small></span><input type="checkbox" role="switch" class="switch" name="r-${k}" ${on.includes(k) ? 'checked' : ''}></label>`; }).join('')}</div>`;
const chosen = (box) => $$('[name^="r-"]', box).filter((x) => x.checked).map((x) => x.name.slice(2));

/* Dessine la liste dans `box` ; `totp` : la double authentification est-elle active ? `toMobile` ouvre les réglages de l'accès mobile. Renvoie { acts, load } */
export function mountDevices(box, totp, toMobile) {
  let dev = null, desk = null, me = '', pairing = null; // pairing : { link, desk } ; me : l'appareil où l'on est, si c'en est un
  const pass = (f) => ({ password: f.password.value, code: f.code?.value });
  const code = (d) => `<span class="mono dev-code">${esc(d.code.slice(0, 3))} ${esc(d.code.slice(3))}</span>`;
  const kindIcon = (kind) => ic(kind === 'pc' ? 'monitor' : 'phone', 24, 1.8);
  const waiting = (d) => `<div class="notice warn stack" style="gap:10px" data-wait="${esc(d.id)}"><b class="row" style="gap:8px">${kindIcon(d.kind)}${t('{name} demande l’accès', { name: esc(d.name) })}</b>
    <span>${d.kind === 'pc' ? t('{model}, depuis {ip}. Compare ce code avec celui affiché sur le PC :', { model: esc(d.model || 'PC'), ip: esc(d.ip) }) : t('{model}, depuis {ip}. Compare ce code avec celui affiché sur le téléphone :', { model: esc(d.model || 'Android'), ip: esc(d.ip) })}</span>
    ${code(d)}${d.desk ? `<span class="small">${t('Droits demandés : {rights}', { rights: d.rights.map((r) => RIGHTS()[r][0]).join(', ') })}</span>` : boxes(PHONE, [])}
    <div class="row" style="gap:8px"><button type="button" class="btn" data-act="dev-refuse" data-id="${esc(d.id)}">${t('Refuser')}</button><button type="button" class="btn primary" data-act="dev-ok" data-id="${esc(d.id)}">${t('Le code est identique : valider')}</button></div></div>`;
  const tool = (d, act, icon, label) => `<button type="button" class="btn icon" data-act="${act}" data-id="${esc(d.id)}" data-name="${esc(d.name)}" aria-label="${esc(`${label} · ${d.name}`)}" title="${label}">${ic(icon, 20, 2)}</button>`;
  const row = (d) => `<li class="dev-row" data-kind="${d.kind}"><span class="dev-ic" role="img" aria-label="${d.kind === 'pc' ? t('Ordinateur') : t('Téléphone')}">${kindIcon(d.kind)}</span>
    <span class="two"><span class="dev-n"><span class="ellipsis">${esc(d.name)}</span>${d.id === me ? `<span class="pill sm">${t('Ce PC')}</span>` : ''}</span><span class="sub">${esc(d.model || (d.kind === 'pc' ? 'PC' : 'Android'))} · ${d.seen ? t('vu {when} depuis {ip}', { when: ago(d.seen), ip: esc(d.ip) }) : t('jamais connecté')}</span></span>
    <span class="dev-r" role="img" aria-label="${d.rights.length ? t('Droits : {rights}', { rights: d.rights.map((r) => RIGHTS()[r][0]).join(', ') }) : t('Aucun droit en plus')}">${d.rights.map((r) => `<span title="${RIGHTS()[r][0]}">${ic(RIGHT_ICON[r], 16, 2)}</span>`).join('')}</span>
    <span class="dev-do">${tool(d, 'dev-rights', 'shield', t('Droits'))}${tool(d, 'dev-name', 'edit', t('Renommer'))}${tool(d, 'dev-revoke', 'trash', t('Retirer'))}</span></li>`;
  const cancel = `<button type="button" class="btn ghost" data-act="dev-cancel">${t('Annuler')}</button>`;
  const pcLink = () => `<div class="notice stack" style="gap:10px"><b>${t('Colle ce lien dans BlinkerCode, sur ton PC')}</b><span class="small">${t('Il est valable 5 minutes et ne sert qu’une fois. Ne l’envoie à personne : il donne la main sur ton serveur.')}</span>
    <div class="pathbox">${esc(`${pairing.link.slice(0, 60)}…`)}</div><div class="row" style="gap:8px"><button type="button" class="btn primary" data-act="dev-copy">${ic('copy', 18, 2)}${t('Copier le lien')}</button>${cancel}</div></div>`;
  const phoneLink = () => `<div class="tfa-setup"><div class="qr" id="dev-qr" role="img" aria-label="${t('QR code à scanner avec le téléphone')}"></div>
    <div class="stack" style="gap:12px;min-width:0"><p class="small" style="margin:0">${t('Installe l’application, puis scanne ce code avec l’appareil photo du téléphone. Il est valable 5 minutes et ne sert qu’une fois.')}</p>
      ${/Android/i.test(navigator.userAgent) ? `<p class="small muted" style="margin:0">${t('L’application est sur ce téléphone ? Pas besoin de scanner :')}</p><div class="row"><a class="btn primary" href="${esc(pairing.link)}">${ic('phone', 18, 2)}${t('Ouvrir dans l’application')}</a></div>` : ''}
      <div class="row" style="gap:8px"><button type="button" class="btn" data-act="dev-copy">${ic('copy', 18, 2)}${t('Copier le lien')}</button>${cancel}</div></div></div>`;
  const draw = () => {
    if (!box.isConnected || !dev || !desk) return;
    if (pairing && !dev.pairing) pairing = null;
    const list = dev.devices.filter((d) => d.status === 'active').sort((a, b) => (b.kind === 'pc') - (a.kind === 'pc') || a.name.localeCompare(b.name));
    box.innerHTML = `<section class="card form-section"><div class="card-head"><h2>${t('Appareils')}</h2><span class="row nowrap" style="gap:4px">${desk.enabled ? `<button type="button" class="btn icon" data-act="desk-more" aria-haspopup="menu" aria-label="${t('Administration depuis un PC')}" title="${t('Administration depuis un PC')}">${ic('sliders', 20, 2)}</button>` : ''}${pairing ? '' : `<button type="button" class="btn primary" data-act="dev-add" aria-haspopup="menu">${ic('plus', 18, 2)}${t('Ajouter')}</button>`}</span></div>
        ${desk.error ? `<div class="notice warn">${esc(desk.error)}</div>` : ''}
        ${dev.devices.filter((d) => d.status === 'pending').map(waiting).join('')}${pairing ? (pairing.desk ? pcLink() : phoneLink()) : ''}
        ${list.length ? `<ul class="dev-list">${list.map(row).join('')}</ul>` : pairing || dev.devices.length ? '' : `<div class="empty">${t('Aucun appareil relié. Ajoute ton PC ou ton téléphone.')}</div>`}</section>`;
    if (pairing && !pairing.desk) drawQr($('#dev-qr', box), pairing.link);
  };
  const same = (a, b) => a && JSON.stringify({ ...a, pairing: !!a.pairing }) === JSON.stringify({ ...b, pairing: !!b.pairing });
  const load = async () => {
    try {
      const [n, k, here] = await Promise.all([api('GET', '/api/devices'), api('GET', '/api/desk'), me ? { id: me } : api('GET', '/api/device').catch(() => ({ id: '' }))]);
      if (same(dev, n) && JSON.stringify(k) === JSON.stringify(desk)) return;
      dev = n; desk = k; me = here.id; draw();
    } catch (_) { /* prochain passage */ }
  };
  const act = async (method, path, body) => { try { dev = await api(method, path, body); draw(); } catch (e) { fail(e); } };
  const one = (id) => dev.devices.find((d) => d.id === id);
  const addPc = () => formDialog(`<h2 class="row" style="gap:10px">${kindIcon('pc')}${t('Ajouter un PC')}</h2><p class="hint">${t('L’application pour Windows, par ton réseau local ou ton VPN. Choisis ce que ce PC pourra faire ; tu pourras le changer ensuite.')} <a href="https://github.com/MrDDream/BlinkerCode/releases/latest" target="_blank" rel="noopener">${t('Télécharger l’application pour Windows')}</a></p>${boxes(Object.keys(RIGHTS()), Object.keys(RIGHTS()))}${confirmFields(totp())}`, async (f) => {
    const r = await api('POST', '/api/desk/pair', { rights: chosen(f), start: true, ...pass(f) });
    pairing = { link: r.link, desk: true };
    [dev, desk] = await Promise.all([api('GET', '/api/devices'), api('GET', '/api/desk')]);
    draw();
  }, t('Créer le lien'));
  const addPhone = async () => {
    if (!dev.enabled) { if (await confirmBox(t('Activer d’abord l’accès mobile'), t('L’accès mobile est désactivé sur ce serveur.'), t('Ouvrir les paramètres'))) toMobile(); return; }
    try { pairing = { ...await api('POST', '/api/devices/pair', {}), desk: false }; dev = await api('GET', '/api/devices'); draw(); } catch (e) { fail(e); }
  };
  const deskSet = () => formDialog(`<h2>${t('Administration depuis un PC')}</h2><p class="hint">${t('Une entrée chiffrée, sur le même port que cette page : rien de plus à ouvrir. Elle répond seulement à ton réseau local et à ton VPN.')}</p>
      <label class="field"><span>${t('Adresses du serveur (facultatif)')}</span><input name="hosts" class="mono" value="${esc(desk.hosts.join(', '))}" placeholder="192.168.1.10"><span class="hint">${t('Vide : trouvées toutes seules.')}</span></label>${confirmFields(totp())}`, async (f) => {
    desk = await api('PUT', '/api/desk', { enabled: true, hosts: f.hosts.value.split(/[\s,]+/).filter(Boolean), ...pass(f) }); draw(); toast(t('Enregistré'));
  });
  const deskOff = () => formDialog(`<h2>${t('Désactiver l’administration depuis un PC ?')}</h2><p class="hint">${t('Les PC reliés gardent leur place dans la liste, mais n’administrent plus le serveur.')}</p>${confirmFields(totp())}`, async (f) => {
    desk = await api('PUT', '/api/desk', { enabled: false, ...pass(f) }); draw();
  }, t('Désactiver'));
  return { load, acts: {
    'dev-add': (el) => menu(el, [{ label: t('Un PC'), icon: 'monitor', run: addPc }, { label: t('Un téléphone'), icon: 'phone', run: addPhone }]),
    'desk-more': (el) => menu(el, [{ label: t('Adresses du serveur…'), icon: 'globe', run: deskSet }, { label: t('Désactiver l’administration depuis un PC…'), icon: 'x', danger: true, run: deskOff }]),
    'dev-cancel': async () => { pairing = null; try { await api('DELETE', '/api/devices/pair'); } catch (_) { /* expiré */ } draw(); },
    'dev-copy': () => copyText(pairing.link),
    'dev-ok': (el) => act('POST', `/api/devices/${enc(el.dataset.id)}/approve`, { rights: chosen(el.closest('[data-wait]')) }),
    'dev-refuse': (el) => act('POST', `/api/devices/${enc(el.dataset.id)}/refuse`, {}),
    'dev-rights': (el) => {
      const d = one(el.dataset.id), pc = d.kind === 'pc';
      const f = formDialog(`<h2 class="row" style="gap:10px">${kindIcon(d.kind)}${t('Droits de {name}', { name: esc(d.name) })}</h2>${pc ? `<p class="hint">${t('Les quatre derniers servent par ton réseau local ou ton VPN. Ailleurs, ce PC garde les droits d’un téléphone.')}</p>` : ''}${boxes(pc ? Object.keys(RIGHTS()) : PHONE, d.rights)}<div class="stack" data-pass>${confirmFields(totp())}</div>`, async (x) => {
        const rights = chosen(x), more = pc && rights.some((r) => !PHONE.includes(r) && !d.rights.includes(r));
        dev = await api('PUT', `/api/devices/${enc(d.id)}/rights`, { rights, ...pass(x) });
        desk = await api('GET', '/api/desk');
        draw(); toast(more ? t('Enregistré. {name} reçoit ses droits tout seul, en moins d’une minute.', { name: d.name }) : t('Enregistré'));
      }, t('Enregistrer'));
      const need = () => { const more = chosen(f).some((r) => !PHONE.includes(r) && !d.rights.includes(r)), p = $('[data-pass]', f); p.hidden = !more; $$('input', p).forEach((i) => { i.disabled = !more; }); };
      f.addEventListener('change', need); need();
    },
    'dev-name': async (el) => { const name = await ask({ title: t('Renommer l’appareil'), label: t('Nom'), value: el.dataset.name }); if (name) act('PATCH', `/api/devices/${enc(el.dataset.id)}`, { name }); },
    'dev-revoke': async (el) => { if (await confirmBox(t('Retirer {name} ?', { name: el.dataset.name }), t('L’appareil perd l’accès tout de suite. Il faudra l’ajouter à nouveau pour s’en servir.'), t('Retirer'))) act('DELETE', `/api/devices/${enc(el.dataset.id)}`); },
  } };
}
