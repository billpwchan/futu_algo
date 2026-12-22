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
  // Called at the end of the page. Until then a page that has to change its words is not shown.
  if (lang !== 'en') root.classList.add('wording');
  window.first = () => {
    const key = { 'zh-Hans': 'zh', 'zh-Hant': 'hant' }[lang];
    if (key) for (const el of document.querySelectorAll('[data-zh]')) el.textContent = el.dataset[key] ?? el.dataset.zh;
    for (const b of document.querySelectorAll('[data-lang]')) b.setAttribute('aria-pressed', String(b.dataset.lang === lang));
    const button = document.getElementById('theme');
    const [paper, ink] = { zh: ['浅色', '深色'], hant: ['淺色', '深色'] }[key] ?? ['Light', 'Dark'];
    button.textContent = root.dataset.theme === 'ink' ? paper : ink;
    root.classList.remove('wording');
  };
})();
