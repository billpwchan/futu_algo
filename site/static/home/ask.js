// The first thing on the page: say what you are about to do. The answer never changes; what stocks
// did after a move like this one stands under it.

import { copy, h, lang, s } from '../js/ui.js';
import { t } from '../strings.js';
import { dayNumber } from '../review/table.js';
import { date, priceOf } from './format.js';
import { keyOf, moved, oddsOf, WEEKS } from './odds.js';

const whole = (x) => `${Math.round(Number((x * 100).toFixed(6)))}%`;

function moves({ low, high }) {
  if (low == null) return t('a.fell_over', { x: whole(-high) });
  if (high == null) return t('a.rose_over', { x: whole(low) });
  if (low < 0 && high > 0) return t('a.flat', { x: whole(high) });
  const [a, b] = [Math.abs(low), Math.abs(high)].sort((x, y) => x - y);
  return t(low > 0 ? 'a.rose' : 'a.fell', { a: Math.round(a * 100), b: whole(b) });
}

/** Wires the section up. `load(year)` gives a year's table, `index` the years there are, `name` a stock's name,
 *  `find` a Hong Kong stock by its name. Returns what to call when the language changes. */
export function ask({ load, index, name, find }) {
  const root = document.getElementById('ask');
  const form = root.querySelector('form');
  const why = root.querySelector('.lead');
  const cmd = root.querySelector('.cmd code');
  const button = root.querySelector('.cmd button');
  const link = h('button', { type: 'button', class: 'link' });
  let said = null; // { key, close, day, move, odds }, { stale, day }, { none } or { failed }
  let data = null;
  let turn = 0;

  // A Chinese name takes no space before the next word; a code does.
  const spaced = (text) => (lang === 'en' ? text : text.replace(/([\u4e00-\u9fff]) (?=[\u4e00-\u9fff])/g, '$1'));

  const because = () => {
    if (!said) return t('a.lead');
    if (said.none) return t('a.none', { x: said.none });
    if (said.failed) return t('e.prices');
    if (said.stale) return spaced(t('a.stale', { name: name(said.stale), d: date(said.day) }));
    const way = Math.abs(said.move) < 0.005 ? 'same' : said.move > 0 ? 'up' : 'down';
    const parts = [t(`a.moved_${way}`, { name: name(said.key), x: whole(Math.abs(said.move)), p: priceOf(said.close), d: date(said.day) })];
    const o = said.odds;
    if (o) {
      parts.push(t('a.odds', { kind: t(`a.kind.${o.kind}`), moved: moves(o), cash: whole(o.cash), index: whole(o.index),
        fund: t(`a.fund.${o.market}`), n: o.cases.toLocaleString('en-US'), year: Number(data.from.slice(0, 4)) + 1 }));
    }
    return spaced(parts.join(lang === 'en' ? ' ' : ''));
  };

  const words = () => {
    for (const el of root.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t);
    for (const a of root.querySelectorAll('[data-doc]')) {
      a.href = `https://github.com/billpwchan/futu_algo/blob/master/docs/${a.dataset.doc}${lang === 'en' ? '' : '.zh-CN'}.md`;
    }
    form.symbol.setAttribute('aria-label', t('a.symbol'));
    form.do.setAttribute('aria-label', t('a.do'));
    button.textContent = s('r.copy');
    say();
  };

  // An answer has an address, for whoever asks you the same thing.
  const say = () => {
    link.textContent = t('a.link');
    why.replaceChildren(because(), ...(said?.key ? [' ', link] : []));
  };
  const address = () => `${location.pathname}?${form.do.value}=${encodeURIComponent(said.key.replace('.HK', ''))}`;

  const command = () => {
    const text = form.symbol.value.trim();
    const key = keyOf(text) ?? find(text) ?? 'NVDA';
    cmd.textContent = `uvx futu-algo ask ${form.do.value} 100 ${key}`;
  };

  async function answer() {
    const text = form.symbol.value.trim();
    if (!text) { form.symbol.focus(); return; }
    turn += 1;
    const mine = turn;
    const slow = setTimeout(() => { if (mine === turn) root.classList.add('busy'); }, 150);
    try {
      const { years } = await index();
      data ??= await fetch('data/odds.json').then((r) => { if (!r.ok) throw new Error(`odds.json ${r.status}`); return r.json(); });
      const tables = [await load(years.at(-1))];
      if (tables[0].days[0] > dayNumber(tables[0].end) - WEEKS * 7 && years.length > 1) tables.unshift(await load(years.at(-2)));
      const key = [keyOf(text), find(text)].find((k) => k && tables.at(-1).has(k));
      const move = key ? moved(tables, key) : null;
      if (mine !== turn) return;
      const now = tables.at(-1);
      const old = key && now.head.stale?.[key];
      said = old ? { stale: key, day: old } : move == null ? { none: text }
        : { key, move, close: now.last(key), day: now.end, odds: oddsOf(data, key, move) };
    } catch (err) {
      if (mine !== turn) return;
      console.error(err);
      said = { failed: true };
    } finally {
      clearTimeout(slow);
      if (mine === turn) root.classList.remove('busy');
    }
    say();
    command();
    if (said.key) history.replaceState(null, '', address());
  }

  form.addEventListener('submit', (e) => { e.preventDefault(); answer(); });
  form.addEventListener('input', command);
  button.addEventListener('click', () => copy(cmd.textContent, button, s('r.copy')));
  link.addEventListener('click', () => copy(new URL(address(), location).href, link, t('a.link')));
  const asked = new URLSearchParams(location.search);
  const side = ['sell', 'buy'].find((x) => asked.get(x));
  if (side) { form.do.value = side; form.symbol.value = asked.get(side).slice(0, 40); answer(); }
  words();
  command();
  return words;
}
