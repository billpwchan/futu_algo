// The race: who is ahead of doing nothing, what everybody does next, and how to enter.

import { h, isZh, lang } from '../js/ui.js';
import { chrome } from '../chrome.js';
import { date, month } from '../home/format.js';
import { percent, race } from './chart.js';
import { said, w } from './words.js';

const GITHUB = 'https://github.com/billpwchan/futu_algo';
const COLORS = ['var(--p1)', 'var(--p2)', 'var(--p3)', 'var(--p4)', 'var(--p5)', 'var(--p6)'];
const main = document.getElementById('view');
let data = null;

const link = (href, words) => h('a', { href, class: 'more' }, words);
const color = (p) => COLORS[data.players.indexOf(p) % COLORS.length];

function hero() {
  const lines = [
    { id: 'index', name: w('index'), color: 'var(--taken)', width: 2, values: data.index.ahead },
    ...data.players.map((p) => ({ id: p.id, name: p.name, color: color(p), width: 2.5, values: p.ahead })),
  ];
  const order = [{ id: 'nothing', name: w('nothing'), color: 'var(--ink)', width: 4, values: data.sessions.map(() => 0) }, ...lines]
    .map((l, i) => [l, i]).sort(([a, i], [b, j]) => b.values.at(-1) - a.values.at(-1) || i - j).map(([l]) => l);
  const when = h('p', { class: 'when' });
  const figures = new Map();
  const field = h('ol', { class: 'field' }, order.map((l) => {
    const figure = h('span', { class: 'fig' });
    figures.set(l, figure);
    return h('li', { class: l.id === 'nothing' ? 'nothing' : null }, h('i', { style: `background:${l.color};height:${l.width}px` }), h('span', { class: 'who' }, l.name), figure);
  }));
  const stage = h('div', { class: 'stage' });
  const section = h('section', { class: 'hero-race' }, h('div', { class: 'side' }, when, field), stage);
  const draw = () => {
    const width = Math.round(stage.clientWidth);
    if (!width) return;
    stage.replaceChildren(race({
      sessions: data.sessions, start: data.start, end: data.end, lines, width, height: data.sessions.length < 3 ? 200 : width < 640 ? 250 : 340,
      label: w('chart'), nothing: w('allyear'), month,
      onpoint: (i) => {
        when.textContent = w('ahead', { d: date(data.sessions[i]) });
        for (const [l, figure] of figures) figure.textContent = percent(l.values[i]);
      },
    }));
  };
  new ResizeObserver(draw).observe(stage);
  return section;
}

/** A portfolio as one bar: what everybody was handed in grey, what the player brought in in its colour. */
function strip(name, holds, cash, tint) {
  const handed = data.nothing.holds.map(([s]) => s);
  const whole = holds.reduce((a, r) => a + r[3], cash);
  const rows = [...holds].sort((a, b) => (handed.indexOf(a[0]) + 1 || 99) - (handed.indexOf(b[0]) + 1 || 99) || b[3] - a[3]);
  const part = (symbol, value, cls, title) => {
    const share = value / whole;
    return h('span', { class: cls, style: `flex:${share.toFixed(4)} 1 0`, title: `${title} ${(share * 100).toFixed(1)}%` }, h('b', null, symbol));
  };
  const bar = h('div', { class: 'strip', style: tint ? `--tint:${tint}` : null, role: 'img', 'aria-label': w('holds', { who: name }) },
    rows.map(([s, n, , v]) => part(s, v, handed.includes(s) ? '' : 'new', n)), cash / whole > 0.002 ? part(w('cash'), cash, 'cash', w('cash')) : null);
  // A name that does not fit its part is left to the tooltip.
  new ResizeObserver(() => {
    const fits = [...bar.children].map((c) => c.firstChild.scrollWidth <= c.clientWidth);
    [...bar.children].forEach((c, i) => { c.firstChild.style.visibility = fits[i] ? '' : 'hidden'; });
  }).observe(bar);
  return bar;
}

const shares = (n) => w('shares', { n: n.toLocaleString('en-US') });

function orders(day) {
  if (day.absent) return h('p', { class: 'none' }, w('absent'));
  if (!day.orders.length) return h('p', { class: 'none' }, w('none'));
  return h('ul', { class: 'orders' }, day.orders.map((o) => h('li', null,
    h('span', { class: 'do' }, w(o.side), ' ', h('b', { class: 'fig' }, shares(o.filled ?? o.shares))),
    h('span', { class: 'what' }, h('b', null, o.symbol), ' ', h('span', { class: 'quiet' }, o.name),
      o.price ? h('span', { class: 'quiet fig' }, ' ', w('at', { p: `US$${o.price.toFixed(2)}` }), o.at === 'futu' ? [' ', h('span', { class: 'whole' }, w('futu'))] : null) : null),
    h('span', { class: 'why' }, said(o.why)))));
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
    h('article', { class: 'player' }, h('header', null, h('h3', null, h('i', { style: 'background:var(--ink)' }), w('nothing'))),
      h('div', null, strip(w('nothing'), data.nothing.holds, data.nothing.cash), h('p', { class: 'none' }, w('never')))),
    rows, earlier(session));
}

function earlier(session) {
  const days = [...new Set(data.players.flatMap((p) => p.days.map((d) => d.session)))].filter((d) => d < session).sort().reverse().slice(0, 10);
  if (!days.length) return null;
  return h('div', { class: 'earlier' }, h('h2', null, w('before')), days.map((d) => h('details', null,
    h('summary', null, h('span', { class: 'day' }, date(d)), h('span', { class: 'gist' }, data.players.map((p) => {
      const day = p.days.find((x) => x.session === d);
      return h('span', null, h('i', { style: `background:${color(p)}` }), day?.orders.length ? day.orders.map((o) => `${o.side === 'sell' ? '−' : '+'}${o.symbol}`).join(' ') : '–');
    }))),
    data.players.map((p) => {
      const day = p.days.find((x) => x.session === d);
      return day ? h('article', { class: 'player' }, h('header', null, h('h3', null, h('i', { style: `background:${color(p)}` }), p.name)), h('div', null, orders(day), note(day))) : null;
    }))));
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
  main.replaceChildren(...[...top, hero(), decisions(),
    h('section', { class: 'block join-race' }, h('h2', null, w('join')), h('p', null, w('jointext')), command('uvx futu-algo race "claude -p"')),
    h('section', { class: 'block rules' }, h('h2', null, w('rules')), ['r1', 'r2', 'r3', ...(onFutu ? ['paper'] : [])].map((k) => h('p', null, w(k, { m: money, d: date(data.start) }))),
      h('p', null, w('r4'), ' ', link(`${GITHUB}/tree/race`, w('record'))), h('p', { class: 'quiet' }, w('advice')))].filter(Boolean));
}

chrome('race', { relabel: draw });
try {
  const r = await fetch('data/standing.json');
  if (r.ok) data = await r.json();
} catch { /* said on the page */ }
draw();
