// Page d’un projet — Réglages du projet : icône, plateformes, skills, commandes.
import { t } from '../i18n.js';
import { esc } from '../load.js';
import { KNOWN_TECHS, PLATFORMS, platIcon, projectIcon, techGroup, techIcon } from './common.js';
import { $, $$, api, DEPLOY, DN, enc, fail, fmtBytes, ic, setHTML, toast } from './core.js';
import { norm } from './palette.js';
import { agentShort } from './agents.js';

/** `page` : ce que les parties de la page partagent (état, projet, fonctions des autres parties). */
export function settingsPart(page) {
  const { S, P, info } = page;
  /* --- réglages --- */
  function iconBlock() {
    return `<div class="row" style="gap:20px;align-items:center;flex-wrap:nowrap">
        <span id="picon-big">${projectIcon(info, 'xl')}</span>
        <div class="stack" style="gap:10px;min-width:0">
          <div class="row" style="gap:8px">
            <button type="button" class="btn tonal" data-act="icon-upload">${ic('upload', 18, 2)}${t('Importer une image')}</button>
            <button type="button" class="btn" data-act="icon-repo">${ic('search', 18, 2)}${t('Chercher dans le dépôt')}</button>
            ${info.icon ? `<button type="button" class="btn ghost danger" data-act="icon-del">${t('Retirer')}</button>` : ''}
          </div>
          <span class="hint">${t('PNG, SVG, JPG, WebP ou ICO, 2 Mo max. Gardée par BlinkerCode : rien n’est ajouté au dépôt.')}</span>
        </div></div>`;
  }
  function refreshIcon() {
    if ($('#icon-block')) $('#icon-block').innerHTML = iconBlock();
    if ($('#phead-icon')) $('#phead-icon').innerHTML = projectIcon(info);
  }
  // Plateformes et technos : null = détection automatique, sinon liste choisie à la main
  const pick = { pf: info.platforms_manual ? [...info.platforms] : null, tg: info.tags_manual ? [...info.tags] : null, pfDirty: false, tgDirty: false };
  // Choisies : puces avec ×. Les autres : dans la liste de la barre de recherche (et « Ajouter … » pour une techno libre)
  const pickCur = (k) => (k === 'pf' ? (pick.pf ?? info.platforms) : (pick.tg ?? info.tags));
  const pickSet = (k, v) => { if (k === 'pf') { pick.pf = PLATFORMS.filter((x) => v.includes(x)); pick.pfDirty = true; } else { pick.tg = v; pick.tgDirty = true; } };
  function drawPickBox(k, focus = false) {
    const box = $(k === 'pf' ? '#pf-box' : '#tg-box');
    if (!box) return;
    const cur = pickCur(k), icon = k === 'pf' ? platIcon : techIcon;
    box.innerHTML = `<div class="tpick-sel">${cur.length ? cur.map((x) => `<span class="tchip">${icon(x)}${esc(x)}<button type="button" class="tx" data-act="tp-remove" data-k="${k}" data-v="${esc(x)}" aria-label="${t('Retirer {name}', { name: esc(x) })}">${ic('x', 14, 2)}</button></span>`).join('') : `<span class="small muted">${t('Aucune pour l’instant')}</span>`}</div>
      <div class="tpick-search">${ic('search', 18, 2)}<input placeholder="${k === 'pf' ? t('Ajouter une plateforme…') : t('Ajouter une techno…')}" autocomplete="off" maxlength="30" aria-label="${k === 'pf' ? t('Ajouter une plateforme') : t('Ajouter une techno')}"><div class="tpick-list" role="listbox" hidden></div></div>`;
    const inp = $('input', box), list = $('.tpick-list', box);
    const show = () => {
      const q = norm(inp.value.trim());
      const all = k === 'pf' ? PLATFORMS : KNOWN_TECHS;
      const opts = all.filter((x) => !cur.includes(x) && (!q || norm(x).includes(q)));
      const free = k === 'tg' && q && !all.some((x) => norm(x) === q) && !cur.some((x) => norm(x) === q) ? inp.value.trim() : '';
      let grp = null;
      list.innerHTML = opts.map((x) => {
        const g = k === 'tg' ? techGroup(x) : '';
        const head = g && g !== grp ? `<span class="tp-group">${esc(g)}</span>` : '';
        grp = g;
        return `${head}<button type="button" class="tp-opt" role="option" data-act="tp-add" data-k="${k}" data-v="${esc(x)}">${icon(x) || '<i class="tp-noimg"></i>'}${esc(x)}</button>`;
      }).join('')
        + (free ? `<button type="button" class="tp-opt" role="option" data-act="tp-add" data-k="${k}" data-v="${esc(free)}">${ic('plus', 16, 2)}${t('Ajouter « {name} »', { name: esc(free) })}</button>` : '')
        || `<span class="small muted" style="padding:10px 14px">${q ? t('Aucune correspondance') : t('Tout est déjà choisi')}</span>`;
      list.hidden = false;
    };
    list.onmousedown = (e) => e.preventDefault(); // garde le focus dans le champ pendant le clic
    inp.onfocus = show;
    inp.oninput = show;
    inp.onblur = () => { list.hidden = true; };
    inp.onkeydown = (e) => {
      if (e.key === 'Enter') { e.preventDefault(); $('.tp-opt', list)?.click(); } else if (e.key === 'Escape') { list.hidden = true; inp.blur(); }
    };
    if (focus) inp.focus();
  }
  function drawPicks() {
    drawPickBox('pf'); drawPickBox('tg');
    $('#pf-hint').innerHTML = pick.pf === null ? t('Détectées automatiquement. Ajoute ou retire pour corriger.')
      : `${t('Choisies à la main')} · <button type="button" class="linkbtn" data-act="pf-auto">${t('revenir à la détection automatique')}</button>`;
    $('#tg-hint').innerHTML = pick.tg === null ? t('Détectées automatiquement. Ajoute ou retire pour corriger.')
      : `${t('Choisies à la main')} · <button type="button" class="linkbtn" data-act="tg-auto">${t('revenir à la détection automatique')}</button>`;
  }
  async function drawSettings() {
    S.cmdsDrawn = false;
    $('#pane').innerHTML = `<form id="psettings" class="stack" style="gap:16px">
      <div class="pgrid">
        <div class="stack">
          <section class="card form-section"><h2><span class="ic2">${ic('image', 20, 2)}</span>${t('Identité')}</h2>
            <div id="icon-block">${iconBlock()}</div>
            <div class="icon-cands" id="icon-cands" hidden></div>
            <input type="file" id="icon-input" accept="image/*,.svg,.ico" hidden>
            <label class="field"><span>${t('Nom affiché')}</span><input name="name" value="${esc(info.name)}"></label>
            <label class="field"><span>${t('Description')}</span><textarea name="description" rows="3" placeholder="${t('Une phrase sur le projet : elle apparaît sur sa carte')}">${esc(info.description)}</textarea></label>
            <div class="field"><span>${t('Plateformes visées')}</span><div class="tpick" id="pf-box"></div><span class="hint" id="pf-hint"></span></div>
            <div class="field"><span>${t('Technos')}</span><div class="tpick" id="tg-box"></div><span class="hint" id="tg-hint"></span></div>
          </section>
        </div>
        <div class="stack">
          <section class="card form-section"><h2><span class="ic2">${ic(DEPLOY.provider ? 'upload' : 'folder', 20, 2)}</span>${DEPLOY.provider ? t('{tool} et dossier', { tool: DN() }) : t('Dossier')}</h2>
            ${DEPLOY.provider ? `<label class="field"><span>${t('Application {tool} liée', { tool: DN() })}</span><select name="coolify"><option value="">${t('Aucune')}</option>${info.app_id ? `<option value="${esc(info.app_id)}" selected>${esc(info.app?.name || info.app_id)}</option>` : ''}</select><span class="hint" id="cf-hint"></span></label>` : ''}
            <div class="stack" style="gap:6px"><span class="small muted">${t('Dossier')}</span><div class="row nowrap" style="gap:8px"><div class="pathbox grow">${esc(info.path)}</div><button type="button" class="btn icon" data-act="copy-path" aria-label="${t('Copier le chemin')}">${ic('copy', 18)}</button></div></div>
          </section>
          <section class="card form-section"><h2><span class="ic2">${ic('play', 20, 2)}</span>${t('Commandes favorites')}</h2>
            <span class="small muted" style="margin-top:-8px">${t('Lancées en un clic dans le shell du projet (menu ⋮ en haut de la page du projet).')}</span>
            <div id="cmd-rows" class="stack" style="gap:8px"><div class="skeleton"><span class="spin"></span></div></div>
            <div class="row" style="gap:8px"><button type="button" class="btn sm" data-act="cmd-add">${ic('plus', 16, 2)}${t('Ajouter')}</button><span id="cmd-sugg" class="row" style="gap:6px"></span></div>
          </section>
          <section class="card form-section"><h2><span class="ic2">${ic('skill', 20, 2)}</span>${t('Skills')}</h2>
            <span class="small muted" style="margin-top:-8px">${t('Consignes que les agents chargent d’eux-mêmes quand la tâche s’y prête.')}</span>
            <div id="pskills"><div class="skeleton"><span class="spin"></span></div></div>
          </section>
        </div>
      </div>
      <div class="savebar"><button class="btn primary">${ic('check', 20, 2.2)}${t('Enregistrer')}</button></div>
    </form>`;
    drawPicks();
    drawPSkills();
    $('#icon-input').onchange = async (e) => {
      const f = e.target.files[0];
      e.target.value = '';
      if (!f) return;
      try { info.icon = (await api('PUT', `${P}/icon?name=${enc(f.name)}`, f)).icon; refreshIcon(); toast(t('Icône enregistrée')); } catch (err) { fail(err); }
    };
    page.loadCommands().then(() => { if (S.tab === 'reglages') drawCmdRows(S.commands.saved); });
    if (DEPLOY.provider) try {
      const apps = await api('GET', '/api/deploy/apps');
      if (S.left || S.tab !== 'reglages') return;
      const sel = $('#psettings select[name=coolify]');
      if (sel) sel.innerHTML = `<option value="">${t('Aucune')}</option>` + apps.map((a) => `<option value="${esc(a.uuid)}" ${a.uuid === info.app_id ? 'selected' : ''}>${esc(a.name)}${a.fqdn ? ` — ${esc(a.fqdn)}` : ''}</option>`).join('');
    } catch (_) {
      const hint = $('#cf-hint');
      if (hint) hint.innerHTML = t('Relie {tool} dans {link} pour choisir une application.', { tool: DN(), link: `<a href="#/parametres">${t('Paramètres')}</a>` });
    }
  }
  async function drawPSkills() {
    let d;
    try { d = await api('GET', `${P}/skills`); } catch (e) { setHTML($('#pskills'), `<span class="small muted">${esc(e.message)}</span>`); return; }
    const own = new Set(d.repo.map((x) => x.name));
    setHTML($('#pskills'), `${d.skills.map((x) => `<label class="check"><span><b>${esc(x.name)}</b><small>${own.has(x.name) ? t('Le dépôt a déjà un skill de ce nom : c’est lui qui sert.') : esc(x.description)}${x.all ? ` · ${t('Tous les projets')}` : ''}${x.agents?.length ? ` · ${esc(t('Réservé à {agents}', { agents: x.agents.map(agentShort).join(', ') }))}` : ''}</small></span><input type="checkbox" role="switch" class="switch" data-act="skill-set" value="${esc(x.name)}" ${x.attached ? 'checked' : ''} ${x.all ? 'disabled' : ''}></label>`).join('')
      || `<p class="small muted" style="margin:0">${t('Aucun skill pour l’instant.')}</p>`}
      ${d.repo.map((x) => `<div class="check ro"><span><b>${esc(x.name)}</b><small>${esc(x.description)}</small></span><span class="tchip">${t('Fourni par le dépôt')}</span></div>`).join('')}
      <a class="btn sm" href="#/skills" style="margin-top:12px">${ic('skill', 16, 2)}${t('Gérer les skills')}</a>`);
  }
  function cmdRowsValue() {
    return $$('#cmd-rows .cmd-row').map((r) => ({ label: $('[name=label]', r).value.trim(), cmd: $('[name=cmd]', r).value.trim() })).filter((c) => c.cmd);
  }
  function drawCmdRows(list) {
    const box = $('#cmd-rows');
    if (!box) return;
    S.cmdsDrawn = true;
    box.innerHTML = list.map((c) => `<div class="row nowrap cmd-row" style="gap:8px"><input class="input" name="label" placeholder="${t('Nom')}" value="${esc(c.label)}" style="width:32%"><input class="input mono grow" name="cmd" placeholder="npm run dev" value="${esc(c.cmd)}"><button type="button" class="btn icon sm ghost" data-act="cmd-del" aria-label="${t('Retirer')}">${ic('x', 15)}</button></div>`).join('')
      || `<span class="small muted">${t('Aucune commande enregistrée.')}</span>`;
    const used = new Set(list.map((c) => c.cmd));
    const sugg = (S.commands?.suggested || []).filter((c) => !used.has(c.cmd)).slice(0, 8);
    $('#cmd-sugg').innerHTML = sugg.length ? `<span class="small muted">${t('Suggestions :')}</span>${sugg.map((c) => `<button type="button" class="chip sm" data-act="cmd-sugg" data-cmd="${esc(c.cmd)}" data-label="${esc(c.label)}">${esc(c.label)}</button>`).join('')}` : '';
  }

  Object.assign(page, { cmdRowsValue, drawPSkills, drawSettings, pick });
  return {
    'cmd-add': () => { const list = cmdRowsValue(); list.push({ label: '', cmd: '' }); drawCmdRows(list); $$('#cmd-rows [name=cmd]').pop()?.focus(); },
    'cmd-del': (el) => { el.closest('.cmd-row').remove(); drawCmdRows(cmdRowsValue()); },
    'cmd-sugg': (el) => { const list = cmdRowsValue(); list.push({ label: el.dataset.label, cmd: el.dataset.cmd }); drawCmdRows(list); },
    'tp-add': (el) => {
      const k = el.dataset.k, cur = [...pickCur(k)];
      if (!cur.includes(el.dataset.v)) cur.push(el.dataset.v.slice(0, 30));
      pickSet(k, cur); drawPicks(); drawPickBox(k, true);
    },
    'tp-remove': (el) => { const k = el.dataset.k; pickSet(k, pickCur(k).filter((x) => x !== el.dataset.v)); drawPicks(); },
    'pf-auto': () => { pick.pf = null; pick.pfDirty = true; drawPicks(); },
    'tg-auto': () => { pick.tg = null; pick.tgDirty = true; drawPicks(); },
    'icon-upload': () => $('#icon-input')?.click(),
    'icon-del': async () => { try { await api('DELETE', `${P}/icon`); info.icon = 0; refreshIcon(); toast(t('Icône retirée')); } catch (e) { fail(e); } },
    'icon-repo': async () => {
      const box = $('#icon-cands');
      if (!box) return;
      box.hidden = false;
      box.innerHTML = '<div class="skeleton"><span class="spin"></span></div>';
      let list = [];
      try { list = await api('GET', `${P}/icon/candidates`); } catch (e) { fail(e); }
      if (!$('#icon-cands')) return;
      box.innerHTML = list.length ? list.map((c) => `<button type="button" class="icon-cand" data-act="icon-pick" data-path="${esc(c.path)}" title="${esc(c.path)} · ${fmtBytes(c.size)}"><img src="${P}/download?inline=1&path=${enc(c.path)}" alt="" loading="lazy"><span>${esc(c.path)}</span></button>`).join('')
        : `<span class="small muted" style="grid-column:1/-1">${t('Aucune image de type icône ou logo trouvée dans le dépôt (noms contenant icon, logo, favicon, ic_launcher…).')}</span>`;
    },
    'icon-pick': async (el) => {
      try { info.icon = (await api('POST', `${P}/icon`, { path: el.dataset.path })).icon; refreshIcon(); $('#icon-cands').hidden = true; toast(t('Icône enregistrée')); } catch (e) { fail(e); }
    },
  };
}
