/* BlinkerCode website: language (EN/FR), theme, screens, copy buttons. No dependency, no network request.
   The script in <head> already applied the language and the theme before the first paint. */
(() => {
  'use strict';
  const root = document.documentElement;
  const REPO = 'https://github.com/MrDDream/BlinkerCode';
  const $$ = (sel) => [...document.querySelectorAll(sel)];
  const save = (k, v) => { try { localStorage.setItem(`blinkercode-site.${k}`, v); } catch (_) { /* storage unavailable */ } };
  const saved = (k) => { try { return localStorage.getItem(`blinkercode-site.${k}`); } catch (_) { return null; } };
  const TEXT = {
    en: ['BlinkerCode · Your coding agents, on your own server', document.querySelector('meta[name="description"]').content],
    fr: ['BlinkerCode · Tes agents de code, sur ton propre serveur', 'BlinkerCode est une console web auto-hébergée pour Claude Code, Codex et Antigravity : conversations, fichiers, Git, terminaux et déploiements sur ton propre serveur Linux, depuis un navigateur ou un téléphone Android.'],
  };

  function demoLinks() {
    for (const a of $$('a[data-demo]')) a.href = `demo/?lang=${root.lang}&theme=${root.dataset.theme}`;
  }

  function setLang(lang) {
    root.lang = lang;
    [document.title, document.querySelector('meta[name="description"]').content] = TEXT[lang];
    for (const attr of ['alt', 'aria-label']) {
      for (const el of $$(`[data-t-${attr}]`)) el.setAttribute(attr, el.getAttribute(`data-t-${attr}`).split('|')[lang === 'fr' ? 1 : 0]);
    }
    // English README on the repository page, French one in README.fr.md
    for (const a of $$('a[data-readme]')) {
      const [en, fr] = a.dataset.readme.split('|');
      a.href = lang === 'fr' ? `${REPO}/blob/main/README.fr.md${fr}` : REPO + en;
    }
    demoLinks();
  }

  function setTheme(theme) {
    root.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]').content = theme === 'dark' ? '#121211' : '#FFFFFF';
    for (const s of $$('source[data-dark]')) s.media = theme === 'dark' ? s.dataset.dark || 'all' : 'not all';
    demoLinks();
  }

  for (const [id, lang] of [['lang', 'fr'], ['lang-fr', 'en']]) {
    document.getElementById(id).onclick = () => {
      setLang(lang);
      save('lang', lang);
      const url = new URL(location.href);
      if (url.searchParams.has('lang')) { url.searchParams.set('lang', lang); history.replaceState(null, '', url); }
      document.getElementById(id === 'lang' ? 'lang-fr' : 'lang').focus();
    };
  }
  document.getElementById('theme').onclick = () => { setTheme(root.dataset.theme === 'dark' ? 'light' : 'dark'); save('theme', root.dataset.theme); };
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => { if (!saved('theme')) setTheme(e.matches ? 'dark' : 'light'); });

  // Screens: tabs with arrow keys
  const tabs = $$('[role="tab"]');
  const open = (tab, focus) => {
    for (const x of tabs) {
      const on = x === tab;
      x.setAttribute('aria-selected', String(on));
      x.tabIndex = on ? 0 : -1;
      document.getElementById(x.getAttribute('aria-controls')).hidden = !on;
    }
    if (focus) tab.focus();
  };
  tabs.forEach((tab, i) => {
    tab.onclick = () => open(tab);
    tab.onkeydown = (e) => {
      const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
      if (to !== undefined) { e.preventDefault(); open(tabs[(to + tabs.length) % tabs.length], true); }
    };
  });

  for (const b of $$('.copy')) {
    b.onclick = async () => {
      const pre = [...b.parentNode.querySelectorAll('pre')].find((p) => p.offsetParent);
      try { await navigator.clipboard.writeText(pre.textContent.trim()); } catch (_) { return; }  // refused: the text stays selectable
      b.classList.add('ok');
      setTimeout(() => b.classList.remove('ok'), 1800);
    };
  }

  setLang(root.lang === 'fr' ? 'fr' : 'en');
  setTheme(root.dataset.theme);
})();
