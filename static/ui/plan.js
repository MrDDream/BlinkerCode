// Plan proposé par Claude : à lire, à approuver, ou à faire modifier.
import { esc } from '../load.js';
import { t } from '../i18n.js';
import { $, ic } from './core.js';

/* Ce que la personne a déplié ou commencé à écrire survit aux mises à jour de la conversation. */
const kept = { id: '', open: false, edit: false, text: '' };
const mine = (id) => { if (kept.id !== id) Object.assign(kept, { id, open: false, edit: false, text: '' }); return kept; };

/** `html` : le plan mis en forme (déjà nettoyé), vide s'il n'a pas pu être lu. `da` : attributs de la session. */
export function planCard(m, da, html, name, screen) {
  const k = mine(m.id), p = m.plan;
  const btn = (o, i) => (i === p.change
    ? `<button type="button" class="btn" data-act="plan-edit" aria-expanded="${k.edit}">${esc(o)}</button>`
    : `<button type="button" class="btn ${i ? '' : 'primary'}" data-act="menu-answer" ${da} data-i="${i}">${esc(o)}</button>`);
  return `<section class="aplan ${k.open ? 'open' : ''} ${k.edit ? 'edit' : ''}" aria-label="${t('Plan à approuver')}">
    <header><span class="aplan-i">${ic('list', 22, 2)}</span><b>${t('{agent} souhaite commencer à exécuter le plan', { agent: name })}</b></header>
    ${html ? `<div class="aplan-md md">${html}</div>
    <div class="aplan-more"><button type="button" class="btn ghost sm" data-act="plan-more" aria-expanded="${k.open}">${k.open ? t('Masquer les détails') : t('Afficher les détails')}</button><button type="button" class="btn ghost sm" data-act="plan-open">${t('Ouvrir le plan')}</button></div>`
    : `<p class="small">${t('Le plan n’a pas pu être lu ici : lis-le dans le terminal avant de répondre.')}</p>${screen ? `<pre class="ask-q">${esc(screen)}</pre>` : ''}
    <div class="aplan-more"><button type="button" class="btn ghost sm" data-act="aview" data-v="term">${t('Terminal')}</button></div>`}
    <div class="ask-opts">${m.options.map(btn).join('')}</div>
    <form class="aplan-f" ${da} data-i="${p.change}"><label class="field"><span>${t('Ce qu’il faut changer')}</span><textarea name="text" rows="3" maxlength="8000"></textarea></label>
      <div class="row" style="justify-content:flex-end"><button class="btn primary">${t('Envoyer')}</button></div></form></section>`;
}
export function fillPlan(box) {
  const ta = box && $('textarea', box);
  if (!ta) return;
  ta.value = kept.text;
  ta.oninput = () => { kept.text = ta.value; };
}
export function morePlan(el) {
  kept.open = !kept.open;
  el.closest('.aplan').classList.toggle('open', kept.open);
  el.setAttribute('aria-expanded', kept.open);
  el.textContent = kept.open ? t('Masquer les détails') : t('Afficher les détails');
}
export function editPlan(el) {
  const box = el.closest('.aplan');
  kept.edit = !kept.edit;
  box.classList.toggle('edit', kept.edit);
  el.setAttribute('aria-expanded', kept.edit);
  if (kept.edit) $('textarea', box).focus();
}
export function openPlan(el) {
  const d = document.createElement('dialog');
  d.className = 'wide plandlg';
  d.innerHTML = `<div class="row nowrap"><h2 class="grow">${t('Plan proposé')}</h2><button type="button" class="btn icon" data-close aria-label="${t('Fermer')}" title="${t('Fermer')}">${ic('x', 20, 2)}</button></div><div class="md" tabindex="0"></div>`;
  $('.md', d).innerHTML = $('.aplan-md', el.closest('.aplan')).innerHTML; // déjà nettoyé par DOMPurify
  $('[data-close]', d).onclick = () => d.close();
  d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
}
