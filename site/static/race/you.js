// The visitor's row: the portfolio is the thing they press. Pressing a part sells it, the sentence under it buys, and
// the bar shows at once what they will hold.

import { h, isZh } from '../js/ui.js';
import { percent } from './chart.js';
import { MODELS, ModelError, ask, comeBack, decide, signIn, signOut, signedIn } from './model.js';
import { said, w } from './words.js';

const exact = (x) => `US$${x.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const dollars = (x) => `US$${Math.round(x).toLocaleString('en-US')}`;
const plain = (text) => text.toLowerCase().replace(/[\s.·-]/g, '');
const SHOWN = 14;

/** `seat` is what sit() gave; `strip` and `ordersOf` draw as they do for everybody; `changed` is called after every order. */
export function you({ seat, names, title, question, strip, ordersOf, until, changed }) {
  let side = 'sell';
  let thinking = null;

  const count = h('input', { name: 'n', inputmode: 'numeric', autocomplete: 'off', class: 'fig' });
  const stock = h('input', { name: 'symbol', autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'found' });
  const doing = h('select', { name: 'do' });
  const found = h('ul', { class: 'found', id: 'found', role: 'listbox', hidden: true });
  const go = h('button', { type: 'submit' });
  const form = h('form', { class: 'deal', novalidate: true });
  const about = h('p', { class: 'about', role: 'status' });
  const bar = h('div', { class: 'mine' });
  const list = h('div', { class: 'given' });
  const text = h('textarea', { rows: 1, maxlength: 600, name: 'words' });
  const which = h('select', { name: 'model' });
  const send = h('button', { type: 'submit' });
  const talk = h('form', { class: 'talk', novalidate: true });
  const told = h('p', { class: 'about', role: 'status' });
  const head = h('header');
  const body = h('div');
  const root = h('article', { class: 'player you', id: 'you' }, head, body);

  const chosen = () => {
    const typed = stock.value.trim();
    if (seat.row.has(typed.toUpperCase())) return typed.toUpperCase();
    const p = plain(typed);
    return p ? (seat.rows.find(([s, full]) => [names[s]?.[0], names[s]?.[1], full].some((x) => x && plain(x) === p))?.[0] ?? null) : null;
  };

  /** The line under the sentence: what is chosen and what it comes to, or why it cannot be done. */
  const describe = (rule) => {
    about.classList.toggle('wrong', Boolean(rule));
    if (rule) { about.textContent = w(`no_${rule}`); return; }
    const s = chosen();
    if (!s) { about.textContent = side === 'sell' ? w('press') : w('cashleft', { m: dollars(seat.cash()) }); return; }
    const [, , , close, , week, , , year] = seat.row.get(s);
    const n = Number(count.value) || 0;
    const most = seat.can(side, s);
    const parts = [title(s, seat.name(s)), exact(close)];
    if (week != null) parts.push(w('week', { x: percent(week, 1) }));
    if (year != null) parts.push(w('year', { x: percent(year, 1) }));
    if (n) parts.push(w('comes', { m: dollars(n * close) }));
    const tail = n > most ? ` ${w(side === 'sell' ? 'have' : 'most', { n: most.toLocaleString('en-US') })}` : '';
    about.textContent = `${parts.join(isZh() ? '，' : ', ')}${isZh() ? '。' : '.'}${tail}`;
  };

  const pick = (symbol) => {
    stock.value = symbol;
    close();
    const most = seat.can(side, symbol);
    count.value = most || '';
    describe(side === 'buy' && !most ? (seat.cash() < seat.price(symbol) ? 'cash' : 'quarter') : null);
  };

  const switchTo = (to) => {
    side = to;
    doing.value = to;
    stock.value = '';
    count.value = '';
    describe();
  };

  // ------------------------------------------------------------------ the list under the name

  let shown = [];
  let at = -1;
  const match = ([s, full], typed) => [s, full, names[s]?.[0], names[s]?.[1]].some((x) => x && plain(x).includes(typed));
  const rank = ([s, full], typed) => {
    const [a, b] = [plain(s), plain(names[s]?.[0] ?? full)];
    return [a === typed, b === typed, a.startsWith(typed), b.startsWith(typed), true].indexOf(true);
  };
  const close = () => {
    found.hidden = true;
    stock.setAttribute('aria-expanded', 'false');
    stock.removeAttribute('aria-activedescendant');
    at = -1;
  };
  const suggest = () => {
    const typed = plain(stock.value);
    if (side === 'sell') shown = seat.rows.filter((r) => seat.account.shares[r[0]] && (!typed || match(r, typed)));
    else if (typed) shown = seat.rows.filter((r) => match(r, typed)).sort((a, b) => rank(a, typed) - rank(b, typed));
    else {
      // Nothing typed yet: what fell and rose most this week, and the funds.
      const stocks = seat.rows.filter((r) => r[2] !== 'Fund' && r[5] != null).sort((a, b) => a[5] - b[5]);
      shown = [...stocks.slice(0, 4), ...stocks.slice(-4).reverse(), ...seat.rows.filter((r) => r[2] === 'Fund')];
    }
    shown = shown.slice(0, SHOWN);
    at = -1;
    found.replaceChildren(h('li', { class: 'cap', role: 'presentation' }, w('oneweek')), ...shown.map((r, i) => h('li', {
      role: 'option', id: `found-${i}`, onpointerdown: (e) => e.preventDefault(), onclick: () => { pick(r[0]); if (matchMedia('(pointer: fine)').matches) count.select(); else stock.blur(); },
    }, h('b', null, r[0]), h('span', { class: 'who' }, title(r[0], r[1])), h('span', { class: 'fig' }, exact(r[3])), h('span', { class: 'fig wk' }, r[5] == null ? '' : percent(r[5], 1)))));
    found.hidden = !shown.length;
    stock.setAttribute('aria-expanded', String(!found.hidden));
  };
  const point = (i) => {
    at = (i + shown.length) % shown.length;
    [...found.querySelectorAll('[role=option]')].forEach((li, k) => li.setAttribute('aria-selected', String(k === at)));
    found.querySelector(`#found-${at}`)?.scrollIntoView({ block: 'nearest' });
    stock.setAttribute('aria-activedescendant', `found-${at}`);
  };

  stock.addEventListener('focus', suggest);
  stock.addEventListener('blur', close);
  stock.addEventListener('input', () => {
    suggest();
    const s = chosen();
    count.value = s ? seat.can(side, s) || '' : '';
    describe();
  });
  stock.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (found.hidden) suggest();
      if (shown.length) point(at + (e.key === 'ArrowDown' ? 1 : at < 0 ? 0 : -1));
    } else if (e.key === 'Enter' && at >= 0) {
      e.preventDefault();
      pick(shown[at][0]);
    } else if (e.key === 'Escape') close();
  });
  count.addEventListener('input', () => { count.value = count.value.replace(/\D/g, ''); describe(); });
  doing.addEventListener('change', () => switchTo(doing.value));

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    if (!seat.open()) { draw(); return; }
    const typed = stock.value.trim();
    const symbol = chosen() ?? (typed && shown.length === 1 ? shown[0][0] : null);
    if (!symbol) { stock.focus(); describe(typed ? 'symbol' : null); return; }
    const most = seat.can(side, symbol);
    const n = Number(count.value) || most;
    if (side === 'buy' && n > most || !most) {
      count.value = most || '';
      describe(side === 'sell' ? 'held' : seat.cash() < n * seat.price(symbol) ? 'cash' : 'quarter');
      return;
    }
    const broken = seat.add(side, symbol, Math.min(n, most));
    if (broken) { describe(broken); return; }
    // What a sale brings in is there to be spent.
    switchTo(seat.cash() > 200 ? 'buy' : 'sell');
    draw();
    changed();
  });

  // ------------------------------------------------------------------ a sentence for a model

  const say = (...words) => told.replaceChildren(...words);
  const think = async () => {
    const since = Date.now();
    thinking = new AbortController();
    const { signal } = thinking;
    const stop = h('button', { type: 'button', class: 'link', onclick: () => thinking?.abort() }, w('stop'));
    const clock = h('span', { class: 'fig' });
    const tick = () => { clock.textContent = w('seconds', { s: Math.round((Date.now() - since) / 1000) }); };
    send.disabled = true;
    told.classList.remove('wrong');
    tick();
    say(w('thinking', { who: MODELS[which.selectedIndex][0] }), ' ', clock, ' ', stop);
    const timer = setInterval(tick, 1000);
    try {
      const content = ask({ question: await question(), words: text.value.trim(), account: seat.account, row: seat.row });
      const { answer, model } = await decide({ models: MODELS[which.selectedIndex][2], content, signal });
      const got = seat.take(answer, model);
      say(got.orders.length ? '' : w('modelnone'));
      changed();
    } catch (err) {
      const code = signal.aborted ? null : err instanceof ModelError ? err.code : 'failed';
      if (code === 'failed') console.warn(err);
      told.classList.toggle('wrong', Boolean(code));
      say(code ? w(`m_${code}`) : '', ...(code === 'privacy' ? [' ', h('a', { class: 'more', href: 'https://openrouter.ai/settings/privacy' }, 'OpenRouter')] : []));
    } finally {
      clearInterval(timer);
      send.disabled = false;
      thinking = null;
      draw();
    }
  };
  talk.addEventListener('submit', (e) => {
    e.preventDefault();
    if (thinking) return;
    if (signedIn()) think();
    else signIn({ words: text.value, model: which.selectedIndex }).catch(() => { told.classList.add('wrong'); say(w('m_failed')); });
  });

  // ------------------------------------------------------------------ drawing

  const label = () => {
    doing.replaceChildren(h('option', { value: 'sell' }, w('sell')), h('option', { value: 'buy' }, w('buy')));
    doing.value = side;
    doing.setAttribute('aria-label', w('do'));
    count.setAttribute('aria-label', w('howmany'));
    count.placeholder = '0';
    stock.setAttribute('aria-label', w('which'));
    stock.placeholder = w('which');
    go.textContent = w('add');
    text.placeholder = w('sentence');
    text.setAttribute('aria-label', w('or'));
    which.setAttribute('aria-label', w('model'));
    const was = Math.max(0, which.selectedIndex);
    which.replaceChildren(...MODELS.map(([m, cost]) => h('option', null, `${m} · ${cost ? w('costs', { m: `US$${cost.toFixed(2)}` }) : w('free')}`)));
    which.selectedIndex = was;
    send.textContent = signedIn() ? w('letit') : w('signin');
    const by = seat.said()?.model;
    head.replaceChildren(h('h3', null, h('i', { style: 'background:var(--you)' }), w('you')), ...(by ? [h('p', { class: 'quiet' }, by)] : []));
  };

  function draw() {
    label();
    const me = seat.player(w('you'));
    const day = me.days.find((d) => d.session === seat.session);
    const open = seat.open();
    bar.replaceChildren(strip(w('you'), me.holds, me.cash, 'var(--you)', open ? (symbol) => {
      switchTo(seat.account.shares[symbol] ? 'sell' : 'buy');
      pick(symbol);
      if (matchMedia('(pointer: fine)').matches) count.select();
    } : null));
    const link = (words, then) => h('button', { type: 'button', class: 'link', onclick: then }, words);
    const quiet = open && seat.undoable() ? [' ', link(w('undo'), () => { seat.undo(); draw(); changed(); })] : [];
    list.replaceChildren(...[
      day ? ordersOf(day, open ? (symbol) => { seat.remove(symbol); draw(); changed(); } : null) : null,
      ...(day?.refused ?? []).map((r) => h('p', { class: 'none' }, w('leftout', {
        o: `${w(r.side === 'buy' ? 'buy' : 'sell')} ${w('shares', { n: r.shares.toLocaleString('en-US') })} ${r.symbol}`, r: w(`no_${r.rule}`) }))),
      day && said(day.note) ? h('p', { class: 'note' }, said(day.note)) : null,
      open && (day || quiet.length) ? h('p', { class: 'none kept' }, day ? w('kept', { t: until() }) : null, quiet) : null,
    ].filter(Boolean));
    form.replaceChildren(doing, count, ...(isZh() ? [w('unit')] : []), h('span', { class: 'pick' }, stock, found), go);
    talk.replaceChildren(h('p', null, w('or'), signedIn() ? [' ', link(w('signout'), () => { signOut(); draw(); })] : null), text, h('div', null, which, send));
    body.replaceChildren(...(open ? [bar, form, about, list, talk, told] : [bar, list, h('p', { class: 'none' }, w('shut'))]));
    if (!thinking && !told.classList.contains('wrong') && !signedIn()) say(w('account'));
    describe();
  }

  draw();
  // Back from signing in: carry on with the sentence that was being asked.
  comeBack().then((asking) => {
    if (!asking) return;
    text.value = asking.words ?? '';
    which.selectedIndex = asking.model ?? 0;
    root.scrollIntoView({ block: 'center' });
    if (seat.open()) think();
  }).catch(() => { told.classList.add('wrong'); say(w('m_signin')); });
  return { root, draw };
}
