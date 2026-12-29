// Revenir en arrière : les fichiers du projet tels qu'ils étaient avant un message.
import { t, tp } from '../i18n.js';
import { esc } from '../load.js';
import { $, ago, api, confirmBox, enc, fail, ic, toast } from './core.js';
import { agentLogo } from './agents.js';
import { brQ } from './common.js';

const SIGN = { A: '+', M: '~', D: '−' };
export async function pointsDialog(slug, branch, done = () => {}) {
  const base = `/api/projects/${enc(slug)}/points`;
  let data;
  try { data = await api('GET', `${base}${brQ(branch)}`); } catch (e) { fail(e); return; }
  const d = document.createElement('dialog');
  d.className = 'startdlg fdlg';
  const restore = async (id, force = false) => {
    try {
      const r = await api('POST', `${base}/${id}`, { force });
      d.close();
      toast(tp(r.files, '{n} fichier remis comme avant', '{n} fichiers remis comme avant'), false, [{ label: t('Annuler'), run: () => restore(r.undo, true) }]);
      done();
    } catch (e) {
      if (e.status === 409 && !force) { if (await confirmBox(t('Un agent travaille ici'), t('Ses prochaines modifications partiront des fichiers remis comme avant. Continuer quand même ?'), t('Continuer'))) return restore(id, true); return; }
      fail(e);
    }
  };
  const list = () => {
    d.innerHTML = `<div class="stack" style="gap:16px"><h2 style="margin:0">${t('Revenir en arrière')}</h2>
      <p class="hint">${data.git ? t('Choisis un message : les fichiers redeviennent ce qu’ils étaient juste avant. La conversation, les commits et les fichiers ignorés par Git ne changent pas.') : t('Il faut un dépôt Git pour revenir en arrière. Tu peux l’initialiser dans l’onglet Git.')}</p>
      ${data.points.length ? `<div class="snips">${data.points.map((p) => `<button type="button" class="ag-row" data-id="${p.id}">${p.agent && !p.back ? agentLogo(p.agent, 20) : ic('undo', 20, 2)}<span class="two"><span class="ellipsis">${esc(p.text || t('Message'))}</span><span class="sub">${ago(p.at)}</span></span>${ic('chevron', 16, 2)}</button>`).join('')}</div>`
    : data.git ? `<div class="empty small">${t('Aucun point de retour. Il s’en crée un à chaque message envoyé à une IA.')}</div>` : ''}
      <div class="row" style="justify-content:flex-end"><button type="button" class="btn ghost" data-x>${t('Fermer')}</button></div></div>`;
  };
  const detail = async (id) => {
    const p = data.points.find((x) => x.id === id);
    let c;
    try { c = await api('GET', `${base}/${id}`); } catch (e) { fail(e); return; }
    const n = c.files.length;
    d.innerHTML = `<div class="stack" style="gap:16px"><h2 style="margin:0">${p.back ? t('Annuler ce retour ?') : t('Revenir avant ce message ?')}</h2>
      <p class="snip" style="margin:0">${esc(p.text)}</p>
      ${n ? `<p class="hint">${tp(n, '{n} fichier va changer :', '{n} fichiers vont changer :')}</p><div class="pfiles mono small">${c.files.slice(0, 100).map((f) => `<div><b class="${f.status === 'D' ? 'c-err' : f.status === 'A' ? 'c-ok' : 'muted'}" aria-label="${{ A: t('Ajouté'), M: t('Modifié'), D: t('Supprimé') }[f.status] || ''}">${SIGN[f.status] || '~'}</b> ${esc(f.path)}</div>`).join('')}</div>` : `<div class="empty small">${t('Rien n’a changé depuis ce message.')}</div>`}
      ${c.commits ? `<div class="notice">${t('Des commits ont été faits depuis. Ils restent dans l’historique : les fichiers remis comme avant apparaîtront comme des modifications.')}</div>` : ''}
      <div class="row" style="justify-content:flex-end;gap:8px"><button type="button" class="btn ghost" data-back>${t('Retour')}</button>${n ? `<button type="button" class="btn primary" data-go="${id}">${t('Remettre ces fichiers')}</button>` : ''}</div></div>`;
    $('[data-go]', d)?.focus();
  };
  d.onclick = async (e) => {
    const b = e.target.closest('button');
    if (e.target === d || b?.dataset.x !== undefined) { d.close(); return; }
    if (!b) return;
    b.disabled = true;
    if (b.dataset.id) await detail(b.dataset.id); else if (b.dataset.go) await restore(b.dataset.go); else if (b.dataset.back !== undefined) list();
    b.disabled = false;
  };
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  list();
  d.showModal();
}
