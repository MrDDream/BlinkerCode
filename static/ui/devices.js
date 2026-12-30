// Appareils reliés : ordinateurs et téléphones à part, chacun avec ses droits. Page « Mon compte › Appareils ».
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, ago, api, ask, confirmBox, enc, fail, ic, toast } from './core.js';
import { copyText, drawQr } from './menus.js';
import { confirmFields, formDialog } from './dialogs.js';

const PHONE = ['files', 'preview'];
// Fonction : textes traduits à l'affichage
export const RIGHTS = () => ({
  files: [t('Lire les fichiers'), t('Parcourir et lire les fichiers des projets. Les fichiers de secrets (.env, clés) restent fermés.')],
  preview: [t('Aperçu des sites'), t('Afficher le site d’un projet, le lancer et l’arrêter.')],
  edit: [t('Modifier les projets'), t('Fichiers, Git, branches, création et suppression de projets.')],
  deploy: [t('Déploiements complets'), t('Variables, domaines, arrêt et suppression. Sans ce droit : suivre et relancer seulement.')],
  terminal: [t('Terminal'), t('Lancer n’importe quelle commande sur le serveur.')],
  settings: [t('Réglages du serveur'), t('Tout régler : mot de passe, double authentification, comptes, mises à jour et droits des appareils.')],
});
const boxes = (keys, on) => `<div class="stack rights" style="gap:0">${keys.map((k) => { const [l, h] = RIGHTS()[k]; return `<label class="check"><span><b>${l}</b><small>${h}</small></span><input type="checkbox" role="switch" class="switch" name="r-${k}" ${on.includes(k) ? 'checked' : ''}></label>`; }).join('')}</div>`;
const chosen = (box) => $$('[name^="r-"]', box).filter((x) => x.checked).map((x) => x.name.slice(2));

/* Dessine les deux cartes dans `box` ; `totp` : la double authentification est-elle active ? Renvoie { acts, load } */
export function mountDevices(box, totp) {
  let dev = null, desk = null, pairing = null; // pairing : { link, desk }
  const pass = (f) => ({ password: f.password.value, code: f.code?.value });
  const code = (d) => `<span class="mono" style="font-size:28px;letter-spacing:4px">${esc(d.code.slice(0, 3))} ${esc(d.code.slice(3))}</span>`;
  const waiting = (d) => `<div class="notice warn stack" style="gap:10px" data-wait="${esc(d.id)}"><b>${t('{name} demande l’accès', { name: esc(d.name) })}</b>
    <span>${d.kind === 'pc' ? t('{model}, depuis {ip}. Compare ce code avec celui affiché sur le PC :', { model: esc(d.model || 'PC'), ip: esc(d.ip) }) : t('{model}, depuis {ip}. Compare ce code avec celui affiché sur le téléphone :', { model: esc(d.model || 'Android'), ip: esc(d.ip) })}</span>
    ${code(d)}${d.desk ? `<span class="small">${t('Droits demandés : {rights}', { rights: d.rights.map((r) => RIGHTS()[r][0]).join(', ') })}</span>` : boxes(PHONE, [])}
    <div class="row" style="gap:8px"><button type="button" class="btn" data-act="dev-refuse" data-id="${esc(d.id)}">${t('Refuser')}</button><button type="button" class="btn primary" data-act="dev-ok" data-id="${esc(d.id)}">${t('Le code est identique : valider')}</button></div></div>`;
  const row = (d) => `<div class="list-row dev-row"><span class="lead" aria-hidden="true">${ic(d.kind === 'pc' ? 'monitor' : 'phone', 20, 2)}</span><div class="two" style="flex:1 1 220px"><span>${esc(d.name)}</span><span class="sub">${esc(d.model || (d.kind === 'pc' ? 'PC' : 'Android'))} · ${d.seen ? t('vu {when} depuis {ip}', { when: ago(d.seen), ip: esc(d.ip) }) : t('jamais connecté')}</span>
      <span class="dev-r">${d.rights.length ? d.rights.map((r) => `<span class="pill sm">${RIGHTS()[r][0]}</span>`).join('') : `<span class="small muted">${t('Aucun droit en plus')}</span>`}</span></div>
    <div class="row nowrap" style="gap:8px"><button type="button" class="btn sm" data-act="dev-rights" data-id="${esc(d.id)}">${t('Droits')}</button><button type="button" class="btn sm ghost" data-act="dev-name" data-id="${esc(d.id)}" data-name="${esc(d.name)}">${t('Renommer')}</button><button type="button" class="btn sm danger" data-act="dev-revoke" data-id="${esc(d.id)}" data-name="${esc(d.name)}">${t('Révoquer')}</button></div></div>`;
  const list = (kind, empty) => { const mine = dev.devices.filter((d) => d.kind === kind && d.status === 'active'); return mine.map(row).join('') || (dev.devices.some((d) => d.kind === kind) || pairing?.desk === (kind === 'pc') ? '' : `<div class="empty">${empty}</div>`); };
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
    const ask2 = (kind) => dev.devices.filter((d) => d.kind === kind && d.status === 'pending').map(waiting).join('');
    box.innerHTML = `<section class="card form-section" data-kind="pc"><div class="card-head"><h2>${t('Ordinateurs')}</h2>${desk.enabled && !pairing ? `<button type="button" class="btn primary" data-act="desk-pair">${ic('plus', 18, 2)}${t('Ajouter un PC')}</button>` : ''}</div>
        <p class="hint">${t('L’application pour Windows. Un PC ajouté ici peut faire plus qu’un téléphone, selon les droits que tu lui donnes, par ton réseau local ou ton VPN. Rien n’est ouvert sur Internet.')}</p>
        ${desk.error ? `<div class="notice warn">${esc(desk.error)}</div>` : ''}
        ${ask2('pc')}${pairing?.desk ? pcLink() : ''}${list('pc', t('Aucun PC relié.'))}
        <div class="row">${desk.enabled ? `<span class="small muted grow">${t('Administration ouverte, chiffrée, port {port}.', { port: desk.port })}</span><button type="button" class="btn sm" data-act="desk-set">${t('Régler')}</button><button type="button" class="btn sm danger" data-act="desk-off">${t('Désactiver')}</button>`
    : `<span class="small muted grow">${t('Administration depuis un PC désactivée.')}</span><button type="button" class="btn primary" data-act="desk-set">${t('Activer')}</button>`}</div></section>
      <section class="card form-section" data-kind="phone"><div class="card-head"><h2>${t('Téléphones')}</h2>${dev.enabled && !pairing ? `<button type="button" class="btn primary" data-act="dev-pair">${ic('plus', 18, 2)}${t('Ajouter un téléphone')}</button>` : ''}</div>
        ${dev.enabled ? '' : `<div class="notice row" style="justify-content:space-between"><span>${t('L’accès mobile est désactivé sur ce serveur.')}</span><a class="btn" href="#/parametres" data-act="to-mobile">${t('Ouvrir les paramètres')}</a></div>`}
        ${ask2('phone')}${pairing && !pairing.desk ? phoneLink() : ''}${list('phone', t('Aucun téléphone. Ajoute le tien avec un QR code.'))}</section>`;
    if (pairing && !pairing.desk) drawQr($('#dev-qr', box), pairing.link);
  };
  const same = (a, b) => a && JSON.stringify({ ...a, pairing: !!a.pairing }) === JSON.stringify({ ...b, pairing: !!b.pairing });
  const load = async () => {
    try {
      const [n, k] = await Promise.all([api('GET', '/api/devices'), api('GET', '/api/desk')]);
      if (same(dev, n) && JSON.stringify(k) === JSON.stringify(desk)) return;
      dev = n; desk = k; draw();
    } catch (_) { /* prochain passage */ }
  };
  const act = async (method, path, body) => { try { dev = await api(method, path, body); draw(); } catch (e) { fail(e); } };
  const one = (id) => dev.devices.find((d) => d.id === id);
  return { load, acts: {
    'dev-pair': async () => { try { pairing = { ...await api('POST', '/api/devices/pair', {}), desk: false }; dev = await api('GET', '/api/devices'); draw(); } catch (e) { fail(e); } },
    'desk-pair': () => formDialog(`<h2>${t('Ajouter un PC')}</h2><p class="hint">${t('Choisis ce que ce PC pourra faire. Tu pourras le changer ensuite.')}</p>${boxes(Object.keys(RIGHTS()), Object.keys(RIGHTS()))}${confirmFields(totp())}`, async (f) => {
      const r = await api('POST', '/api/desk/pair', { rights: chosen(f), ...pass(f) });
      pairing = { link: r.link, desk: true }; dev = await api('GET', '/api/devices'); draw();
    }, t('Créer le lien')),
    'desk-set': () => formDialog(`<h2>${t('Administration depuis un PC')}</h2><p class="hint">${t('Ouvre un port chiffré à part, joignable seulement par ton réseau local ou ton VPN. Avec Docker, ce port doit aussi être ouvert dans le conteneur.')}</p>
      <label class="field"><span>${t('Port')}</span><input name="port" class="mono" type="number" min="1024" max="65535" value="${esc(desk.port)}" required></label>
      <label class="field"><span>${t('Adresses du serveur (facultatif)')}</span><input name="hosts" class="mono" value="${esc(desk.hosts.join(', '))}" placeholder="192.168.1.10"><span class="hint">${t('Vide : trouvées toutes seules.')}</span></label>${confirmFields(totp())}`, async (f) => {
      desk = await api('PUT', '/api/desk', { enabled: true, port: +f.port.value, hosts: f.hosts.value.split(/[\s,]+/).filter(Boolean), ...pass(f) }); draw(); toast(t('Enregistré'));
    }, desk.enabled ? t('Enregistrer') : t('Activer')),
    'desk-off': () => formDialog(`<h2>${t('Désactiver l’administration depuis un PC ?')}</h2><p class="hint">${t('Les PC reliés gardent leur place dans la liste, mais n’administrent plus le serveur.')}</p>${confirmFields(totp())}`, async (f) => {
      desk = await api('PUT', '/api/desk', { enabled: false, ...pass(f) }); draw();
    }, t('Désactiver')),
    'dev-cancel': async () => { pairing = null; try { await api('DELETE', '/api/devices/pair'); } catch (_) { /* expiré */ } draw(); },
    'dev-copy': () => copyText(pairing.link),
    'dev-ok': (el) => act('POST', `/api/devices/${enc(el.dataset.id)}/approve`, { rights: chosen(el.closest('[data-wait]')) }),
    'dev-refuse': (el) => act('POST', `/api/devices/${enc(el.dataset.id)}/refuse`, {}),
    'dev-rights': (el) => {
      const d = one(el.dataset.id), keys = d.desk ? Object.keys(RIGHTS()) : PHONE;
      const f = formDialog(`<h2>${t('Droits de {name}', { name: esc(d.name) })}</h2>${boxes(keys, d.rights)}
        ${d.kind === 'pc' && !d.desk ? `<p class="hint">${t('Ce PC est relié comme un téléphone. Pour lui donner plus de droits, ajoute-le de nouveau avec « Ajouter un PC ».')}</p>` : ''}<div class="stack" data-pass>${confirmFields(totp())}</div>`, async (x) => {
        dev = await api('PUT', `/api/devices/${enc(d.id)}/rights`, { rights: chosen(x), ...pass(x) }); draw(); toast(t('Enregistré'));
      }, t('Enregistrer'));
      const need = () => { const more = chosen(f).some((r) => !PHONE.includes(r) && !d.rights.includes(r)), p = $('[data-pass]', f); p.hidden = !more; $$('input', p).forEach((i) => { i.disabled = !more; }); };
      f.addEventListener('change', need); need();
    },
    'dev-name': async (el) => { const name = await ask({ title: t('Renommer l’appareil'), label: t('Nom'), value: el.dataset.name }); if (name) act('PATCH', `/api/devices/${enc(el.dataset.id)}`, { name }); },
    'dev-revoke': async (el) => { if (await confirmBox(t('Révoquer {name} ?', { name: el.dataset.name }), t('L’appareil perd l’accès tout de suite. Il faudra l’ajouter à nouveau pour s’en servir.'), t('Révoquer'))) act('DELETE', `/api/devices/${enc(el.dataset.id)}`); },
  } };
}
