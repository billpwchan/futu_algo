// Verify: write the rule on the left, read the statement on the right.

import { api, download, ApiError } from './api.js';
import { costSteps, curves, minibar, narrow, waterfall, years } from './charts.js';
import { copy, h, lang, money, pct, pctShort, s, tenThousands } from './ui.js';

const EXAMPLE = 'MA5:=MA(C,5); MA20:=MA(C,20);\nBUY: CROSS(MA5,MA20);\nSELL: CROSS(MA20,MA5);';
const TICKETS = [10000, 30000, 100000, 300000, 1000000];
const SPANS = [3, 5, 10];
const KEY = 'futu-algo.verify';

function isoDaysAgo(years) {
  const d = new Date();
  d.setFullYear(d.getFullYear() - years);
  return d.toISOString().slice(0, 10);
}

function defaults() {
  return {
    rule: 'formula', formula: EXAMPLE, params: {}, name: '',
    codes: '700', ticket: 100000, span: 10, start: isoDaysAgo(10), end: isoDaysAgo(0),
    plan: 'futu', commission: 0.03, min: 3, platform: 15, slip: 1,
  };
}

function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || 'null');
    if (saved && typeof saved === 'object') {
      const form = { ...defaults(), ...saved };
      if (form.span) { form.start = isoDaysAgo(form.span); form.end = isoDaysAgo(0); }
      return { form, first: false };
    }
  } catch { /* fall through */ }
  return { form: defaults(), first: true };
}

const state = {
  ...load(),
  strategies: [],
  found: [],
  result: null,
  chosen: null,
  busy: false,
  error: null,
  formulaError: null,
  fieldError: null,
  detail: false,
  readout: null,
};

let root = null;
let stockTimer = null;

function save() {
  localStorage.setItem(KEY, JSON.stringify(state.form));
}

function request() {
  const f = state.form;
  const builtin = f.rule !== 'formula';
  return {
    strategy: builtin ? f.rule : f.formula,
    symbols: f.codes.replace(/[,，]/g, ' ').split(/\s+/).filter(Boolean),
    ticket: Number(f.ticket) || 100000,
    start: f.start || null,
    end: f.end || null,
    plan: f.plan,
    commission: f.plan === 'custom' ? Number(f.commission) : null,
    min_commission: f.plan === 'custom' ? Number(f.min) : null,
    platform_fee: f.plan === 'custom' ? Number(f.platform) : null,
    slippage_ticks: Number(f.slip),
    params: builtin ? (f.params[f.rule] || {}) : {},
    name: builtin ? null : f.name.trim() || null,
    lang,
  };
}

function command() {
  const r = request();
  const q = (x) => `'${String(x).replaceAll("'", "'\\''")}'`;
  const parts = ['uvx futu-algo verify', q(r.strategy), ...r.symbols.map((x) => x.replace(/^HK\./, ''))];
  if (r.ticket !== 100000) parts.push(`--ticket ${r.ticket}`);
  if (state.form.span !== 10 || !state.form.span) parts.push(`--start ${r.start}`, `--end ${r.end}`);
  if (r.plan === 'statutory') parts.push('--plan statutory');
  if (r.plan === 'custom') parts.push(`--commission ${r.commission}`, `--min-commission ${r.min_commission}`, `--platform-fee ${r.platform_fee}`);
  if (r.slippage_ticks !== 1) parts.push(`--slippage-ticks ${r.slippage_ticks}`);
  for (const [k, v] of Object.entries(r.params)) parts.push(`-p ${k}=${v}`);
  if (r.name) parts.push(`--name ${q(r.name)}`);
  return parts.join(' ');
}

async function run({ reveal = false } = {}) {
  const req = request();
  state.error = null;
  state.formulaError = null;
  state.fieldError = null;
  const missing = !req.strategy.trim() ? ['rule', 'v.need_rule'] : !req.symbols.length ? ['stocks', 'v.need_stock'] : null;
  if (missing) {
    state.fieldError = { where: missing[0], text: s(missing[1]) };
    paintSlip();
    root?.querySelector(missing[0] === 'rule' ? '.slip .editor, .slip .choices' : '.slip input[name=codes]')?.focus();
    return;
  }
  save();
  state.busy = true;
  const slow = setTimeout(() => { if (state.result) root?.querySelector('.sheet')?.classList.add('busy'); }, 200);
  const slower = setTimeout(() => { state.slow = true; paintSheet(); }, 2500);
  paintSlip();
  if (!state.result) paintSheet();
  try {
    const out = await api('/api/verify', { method: 'POST', body: req });
    state.result = out;
    const rows = out.verdict.symbols;
    state.chosen = [...rows].sort((a, b) => b.net - a.net)[0]?.symbol ?? null;
    state.first = false;
  } catch (err) {
    if (err instanceof ApiError && err.body?.field === 'formula') state.formulaError = err.message;
    else state.error = err.message;
  } finally {
    clearTimeout(slow);
    clearTimeout(slower);
    state.busy = false;
    state.slow = false;
    paint();
    const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    if (state.error) root?.querySelector('.sheet-error')?.scrollIntoView({ behavior, block: 'nearest' });
    // On a phone the statement sits under the slip: take the reader to it.
    else if (reveal && narrow() && state.result && !state.formulaError) root?.querySelector('.sheet')?.scrollIntoView({ behavior });
  }
}

async function resolveStocks() {
  const codes = state.form.codes.trim();
  if (!codes) { state.found = []; paintFound(); return; }
  try {
    state.found = await api(`/api/verify/stocks?codes=${encodeURIComponent(codes)}&lang=${lang}`);
  } catch { state.found = []; }
  paintFound();
}

// ------------------------------------------------------------------ the slip

function field(label, input, unit) {
  return h('label', null, h('span', { class: 'cap' }, label), h('div', { class: 'line' }, input, unit ? h('span', { class: 'unit' }, unit) : null));
}

function numberInput(value, onInput, attrs = {}) {
  return h('input', { inputmode: 'decimal', value, oninput: (e) => onInput(e.target.value), ...attrs });
}

function slip() {
  const f = state.form;
  const order = ['ma_cross', 'macd', 'kdj', 'rsi', 'boll', 'ema_ribbon', 'donchian'];
  const known = [...state.strategies].sort((a, b) => (order.indexOf(a.name) + 99) % 99 - (order.indexOf(b.name) + 99) % 99);
  const rules = [['formula', s('v.formula')], ...known.map((x) => [x.name, x.title])];
  const chooser = h('div', { class: 'choices' }, rules.map(([key, title]) => h('button', {
    type: 'button', 'aria-pressed': String(f.rule === key),
    onclick: () => { f.rule = key; state.formulaError = null; save(); paintSlip(); },
  }, title)));

  let body;
  if (f.rule === 'formula') {
    body = [
      h('textarea', {
        class: 'editor', spellcheck: 'false', rows: 5, 'aria-label': s('v.formula'), placeholder: s('v.formula_hint'),
        oninput: (e) => { f.formula = e.target.value; save(); clearField(); },
        text: f.formula,
      }),
      state.formulaError ? h('p', { class: 'editor-error' }, state.formulaError) : null,
      fieldNote('rule'),
      h('div', { class: 'line name' }, h('input', {
        class: 'text', value: f.name, maxlength: 60, placeholder: s('v.name'), 'aria-label': s('v.name'),
        oninput: (e) => { f.name = e.target.value; save(); },
      })),
    ];
  } else {
    const spec = state.strategies.find((x) => x.name === f.rule);
    const values = (f.params[f.rule] ||= {});
    body = h('div', { class: 'params' }, (spec?.params || []).map((p) => field(p.label, numberInput(values[p.name] ?? p.value, (v) => {
      if (v === '' || Number(v) === p.value) delete values[p.name];
      else values[p.name] = Number(v);
      save();
    }))));
  }
  const codes = h('div', { class: 'line' }, h('input', {
    name: 'codes', value: f.codes, placeholder: s('v.stocks_hint'), 'aria-label': s('v.stocks'), autocomplete: 'off',
    oninput: (e) => { f.codes = e.target.value; save(); clearField(); clearTimeout(stockTimer); stockTimer = setTimeout(resolveStocks, 350); },
  }));

  const ticket = h('div', { class: 'line' }, h('input', {
    value: Number(f.ticket).toLocaleString('en-US'), inputmode: 'numeric', 'aria-label': s('v.ticket'),
    oninput: (e) => { f.ticket = Number(e.target.value.replace(/[^\d.]/g, '')) || 0; save(); paintQuick(); },
    onblur: (e) => { e.target.value = Number(f.ticket).toLocaleString('en-US'); },
  }), h('span', { class: 'unit' }, s('v.hkd')));
  const ticketQuick = h('div', { class: 'choices small quick', id: 'tickets' });

  const dateInput = (key) => h('input', {
    value: f[key], inputmode: 'numeric', maxlength: 10, placeholder: 'YYYY-MM-DD', 'aria-label': s(key === 'start' ? 'v.from' : 'v.to'),
    onchange: (e) => {
      const v = e.target.value.trim();
      if (/^\d{4}-\d{2}-\d{2}$/.test(v) && !Number.isNaN(Date.parse(v))) { f[key] = v; f.span = null; save(); paintSpans(); }
      else e.target.value = f[key];
    },
  });
  const period = h('div', { class: 'pair' }, field(s('v.from'), dateInput('start')), field(s('v.to'), dateInput('end')));
  const spans = h('div', { class: 'choices small quick', id: 'spans' });

  const plans = h('div', { class: 'choices' }, ['futu', 'statutory', 'custom'].map((p) => h('button', {
    type: 'button', 'aria-pressed': String(f.plan === p), onclick: () => { f.plan = p; save(); paintSlip(); },
  }, s(`plan.${p}`))));
  const custom = f.plan === 'custom' ? h('div', { class: 'params', style: 'margin-top:4px' },
    field(s('v.commission'), numberInput(f.commission, (v) => { f.commission = v; save(); }), '%'),
    field(s('v.min'), numberInput(f.min, (v) => { f.min = v; save(); }), s('v.hkd')),
    field(s('v.platform'), numberInput(f.platform, (v) => { f.platform = v; save(); }), s('v.per_order')),
  ) : null;

  const [before, after] = s('v.ticks').split('{n}');
  const slipLine = h('div', { class: 'line', style: 'max-width:240px' },
    before.trim() ? h('span', { class: 'unit' }, before.trim()) : null,
    numberInput(f.slip, (v) => { f.slip = v; save(); }, { 'aria-label': s('v.slip'), style: 'max-width:48px;text-align:center' }),
    h('span', { class: 'unit' }, after.trim()));

  const form = h('form', {
    class: 'slip',
    onsubmit: (e) => { e.preventDefault(); if (!state.busy) run({ reveal: true }); },
    onkeydown: (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); if (!state.busy) run({ reveal: true }); } },
  },
  h('section', null, h('h2', null, s('v.strategy')), chooser, body),
  h('section', null, h('h2', null, s('v.stocks')), codes, fieldNote('stocks'), h('ul', { class: 'found', id: 'found' })),
  h('section', null, h('h2', null, s('v.ticket')), ticket, ticketQuick),
  h('section', null, h('h2', null, s('v.period')), period, spans),
  h('section', null, h('h2', null, s('v.fees')), plans, custom),
  h('section', null, h('h2', null, s('v.slip')), slipLine),
  h('button', { class: 'go', type: 'submit', disabled: state.busy },
    h('span', null, state.busy ? s('v.going') : s('v.go')), h('kbd', null, navigator.platform.includes('Mac') ? '⌘ ↵' : 'Ctrl ↵')),
  );
  return form;
}

function clearField() {
  if (!state.fieldError) return;
  state.fieldError = null;
  root?.querySelector('.slip .editor-error[role=alert]')?.remove();
}

function fieldNote(where) {
  return state.fieldError?.where === where ? h('p', { class: 'editor-error', role: 'alert' }, state.fieldError.text) : null;
}

function paintQuick() {
  const box = root?.querySelector('#tickets');
  if (!box) return;
  box.replaceChildren(...TICKETS.map((n) => h('button', {
    type: 'button', 'aria-pressed': String(Number(state.form.ticket) === n),
    onclick: () => { state.form.ticket = n; save(); paintSlip(); },
  }, tenThousands(n))));
}

function paintSpans() {
  const box = root?.querySelector('#spans');
  if (!box) return;
  box.replaceChildren(...SPANS.map((n) => h('button', {
    type: 'button', 'aria-pressed': String(state.form.span === n),
    onclick: () => { Object.assign(state.form, { span: n, start: isoDaysAgo(n), end: isoDaysAgo(0) }); save(); paintSlip(); },
  }, s('v.years', { n }))));
}

function paintFound() {
  const box = root?.querySelector('#found');
  if (!box) return;
  const note = (x) => {
    if (x.name) return h('span', null, x.name);
    if (x.reason === 'hk_only') return h('span', { class: 'miss' }, s('v.hk_only'));
    if (x.reason) return h('span', { class: 'miss' }, s('v.not_found'));
    return null;
  };
  box.replaceChildren(...state.found.map((x) => h('li', null, h('span', { class: 'fig' }, (x.symbol || x.text).replace('HK.', '')), note(x))));
}

function paintSlip() {
  const old = root?.querySelector('.slip');
  if (!old) return;
  const focused = document.activeElement;
  const at = focused && old.contains(focused) ? [...old.querySelectorAll('input, textarea')].indexOf(focused) : -1;
  const fresh = slip();
  old.replaceWith(fresh);
  paintQuick();
  paintSpans();
  paintFound();
  if (at >= 0) fresh.querySelectorAll('input, textarea')[at]?.focus();
}

// ------------------------------------------------------------- the statement

function statement(result, row, view, { withStrategy }) {
  const v = result.verdict;
  const L = view.labels;
  const steps = costSteps(row.costs, L);
  const ticket = v.ticket;
  const amounts = [row.gross, ...steps.map((x) => -x.value), row.net, row.hold].map((x) => money(x * ticket, { sign: false }));
  const sv = view.stocks.find((x) => x.symbol === row.symbol);
  const theme = document.documentElement.dataset.theme;

  const acts = h('div', { class: 'acts' },
    h('button', {
      type: 'button',
      onclick: () => saveCard(row.symbol, sv.code),
    }, theme === 'ink' ? s('v.card_dark') : s('v.card')),
    withStrategy ? copyButton() : null,
    withStrategy ? runLink() : null,
  );

  const who = h('div', { class: 'who' },
    h('h1', { class: 'stock' }, sv.name || sv.code, sv.name ? h('span', { class: 'code' }, sv.code) : null),
    withStrategy ? strategyLine(view) : null,
    h('p', { class: 'meta' }, (withStrategy ? [view.meta[0], view.meta[1], sv.trips, ...view.meta.slice(2)] : [sv.trips]).map((x) => h('span', null, x))),
  );

  const readout = h('p', { class: 'readout', 'aria-live': 'polite' });
  const parts = [
    h('div', { class: 'sheet-head' }, who, acts),
    h('div', { class: 'hero' }, h('span', { class: 'figure' }, sv.hero.figure), h('p', { class: 'caption' }, sv.hero.caption),
      sv.basis ? h('p', { class: 'basis' }, sv.basis) : null),
    cautionList([...(withStrategy ? view.cautions : []), ...sv.cautions]),
    h('div', { class: 'fall' }, waterfall({
      gross: row.gross, steps, net: row.net, hold: row.hold, labels: { ...L, aria: sv.judgment }, sub: amounts, rows: narrow(),
    })),
  ];
  if (row.curves && row.curves.dates.length > 2) {
    const small = narrow();
    const c = row.curves;
    const last = c.dates.length - 1;
    const legend = small
      ? h('p', { class: 'legend' }, key('net', `${L.net} ${pctShort(c.net[last])}`), key('gross', `${L.gross} ${pctShort(c.gross[last])}`),
        key('hold', `${L.hold} ${pctShort(c.hold[last])}`))
      : null;
    parts.push(h('div', { class: 'block curves' },
      h('h3', null, sv.titles.curves || s('v.curves')),
      legend || readout,
      curves(c, { net: L.net, gross: L.gross, hold: L.hold }, (d, n, g, hd) => {
        readout.textContent = d ? `${d}   ${L.net} ${pctShort(n)} · ${L.gross} ${pctShort(g)} · ${L.hold} ${pctShort(hd)}` : '';
      }, { small })));
  }
  if (row.by_year?.length > 1) {
    const part = sv.partial_years.length ? h('span', { class: 'part' }, s('v.partial_key')) : null;
    parts.push(h('div', { class: 'block years' },
      h('h3', null, sv.titles.years || s('v.years_t')),
      h('p', { class: 'legend' }, key('net', L.net), key('hold', L.hold), part),
      years(row.by_year, sv.partial_years, { small: narrow() })));
  }
  const more = h('button', { type: 'button', class: 'more', 'aria-expanded': String(state.detail), onclick: () => { state.detail = !state.detail; paintSheet(); } },
    state.detail ? s('v.hide') : s('v.details'));
  parts.push(more);
  if (state.detail) parts.push(h('div', { class: 'block', style: 'margin-top:28px' }, ticketRow(row, ticket), facts(sv.details)));
  return parts;
}

async function saveCard(symbol, code) {
  const path = () => `/api/verify/${state.result.id}/card.png?symbol=${encodeURIComponent(symbol)}&theme=${document.documentElement.dataset.theme}&lang=${lang}`;
  try {
    await download(path(), `${code}.png`);
  } catch (err) {
    // Results live in the server's memory; after a restart, verify again and save that.
    if (!(err instanceof ApiError && err.status === 404)) throw err;
    await run();
    if (state.result && !state.error) await download(path(), `${code}.png`);
  }
}

function key(cls, text) {
  return h('span', { class: cls }, h('i', { 'aria-hidden': 'true' }), text);
}

function strategyLine(view) {
  if (view.formula && view.strategy.includes(':')) return h('p', { class: 'rule mono' }, view.formula.trim());
  return h('p', { class: 'rule' }, view.strategy);
}

function cautionList(rows) {
  if (!rows.length) return null;
  return h('ul', { class: 'cautions' }, rows.map(([text, strong]) => h('li', { class: strong ? 'strong' : null }, text)));
}

function facts(rows) {
  return h('dl', { class: 'facts' }, rows.flatMap(([k, v]) => [h('dt', null, k), h('dd', null, v)]));
}

function ticketRow(row, ticket) {
  const entries = Object.entries(row.ticket_curve || {});
  if (!entries.length) return null;
  const never = new Set(row.ticket_never);
  const short = new Set(row.ticket_short);
  return h('div', null,
    h('h3', null, s('v.tickets')),
    h('div', { class: 'tickets' }, entries.map(([k, x]) => h('span', null,
      h('span', { class: 'quiet' }, tenThousands(Number(k))),
      never.has(k) ? h('span', { class: 'quiet' }, s('v.tk_none'))
        : Number(k) === ticket ? h('b', { class: 'fig' }, pct(x) + (short.has(k) ? '*' : '')) : h('span', { class: 'fig' }, pct(x) + (short.has(k) ? '*' : ''))))),
    [...short].some((k) => !never.has(k)) ? h('p', { class: 'quiet', style: 'margin:-12px 0 22px;font-size:12px' }, s('v.tk_short')) : null,
  );
}

function copyButton() {
  const label = s('v.copy');
  const b = h('button', { type: 'button', onclick: () => copy(command(), b, label) }, label);
  return b;
}

function runLink() {
  return h('a', { href: '#/run', onclick: () => sessionStorage.setItem('futu-algo.run-rule', JSON.stringify(request())) }, `${s('v.to_run')} →`);
}

function multi(result) {
  const v = result.verdict;
  const view = result.view;
  const rows = [...v.symbols].sort((a, b) => b.net - a.net);
  const all = rows.flatMap((r) => [r.gross, r.net, r.hold, 0]);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const L = view.labels;
  const named = Object.fromEntries(view.stocks.map((x) => [x.symbol, x]));
  const med = v.summary;
  const table = h('table', { class: 'rank' },
    h('thead', null, h('tr', null, h('th', null, ''), h('th', { class: 'bar' }, ''), h('th', null, L.gross), h('th', null, L.net), h('th', null, L.hold))),
    h('tbody', null, rows.map((r) => h('tr', {
      'aria-selected': String(r.symbol === state.chosen), tabindex: 0,
      onclick: () => { state.chosen = r.symbol; paintSheet(); },
      onkeydown: (e) => { if (e.key === 'Enter') { state.chosen = r.symbol; paintSheet(); } },
    },
    h('td', null, named[r.symbol].name || named[r.symbol].code, named[r.symbol].name ? h('span', { class: 'code' }, named[r.symbol].code) : null),
    h('td', { class: 'bar' }, minibar(r, lo, hi)),
    h('td', { class: 'fig' }, pct(r.gross)),
    h('td', { class: 'fig net' }, pct(r.net)),
    h('td', { class: 'fig' }, pct(r.hold))))),
    med ? h('tfoot', null, h('tr', null, h('td', null, s('v.median')), h('td', { class: 'bar' }),
      h('td', { class: 'fig' }, pct(med.median_gross)), h('td', { class: 'fig' }, pct(med.median_net)), h('td', { class: 'fig' }, pct(med.median_hold)))) : null,
  );
  const chosen = rows.find((r) => r.symbol === state.chosen) || rows[0];
  return [
    h('div', { class: 'sheet-head' },
      h('div', { class: 'who' }, strategyLine(view), h('p', { class: 'meta' }, [view.meta[0], view.meta[1], ...view.meta.slice(2)].map((x) => h('span', null, x)))),
      h('div', { class: 'acts' }, copyButton(), runLink())),
    h('p', { class: 'multi-head' }, view.judgment),
    cautionList(view.cautions),
    table,
    h('div', { class: 'chosen' }, statement(result, chosen, view, { withStrategy: false })),
  ];
}

function sheet() {
  const box = h('div', { class: 'sheet' + (state.busy && state.result ? ' busy' : '') + (state.error && state.result ? ' stale' : '') });
  const result = state.result;
  if (state.error) box.append(h('p', { class: 'sheet-error', role: 'alert' }, state.error));
  if (!result) {
    if (!state.error) {
      box.append(h('p', { class: 'empty' }, state.first ? s('v.first') : state.busy ? s('v.going') : ''));
      if (state.busy) box.append(h('p', { class: 'sheet-wait' }, state.slow ? s('v.slow') : ''));
    }
    return box;
  }
  if (state.busy && state.slow) box.append(h('p', { class: 'sheet-wait' }, s('v.slow')));
  const v = result.verdict;
  const parts = v.symbols.length === 1 ? statement(result, v.symbols[0], result.view, { withStrategy: true }) : multi(result);
  box.append(...parts.filter(Boolean));
  box.append(h('div', { class: 'foot' }, h('p', null, result.view.source), h('p', null, result.view.fills)));
  return box;
}

function paintSheet() {
  const old = root?.querySelector('.sheet');
  if (old) old.replaceWith(sheet());
}

function paint() {
  if (!root) return;
  root.replaceChildren(h('div', { class: 'verify' }, slip(), sheet()));
  paintQuick();
  paintSpans();
  paintFound();
}

const phone = matchMedia('(max-width: 640px)');
phone.addEventListener('change', () => paintSheet());

export async function mount(el) {
  root = el;
  paint();
  try {
    state.strategies = await api(`/api/verify/strategies?lang=${lang}`);
  } catch { state.strategies = []; }
  paintSlip();
  resolveStocks();
  if (!state.result && !state.busy) run();
}

export function unmount() {
  root = null;
}

export function repaint() {
  paintSheet();
}

export function relabel() {
  // The statement's words come from the server in one language: fetch them again.
  paint();
  if (state.result) run();
  api(`/api/verify/strategies?lang=${lang}`).then((x) => { state.strategies = x; paintSlip(); }).catch(() => {});
  resolveStocks();
}
