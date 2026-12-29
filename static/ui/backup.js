// Paramètres › Sauvegarde : un fichier chiffré à garder, et sa restauration.
import { LOCALE, t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, $$, api, confirmBox, enc, fail, fmtBytes, ic, toast } from './core.js';
import { confirmFields, formDialog } from './dialogs.js';

const MIN_PHRASE = 10;
const PARTS = () => [['settings', t('Réglages'), t('Projets, comptes Git, déploiement, notifications, noms des conversations')], ['skills', t('Skills'), ''],
  ['schedules', t('Tâches planifiées'), t('Elles se lanceront sur ce serveur aux heures prévues')], ['images', t('Icônes et photo'), ''],
  ['devices', t('Appareils mobiles'), t('Un appareil révoqué depuis cette sauvegarde retrouverait l’accès')]];

export const backupPane = (hidden) => `<section class="card form-section" data-pane="sauvegarde" ${hidden ? 'hidden' : ''}>
  <h2>${t('Sauvegarde')}</h2>
  <p class="hint">${t('Un seul fichier chiffré avec tes réglages, skills, tâches planifiées, icônes et appareils. Le code de tes projets et les conversations n’y sont pas.')}</p>
  <div class="row" style="gap:8px;flex-wrap:wrap"><button type="button" class="btn primary" id="bk-make">${ic('download', 18, 2)}${t('Télécharger une sauvegarde')}</button>
    <button type="button" class="btn" id="bk-load">${ic('upload', 18, 2)}${t('Restaurer une sauvegarde')}</button><input type="file" id="bk-file" hidden></div>
  <p class="hint">${t('Le mot de passe de BlinkerCode, la double authentification, les clés d’accès, l’OIDC et l’accès réseau ne sont pas sauvegardés : chaque serveur garde les siens.')}</p>
  <div class="stack bk-auto" id="bk-auto"></div>
</section>`;

const quiet = (msg) => { toast(msg, true); return Object.assign(new Error(msg), { quiet: true }); };

const readFile = (file) => new Promise((ok, ko) => {
  const r = new FileReader();
  r.onload = () => ok(String(r.result).split(',')[1] || '');
  r.onerror = () => ko(r.error);
  r.readAsDataURL(file);
});

function download(r) {
  const bytes = Uint8Array.from(atob(r.file), (c) => c.charCodeAt(0));
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));
  a.download = r.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

function make(totp) {
  formDialog(`<h2>${t('Télécharger une sauvegarde')}</h2>
    <p class="hint">${t('Choisis une phrase de passe pour chiffrer le fichier, et garde-la à part : sans elle, la sauvegarde est inutilisable.')}</p>
    <label class="field"><span>${t('Phrase de passe')}</span><input name="phrase" type="password" autocomplete="new-password" required minlength="${MIN_PHRASE}"><span class="hint">${t('{n} caractères minimum', { n: MIN_PHRASE })}</span></label>
    <label class="field"><span>${t('Répéter la phrase de passe')}</span><input name="again" type="password" autocomplete="new-password" required></label>
    ${confirmFields(totp)}`, async (f) => {
    if (f.phrase.value !== f.again.value) throw quiet(t('Les deux phrases de passe sont différentes'));
    const r = await api('POST', '/api/backup', { phrase: f.phrase.value, password: f.password.value, code: f.code?.value });
    download(r);
    toast(t('Sauvegarde téléchargée'));
  }, t('Télécharger'));
}

function open(file, name, totp) {
  formDialog(`<h2>${t('Restaurer une sauvegarde')}</h2><p class="hint mono">${esc(name)}</p>
    <label class="field"><span>${t('Phrase de passe')}</span><input name="phrase" type="password" autocomplete="off" required></label>`, async (f) => {
    const phrase = f.phrase.value;
    choose(file, phrase, await api('POST', '/api/backup/open', { file, phrase }), totp);
  }, t('Ouvrir'));
}

function choose(file, phrase, info, totp) {
  const when = info.created ? new Date(info.created * 1000).toLocaleString() : '?';
  formDialog(`<h2>${t('Que restaurer ?')}</h2>
    <p class="hint">${t('Sauvegarde du {date}, BlinkerCode {version}. Ce qui existe ici et n’est pas dans la sauvegarde est gardé.', { date: esc(when), version: esc(info.version) })}</p>
    <div class="stack" style="gap:4px">${PARTS().filter(([id]) => info.parts.includes(id)).map(([id, l, h]) => `<label class="check"><span><b>${l}</b><small>${[id === 'settings' ? tp(info.counts[id], '{n} projet', '{n} projets') : info.counts[id], h].filter((x) => x !== '').join(' · ')}</small></span><input type="checkbox" role="switch" class="switch" name="part" value="${id}" ${id === 'devices' ? '' : 'checked'}></label>`).join('')}</div>
    ${confirmFields(totp)}`, async (f) => {
    const parts = $$('[name=part]:checked', f).map((x) => x.value);
    const r = await api('POST', '/api/backup/restore', { file, phrase, parts, password: f.password.value, code: f.code?.value });
    if (r.paused) toast(tp(r.paused, '{n} tâche planifiée restaurée en pause : vérifie-la, puis relance-la', '{n} tâches planifiées restaurées en pause : vérifie-les, puis relance-les'));
    toast(r.skipped.length ? t('Sauvegarde restaurée. Réglages laissés tels quels, car impossibles sur ce serveur : {list}', { list: r.skipped.join(', ') }) : t('Sauvegarde restaurée'));
    setTimeout(() => location.reload(), r.skipped.length || r.paused ? 6000 : 1200);
  }, t('Restaurer'));
}

/* --- sauvegarde de la semaine --- */
async function bindAuto(box, totp) {
  let s;
  const date = (ts) => new Date(ts * 1000).toLocaleString(LOCALE, { dateStyle: 'long', timeStyle: 'short' });
  const draw = () => {
    box.innerHTML = `<label class="check"><span><b>${t('Sauvegarde automatique')}</b><small>${t('Une fois par semaine, chiffrée de la même façon et gardée sur ce serveur. Télécharges-en une de temps en temps : si le disque tombe en panne, elles sont perdues avec lui.')}</small></span><input type="checkbox" role="switch" class="switch" id="bk-on" ${s.on ? 'checked' : ''}></label>
      ${s.error ? `<div class="notice err">${t('La dernière sauvegarde automatique a échoué : {error}', { error: esc(s.error) })}</div>` : ''}
      ${s.on ? `<div class="row" style="gap:8px"><span class="small muted" style="flex:1 1 240px">${t('Prochaine : {date}. Les {n} dernières sont gardées.', { date: esc(date(s.next)), n: s.keep })}</span><button type="button" class="btn sm" data-bk="set">${t('Modifier')}</button><button type="button" class="btn sm" data-bk="now">${t('Sauvegarder maintenant')}</button></div>` : ''}
      ${s.files.length ? `<div>${s.files.map((f) => `<div class="list-row"><div class="two"><span>${esc(date(f.created))}</span><span class="sub">${fmtBytes(f.size)}</span></div>
        <button type="button" class="btn icon sm" data-bk="get" data-n="${esc(f.name)}" aria-label="${t('Télécharger')}" title="${t('Télécharger')}">${ic('download', 18, 2)}</button><button type="button" class="btn sm ghost" data-bk="back" data-n="${esc(f.name)}">${t('Restaurer')}</button><button type="button" class="btn icon sm" data-bk="del" data-n="${esc(f.name)}" aria-label="${t('Supprimer')}" title="${t('Supprimer')}">${ic('trash', 18, 2)}</button></div>`).join('')}</div>` : ''}`;
  };
  const send = async (f, on) => {
    if (on && f.phrase.value !== f.again.value) throw quiet(t('Les deux phrases de passe sont différentes'));
    s = await api('PUT', '/api/backup/auto', { on, keep: on ? +f.keep.value : undefined, phrase: on ? f.phrase.value : '', password: f.password.value, code: f.code?.value });
    draw();
  };
  const setup = () => {
    const f = formDialog(`<h2>${t('Sauvegarde automatique')}</h2>
      <p class="hint">${t('La phrase de passe est gardée sur ce serveur pour chiffrer sans toi. Garde-la aussi ailleurs : sans elle, ces fichiers sont inutilisables.')}</p>
      <label class="field"><span>${s.phrase_set ? t('Nouvelle phrase de passe (vide : garder l’actuelle)') : t('Phrase de passe')}</span><input name="phrase" type="password" autocomplete="new-password" minlength="${MIN_PHRASE}" ${s.phrase_set ? '' : 'required'}><span class="hint">${s.phrase_set ? t('Les sauvegardes déjà faites gardent l’ancienne.') : t('{n} caractères minimum', { n: MIN_PHRASE })}</span></label>
      <label class="field"><span>${t('Répéter la phrase de passe')}</span><input name="again" type="password" autocomplete="new-password" ${s.phrase_set ? '' : 'required'}></label>
      <label class="field"><span>${t('Nombre de sauvegardes gardées')}</span><select name="keep">${s.keeps.map((n) => `<option ${n === s.keep ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
      ${confirmFields(totp)}`, (x) => send(x, true), s.on ? t('Enregistrer') : t('Activer'));
    f.closest('dialog').addEventListener('close', () => { if (box.isConnected) draw(); });
  };
  const off = () => {
    const f = formDialog(`<h2>${t('Arrêter la sauvegarde automatique ?')}</h2><p class="hint">${t('Les sauvegardes déjà faites restent. La phrase de passe est effacée du serveur.')}</p>${confirmFields(totp)}`, (x) => send(x, false), t('Arrêter'));
    f.closest('dialog').addEventListener('close', () => { if (box.isConnected) draw(); });
  };
  const get = (n) => api('GET', `/api/backup/auto/${enc(n)}`);
  box.onchange = (e) => { if (e.target.id === 'bk-on') { if (e.target.checked) setup(); else off(); } };
  box.onclick = async (e) => {
    const b = e.target.closest('[data-bk]');
    if (!b) return;
    const n = b.dataset.n, k = b.dataset.bk;
    if (k === 'set') { setup(); return; }
    if (k === 'del' && !await confirmBox(t('Supprimer cette sauvegarde ?'), '', t('Supprimer'))) return;
    b.disabled = true;
    try {
      if (k === 'now') { s = await api('POST', '/api/backup/auto'); draw(); toast(t('Sauvegarde faite')); }
      else if (k === 'get') download(await get(n));
      else if (k === 'back') open((await get(n)).file, n, totp);
      else if (k === 'del') { s = await api('DELETE', `/api/backup/auto/${enc(n)}`); draw(); }
    } catch (err) { fail(err); }
    b.disabled = false;
  };
  try { s = await api('GET', '/api/backup/auto'); draw(); } catch (e) { fail(e); }
}

export function bindBackup(box, totp) {
  bindAuto($('#bk-auto', box), totp);
  $('#bk-make', box).onclick = () => make(totp);
  $('#bk-load', box).onclick = () => $('#bk-file', box).click();
  $('#bk-file', box).onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 40 * 1024 * 1024) { toast(t('Ce fichier n’est pas une sauvegarde de BlinkerCode'), true); return; }
    try { open(await readFile(file), file.name, totp); } catch (err) { fail(err); }
  };
}
