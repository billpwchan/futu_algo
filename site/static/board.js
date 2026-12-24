// The strategy board: every strategy verified on the same index members, period and fees,
// ranked by what it keeps a year after Hong Kong costs, beside just holding.

import { costSteps, minibar, narrow, waterfall, years } from './js/charts.js';
import { h, lang, pct, tenThousands } from './js/ui.js';
import { chrome } from './chrome.js';
import { add, t } from './strings.js';

add({
  'w.gross': ['Before costs', '不扣成本', '不扣成本'],
  'w.stamp': ['Stamp duty', '印花税', '印花稅'],
  'w.other': ['Exchange', '交易所', '交易所'],
  'w.broker': ['Broker', '券商', '券商'],
  'w.slippage': ['Slippage', '滑点', '滑點'],
  'w.net': ['After costs', '扣完成本', '扣完成本'],
  'w.hold': ['Just holding', '拿着不动', '拿著不動'],
  'b.title': ['Hong Kong strategy board', '港股策略榜', '港股策略榜'],
});

const REPO = 'https://github.com/billpwchan/futu_algo';
const TEMPLATE = 'name: 5 日线上穿 20 日线\nauthor: your-github-name\nformula: |\n  BUY: CROSS(MA(C,5), MA(C,20));\n  SELL: CROSS(MA(C,20), MA(C,5));\n';

const view = document.getElementById('view');
let data = null;
let failed = false;
let opened = decodeURIComponent(location.hash.slice(1)) || null;

const L = () => ({
  gross: t('w.gross'), stamp: t('w.stamp'), other: t('w.other'), broker: t('w.broker'),
  slippage: t('w.slippage'), net: t('w.net'), hold: t('w.hold'),
});

function copyButton(text) {
  const label = t('b.copy');
  const b = h('button', { type: 'button' }, label);
  b.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(text);
      b.textContent = t('b.copied');
      setTimeout(() => { b.textContent = label; }, 1400);
    } catch { /* the command stays selectable */ }
  });
  return b;
}

const cmd = (text) => h('div', { class: 'cmd' }, h('code', null, text), copyButton(text));

function steps(e) {
  return costSteps({
    stamp_duty: e.costs.stamp,
    statutory: e.costs.stamp + e.costs.exchange,
    broker: e.costs.broker,
    slippage: e.costs.slippage,
  }, L());
}

function rerun(e) {
  const strat = e.formula ? `"${e.formula.trim().replace(/\s*\n\s*/g, ' ')}"` : e.strategy;
  const params = Object.entries(e.params || {}).map(([k, v]) => ` -p ${k}=${v}`).join('');
  const hold = e.hold_bars ? ` --hold ${e.hold_bars}` : '';
  return `uvx futu-algo verify ${strat}${params}${hold} --universe hsi`;
}

function detail(e) {
  const small = narrow();
  const won = e.years.filter((y) => y.strategy > y.hold).length;
  const rule = e.formula
    ? h('pre', { class: 'rule mono' }, e.formula.trim())
    : h('p', { class: 'rule' }, t('b.builtin', { name: e.strategy }) + Object.entries(e.params || {}).map(([k, v]) => `  ${k}=${v}`).join(''));
  return h('div', { class: 'entry' },
    h('p', { class: 'say' }, e.lookahead_ok === false ? t('b.lookahead') : e.judgment[lang]),
    e.note ? h('p', { class: 'note' }, e.note) : null,
    rule,
    h('div', { class: 'fall' }, waterfall({
      gross: e.gross, steps: steps(e), net: e.net, hold: data.hold, labels: { ...L(), aria: e.name }, rows: small,
    })),
    h('p', { class: 'basis' }, t('b.scope', {
      trips: e.trips_per_year.toFixed(1),
      edge: pct(e.edge_per_trip, 2),
      cost: pct(e.cost_per_trip, 2).replace('+', ''),
    }), ' ', t('b.beat', { beat: e.beat_hold, n: e.stocks })),
    e.years.length ? h('div', { class: 'block years' },
      h('h3', null, t('b.years', { a: won, b: e.years.length })),
      h('p', { class: 'legend' },
        h('span', { class: 'net' }, h('i'), t('b.years_key')),
        h('span', { class: 'hold' }, h('i'), t('b.years_hold'))),
      years(e.years, [], { small })) : null,
    h('div', { class: 'block' }, h('h3', null, t('b.rerun')), cmd(rerun(e))));
}

// A GitHub login links to its profile; any other byline (such as an AI's) stays text.
function by(author) {
  if (!/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/.test(author)) return author;
  return h('a', { href: `https://github.com/${author}`, onclick: (ev) => ev.stopPropagation() }, author);
}

// The label sits over the hold tick in the bars below; near either end it stays inside the column.
function holdMark(lo, hi) {
  const f = (data.hold - lo) / (hi - lo || 1);
  const shift = f < 0.2 ? 0 : f > 0.8 ? -100 : -50;
  return h('span', { class: 'hold-mark', style: `margin-left:${(f * 100).toFixed(2)}%;transform:translateX(${shift}%)` },
    t('b.hold_mark', { x: pct(data.hold) }));
}

function table() {
  const E = data.entries;
  const vals = E.flatMap((e) => [e.gross, e.net]).concat([data.hold, 0]);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const head = h('tr', null,
    h('th', { class: 'n' }),
    h('th', { class: 'txt' }, t('b.col.strategy')),
    h('th', null, t('b.col.gross')),
    h('th', null, t('b.col.cost')),
    h('th', null, t('b.col.net')),
    h('th', { class: 'trips' }, t('b.col.trips')),
    h('th', { class: 'bar' }, holdMark(lo, hi)));
  const body = h('tbody');
  E.forEach((e, i) => {
    const open = opened === e.slug;
    const row = h('tr', {
      id: e.slug, tabindex: 0, 'aria-expanded': String(open),
      class: e.net > data.hold ? 'ahead' : null,
    },
      h('td', { class: 'n fig' }, String(i + 1)),
      h('td', { class: 'txt' }, h('span', { class: 'name' }, e.name), h('span', { class: 'by' }, by(e.author))),
      h('td', { class: 'fig' }, pct(e.gross)),
      h('td', { class: 'fig cost' }, pct(-e.costs.total)),
      h('td', { class: 'fig net' }, pct(e.net)),
      h('td', { class: 'fig trips' }, e.trips_per_year.toFixed(1)),
      h('td', { class: 'bar' }, minibar({ gross: e.gross, net: e.net, hold: data.hold }, lo, hi)));
    const toggle = () => {
      opened = opened === e.slug ? null : e.slug;
      history.replaceState(null, '', opened ? `#${encodeURIComponent(opened)}` : location.pathname);
      render();
      if (opened) document.getElementById(e.slug)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    };
    row.addEventListener('click', toggle);
    row.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); toggle(); } });
    body.append(row);
    if (open) body.append(h('tr', { class: 'detail' }, h('td', { colspan: 7 }, detail(e))));
  });
  return h('table', { class: 'rank board' }, h('thead', null, head), body);
}

function render() {
  if (failed) { view.replaceChildren(h('p', { class: 'empty' }, t('b.load_error'))); return; }
  if (!data) { view.replaceChildren(h('div', { class: 'sheet board-sheet' }, h('h1', { class: 'stock' }, t('b.title')), h('p', { class: 'empty' }, t('b.loading')))); return; }
  const T = data.terms;
  const E = data.entries;
  const beat = E.filter((e) => e.net > data.hold).length;
  const span = `${T.start.slice(0, 4)}–${T.end.slice(0, 4)}`;
  const newFile = `${REPO}/new/master/board/strategies?filename=my-strategy.yaml&value=${encodeURIComponent(TEMPLATE)}`;
  view.replaceChildren(
    h('div', { class: 'sheet board-sheet' },
      h('h1', { class: 'stock' }, t('b.title')),
      h('p', { class: 'meta' }, ...[t('b.universe'), span, t('b.ticket', { n: tenThousands(T.ticket) }), t('b.plan'),
        t('b.slip', { n: T.slippage_ticks }), t('b.per_year')].map((x) => h('span', null, x))),
      h('section', { class: 'hero' },
        h('span', { class: 'figure' }, `${beat} / ${E.length}`),
        h('p', { class: 'caption' }, t('b.hero')),
        h('p', { class: 'basis' }, t('b.hold_line', { hold: pct(data.hold), market: pct(data.market_per_year) }))),
      table(),
      h('section', { class: 'block join' },
        h('h3', null, t('b.join.title')),
        h('p', null, t('b.join.text')),
        h('pre', { class: 'yaml cmd' }, h('code', null, TEMPLATE)),
        h('a', { class: 'more', href: newFile }, `${t('b.join.go')} →`)),
      h('section', { class: 'block use' },
        h('h3', null, t('b.use.title')),
        h('p', null, t('b.use.text')),
        cmd('uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700'),
        cmd('uvx futu-algo verify macd --universe hsi'),
        h('p', null, t('b.use.skill')),
        cmd('/plugin marketplace add billpwchan/futu_algo'),
        cmd('/plugin install hk-strategy-verify@futu-algo'),
        cmd('npx skills add billpwchan/futu_algo')),
      h('div', { class: 'foot' },
        h('p', null, t('b.foot.rule')),
        h('p', null, t('b.foot.data', { d: data.generated })),
        data.missing?.length ? h('p', null, t('b.foot.missing', { codes: data.missing.map((m) => m.split('.')[1]).join(lang === 'en' ? ', ' : '、') })) : null)),
  );
}

chrome('board', { relabel: render, repaint: render });
render();
for (const wait of [1000, 3000, 0]) {
  try {
    const res = await fetch('../data/board.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error(String(res.status));
    data = await res.json();
    break;
  } catch {
    // One lost connection is no reason for an empty page.
    if (wait) await new Promise((go) => { setTimeout(go, wait); });
    else failed = true;
  }
}
render();
if (opened) document.getElementById(opened)?.scrollIntoView({ block: 'start' });
let wasNarrow = narrow();
addEventListener('resize', () => { if (narrow() !== wasNarrow) { wasNarrow = narrow(); render(); } });
