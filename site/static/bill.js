// A year of one's own Hong Kong trading as a statement: what the fills paid in stamp duty,
// exchange fees and broker fees, and what the round trips closed kept after them. The file is
// read in this page and never leaves it.

import { narrow, waterfall } from './js/charts.js';
import { h, lang, money, pct } from './js/ui.js';
import { decode, readFills, ReadError, statement } from './bill-core.js';
import { chrome } from './chrome.js';
import { add, t } from './strings.js';

add({
  'l.title': ['Hong Kong trading bill', '港股交易账单', '港股交易結單'],
  'l.lead': [
    'Drop in the fills you exported from Futu to see what your trading paid in stamp duty, exchange fees and broker fees, and what the round trips you closed kept after them.',
    '把从富途导出的成交记录放进来，看你的港股交易交了多少印花税、交易所收费和券商收费，平仓的来回扣完还剩多少。',
    '把從富途匯出的成交記錄放進來，看你的港股交易交了多少印花稅、交易所收費和券商收費，平倉的來回扣完還剩多少。',
  ],
  'l.private': [
    'The file is read and added up in this page; nothing is uploaded.',
    '文件只在这个页面里读取和计算，不会上传。',
    '檔案只在這個頁面裡讀取和計算，不會上傳。',
  ],
  'l.drop': ['Drop the CSV here, or', '把 CSV 拖到这里，或者', '把 CSV 拖到這裡，或者'],
  'l.pick': ['Choose a file', '选择文件', '選擇檔案'],
  'l.sample': ['See it with sample trades', '先用示例看看', '先用示例看看'],
  'l.how': ['Export from Futu', '从富途导出', '從富途匯出'],
  'l.how1': [
    'In Futu NiuNiu on a computer, open Accounts and pick one Hong Kong account; "All accounts" cannot be exported.',
    '在电脑版富途牛牛打开「账户」，选一个港股账户；「全部账户」不能导出。',
    '在電腦版富途牛牛打開「賬戶」，選一個港股賬戶；「全部賬戶」不能匯出。',
  ],
  'l.how2': [
    'Open the filled orders under History and set the dates; one export covers up to a year.',
    '在「历史」里打开成交记录，选好时间范围，一次最多一年。',
    '在「歷史」裡打開成交記錄，選好時間範圍，一次最多一年。',
  ],
  'l.how3': [
    'Click Export, save the CSV and drop it above. Exports in the English interface work too.',
    '点「导出」保存 CSV，拖到上面。英文界面导出的也可以。',
    '點「匯出」儲存 CSV，拖到上面。英文介面匯出的也可以。',
  ],
  'l.fills': ['{n} fills', '{n} 笔成交', '{n} 筆成交'],
  'l.turnover': ['{x} traded', '成交额 {x}', '成交額 {x}'],
  'l.sample_name': ['sample trades', '示例交易', '示例交易'],
  'l.all': ['All', '全部', '全部'],
  'l.h.share': [
    'went to costs: {pct} of everything traded. Stamp duty was {stamp} of it.',
    '交给了成本，是成交额的 {pct}；其中印花税 {stamp}。',
    '交給了成本，是成交額的 {pct}；其中印花稅 {stamp}。',
  ],
  'l.trips': ['The {n} round trips closed', '平仓的 {n} 个来回', '平倉的 {n} 個來回'],
  'l.j.kept': ['Costs took {share} of what they made.', '成本拿走了毛利的 {share}。', '成本拿走了毛利的 {share}。'],
  'l.j.flipped': ['Costs turned a gain into a loss.', '成本把赚钱的来回变成了亏钱。', '成本把賺錢的來回變成了虧錢。'],
  'l.j.lost': [
    'They lost money before costs; costs added {x} to the loss.',
    '不扣成本已经在亏，成本让亏损又多了 {x}。',
    '不扣成本已經在虧，成本讓虧損又多了 {x}。',
  ],
  'l.j.none': ['No round trip was closed in this period.', '这段时间没有平仓的来回。', '這段時間沒有平倉的來回。'],
  'l.basis': [
    'Per round trip, on average: {edge} before costs, {cost} in costs.',
    '平均每个来回：不扣成本 {edge}，成本 {cost}。',
    '平均每個來回：不扣成本 {edge}，成本 {cost}。',
  ],
  'l.stocks': ['Where the costs went', '成本花在哪些股票上', '成本花在哪些股票上'],
  'l.col.stock': ['Stock', '股票', '股票'],
  'l.col.fills': ['Fills', '成交', '成交'],
  'l.col.turnover': ['Traded', '成交额', '成交額'],
  'l.col.costs': ['Costs', '成本', '成本'],
  'l.col.net': ['Closed, after costs', '平仓扣完', '平倉扣完'],
  'l.more': ['{n} more stocks', '其余 {n} 只', '其餘 {n} 隻'],
  'l.n.unmatched': [
    '{n} sells closed shares bought before this file starts; they are left out of the round trips.',
    '{n} 笔卖出的股票是在这份记录之前买的，没有算进来回。',
    '{n} 筆賣出的股票是在這份記錄之前買的，沒有算進來回。',
  ],
  'l.n.foreign': ['{n} fills outside Hong Kong are left out.', '另有 {n} 笔非港股成交没有算。', '另有 {n} 筆非港股成交沒有算。'],
  'l.n.unreadable': ['{n} rows could not be read and are left out.', '{n} 行读不出来，没有算。', '{n} 行讀不出來，沒有算。'],
  'l.n.items': ['Fees are the ones itemised in the file.', '费用用的是文件里的分项。', '費用用的是檔案裡的分項。'],
  'l.n.total': [
    'The file gives one total fee per fill: stamp duty and exchange fees are worked out from that day\'s HK schedule, and the rest is the broker\'s.',
    '文件里每笔只有合计费用：印花税和交易所收费按当天的港股收费表算，其余是券商收费。',
    '檔案裡每筆只有合計費用：印花稅和交易所收費按當天的港股收費表計，其餘是券商收費。',
  ],
  'l.n.none': [
    'The file has no fees, so they are worked out from the HK schedule and Futu\'s fixed plan.',
    '文件里没有费用，按当天的港股收费表和富途固定套餐估算。',
    '檔案裡沒有費用，按當天的港股收費表和富途固定套餐估算。',
  ],
  'l.n.sample': ['These are sample trades, not anyone\'s account.', '这是示例交易，不是谁的真实账户。', '這是示例交易，不是誰的真實賬戶。'],
  'l.save': ['Save the image', '保存账单图', '儲存結單圖'],
  'l.another': ['Another file', '换一个文件', '換一個檔案'],
  'l.e.columns': [
    'This file has no columns for side, stock and quantity. Export the filled orders from Futu as CSV. Columns in this file: {cols}',
    '这个文件里找不到方向、代码和成交数量这几列。请从富途导出成交记录的 CSV。文件里的列：{cols}',
    '這個檔案裡找不到方向、代碼和成交數量這幾列。請從富途匯出成交記錄的 CSV。檔案裡的列：{cols}',
  ],
  'l.e.empty': ['There are no Hong Kong fills in this file.', '这个文件里没有港股成交。', '這個檔案裡沒有港股成交。'],
  'l.e.type': ['Choose a CSV file; save an Excel file as CSV first.', '请选 CSV 文件；Excel 文件请先另存为 CSV。', '請選 CSV 檔案；Excel 檔案請先另存為 CSV。'],
  'w.gross': ['Before costs', '不扣成本', '不扣成本'],
  'w.stamp': ['Stamp duty', '印花税', '印花稅'],
  'w.other': ['Exchange', '交易所', '交易所'],
  'w.broker': ['Broker', '券商', '券商'],
  'w.net': ['After costs', '扣完成本', '扣完成本'],
  'card.kind': ['Hong Kong trading bill', '港股交易账单', '港股交易結單'],
});

const view = document.getElementById('view');
const state = { name: null, sample: false, read: null, year: null, error: null };

function setError(code, detail) {
  state.error = code === 'columns'
    ? t('l.e.columns', { cols: (detail || []).filter(Boolean).slice(0, 12).join(lang === 'en' ? ', ' : '、') || '—' })
    : t(`l.e.${code}`);
}

async function take(file) {
  if (!file) return;
  if (/\.(xlsx?|numbers)$/i.test(file.name)) { setError('type'); render(); return; }
  const text = decode(await file.arrayBuffer());
  open(text, file.name, false);
}

function open(text, name, sample) {
  try {
    const read = readFills(text);
    if (!read.fills.length) { setError('empty'); render(); return; }
    const years = [...new Set(read.fills.map((f) => f.day.slice(0, 4)))].sort();
    Object.assign(state, { read, name, sample, error: null, year: years[years.length - 1] });
  } catch (err) {
    if (err instanceof ReadError) setError(err.code, err.detail);
    else setError('columns', []);
  }
  render();
  window.scrollTo(0, 0);
}

async function openSample() {
  const res = await fetch('sample.csv');
  open(decode(await res.arrayBuffer()), t('l.sample_name'), true);
}

function picker() {
  const input = h('input', { type: 'file', accept: '.csv,text/csv', hidden: true });
  input.addEventListener('change', () => take(input.files[0]));
  return input;
}

function intro() {
  const input = picker();
  const zone = h('div', { class: 'drop' },
    h('p', null, t('l.drop')),
    h('button', { type: 'button', class: 'go pick', onclick: () => input.click() }, h('span', null, t('l.pick'))),
    input,
    h('button', { type: 'button', class: 'more', onclick: openSample }, `${t('l.sample')} →`));
  return h('div', { class: 'sheet bill-sheet' },
    h('h1', { class: 'stock' }, t('l.title')),
    h('p', { class: 'lead' }, t('l.lead')),
    state.error ? h('p', { class: 'sheet-error', role: 'alert' }, state.error) : null,
    zone,
    h('p', { class: 'private' }, t('l.private')),
    h('section', { class: 'block how' },
      h('h3', null, t('l.how')),
      h('ol', { class: 'steps' }, ...['l.how1', 'l.how2', 'l.how3'].map((k) => h('li', null, h('div', null, h('p', null, t(k))))))));
}

const W = () => ({ gross: t('w.gross'), stamp: t('w.stamp'), other: t('w.other'), broker: t('w.broker'), net: t('w.net') });

function steps(costs, L) {
  return [
    { label: L.stamp, value: costs.stamp, stamp: true },
    { label: L.other, value: costs.exchange },
    { label: L.broker, value: costs.broker },
  ];
}

function judge(c) {
  if (!c.trips) return t('l.j.none');
  if (c.gross <= 0) return t('l.j.lost', { x: money(c.costs.total, { sign: false }) });
  if (c.net <= 0) return t('l.j.flipped');
  return t('l.j.kept', { share: pct(c.costs.total / c.gross, 0).replace('+', '') });
}

function caption(s) {
  return t('l.h.share', {
    pct: pct(s.paid.total / s.turnover, 2).replace('+', ''),
    stamp: money(s.paid.stamp, { sign: false }),
  });
}

function stocksTable(s) {
  const top = s.stocks.slice(0, 10);
  const rest = s.stocks.slice(10);
  const row = (st) => h('tr', null,
    h('td', { class: 'txt' }, st.name || st.code, st.name ? h('span', { class: 'code' }, st.code.replace(/^0+(?=\d)/, '').padStart(4, '0')) : null),
    h('td', { class: 'num fig' }, String(st.fills)),
    h('td', { class: 'num fig' }, money(st.turnover, { sign: false })),
    h('td', { class: 'num fig' }, money(st.costs, { sign: false })),
    h('td', { class: 'num fig' }, st.closed ? money(st.net) : '—'));
  const foot = rest.length ? h('tr', { class: 'rest' },
    h('td', { class: 'txt' }, t('l.more', { n: rest.length })),
    h('td', { class: 'num fig' }, String(rest.reduce((a, x) => a + x.fills, 0))),
    h('td', { class: 'num fig' }, money(rest.reduce((a, x) => a + x.turnover, 0), { sign: false })),
    h('td', { class: 'num fig' }, money(rest.reduce((a, x) => a + x.costs, 0), { sign: false })),
    h('td', { class: 'num fig' }, money(rest.reduce((a, x) => a + (x.closed ? x.net : 0), 0)))) : null;
  return h('div', { class: 'ledger-wrap' }, h('table', { class: 'ledger stocks' },
    h('thead', null, h('tr', null,
      h('th', { class: 'txt' }, t('l.col.stock')), h('th', { class: 'num' }, t('l.col.fills')),
      h('th', { class: 'num' }, t('l.col.turnover')), h('th', { class: 'num' }, t('l.col.costs')),
      h('th', { class: 'num' }, t('l.col.net')))),
    h('tbody', null, ...top.map(row), foot)));
}

function notes(s) {
  const r = state.read;
  const out = [];
  if (state.sample) out.push(t('l.n.sample'));
  out.push(t(`l.n.${r.feesFrom}`));
  if (s.unmatched) out.push(t('l.n.unmatched', { n: s.unmatched }));
  if (r.skipped.foreign) out.push(t('l.n.foreign', { n: r.skipped.foreign }));
  if (r.skipped.unreadable) out.push(t('l.n.unreadable', { n: r.skipped.unreadable }));
  return h('ul', { class: 'cautions' }, ...out.map((x) => h('li', null, x)));
}

function result() {
  const s = statement(state.read.fills, state.year === 'all' ? null : Number(state.year));
  const c = s.closed;
  const L = W();
  const input = picker();
  const years = s.years.length > 1 ? h('div', { class: 'choices small years-pick', role: 'group' },
    ...[...s.years, 'all'].map((y) => h('button', {
      type: 'button', 'aria-pressed': String(String(state.year) === y),
      onclick: () => { state.year = y; render(); },
    }, y === 'all' ? t('l.all') : y))) : null;
  return h('div', { class: 'sheet bill-sheet' },
    h('div', { class: 'sheet-head' },
      h('div', { class: 'who' },
        h('h1', { class: 'stock' }, t('l.title')),
        h('p', { class: 'meta' }, ...[`${s.first} → ${s.last}`, t('l.fills', { n: s.count }),
          t('l.turnover', { x: money(s.turnover, { sign: false }) }), state.name].map((x) => h('span', null, x)))),
      h('div', { class: 'acts' },
        h('button', { type: 'button', onclick: () => saveImage(s) }, t('l.save')),
        h('button', { type: 'button', onclick: () => input.click() }, t('l.another')),
        input)),
    years,
    h('section', { class: 'hero' },
      h('span', { class: 'figure' }, money(s.paid.total, { sign: false })),
      h('p', { class: 'caption' }, caption(s))),
    h('section', { class: 'block trips' },
      h('h3', null, t('l.trips', { n: c.trips })),
      h('p', { class: 'say' }, judge(c)),
      c.trips ? h('div', { class: 'fall' }, waterfall({
        gross: c.gross, steps: steps(c.costs, L), net: c.net, hold: null, labels: { ...L, aria: t('l.trips', { n: c.trips }) },
        fmt: (v) => money(v), rows: narrow(),
      })) : null,
      c.trips && c.basis > 0 ? h('p', { class: 'basis' }, t('l.basis', {
        edge: pct(c.gross / c.basis, 2), cost: pct(c.costs.total / c.basis, 2).replace('+', ''),
      })) : null),
    h('section', { class: 'block' }, h('h3', null, t('l.stocks')), stocksTable(s)),
    h('section', { class: 'block' }, notes(s)));
}

function render() {
  view.replaceChildren(state.read ? result() : intro());
}

// ------------------------------------------------------------------ share image

const CARD_W = 1080;
const CARD_H = 1350;

async function fontURL(path) {
  const buf = await (await fetch(path)).arrayBuffer();
  let bin = '';
  const bytes = new Uint8Array(buf);
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return `data:font/woff2;base64,${btoa(bin)}`;
}

function wrapLines(text, size, width, weight = 600) {
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.font = `${weight} ${size}px -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`;
  // Break between Chinese characters or between words, never inside a number like HK$6,062.
  const units = text.match(/[A-Za-z0-9$,.%+\-\u2212]+|\s+|./gu) || [];
  const lines = [];
  let line = '';
  for (const u of units) {
    if (line && ctx.measureText(line + u).width > width && !/^[，。；、）：,.;:)]/.test(u)) {
      lines.push(line.trimEnd());
      line = u.trimStart();
    } else line += u;
  }
  if (line) lines.push(line);
  return lines;
}

const esc = (x) => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

async function saveImage(s) {
  const css = getComputedStyle(document.documentElement);
  const v = (name) => css.getPropertyValue(name).trim();
  const [bold, regular] = await Promise.all([
    fontURL('../static/fonts/futu-algo-Figures-Bold.woff2'),
    fontURL('../static/fonts/futu-algo-Figures-Regular.woff2'),
  ]);
  const c = s.closed;
  const L = W();
  const fall = c.trips ? waterfall({
    gross: c.gross, steps: steps(c.costs, L), net: c.net, hold: null, labels: L, fmt: (x) => money(x), width: 620,
  }) : null;
  const pad = 88;
  const span = s.first.slice(0, 4) === s.last.slice(0, 4) ? s.first.slice(0, 4) : `${s.first.slice(0, 4)}–${s.last.slice(0, 4)}`;
  const capLines = wrapLines(caption(s), 38, CARD_W - pad * 2);
  // Text set in the system sans carries class "lab"; everything else is a DIN figure.
  const text = (x, y, size, weight, fill, body, cls = 'lab', anchor = 'start') =>
    `<text class="${cls}" x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}">${esc(body)}</text>`;
  let y = 150;
  const parts = [
    text(pad, y, 40, 700, v('--ink'), t('card.kind')),
    text(pad, (y += 56), 28, 400, v('--ink3'), `${span} · ${t('l.fills', { n: s.count })} · ${t('l.turnover', { x: money(s.turnover, { sign: false }) })}`),
    text(pad - 6, (y += 210), 168, 700, v('--ink'), money(s.paid.total, { sign: false }), 'fig'),
  ];
  y += 30;
  for (const line of capLines) parts.push(text(pad, (y += 54), 38, 600, v('--ink'), line));
  if (fall) {
    const vb = fall.getAttribute('viewBox').split(' ').map(Number);
    const w = CARD_W - pad * 2;
    const hh = (vb[3] / vb[2]) * w;
    y += 84;
    parts.push(text(pad, y, 30, 600, v('--ink'), `${t('l.trips', { n: c.trips })} · ${judge(c)}`));
    fall.setAttribute('x', pad);
    fall.setAttribute('y', y + 44);
    fall.setAttribute('width', w);
    fall.setAttribute('height', hh);
    fall.setAttribute('overflow', 'visible');
    parts.push(new XMLSerializer().serializeToString(fall).replace(/var\((--[a-z0-9]+)\)/g, (_, n) => v(n)));
  }
  parts.push(text(pad, CARD_H - 72, 26, 600, v('--ink2'), 'futu-algo'));
  parts.push(text(CARD_W - pad, CARD_H - 72, 26, 400, v('--ink3'), 'billpwchan.github.io/futu_algo/bill', 'lab', 'end'));
  const sans = v('--sans').replace(/"/g, "'");
  const svgText = `<svg xmlns="http://www.w3.org/2000/svg" width="${CARD_W}" height="${CARD_H}" viewBox="0 0 ${CARD_W} ${CARD_H}">
<style>@font-face{font-family:F;src:url(${bold}) format("woff2");font-weight:600 800}@font-face{font-family:F;src:url(${regular}) format("woff2");font-weight:300 500}
text{font-family:F,${sans}}text.lab{font-family:${sans}}</style>
<rect width="100%" height="100%" fill="${v('--ground')}"/>${parts.join('')}</svg>`;
  const img = new Image();
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svgText)}`;
  await img.decode();
  const canvas = document.createElement('canvas');
  canvas.width = CARD_W;
  canvas.height = CARD_H;
  canvas.getContext('2d').drawImage(img, 0, 0);
  const blob = await new Promise((ok) => canvas.toBlob(ok, 'image/png'));
  const a = h('a', { href: URL.createObjectURL(blob), download: `${t('card.kind')}-${span}.png` });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
}

// ------------------------------------------------------------------ wiring

addEventListener('dragover', (e) => { e.preventDefault(); document.body.classList.add('dragging'); });
addEventListener('dragleave', (e) => { if (!e.relatedTarget) document.body.classList.remove('dragging'); });
addEventListener('drop', (e) => {
  e.preventDefault();
  document.body.classList.remove('dragging');
  take(e.dataTransfer?.files?.[0]);
});
chrome('bill', { relabel: render, repaint: render });
render();
let wasNarrow = narrow();
addEventListener('resize', () => { if (narrow() !== wasNarrow) { wasNarrow = narrow(); render(); } });
if (location.hash === '#sample') openSample();
