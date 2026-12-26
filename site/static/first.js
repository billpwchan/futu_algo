// Runs before anything is drawn, so the first screen is already in the reader's theme and language.
// Pages are written in English, with the Chinese of each piece in data-zh and data-hant; the page's
// own scripts take over from here (chrome.js for the theme, ui.js for the language, by the same rule).
(() => {
  const root = document.documentElement;
  const saved = (key) => { try { return localStorage.getItem(`futu-algo.${key}`); } catch { return null; } };
  const theme = saved('theme');
  root.dataset.theme = theme === 'paper' || theme === 'ink' ? theme : matchMedia('(prefers-color-scheme: dark)').matches ? 'ink' : 'paper';
  const own = (navigator.language || 'en').toLowerCase();
  let lang = saved('lang');
  if (!['en', 'zh-Hans', 'zh-Hant'].includes(lang)) lang = /^zh-(tw|hk|mo|hant)/.test(own) ? 'zh-Hant' : own.startsWith('zh') ? 'zh-Hans' : 'en';
  root.lang = lang;
  // The year people look back on: this one, and in January the one just finished. In those two months the
  // front page opens on it, otherwise on the next trade; #year, #ask or a stock in the address decide it.
  const now = new Date();
  const over = now.getMonth() === 0;
  const year = now.getFullYear() - (over ? 1 : 0);
  const asked = /^#(ask|year)$/.exec(location.hash)?.[1] ?? (/[?&](sell|buy)=/.test(location.search) ? 'ask' : null);
  root.dataset.first = asked ?? (over || now.getMonth() === 11 ? 'year' : 'ask');
  // How each language names that year, its first day and the year before.
  window.season = (l) => ({
    year, prior: year - 1,
    ...(l === 'en' ? { in: over ? `In ${year}` : 'This year', whose: over ? `${year}'s` : 'This year\'s', jan: over ? `1 January ${year}` : '1 January' }
      : { in: over ? `${year} 年` : '今年', whose: over ? `${year} 年` : '今年', jan: `${over ? `${year} 年` : '今年'} 1\u00a0月\u00a01\u00a0日` }),
  });
  // Called at the end of the page. Until then a page that has to change its words is not shown.
  if (lang !== 'en') root.classList.add('wording');
  window.first = () => {
    const key = { 'zh-Hans': 'zh', 'zh-Hant': 'hant' }[lang];
    const say = window.season(lang);
    for (const el of document.querySelectorAll('[data-zh]')) {
      const text = key ? el.dataset[key] ?? el.dataset.zh : el.dataset.en;
      if (text) el['placeholder' in el ? 'placeholder' : 'textContent'] = text.replace(/\{(\w+)\}/g, (all, k) => say[k] ?? all);
    }
    const market = document.querySelector('.recall [name=market]');
    if (market) market.value = key ? 'HK' : 'US';
    for (const b of document.querySelectorAll('[data-open]')) b.setAttribute('aria-pressed', String(b.dataset.open === root.dataset.first));
    for (const b of document.querySelectorAll('[data-lang]')) b.setAttribute('aria-pressed', String(b.dataset.lang === lang));
    const button = document.getElementById('theme');
    const [paper, ink] = { zh: ['浅色', '深色'], hant: ['淺色', '深色'] }[key] ?? ['Light', 'Dark'];
    button.textContent = root.dataset.theme === 'ink' ? paper : ink;
    root.classList.remove('wording');
  };
})();
