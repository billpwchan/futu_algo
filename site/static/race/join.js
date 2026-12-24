// Entering the public standing from a fork. Every step has its own link, and is ticked off when GitHub shows it done.

import { h, lang } from '../js/ui.js';
import { w } from './words.js';

const REPO = 'billpwchan/futu_algo';
const API = 'https://api.github.com/repos';
const NAME = 'futu-algo.race.github';

async function get(path) {
  const r = await fetch(`${API}/${path}`, { headers: { Accept: 'application/vnd.github+json' } });
  if (r.status === 404 || r.status === 409) return null;
  if (!r.ok) throw new Error(`GitHub ${r.status}`);
  return r.json();
}

const text = (base64) => new TextDecoder().decode(Uint8Array.from(atob(base64.replace(/\s/g, '')), (c) => c.charCodeAt(0)));

/** How far a fork has come: 0 there is none, 1 there is one, 2 its daily run is on, 3 it has answered in `file`. */
async function look(login, file) {
  const fork = await get(`${login}/futu_algo`);
  if (!fork?.fork || (fork.source ?? fork.parent)?.full_name !== REPO) return { step: 0 };
  const [flows, answer] = await Promise.all([get(`${login}/futu_algo/actions/workflows`), get(`${login}/futu_algo/contents/${file}?ref=player`)]);
  if (answer?.content) return { step: 3, answer: JSON.parse(text(answer.content)) };
  return { step: flows?.workflows?.some((f) => f.path.endsWith('/play.yml') && f.state === 'active') ? 2 : 1 };
}

const orderOf = (o) => ({ side: o.side === 'buy' ? 'buy' : 'sell', symbol: String(o.symbol).slice(0, 12), name: '', shares: Number(o.shares) || 0, why: o.why ?? {} });

export function join({ season, session, ordersOf, copyable }) {
  let login = '';
  try { login = localStorage.getItem(NAME) ?? ''; } catch { /* asked again */ }
  let state = { step: 0 };
  let looked = false;
  const root = h('div', { class: 'enter' });
  const name = h('input', { name: 'login', autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false', maxlength: 80 });
  const button = h('button', { type: 'submit' });
  const news = h('p', { class: 'about', role: 'status' });
  const steps = h('ol', { class: 'todo' });

  const check = async () => {
    button.disabled = true;
    try {
      state = await look(login, `${season}/${session}/orders.json`);
      looked = true;
      news.textContent = '';
    } catch {
      news.textContent = w('j_limit');
    }
    button.disabled = false;
    draw();
  };

  const set = () => {
    const typed = name.value.trim().replace(/^@|^(https?:\/\/)?github\.com\//i, '').replace(/\/.*$/, '');
    if (!/^[A-Za-z0-9][A-Za-z0-9-]{0,38}$/.test(typed)) { name.focus(); return; }
    login = typed;
    name.value = login;
    try { localStorage.setItem(NAME, login); } catch { /* asked again */ }
    check();
  };

  function draw() {
    const out = (href, words) => h('a', { class: 'more', href, target: '_blank', rel: 'noopener' }, words);
    const mine = (path, words) => (login ? out(`https://github.com/${login}/futu_algo/${path}`, words) : null);
    const help = `https://github.com/${REPO}/blob/master/race/${lang === 'en' ? 'README.md' : 'README.zh-CN.md'}`;
    const run = 'actions/workflows/play.yml';
    name.placeholder = w('j_name');
    name.setAttribute('aria-label', w('j_name'));
    button.textContent = w('j_check');
    // The key is a secret, so the third step is known only by the answer.
    const rows = [
      [1, w('j1'), [out(`https://github.com/${REPO}/fork`, w('j1go'))]],
      [2, w('j2'), [mine(run, w('j2go'))]],
      [3, w('j3'), [mine('settings/secrets/actions/new', w('j3key')), mine('edit/master/race/trade.py', w('j3code')), out(help, w('j3help'))]],
      [3, w('j4'), [mine(run, w('j4go'))]],
    ];
    steps.replaceChildren(...rows.map(([needs, what, links]) => h('li', { class: state.step >= needs ? 'done' : null },
      h('span', { class: 'what' }, what), h('span', { class: 'links' }, links.filter(Boolean).flatMap((a, i) => (i ? [' ', a] : [a]))))));
    const answer = state.answer && Array.isArray(state.answer.orders) ? state.answer : null;
    root.replaceChildren(...[
      h('form', { class: 'login', onsubmit: (e) => { e.preventDefault(); set(); } }, name, button), news, steps,
      answer ? h('div', { class: 'got' }, h('p', null, w('j_in', { m: String(answer.model ?? '').slice(0, 60) })), ordersOf({ orders: answer.orders.slice(0, 10).map(orderOf) })) : null,
      looked && state.step === 0 ? h('p', { class: 'about' }, w('j_none', { u: login })) : null,
      h('p', { class: 'agent' }, w('j_agent')), copyable(w('j_say', { u: help })),
      h('p', { class: 'agent' }, w('j_own')), copyable('uvx futu-algo race "claude -p" --public'),
    ].filter(Boolean));
  }

  name.value = login;
  // Coming back from GitHub in the other tab is the moment something has changed.
  document.addEventListener('visibilitychange', () => { if (!document.hidden && login && state.step < 3) check(); });
  draw();
  if (login) check();
  return { root, draw };
}
