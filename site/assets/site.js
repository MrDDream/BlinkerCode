/* BlinkerCode website: language (EN/FR), theme, carousels, copy buttons. No dependency, no network request.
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
    fr: ['BlinkerCode · Tes agents de code, sur ton propre serveur', 'BlinkerCode est une console web auto-hébergée pour Claude Code, Codex, Antigravity et les modèles locaux : conversations, fichiers, Git, terminaux et déploiements sur ton propre serveur Linux, depuis un navigateur, un PC Windows ou Linux, ou un téléphone Android.'],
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
    for (const a of $$('a[data-doc]')) a.href = `${REPO}/blob/main/docs/${lang === 'fr' ? 'fr/' : ''}${a.dataset.doc}.md`;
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

  // Carousels: names and arrows move the track, the track's position decides which one is lit
  for (const car of $$('.car')) {
    const track = car.querySelector('.track'), slides = [...track.children], chips = [...car.querySelectorAll('.chips button')];
    const [prev, next] = [car.querySelector('.prev'), car.querySelector('.next')];
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    let at = 0;
    const left = (i) => slides[i].offsetLeft - slides[0].offsetLeft;
    const go = (i) => track.scrollTo({ left: left(i), behavior: calm.matches ? 'auto' : 'smooth' });
    const show = () => {
      const x = track.scrollLeft, end = track.scrollWidth - track.clientWidth - 2;
      // At the end, several pictures may be visible and the last one can never reach the left edge
      at = x > 2 && x >= end ? slides.length - 1 : slides.reduce((best, _s, i) => (Math.abs(left(i) - x) < Math.abs(left(best) - x) ? i : best), 0);
      prev.disabled = x <= 2;
      next.disabled = x >= end;
      chips.forEach((c, i) => {
        if (i !== at) { c.removeAttribute('aria-current'); return; }
        if (c.getAttribute('aria-current')) return;
        c.setAttribute('aria-current', 'true');
        const bar = c.parentNode;
        bar.scrollTo({ left: c.offsetLeft - bar.offsetLeft - (bar.clientWidth - c.offsetWidth) / 2, behavior: 'smooth' });
      });
    };
    chips.forEach((c, i) => { c.onclick = () => go(i); });
    const step = (way) => {
      const x = track.scrollLeft, all = slides.map((_s, i) => i);
      go(way > 0 ? all.find((i) => left(i) > x + 8) ?? all.length - 1 : all.findLast((i) => left(i) < x - 8) ?? 0);
    };
    prev.onclick = () => step(-1);
    next.onclick = () => step(1);
    track.onkeydown = (e) => {
      const act = { ArrowRight: () => step(1), ArrowLeft: () => step(-1), Home: () => go(0), End: () => go(slides.length - 1) }[e.key];
      if (act) { e.preventDefault(); act(); }
    };
    let wait = 0;
    track.onscroll = () => { cancelAnimationFrame(wait); wait = requestAnimationFrame(show); };
    new ResizeObserver(show).observe(track);
  }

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
