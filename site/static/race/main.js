// The race: who is ahead of doing nothing, what everybody does next, the visitor's own hand, and how to enter.

import { h, isZh, lang } from '../js/ui.js';
import { chrome } from '../chrome.js';
import { date, month } from '../home/format.js';
import { percent, race } from './chart.js';
import { join } from './join.js';
import { sit } from './seat.js';
import { said, w } from './words.js';
import { you } from './you.js';

const GITHUB = 'https://github.com/billpwchan/futu_algo';
// In the order the public players joined; the ones from forks who lead get what is left.
const COLORS = ['var(--p1)', 'var(--p2)', 'var(--p4)', 'var(--p5)', 'var(--p6)'];
const LEADERS = 2;
const FEW = 12;
const main = document.getElementById('view');
let data = null;
let entered = [];
let seat = null;
let mine = null;
let guide = null;
let names = {};
let waiting = true;

const get = async (name) => {
  const r = await fetch(`data/${name}.json`);
  if (!r.ok) throw new Error(`${name} ${r.status}`);
  return r.json();
};
const link = (href, words) => h('a', { href, class: 'more' }, words);
/** A company by the name Futu gives it in Chinese, when it has one. */
const title = (symbol, name) => (isZh() && names[symbol]?.[lang === 'zh-Hant' ? 1 : 0]) || name;
const color = (p) => COLORS[data.players.indexOf(p) % COLORS.length];

function hero() {
  const n = data.players.length;
  const own = seat?.played() ? seat.player(w('you')) : null;
  const lines = [
    { id: 'index', name: w('index'), color: 'var(--taken)', width: 2, values: data.index.ahead },
    ...data.players.map((p) => ({ id: p.id, name: p.name, color: color(p), width: 2.5, values: p.ahead })),
    ...entered.slice(0, LEADERS).map((p, i) => ({ id: `fork ${p.name}`, name: p.name, color: COLORS[(n + i) % COLORS.length], width: 2, values: p.ahead })),
    ...(own?.ahead ? [{ id: 'you', name: w('you'), color: 'var(--you)', width: 3, values: own.ahead }] : []),
  ];
  const order = [{ id: 'nothing', name: w('nothing'), color: 'var(--ink)', width: 4, values: data.sessions.map(() => 0) }, ...lines]
    .map((l, i) => [l, i]).sort(([a, i], [b, j]) => b.values.at(-1) - a.values.at(-1) || i - j).map(([l]) => l);
  const when = h('p', { class: 'when' });
  const figures = new Map();
  const field = h('ol', { class: 'field' }, order.map((l) => {
    const figure = h('span', { class: 'fig' });
    figures.set(l, figure);
    return h('li', { class: l.id === 'nothing' || l.id === 'you' ? l.id : null }, h('i', { style: `background:${l.color};height:${l.width}px` }), h('span', { class: 'who' }, l.name), figure);
  }), own?.ahead ? null : h('li', { class: 'you' }, h('i', { style: 'background:var(--you);height:3px' }), h('span', { class: 'who' }, w('you')),
    own ? h('span', { class: 'fig' }, percent(0)) : h('a', { class: 'more', href: '#you' }, w('sitdown'))));
  const stage = h('div', { class: 'stage' });
  const section = h('section', { class: 'hero-race' }, h('div', { class: 'side' }, when, field), stage);
  const draw = () => {
    const width = Math.round(stage.clientWidth);
    if (!width) return;
    stage.replaceChildren(race({
      sessions: data.sessions, start: data.start, end: data.end, lines, crowd: entered.slice(LEADERS).map((p) => p.ahead), luck: data.luck, width,
      height: data.sessions.length < 3 ? 200 : width < 640 ? 260 : 320,
      label: w('chart'), words: { nothing: w('allyear'), lucky: w('lucky'), unlucky: w('unlucky') }, month, date,
      onpoint: (i) => {
        when.textContent = w('ahead', { d: date(data.sessions[i]) });
        for (const [l, figure] of figures) figure.textContent = l.values[i] == null ? '' : percent(l.values[i]);
      },
    }), data.luck && data.sessions.length > 1 ? h('p', { class: 'luckline' }, w('luckline', { n: data.luck.players })) : '');
  };
  new ResizeObserver(draw).observe(stage);
  return section;
}

/** A portfolio as one bar: what everybody was handed in grey, what the player brought in in its colour. With `press`
 *  every stock in it is a button. */
function strip(name, holds, cash, tint, press) {
  const handed = data.nothing.holds.map(([s]) => s);
  const whole = holds.reduce((a, r) => a + r[3], cash);
  const rows = [...holds].sort((a, b) => (handed.indexOf(a[0]) + 1 || 99) - (handed.indexOf(b[0]) + 1 || 99) || b[3] - a[3]);
  const part = (symbol, value, cls, title) => {
    const share = value / whole;
    const words = `${title} ${(share * 100).toFixed(1)}%`;
    return press && cls !== 'cash'
      ? h('button', { type: 'button', class: cls || null, style: `flex:${share.toFixed(4)} 1 0`, title: words, 'aria-label': words, onclick: () => press(symbol) }, h('b', null, symbol))
      : h('span', { class: cls || null, style: `flex:${share.toFixed(4)} 1 0`, title: words }, h('b', null, symbol));
  };
  const bar = h('div', { class: 'strip', style: tint ? `--tint:${tint}` : null, role: press ? 'group' : 'img', 'aria-label': w('holds', { who: name }) },
    rows.map(([s, n, , v]) => part(s, v, handed.includes(s) ? '' : 'new', title(s, n))), cash / whole > 0.002 ? part(w('cash'), cash, 'cash', w('cash')) : null);
  // A name that does not fit its part is left to the tooltip.
  new ResizeObserver(() => {
    const fits = [...bar.children].map((c) => c.firstChild.scrollWidth <= c.clientWidth);
    [...bar.children].forEach((c, i) => { c.firstChild.style.visibility = fits[i] ? '' : 'hidden'; });
  }).observe(bar);
  return bar;
}

const shares = (n) => w('shares', { n: n.toLocaleString('en-US') });

/** The orders of one day; with `remove` each can be taken out again. */
function orders(day, remove) {
  if (day.absent) return h('p', { class: 'none' }, w('absent'));
  if (!day.orders.length) return h('p', { class: 'none' }, w('none'));
  return h('ul', { class: 'orders' }, day.orders.map((o) => h('li', null,
    h('span', { class: 'do' }, w(o.side), ' ', h('b', { class: 'fig' }, shares(o.filled ?? o.shares))),
    h('span', { class: 'what' }, h('b', null, o.symbol), ' ', h('span', { class: 'quiet' }, title(o.symbol, o.name)),
      o.price ? h('span', { class: 'quiet fig' }, ' ', w('at', { p: `US$${o.price.toFixed(2)}` }), o.at === 'futu' ? [' ', h('span', { class: 'whole' }, w('futu'))] : null) : null),
    remove ? h('span', { class: 'why' }, said(o.why), h('button', { type: 'button', class: 'out', 'aria-label': w('takeout', { s: o.symbol }), onclick: () => remove(o.symbol) }, '×'))
      : h('span', { class: 'why' }, said(o.why)))));
}

const note = (day) => (said(day.note) ? h('p', { class: 'note' }, said(day.note)) : null);

function decisions() {
  const session = data.next ?? data.players.flatMap((p) => p.days.map((d) => d.session)).sort().at(-1);
  if (!session) return null;
  const rows = data.players.map((p) => {
    const day = p.days.find((d) => d.session === session);
    const fees = p.fees.toFixed(2);
    return h('article', { class: 'player' },
      h('header', null, h('h3', null, h('i', { style: `background:${color(p)}` }), p.name),
        p.trades ? h('p', { class: 'quiet' }, w(p.trades === 1 ? 'trade' : 'trades', { n: p.trades, f: fees })) : null),
      h('div', null, strip(p.name, p.holds, p.cash, color(p)), day ? [orders(day), note(day)] : h('p', { class: 'none' }, w('absent'))));
  });
  return h('section', { class: 'block tonight' },
    h('div', { class: 'block-head' }, h('h2', null, w(data.next ? 'tonight' : 'last', { d: date(session) })),
      h('p', { class: 'quiet' }, data.next ? [w('tonightsub'), ' '] : null, link(`${GITHUB}/activity?ref=race`, w('proof')))),
    mine ? (mine.draw(), mine.root) : waiting ? h('article', { class: 'player you wait' }, h('header', null, h('h3', null, h('i', { style: 'background:var(--you)' }), w('you'))),
      h('div', null, strip(w('you'), data.nothing.holds, data.nothing.cash))) : null,
    h('article', { class: 'player' }, h('header', null, h('h3', null, h('i', { style: 'background:var(--ink)' }), w('nothing'))),
      h('div', null, strip(w('nothing'), data.nothing.holds, data.nothing.cash), h('p', { class: 'none' }, w('never')))),
    rows, earlier(session));
}

function earlier(session) {
  const own = seat?.played() ? seat.player(w('you')) : null;
  const everybody = [...(own ? [own] : []), ...data.players];
  const tint = (p) => (p === own ? 'var(--you)' : color(p));
  const days = [...new Set(everybody.flatMap((p) => p.days.map((d) => d.session)))].filter((d) => d < session).sort().reverse().slice(0, 10);
  if (!days.length) return null;
  // Somebody who plays now and then is shown on the days they did.
  const players = (day) => everybody.filter((p) => p !== own || p.days.some((x) => x.session === day));
  return h('div', { class: 'earlier' }, h('h2', null, w('before')), days.map((d) => h('details', null,
    h('summary', null, h('span', { class: 'day' }, date(d)), h('span', { class: 'gist' }, players(d).map((p) => {
      const day = p.days.find((x) => x.session === d);
      return h('span', null, h('i', { style: `background:${tint(p)}` }), day?.orders.length ? day.orders.map((o) => `${o.side === 'sell' ? '−' : '+'}${o.symbol}`).join(' ') : '–');
    }))),
    players(d).map((p) => {
      const day = p.days.find((x) => x.session === d);
      return day ? h('article', { class: 'player' }, h('header', null, h('h3', null, h('i', { style: `background:${tint(p)}` }), p.name)), h('div', null, orders(day), note(day))) : null;
    }))));
}

const PLAYS = { code: 'code', hand: 'byhand' };

/** Everybody, with Do Nothing where it stands among them. */
function standings() {
  if (!entered.length) return null;
  const last = (p) => p.ahead.at(-1);
  const own = seat?.played() ? seat.player(w('you')) : null;
  const rows = [...data.players.map((p) => ({ ...p, house: true })), ...entered].sort((a, b) => last(b) - last(a));
  const ahead = (p) => last(p) > 0.005;
  const beat = rows.filter(ahead).length;
  let open = rows.length <= FEW + 4;
  const line = (p) => {
    const what = p.house ? p.maker : PLAYS[p.kind] ? w(PLAYS[p.kind]) : p.model;
    const face = p.house ? h('i', { style: `background:${COLORS[data.players.findIndex((x) => x.id === p.id) % COLORS.length]}` })
      : h('img', { src: `https://github.com/${encodeURIComponent(p.repo.split('/')[0])}.png?size=64`, alt: '', width: 28, height: 28, loading: 'lazy', onerror: (e) => { e.target.style.visibility = 'hidden'; } });
    return h('tr', null, h('td', { class: 'face' }, face),
      h('td', { class: 'who' }, p.house ? p.name : h('a', { href: `https://github.com/${p.repo}/tree/player` }, p.name), h('span', { class: 'quiet' }, what)),
      h('td', { class: 'words' }, p.words ?? ''), h('td', { class: 'fig' }, percent(last(p))),
      h('td', { class: 'fig darts' }, p.darts == null ? '' : Math.round(p.darts * 100)), h('td', { class: 'fig trades' }, p.trades));
  };
  const nothing = h('tr', { class: 'nothing' }, h('td', { class: 'face' }, h('i', { style: 'background:var(--ink)' })), h('td', { class: 'who' }, w('nothing')), h('td', { class: 'words' }),
    h('td', { class: 'fig' }, percent(0)), h('td', { class: 'darts' }), h('td', { class: 'fig trades' }, 0));
  const mineRow = own?.ahead ? h('tr', { class: 'me' }, h('td', { class: 'face' }, h('i', { style: 'background:var(--you)' })), h('td', { class: 'who' }, w('you')), h('td', { class: 'words' }),
    h('td', { class: 'fig' }, percent(last(own))), h('td', { class: 'darts' }), h('td', { class: 'fig trades' }, own.trades)) : null;
  const table = h('tbody');
  const more = h('button', { type: 'button', class: 'link', onclick: () => { open = true; fill(); } }, w('all', { n: rows.length }));
  const fill = () => {
    const all = [...rows.map(line)];
    all.splice(beat, 0, nothing);
    if (own?.ahead) all.splice(rows.filter((p) => last(p) > last(own)).length + (ahead(own) ? 0 : 1), 0, mineRow);
    // The top, and the rows around Do Nothing and around the visitor.
    const marks = [nothing, mineRow].map((r) => all.indexOf(r)).filter((i) => i >= 0);
    const near = (i) => i < FEW - 4 || marks.some((m) => Math.abs(i - m) <= 1);
    table.replaceChildren(...all.filter((_, i) => open || near(i)));
    more.hidden = open;
  };
  fill();
  const some = rows.some((p) => p.darts != null);
  return h('section', { class: `block everybody${some ? '' : ' early'}` }, h('div', { class: 'block-head' }, h('h2', null, w('beat', { n: beat, of: rows.length }))),
    h('table', null, h('thead', null, h('tr', null, h('th', { class: 'who', colspan: 2 }, w('whoplays')), h('th', { class: 'words' }), h('th', null, w('aheadof')),
      h('th', { class: 'darts' }, w('dartsof')), h('th', { class: 'trades' }, w('tradesof')))), table), more);
}

function command(text) {
  const button = h('button', { type: 'button' }, w('copy'));
  button.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(text); button.textContent = w('copied'); } catch { getSelection().selectAllChildren(button.previousSibling); }
    setTimeout(() => { button.textContent = w('copy'); }, 1400);
  });
  return h('div', { class: 'cmd' }, h('code', null, text), button);
}

function draw() {
  document.title = `${{ en: 'The race', 'zh-Hans': 'AI 公开赛', 'zh-Hant': 'AI 公開賽' }[lang]} · ${w('nothing')}`;
  const top = [h('h1', null, w('title')), h('p', { class: 'lead' }, w('lead'),
    data?.season === 'rehearsal' ? [isZh() ? '' : ' ', w('rehearsal', { end: date(data.end), year: Number(data.end.slice(0, 4)) + 1 })] : null)];
  if (!data) {
    main.replaceChildren(...top, h('p', { class: 'none' }, w('down'), ' ', link(`${GITHUB}/tree/race`, 'GitHub')));
    return;
  }
  const onFutu = data.players.some((p) => p.days.some((d) => d.orders.some((o) => o.at === 'futu')));
  const money = Math.round(data.began).toLocaleString('en-US');
  guide?.draw();
  main.replaceChildren(...[...top, hero(), decisions(), standings(),
    h('section', { class: 'block join-race', id: 'join' }, h('h2', null, w('join')), h('p', null, w('jointext')), guide?.root),
    h('section', { class: 'block rules' }, h('h2', null, w('rules')), ['r1', 'r2', 'r3', ...(onFutu ? ['paper'] : []), 'r5', 'r6'].map((k) => h('p', null, w(k, { m: money, d: date(data.start) }))),
      h('p', null, w('r4'), ' ', link(`${GITHUB}/tree/race`, w('record'))), h('p', { class: 'quiet' }, w('advice')))].filter(Boolean));
}

/** The time in the reader's own zone. */
const clock = (iso) => {
  const t = new Date(iso);
  return `${date(`${t.getFullYear()}-${t.getMonth() + 1}-${t.getDate()}`)} ${t.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`;
};

async function sitDown() {
  let material; let season;
  [material, season, names] = await Promise.all([get('material'), get('season'), fetch('../static/race/names.json').then((r) => (r.ok ? r.json() : {}), () => ({}))]);
  seat = await sit({ data, material, season, closes: () => get('closes') });
  let asked = null;
  mine = you({ seat, names, title, question: () => (asked ??= get('question').catch((e) => { asked = null; throw e; })), strip, ordersOf: orders,
    until: () => clock(data.until), changed: () => { const was = main.querySelector('.hero-race'); if (!was || !seat.played()) draw(); else was.replaceWith(hero()); } });
}

chrome('race', { relabel: draw });
try {
  [data, entered] = await Promise.all([get('standing'), get('open').catch(() => [])]);
} catch { /* said on the page */ }
if (data?.next) guide = join({ season: data.season, session: data.next, ordersOf: orders, copyable: command });
draw();
if (data) {
  // The visitor's own row needs more files, and the page does not wait for them.
  sitDown().catch((e) => {
    console.warn(e);
    // Back from OpenRouter with nobody to take the code.
    if (location.search) history.replaceState(null, '', location.pathname);
  }).then(() => {
    waiting = false;
    draw();
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  });
}
