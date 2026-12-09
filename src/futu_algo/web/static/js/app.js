import { api, ApiError, setToken } from './api.js';
import * as run from './run.js';
import { h, lang, s, setLang } from './ui.js';
import * as verify from './verify.js';

const VIEWS = { verify, run };
const view = document.getElementById('view');
const themeButton = document.getElementById('theme');
let current = null;

function theme() {
  const saved = localStorage.getItem('futu-algo.theme');
  if (saved === 'paper' || saved === 'ink') return saved;
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'ink' : 'paper';
}

function applyTheme(name) {
  document.documentElement.dataset.theme = name;
  themeButton.textContent = name === 'ink' ? s('theme.paper') : s('theme.ink');
}

function chrome() {
  document.documentElement.lang = lang;
  for (const a of document.querySelectorAll('.views a')) {
    a.textContent = s(`nav.${a.dataset.view}`);
    if (a.dataset.view === current) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  for (const b of document.querySelectorAll('[data-lang]')) b.setAttribute('aria-pressed', String(b.dataset.lang === lang));
  applyTheme(document.documentElement.dataset.theme);
}

function route() {
  const name = (location.hash.replace(/^#\//, '') || 'verify').split('/')[0];
  const next = VIEWS[name] ? name : 'verify';
  if (next === current) return;
  if (current) VIEWS[current].unmount();
  current = next;
  chrome();
  view.replaceChildren();
  VIEWS[current].mount(view);
  window.scrollTo(0, 0);
}

async function liveDot() {
  try {
    const st = await api('/api/status');
    const running = st.engine && st.engine.state === 'running';
    document.querySelector('.views a[data-view="run"]').classList.toggle('live', Boolean(running));
  } catch { /* the views say what is wrong */ }
}

async function gate() {
  try {
    await api('/api/status');
    return true;
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) return true;
  }
  const input = h('input', { type: 'password', autocomplete: 'current-password', 'aria-label': s('gate.title') });
  const form = h('form', {
    class: 'gate',
    onsubmit: async (e) => {
      e.preventDefault();
      setToken(input.value.trim());
      if (await gate()) start();
    },
  }, h('h1', null, s('gate.title')), h('div', { class: 'line' }, input), h('button', { class: 'go', type: 'submit' }, h('span', null, s('gate.go'))));
  view.replaceChildren(form);
  input.focus();
  return false;
}

function start() {
  current = null;
  route();
  liveDot();
  setInterval(() => { if (!document.hidden) liveDot(); }, 10000);
}

applyTheme(theme());
chrome();
themeButton.addEventListener('click', () => {
  const next = document.documentElement.dataset.theme === 'ink' ? 'paper' : 'ink';
  localStorage.setItem('futu-algo.theme', next);
  applyTheme(next);
  if (current === 'verify') verify.repaint?.();
});
for (const b of document.querySelectorAll('[data-lang]')) {
  b.addEventListener('click', () => {
    if (b.dataset.lang === lang) return;
    setLang(b.dataset.lang);
    chrome();
    VIEWS[current]?.relabel();
  });
}
window.addEventListener('hashchange', route);
if (await gate()) start();
