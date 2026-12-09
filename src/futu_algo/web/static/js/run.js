// Run: the strategy on the Futu account, kept as the same statement as Verify.

import { api } from './api.js';
import { narrow, waterfall } from './charts.js';
import { clock, copy, duration, h, lang, money, price, s } from './ui.js';

let root = null;
let timer = null;
let data = null;
let status = null;
let asking = null;
let error = null;

const EXAMPLE = 'MA5:=MA(C,5); MA20:=MA(C,20);\nBUY: CROSS(MA5,MA20);\nSELL: CROSS(MA20,MA5);';

async function refresh() {
  try {
    [data, status] = await Promise.all([api(`/api/run?lang=${lang}`), api('/api/status')]);
    error = null;
  } catch (err) {
    error = err.message;
  }
  paint();
}

async function act(path, body) {
  asking = null;
  try {
    await api(path, { method: 'POST', body: body || {} });
    error = null;
  } catch (err) {
    error = err.message;
  }
  await refresh();
}

function moneyShort(x) {
  const a = Math.abs(x);
  const sign = x < -0.5 ? '−' : x > 0.5 ? '+' : '';
  if (a >= 1e6) return `${sign}HK$${(a / 1e6).toFixed(2)}m`;
  if (a >= 1e4) return `${sign}HK$${(a / 1e3).toFixed(1)}k`;
  return `${sign}HK$${Math.round(a).toLocaleString('en-US')}`;
}

function stateLine() {
  const e = data.engine;
  const on = e && e.state === 'running';
  const word = !on ? s('r.stopped') : e.halted ? s('r.halted') : s('r.running');
  const bits = [data.demo ? s('r.env.demo') : s(`r.env.${data.env}`)];
  if (on && e.halted && data.halt) bits.unshift(data.halt);
  if (data.mode === 'dry_run') bits.push(s('r.mode.dry_run'));
  const phase = status?.phase;
  if (phase && phase !== 'unknown') {
    bits.push(s(`r.phase.${phase}`));
    if (phase === 'continuous' && status.minutes_to_close != null) bits.push(s('r.to_close', { t: duration(status.minutes_to_close) }));
  }
  return h('div', { class: 'state' + (on ? ' on' : '') },
    h('i', { class: 'dot', 'aria-hidden': 'true' }), h('span', { class: 'word' }, word), ...bits.map((b) => h('span', null, b)));
}

function confirmRow() {
  return h('div', { class: 'confirm' }, h('b', null, asking.text),
    h('button', { type: 'button', onclick: () => act(asking.path) }, s('r.yes')),
    h('button', { type: 'button', onclick: () => { asking = null; paint(); } }, s('r.no')));
}

function ask(text, path, where = 'head') {
  asking = { text, path, where };
  paint();
}

function controls() {
  const e = data.engine;
  const on = e && e.state === 'running';
  if (asking?.where === 'head') return confirmRow();
  if (!on) return h('div', { class: 'controls' }, h('button', { type: 'button', class: 'solid', onclick: () => act('/api/engine/start') }, s('r.start')));
  const held = data.statement.holdings.length;
  return h('div', { class: 'controls' },
    e.halted
      ? h('button', { type: 'button', onclick: () => act('/api/engine/resume') }, s('r.resume'))
      : h('button', { type: 'button', onclick: () => act('/api/engine/halt', { reason: 'paused from the console' }) }, s('r.halt')),
    held ? h('button', { type: 'button', onclick: () => ask(s('r.sure_flatten', { n: held }), '/api/engine/flatten') }, s('r.flatten')) : null,
    h('button', { type: 'button', onclick: () => ask(s('r.sure_stop'), '/api/engine/stop') }, s('r.stop')));
}

function nameOf(symbol) {
  return data.names[symbol] || symbol.replace('HK.', '');
}

function stockCell(symbol) {
  const name = data.names[symbol];
  return h('td', { class: 'txt sym' }, name || symbol.replace('HK.', ''), name ? h('span', { class: 'code' }, symbol.replace('HK.', '')) : null);
}

function ledger(st) {
  if (!st.trades.length) return null;
  const cols = [['r.when', 'txt'], ['r.stock', 'txt'], ['r.side', 'txt'], ['r.price', 'num'], ['r.ref', 'num'], ['r.slip', 'num'], ['r.fee', 'num']];
  return h('div', { class: 'block', style: 'margin-top:0' }, h('h3', null, s('r.fills')), h('div', { class: 'ledger-wrap' }, h('table', { class: 'ledger fills' },
    h('thead', null, h('tr', null, cols.map(([k, c]) => h('th', { class: c }, s(k))))),
    h('tbody', null, st.trades.slice(0, 40).map((tr) => {
      const sign = tr.side === 'BUY' ? 1 : -1;
      const slip = tr.reference ? sign * (tr.price - tr.reference) * tr.quantity : null;
      return h('tr', null,
        h('td', { class: 'txt when fig' }, clock(tr.time)),
        stockCell(tr.symbol),
        h('td', { class: 'txt side' }, s(tr.side === 'BUY' ? 'r.buy' : 'r.sell', { n: tr.quantity.toLocaleString('en-US') })),
        h('td', { class: 'num fig price' }, price(tr.price)),
        h('td', { class: 'num fig quiet ref' }, tr.reference ? price(tr.reference) : ''),
        h('td', { class: 'num fig slip', 'data-label': s('r.slip') }, slip == null ? '' : money(-slip, { cents: true })),
        h('td', { class: 'num fig fee', 'data-label': s('r.fee') }, money(-tr.fees, { cents: true })));
    })))));
}

function working() {
  const rows = data.working || [];
  if (!rows.length) return null;
  const on = data.engine && data.engine.state === 'running';
  const head = h('div', { class: 'block-head' }, h('h3', null, s('r.working')),
    asking?.where === 'working' ? confirmRow()
      : on ? h('button', { type: 'button', class: 'act', onclick: () => ask(s('r.sure_cancel', { n: rows.length }), '/api/engine/cancel-all', 'working') }, s('r.cancel_all')) : null);
  const cols = [['r.when', 'txt'], ['r.stock', 'txt'], ['r.side', 'txt'], ['r.limit', 'num'], ['r.done', 'num']];
  return h('div', { class: 'block working', style: 'margin-top:0' }, head, h('div', { class: 'ledger-wrap' }, h('table', { class: 'ledger fills' },
    h('thead', null, h('tr', null, cols.map(([k, c]) => h('th', { class: c }, s(k))))),
    h('tbody', null, rows.map((o) => h('tr', null,
      h('td', { class: 'txt when fig' }, clock(o.created)),
      stockCell(o.symbol),
      h('td', { class: 'txt side' }, s(o.side === 'BUY' ? 'r.buy' : 'r.sell', { n: o.quantity.toLocaleString('en-US') })),
      h('td', { class: 'num fig price' }, o.price ? price(o.price) : ''),
      h('td', { class: 'num fig fee', 'data-label': s('r.done') }, s('r.filled_of', { a: o.filled_qty.toLocaleString('en-US'), b: o.quantity.toLocaleString('en-US') }))))))));
}

function holdings(st) {
  return h('div', { class: 'block', style: 'margin-top:0' }, h('h3', null, s('r.holdings')),
    st.holdings.length ? h('table', { class: 'ledger' },
      h('thead', null, h('tr', null, h('th', { class: 'txt' }, s('r.stock')), h('th', { class: 'num' }, s('r.shares')), h('th', { class: 'num' }, s('r.last')), h('th', { class: 'num' }, s('r.pl')))),
      h('tbody', null, st.holdings.map((p) => h('tr', null,
        stockCell(p.symbol),
        h('td', { class: 'num fig' }, p.quantity.toLocaleString('en-US')),
        h('td', { class: 'num fig' }, price(p.last)),
        h('td', { class: 'num fig' }, money(p.net, { cents: true })))))) : h('p', { class: 'quiet' }, s('r.none_held')));
}

function statementView() {
  const st = data.statement;
  const L = data.labels;
  const e = data.engine;
  const title = data.strategy.title || data.strategy.name;
  const names = data.symbols.map((x) => `${nameOf(x)} ${x.replace('HK.', '')}`).join(' · ');
  const parts = [
    stateLine(),
    h('div', { class: 'run-head' },
      h('div', { class: 'who' }, h('h1', null, title),
        data.strategy.formula ? h('p', { class: 'rule mono' }, data.strategy.formula) : null,
        h('p', { class: 'names' }, names)),
      controls()),
  ];
  if (e?.last_error) parts.push(h('ul', { class: 'cautions' }, h('li', { class: 'strong' }, s('r.error', { e: e.last_error }))));
  if (!st.trades.length) {
    parts.push(h('p', { class: 'hero caption', style: 'font-size:22px;font-weight:600;margin-top:48px' }, s('r.nothing')));
  } else {
    parts.push(
      h('div', { class: 'hero' }, h('span', { class: 'figure' }, moneyShort(st.net)), h('p', { class: 'caption' }, data.judgment)),
      h('p', { class: 'meta' },
        h('span', null, s('r.since', { d: st.since.slice(0, 10) })),
        h('span', null, s('r.invested', { m: money(st.invested, { sign: false }) })),
        h('span', null, s('r.round_trips', { n: st.round_trips }))),
      h('div', { class: 'fall', style: 'max-width:840px' }, waterfall({
        gross: st.gross,
        steps: [
          { label: L.stamp, value: st.stamp, stamp: true },
          { label: L.other, value: st.exchange },
          { label: L.broker, value: st.broker },
          { label: L.slippage, value: st.slippage },
        ],
        net: st.net, hold: st.hold, labels: { ...L, aria: data.judgment || '' }, fmt: moneyShort, rows: narrow(),
      })),
    );
  }
  const left = [working(), ledger(st)].filter(Boolean);
  parts.push(h('div', { class: 'run-grid block' }, left.length ? h('div', { class: 'stack' }, ...left) : h('div'), holdings(st)));
  const now = new Date().toLocaleTimeString(lang === 'en' ? 'en-GB' : lang, { hour12: false });
  parts.push(h('p', { class: 'updated' }, h('span', null, s('r.updated', { t: now })), h('button', { type: 'button', onclick: refresh }, s('r.refresh'))));
  if (error) parts.push(h('p', { class: 'slip-error' }, error));
  return h('div', { class: 'run' }, ...parts);
}

function setupView() {
  let rule = EXAMPLE;
  let symbols = ['HK.00700'];
  try {
    const saved = JSON.parse(sessionStorage.getItem('futu-algo.run-rule') || 'null');
    if (saved?.strategy) { rule = saved.strategy; symbols = saved.symbols.length ? saved.symbols : symbols; }
  } catch { /* the example */ }
  const builtin = !rule.includes(':') && !rule.includes('\n');
  const strategy = builtin
    ? `    name: ${rule}`
    : `    name: formula\n    params:\n      source: |\n${rule.split('\n').map((ln) => `        ${ln}`).join('\n')}`;
  const yaml = `trading:\n  env: SIMULATE\n  timeframe: DAY\n  strategy:\n${strategy}\n  universe: [${symbols.map((x) => (/^\d+$/.test(x) ? `HK.${x.padStart(5, '0')}` : x)).join(', ')}]`;
  const cmd = (text) => {
    const label = s('r.copy');
    const b = h('button', { type: 'button', onclick: () => copy(text, b, label) }, label);
    return h('div', { class: 'cmd' }, h('code', { class: text.includes('\n') ? 'yaml' : null }, text), b);
  };
  return h('div', { class: 'setup' },
    h('h1', null, s('r.setup_t')),
    h('p', null, s('r.setup_p')),
    h('ol', { class: 'steps' },
      h('li', null, h('div', null, h('p', null, s('r.step1'), ' ', h('a', {
        href: lang === 'en' ? 'https://openapi.futunn.com/futu-api-doc/en/quick/opend-base.html' : 'https://www.futunn.com/download/OpenAPI',
        target: '_blank', rel: 'noopener',
      }, `${s('r.get_opend')} \u2197`)))),
      h('li', null, h('div', null, h('p', null, s('r.step2')), cmd('uvx futu-algo init config.yaml'), h('div', { style: 'height:10px' }), cmd(yaml))),
      h('li', null, h('div', null, h('p', null, s('r.step3')), cmd('uvx futu-algo web -c config.yaml --engine')))),
    h('div', { class: 'steps', style: 'margin-top:48px' }, h('p', { class: 'quiet', style: 'margin:0 0 10px' }, s('r.demo')), cmd('uvx futu-algo web --demo')));
}

function paint() {
  if (!root) return;
  if (!data) {
    root.replaceChildren(error ? h('p', { class: 'slip-error' }, error) : h('div'));
    return;
  }
  root.replaceChildren(data.configured ? statementView() : setupView());
}

export async function mount(el) {
  root = el;
  paint();
  await refresh();
  clearInterval(timer);
  timer = setInterval(() => { if (!document.hidden && !asking) refresh(); }, 5000);
}

export function unmount() {
  clearInterval(timer);
  root = null;
}

export function relabel() {
  refresh();
}
