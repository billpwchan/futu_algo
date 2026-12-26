// The review: a broker's file in, and what its trades did against doing nothing out. The file,
// the prices and the sums all stay in this page; the only thing fetched is a whole year's
// price table, the same one for everybody.

import { h, lang, pct, copy, s } from '../js/ui.js';
import { t } from '../strings.js';
import './strings.js';
import { chrome } from '../chrome.js';
import { readFile, ReadError } from '../review/readers.js';
import { readTable } from '../review/table.js';
import { opening, review, years as yearsOf } from '../review/review.js';
import { gapCurve, stems, priceLine } from './charts.js';
import { axis, cash, code, count, date, month, priceOf } from './format.js';
import { openCard } from './card.js';
import { ask } from './ask.js';
import { keyOf } from './odds.js';
import { year } from './year.js';

const view = document.getElementById('view');
const state = {
  sample: true, name: '', ledger: null, report: null, table: null, year: null, base: null,
  error: null, busy: false, open: null, all: false, allRows: false,
};
const tables = new Map();
let names = {};
let index = { years: [] };

// ------------------------------------------------------------------ reading

function table(url) {
  if (!tables.has(url)) {
    const job = fetch(url).then((r) => {
      if (!r.ok) throw new ReadError('prices');
      return r.arrayBuffer();
    }).then(readTable);
    job.catch(() => tables.delete(url));
    tables.set(url, job);
  }
  return tables.get(url);
}

function setError(err) {
  const code = err instanceof ReadError ? err.code : 'prices';
  const d = err?.detail;
  const list = Array.isArray(d) ? d.filter(Boolean).slice(0, 12).join(lang === 'en' ? ', ' : '、') : '';
  const key = code === 'columns' && !list ? 'type' : code;
  state.error = { key: ['columns', 'empty', 'market', 'years', 'only_carried', 'after', 'prices'].includes(key) ? key : 'type', vars: { cols: list, ...(d && !Array.isArray(d) ? d : {}), ...(d?.d ? { d: date(d.d) } : {}) } };
}

async function take(name, buffer) {
  state.error = null;
  const slow = setTimeout(() => { state.busy = true; render(); }, 200);
  try {
    // A picture or a PDF has no header row to complain about.
    const head = new Uint8Array(buffer, 0, Math.min(buffer.byteLength, 4096));
    if (!(head[0] === 0x50 && head[1] === 0x4b) && !(head[0] >= 0xfe) && head.some((b) => b < 9)) throw new ReadError('type');
    const ledger = await readFile(name, buffer);
    const all = yearsOf(ledger);
    if (!all.length) throw new ReadError('empty');
    if (!ledger.trades.some((x) => x.market)) throw new ReadError('market');
    const year = opening(ledger, index.years);
    if (!year) throw new ReadError('years', { y: all.at(-1), first: index.years[0] });
    const prices = await table(`data/prices-${year}.bin`);
    Object.assign(state, { sample: false, name, ledger, base: ledger.base, year, table: prices, open: null, all: false, allRows: false });
    state.report = review(ledger, prices, { year });
    window.scrollTo(0, 0);
  } catch (err) {
    if (!(err instanceof ReadError)) console.error(err);
    setError(err);
  } finally {
    clearTimeout(slow);
    state.busy = false;
    render();
  }
}

async function takeFile(file) {
  if (file) await take(file.name, await file.arrayBuffer());
}

async function openSample(first) {
  const [file, prices] = await Promise.all([
    fetch('samples/futu-annual-2025.xlsx').then((r) => r.arrayBuffer()), table('samples/prices-2025.bin'), first]);
  const ledger = await readFile('sample.xlsx', file);
  Object.assign(state, { sample: true, name: '', ledger, base: ledger.base, year: 2025, table: prices, open: null, all: false, allRows: false, error: null });
  state.report = review(ledger, prices, { year: 2025 });
  render();
}

async function again(change) {
  Object.assign(state, change, { open: null });
  if (!state.sample) state.table = await table(`data/prices-${state.year}.bin`);
  state.report = review({ ...state.ledger, base: state.base }, state.table, { year: state.year });
  render();
}

/** A stock's weekly closes in today's shares, and what turns an old trade price into them. */
function weekly(key) {
  const tb = state.table;
  const scale = (day) => tb.splits(key).reduce((a, [d, ratio]) => (d > day ? a / ratio : a), 1);
  const raw = tb.has(key) ? tb.closes(key) : [];
  const closes = tb.grid.map((d, i) => (raw[i] > 0 ? raw[i] * scale(d) : null));
  if (tb.has(key) && closes.at(-1) != null) closes[closes.length - 1] = tb.last(key);
  return { days: tb.grid, closes, scale };
}

// ------------------------------------------------------------------ words

/** The Hong Kong stock somebody means by its name, in any of the three languages. */
const byName = (text) => {
  const x = text.trim().toLowerCase();
  const hit = Object.entries(names).find(([, row]) => row.some((n) => n && n.toLowerCase() === x));
  return hit ? `${hit[0]}.HK` : null;
};

/** The stock somebody means, as far as its market: a code, a ticker, or the beginning of a Hong Kong name. */
const known = (text) => {
  const x = text.trim().toLowerCase();
  if (!x) return null;
  const key = keyOf(x) ?? byName(x);
  if (key) return { key, market: key.endsWith('.HK') ? 'HK' : 'US' };
  const rows = Object.values(names);
  if (rows.some((row) => row.some((n) => n?.toLowerCase().startsWith(x)))) return { key: null, market: 'HK' };
  return x.length > 1 && rows.length ? { key: null, market: 'US' } : null;
};

const nameOf = (key, given) => {
  const row = names[key.slice(0, 5)];
  if (/^\d{5}\.HK$/.test(key) && row) return row[['en', 'zh-Hans', 'zh-Hant'].indexOf(lang)] || row[0];
  return given && given !== key ? given : code(key);
};
const nm = (x) => nameOf(x.key, x.name);
const m = (x, o) => cash(x, state.report.base, o);
const tradeWord = (x) => t(x.side > 0 ? 'r.buy1' : 'r.sell1', { s: nm(x) });

function reading(i) {
  const x = state.report.trades[i];
  return [
    h('b', null, m(x.score)), `${date(x.day)} ${t(x.side > 0 ? 'r.buy' : 'r.sell')} ${nm(x)} ${count(x.qty)} @ ${priceOf(x.price)}`,
    x.after == null ? null : t('r.since', { x: pct(x.after, 0) }),
  ].filter(Boolean).map((z) => h('span', null, z));
}

// ------------------------------------------------------------------ pieces

function picker(label, cls) {
  const input = h('input', { type: 'file', accept: '.xlsx,.csv,.tsv,.txt', hidden: true, 'aria-label': t('r.pick') });
  input.addEventListener('change', () => { takeFile(input.files[0]); input.value = ''; });
  return [h('button', { type: 'button', class: cls, onclick: () => input.click() }, h('span', null, label)), input];
}

/** Rows with a bar each, all from one zero. rows: [{label, value, text, note?, fill?, strong?, gap?}] */
function bars(rows, { note } = {}) {
  const lo = Math.min(0, ...rows.map((r) => r.value));
  const hi = Math.max(0, ...rows.map((r) => r.value));
  const at = (v) => ((v - lo) / (hi - lo || 1)) * 100;
  return [h('div', { class: 'bars' }, ...rows.map((r) => h('div', { class: `bar-row${r.strong ? ' strong' : ''}${r.gap ? ' gap' : ''}` },
    h('span', { class: 'bar-name' }, r.label, r.note ? h('small', null, r.note) : null),
    h('span', { class: 'bar-track', 'aria-hidden': 'true' },
      h('i', { style: `left:${Math.min(at(0), at(r.value))}%;width:${Math.max(Math.abs(at(r.value) - at(0)), 0.4)}%;${r.fill ? `background:var(${r.fill})` : ''}` }),
      h('u', { style: `left:${at(0)}%` })),
    h('span', { class: 'bar-value' }, r.text)))),
  note ? h('p', { class: 'aside' }, note) : null];
}

const block = (title, cls, ...body) => h('section', { class: `block ${cls || ''}` }, h('h2', null, title), ...body);

function hero(r) {
  const n = r.counts.trades;
  const a = r.account?.pct;
  const readout = h('p', { class: 'readout', 'aria-live': 'off' });
  const rest = () => readout.replaceChildren(t('r.curve'));
  rest();
  const holder = h('div', { class: 'wide' });
  draw(holder, (width) => gapCurve({
    points: r.curve, width, bleed: edge(), height: width < 640 ? 270 : Math.max(300, Math.min(400, innerHeight * 0.42)),
    ends: { nothing: [t('r.nothing'), a ? pct(a.nothing) : ''], you: [t(state.sample ? 'r.this' : 'r.you'), a ? pct(a.you) : ''] },
    fmt: axis, month, label: `${t('r.curve')}: ${m(r.total)}`,
    onpoint: (i) => {
      if (i == null) { rest(); return; }
      const [day, gap] = r.curve[i];
      const from = i ? r.curve[i - 1][0] : r.start;
      const did = r.trades.filter((x) => x.day > from && x.day <= day);
      const words = did.slice(0, 4).map(tradeWord).join(lang === 'en' ? ', ' : '、') + (did.length > 4 ? ` +${did.length - 4}` : '');
      readout.replaceChildren(...[h('b', null, m(gap)), date(day), did.length ? t('r.week', { x: words }) : null].filter(Boolean).map((z) => h('span', null, z)));
    },
  }));
  return h('section', { class: 'hero' },
    h('p', { class: 'figure' }, m(r.total)),
    h('p', { class: 'caption' }, t(r.total < 0 ? 'r.cap.neg' : 'r.cap.pos', { n, y: r.year })),
    ...beside(r),
    readout, holder);
}

function each(r) {
  const readout = h('p', { class: 'readout' });
  const rest = () => readout.replaceChildren(
    h('span', { class: 'key' }, h('i', { class: 'dot full' }), t('r.buy')), h('span', { class: 'key' }, h('i', { class: 'dot' }), t('r.sell')),
    h('span', null, t('r.each_note', { d: date(r.end) })));
  rest();
  const holder = h('div', { class: 'wide' });
  draw(holder, (width) => stems({
    marks: r.trades.map((x) => ({ day: x.day, value: x.score, buy: x.side > 0, tag: tradeWord(x) })),
    from: r.start, to: r.end, width, bleed: edge(), height: width < 640 ? 260 : 320, month, label: t('r.each'),
    onmark: (i) => (i == null ? rest() : readout.replaceChildren(...reading(i))),
    onpick: (i) => { if (matchMedia('(hover: hover)').matches) openStock(r.trades[i].key); },
  }));
  const w = r.without_worst;
  return block(t('r.each'), 'each', readout, holder,
    w ? h('p', { class: 'say' }, t(w.k === 1 ? 'r.worst1' : 'r.worst', { k: w.k, x: m(w.total) })) : null);
}

function openStock(key) {
  state.open = state.open === key ? null : key;
  const old = document.querySelector('.stocks');
  if (!old) return;
  old.replaceWith(stocks(state.report));
  const tile = state.open && document.querySelector('.tile.open');
  if (tile) {
    const b = tile.getBoundingClientRect();
    if (b.top < 80 || b.bottom > innerHeight) tile.scrollIntoView({ block: b.height > innerHeight - 100 ? 'start' : 'center', behavior: 'instant' });
    tile.querySelector('.tile-head').focus({ preventScroll: true });
  }
}

function tile(r, st) {
  const open = state.open === st.key;
  const mine = r.trades.filter((x) => x.key === st.key);
  const line = weekly(st.key);
  const head = h('button', { type: 'button', class: 'tile-head', 'aria-expanded': String(open), onclick: () => openStock(st.key) },
    h('span', { class: 'tile-name' }, nm(st), nm(st) === code(st.key) ? null : h('small', null, code(st.key))),
    h('span', { class: 'tile-score' }, m(st.score)));
  const holder = h('div', { class: 'tile-plot' });
  const readout = open ? h('p', { class: 'readout' }) : null;
  const marks = mine.map((x) => ({ day: x.day, buy: x.side > 0, value: x.value, price: x.price * line.scale(x.day) }));
  const rest = () => readout?.replaceChildren(
    h('span', { class: 'key' }, h('i', { class: 'dot full' }), t('r.buy')), h('span', { class: 'key' }, h('i', { class: 'dot' }), t('r.sell')));
  rest();
  draw(holder, (width) => priceLine({
    days: line.days, closes: line.closes, marks, width, height: open ? Math.min(260, Math.max(180, width * 0.3)) : 96, small: !open, label: nm(st),
    onpoint: open ? (i) => (i == null ? rest() : readout.replaceChildren(h('span', null, h('b', null, priceOf(line.closes[i]))), h('span', null, date(line.days[i])))) : null,
  }));
  if (!open) holder.addEventListener('click', () => openStock(st.key));
  return h('div', { class: `tile${open ? ' open' : ''}` }, head, readout, holder,
    open ? h('div', { class: 'ledger-wrap' }, h('table', { class: 'ledger own' },
      h('thead', null, h('tr', null, h('th', { class: 'txt' }, t('r.col.day')), h('th', { class: 'txt' }, t('r.col.side')),
        h('th', { class: 'num' }, t('r.col.price')), h('th', { class: 'num' }, t('r.col.since')), h('th', { class: 'num' }, t('r.col.effect')))),
      h('tbody', null, ...mine.map((x) => h('tr', null,
        h('td', { class: 'txt' }, date(x.day)), h('td', { class: 'txt' }, `${t(x.side > 0 ? 'r.buy' : 'r.sell')} ${count(x.qty)}`),
        h('td', { class: 'num fig' }, priceOf(x.price)), h('td', { class: 'num fig' }, x.after == null ? '' : pct(x.after)),
        h('td', { class: 'num fig' }, m(x.score))))))) : null);
}

function stocks(r) {
  const ranked = [...r.stocks].sort((a, b) => Math.abs(b.score) - Math.abs(a.score));
  const limit = innerWidth < 640 ? 6 : 9;
  const chosen = state.all ? ranked : ranked.slice(0, limit);
  if (state.open && !chosen.some((x) => x.key === state.open)) chosen.push(ranked.find((x) => x.key === state.open));
  return block(t('r.stocks'), 'stocks',
    h('div', { class: 'tiles' }, ...chosen.map((x) => tile(r, x))),
    ranked.length > limit ? h('button', {
      type: 'button', class: 'more', onclick: () => { state.all = !state.all; document.querySelector('.stocks').replaceWith(stocks(r)); },
    }, state.all ? t('r.fewer') : t('r.all', { n: ranked.length })) : null);
}

function parts(r) {
  const p = r.parts;
  const trips = Object.values(r.holds);
  const won = trips.reduce((a, x) => a + x.trips, 0);
  return block(t(r.total < 0 ? 'r.parts' : 'r.parts_up'), '', ...bars([
    ...['trips_won', 'trips_lost', 'kept', 'sold', 'fees'].filter((k) => Math.abs(p[k]) > 0.005 && (won || !k.startsWith('trips')))
      .map((k) => ({ label: t(`p.${k}`), value: p[k], text: m(p[k]), fill: '--taken' })),
    { label: t('p.total'), value: r.total, text: m(r.total), strong: true, gap: true },
  ], { note: won ? t('p.note') : null }));
}

function after(r) {
  const a = r.after_sell;
  if (!a.n) return null;
  return block(t('r.after'), '', ...bars([
    a.up ? { label: t('a.missed', { n: a.up }), value: -a.missed, text: m(-a.missed) } : null,
    a.n > a.up ? { label: t('a.dodged', { n: a.n - a.up }), value: a.dodged, text: m(a.dodged), fill: '--taken' } : null,
  ].filter(Boolean), { note: t('a.note', { d: date(r.end) }) }));
}

function against(r) {
  const a = r.account?.pct;
  const you = t(state.sample ? 'r.this' : 'r.you');
  const rows = a
    ? [[you, a.you, true], [t('r.nothing'), a.nothing], ['VOO', a.VOO], ['02800.HK', a['02800.HK']]]
    : [[you, r.total, true], [t('r.nothing'), 0], ['VOO', r.index.VOO], ['02800.HK', r.index['02800.HK']]];
  return block(t('r.index'), '', ...bars(rows.filter((x) => x[1] != null).map(([k, v, strong]) => ({
    label: t(`i.${k}`) === `i.${k}` ? k : t(`i.${k}`), value: v, text: a ? pct(v) : m(v), strong, fill: strong ? null : '--taken',
  })), { note: t(a ? 'i.note' : 'i.note_fills') }));
}

function holds(r) {
  const rows = ['d0', 'w1', 'm1', 'm3', 'long'].map((k) => [k, r.holds[k]]).filter(([, x]) => x?.trips);
  if (!rows.length) return null;
  return block(t('r.holds'), '', ...bars(rows.map(([k, x]) => ({
    label: t(`h.${k}`), note: t('h.of', { a: x.won, b: x.trips }), value: x.pnl, text: m(x.pnl), fill: '--taken',
  })), { note: t('h.note') }));
}

function costs(r) {
  const c = r.costs;
  // Some files list only the commission; stamp duty worked out from the schedule is then more than
  // the file's own total, and no split of that total is true.
  const hk = c.hk && c.hk.stamp + c.hk.exchange <= c.total * 1.01 ? c.hk : null;
  const rest = c.hk && !hk ? 0 : c.total - (hk ? hk.stamp + hk.exchange + hk.broker : 0);
  const rows = [['stamp', hk?.stamp, '--stamp'], ['exchange', hk?.exchange], ['broker', hk?.broker], ['rest', rest]]
    .filter((x) => x[1] > 0.005).map(([k, v, fill]) => ({ label: t(`c.${k}`), value: v, text: m(v, { sign: false }), fill: fill || '--taken' }));
  if (c.total < 0.005) return null;
  return block(t('r.costs'), 'costs', ...bars(rows, {
    note: t('c.note', { x: m(c.total, { sign: false }), t: m(c.turnover, { sign: false }), p: pct(c.rate, 2).replace('+', '') }),
  }));
}

/** What the reader has to know about the numbers, as [code, sentence]; one sentence for all the stocks of a kind. */
function caveats(r) {
  const group = new Map();
  for (const w of r.warnings) {
    if (!group.has(w.code)) group.set(w.code, []);
    group.get(w.code).push(w);
  }
  return [...group].map(([c, list]) => {
    const keys = list.map((w) => w.key).filter(Boolean);
    const some = keys.slice(0, 4).map((k) => nameOf(k, r.stocks.find((x) => x.key === k)?.name)).join(lang === 'en' ? ', ' : '、');
    if (list[0].near) {
      // An order filled in parts is one thing to say.
      const each = [...new Set(list.map((w) => t('w.price_at', { s: nameOf(w.key), d: date(w.day), p: priceOf(w.price), m: priceOf(w.near) })))];
      const at = each.slice(0, 3).join(lang === 'en' ? '; ' : '；');
      return [c, t(`w.${c}`, { x: each.length > 3 ? t('w.more', { x: at, n: each.length - 3, m: each.length }) : at })];
    }
    if (c === 'dates') return [c, t('w.dates', { x: list[0].example })];
    const x = keys.length > 4 ? t('w.more', { x: some, n: keys.length - 4, m: keys.length }) : some;
    return [c, t(`w.${c}`, { x, n: list[0].n ?? list.length, d: date(r.end), c: (list[0].ccy ?? []).map((x) => x || '?').join(', '), p: list[0].share ? pct(list[0].share) : '' })];
  });
}
/** The ones that change the big number itself, so they stand beside it: first what is not in it, then what may be off. */
const WEIGHTY = [
  'price_left', 'skipped', 'no_rate', 'after_table', 'carried', 'mismatch', 'expired_blind', 'expired', 'price_odd', 'amount', 'repeats', 'unpriced', 'stale', 'spin', 'dates',
];

/** One or two are read at once; of more, the first is, and the rest are a line to open. */
function beside(r) {
  const all = caveats(r).filter(([c]) => WEIGHTY.includes(c)).sort((a, b) => WEIGHTY.indexOf(a[0]) - WEIGHTY.indexOf(b[0]))
    .map(([, x]) => h('p', { class: 'caveat' }, x));
  if (all.length < 3) return all;
  return [all[0], h('details', { class: 'caveats' }, h('summary', null, t('w.rest', { n: all.length - 1 })), ...all.slice(1))];
}

function notes(r) {
  const out = [];
  if (state.sample) out.push(t('n.sample'));
  out.push(...caveats(r).filter(([c]) => !WEIGHTY.includes(c)).map(([, x]) => x));
  if (r.account && Math.abs(r.account.other) >= 1) out.push(t('n.other', { x: m(r.account.other, { sign: r.account.other < 0 }) }));
  out.push(t('n.prices'));
  if (r.trades.some((x) => !x.key.endsWith('.HK'))) out.push(t(state.ledger.flows.some((f) => f.kind === 'tax') ? 'n.tax' : 'n.tax30'));
  return block(t('r.notes'), 'notes', h('ul', null, ...out.map((x) => h('li', null, x))));
}

function how() {
  const cmd = (text) => {
    const label = s('r.copy');
    const b = h('button', { type: 'button' }, label);
    b.addEventListener('click', () => copy(text, b, label));
    return h('div', { class: 'cmd' }, h('code', null, text), b);
  };
  const p = (k) => h('p', null, t(k));
  return h('section', { class: 'block how', id: 'how' }, h('h2', null, t('r.where_h')),
    h('div', { class: 'hows' },
      h('div', null, h('h3', null, t('x.futu')), p('x.futu1'), p('x.futu2')),
      h('div', null, h('h3', null, t('x.ibkr')), p('x.ibkr1')),
      h('div', null, h('h3', null, t('x.any')), p('x.any1'), h('p', null, h('a', { href: 'samples/template.csv', download: 'trades.csv' }, t('x.template')))),
      h('div', null, h('h3', null, t('x.cli')), p('x.cli1'), cmd('uvx futu-algo review statement.xlsx'))));
}

function header(r) {
  if (state.sample) {
    return h('div', { class: 'intro' },
      h('h2', { class: 'title' }, t('r.title')),
      h('p', { class: 'lead' }, t('r.lead')),
      h('div', { class: 'take' }, ...picker(t('r.pick'), 'go pick'),
        h('p', null, t('r.kinds'), h('br'), h('span', { class: 'quiet' }, t('r.private')), ' ', h('a', { href: '#how' }, t('r.where')))));
  }
  const all = yearsOf(state.ledger).map(Number).filter((y) => index.years.includes(y));
  const ccys = [...new Set(state.ledger.trades.map((x) => x.ccy))].filter((c) => ['HKD', 'USD'].includes(c));
  const choice = (list, now, set, word) => (list.length > 1 ? h('div', { class: 'choices small', role: 'group' }, ...list.map((x) => h('button', {
    type: 'button', 'aria-pressed': String(x === now), onclick: () => set(x),
  }, word(x)))) : null);
  return h('div', { class: 'mine' },
    h('div', { class: 'who' },
      h('h1', null, r.complete ? t('r.year', { y: r.year }) : t('r.until', { y: r.year, d: date(r.end) })),
      h('p', { class: 'meta' }, ...[t(`r.src.${r.source}`), t('r.trades', { n: r.counts.trades }), state.name].filter(Boolean).map((x) => h('span', null, x))),
      h('div', { class: 'picks' }, choice(all, state.year, (year) => again({ year }), (y) => String(y)),
        choice(ccys.length > 1 ? ccys : [], state.base, (base) => again({ base }), (c) => c))),
    h('div', { class: 'acts' }, ...picker(t('r.another'), ''), h('button', { type: 'button', onclick: () => openSample() }, t('r.back'))));
}

// ------------------------------------------------------------------ page

/** The page's side margin: the wide charts reach across it to the window's edge. */
const edge = () => parseFloat(getComputedStyle(view.parentElement).paddingLeft) || 0;

let drawings = [];
function draw(holder, make) { drawings.push([holder, make]); }
function paint() {
  drawings = drawings.filter(([el]) => el.isConnected);
  for (const [el, make] of drawings) {
    const w = Math.floor(el.clientWidth);
    if (w > 0 && el.dataset.w !== String(w)) { el.dataset.w = String(w); el.replaceChildren(make(w)); }
  }
}
new MutationObserver(paint).observe(view, { childList: true, subtree: true });
addEventListener('resize', () => requestAnimationFrame(paint));

function render() {
  document.title = t(state.sample ? 'r.page' : 'r.title');
  document.getElementById('first').hidden = !state.sample;
  drawings = [];
  const r = state.report;
  if (!r) return;
  view.replaceChildren(h('div', { class: `review${state.busy ? ' busy' : ''}` },
    header(r),
    state.error ? h('p', { class: 'sheet-error', role: 'alert' }, t(`e.${state.error.key}`, state.error.vars)) : null,
    state.busy ? h('p', { class: 'sheet-wait', role: 'status' }, t('r.reading')) : null,
    h('div', { class: 'statement' },
      h('div', { class: 'strip' }, state.sample ? h('p', { class: 'which' }, t('r.sample')) : h('span'),
        h('button', { type: 'button', class: 'share', onclick: () => openCard({ report: r, sample: state.sample, name: nameOf }) }, t('r.share'))),
      hero(r), each(r), stocks(r),
      h('div', { class: 'pairs' }, parts(r), after(r), against(r), holds(r), costs(r), notes(r))),
    how()));
}

addEventListener('dragover', (e) => { e.preventDefault(); document.body.classList.add('dragging'); });
addEventListener('dragleave', (e) => { if (!e.relatedTarget) document.body.classList.remove('dragging'); });
addEventListener('drop', (e) => {
  e.preventDefault();
  document.body.classList.remove('dragging');
  takeFile(e.dataTransfer?.files?.[0]);
});
addEventListener('paste', (e) => {
  const file = e.clipboardData?.files?.[0];
  const text = e.clipboardData?.getData('text/plain') || '';
  if (file) takeFile(file);
  else if (/\n/.test(text.trim())) take('', new TextEncoder().encode(text).buffer);
});

// A file can be chosen on the first screen before this script is here to take it.
const early = view.querySelector('input[type=file]');
let waiting = early?.files[0] ?? null;
early?.addEventListener('change', () => { if (state.report) takeFile(early.files[0]); else [waiting] = early.files; });

const load = (url, set) => fetch(url).then((r) => (r.ok ? r.json() : null)).then((x) => { if (x) set(x); }).catch(() => {});
const lists = Promise.all([load('data/names-hk.json', (x) => { names = x; }), load('data/years.json', (x) => { index = x; })]);
const past = year({ known, name: (key) => nameOf(key) });
lists.then(past.reword);
const next = ask({
  load: (y) => table(`data/prices-${y}.bin`), index: () => lists.then(() => index), name: (key) => nameOf(key), find: byName,
});
const tabs = [...document.querySelectorAll('[data-open]')];
const label = () => { for (const b of tabs) b.textContent = t(b.dataset.t, window.season(lang)); };
const show = (which) => {
  document.documentElement.dataset.first = which;
  for (const b of tabs) b.setAttribute('aria-pressed', String(b.dataset.open === which));
};
for (const b of tabs) b.addEventListener('click', () => show(b.dataset.open));
show(document.documentElement.dataset.first);
label();
chrome('review', { relabel: () => { label(); past.reword(); next(); render(); }, repaint: past.repaint });
await openSample(lists);
if (waiting) await takeFile(waiting);
