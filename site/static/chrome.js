// The bar every page shares: views, language and theme, as in the console.

import { lang, setLang } from './js/ui.js';
import { t } from './strings.js';

export function chrome(page, { relabel, repaint }) {
  const button = document.getElementById('theme');
  const apply = (name) => {
    document.documentElement.dataset.theme = name;
    button.textContent = name === 'ink' ? t('theme.paper') : t('theme.ink');
  };
  const label = () => {
    document.documentElement.lang = lang;
    document.querySelector('.mark').textContent = t('nav.mark');
    for (const a of document.querySelectorAll('.views a')) {
      a.textContent = t(`nav.${a.dataset.view}`);
      if (a.dataset.view === page) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    }
    for (const b of document.querySelectorAll('[data-lang]')) b.setAttribute('aria-pressed', String(b.dataset.lang === lang));
    apply(document.documentElement.dataset.theme);
  };
  label(); // first.js has already set the theme
  button.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'ink' ? 'paper' : 'ink';
    localStorage.setItem('futu-algo.theme', next);
    apply(next);
    repaint?.();
  });
  for (const b of document.querySelectorAll('[data-lang]')) {
    b.addEventListener('click', () => {
      if (b.dataset.lang === lang) return;
      setLang(b.dataset.lang);
      label();
      relabel();
    });
  }
}
